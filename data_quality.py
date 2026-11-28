"""Data-quality audit for the marketplace database (an analyst's first step before trusting any dashboard).
Run from the command line:  python data_quality.py      or open  Admin > Data quality."""
import sqlite3
from datetime import datetime
import numpy as np, pandas as pd
from settings import DB_PATH as DB, meta
import analytics as an

def _one(con, sql, args=()):
    return con.execute(sql, args).fetchone()[0]

def run():
    """Return a list of check results: area, check, count of affected rows, status (PASS/WARN/FAIL/INFO) and why it matters."""
    con = sqlite3.connect(DB)
    res = []
    def add(area, check, count, level, detail, info=False):
        res.append(dict(area=area, check=check, count=int(count), status="INFO" if info else ("PASS" if count == 0 else level), detail=detail))
    orphan = lambda child, col, parent: _one(con, f"SELECT COUNT(*) FROM {child} c LEFT JOIN {parent} p ON p.id=c.{col} WHERE p.id IS NULL")
    add("Integrity", "Order items whose order does not exist", orphan("order_items", "order_id", "orders"), "FAIL", "Orphan rows break joins and silently drop revenue.")
    add("Integrity", "Order items whose product does not exist", orphan("order_items", "product_id", "products"), "FAIL", "Revenue cannot be attributed to a product or category.")
    add("Integrity", "Order items whose seller does not exist", orphan("order_items", "vendor_id", "vendors"), "FAIL", "Seller scorecards and commission would be wrong.")
    add("Integrity", "Orders whose customer does not exist", orphan("orders", "customer_id", "users"), "FAIL", "Customer metrics (RFM, cohorts) would be wrong.")
    add("Integrity", "Reviews whose product does not exist", orphan("reviews", "product_id", "products"), "FAIL", "Ratings cannot be linked to products.")
    add("Duplicates", "Products appearing on two lines of the same order", _one(con, "SELECT COUNT(*) FROM (SELECT 1 FROM order_items GROUP BY order_id, product_id HAVING COUNT(*)>1)"), "WARN", "Merge them (sum quantities) or confirm they are legitimate, otherwise item counts are inflated.")
    add("Validity", "Order lines with a non-positive price or quantity", _one(con, "SELECT COUNT(*) FROM order_items WHERE unit_price<=0 OR quantity<=0"), "FAIL", "Negative or zero values distort revenue and averages.")
    add("Validity", "Products priced above their MRP", _one(con, "SELECT COUNT(*) FROM products WHERE price>mrp"), "WARN", "Discount percentages would be negative.")
    add("Validity", "Ratings outside 1 to 5", _one(con, "SELECT COUNT(*) FROM reviews WHERE rating<1 OR rating>5"), "FAIL", "Average ratings would be wrong.")
    add("Validity", "Orders with an unknown status", _one(con, "SELECT COUNT(*) FROM orders WHERE status NOT IN ('placed','shipped','delivered','cancelled')"), "FAIL", "Status-based filters would silently exclude them.")
    add("Time", "Orders delivered before they were placed", _one(con, "SELECT COUNT(*) FROM orders WHERE delivered_at IS NOT NULL AND delivered_at < created_at"), "FAIL", "Delivery-time metrics would be negative.")
    add("Time", "Delivered orders with no delivery date", _one(con, "SELECT COUNT(*) FROM orders WHERE status='delivered' AND delivered_at IS NULL"), "WARN", "These orders drop out of delivery-time analysis.")
    add("Time", "Orders dated in the future", _one(con, "SELECT COUNT(*) FROM orders WHERE created_at > ?", (datetime.now().isoformat(sep=" ", timespec="seconds"),)), "FAIL", "Usually a timezone or parsing error.")
    add("Consistency", "Orders whose total differs from the sum of their lines", _one(con, "SELECT COUNT(*) FROM orders o JOIN (SELECT order_id, SUM(quantity*unit_price) s FROM order_items GROUP BY order_id) t ON t.order_id=o.id WHERE ABS(o.total_amount-t.s)>1"), "WARN", "Check for shipping, discounts or partial refunds stored in one place only.")
    add("Consistency", "Orders that have no items", _one(con, "SELECT COUNT(*) FROM orders o LEFT JOIN order_items oi ON oi.order_id=o.id WHERE oi.id IS NULL"), "WARN", "Empty orders inflate order counts and deflate average order value.")
    d = pd.read_sql_query("SELECT date(created_at) d FROM orders", con).d.dropna()
    if len(d):
        missing = len(set(pd.date_range(d.min(), d.max()).strftime("%Y-%m-%d")) - set(d))
        add("Coverage", "Calendar days with no orders at all", missing, "WARN", "Outages or missing data extracts; they bias trend and forecast models.")
    totals = pd.read_sql_query("SELECT SUM(quantity*unit_price) t FROM order_items GROUP BY order_id", con).t
    if len(totals):
        q1, q3 = totals.quantile([.25, .75])
        add("Outliers", "Order totals above Q3 + 3 x IQR", int((totals > q3 + 3 * (q3 - q1)).sum()), "WARN", "Large baskets may be genuine (bulk buyers) or fraud. Review before removing.", info=True)
    n_users = _one(con, "SELECT COUNT(*) FROM users WHERE role='customer'")
    no_order = _one(con, "SELECT COUNT(*) FROM users u WHERE role='customer' AND NOT EXISTS (SELECT 1 FROM orders o WHERE o.customer_id=u.id)")
    add("Profile", f"Customers who never ordered ({no_order/max(n_users,1)*100:.0f}% of customers)", no_order, "INFO", "Expected for sign-ups; exclude from customer-level averages.", info=True)
    add("Profile", "Products that were never sold", _one(con, "SELECT COUNT(*) FROM products p WHERE NOT EXISTS (SELECT 1 FROM order_items oi WHERE oi.product_id=p.id)"), "INFO", "Dead stock candidates; excluded from Pareto analysis.", info=True)
    add("Profile", "Sellers with no sales", _one(con, "SELECT COUNT(*) FROM vendors v WHERE NOT EXISTS (SELECT 1 FROM order_items oi WHERE oi.vendor_id=v.id)"), "INFO", "New or pending sellers.", info=True)
    ds = meta("dataset", "synthetic")
    if ds == "synthetic":
        add("Provenance", "Dataset is SYNTHETIC (generated by generate_data.py)", 1, "INFO", "A clean result here shows the generator is consistent, not that real-world data would be this clean. Never present these numbers as real business findings.", info=True)
    else:
        add("Provenance", f"Dataset: {ds}; unit cost is ASSUMED (75% of price) and stock is a placeholder", 1, "INFO", "Margin and profit metrics are illustrative. Revenue, orders, customers, delivery and reviews are from the source data.", info=True)
    con.close()
    return res

@an.cached
def page(vendor=None):
    res = run()
    df = pd.DataFrame(res)
    sc = df[df.status != "INFO"]
    npass, nwarn, nfail = (sc.status == "PASS").sum(), (sc.status == "WARN").sum(), (sc.status == "FAIL").sum()
    score = npass / max(len(sc), 1) * 100
    con = sqlite3.connect(DB)
    counts = [[t, f"{_one(con, f'SELECT COUNT(*) FROM {t}'):,}"] for t in ("users", "vendors", "categories", "products", "orders", "order_items", "reviews", "returns", "wishlist", "product_funnel")]
    nulls = []
    for t in ("orders", "products", "reviews", "users"):
        x = pd.read_sql_query(f"SELECT * FROM {t}", con)
        for col in x.columns:
            pct = (x[col].isna() | (x[col].astype(str).str.strip() == "")).mean() * 100
            if pct > 0:
                nulls.append([t, col, f"{pct:.1f}%"])
    con.close()
    bad = df[df.status.isin(["FAIL", "WARN"])]
    ins = [f"{r.check}: {r.count:,} rows. {r.detail}" for r in bad.itertuples()][:7] or [f"All {len(sc)} checks passed. This is a clean bill of health for joins, time logic and value ranges."]
    ins += [r.detail for r in df[df.area == "Provenance"].itertuples()]
    ins.append("Workflow: run these checks first, fix or document each issue, only then build dashboards. Record what you changed so results can be reproduced.")
    badge = {"PASS": "PASS", "WARN": "WARN", "FAIL": "FAIL", "INFO": "info"}
    return dict(kpis=[("Quality score", f"{score:.0f}%", f"{npass} of {len(sc)} checks passed"), ("Failed", str(nfail), "must fix"), ("Warnings", str(nwarn), "review"), ("Information", str((df.status == 'INFO').sum()), "context")], insights=ins,
                charts=[an.ch("q1", "Check results", "doughnut", ["PASS", "WARN", "FAIL"], [an.ds("Checks", [int(npass), int(nwarn), int(nfail)])])],
                tables=[an.tb("All checks", ["Area", "Check", "Result", "Rows affected", "Why it matters"], [[r.area, r.check, badge[r.status], f"{r.count:,}", r.detail] for r in df.itertuples()], 2),
                        an.tb("Row counts", ["Table", "Rows"], counts, 1), an.tb("Columns with missing values", ["Table", "Column", "Missing"], nulls or [["-", "No missing values", "0%"]], 1, note="Blank text counts as missing. Delivery dates are legitimately empty for undelivered orders.")])

if __name__ == "__main__":
    for r in run():
        print(f"{r['status']:5} {r['area']:12} {r['count']:>8,}  {r['check']}")
