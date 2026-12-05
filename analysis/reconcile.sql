-- Standalone cross-check against source events, without pair_features or future data.
-- Callers may set cutoff_day. The original primary cutoff remains the default.
WITH w AS (
 SELECT uid,item_id,t_seconds,t_seconds//86400 AS dy FROM source.events_clean
 WHERE is_qualified AND t_seconds >= (coalesce(getvariable('cutoff_day'),293)-28)*86400 AND t_seconds<coalesce(getvariable('cutoff_day'),293)*86400
), a AS (
 SELECT uid FROM w GROUP BY uid HAVING count(*)>=20 AND count(DISTINCT dy)>=7
), p AS (
 SELECT uid,item_id,count(*) AS n,
        count(*)>=5 AND count(DISTINCT dy)>=3 AND max(t_seconds)-min(t_seconds)>=604800 AS r
 FROM w JOIN a USING(uid) GROUP BY uid,item_id
), flagged AS (
 SELECT *, r AND NOT EXISTS (
   SELECT 1 FROM source.events_clean e WHERE e.uid=p.uid AND e.item_id=p.item_id
     AND e.t_seconds<coalesce(getvariable('cutoff_day'),293)*86400 AND e.event_type IN ('like','unlike','dislike','undislike')
 ) AS s FROM p
)
SELECT count_if(s) AS pairs_s,count_if(r) AS pairs_r,count(DISTINCT uid) FILTER(WHERE s) AS users_s,
 count(DISTINCT uid) AS users_a,sum(n) FILTER(WHERE s) AS q_s,sum(n) AS q_a FROM flagged;
