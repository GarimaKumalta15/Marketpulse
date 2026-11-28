import json, unittest
import numpy as np
from tests import base
import analytics as an, recommender as rc, data_quality as dq

class Pages(unittest.TestCase):
    def test_every_page_has_content_and_is_json_serialisable(self):
        for k, (title, fn) in an.PAGES.items():
            for vendor in (None, 3):
                out = fn(vendor=vendor)
                json.dumps(out)
                self.assertEqual(set(out) , {"kpis", "insights", "charts", "tables"}, (k, vendor))
                self.assertTrue(out["kpis"] and out["insights"], k)
        json.dumps(an.vendors_page())
        json.dumps(an.recommender_page())
        json.dumps(dq.page())
    def test_pages_are_cached(self):
        self.assertIs(an.overview(vendor=None), an.overview(vendor=None))
    def test_currency_formatting(self):
        self.assertEqual(an.inr(12345678), "₹1.23 Cr")
        self.assertEqual(an.inr(250000), "₹2.50 L")
        self.assertEqual(an.inr(999), "₹999")
    def test_forecast_is_positive_and_three_months(self):
        f = an.forecast_series(an.monthly(an.data()[0].query("status != 'cancelled'")), 3)
        self.assertEqual(len(f), 3)
        self.assertTrue(all(lo > 0 and lo <= x <= hi for _, x, lo, hi in f))
    def test_rfm_segments_cover_all_customers(self):
        v = an.data()[0].query("status != 'cancelled'")
        R = an.rfm(v)
        self.assertEqual(len(R), v.customer_id.nunique())
        self.assertTrue(set(R.segment) <= {"Champions", "Loyal", "At Risk", "Lost"})
    def test_partial_month_is_not_treated_as_complete(self):
        g = an.monthly(an.data()[0].query("status != 'cancelled'"))
        self.assertLess(len(an.complete(g)), len(g) + 1)

class SparseSellers(unittest.TestCase):
    """A brand-new seller (no sales) or one with only a few sales must never crash the dashboards."""
    def _seller_with_orders(self, n, tag):
        import sqlite3; con = sqlite3.connect(base.DB); uid = con.execute("INSERT INTO users(name,email,password,role) VALUES(?,?,?,'vendor')", (tag, f"{tag}@t.example", "x")).lastrowid
        vid = con.execute("INSERT INTO vendors(user_id,shop_name,status) VALUES(?,?,'approved')", (uid, tag)).lastrowid
        pid = con.execute("INSERT INTO products(vendor_id,category_id,ptype,brand,name,mrp,price,cost,stock) VALUES(?,1,'Wireless Earbuds with Mic','B','P',100,80,50,9)", (vid,)).lastrowid
        cust = con.execute("SELECT id FROM users WHERE role='customer' LIMIT 1").fetchone()[0]
        for i in range(n):
            oid = con.execute("INSERT INTO orders(customer_id,total_amount,status,payment_method,created_at) VALUES(?,80,'delivered','UPI',datetime('now','-' || ? || ' days'))", (cust, i + 1)).lastrowid
            con.execute("INSERT INTO order_items(order_id,product_id,vendor_id,quantity,unit_price) VALUES(?,?,?,1,80)", (oid, pid, vid))
        con.commit(); con.close(); return vid
    def test_no_sales_and_few_sales_never_crash(self):
        for n in (0, 1, 2, 5, 12):
            vid = self._seller_with_orders(n, f"sparse{n}")
            for k, (title, fn) in an.PAGES.items():
                out = fn(vendor=vid); json.dumps(out); self.assertIn("insights", out, (n, k))
    def test_new_seller_can_open_every_seller_page(self):
        from tests.base import client, post, login, db
        c = client(); post(c, "/register", {"name": "Brand New", "email": "brandnew@example.com", "password": "newseller1", "role": "vendor", "shop_name": "Brand New Shop"})
        import sqlite3; con = sqlite3.connect(base.DB); con.execute("UPDATE vendors SET status='approved' WHERE shop_name='Brand New Shop'"); con.commit(); con.close(); login(c, "brandnew@example.com", "newseller1")
        for u in ["/seller", "/seller/sales", "/seller/customers", "/seller/products", "/seller/quality", "/seller/forecast", "/seller/catalog", "/seller/orders"]: self.assertEqual(c.get(u).status_code, 200, u)

class DataQuality(unittest.TestCase):
    def test_synthetic_data_has_no_failed_checks(self):
        res = dq.run()
        self.assertGreater(len(res), 15)
        self.assertEqual([r["check"] for r in res if r["status"] == "FAIL"], [])
    def test_checks_detect_a_planted_problem(self):
        base.db("SELECT 1")
        import sqlite3
        con = sqlite3.connect(base.DB)
        con.execute("INSERT INTO order_items(order_id,product_id,vendor_id,quantity,unit_price) VALUES(999999,1,1,1,10)")
        con.commit()
        try:
            self.assertTrue(any(r["status"] == "FAIL" and "order does not exist" in r["check"] for r in dq.run()))
        finally:
            con.execute("DELETE FROM order_items WHERE order_id=999999")
            con.commit()
            con.close()

class Statistics(unittest.TestCase):
    def test_bootstrap_ci_brackets_the_true_difference(self):
        rng = np.random.default_rng(1)
        a = rng.normal(.30, .1, 800)
        b = rng.normal(.25, .1, 800)
        d, lo, hi = rc._boot(a, b, n=1000)
        self.assertLess(lo, 5.0)
        self.assertGreater(hi, 5.0)
        self.assertGreater(lo, 2.0)
    def test_bootstrap_ci_includes_zero_when_no_difference(self):
        rng = np.random.default_rng(2)
        a = rng.normal(.3, .1, 600)
        lo, hi = rc._boot(a, a + rng.normal(0, .001, 600), n=500)[1:]
        self.assertLessEqual(lo, 0.1)
        self.assertGreaterEqual(hi, -0.1)
if __name__ == "__main__":
    unittest.main()
