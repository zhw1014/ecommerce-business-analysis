-- 商品诊断：双榜、价格带、退款排查（MySQL 8.0，只读）
-- 口径与 01_overview.sql 一致；价格带按 dim_products.price 划分

SET @begin = '2025-09-06';
SET @end   = '2026-03-05';

-- 1. 销量榜 TOP10
SELECT
  o.product_id, p.product_name, p.category, p.price,
  SUM(o.quantity) AS units,
  ROUND(SUM(o.actual_payment), 2) AS gmv
FROM fact_orders o
JOIN dim_products p ON p.product_id = o.product_id
WHERE o.order_date BETWEEN @begin AND @end
  AND o.order_status IN ('已完成','已收货','已发货','已付款')
GROUP BY o.product_id, p.product_name, p.category, p.price
ORDER BY units DESC, gmv DESC
LIMIT 10;

-- 2. 销售额榜 TOP10
SELECT
  o.product_id, p.product_name, p.category, p.price,
  SUM(o.quantity) AS units,
  ROUND(SUM(o.actual_payment), 2) AS gmv
FROM fact_orders o
JOIN dim_products p ON p.product_id = o.product_id
WHERE o.order_date BETWEEN @begin AND @end
  AND o.order_status IN ('已完成','已收货','已发货','已付款')
GROUP BY o.product_id, p.product_name, p.category, p.price
ORDER BY gmv DESC
LIMIT 10;

-- 3. 价格带：订单占比、GMV 占比与退款率
WITH base AS (
  SELECT
    CASE
      WHEN p.price < 600  THEN '0-600'
      WHEN p.price < 1500 THEN '600-1500'
      WHEN p.price < 3000 THEN '1500-3000'
      WHEN p.price < 6000 THEN '3000-6000'
      ELSE '6000+'
    END AS band,
    o.order_status,
    o.actual_payment
  FROM fact_orders o
  JOIN dim_products p ON p.product_id = o.product_id
  WHERE o.order_date BETWEEN @begin AND @end
    AND o.order_status IN ('已完成','已收货','已发货','已付款','已退款')
)
SELECT
  band,
  SUM(order_status <> '已退款') AS deal_orders,
  ROUND(100 * SUM(order_status <> '已退款') / SUM(SUM(order_status <> '已退款')) OVER (), 2) AS order_share_pct,
  ROUND(SUM(CASE WHEN order_status <> '已退款' THEN actual_payment ELSE 0 END), 2) AS gmv,
  ROUND(100 * SUM(CASE WHEN order_status <> '已退款' THEN actual_payment ELSE 0 END)
        / SUM(SUM(CASE WHEN order_status <> '已退款' THEN actual_payment ELSE 0 END)) OVER (), 2) AS gmv_share_pct,
  SUM(order_status = '已退款') AS refund_orders,
  ROUND(100 * SUM(order_status = '已退款') / COUNT(*), 2) AS refund_rate_pct
FROM base
GROUP BY band
ORDER BY FIELD(band, '0-600','600-1500','1500-3000','3000-6000','6000+');

-- 4. 退款排查清单：成交单数不低于均值，且退款率高于全站 1.2 倍
WITH per_product AS (
  SELECT
    o.product_id,
    p.product_name,
    SUM(o.order_status <> '已退款') AS deal_orders,
    SUM(o.order_status = '已退款') AS refund_orders
  FROM fact_orders o
  JOIN dim_products p ON p.product_id = o.product_id
  WHERE o.order_date BETWEEN @begin AND @end
    AND o.order_status IN ('已完成','已收货','已发货','已付款','已退款')
  GROUP BY o.product_id, p.product_name
)
SELECT
  product_id, product_name, deal_orders, refund_orders,
  ROUND(100 * refund_orders / (deal_orders + refund_orders), 2) AS refund_rate_pct
FROM per_product
WHERE deal_orders >= (SELECT AVG(deal_orders) FROM per_product WHERE deal_orders > 0)
  AND refund_orders / (deal_orders + refund_orders) >= 1.2 * 0.0383
ORDER BY refund_orders DESC, refund_rate_pct DESC;
