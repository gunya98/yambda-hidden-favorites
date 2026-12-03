"""Reconcile counts, render figures, and write the Russian handoff from real exports."""
import csv
import json
from pathlib import Path
import duckdb
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter

HERE=Path(__file__).resolve().parent
OUT=HERE/'results'
meta=json.loads((OUT/'provenance.json').read_text())
primary=meta['primary_cutoff_day']
early=meta['replication_cutoff_day']


def rows(name,day=primary):
    with (OUT/(name+'.csv')).open() as f:
        return [r for r in csv.DictReader(f) if int(r['cutoff_day'])==day]


def get(name,day=primary,**keys):
    return next(r for r in rows(name,day) if all(r[k]==v for k,v in keys.items()))


def pct(x):
    return f'{100*float(x):.2f}%'.replace('.',',')


def number(x):
    return f'{int(x):,}'.replace(',',' ')


def fraction(row):
    return f"{number(row['n'])} / {number(row['d'])} ({pct(row['rate'])})"


def ci(row):
    return f"{pct(row['lo95'])} … {pct(row['hi95'])}"


def pp(x):
    return f'{100*float(x):+.2f}'.replace('.',',')+' п. п.'


db=duckdb.connect()
db.execute('ATTACH ? AS source (READ_ONLY)',[str(HERE.parent/'data/yambda.duckdb')])
actual=db.execute((HERE/'reconcile.sql').read_text()).fetchone()
k={r['metric']:r for r in rows('kpi')}
reference=tuple(int(k[metric][field]) for metric in ['hidden_rate','user_reach','hidden_q_share'] for field in ['n','d'])
assert actual==reference,(actual,reference)
for ctl in ['liked','repeat','liked_history']:
    path=str(OUT/('matches_'+ctl+'.parquet'))
    assert db.execute('SELECT count(*)=count(DISTINCT (uid,control_item)) FROM read_parquet(?)',[path]).fetchone()[0]
    assert db.execute('SELECT max(n)<=3 FROM (SELECT count(*) n FROM read_parquet(?) GROUP BY uid,item_id)',[path]).fetchone()[0]
hidden=get('validation',cohort='hidden',metric='return')
liked=get('validation',cohort='liked',metric='return')
repeat=get('validation',cohort='repeat',metric='return')
single=get('validation',cohort='single',metric='return')
sustained=get('validation',cohort='hidden',metric='sustained')
conversion=get('validation',cohort='hidden',metric='new_like')
controls=[('liked','Регулярные с лайком'),('hidden','Скрытые кандидаты'),('repeat','2–4 прослушивания'),('single','Одно прослушивание')]
fig,ax=plt.subplots(figsize=(8.5,3.4),layout='constrained')
for i,(group,label) in enumerate(controls):
    r=get('validation',cohort=group,metric='return')
    mean,lo,hi=(float(r[k]) for k in ['rate','lo95','hi95'])
    ax.barh(i,mean,color='#087974' if group=='hidden' else '#9fb2bf',height=.55)
    ax.errorbar(mean,i,xerr=[[mean-lo],[hi-mean]],color='#203747',capsize=4)
    ax.text(hi+.018,i,pct(mean),va='center')
ax.set_yticks(range(4),[x[1] for x in controls])
ax.invert_yaxis()
ax.set_xlim(0,1)
ax.xaxis.set_major_formatter(PercentFormatter(1))
ax.set_title('К каким трекам вернулись за следующие семь суток?',loc='left',fontweight='bold')
ax.set_xlabel('Доля пар с квалифицированным прослушиванием · 95% ДИ по пользователям')
ax.spines[['top','right','left']].set_visible(False)
fig.savefig(OUT/'future_return.png',dpi=170)
plt.close(fig)
variants=rows('sensitivity')
labels=['Базовый критерий','Минимум 3 Q','Минимум 10 Q','Минимум 2 дня','Минимум 5 дней','Размах ≥3 суток','Размах ≥14 суток','Только отсутствие like','Доля ≥80% для Q','Совпадения удалены']
fig,ax=plt.subplots(figsize=(8.5,4.6),layout='constrained')
ax.barh(range(len(variants)),[int(r['hidden']) for r in variants],color=['#087974']+['#9fb2bf']*(len(variants)-1))
ax.set_yticks(range(len(variants)),labels)
ax.invert_yaxis()
ax.set_title('Сколько пар проходит при смене одного условия?',loc='left',fontweight='bold')
ax.set_xlabel('Число скрытых кандидатов')
ax.spines[['top','right','left']].set_visible(False)
fig.savefig(OUT/'sensitivity.png',dpi=170)
plt.close(fig)

def segment_rate(band):
    r=get('segments',segment='organic_band',band=band)
    return pct(int(r['hidden'])/int(r['regular']))


lines=['# Скрытые любимчики · результаты исследования','',
 f"**{fraction(k['hidden_rate'])}** регулярных пар у активных слушателей не имели ни одной зарегистрированной реакции в истории. Из этих кандидатов к **{pct(hidden['rate'])}** слушатели вернулись за следующие семь суток.",
 '',f"Основное окно поиска — интервалы [265, 293), окно проверки — [293, 300). В повторной проверке граница — 286. Ревизия источника и локальный run_id доступны в [манифесте](results/provenance.json).",
 '', '![Будущий возврат](results/future_return.png)','', '## Что показали гипотезы','',
 '| ID | Проверка и результат |', '|---|---|',
 f"| H1 | Среди регулярных пар строгая доля составила {pct(k['hidden_rate']['rate'])}, 95% ДИ {ci(k['hidden_rate'])}. Охват пользователей — {fraction(k['user_reach'])}, доля Q на кандидатах — {fraction(k['hidden_q_share'])}. |",
 f"| H2 | Будущий возврат у кандидатов — {fraction(hidden)}, у регулярных лайкнутых — {fraction(liked)}, при 2–4 Q — {fraction(repeat)}, при одном Q — {fraction(single)}. В два разных дня вернулись к {fraction(sustained)} кандидатов. |",
 f"| H3 | {fraction(k['low_like_share'])} активных пользователей поставили лайк максимум 10% разных треков с Q в W. В таблице ниже видны различия между сегментами. |",
 f"| H4 | Среди Q на кандидатах {fraction(k['organic_share_hidden'])} имели органический источник. Среди регулярных пар только с рекомендательными Q доля S равна {segment_rate('0')}, только с органическими — {segment_rate('100%')}. Различие описательное. |",
 f"| H5 | За неделю зарегистрирован like для {fraction(conversion)} кандидатов, 95% ДИ {ci(conversion)}. Это частота наблюдаемого перехода. История до начала журнала неизвестна. |",
 '', '## Что меняется после подбора','',
 '| Контроль | Кандидаты с контролем / все S | Контрольные пары | Возврат S | Возврат контроля¹ | Разница и 95% ДИ |',
 '|---|---:|---:|---:|---:|---:|']
for group,label in (controls[0],('liked_history','Регулярные с любым like в истории'),controls[2]):
    r=get('matching',control=group,metric='return')
    lines.append(f"| {label} | {number(r['matched'])} / {number(r['available_hidden'])} | {number(r['controls'])} | {pct(float(r['hidden_n'])/float(r['d']))} | {pct(float(r['weighted_control_n'])/float(r['d']))} | {pp(r['delta'])} [{pp(r['lo95'])}, {pp(r['hi95'])}] |")
lines.extend(['','¹ Каждый кандидат получает суммарный вес контролей 1. Сравнение ограничено пользователями и стратами, где нашёлся контроль. Размеры, баланс признаков и сырые разницы доступны в [таблицах](results/).',
 '', '## Сегменты активных пользователей и треков','',
 '| Срез | Значение | Пользователи | S / R | Вернулись / S |','|---|---|---:|---:|---:|'])
for r in rows('segments'):
    name={'like_band':'Доля треков с like','organic_band':'Доля органических Q','popularity_band':'Слушатели трека'}[r['segment']]
    lines.append(f"| {name} | {r['band']} | {number(r['users'])} | {number(r['hidden'])} / {number(r['regular'])} | {number(r['returned_hidden'])} / {number(r['hidden'])} |")
lo=get('sensitivity',variant='q3_days3_span7')
hi=get('sensitivity',variant='q10_days3_span7')
lines.extend(['','## Чувствительность и повторная проверка','',
 f"При минимуме 3 Q число кандидатов составило {number(lo['hidden'])}, при 10 Q — {number(hi['hidden'])}. Их недельный возврат равен {pct(lo['return_rate'])} и {pct(hi['return_rate'])} соответственно. Повышение порога сужает охват и выделяет пары с более частым будущим возвратом.",'',
 '![Число кандидатов при смене порогов](results/sensitivity.png)','',
 f"На предыдущей неделе доля S / R составила {fraction(get('kpi',early,metric='hidden_rate'))}, будущий возврат — {fraction(get('validation',early,cohort='hidden',metric='return'))}. Недели будущего наблюдения не пересекаются. Пользователи и часть истории общие.",
 '', '## Как использовать результат','',
 'Правило позволяет составить список ранее услышанных треков, к которым слушатель систематически возвращался без явной реакции. Для продуктовой проверки можно ранжировать кандидатов внутри слушателя по вероятности будущего устойчивого возврата. Дизайн оценки модели описан в [методологии](README.md).',
 '', 'Журнал охватывает 10 000 пользователей выборки Yambda. Состояние библиотеки до первой записи, мотивы слушателя и показы рекомендаций неизвестны. Отсутствие будущего события считается нулём на фиксированном горизонте. Интервалы характеризуют вариативность по пользователям этой выборки.',
 '', 'Для воспроизведения H1 и H3 см. [KPI](results/kpi.csv), H2 и H5 — [валидацию](results/validation.csv), H4 — [сегменты](results/segments.csv). Каждая строка содержит версию и день отсечения. Три главных KPI дополнительно пересчитаны [отдельным SQL](reconcile.sql) непосредственно из чистых событий.',''])
# Check the broader historical-like wording of the team brief against the
# narrower latest-observed-like comparison used in the main analysis.
broad_n,broad_return,strict_outside_medium=db.execute("""
    SELECT count_if(regular AND NOT like0 AND last_dislike IS NULL AND last_undislike IS NULL),
           count_if(regular AND NOT like0 AND last_dislike IS NULL AND last_undislike IS NULL AND fq>0),
           count_if(hidden AND median_ratio_q<80)
    FROM read_parquet(?) p JOIN read_parquet(?) v USING(uid,item_id)
    WHERE p.active
""",[str(OUT/'pair_features.parquet'),str(OUT/'validation_pairs.parquet')]).fetchone()
like_match=get('matching',control='liked',metric='return')
lines.extend(['## Какие выводы можно защищать','',
 f"В ТЗ контроль задан через наблюдаемый like в истории. Для всех регулярных пар с таким like без dislike и undislike будущий возврат составляет {number(broad_return)} / {number(broad_n)} ({pct(broad_return/broad_n)}). Для более узкого контроля, где последняя однозначная реакция в канале like/unlike — like, он равен {pct(liked['rate'])}. В таблице подбора приведены оба определения.",
 '',f"Подобрать лайкнутые треки того же пользователя удалось для {pct(int(like_match['matched'])/int(like_match['available_hidden']))} кандидатов. В этой части выборки кандидаты возвращались реже на {abs(100*float(like_match['delta'])):.2f} п. п. Сравнение с менее регулярными парами поддерживает связь регулярности с будущим возвратом. Утверждение о равенстве с лайкнутой группой выходит за пределы этих результатов.",
 '',f"Три определения описывают разные сочетания признаков. У {number(strict_outside_medium)} строгих кандидатов медиана доли проигрывания среди Q ниже 80%, поэтому средний критерий их исключает. На дашборде эти три числа следует сравнивать как альтернативные правила. Складывать их или строить из них последовательную воронку некорректно.",
 '', 'У всех сравнений единица наблюдения — пара слушателя и трека. Один и тот же трек у двух слушателей даёт две пары. В среднем по всей группе наблюдаемый возврат показывает прогностическую ценность регулярности. Субъективную симпатию пользователя, эффект рекомендации и пользу будущего плейлиста это исследование напрямую не измеряло.',''])
(HERE/'REPORT.md').write_text('\n'.join(lines))
print('Verified three KPI numerators and denominators; matched controls are unique. Report rendered.')
