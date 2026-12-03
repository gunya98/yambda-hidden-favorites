"""Synthetic boundary histories exercising the same SQL as the real research."""
import run

db = run.CON
D = run.DAY
C = 293*D
db.execute('SET VARIABLE c=?', [C])
db.execute("""CREATE TABLE events(uid INT,item_id INT,t_seconds BIGINT,is_organic INT,
           played_ratio_pct INT,track_length_seconds INT,event_type VARCHAR,is_qualified BOOLEAN)""")


def add(item,t,kind='listen',pct=90):
    db.execute('INSERT INTO events VALUES (1,?,?,1,?,?,?,?)',
               [item,t,pct if kind=='listen' else None,180 if kind=='listen' else None,
                kind,kind=='listen' and pct>50])


for item in range(1,11):
    for offset in [1,2,3,4,8]:
        add(item,C-offset*D)
for offset in (5,6,7):
    add(20,C-offset*D)
add(11,C-D,pct=50)
add(12,C-D,pct=159)
for i in range(5):
    add(13,C-D+i)
add(2,C-40*D,'like')
add(3,C-40*D,'like')
add(3,C-39*D,'unlike')
add(4,C-40*D,'unlike')
add(5,C-40*D,'dislike')
add(5,C-39*D,'undislike')
add(6,C-40*D,'like')
add(6,C-40*D,'unlike')
add(7,C,'like')
add(7,C)
add(7,C+7*D)
add(8,C-28*D)
add(9,C-28*D-1)
run.features()
run.outcomes()
rows={row[0]:row[1:] for row in run.query('SELECT item_id,q,hidden,like_state,regular,fq,fl,median_ratio_q FROM v')}
assert 11 not in rows and rows[12][-1]==159
assert not rows[13][3] and rows[1][1]
assert not rows[2][1] and rows[2][2]=='liked'
assert rows[3][2]=='removed' and rows[4][2]=='unlike_only'
assert not rows[5][1] and rows[6][2]=='ambiguous'
assert rows[7][1] and rows[7][4:6]==(1,True)
assert rows[1][4:6]==(0,False)
assert rows[8][0]==6 and rows[9][0]==5
assert run.interval([(0,0)])==(None,None)
print('OK: qualification, duration span, four reaction types, ties, windows, zero future and denominator')

# Mutating only F must leave every historical feature identical.
db.execute('CREATE TEMP TABLE snapshot AS SELECT * FROM pair_features')
add(1,C,'like')
add(1,C+1)
run.features()
assert run.query('SELECT * FROM snapshot EXCEPT ALL SELECT * FROM pair_features')==[]
assert run.query('SELECT * FROM pair_features EXCEPT ALL SELECT * FROM snapshot')==[]
run.outcomes()
assert run.query('SELECT hidden,fq,fl FROM v WHERE item_id=1')==[(True,1,True)]
print('OK: future-only mutations affect outcomes and preserve the entire historical feature table')
