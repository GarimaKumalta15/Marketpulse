-- MarketPulse: analytical SQL (SQLite). Run with: sqlite3 marketplace.db < sql/analysis_queries.sql

-- Q1  Monthly GMV and month-on-month growth (window function LAG)
WITH m AS (SELECT strftime('%Y-%m',o.created_at) month, SUM(oi.quantity*oi.unit_price) gmv FROM orders o JOIN order_items oi ON oi.order_id=o.id WHERE o.status!='cancelled' GROUP BY month)
SELECT month, ROUND(gmv) gmv, ROUND(100.0*(gmv-LAG(gmv) OVER (ORDER BY month))/LAG(gmv) OVER (ORDER BY month),1) mom_growth_pct FROM m;

-- Q2  Top 10 products by revenue with category rank (RANK + PARTITION)
SELECT * FROM (SELECT c.name category, p.name product, SUM(oi.quantity*oi.unit_price) revenue, RANK() OVER (PARTITION BY c.name ORDER BY SUM(oi.quantity*oi.unit_price) DESC) rank_in_category
  FROM order_items oi JOIN products p ON p.id=oi.product_id JOIN categories c ON c.id=p.category_id JOIN orders o ON o.id=oi.order_id WHERE o.status!='cancelled' GROUP BY p.id) WHERE rank_in_category<=3 ORDER BY category, rank_in_category;

-- Q3  Seller leaderboard: revenue, commission, share of GMV
SELECT v.shop_name, ROUND(SUM(oi.quantity*oi.unit_price)) revenue, ROUND(SUM(oi.quantity*oi.unit_price)*v.commission_rate/100) commission,
  ROUND(100.0*SUM(oi.quantity*oi.unit_price)/SUM(SUM(oi.quantity*oi.unit_price)) OVER (),1) gmv_share_pct
FROM order_items oi JOIN vendors v ON v.id=oi.vendor_id JOIN orders o ON o.id=oi.order_id WHERE o.status!='cancelled' GROUP BY v.id ORDER BY revenue DESC;

-- Q4  Category profit margin
SELECT c.name category, ROUND(SUM(oi.quantity*(oi.unit_price-p.cost))) profit, ROUND(100.0*SUM(oi.quantity*(oi.unit_price-p.cost))/SUM(oi.quantity*oi.unit_price),1) margin_pct
FROM order_items oi JOIN products p ON p.id=oi.product_id JOIN categories c ON c.id=p.category_id GROUP BY c.id ORDER BY profit DESC;

-- Q5  Repeat purchase rate
SELECT ROUND(100.0*SUM(n>1)/COUNT(*),1) repeat_rate_pct FROM (SELECT customer_id, COUNT(*) n FROM orders WHERE status!='cancelled' GROUP BY customer_id);

-- Q6  Cohort retention (first-order month vs later activity)
WITH f AS (SELECT customer_id, MIN(strftime('%Y-%m',created_at)) cohort FROM orders WHERE status!='cancelled' GROUP BY customer_id),
 a AS (SELECT DISTINCT customer_id, strftime('%Y-%m',created_at) m FROM orders WHERE status!='cancelled')
SELECT f.cohort, COUNT(DISTINCT f.customer_id) cohort_size,
  (CAST(substr(a.m,1,4) AS INT)*12+CAST(substr(a.m,6,2) AS INT))-(CAST(substr(f.cohort,1,4) AS INT)*12+CAST(substr(f.cohort,6,2) AS INT)) months_since, COUNT(DISTINCT a.customer_id) active
FROM f JOIN a USING(customer_id) GROUP BY f.cohort, months_since ORDER BY f.cohort, months_since;

-- Q7  RFM raw scores with NTILE (the SQL version of the K-Means segmentation)
WITH r AS (SELECT customer_id, julianday('now')-julianday(MAX(created_at)) recency, COUNT(*) frequency, SUM(total_amount) monetary FROM orders WHERE status!='cancelled' GROUP BY customer_id)
SELECT customer_id, NTILE(5) OVER (ORDER BY recency DESC) r_score, NTILE(5) OVER (ORDER BY frequency) f_score, NTILE(5) OVER (ORDER BY monetary) m_score FROM r LIMIT 20;

-- Q8  Pareto / ABC: cumulative revenue share of products
WITH p AS (SELECT product_id, SUM(quantity*unit_price) rev FROM order_items GROUP BY product_id)
SELECT product_id, ROUND(rev) rev, ROUND(100.0*SUM(rev) OVER (ORDER BY rev DESC)/SUM(rev) OVER (),1) cum_pct FROM p ORDER BY rev DESC LIMIT 30;

-- Q9  Return rate by seller and category
SELECT v.shop_name, c.name category, COUNT(oi.id) items, COUNT(rt.id) returns, ROUND(100.0*COUNT(rt.id)/COUNT(oi.id),1) return_pct
FROM order_items oi JOIN vendors v ON v.id=oi.vendor_id JOIN products p ON p.id=oi.product_id JOIN categories c ON c.id=p.category_id LEFT JOIN returns rt ON rt.order_item_id=oi.id GROUP BY v.id, c.id HAVING items>100 ORDER BY return_pct DESC LIMIT 15;

-- Q10 Market basket: product-type pairs bought together (self join)
SELECT a.ptype item_a, b.ptype item_b, COUNT(DISTINCT a.order_id) orders_together
FROM (SELECT oi.order_id, p.ptype FROM order_items oi JOIN products p ON p.id=oi.product_id) a JOIN (SELECT oi.order_id, p.ptype FROM order_items oi JOIN products p ON p.id=oi.product_id) b ON a.order_id=b.order_id AND a.ptype<b.ptype
GROUP BY a.ptype, b.ptype ORDER BY orders_together DESC LIMIT 10;

-- Q11 Cancellation rate by payment method
SELECT payment_method, COUNT(*) orders, ROUND(100.0*SUM(status='cancelled')/COUNT(*),1) cancel_pct, ROUND(AVG(total_amount)) aov FROM orders GROUP BY payment_method;

-- Q12 Hourly demand pattern
SELECT CAST(strftime('%H',created_at) AS INT) hour, COUNT(*) orders FROM orders WHERE status!='cancelled' GROUP BY hour ORDER BY hour;

-- Q13 Delivery performance by seller (days from order to delivery)
SELECT v.shop_name, ROUND(AVG(julianday(o.delivered_at)-julianday(o.created_at)),1) avg_days FROM orders o JOIN order_items oi ON oi.order_id=o.id JOIN vendors v ON v.id=oi.vendor_id WHERE o.status='delivered' GROUP BY v.id ORDER BY avg_days DESC;

-- Q14 Browse-to-buy conversion by category
SELECT c.name, SUM(f.views) views, SUM(f.cart_adds) carts, SUM(f.orders) orders, ROUND(100.0*SUM(f.orders)/SUM(f.views),2) conversion_pct
FROM product_funnel f JOIN products p ON p.id=f.product_id JOIN categories c ON c.id=p.category_id GROUP BY c.id ORDER BY conversion_pct DESC;

-- Q15 Running total of revenue
SELECT day, ROUND(SUM(rev) OVER (ORDER BY day)) running_revenue FROM (SELECT date(created_at) day, SUM(total_amount) rev FROM orders WHERE status!='cancelled' GROUP BY day) ORDER BY day DESC LIMIT 30;
