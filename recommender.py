"""MarketPulse AI engine.
 1. Hybrid recommender: item-based collaborative filtering (co-purchase cosine, inverse-user-frequency weighted)
    + content-based TF-IDF similarity + popularity/trending prior. Handles cold start.
 2. Offline evaluation (time-based split): HitRate@K, Precision@K, Recall@K, NDCG@K, catalogue coverage.
 3. Search suggestions with typo correction.
 4. Shopping assistant: rule-based NLU (budget, product type, brand, colour, intent) that returns ranked products.
 5. Recommendation tracking (impressions, clicks, add-to-cart, purchases) for CTR analytics."""
import os, re, time, sqlite3, difflib, itertools
from datetime import date, timedelta
import numpy as np, pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize
from catalog import TYPES, BRANDS, COLORS
from settings import DB_PATH as DB, meta
from scipy import sparse
_cache = {}

# ------------------------------------------------------------------ model
def _load():
    con = sqlite3.connect(DB)
    prods = pd.read_sql_query("""SELECT p.id, p.name, p.ptype, p.brand, p.color, p.specs, p.price, p.mrp, p.stock, p.vendor_id, c.name category, v.status vstatus,
        COALESCE(r.a,0) rating, COALESCE(r.n,0) nrev FROM products p JOIN categories c ON c.id=p.category_id JOIN vendors v ON v.id=p.vendor_id
        LEFT JOIN (SELECT product_id, AVG(rating) a, COUNT(*) n FROM reviews GROUP BY product_id) r ON r.product_id=p.id ORDER BY p.id""", con)
    oi = pd.read_sql_query("SELECT o.customer_id u, oi.product_id p, o.created_at ts FROM order_items oi JOIN orders o ON o.id=oi.order_id WHERE o.status!='cancelled'", con, parse_dates=["ts"])
    con.close()
    return prods, oi

def _fit(prods, oi):
    pid = prods.id.values
    idx = {int(p): i for i, p in enumerate(pid)}
    n = len(pid)
    oi = oi[oi.p.isin(idx)]
    users = np.sort(oi.u.unique())
    uidx = {int(u): i for i, u in enumerate(users)}
    R = sparse.csr_matrix((np.ones(len(oi), np.float32), (oi.u.map(uidx).values, oi.p.map(idx).values)), shape=(len(users), n))
    R.sum_duplicates()
    R.data[:] = 1     # sparse user x item matrix
    deg = np.asarray(R.sum(1)).ravel()
    X = normalize(sparse.diags(1 / np.log(2 + deg)) @ R, axis=0)
    S = (X.T @ X).toarray().astype(np.float32)
    np.fill_diagonal(S, 0)       # item-item CF
    text = (prods.ptype + " " + prods.ptype + " " + prods.category + " " + prods.brand + " " + prods.name + " " + prods.specs.fillna("")).values
    T = TfidfVectorizer(stop_words="english", sublinear_tf=True, ngram_range=(1, 2)).fit_transform(text)
    C = (T @ T.T).toarray().astype(np.float32)
    np.fill_diagonal(C, 0)   # content
    ref = oi.ts.max()
    d = lambda a, b: oi[(oi.ts >= ref - pd.Timedelta(days=a)) & (oi.ts < ref - pd.Timedelta(days=b))].p.value_counts()
    c90, c30, p60 = d(90, -1), d(30, -1), d(90, 30)
    pop = np.log1p(np.array([c90.get(p, 0) for p in pid], float))
    pop /= pop.max() or 1
    tr = np.log(np.array([(c30.get(p, 0) / 30 + .05) / (p60.get(p, 0) / 60 + .05) for p in pid]))
    tr = (tr - tr.min()) / ((tr.max() - tr.min()) or 1)
    return dict(pid=pid, idx=idx, users=users, uidx=uidx, R=R, S=S, C=C, pop=pop, trend=tr, prods=prods)

def model():
    if time.time() - _cache.get("t", 0) > 90 or "m" not in _cache:
        prods, oi = _load()
        m = _fit(prods, oi)
        m["act"] = ((prods.vstatus == "approved") & (prods.stock > 0)).values
        _cache.update(t=time.time(), m=m)
    return _cache["m"]
def invalidate():
    _cache.clear()

def _mm(a):
    return a / (a.max(axis=1, keepdims=True) + 1e-9)
WTS = [.55, .25, .2]
def _blend(W, m, wts=None):
    wts = wts or WTS
    return wts[0] * _mm(W @ m["S"]) + wts[1] * _mm(W @ m["C"]) + wts[2] * m["pop"][None, :] + .05 * m["trend"][None, :]

def _user(m, user, viewed, wish):
    n = len(m["pid"])
    w = np.zeros(n, np.float32)
    kind = {}
    bought = np.zeros(n, bool)
    if user in m["uidx"]:
        r = m["R"][m["uidx"][user]].toarray().ravel()
        w += r
        bought = r > 0
        for i in np.where(bought)[0]:
            kind[int(i)] = "bought"
    for p in wish:
        i = m["idx"].get(int(p))
        if i is not None:
            w[i] += 1.5
            kind[i] = "wish"
    for p in viewed:
        i = m["idx"].get(int(p))
        if i is not None:
            w[i] += .8
            kind.setdefault(i, "viewed")
    sc = _blend(w[None, :], m)[0] if w.sum() > 0 else .7 * m["pop"] + .3 * m["trend"]
    return w, kind, bought, sc

def _why(m, w, kind, i):
    if w.sum() > 0:
        contrib = w * (m["S"][:, i] + .6 * m["C"][:, i])
        j = int(np.argmax(contrib))
        if contrib[j] > 0:
            P = m["prods"]
            return {"bought": "Because you bought ", "wish": "Because you saved "}.get(kind.get(j), "Because you viewed ") + f"{P.brand.iat[j]} {P.ptype.iat[j]}"[:34]
    return "Trending now" if m["trend"][i] > .6 else "Popular right now"

def _pick(m, sc, ok, k, cap, why=None):
    sc = np.where(ok, sc, -1e9)
    out, per = [], {}
    for i in np.argsort(-sc):
        if sc[i] < -1e8 or len(out) >= k:
            break
        pt = m["prods"].ptype.iat[i]
        if per.get(pt, 0) >= cap:
            continue
        per[pt] = per.get(pt, 0) + 1
        out.append(dict(id=int(m["pid"][i]), reason=why(i) if why else "", score=float(sc[i])))
    return out

def recommend(user=None, viewed=(), wish=(), k=12, exclude=(), cat=None):
    m = model()
    w, kind, bought, sc = _user(m, user, viewed, wish)
    ok = m["act"] & ~bought
    for p in exclude:
        if int(p) in m["idx"]:
            ok[m["idx"][int(p)]] = False
    if cat:
        ok &= (m["prods"].category == cat).values
    return _pick(m, sc, ok, k, 6 if cat else 2, lambda i: _why(m, w, kind, i))

def trending(k=12, cat=None):
    m = model()
    ok = m["act"].copy()
    if cat:
        ok &= (m["prods"].category == cat).values
    return [r["id"] for r in _pick(m, .5 * m["pop"] + .5 * m["trend"], ok, k, 2)]

def similar(pid, k=12):
    m = model()
    i = m["idx"].get(int(pid))
    if i is None:
        return []
    sc = .35 * _mm(m["S"][i][None, :])[0] + .65 * _mm(m["C"][i][None, :])[0]
    ok = m["act"].copy()
    ok[i] = False
    return [r["id"] for r in _pick(m, sc, ok, k, 99)]

def bought_together(pid, k=2):
    m = model()
    i = m["idx"].get(int(pid))
    if i is None:
        return []
    s = m["S"][i].copy()
    ok = m["act"] & (m["prods"].ptype != m["prods"].ptype.iat[i]).values & (s > 0)
    return [r["id"] for r in _pick(m, s, ok, k, 1)]

# ------------------------------------------------------------------ offline evaluation + weight tuning
def _setup(prods, oi, cut):
    tr = oi[oi.ts < cut]
    te = oi[(oi.ts >= cut) & (oi.ts < cut + pd.Timedelta(days=30))]
    m = _fit(prods, tr)
    idx = m["idx"]
    te = te[te.u.isin(m["uidx"]) & te.p.isin(idx)]
    R = m["R"]
    T = sparse.csr_matrix((np.ones(len(te), np.float32), (te.u.map(m["uidx"]).values, te.p.map(idx).values)), shape=R.shape)
    T.sum_duplicates()
    T.data[:] = 1
    T = T - T.multiply(R)
    T.eliminate_zeros()                      # only items the shopper had not bought before
    ok = (np.asarray(R.sum(1)).ravel() >= 2) & (np.asarray(T.sum(1)).ravel() >= 1)
    sel = np.where(ok)[0]
    if len(sel) > 3000:
        sel = np.random.default_rng(0).choice(sel, 3000, replace=False)
    return m, R[sel].toarray(), T[sel].toarray()
def _metrics(sc, R, T, approved, k):
    sc = np.where((R > 0) | ~approved[None, :], -1e9, sc)
    top = np.argsort(-sc, 1)[:, :k]
    hits = np.take_along_axis(T, top, 1)
    nrel = T.sum(1)
    disc = 1 / np.log2(np.arange(2, k + 2))
    idcg = np.array([disc[:int(min(t, k))].sum() for t in nrel])
    hit_u = (hits.sum(1) > 0).astype(float)
    ndcg_u = (hits * disc).sum(1) / idcg
    return dict(hit=hit_u.mean() * 100, precision=hits.sum(1).mean() / k * 100, recall=(hits.sum(1) / nrel).mean() * 100, ndcg=ndcg_u.mean() * 100, coverage=len(np.unique(top)) / approved.sum() * 100, hit_u=hit_u, ndcg_u=ndcg_u)
def _boot(a, b, n=2000, seed=0):
    """Paired bootstrap over shoppers: mean difference (a-b) in percentage points with a 95% confidence interval."""
    d = a - b
    rng = np.random.default_rng(seed)
    means = d[rng.integers(0, len(d), (n, len(d)))].mean(1)
    lo, hi = np.percentile(means, [2.5, 97.5])
    return d.mean() * 100, lo * 100, hi * 100
def tune():
    """Grid-search the blend weights on an EARLIER window (days -60..-30) so the final test window stays untouched."""
    prods, oi = _load()
    m, R, T = _setup(prods, oi, oi.ts.max() - pd.Timedelta(days=60))
    ap = (prods.vstatus == "approved").values
    best = (-1, list(WTS))
    if len(R) >= 30:
        for a in (.2, .4, .6, .8):
            for b in (0, .1, .25):
                for c in (.1, .3, .5, .7):
                    s = _metrics(_blend(R, m, (a, b, c)), R, T, ap, 10)["ndcg"]
                    if s > best[0]:
                        best = (s, [a, b, c])
    WTS[:] = best[1]
    _cache["tuned"] = best
    return best
def evaluate(k=10):
    if time.time() - _cache.get("et", 0) < 300 and "ev" in _cache:
        return _cache["ev"]
    if "tuned" not in _cache:
        tune()
    prods, oi = _load()
    cut = oi.ts.max() - pd.Timedelta(days=30)
    m, R, T = _setup(prods, oi, cut)
    nu = len(R)
    if nu < 30:
        out = (None, nu, cut, None)
        _cache.update(ev=out, et=time.time())
        return out
    ap = (prods.vstatus == "approved").values
    rng = np.random.default_rng(0)
    methods = {"Random": rng.random(R.shape), "Popularity": np.tile(m["pop"], (nu, 1)), "Content-based": R @ m["C"], "Item-CF (co-purchase)": R @ m["S"], "Hybrid (tuned, served)": _blend(R, m)}
    res = {n: _metrics(s, R, T, ap, k) for n, s in methods.items()}
    df = pd.DataFrame([dict(method=n, **{a: b for a, b in r.items() if not a.endswith("_u")}) for n, r in res.items()])
    hy, po, cf = res["Hybrid (tuned, served)"], res["Popularity"], res["Item-CF (co-purchase)"]
    stats = dict(ndcg_vs_pop=_boot(hy["ndcg_u"], po["ndcg_u"]), hit_vs_pop=_boot(hy["hit_u"], po["hit_u"]), ndcg_vs_cf=_boot(hy["ndcg_u"], cf["ndcg_u"]))
    out = (df, nu, cut, stats)
    _cache.update(ev=out, et=time.time())
    return out

# ------------------------------------------------------------------ tracking (synthetic history + live)
SRC = {"home_rec": ("Home: top picks for you", .09, .20, .40, 1500), "home_viewed": ("Home: because you viewed", .11, .22, .42, 700), "trending": ("Home: trending now", .06, .17, .36, 900),
       "pdp_similar": ("Product page: similar items", .08, .18, .38, 1400), "pdp_bundle": ("Product page: bought together", .13, .25, .45, 600), "pdp_also": ("Product page: also bought", .07, .19, .39, 800), "chat": ("AI assistant chat", .22, .26, .44, 300)}
def ensure_tables():
    con = sqlite3.connect(DB)
    con.execute("CREATE TABLE IF NOT EXISTS rec_daily(day TEXT, source TEXT, impressions INTEGER DEFAULT 0, clicks INTEGER DEFAULT 0, carts INTEGER DEFAULT 0, purchases INTEGER DEFAULT 0, synthetic INTEGER DEFAULT 0, PRIMARY KEY(day, source))")
    if con.execute("SELECT COUNT(*) FROM rec_daily").fetchone()[0] == 0 and meta("dataset", "synthetic") == "synthetic":
        rng = np.random.default_rng(5)
        rows = []
        for d in range(60):
            day = (date.today() - timedelta(days=60 - d)).isoformat()
            for s, (_, ctr, cr, br, vol) in SRC.items():
                imp = int(vol * (1 + d / 90) * rng.uniform(.85, 1.15))
                cl = int(rng.binomial(imp, min(.9, ctr * rng.uniform(.9, 1.1) * (1 + d / 400))))
                ca = int(rng.binomial(cl, cr))
                pu = int(rng.binomial(ca, br))
                rows.append((day, s, imp, cl, ca, pu, 1))
        con.executemany("INSERT INTO rec_daily VALUES(?,?,?,?,?,?,?)", rows)
    con.commit()
    con.close()
def log(event, src, n=1):
    col = {"impression": "impressions", "click": "clicks", "cart": "carts", "purchase": "purchases"}.get(event)
    if not col or src not in SRC:
        return
    con = sqlite3.connect(DB, timeout=5)
    day = date.today().isoformat()
    con.execute("INSERT OR IGNORE INTO rec_daily(day,source) VALUES(?,?)", (day, src))
    con.execute(f"UPDATE rec_daily SET {col}={col}+? WHERE day=? AND source=?", (n, day, src))
    con.commit()
    con.close()
def live_stats():
    con = sqlite3.connect(DB)
    d = pd.read_sql_query("SELECT * FROM rec_daily", con)
    con.close()
    return d

# ------------------------------------------------------------------ search suggestions
def suggest(q):
    q = (q or "").lower().strip()
    m = model()
    P = m["prods"]
    low = {p.lower(): p for p in set(P.ptype) | set(P.brand) | set(P.category) | set(P.brand + " " + P.ptype)}
    corr = None
    words = {w for k in low for w in k.split() if len(w) > 2}
    if q:
        parts = q.split()
        fixed = []
        if len(parts) > 1:
            c = difflib.get_close_matches("".join(parts), list(words), n=1, cutoff=.8)      # "ear buds" -> "earbuds"
            if c:
                fixed = c
        if not fixed:
            for w in parts:
                c = [] if (w in words or len(w) < 3) else difflib.get_close_matches(w, list(words), n=1, cutoff=.72)
                fixed.append(c[0] if c else w)
        if " ".join(fixed) != q:
            corr = " ".join(fixed)
    q2 = corr or q
    out = [v for k, v in low.items() if k.startswith(q2)] + [v for k, v in low.items() if q2 in k and not k.startswith(q2)]
    out = sorted(out, key=len)[:6]
    if q and len(out) < 3:
        out += [low[e] for e in difflib.get_close_matches(q2, list(low), n=3, cutoff=.5) if low[e] not in out]
    toks = q2.split()
    nm = P.name.str.lower()
    ok = m["act"].copy()
    for t in toks:
        ok &= nm.str.contains(re.escape(t[:max(3, len(t) - 1)]), regex=True).values
    ids = [r["id"] for r in _pick(m, m["pop"] + .2 * m["trend"], ok, 4, 99)] if toks else []
    return dict(suggestions=out[:7], correction=corr, ids=ids)

# ------------------------------------------------------------------ shopping assistant (rule-based NLU)
SYN = {"earbud": "Wireless Earbuds with Mic", "earphone": "Wireless Earbuds with Mic", "airpod": "Wireless Earbuds with Mic", "headphone": "Over-Ear Wireless Headphones", "speaker": "Portable Bluetooth Speaker",
       "smartwatch": "Smart Watch with AMOLED Display", "watch": "Smart Watch with AMOLED Display", "power bank": "Power Bank 20000mAh", "powerbank": "Power Bank 20000mAh", "phone": "5G Smartphone 8GB RAM 128GB",
       "mobile": "5G Smartphone 8GB RAM 128GB", "smartphone": "5G Smartphone 8GB RAM 128GB", "charger": "65W Fast Charger with Cable", "t-shirt": "Men's Cotton Round Neck T-Shirt", "tshirt": "Men's Cotton Round Neck T-Shirt",
       "shirt": "Men's Cotton Round Neck T-Shirt", "jeans": "Men's Slim Fit Stretch Jeans", "hoodie": "Unisex Hooded Sweatshirt", "sweatshirt": "Unisex Hooded Sweatshirt", "shoe": "Men's Running Shoes", "sneaker": "Men's Running Shoes",
       "cooker": "Stainless Steel Pressure Cooker 5L", "mixer": "Mixer Grinder 750W with 3 Jars", "grinder": "Mixer Grinder 750W with 3 Jars", "bottle": "Insulated Steel Water Bottle 1L", "lamp": "LED Study Table Lamp",
       "kettle": "Electric Kettle 1.5L", "serum": "Vitamin C Face Serum 30ml", "lipstick": "Matte Liquid Lipstick", "face wash": "Foaming Face Wash 150ml", "facewash": "Foaming Face Wash 150ml", "moisturiser": "Ceramide Moisturising Cream 100g",
       "moisturizer": "Ceramide Moisturising Cream 100g", "cream": "Ceramide Moisturising Cream 100g", "yoga": "Anti-Skid Yoga Mat 6mm", "dumbbell": "Adjustable Dumbbell Set 20kg", "football": "Match Football Size 5", "cricket": "Kashmir Willow Cricket Bat", "book": "Book"}
CATSYN = {"electronic": "Electronics", "gadget": "Electronics", "accessor": "Mobiles & Accessories", "fashion": "Fashion", "cloth": "Fashion", "kitchen": "Home & Kitchen", "home": "Home & Kitchen",
          "beauty": "Beauty", "skincare": "Beauty", "makeup": "Beauty", "sport": "Sports", "fitness": "Sports", "gym": "Sports", "books": "Books"}
GIFT = {"mom": ["Beauty", "Home & Kitchen"], "mother": ["Beauty", "Home & Kitchen"], "wife": ["Beauty", "Home & Kitchen"], "sister": ["Beauty", "Fashion"], "girlfriend": ["Beauty", "Fashion"], "dad": ["Electronics", "Sports"],
        "father": ["Electronics", "Sports"], "brother": ["Electronics", "Sports"], "boyfriend": ["Electronics", "Fashion"], "husband": ["Electronics", "Fashion"], "friend": ["Books", "Electronics"], "kid": ["Books", "Sports"], "child": ["Books", "Sports"]}
def _num(s):
    s = s.replace(",", "").lower()
    return float(s.rstrip("k")) * (1000 if s.endswith("k") else 1)
def _has(t, words):
    return any(re.search(rf"\b{re.escape(w)}", t) for w in words)

def assistant(msg, user=None, viewed=(), wish=()):
    t = (msg or "").lower().strip()
    m = model()
    P = m["prods"]
    cur = meta("currency", "₹")
    vocab = [w for k in list(SYN) + list(CATSYN) for w in k.split() if len(w) > 3] + [b.lower() for bl in BRANDS.values() for b in bl if " " not in b] + [c.lower() for c in COLORS if " " not in c]
    stop = {"under", "below", "between", "above", "gift", "best", "cheap", "cheapest", "budget", "products", "trending", "popular", "recommend", "suggest", "track", "order", "status", "delivery", "discount", "offer", "deals", "price", "rated", "rating", "show", "something", "looking"}
    t = " ".join((difflib.get_close_matches(w, vocab, n=1, cutoff=.75) or [w])[0] if (len(w) >= 5 and w not in vocab and w not in stop and not w.isdigit()) else w for w in t.split())
    N = r"(?:rs\.?|inr|₹)?\s*(\d[\d,]*\.?\d*k?)"
    if _has(t, ["track", "where is my order", "order status", "my order", "delivery status"]):
        return dict(intent="track", reply="", ids=[], chips=["Show trending products", "Best deals today"])
    if re.fullmatch(r"(hi|hello|hey|hii|namaste|good (morning|evening))\W*", t) or t in ("", "start"):
        return dict(intent="greet", reply="Hi! I'm the MarketPulse shopping assistant. Tell me what you need, for example \"best earbuds under 2000\" or \"gift for mom under 1500\".", ids=[], chips=["Best earbuds under 2000", "Gift for dad", "Show trending products", "Best deals today", "Recommend for me"])
    if _has(t, ["help", "what can you do"]):
        return dict(intent="help", reply="I can find products by type, budget, brand and colour, show deals, suggest gifts, give personalised picks, and track your latest order.", ids=[], chips=["Best deals today", "Recommend for me", "Track my order"])
    hi = lo = None
    mm = re.search(rf"between\s*{N}\s*(?:and|to|-)\s*{N}", t)
    if mm:
        lo, hi = sorted((_num(mm.group(1)), _num(mm.group(2))))
    else:
        a = re.search(rf"(?:under|below|less than|within|upto|up to|max|budget(?: of)?|<=?)\s*{N}", t)
        b = re.search(rf"(?:above|over|more than|at least|minimum|>=?)\s*{N}", t)
        hi = _num(a.group(1)) if a else None
        lo = _num(b.group(1)) if b else None
    ptypes = {v for k, v in SYN.items() if re.search(rf"\b{re.escape(k)}(?:s|es)?\b", t)}
    cats = {v for k, v in CATSYN.items() if re.search(rf"\b{re.escape(k)}", t)}
    brands = [b for bl in BRANDS.values() for b in bl if b.lower() in t]
    colors = [c for c in COLORS if c.lower() in t or (c.split()[-1].lower() in t.split() and c.split()[-1].lower() not in ("white", "grey", "pink") or c.lower().split()[0] in t.split())]
    gift = next((g for g in GIFT if re.search(rf"\b{g}\b", t)), None) if "gift" in t else None
    if gift:
        cats = set(GIFT[gift])
    best, cheap, deal, trend, personal = _has(t, ["best", "top rated", "highest rated", "top-rated"]), _has(t, ["cheap", "lowest price", "budget", "affordable"]), _has(t, ["deal", "discount", "offer", "sale"]), _has(t, ["trending", "popular", "bestseller", "best seller", "hot"]), _has(t, ["for me", "recommend", "suggest", "my taste"])
    w, kind, bought, sc = _user(m, user, viewed, wish)
    ok = m["act"].copy()
    if ptypes:
        ok &= P.ptype.isin(ptypes).values
    if cats:
        ok &= P.category.isin(cats).values
    if brands:
        ok &= P.brand.isin(brands).values
    if colors:
        ok &= P.color.isin(colors).values
    if hi:
        ok &= (P.price <= hi).values
    if lo:
        ok &= (P.price >= lo).values
    parsed = bool(ptypes or cats or brands or colors or hi or lo or gift or deal or trend or personal or best or cheap)
    if not parsed:
        fix = suggest(t) 
        if fix["ids"]:
            return dict(intent="fuzzy", reply=f"I wasn't sure what you meant, but these might match \"{msg}\":", ids=fix["ids"], chips=["Best deals today", "Show trending products"])
        return dict(intent="none", reply="I didn't catch that. Try a product, a budget or an occasion, like \"running shoes under 3000\" or \"gift for sister\".", ids=[], chips=["Best earbuds under 2000", "Gift for mom", "Best deals today"])
    disc = ((P.mrp - P.price) / P.mrp).values
    rt = P.rating.values / 5
    score = (.5 * rt + .3 * m["pop"] + .2 * sc) if best else (-P.price.values / P.price.max() + .01 * sc) if cheap else (disc + .1 * m["pop"]) if deal else (.5 * m["pop"] + .5 * m["trend"]) if trend else (.6 * sc + .2 * rt + .2 * m["pop"])
    res = _pick(m, score, ok, 4, 2 if not ptypes else 99)
    ids = [r["id"] for r in res]
    what = (next(iter(ptypes)) if len(ptypes) == 1 else ", ".join(sorted(cats)) if cats else "products")
    lead = "best-rated" if best else "cheapest" if cheap else "biggest deals on" if deal else "trending" if trend else "top"
    if gift:
        reply = f"Gift ideas for your {gift}"
        reply += f" under {cur}{hi:,.0f}:" if hi else ":"
    elif personal:
        reply = "Personalised picks for you:" if (user or viewed) else "Popular picks to get you started:"
    else:
        reply = f"Here are the {lead} {what}" + (f" from {brands[0]}" if brands else "") + (f" under {cur}{hi:,.0f}" if hi else "") + (f" above {cur}{lo:,.0f}" if lo and not hi else "") + (":" if ids else ".")
    if not ids:
        return dict(intent="empty", reply="I couldn't find an exact match. Try a higher budget or fewer filters.", ids=[], chips=["Best deals today", "Show trending products"])
    return dict(intent="products", reply=reply, ids=ids, chips=["Cheapest options", "Best rated", "Show trending products"])
