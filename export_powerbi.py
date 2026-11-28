"""Exports a clean star schema to CSV for Power BI: python export_powerbi.py  ->  powerbi_export/*.csv
In Power BI Desktop: Get Data > Folder (or Text/CSV), load all files, then relate fact_sales to the dim_ tables on the *_id columns."""
import os, sqlite3, pandas as pd
from settings import DB_PATH
H = os.path.dirname(os.path.abspath(__file__))
out = os.path.join(H, "powerbi_export")
os.makedirs(out, exist_ok=True)
c = sqlite3.connect(DB_PATH)
Q = {"fact_sales": """SELECT oi.id order_item_id, oi.order_id, date(o.created_at) date, o.customer_id, oi.product_id, oi.vendor_id, oi.quantity, oi.unit_price, oi.quantity*oi.unit_price revenue,
        oi.quantity*(oi.unit_price-p.cost) profit, o.status, o.payment_method, o.ship_city, o.ship_state, CAST(strftime('%H',o.created_at) AS INT) order_hour,
        (SELECT 1 FROM returns r WHERE r.order_item_id=oi.id) is_returned FROM order_items oi JOIN orders o ON o.id=oi.order_id JOIN products p ON p.id=oi.product_id""",
     "dim_product": "SELECT p.id product_id, p.name, p.brand, p.ptype product_type, c.name category, p.mrp, p.price, p.cost, p.stock FROM products p JOIN categories c ON c.id=p.category_id",
     "dim_vendor": "SELECT id vendor_id, shop_name, status, commission_rate FROM vendors", "dim_customer": "SELECT id customer_id, name, city, state, date(created_at) joined FROM users WHERE role='customer'",
     "fact_reviews": "SELECT product_id, customer_id, rating, comment, date(created_at) date FROM reviews", "fact_returns": "SELECT r.*, oi.product_id, oi.vendor_id FROM returns r JOIN order_items oi ON oi.id=r.order_item_id",
     "fact_funnel": "SELECT month, product_id, views, cart_adds, orders FROM product_funnel"}
for k, q in Q.items():
    d = pd.read_sql_query(q, c)
    d.to_csv(os.path.join(out, k + ".csv"), index=False)
    print(f"{k:14}{len(d):>8} rows")
d = pd.DataFrame({"date": pd.date_range(pd.read_sql_query("SELECT MIN(date(created_at)) d FROM orders", c).d[0], periods=420)})
d["year"] = d.date.dt.year
d["month"] = d.date.dt.month
d["month_name"] = d.date.dt.strftime("%b")
d["weekday"] = d.date.dt.day_name()
d["is_weekend"] = d.date.dt.dayofweek >= 5
d.to_csv(os.path.join(out, "dim_date.csv"), index=False)
print("dim_date       written")
