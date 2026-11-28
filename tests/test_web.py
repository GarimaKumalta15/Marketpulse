import io, unittest
from PIL import Image
from tests import base
from tests.base import client, post, api, login, db, token, CUSTOMER, SELLER, ADMIN

class PublicPages(unittest.TestCase):
    def test_public_pages_render(self):
        c = client()
        for u in ["/", "/search", "/search?q=earbuds&sort=low&rating=4", "/product/1", "/login", "/register", "/cart"]:
            self.assertEqual(c.get(u).status_code, 200, u)
    def test_unknown_product_is_404(self):
        self.assertEqual(client().get("/product/999999").status_code, 404)
    def test_security_headers(self):
        h = client().get("/").headers
        self.assertEqual(h["X-Content-Type-Options"], "nosniff")
        self.assertEqual(h["X-Frame-Options"], "DENY")
        self.assertIn("frame-ancestors 'none'", h["Content-Security-Policy"])

class Auth(unittest.TestCase):
    def test_anonymous_redirected(self):
        c = client()
        for u in ["/orders", "/admin", "/seller"]:
            self.assertEqual(c.get(u).status_code, 302, u)
    def test_roles_are_separated(self):
        c = client()
        login(c, *CUSTOMER)
        self.assertEqual(c.get("/admin").status_code, 403)
        self.assertEqual(c.get("/seller").status_code, 403)
        c = client()
        login(c, *SELLER)
        self.assertEqual(c.get("/admin").status_code, 403)
        self.assertEqual(c.get("/seller").status_code, 200)
        c = client()
        login(c, *ADMIN)
        self.assertEqual(c.get("/admin").status_code, 200)
        self.assertEqual(c.get("/seller").status_code, 403)
    def test_csrf_blocks_post_without_token(self):
        c = client()
        c.get("/")
        self.assertEqual(c.post("/login", data={"email": CUSTOMER[0], "password": CUSTOMER[1]}).status_code, 400)
        self.assertEqual(c.post("/api/cart/add/1", json={}).status_code, 400)
    def test_wrong_password_then_throttle(self):
        c = client()
        for _ in range(5):
            self.assertEqual(login(c, CUSTOMER[0], "wrong-password").status_code, 200)
        self.assertEqual(login(c, *CUSTOMER).status_code, 429)
    def test_open_redirect_is_blocked(self):
        c = client()
        r = post(c, "/login?next=//evil.example.com", {"email": CUSTOMER[0], "password": CUSTOMER[1]})
        self.assertNotIn("evil.example.com", r.headers["Location"])
    def test_password_policy_and_registration(self):
        c = client()
        n = db("SELECT COUNT(*) FROM users")[0][0]
        post(c, "/register", {"name": "Test User", "email": "weak@example.com", "password": "short", "role": "customer"})
        self.assertEqual(db("SELECT COUNT(*) FROM users")[0][0], n)
        post(c, "/register", {"name": "Test User", "email": "not-an-email", "password": "goodpass123", "role": "customer"})
        self.assertEqual(db("SELECT COUNT(*) FROM users")[0][0], n)
        post(c, "/register", {"name": "Test User", "email": "good@example.com", "password": "goodpass123", "role": "customer"})
        self.assertEqual(db("SELECT COUNT(*) FROM users")[0][0], n + 1)
        self.assertEqual(login(c, "good@example.com", "goodpass123").status_code, 302)
    def test_new_seller_starts_pending(self):
        c = client()
        post(c, "/register", {"name": "New Seller", "email": "newseller@example.com", "password": "sellerpass1", "role": "vendor", "shop_name": "Fresh Shop"})
        self.assertEqual(db("SELECT status FROM vendors WHERE shop_name='Fresh Shop'")[0][0], "pending")

class Shopping(unittest.TestCase):
    def _product(self):
        return db("SELECT p.id, p.vendor_id, p.stock FROM products p JOIN vendors v ON v.id=p.vendor_id WHERE v.status='approved' AND p.stock>20 ORDER BY p.id LIMIT 1")[0]
    def test_cart_checkout_splits_by_vendor_and_reduces_stock(self):
        pid, vendor, stock = self._product()
        c = client()
        login(c, *CUSTOMER)
        self.assertTrue(api(c, f"/api/cart/add/{pid}").get_json()["ok"])
        before = db("SELECT COUNT(*) FROM orders")[0][0]
        bad = post(c, "/checkout", {"payment": "UPI", "city": "Mathura", "state": "UP", "addr": "12 Main Road", "pin": "12"})
        self.assertEqual(bad.status_code, 302)
        self.assertEqual(db("SELECT COUNT(*) FROM orders")[0][0], before)
        ok = post(c, "/checkout", {"payment": "UPI", "city": "Mathura", "state": "UP", "addr": "12 Main Road", "pin": "281001"})
        self.assertEqual(ok.status_code, 302)
        self.assertEqual(db("SELECT COUNT(*) FROM orders")[0][0], before + 1)
        self.assertEqual(db("SELECT stock FROM products WHERE id=?", (pid,))[0][0], stock - 1)
        self.assertEqual(db("SELECT vendor_id FROM order_items WHERE order_id=(SELECT MAX(id) FROM orders) AND product_id=?", (pid,))[0][0], vendor)
    def test_cart_quantity_is_clamped(self):
        pid = self._product()[0]
        c = client()
        post(c, f"/cart/add/{pid}", {"qty": "9999"})
        with c.session_transaction() as s:
            self.assertLessEqual(s["cart"][str(pid)], 10)
    def test_review_requires_purchase(self):
        c = client()
        post(c, "/register", {"name": "Reviewer", "email": "rev@example.com", "password": "reviewer123", "role": "customer"})
        login(c, "rev@example.com", "reviewer123")
        n = db("SELECT COUNT(*) FROM reviews")[0][0]
        post(c, "/review/1", {"rating": "5", "comment": "Great"})
        self.assertEqual(db("SELECT COUNT(*) FROM reviews")[0][0], n)
    def test_wishlist_needs_customer_login(self):
        self.assertEqual(api(client(), "/api/wish/1").status_code, 401)

class SellerPortal(unittest.TestCase):
    def _list(self, c, **over):
        d = dict(ptype="Wireless Earbuds with Mic", brand="Sonara", title="Test earbuds", color="Black", mrp="2999", price="1999", cost="1200", stock="50", description="")
        d.update(over)
        return post(c, "/seller/catalog", d, content_type="multipart/form-data")
    def test_listing_validation(self):
        c = client()
        login(c, *SELLER)
        n = db("SELECT COUNT(*) FROM products")[0][0]
        self._list(c, price="5000")
        self._list(c, stock="abc")
        self._list(c, price="-5")
        self.assertEqual(db("SELECT COUNT(*) FROM products")[0][0], n)
        self._list(c)
        self.assertEqual(db("SELECT COUNT(*) FROM products")[0][0], n + 1)
        self.assertEqual(db("SELECT vendor_id FROM products ORDER BY id DESC LIMIT 1")[0][0], db("SELECT id FROM vendors WHERE shop_name LIKE 'TechNest%'")[0][0])
    def test_photo_upload_and_invalid_file(self):
        c = client()
        login(c, *SELLER)
        b = io.BytesIO()
        Image.new("RGB", (900, 600), (20, 90, 160)).save(b, "PNG")
        b.seek(0)
        self._list(c, photo=(b, "pic.png"))
        pid = db("SELECT MAX(id) FROM products")[0][0]
        self.assertIn(f"{pid}.jpg".encode(), c.get(f"/product/{pid}").data)
        r = post(c, f"/seller/photo/{pid}", {"photo": (io.BytesIO(b"not an image"), "bad.png")}, content_type="multipart/form-data", follow_redirects=True)
        self.assertIn(b"not a valid image", r.data)

class JsonApis(unittest.TestCase):
    def test_suggest_corrects_typos(self):
        self.assertEqual(client().get("/api/suggest?q=ear+buds").get_json()["correction"], "earbuds")
    def test_chat_returns_products_within_budget(self):
        d = api(client(), "/api/chat", {"message": "best earbuds under 2000"}).get_json()
        self.assertTrue(d["products"])
        self.assertTrue(all(p["price"] <= 2000 for p in d["products"]))
    def test_chat_tracks_orders_for_customers(self):
        c = client()
        login(c, *CUSTOMER)
        self.assertIn("order", api(c, "/api/chat", {"message": "track my order"}).get_json()["reply"].lower())
if __name__ == "__main__":
    unittest.main()


class Resilience(unittest.TestCase):
    def test_a_failing_analysis_shows_a_message_instead_of_crashing(self):
        original = base.A.an.PAGES["sales"]
        def boom(vendor=None): raise IndexError("index out of bounds")
        base.A.an.PAGES["sales"] = ("Sales trends", boom)
        try:
            c = client(); login(c, *SELLER); r = c.get("/seller/sales"); self.assertEqual(r.status_code, 200); self.assertIn(b"could not be computed", r.data); self.assertIn(b"IndexError", r.data)
        finally: base.A.an.PAGES["sales"] = original
