-- 经营总览与收入结构（MySQL 8.0，只读）
-- 口径：成交 = 已完成/已收货/已发货/已付款；GMV = SUM(actual_payment)
--       退款单 = 已退款；退款率 = 退款单 / (成交单 + 退款单)

SET @begin = '2025-09-06';
SET @end   = '2026-03-05';

-- 1. 六表体量
SELECT 'fact_orders' AS tbl, COUNT(*) AS rows_cnt FROM fact_orders
UNION ALL SELECT 'user_behaviors',      COUNT(*) FROM user_behaviors
UNION ALL SELECT 'dim_users',           COUNT(*) FROM dim_users
UNION ALL SELECT 'dim_products',        COUNT(*) FROM dim_products
UNION ALL SELECT 'dim_product_features',COUNT(*) FROM dim_product_features
UNION ALL SELECT 'user_features',       COUNT(*) FROM user_features;

-- 2. 应付与实付的差额（检查是否误用 total_amount）
SELECT
  ROUND(SUM(total_amount), 2)    AS payable_amount,
  ROUND(SUM(actual_payment), 2)  AS paid_amount,
  ROUND(SUM(total_amount - actual_payment), 2) AS discount_gap,
  ROUND(100 * SUM(total_amount - actual_payment) / SUM(total_amount), 2) AS gap_pct
FROM fact_orders
WHERE order_date BETWEEN @begin AND @end
  AND order_status IN ('已完成','已收货','已发货','已付款');

-- 3. 大盘指标
WITH kpi AS (
  SELECT
    SUM(actual_payment) AS gmv,
    COUNT(*) AS deal_orders,
    SUM(quantity) AS units,
    COUNT(DISTINCT user_id) AS buyers
  FROM fact_orders
  WHERE order_date BETWEEN @begin AND @end
    AND order_status IN ('已完成','已收货','已发货','已付款')
),
ret AS (
  SELECT COUNT(*) AS refund_orders
  FROM fact_orders
  WHERE order_date BETWEEN @begin AND @end
    AND order_status = '已退款'
)
SELECT
  ROUND(k.gmv, 2) AS gmv,
  k.deal_orders,
  k.units,
  ROUND(k.gmv / k.deal_orders, 2) AS aov,
  ROUND(k.gmv / k.units, 2) AS unit_price,
  ROUND(k.units / k.deal_orders, 2) AS units_per_order,
  k.buyers,
  r.refund_orders,
  ROUND(100 * r.refund_orders / (k.deal_orders + r.refund_orders), 2) AS refund_rate_pct
FROM kpi k CROSS JOIN ret r;

-- 4. 品类收入与订单贡献
WITH c AS (
  SELECT
    p.category,
    SUM(o.actual_payment) AS gmv,
    COUNT(*) AS orders
  FROM fact_orders o
  JOIN dim_products p ON p.product_id = o.product_id
  WHERE o.order_date BETWEEN @begin AND @end
    AND o.order_status IN ('已完成','已收货','已发货','已付款')
  GROUP BY p.category
)
SELECT
  category,
  ROUND(gmv, 2) AS gmv,
  ROUND(100 * gmv / SUM(gmv) OVER (), 2) AS gmv_share_pct,
  orders,
  ROUND(100 * orders / SUM(orders) OVER (), 2) AS order_share_pct,
  ROUND(100 * SUM(gmv) OVER (ORDER BY gmv DESC) / SUM(gmv) OVER (), 2) AS cum_gmv_pct,
  ROUND(gmv / orders, 2) AS aov
FROM c
ORDER BY gmv DESC;
