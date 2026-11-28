import json, os, re, secrets, sqlite3, random, time, traceback
from datetime import datetime, timedelta
from functools import wraps
from flask import Flask, g, render_template, request, redirect, url_for, session, flash, abort, jsonify
from werkzeug.security import generate_password_hash, check_password_hash
import analytics as an
import recommender as rc
import data_quality as dq
from imgtools import save_photo
from catalog import TYPES, COLORS, KIND_BY_TYPE, CATEGORY_BY_TYPE
from product_images import make_svg

from settings import HERE, IMG_DIR, DB_PATH as DB, PRODUCTION, meta
app = Flask(__name__)
app.config.update(MAX_CONTENT_LENGTH=8 * 1024 * 1024, SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_SECURE=PRODUCTION)
_key = os.environ.get("SECRET_KEY")
if not _key:
    if PRODUCTION:
        raise RuntimeError("Set the SECRET_KEY environment variable in production.")
    _key = secrets.token_hex(32)      # development only: sessions reset when the server restarts
app.secret_key = _key
rc.ensure_tables()
rc.tune()

# ------------------------------------------------------------------ helpers
def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB)
        g.db.row_factory = sqlite3.Row
    return g.db
@app.teardown_appcontext
def _close(e=None):
    d = g.pop("db", None)
    if d:
        d.close()
def q(sql, a=(), one=False):
    r = db().execute(sql, a).fetchall()
    return (r[0] if r else None) if one else r
def ex(sql, a=()):
    cur = db().execute(sql, a)
    db().commit()
    return cur.lastrowid
def login_required(role=None):
    def deco(f):
        @wraps(f)
        def w(*a, **k):
            if "uid" not in session:
                return redirect(url_for("login", next=request.path))
            if role and session.get("role") != role:
                abort(403)
            return f(*a, **k)
        return w
    return deco
def my_vendor():
    return q("SELECT * FROM vendors WHERE user_id=?", (session["uid"],), one=True)
def track(pid, col):   # live browsing funnel
    m = datetime.now().strftime("%Y-%m")
    db().execute("INSERT OR IGNORE INTO product_funnel(month,product_id) VALUES(?,?)", (m, pid))
    db().execute(f"UPDATE product_funnel SET {col}={col}+1 WHERE month=? AND product_id=?", (m, pid))
    db().commit()
def _imgdir():
    ds = meta("dataset", "synthetic")
    d = os.path.join(IMG_DIR, "" if ds == "synthetic" else ds)
    os.makedirs(d, exist_ok=True)
    return d
def img(pid):
    ds = meta("dataset", "synthetic")
    sub = "" if ds == "synthetic" else ds + "/"
    d = os.path.join(IMG_DIR, sub)
    for ext in ("jpg", "svg"):
        fp = os.path.join(d, f"{pid}.{ext}")
        if os.path.exists(fp):
            return url_for("static", filename=f"products/{sub}{pid}.{ext}", v=int(os.path.getmtime(fp)))
    return url_for("static", filename="placeholder.svg")
def _write(path, text):
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_FAILS = {}
def _qty(v, default, lo=1, hi=10):
    try:
        return max(lo, min(hi, int(v)))
    except (TypeError, ValueError):
        return default
def _num(v, lo=0.0, hi=1e7):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if lo <= x <= hi else None
def _check_register(f):
    name, email, pw = (f.get("name") or "").strip(), (f.get("email") or "").strip().lower(), f.get("password") or ""
    if not 2 <= len(name) <= 60:
        return "Please enter your name (2 to 60 characters)."
    if not EMAIL_RE.match(email) or len(email) > 120:
        return "Please enter a valid email address."
    if len(pw) < 8 or not re.search(r"[A-Za-z]", pw) or not re.search(r"\d", pw):
        return "Password must be at least 8 characters and include a letter and a number."
    if f.get("role") == "vendor" and not 2 <= len((f.get("shop_name") or "").strip()) <= 60:
        return "Please enter a shop name (2 to 60 characters)."
def _check_checkout(f):
    if f.get("payment") not in ("UPI", "Card", "NetBanking", "Wallet", "COD"):
        return "Please choose a payment method."
    if not re.fullmatch(r"\d{6}", (f.get("pin") or "").strip()):
        return "Enter a valid 6-digit PIN code."
    for k, label in (("addr", "address"), ("city", "city"), ("state", "state")):
        if not 2 <= len((f.get(k) or "").strip()) <= 120:
            return f"Please enter a valid {label}."
def _page(fn, **kw):
    """Build a dashboard page; if the analysis itself fails, show a readable message (and log the traceback) instead of crashing the portal."""
    try: return _spec(fn(**kw))
    except Exception as e:
        app.logger.exception("Dashboard page failed")
        tb = traceback.extract_tb(e.__traceback__)[-1]
        return dict(kpis=[], charts=[], tables=[], insights=[f"This analysis could not be computed: {type(e).__name__}: {e} (in {os.path.basename(tb.filename)}, line {tb.lineno}). The rest of the portal still works. Please send this message to the developer."])
def _spec(x):
    cur = meta("currency", "₹")
    return x if cur == "₹" else json.loads(json.dumps(x, default=str).replace("₹", cur))
app.jinja_env.globals.update(img=img, inr=an.inr)
app.jinja_env.filters["off"] = lambda p: int(round((p["mrp"] - p["price"]) / p["mrp"] * 100)) if p["mrp"] and p["mrp"] > p["price"] else 0
app.jinja_env.filters["money"] = lambda x: f"{x:,.0f}"

@app.context_processor
def inject():
    cart = session.get("cart", {})
    wl = {r["product_id"] for r in q("SELECT product_id FROM wishlist WHERE customer_id=?", (session["uid"],))} if session.get("role") == "customer" else set()
    return dict(cart_count=sum(cart.values()), cats=q("SELECT * FROM categories"), me=session.get("name"), role=session.get("role"), city=session.get("city", "Mathura"), wl=wl, cur=meta("currency", "₹"), csrf_token=session.get("csrf", ""))

BASE = """SELECT p.*, v.shop_name, c.name cat, COALESCE(r.a,0) rating, COALESCE(r.n,0) nrev, COALESCE(s.u,0) sold FROM products p
 JOIN vendors v ON v.id=p.vendor_id AND v.status='approved' JOIN categories c ON c.id=p.category_id
 LEFT JOIN (SELECT product_id, ROUND(AVG(rating),1) a, COUNT(*) n FROM reviews GROUP BY product_id) r ON r.product_id=p.id
 LEFT JOIN (SELECT product_id, SUM(quantity) u FROM order_items GROUP BY product_id) s ON s.product_id=p.id WHERE p.stock>0"""

# ------------------------------------------------------------------ storefront
def by_ids(ids):
    ids = [int(i) for i in ids]
    if not ids:
        return []
    rows = {r["id"]: r for r in q(BASE.replace("WHERE p.stock>0", "WHERE 1=1") + f" AND p.id IN ({','.join('?' * len(ids))})", ids)}
    return [rows[i] for i in ids if i in rows]
def pj(p):
    return dict(id=p["id"], name=p["name"], price=p["price"], mrp=p["mrp"], off=app.jinja_env.filters["off"](p), rating=p["rating"], nrev=p["nrev"], shop=p["shop_name"], img=img(p["id"]), url=url_for("product", pid=p["id"]))
def shopper():
    uid = session["uid"] if session.get("role") == "customer" else None
    return uid, session.get("viewed", []), ([r["product_id"] for r in q("SELECT product_id FROM wishlist WHERE customer_id=?", (uid,))] if uid else [])

@app.route("/")
def home():
    uid, viewed, wish = shopper()
    personal = bool(uid or viewed)
    recs = rc.recommend(uid, viewed, wish, k=12)
    rows = []
    rows.append(dict(title="Top picks for you" if personal else "Trending now", ai=True, src="home_rec", sub="AI picks from your purchases, wishlist and browsing" if personal else "What shoppers are buying right now", items=by_ids([r["id"] for r in recs]), reasons={r["id"]: r["reason"] for r in recs}))
    if viewed:
        v0 = q("SELECT name FROM products WHERE id=?", (viewed[0],), one=True)
        if v0:
            rows.append(dict(title="Because you viewed " + v0["name"][:42], ai=True, src="home_viewed", sub="Similar products", items=by_ids(rc.similar(viewed[0], 12)), reasons={}))
    if personal:
        rows.append(dict(title="Trending now", ai=True, src="trending", sub="Fastest-growing products this month", items=by_ids(rc.trending(12)), reasons={}))
    for r in rows:
        rc.log("impression", r["src"], len(r["items"]))
    rows += [dict(title="Best sellers", src="", items=q(BASE + " ORDER BY sold DESC LIMIT 12"), reasons={}), dict(title="Deals of the day: up to 50% off", src="", items=q(BASE + " AND p.mrp>p.price ORDER BY (p.mrp-p.price)*1.0/p.mrp DESC LIMIT 12"), reasons={}),
             dict(title="Top rated by customers", src="", items=q(BASE + " AND r.n>=8 ORDER BY r.a DESC, r.n DESC LIMIT 12"), reasons={})]
    if viewed:
        rows.insert(2 if len(rows) > 2 else len(rows), dict(title="Recently viewed", src="", items=by_ids(viewed[:10]), reasons={}))
    tiles = [(c["name"], q(BASE + " AND c.id=? ORDER BY sold DESC LIMIT 4", (c["id"],))) for c in q("SELECT * FROM categories")[:4]]
    return render_template("home.html", rows=rows, tiles=tiles, hero=q(BASE + " ORDER BY sold DESC LIMIT 3"), who=session.get("name"), personal=personal)

@app.route("/search")
def search():
    f = request.args
    w, a = "", []
    if f.get("q"):
        w += " AND (p.name LIKE ? OR p.brand LIKE ? OR p.ptype LIKE ?)"
        a += [f"%{f['q']}%"] * 3
    if f.get("cat"):
        w += " AND p.category_id=?"
        a.append(f["cat"])
    brands = q(f"SELECT p.brand, COUNT(*) n FROM products p JOIN vendors v ON v.id=p.vendor_id AND v.status='approved' WHERE p.stock>0 {w.replace('p.name','p.name')} GROUP BY p.brand ORDER BY n DESC", a)
    if f.getlist("brand"):
        w += f" AND p.brand IN ({','.join('?'*len(f.getlist('brand')))})"
        a += f.getlist("brand")
    if f.get("min"):
        w += " AND p.price>=?"
        a.append(float(f["min"]))
    if f.get("max"):
        w += " AND p.price<=?"
        a.append(float(f["max"]))
    if f.get("rating"):
        w += " AND COALESCE(r.a,0)>=?"
        a.append(float(f["rating"]))
    sort = {"low": "p.price", "high": "p.price DESC", "rating": "rating DESC", "new": "p.id DESC"}.get(f.get("sort"), "sold DESC")
    page = max(1, int(f.get("page", 1)))
    total = q("SELECT COUNT(*) n FROM (" + BASE + w + ")", a, one=True)["n"]
    items = q(BASE + w + f" ORDER BY {sort} LIMIT 24 OFFSET ?", a + [(page - 1) * 24])
    args = {k: v for k, v in f.lists() if k != "page"}
    return render_template("search.html", items=items, brands=brands, total=total, page=page, pages=(total + 23) // 24, f=f, sel=f.getlist("brand"), args=args, did=(rc.suggest(f["q"])["correction"] if total == 0 and f.get("q") else None))

@app.route("/product/<int:pid>")
def product(pid):
    p = q(BASE.replace("WHERE p.stock>0", "WHERE 1=1") + " AND p.id=?", (pid,), one=True) or abort(404)
    track(pid, "views")
    session["viewed"] = ([pid] + [x for x in session.get("viewed", []) if x != pid])[:12]
    src = request.args.get("src")
    if src in rc.SRC:
        rc.log("click", src)
        r = session.get("rec", {})
        r[str(pid)] = src
        session["rec"] = r
    uid, viewed, wish = shopper()
    revs = q("SELECT r.*, u.name FROM reviews r JOIN users u ON u.id=r.customer_id WHERE product_id=? ORDER BY r.id DESC LIMIT 10", (pid,))
    hist = {r["rating"]: r["n"] for r in q("SELECT rating, COUNT(*) n FROM reviews WHERE product_id=? GROUP BY rating", (pid,))}
    bundle = by_ids(rc.bought_together(pid, 2))
    similar = by_ids(rc.similar(pid, 10))
    also = q(BASE + """ AND p.id IN (SELECT b.product_id FROM order_items a JOIN order_items b ON a.order_id=b.order_id AND b.product_id!=a.product_id WHERE a.product_id=? GROUP BY b.product_id ORDER BY COUNT(*) DESC LIMIT 8)""", (pid,))
    for key, n in (("pdp_bundle", len(bundle)), ("pdp_similar", len(similar)), ("pdp_also", len(also))):
        rc.log("impression", key, n)
    sw = [dict(id=r["id"], color=r["color"], hex=COLORS.get(r["color"], "#999")) for r in q("SELECT id, color FROM products WHERE brand=? AND ptype=? ORDER BY id", (p["brand"], p["ptype"]))]
    wished = bool(uid and q("SELECT 1 FROM wishlist WHERE customer_id=? AND product_id=?", (uid, pid), one=True))
    items = [p] + bundle
    return render_template("product.html", p=p, revs=revs, hist=hist, also=also, similar=similar, bundle=bundle, btotal=sum(x["price"] for x in items), bids=",".join(str(x["id"]) for x in items), swatches=sw if len(sw) > 1 else [], wished=wished, eta=(datetime.now() + timedelta(days=3)).strftime("%a, %d %b"))

@app.route("/review/<int:pid>", methods=["POST"])
@login_required("customer")
def review(pid):
    try:
        rating = int(request.form["rating"])
    except (KeyError, ValueError):
        rating = 0
    comment = (request.form.get("comment") or "").strip()[:400]
    if not 1 <= rating <= 5 or not comment:
        flash("Please give a rating from 1 to 5 and write a short comment.")
        return redirect(url_for("product", pid=pid))
    if not q("SELECT 1 FROM order_items oi JOIN orders o ON o.id=oi.order_id WHERE oi.product_id=? AND o.customer_id=? AND o.status!='cancelled'", (pid, session["uid"]), one=True):
        flash("Only customers who bought this product can review it.")
        return redirect(url_for("product", pid=pid))
    ex("INSERT INTO reviews(product_id,customer_id,rating,comment) VALUES(?,?,?,?)", (pid, session["uid"], rating, comment))
    flash("Thanks for your review.")
    return redirect(url_for("product", pid=pid))

@app.route("/wishlist")
@login_required("customer")
def wishlist():
    return render_template("wishlist.html", items=q(BASE.replace("WHERE p.stock>0", "WHERE 1=1") + " AND p.id IN (SELECT product_id FROM wishlist WHERE customer_id=?)", (session["uid"],)))
@app.route("/wishlist/<int:pid>", methods=["POST"])
@login_required("customer")
def wish(pid):
    if q("SELECT 1 FROM wishlist WHERE customer_id=? AND product_id=?", (session["uid"], pid), one=True):
        ex("DELETE FROM wishlist WHERE customer_id=? AND product_id=?", (session["uid"], pid))
    else:
        ex("INSERT INTO wishlist(customer_id,product_id) VALUES(?,?)", (session["uid"], pid))
    return redirect(request.referrer or url_for("wishlist"))

@app.route("/cart")
def cart():
    rows, tot, mrp = [], 0, 0
    for pid, n in session.get("cart", {}).items():
        p = q(BASE.replace("WHERE p.stock>0", "WHERE 1=1") + " AND p.id=?", (pid,), one=True)
        if p:
            rows.append((p, n))
            tot += p["price"] * n
            mrp += p["mrp"] * n
    return render_template("cart.html", rows=rows, total=tot, saved=mrp - tot)
@app.route("/cart/add/<int:pid>", methods=["POST"])
def cart_add(pid):
    c = session.get("cart", {})
    c[str(pid)] = c.get(str(pid), 0) + _qty(request.form.get("qty"), 1)
    session["cart"] = c
    track(pid, "cart_adds")
    if request.form.get("buy_now"):
        return redirect(url_for("checkout"))
    flash("Item added to your cart.")
    return redirect(request.referrer or url_for("cart"))
@app.route("/cart/set/<int:pid>", methods=["POST"])
def cart_set(pid):
    c = session.get("cart", {})
    n = _qty(request.form.get("qty"), 0, lo=0)
    if n <= 0:
        c.pop(str(pid), None)
    else:
        c[str(pid)] = n
    session["cart"] = c
    return redirect(url_for("cart"))

@app.route("/checkout", methods=["GET", "POST"])
@login_required("customer")
def checkout():
    rows = []
    for pid, n in session.get("cart", {}).items():
        p = q("SELECT * FROM products WHERE id=?", (pid,), one=True)
        if p:
            rows.append((p, n))
    if not rows:
        return redirect(url_for("cart"))
    u = q("SELECT * FROM users WHERE id=?", (session["uid"],), one=True)
    if request.method == "POST":
        for p, n in rows:
            if p["stock"] < n:
                flash(f"Only {p['stock']} left of {p['name']}.")
                return redirect(url_for("cart"))
        f = request.form
        err = _check_checkout(f)
        if err:
            flash(err)
            return redirect(url_for("checkout"))
        oid = ex("INSERT INTO orders(customer_id,total_amount,status,payment_method,ship_city,ship_state,created_at) VALUES(?,?,?,?,?,?,?)",
            (u["id"], sum(p["price"] * n for p, n in rows), "placed", f["payment"], f["city"], f["state"], datetime.now().isoformat(sep=" ", timespec="seconds")))
        for p, n in rows:
            db().execute("INSERT INTO order_items(order_id,product_id,vendor_id,quantity,unit_price) VALUES(?,?,?,?,?)", (oid, p["id"], p["vendor_id"], n, p["price"]))
            db().execute("UPDATE products SET stock=stock-? WHERE id=?", (n, p["id"]))
            track(p["id"], "orders")
        db().commit()
        [rc.log("purchase", session.get("rec", {}).get(str(p["id"]))) for p, n in rows]
        session["cart"] = {}
        session["city"] = f["city"]
        flash(f"Order #{oid} placed successfully. Thank you for shopping with MarketPulse!")
        return redirect(url_for("orders"))
    return render_template("checkout.html", rows=rows, total=sum(p["price"] * n for p, n in rows), u=u)

@app.route("/orders")
@login_required("customer")
def orders():
    os_ = q("SELECT * FROM orders WHERE customer_id=? ORDER BY id DESC LIMIT 25", (session["uid"],))
    items = {o["id"]: q("SELECT oi.*, p.name, v.shop_name, (SELECT 1 FROM returns WHERE order_item_id=oi.id) returned FROM order_items oi JOIN products p ON p.id=oi.product_id JOIN vendors v ON v.id=oi.vendor_id WHERE order_id=?", (o["id"],)) for o in os_}
    return render_template("orders.html", orders=os_, items=items)
@app.route("/order/<int:oid>/cancel", methods=["POST"])
@login_required("customer")
def cancel(oid):
    o = q("SELECT * FROM orders WHERE id=? AND customer_id=?", (oid, session["uid"]), one=True)
    if o and o["status"] == "placed":
        ex("UPDATE orders SET status='cancelled' WHERE id=?", (oid,))
        for i in q("SELECT * FROM order_items WHERE order_id=?", (oid,)):
            db().execute("UPDATE products SET stock=stock+? WHERE id=?", (i["quantity"], i["product_id"]))
        db().commit()
        flash("Order cancelled.")
    return redirect(url_for("orders"))
@app.route("/return/<int:iid>", methods=["POST"])
@login_required("customer")
def return_item(iid):
    if q("SELECT 1 FROM order_items oi JOIN orders o ON o.id=oi.order_id WHERE oi.id=? AND o.customer_id=? AND o.status='delivered'", (iid, session["uid"]), one=True):
        ex("INSERT INTO returns(order_item_id,reason) VALUES(?,?)", (iid, request.form.get("reason", "Other")))
        flash("Return requested.")
    return redirect(url_for("orders"))

# ------------------------------------------------------------------ auth
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        f = request.form
        role = "vendor" if f.get("role") == "vendor" else "customer"
        err = _check_register(f)
        if err:
            flash(err)
            return redirect(url_for("register"))
        if q("SELECT 1 FROM users WHERE email=?", (f["email"].lower(),), one=True):
            flash("That email is already registered.")
            return redirect(url_for("register"))
        uid = ex("INSERT INTO users(name,email,password,role,city,state) VALUES(?,?,?,?,?,?)", (f["name"], f["email"].lower(), generate_password_hash(f["password"]), role, f.get("city", ""), f.get("state", "")))
        if role == "vendor":
            ex("INSERT INTO vendors(user_id,shop_name,description) VALUES(?,?,?)", (uid, f.get("shop_name") or f["name"] + " Store", "New seller on MarketPulse."))
        flash("Account created. " + ("Your shop will be live once an admin approves it." if role == "vendor" else "Please sign in."))
        return redirect(url_for("login"))
    return render_template("auth.html", mode="register")
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        ip = request.remote_addr or "?"
        recent = [t for t in _FAILS.get(ip, []) if time.time() - t < 300]
        _FAILS[ip] = recent
        if len(recent) >= 5:
            flash("Too many failed attempts. Please wait a few minutes and try again.")
            return render_template("auth.html", mode="login"), 429
        u = q("SELECT * FROM users WHERE email=?", (request.form["email"].lower().strip(),), one=True)
        if u and check_password_hash(u["password"], request.form["password"]):
            session.clear()
            session.update(uid=u["id"], name=u["name"].split()[0], role=u["role"], city=u["city"] or "Mathura")
            nxt = request.args.get("next", "")      # only allow local paths (prevents open redirects)
            return redirect(nxt if nxt.startswith("/") and not nxt.startswith("//") else url_for({"admin": "admin", "vendor": "seller"}.get(u["role"], "home")))
        _FAILS.setdefault(ip, []).append(time.time())
        flash("Incorrect email or password.")
    return render_template("auth.html", mode="login")
@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))
@app.before_request
def _csrf_guard():
    """Reject any POST that does not carry the session's CSRF token (form field `csrf` or header X-CSRF)."""
    if request.endpoint == "static":
        return
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(16)
    if request.method == "POST" and not app.config.get("CSRF_DISABLED"):
        tok = request.form.get("csrf") or request.headers.get("X-CSRF") or ""
        if not secrets.compare_digest(tok, session["csrf"]):
            abort(400)
@app.after_request
def _security_headers(resp):
    resp.headers.update({"X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "same-origin", "Permissions-Policy": "geolocation=(), camera=(), microphone=()",
        "Content-Security-Policy": "default-src 'self'; script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"})
    return resp
@app.errorhandler(400)
def bad_request(e):
    return render_template("auth.html", mode="login", denied=True, msg="Your session expired or the request was invalid. Please go back, refresh the page and try again."), 400
@app.errorhandler(403)
def forbidden(e):
    return render_template("auth.html", mode="login", denied=True), 403

def _photo(pid, f):
    if not f or not f.filename:
        return
    try:
        save_photo(f.stream, os.path.join(_imgdir(), f"{pid}.jpg"))
    except Exception:
        flash("That file is not a valid image, so the generated picture is used.")

# ------------------------------------------------------------------ seller portal
SELLER_NAV = [(k, v[0]) for k, v in an.PAGES.items()]
@app.route("/seller", defaults={"page": "overview"})
@app.route("/seller/<page>")
@login_required("vendor")
def seller(page):
    v = my_vendor()
    if page not in an.PAGES:
        abort(404)
    if v["status"] != "approved":
        return render_template("portal_msg.html", portal="seller", v=v, nav=[], page="")
    return render_template("dash.html", portal="seller", nav=SELLER_NAV, page=page, title=an.PAGES[page][0], v=v, spec=_page(an.PAGES[page][1], vendor=v["id"]))
@app.route("/seller/catalog", methods=["GET", "POST"])
@login_required("vendor")
def seller_catalog():
    v = my_vendor()
    if request.method == "POST" and v["status"] == "approved":
        f = request.form
        t = next((t for t in TYPES if t[1] == f.get("ptype")), None)
        mrp, price, cost, stock = _num(f.get("mrp"), 1), _num(f.get("price"), 1), _num(f.get("cost"), 0), _num(f.get("stock"), 0, 1e6)
        brand = (f.get("brand") or "").strip()[:40] or "Generic"
        color = f.get("color") if f.get("color") in COLORS else None
        if not t or color is None or None in (mrp, price, cost, stock):
            flash("Please fill every field with valid numbers.")
            return redirect(url_for("seller_catalog"))
        if price > mrp:
            flash("The selling price cannot be higher than the MRP.")
            return redirect(url_for("seller_catalog"))
        name = (f.get("title") or "").strip()[:120] or f"{brand} {t[1]} - {color}"
        cat = q("SELECT id FROM categories WHERE name=?", (t[0],), one=True)
        cid = cat["id"] if cat else ex("INSERT INTO categories(name) VALUES(?)", (t[0],))
        pid = ex("INSERT INTO products(vendor_id,category_id,ptype,brand,name,description,specs,color,mrp,price,cost,stock) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", (v["id"], cid, t[1], brand, name, (f.get("description") or f"{name} sold by {v['shop_name']}.")[:1000], t[5], color, mrp, price, cost, int(stock)))
        _write(os.path.join(_imgdir(), f"{pid}.svg"), make_svg(t[2], COLORS[color], brand))
        _photo(pid, request.files.get("photo"))
        rc.invalidate()
        flash("Product listed. It is now live in the store.")
        return redirect(url_for("seller_catalog"))
    prods = q("SELECT p.*, c.name cat FROM products p JOIN categories c ON c.id=p.category_id WHERE vendor_id=? ORDER BY p.id DESC", (v["id"],))
    return render_template("seller_catalog.html", portal="seller", nav=SELLER_NAV, page="catalog", v=v, prods=prods, types=TYPES, colors=COLORS)
@app.route("/seller/stock/<int:pid>", methods=["POST"])
@login_required("vendor")
def seller_stock(pid):
    ex("UPDATE products SET stock=?, price=? WHERE id=? AND vendor_id=?", (int(request.form["stock"]), float(request.form["price"]), pid, my_vendor()["id"]))
    return redirect(url_for("seller_catalog"))
@app.route("/seller/photo/<int:pid>", methods=["POST"])
@login_required("vendor")
def seller_photo(pid):
    if q("SELECT 1 FROM products WHERE id=? AND vendor_id=?", (pid, my_vendor()["id"]), one=True):
        _photo(pid, request.files.get("photo"))
        flash("Photo updated.")
    return redirect(url_for("seller_catalog"))
@app.route("/seller/orders")
@login_required("vendor")
def seller_orders():
    v = my_vendor()
    st = request.args.get("status", "")
    rows = q("""SELECT o.id, o.status, o.created_at, o.ship_city, o.payment_method, p.name, oi.quantity, oi.unit_price, u.name customer FROM order_items oi JOIN orders o ON o.id=oi.order_id
        JOIN products p ON p.id=oi.product_id JOIN users u ON u.id=o.customer_id WHERE oi.vendor_id=? AND (?='' OR o.status=?) ORDER BY o.id DESC LIMIT 60""", (v["id"], st, st))
    return render_template("seller_orders.html", portal="seller", nav=SELLER_NAV, page="orders", v=v, rows=rows, st=st)
@app.route("/seller/order/<int:oid>", methods=["POST"])
@login_required("vendor")
def seller_order(oid):
    if q("SELECT 1 FROM order_items WHERE order_id=? AND vendor_id=?", (oid, my_vendor()["id"]), one=True) and request.form["status"] in ("shipped", "delivered"):
        ex("UPDATE orders SET status=?, delivered_at=CASE WHEN ?='delivered' THEN ? ELSE delivered_at END WHERE id=?", (request.form["status"], request.form["status"], datetime.now().isoformat(sep=" ", timespec="seconds"), oid))
    return redirect(request.referrer or url_for("seller_orders"))

# ------------------------------------------------------------------ admin portal
ADMIN_EXTRA = {"vendors": ("Seller scorecard", an.vendors_page), "recommender": ("AI recommender", an.recommender_page), "dataquality": ("Data quality", dq.page)}
ADMIN_NAV = [(k, v[0]) for k, v in an.PAGES.items()] + [(k, v[0]) for k, v in ADMIN_EXTRA.items()]
@app.route("/admin", defaults={"page": "overview"})
@app.route("/admin/<page>")
@login_required("admin")
def admin(page):
    title, fn = ADMIN_EXTRA.get(page) or an.PAGES.get(page) or abort(404)
    return render_template("dash.html", portal="admin", nav=ADMIN_NAV, page=page, title=title, spec=_page(fn))
@app.route("/admin/manage/sellers")
@login_required("admin")
def admin_manage():
    return render_template("admin_manage.html", portal="admin", nav=ADMIN_NAV, page="manage", vendors=q("""SELECT v.*, u.email, (SELECT COUNT(*) FROM products WHERE vendor_id=v.id) np FROM vendors v JOIN users u ON u.id=v.user_id ORDER BY v.status DESC, v.id"""))
@app.route("/admin/vendor/<int:vid>/<action>", methods=["POST"])
@login_required("admin")
def admin_vendor(vid, action):
    if action in ("approve", "block"):
        ex("UPDATE vendors SET status=? WHERE id=?", ("approved" if action == "approve" else "blocked", vid))
    elif action == "commission":
        ex("UPDATE vendors SET commission_rate=? WHERE id=?", (_num(request.form.get("rate"), 0, 50) or 0, vid))
    return redirect(url_for("admin_manage"))

# ------------------------------------------------------------------ AI + interactive APIs
@app.route("/api/suggest")
def api_suggest():
    s = rc.suggest(request.args.get("q", ""))
    return jsonify(suggestions=s["suggestions"], correction=s["correction"], products=[pj(p) for p in by_ids(s["ids"])])
def _cart_add(pid, n=1, src=""):
    p = q("SELECT stock FROM products WHERE id=?", (pid,), one=True)
    if not p or p["stock"] <= 0:
        return False
    c = session.get("cart", {})
    c[str(pid)] = min(c.get(str(pid), 0) + n, p["stock"])
    session["cart"] = c
    track(pid, "cart_adds")
    src = src or session.get("rec", {}).get(str(pid), "")
    if src:
        rc.log("cart", src)
    return True
@app.route("/api/cart/add/<int:pid>", methods=["POST"])
def api_cart_add(pid):
    ok = _cart_add(pid, 1, (request.get_json(silent=True) or {}).get("src", ""))
    return jsonify(ok=ok, count=sum(session.get("cart", {}).values()), msg="" if ok else "Out of stock")
@app.route("/api/cart/add_many", methods=["POST"])
def api_cart_many():
    d = request.get_json(silent=True) or {}
    n = sum(_cart_add(int(i), 1, d.get("src", "")) for i in d.get("ids", []))
    return jsonify(ok=n > 0, added=n, count=sum(session.get("cart", {}).values()))
@app.route("/api/wish/<int:pid>", methods=["POST"])
def api_wish(pid):
    if session.get("role") != "customer":
        return jsonify(ok=False), 401
    if q("SELECT 1 FROM wishlist WHERE customer_id=? AND product_id=?", (session["uid"], pid), one=True):
        ex("DELETE FROM wishlist WHERE customer_id=? AND product_id=?", (session["uid"], pid))
        on = False
    else:
        ex("INSERT INTO wishlist(customer_id,product_id) VALUES(?,?)", (session["uid"], pid))
        on = True
    return jsonify(ok=True, on=on)
@app.route("/api/chat", methods=["POST"])
def api_chat():
    uid, viewed, wish = shopper()
    r = rc.assistant((request.get_json(silent=True) or {}).get("message", ""), uid, viewed, wish)
    if r["intent"] == "track":
        o = q("SELECT * FROM orders WHERE customer_id=? ORDER BY id DESC LIMIT 1", (uid,), one=True) if uid else None
        r["reply"] = "Please sign in as a customer and I can track your latest order." if not uid else "You have no orders yet." if not o else f"Your latest order #{o['id']} ({o['created_at'][:10]}, {meta('currency', '₹')}{o['total_amount']:,.0f}) is {o['status']}."
    prods = by_ids(r["ids"])
    if prods:
        rc.log("impression", "chat", len(prods))
    return jsonify(reply=r["reply"], chips=r["chips"], products=[pj(p) for p in prods])

if __name__ == "__main__":
    if not os.path.exists(DB):
        raise SystemExit("Run `python generate_data.py` first.")
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")
