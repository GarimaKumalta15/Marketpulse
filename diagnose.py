"""Checks your setup and every page for every role. Run:  python diagnose.py
If something fails, copy ALL of the output and send it to the developer."""
import importlib, os, platform, sqlite3, sys, traceback
print("python", sys.version.split()[0], "|", platform.platform())
for m in ("flask", "werkzeug", "jinja2", "pandas", "numpy", "scipy", "sklearn", "PIL"):
    try: print(f"  {m:10}", getattr(importlib.import_module(m), "__version__", "?"))
    except Exception as e: print(f"  {m:10} MISSING ({e})")
os.chdir(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.getcwd())
try: import app as A
except Exception: print("\nCould not start the app:"); traceback.print_exc(); sys.exit(1)
from settings import DB_PATH
con = sqlite3.connect(DB_PATH); print("\ndatabase:", DB_PATH); [print(f"  {t:12}", con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]) for t in ("users", "vendors", "products", "orders", "order_items")]; con.close()
failed = []
def tok(c):
    c.get("/")
    with c.session_transaction() as s: return s["csrf"]
def visit(label, c, urls):
    for u in urls:
        try:
            r = c.get(u); body = r.data.decode("utf8", "ignore"); note = "  <-- analysis error shown: " + body.split("could not be computed:")[1].split("(in")[0].strip()[:90] if "could not be computed" in body else ""
            if r.status_code >= 400 or note: failed.append((label, u))
            print(f"  {r.status_code} {label:7}{u}{note}")
        except Exception as e:
            failed.append((label, u)); tb = traceback.extract_tb(e.__traceback__)[-1]; print(f"  CRASH {label:7}{u}: {type(e).__name__}: {e}  [{os.path.basename(tb.filename)} line {tb.lineno}]")
def session(email, pw):
    c = A.app.test_client(); c.post("/login", data={"email": email, "password": pw, "csrf": tok(c)}); return c
print("\npages:"); visit("public", A.app.test_client(), ["/", "/search", "/product/1", "/login", "/register"])
visit("buyer", session("demo@customer.in", "demo123"), ["/", "/orders", "/wishlist", "/cart"])
seller = session("seller1@marketpulse.in", "seller123"); visit("seller", seller, ["/seller", "/seller/sales", "/seller/customers", "/seller/products", "/seller/quality", "/seller/forecast", "/seller/catalog", "/seller/orders"])
visit("admin", session("admin@marketpulse.in", "admin123"), ["/admin", "/admin/sales", "/admin/customers", "/admin/products", "/admin/quality", "/admin/forecast", "/admin/vendors", "/admin/recommender", "/admin/dataquality", "/admin/manage/sellers"])
print("\nevery seller's analytics (direct):")
import analytics as an
con = sqlite3.connect(DB_PATH); bad = 0
for vid, shop in con.execute("SELECT id, shop_name FROM vendors ORDER BY id").fetchall():
    for k, (t, fn) in an.PAGES.items():
        try: an._PC.clear(); fn(vendor=vid)
        except Exception as e: bad += 1; tb = traceback.extract_tb(e.__traceback__)[-1]; print(f"  seller id {vid} ({shop}) page '{k}': {type(e).__name__}: {e}  [{os.path.basename(tb.filename)} line {tb.lineno}]")
print("  all sellers fine" if not bad else f"  {bad} failures")
print("\nRESULT:", "everything works on this machine" if not failed and not bad else f"{len(failed) + bad} problem(s) found: send this whole output")
