import io, os, subprocess, sys, tempfile, unittest
from PIL import Image
from tests import base
import fetch_images, imgtools

class Images(unittest.TestCase):
    def test_conversion_makes_square_white_padded_jpeg(self):
        b = io.BytesIO()
        Image.new("RGB", (500, 300), (30, 40, 200)).save(b, "PNG")
        b.seek(0)
        p = os.path.join(base.TMP, "x.jpg")
        imgtools.save_photo(b, p)
        o = Image.open(p)
        self.assertEqual((o.size, o.format), ((800, 800), "JPEG"))
        self.assertGreater(min(o.getpixel((2, 2))), 240)
    def test_downloader_matches_photo_colour_to_product_colour(self):
        cands = [(Image.new("RGB", (200, 200), c), dict(credit=n)) for n, c in (("red", (200, 30, 40)), ("black", (20, 20, 20)), ("blue", (30, 60, 190)))]
        r = fetch_images.assign([(1, "#262a31"), (2, "#b3262e"), (3, "#2b7bbd")], cands)
        self.assertEqual([r[i][1]["credit"] for i in (1, 2, 3)], ["black", "red", "blue"])
    def test_downloader_without_key_exits_cleanly(self):
        r = subprocess.run([sys.executable, "fetch_images.py", "--source", "pexels"], cwd=base.ROOT, capture_output=True, text=True, env=dict(os.environ))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("key", (r.stdout + r.stderr).lower())

class OlistImport(unittest.TestCase):
    def test_import_and_boot_on_real_format_data(self):
        d = tempfile.mkdtemp()
        out = os.path.join(d, "olist.db")
        sys.path.insert(0, os.path.join(base.ROOT, "tests"))
        import olist_fixture
        olist_fixture.make(os.path.join(d, "csv"), n_orders=500)
        r = subprocess.run([sys.executable, "import_olist.py", "--folder", os.path.join(d, "csv"), "--out", out, "--max-products", "50"], cwd=base.ROOT, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr[-500:])
        import sqlite3
        con = sqlite3.connect(out)
        self.assertEqual(con.execute("SELECT value FROM meta WHERE key='currency'").fetchone()[0], "R$")
        self.assertEqual(con.execute("SELECT COUNT(*) FROM order_items oi LEFT JOIN orders o ON o.id=oi.order_id WHERE o.id IS NULL").fetchone()[0], 0)
        self.assertGreater(con.execute("SELECT COUNT(*) FROM orders").fetchone()[0], 100)
        self.assertEqual(con.execute("SELECT COUNT(*) FROM orders WHERE created_at < '2017-01-01' OR created_at >= '2018-09-01'").fetchone()[0], 0)
        con.close()
        code = ("import sys; sys.path.insert(0, %r); import app as A; c = A.app.test_client(); c.get('/')\n"
                "with c.session_transaction() as s: t = s['csrf']\n"
                "assert c.post('/login', data={'email': 'admin@marketpulse.in', 'password': 'admin123', 'csrf': t}).status_code == 302\n"
                "for u in ['/', '/admin', '/admin/products', '/admin/forecast', '/admin/vendors', '/admin/recommender', '/admin/dataquality', '/product/1']:\n"
                "    r = c.get(u); assert r.status_code == 200, (u, r.status_code)\n"
                "assert b'R$' in c.get('/admin').data; print('BOOT-OK')") % base.ROOT
        r = subprocess.run([sys.executable, "-c", code], cwd=base.ROOT, capture_output=True, text=True, env=dict(os.environ, MARKETPULSE_DB=out))
        self.assertIn("BOOT-OK", r.stdout, r.stderr[-800:])
    def test_importer_reports_missing_files(self):
        r = subprocess.run([sys.executable, "import_olist.py", "--folder", tempfile.mkdtemp()], cwd=base.ROOT, capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("Missing files", r.stdout + r.stderr)
if __name__ == "__main__":
    unittest.main()
