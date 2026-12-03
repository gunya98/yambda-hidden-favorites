"""Run from any directory. Input is the participant 1 database, opened read-only."""
import csv
import json
from pathlib import Path

import duckdb
from statistics_v1 import interval

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT = HERE / 'results'
CFG = json.loads((HERE / 'contract.json').read_text())
DAY = 86400
FEATURES = (HERE / 'features.sql').read_text()
CON = duckdb.connect()
CON.execute("SET threads=4")
CON.execute("SET memory_limit='3GB'")
TABLES = {}


def query(sql):
    return CON.execute(sql).fetchall()


def record(table, **fields):
    TABLES.setdefault(table, []).append(dict(config_version=CFG['config_version'], cutoff_day=day, **fields))


def features(min_pct=51, dedup=False):
    select = 'DISTINCT' if dedup else ''
    CON.execute(f"""CREATE OR REPLACE TEMP VIEW listens AS SELECT {select}
        uid,item_id,t_seconds,is_organic,played_ratio_pct,track_length_seconds
        FROM events WHERE event_type='listen' AND track_length_seconds>0
        AND t_seconds>=getvariable('c')-28*86400 AND t_seconds<getvariable('c')""")
    CON.execute('SET VARIABLE min_pct=?', [min_pct])
    CON.execute(FEATURES)


def copy_table(sql, name):
    CON.execute(f"COPY ({sql}) TO ? (FORMAT PARQUET, COMPRESSION ZSTD)", [str(OUT / (name+'.parquet'))])


def summarize_kpis():
    # Aggregate each uid before resampling, including active users with no regular pairs.
    metrics = {
        'hidden_rate': ('count_if(hidden)', 'count_if(regular)'),
        'like0_rate': ('count_if(regular AND like0)', 'count_if(regular)'),
        'user_reach': ('max(hidden::INT)', '1'),
        'hidden_q_share': ('sum(q) FILTER(WHERE hidden)', 'sum(q)'),
        'low_like_share': ('max((coalesce(liked_items_nullable,0)/heard_items<=0.10)::INT)', '1'),
        'explicit_like_rate': ('count_if(NOT like0)', 'count(*)'),
        'organic_share_hidden': ('sum(organic_q) FILTER(WHERE hidden)', 'sum(q) FILTER(WHERE hidden)'),
        'active_user_share': ('max(active::INT)', '1'),
        'hidden_rate_all_users': ('count_if(hidden)', 'count_if(regular)'),
    }
    for metric,(num,den) in metrics.items():
        where = '' if metric in ('active_user_share','hidden_rate_all_users') else 'WHERE active'
        rows = query(f'SELECT coalesce({num},0),coalesce({den},0) FROM pair_features {where} GROUP BY uid ORDER BY uid')
        n,d = map(sum,zip(*rows))
        lo,hi = interval(rows)
        record('kpi', metric=metric,n=int(n),d=int(d),rate=n/d if d else None,lo95=lo,hi95=hi)


def outcomes():
    CON.execute("""CREATE OR REPLACE TEMP TABLE outcome AS
      SELECT uid,item_id,count_if(is_qualified)::INTEGER AS future_q,
        count(DISTINCT t_seconds//86400) FILTER(WHERE is_qualified)::INTEGER AS future_days,
        bool_or(event_type='like') AS future_like FROM events
      WHERE t_seconds>=getvariable('c') AND t_seconds<getvariable('c')+7*86400 GROUP BY uid,item_id""")
    CON.execute("""CREATE OR REPLACE TEMP VIEW v AS SELECT p.*,
       coalesce(future_q,0) AS fq,coalesce(future_days,0) AS fd,
       coalesce(future_like,false) AS fl FROM pair_features p LEFT JOIN outcome USING(uid,item_id) WHERE active""")


def validate():
    outcomes_sql = {'return':'fq>0','sustained':'fd>=2','new_like':'fl','ghosting':'fq=0'}
    for group in ['hidden','liked','repeat','single']:
        for metric,expr in outcomes_sql.items():
            if metric=='new_like' and group=='liked' or metric=='ghosting' and group!='liked':
                continue
            rows=query(f"SELECT count_if({expr}),count(*) FROM v WHERE cohort='{group}' GROUP BY uid ORDER BY uid")
            n,d=map(sum,zip(*rows))
            lo,hi=interval(rows)
            record('validation',cohort=group,metric=metric,n=n,d=d,rate=n/d,lo95=lo,hi95=hi)


def matching(control):
    label = ("CASE WHEN regular AND NOT like0 AND last_dislike IS NULL AND last_undislike IS NULL "
             "THEN 'liked_history' ELSE cohort END") if control=='liked_history' else 'cohort'
    for view, source in [('match_history','pair_features'),('match_validation','v')]:
        CON.execute(f'CREATE OR REPLACE TEMP VIEW {view} AS SELECT * REPLACE ({label} AS cohort) FROM {source}')
    # Exact uid keeps a candidate and its controls in one bootstrap cluster.
    # Quartiles use historical pair-weighted features only. Equal values stay together.
    columns = ['user_q','popularity'] + (['q'] if control in ('liked','liked_history') else [])
    strata = ['uid']
    bounds = []
    for col in columns:
        cuts=query(f"SELECT quantile_disc({col},[.25,.5,.75]) FROM match_history WHERE active AND cohort IN ('hidden','{control}')")[0][0]
        strata.append('('+'+'.join(f'({col}>{v})::INT' for v in cuts)+')')
        bounds.append(f'{col}={cuts}')
    partition=','.join(strata)
    CON.execute(f"""CREATE OR REPLACE TEMP TABLE ranks AS SELECT uid,item_id,cohort,
      dense_rank() OVER (ORDER BY {partition}) AS stratum,
      row_number() OVER (PARTITION BY {partition},cohort ORDER BY hash(42,uid,item_id),item_id) AS rn,
      count_if(cohort='hidden') OVER (PARTITION BY {partition}) AS nh
      FROM match_history WHERE active AND cohort IN ('hidden','{control}')""")
    CON.execute("""CREATE OR REPLACE TEMP TABLE links AS SELECT h.uid,h.item_id,c.item_id AS control_item
      FROM ranks c JOIN ranks h ON h.stratum=c.stratum AND h.cohort='hidden'
        AND h.rn=1+(c.rn-1)%nullif(c.nh,0)
      WHERE c.cohort!='hidden' AND c.rn<=3*c.nh""")
    CON.execute("""CREATE OR REPLACE TEMP TABLE matched AS SELECT l.uid,l.item_id,
       count(*) AS k, max((h.fq>0)::INT) AS hr,avg((c.fq>0)::INT) AS cr,
       max((h.fd>=2)::INT) AS hs,avg((c.fd>=2)::INT) AS cs,
       max(h.popularity) AS hp,avg(c.popularity) AS cp,max(h.q) AS hq,avg(c.q) AS cq,
       max(h.user_q) AS hu,avg(c.user_q) AS cu
       FROM links l JOIN v h USING(uid,item_id) JOIN v c ON c.uid=l.uid AND c.item_id=l.control_item
       GROUP BY l.uid,l.item_id""")
    n,k,users=query('SELECT count(*),sum(k),count(DISTINCT uid) FROM matched')[0]
    nh,nc=query(f"SELECT count_if(cohort='hidden'),count_if(cohort='{control}') FROM match_validation")[0]
    for metric,h,c in [('return','hr','cr'),('sustained','hs','cs')]:
        rows=query(f'SELECT sum({h}),count(*),sum({c}),count(*) FROM matched GROUP BY uid ORDER BY uid')
        a,b,x,y=map(sum,zip(*rows))
        lo,hi=interval(rows)
        record('matching',control=control,metric=metric,matched=n,available_hidden=nh,controls=k,
               available_controls=nc,users=users,hidden_n=a,weighted_control_n=x,d=b,
               delta=a/b-x/y,relative=(a/b)/(x/y) if x else None,lo95=lo,hi95=hi,cuts='; '.join(bounds))
        expr='fq>0' if metric=='return' else 'fd>=2'
        rows=query(f"""SELECT count_if(cohort='hidden' AND {expr}),count_if(cohort='hidden'),
             count_if(cohort='{control}' AND {expr}),count_if(cohort='{control}')
             FROM match_validation WHERE cohort IN ('hidden','{control}') GROUP BY uid ORDER BY uid""")
        a,b,x,y=map(sum,zip(*rows))
        lo,hi=interval(rows)
        record('raw_effect',control=control,metric=metric,hidden_n=a,hidden_d=b,control_n=x,control_d=y,
               delta=a/b-x/y,relative=(a/b)/(x/y) if x else None,lo95=lo,hi95=hi)
    for feat,h,c in [('popularity','hp','cp'),('q','hq','cq'),('user_q','hu','cu')]:
        ab=query(f"SELECT avg({feat}) FILTER(WHERE cohort='hidden'),avg({feat}) FILTER(WHERE cohort='{control}') FROM match_validation")[0]
        cd=query(f'SELECT avg({h}),avg({c}) FROM matched')[0]
        record('balance',control=control,feature=feat,raw_hidden=ab[0],raw_control=ab[1],matched_hidden=cd[0],matched_control=cd[1])
    if day==CFG['primary_cutoff_day']:
        copy_table("SELECT * FROM links ORDER BY uid,item_id,control_item",'matches_'+control)


def sensitivity(label, regular='regular', eligible='silent'):
    n,d,ret=query(f"""SELECT count_if({eligible}),count(*),count_if({eligible} AND fq>0)
        FROM v WHERE {regular}""")[0]
    record('sensitivity',variant=label,hidden=n,regular=d,rate=n/d if d else None,
           returned=ret,return_rate=ret/n if n else None)


def describe():
    segments={'like_band':"""CASE WHEN coalesce(liked_items_nullable,0)=0 THEN '0'
        WHEN liked_items_nullable/heard_items<=.1 THEN '(0,10%]' ELSE '>10%' END""",
        'organic_band':"""CASE WHEN organic_q=0 THEN '0' WHEN organic_q=q THEN '100%'
        WHEN organic_q*2<q THEN '(0,50%)' ELSE '[50%,100%)' END""",
        'popularity_band':"""CASE WHEN popularity=1 THEN '1' WHEN popularity<=10 THEN '2-10'
        WHEN popularity<=100 THEN '11-100' ELSE '101+' END"""}
    for segment,expr in segments.items():
        for row in query(f"""SELECT {expr} AS band,count(DISTINCT uid),count(*),count_if(regular),
             count_if(hidden),count_if(hidden AND fq>0),count(DISTINCT uid) FILTER(WHERE hidden)
             FROM v GROUP BY band ORDER BY band"""):
            record('segments',segment=segment,band=row[0],users=row[1],pairs=row[2],regular=row[3],
                   hidden=row[4],returned_hidden=row[5],hidden_users=row[6])
    for group,measure,l,m,h in query("""SELECT cohort,measure,quantile_disc(val,.25),median(val),quantile_disc(val,.75)
      FROM (UNPIVOT (SELECT cohort,q::DOUBLE AS q,days::DOUBLE AS days,median_ratio_q::DOUBLE AS median_ratio_q,
      fq::DOUBLE AS future_q FROM v) ON q,days,median_ratio_q,future_q INTO NAME measure VALUE val)
      GROUP BY cohort,measure ORDER BY cohort,measure"""):
        record('distributions',cohort=group,measure=measure,p25=l,p50=m,p75=h)
    for rule,predicate in [('soft','q>=2 AND like0'),('medium','q>=3 AND days>=2 AND median_ratio_q>=80 AND like0'),('strict','hidden')]:
        n,d,r=query(f'SELECT count_if({predicate}),count(*),count_if(({predicate}) AND fq>0) FROM v')[0]
        record('definitions',criterion=rule,selected=n,eligible_pairs=d,returned=r)
    for state,n in query('SELECT like_state,count(*) FROM v WHERE regular GROUP BY like_state ORDER BY like_state'):
        record('reactions',like_state=state,regular_pairs=n)


def main():
    global day
    OUT.mkdir(exist_ok=True)
    CON.execute("ATTACH ? AS source (READ_ONLY)",[str(ROOT/'data/yambda.duckdb')])
    CON.execute('CREATE VIEW events AS SELECT * FROM source.events_clean')
    rid,rev,sha,total=query('SELECT run_id,dataset_revision,source_sha256,source_rows FROM source.run_manifest')[0]
    manifest=json.loads((ROOT/'data/manifest.json').read_text())
    assert (rev,sha,total)==(manifest['revision'],manifest['expected_sha256'],47790449)
    assert query('SELECT count(*),min(t_seconds),max(t_seconds) FROM events')[0]==(total,0,26000000)
    for day in (CFG['primary_cutoff_day'],CFG['replication_cutoff_day']):
        print('Processing cutoff day',day,flush=True)
        CON.execute('SET VARIABLE c=?',[day*DAY])
        features()
        outcomes()
        summarize_kpis()
        validate()
        describe()
        for control in ('liked','repeat','liked_history'):
            matching(control)
        if day!=CFG['primary_cutoff_day']:
            continue
        for name,sql in {
            'pair_features':'SELECT * FROM pair_features ORDER BY uid,item_id',
            'user_metrics':'''SELECT uid,any_value(active) AS active,max(user_q) AS user_q,max(user_days) AS user_days,
             max(heard_items) AS heard_items,coalesce(max(liked_items_nullable),0) AS liked_items,
             count_if(hidden) AS hidden,count_if(regular) AS regular FROM pair_features GROUP BY uid ORDER BY uid''',
            'validation_pairs':'SELECT uid,item_id,cohort,fq,fd,fl FROM v ORDER BY uid,item_id',
            'hidden_candidates':'SELECT uid,item_id,q,days,first_q,last_q,median_ratio_q,organic_q,popularity,fq,fd,fl FROM v WHERE hidden ORDER BY uid,item_id'
        }.items():
            copy_table(sql,name)
        sensitivity('base')
        for count,days,span in [(3,3,7),(10,3,7),(5,2,7),(5,5,7),(5,3,3),(5,3,14)]:
            sensitivity(f'q{count}_days{days}_span{span}',f'q>={count} AND days>={days} AND last_q-first_q>={span}*86400')
        sensitivity('no_observed_like',eligible='like0')
        features(80)
        sensitivity('history_Q_ge80')
        features(dedup=True)
        sensitivity('distinct_source_rows')
    for name,rows in TABLES.items():
        with (OUT/(name+'.csv')).open('w',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=rows[0])
            writer.writeheader()
            writer.writerows(rows)
    (OUT/'provenance.json').write_text(json.dumps(dict(**CFG,source_run_id=rid,revision=rev,sha256=sha,source_rows=total),indent=2)+'\n')


if __name__=='__main__':
    main()
