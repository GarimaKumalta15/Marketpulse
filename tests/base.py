"""Shared test setup: builds a small throw-away database (generate_data.py with fewer customers/orders) and exposes helpers.
CSRF protection stays ENABLED during tests, so the helpers fetch and send real tokens."""
import atexit, os, shutil, sqlite3, subprocess, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = tempfile.mkdtemp(prefix="mp_test_")
DB = os.path.join(TMP, "test.db")
os.environ["MARKETPULSE_DB"] = DB
os.environ["MP_IMG_DIR"] = os.path.join(TMP, "img")
os.environ.setdefault("MARKETPULSE_ENV", "dev")
sys.path.insert(0, ROOT)
subprocess.run([sys.executable, "generate_data.py"], cwd=ROOT, env=dict(os.environ, MP_CUSTOMERS="350", MP_BASE_ORDERS="9"), check=True, stdout=subprocess.DEVNULL)
atexit.register(lambda: shutil.rmtree(TMP, ignore_errors=True))
import app as A
def client():
    A._FAILS.clear()
    return A.app.test_client()
def token(c):
    with c.session_transaction() as s:
        t = s.get("csrf")
    if not t:
        c.get("/") 
    with c.session_transaction() as s:
        return s["csrf"]
def post(c, url, data=None, **kw):
    d = dict(data or {})
    d["csrf"] = token(c)
    return c.post(url, data=d, **kw)
def api(c, url, payload=None):
    return c.post(url, json=payload or {}, headers={"X-CSRF": token(c)})
def login(c, email, pw):
    return post(c, "/login", {"email": email, "password": pw})
def db(sql, args=()):
    con = sqlite3.connect(DB)
    r = con.execute(sql, args).fetchall()
    con.close()
    return r
CUSTOMER, SELLER, ADMIN = ("demo@customer.in", "demo123"), ("seller1@marketpulse.in", "seller123"), ("admin@marketpulse.in", "admin123")
