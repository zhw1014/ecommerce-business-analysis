-- 客户价值：复购、画像区分度、RFM 八分类（MySQL 8.0，只读）
-- RFM 参照日 2026-03-06，观察窗 180 天，仅保留注册满 180 天的存量用户

SET @ref = '2026-03-06';
SET @start = '2025-09-06';

-- 1. 复购检查（同一用户同一商品的订单对数）
SELECT
  COUNT(*) AS repeat_sku_pairs
FROM (
  SELECT user_id, product_id
  FROM fact_orders
  WHERE order_date BETWEEN @start AND '2026-03-05'
    AND order_status IN ('已完成','已收货','已发货','已付款')
  GROUP BY user_id, product_id
  HAVING COUNT(*) > 1
) t;

-- 2. 画像区分度：会员等级 / 性别 / 年龄段的客单价极差
WITH d AS (
  SELECT u.member_level, u.gender,
         CASE WHEN u.age <= 24 THEN '<=24'
              WHEN u.age <= 34 THEN '25-34'
              WHEN u.age <= 44 THEN '35-44'
              ELSE '45+' END AS age_band,
         o.actual_payment
  FROM fact_orders o
  JOIN dim_users u ON u.user_id = o.user_id
  WHERE o.order_date BETWEEN @start AND '2026-03-05'
    AND o.order_status IN ('已完成','已收货','已发货','已付款')
),
agg AS (
  SELECT 'member_level' AS dim, member_level AS lvl, AVG(actual_payment) AS aov FROM d GROUP BY member_level
  UNION ALL SELECT 'gender', gender, AVG(actual_payment) FROM d GROUP BY gender
  UNION ALL SELECT 'age_band', age_band, AVG(actual_payment) FROM d GROUP BY age_band
)
SELECT dim,
       ROUND(100 * (MAX(aov) / MIN(aov) - 1), 2) AS aov_spread_pct
FROM agg
GROUP BY dim;

-- 3. RFM 八分类（分位阈值：R P50、F P60、M P60）
WITH eligible AS (
  SELECT user_id FROM dim_users
  WHERE registration_date <= DATE_SUB(@ref, INTERVAL 180 DAY)
),
win AS (
  SELECT o.user_id,
         DATEDIFF(@ref, MAX(o.order_date)) AS recency,
         COUNT(DISTINCT o.order_id) AS frequency,
         SUM(o.actual_payment) AS monetary
  FROM fact_orders o
  JOIN eligible e ON e.user_id = o.user_id
  WHERE o.order_date >= @start AND o.order_date < @ref
    AND o.order_status IN ('已完成','已收货','已发货','已付款')
  GROUP BY o.user_id
),
full_rfm AS (
  SELECT e.user_id,
         COALESCE(w.recency, 180) AS recency,
         COALESCE(w.frequency, 0) AS frequency,
         COALESCE(w.monetary, 0) AS monetary
  FROM eligible e LEFT JOIN win w ON w.user_id = e.user_id
),
ranked AS (
  SELECT recency, frequency, monetary,
         ROW_NUMBER() OVER (ORDER BY recency)   AS rn_r,
         ROW_NUMBER() OVER (ORDER BY frequency) AS rn_f,
         ROW_NUMBER() OVER (ORDER BY monetary)  AS rn_m,
         COUNT(*) OVER () AS n
  FROM full_rfm
),
th AS (
  SELECT
    MAX(CASE WHEN rn_r = CEIL(0.50 * n) THEN recency END)   AS r_cut,
    MAX(CASE WHEN rn_f = CEIL(0.60 * n) THEN frequency END) AS f_cut,
    MAX(CASE WHEN rn_m = CEIL(0.60 * n) THEN monetary END)  AS m_cut
  FROM ranked
),
tagged AS (
  SELECT f.*,
         CASE WHEN f.recency <= t.r_cut THEN 2 ELSE 1 END AS r_lv,
         CASE WHEN f.frequency >= t.f_cut THEN 2 ELSE 1 END AS f_lv,
         CASE WHEN f.monetary >= t.m_cut THEN 2 ELSE 1 END AS m_lv
  FROM full_rfm f CROSS JOIN th t
)
SELECT
  CONCAT('R', r_lv, 'F', f_lv, 'M', m_lv) AS rfm_code,
  COUNT(*) AS users,
  ROUND(100 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS user_share_pct,
  ROUND(SUM(monetary), 2) AS gmv,
  ROUND(100 * SUM(monetary) / SUM(SUM(monetary)) OVER (), 2) AS gmv_share_pct
FROM tagged
GROUP BY r_lv, f_lv, m_lv
ORDER BY gmv DESC;
