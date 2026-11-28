"""Import the REAL public Olist Brazilian e-commerce dataset (about 100k orders, a multi-seller marketplace) into MarketPulse.

1. Download from https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce and unzip the CSV files into a folder.
2. python import_olist.py --folder path\\to\\olist_csvs
3. Windows (cmd):   set MARKETPULSE_DB=marketplace_olist.db   then   python app.py
   (PowerShell:     $env:MARKETPULSE_DB="marketplace_olist.db")

What is mapped: sellers -> vendors, product categories -> categories/product types, orders, order items (one row per product per order),
payment type, delivery dates and review scores. Currency is Brazilian real (R$).
Assumptions (stored in the `meta` table and shown on the Data quality page): Olist has no product names, brands, MRP, unit cost, stock or returns, so
names are generated from the category, MRP = price, unit cost = 75% of price and stock = 100. Profit and margin are therefore illustrative; revenue, orders,
customers, delivery time and reviews are real. To keep recommenders fast, only the top --max-products products by units sold are kept (default 1500)."""
import argparse, os, sys, sqlite3
import numpy as np, pandas as pd
from werkzeug.security import generate_password_hash
HERE = os.path.dirname(os.path.abspath(__file__))
FILES = dict(customers="olist_customers_dataset.csv", orders="olist_orders_dataset.csv", items="olist_order_items_dataset.csv", pay="olist_order_payments_dataset.csv",
             reviews="olist_order_reviews_dataset.csv", products="olist_products_dataset.csv", sellers="olist_sellers_dataset.csv", trans="product_category_name_translation.csv")
STATUS = {"delivered": "delivered", "shipped": "shipped", "canceled": "cancelled", "unavailable": "cancelled"}      # everything else (created, approved, invoiced, processing) -> placed
PAY = {"credit_card": "Card", "boleto": "Boleto", "voucher": "Voucher", "debit_card": "Debit card"}
def title(s):
    return str(s).replace("_", " ").title()
def ts(x):
    return x.dt.strftime("%Y-%m-%d %H:%M:%S")

def main(argv=None):
    ap = argparse.ArgumentParser(description="Import the Olist dataset into a MarketPulse database")
    ap.add_argument("--folder", required=True)
    ap.add_argument("--out", default=os.path.join(HERE, "marketplace_olist.db"))
    ap.add_argument("--max-products", type=int, default=1500)
    ap.add_argument("--from-date", default="2017-01-01")
    ap.add_argument("--to-date", default="2018-08-31")
    a = ap.parse_args(argv)
    missing = [f for f in FILES.values() if not os.path.exists(os.path.join(a.folder, f))]
    if missing:
        sys.exit("Missing files in %s:\n  %s\nDownload the dataset from https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce and unzip it into that folder." % (a.folder, "\n  ".join(missing)))
    rd = lambda k, **kw: pd.read_csv(os.path.join(a.folder, FILES[k]), **kw)
    orders = rd("orders", usecols=["order_id", "customer_id", "order_status", "order_purchase_timestamp", "order_delivered_customer_date"], parse_dates=["order_purchase_timestamp", "order_delivered_customer_date"])
    orders = orders[(orders.order_purchase_timestamp >= a.from_date) & (orders.order_purchase_timestamp < pd.Timestamp(a.to_date) + pd.Timedelta(days=1))]
    items = rd("items", usecols=["order_id", "product_id", "seller_id", "price"])
    items = items[items.order_id.isin(orders.order_id)]
    lines = items.groupby(["order_id", "product_id", "seller_id"]).agg(qty=("price", "size"), price=("price", "mean")).reset_index()          # one row per product per order
    keep = lines.groupby("product_id").qty.sum().nlargest(a.max_products).index
    lines = lines[lines.product_id.isin(keep)]
    prod = rd("products", usecols=["product_id", "product_category_name"])
    prod = prod[prod.product_id.isin(keep)]
    tr = rd("trans")
    prod["cat"] = prod.product_category_name.map(dict(zip(tr.product_category_name, tr.product_category_name_english))).fillna(prod.product_category_name).fillna("unknown").map(title)
    prod = prod.merge(lines.groupby("product_id").agg(price=("price", "median"), seller=("seller_id", lambda s: s.mode().iloc[0])).reset_index(), on="product_id")
    lines = lines[lines.product_id.isin(prod.product_id)]
    orders = orders[orders.order_id.isin(lines.order_id)].copy()
    cust = rd("customers", usecols=["customer_id", "customer_unique_id", "customer_city", "customer_state"]).set_index("customer_id")
    orders = orders.join(cust, on="customer_id").sort_values("order_purchase_timestamp")
    start = ts(orders.order_purchase_timestamp).iloc[0]
    # ---- ids
    sellers = lines.seller_id.unique()
    sel = rd("sellers", usecols=["seller_id", "seller_city"]).set_index("seller_id").seller_city.to_dict()
    uniq = orders.groupby("customer_unique_id").agg(first=("order_purchase_timestamp", "min"), n=("order_id", "size"), city=("customer_city", "first"), state=("customer_state", "first"))
    sid = {s: 2 + i for i, s in enumerate(sellers)}
    vid = {s: 1 + i for i, s in enumerate(sellers)}
    cid = {u: 2 + len(sellers) + i for i, u in enumerate(uniq.index)}
    cats = sorted(prod.cat.unique())
    catid = {c: i + 1 for i, c in enumerate(cats)}
    pid = {p: i + 1 for i, p in enumerate(prod.product_id)}
    oid = {o: i + 1 for i, o in enumerate(orders.order_id)}
    rev_by_seller = lines.assign(r=lines.qty * lines.price).groupby("seller_id").r.sum()
    top_seller = rev_by_seller.idxmax()
    demo = uniq.n.idxmax()
    ph = {k: generate_password_hash(v) for k, v in dict(a="admin123", s="seller123", c="demo123").items()}
    if os.path.exists(a.out):
        os.remove(a.out)
    con = sqlite3.connect(a.out)
    con.executescript(open(os.path.join(HERE, "sql", "schema.sql")).read())
    users = [(1, "Platform Admin", "admin@marketpulse.in", ph["a"], "admin", None, None, start)]
    users += [(sid[s], f"Seller {s[:6]}", "seller1@marketpulse.in" if s == top_seller else f"seller_{s[:8]}@olist.demo", ph["s"], "vendor", sel.get(s, ""), "", start) for s in sellers]
    users += [(cid[u], f"Customer {u[:6]}", "demo@customer.in" if u == demo else f"{u[:12]}@olist.demo", ph["c"], "customer", r.city, r.state, r.first.strftime("%Y-%m-%d %H:%M:%S")) for u, r in uniq.iterrows()]
    con.executemany("INSERT INTO users(id,name,email,password,role,city,state,created_at) VALUES(?,?,?,?,?,?,?,?)", users)
    con.executemany("INSERT INTO vendors(id,user_id,shop_name,description,status,commission_rate,created_at) VALUES(?,?,?,?,?,?,?)", [(vid[s], sid[s], f"Seller {s[:6]} ({sel.get(s, 'BR')})", "Seller on the Olist marketplace.", "approved", 10, start) for s in sellers])
    con.executemany("INSERT INTO categories(id,name) VALUES(?,?)", [(i, c) for c, i in catid.items()])
    con.executemany("INSERT INTO products(id,vendor_id,category_id,ptype,brand,name,description,specs,color,mrp,price,cost,stock,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    [(pid[r.product_id], vid[r.seller], catid[r.cat], r.cat, "Marketplace", f"{r.cat} #{r.product_id[:6]}", f"{r.cat} product sold on the Olist marketplace.", "", "", round(r.price, 2), round(r.price, 2), round(r.price * .75, 2), 100, start) for r in prod.itertuples()])
    pay = rd("pay", usecols=["order_id", "payment_sequential", "payment_type"]).sort_values("payment_sequential").drop_duplicates("order_id").set_index("order_id").payment_type.map(PAY).fillna("Other")
    tot = lines.assign(t=lines.qty * lines.price).groupby("order_id").t.sum()
    con.executemany("INSERT INTO orders(id,customer_id,total_amount,status,payment_method,ship_city,ship_state,created_at,delivered_at) VALUES(?,?,?,?,?,?,?,?,?)",
                    [(oid[r.order_id], cid[r.customer_unique_id], round(tot[r.order_id], 2), STATUS.get(r.order_status, "placed"), pay.get(r.order_id, "Other"), r.customer_city, r.customer_state, r.order_purchase_timestamp.strftime("%Y-%m-%d %H:%M:%S"),
                      r.order_delivered_customer_date.strftime("%Y-%m-%d %H:%M:%S") if (r.order_status == "delivered" and pd.notna(r.order_delivered_customer_date)) else None) for r in orders.itertuples()])
    con.executemany("INSERT INTO order_items(order_id,product_id,vendor_id,quantity,unit_price) VALUES(?,?,?,?,?)", [(oid[r.order_id], pid[r.product_id], vid[r.seller_id], int(r.qty), round(r.price, 2)) for r in lines.itertuples()])
    rev = rd("reviews", usecols=["order_id", "review_score", "review_comment_message", "review_creation_date"], parse_dates=["review_creation_date"])
    rev = rev[rev.order_id.isin(oid)].sort_values("review_creation_date").drop_duplicates("order_id", keep="last")
    rl = lines.merge(rev, on="order_id")
    o2u = orders.set_index("order_id").customer_unique_id
    con.executemany("INSERT INTO reviews(product_id,customer_id,rating,comment,created_at) VALUES(?,?,?,?,?)", [(pid[r.product_id], cid[o2u[r.order_id]], int(r.review_score), "" if pd.isna(r.review_comment_message) else str(r.review_comment_message)[:400], str(r.review_creation_date)[:19]) for r in rl.itertuples()])
    con.executemany("INSERT INTO meta VALUES(?,?)", [("dataset", "olist"), ("currency", "R$"), ("cost_assumed", "0.75"), ("source", "https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce")])
    con.commit()
    for t in ("users", "vendors", "products", "orders", "order_items", "reviews"):
        print(f"{t:12}{con.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0]:>9,}")
    repeat = (uniq.n > 1).mean() * 100
    print(f"\nCustomers who ordered more than once: {repeat:.1f}% (typical for Olist: most customers buy once, so recommender evaluation needs care).")
    print(f"\nDone: {a.out}\nRun it:  set MARKETPULSE_DB={os.path.relpath(a.out)}   then   python app.py\nLogins: admin@marketpulse.in / admin123 | seller1@marketpulse.in / seller123 (top seller) | demo@customer.in / demo123 (most active customer)")
    con.close()
if __name__ == "__main__":
    main()
