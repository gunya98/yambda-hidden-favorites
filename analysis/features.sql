-- Parameters are set by run.py. All inputs here are strictly historical.
CREATE OR REPLACE TEMP TABLE w AS
SELECT uid, item_id, t_seconds, (t_seconds // 86400)::INTEGER AS day,
       played_ratio_pct, is_organic
FROM listens
WHERE t_seconds >= getvariable('c') - 28*86400 AND t_seconds < getvariable('c')
  AND played_ratio_pct >= getvariable('min_pct');

CREATE OR REPLACE TEMP TABLE reactions AS
SELECT uid, item_id,
       max(t_seconds) FILTER (WHERE event_type='like') AS last_like,
       max(t_seconds) FILTER (WHERE event_type='unlike') AS last_unlike,
       max(t_seconds) FILTER (WHERE event_type='dislike') AS last_dislike,
       max(t_seconds) FILTER (WHERE event_type='undislike') AS last_undislike
FROM events WHERE t_seconds < getvariable('c') AND event_type != 'listen'
GROUP BY uid,item_id;

CREATE OR REPLACE TEMP TABLE pair_features AS
WITH pairs AS (
  SELECT uid,item_id,count(*)::INTEGER AS q, count(DISTINCT day)::INTEGER AS days,
         min(t_seconds) AS first_q, max(t_seconds) AS last_q,
         sum(is_organic)::INTEGER AS organic_q, median(played_ratio_pct) AS median_ratio_q
  FROM w GROUP BY uid,item_id
), joined AS (
  SELECT p.*, last_like,last_unlike,last_dislike,last_undislike,
         r.uid IS NULL AS silent, last_like IS NULL AS like0,
         q>=5 AND days>=3 AND last_q-first_q>=7*86400 AS regular,
         CASE WHEN last_like=last_unlike THEN 'ambiguous'
              WHEN last_unlike IS NULL AND last_like IS NULL THEN 'unknown'
              WHEN last_like IS NULL THEN 'unlike_only'
              WHEN last_unlike>last_like THEN 'removed' ELSE 'liked' END AS like_state,
         count(*) OVER (PARTITION BY item_id)::INTEGER AS popularity,
         u.user_q,u.user_days,u.user_q>=20 AND u.user_days>=7 AS active
  FROM pairs p LEFT JOIN reactions r USING(uid,item_id)
  JOIN (SELECT uid,count(*)::INTEGER AS user_q,count(DISTINCT day)::INTEGER AS user_days
        FROM w GROUP BY uid) u USING(uid)
)
SELECT *, regular AND silent AS hidden,
       CASE WHEN regular AND silent THEN 'hidden'
            WHEN regular AND NOT like0 AND last_dislike IS NULL AND last_undislike IS NULL
                 AND like_state='liked' THEN 'liked'
            WHEN silent AND q BETWEEN 2 AND 4 AND days>=2 THEN 'repeat'
            WHEN silent AND q=1 THEN 'single' ELSE 'other' END AS cohort,
       sum((last_like >= getvariable('c')-28*86400)::INTEGER)
         OVER (PARTITION BY uid) AS liked_items_nullable,
       count(*) OVER (PARTITION BY uid) AS heard_items
FROM joined;
