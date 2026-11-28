"""MarketPulse analytics engine. Every dashboard page (admin and seller) is built from these functions.
Each page function returns {kpis, insights, charts, tables}; vendor=None means whole platform, vendor=<id> filters to one seller."""
import os, sqlite3, itertools, collections
import numpy as np, pandas as pd
from sklearn.cluster import KMeans
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler
from settings import DB_PATH as DB, meta
import functools, time
PAL = ["#146eb4", "#f08804", "#2e8b57", "#c7511f", "#37475a", "#7a9cc6", "#e0b040", "#8f3f3f"]
_c = {}

SYM = "₹"
def inr(x):
    x = float(x)
    if SYM == "₹":
        return f"₹{x/1e7:.2f} Cr" if x >= 1e7 else f"₹{x/1e5:.2f} L" if x >= 1e5 else f"₹{x:,.0f}"
    return f"{SYM}{x/1e6:.2f}M" if x >= 1e6 else f"{SYM}{x/1e3:.1f}k" if x >= 1e4 else f"{SYM}{x:,.0f}"
def NOW():
    """'Today' for the analysis = the latest order timestamp, so historic datasets (e.g. Olist 2018) are treated correctly."""
    data()
    return _c["now"]
def partial_month():
    n = NOW()
    return n.strftime("%Y-%m") if n.day < n.days_in_month else "9999-99"
_PC = {}
NO_SALES = "No sales yet, so there is nothing to analyse. Analytics appear automatically after your first orders. Meanwhile: list products in Catalogue, add clear photos and competitive prices, and check the Orders page for new orders."
THIN = "Not enough sales yet for this analysis (it needs more orders to be meaningful). It fills in automatically as your orders grow."
def _empty_spec(msg): return dict(kpis=[("Orders", "0", "so far")], insights=[msg], charts=[], tables=[])
def cached(fn):
    """Cache a dashboard page per (page, seller) until the database changes or 2 minutes pass.
    A seller with no sales gets a friendly empty page; a seller with only a few sales gets a 'not enough data yet' page instead of an error."""
    @functools.wraps(fn)
    def w(vendor=None):
        key, stamp = (fn.__name__, vendor), os.path.getmtime(DB); hit = _PC.get(key)
        if hit and hit[0] == stamp and time.time() - hit[1] < 120: return hit[2]
        if vendor is None: out = fn(vendor)
        else:
            lines = int((data()[0].vendor_id == vendor).sum())
            if lines == 0: out = _empty_spec(NO_SALES)
            else:
                try: out = fn(vendor)
                except (IndexError, ValueError, TypeError, KeyError, ZeroDivisionError):
                    if lines >= 30: raise
                    out = _empty_spec(THIN)
        _PC[key] = (stamp, time.time(), out); return out
    return w
def pc(a, b):
    return 0.0 if not b else (a - b) / b * 100
def L(x, n=0):
    return [None if pd.isna(i) else round(float(i), n) for i in x]
def ds(label, data, color=None, dash=False, type=None, fill=False, points=False):
    return dict(label=label, data=data, color=color, dash=dash, type=type, fill=fill, points=points)
def ch(id, title, type, labels, datasets, span=1, note="", stacked=False):
    return dict(id=id, title=title, type=type, labels=labels, datasets=datasets, span=span, note=note, stacked=stacked)
def tb(title, cols, rows, span=2, heat=False, note=""):
    return dict(title=title, cols=cols, rows=rows, span=span, heat=heat, note=note)

def data():
    m = os.path.getmtime(DB)
    if _c.get("m") != m:
        c = sqlite3.connect(DB)
        s = pd.read_sql_query("""SELECT oi.id item_id, oi.order_id, oi.product_id, oi.vendor_id, oi.quantity qty, oi.unit_price, oi.quantity*oi.unit_price revenue,
            o.customer_id, o.status, o.payment_method pay, o.ship_city city, o.ship_state state, o.created_at ts, o.delivered_at dts, o.total_amount,
            p.name pname, p.ptype, p.brand, p.cost, p.mrp, p.price list_price, c.name category, v.shop_name, v.commission_rate
            FROM order_items oi JOIN orders o ON o.id=oi.order_id JOIN products p ON p.id=oi.product_id JOIN categories c ON c.id=p.category_id JOIN vendors v ON v.id=oi.vendor_id""", c)
        s["ts"] = pd.to_datetime(s.ts)
        s["dts"] = pd.to_datetime(s.dts)
        s["month"] = s.ts.dt.strftime("%Y-%m")
        s["date"] = s.ts.dt.normalize()
        s["hour"] = s.ts.dt.hour
        s["dow"] = s.ts.dt.dayofweek
        s["profit"] = s.revenue - s.qty * s.cost
        s["days"] = (s.dts - s.ts).dt.total_seconds() / 86400
        rt = pd.read_sql_query("SELECT order_item_id item_id, reason FROM returns", c)
        s["returned"] = s.item_id.isin(rt.item_id)
        r = pd.read_sql_query("""SELECT r.product_id, r.customer_id, r.rating, r.comment, p.vendor_id, p.name pname, p.ptype, c.name category, v.shop_name
            FROM reviews r JOIN products p ON p.id=r.product_id JOIN categories c ON c.id=p.category_id JOIN vendors v ON v.id=p.vendor_id""", c)
        f = pd.read_sql_query("SELECT f.*, p.vendor_id, c.name category FROM product_funnel f JOIN products p ON p.id=f.product_id JOIN categories c ON c.id=p.category_id", c)
        names = pd.read_sql_query("SELECT id, name FROM users", c).set_index("id").name.to_dict()
        globals()["SYM"] = meta("currency", "₹")
        _c.update(now=s.ts.max(), m=m, s=s, r=r, f=f, rt=rt.merge(s[["item_id", "category", "vendor_id"]], on="item_id"), names=names)
        c.close()
    return _c["s"], _c["r"], _c["f"]

def _a(vendor):
    s, r, f = data()
    a = s if vendor is None else s[s.vendor_id == vendor]
    return s, a, a[a.status != "cancelled"], (r if vendor is None else r[r.vendor_id == vendor]), (f if vendor is None else f[f.vendor_id == vendor])

def monthly(v):
    return v.groupby("month").agg(revenue=("revenue", "sum"), orders=("order_id", "nunique")).reset_index()
def complete(g):
    return g[g.month < partial_month()]

def forecast_series(g, n=3):
    """Log-linear trend x shrunk seasonal index, with an 80% band from residual spread. Explainable; swap for Prophet/SARIMA with 24+ months."""
    h = complete(g).tail(12)
    if len(h) < 6:
        return []
    x = np.arange(len(h))
    y = np.log(h.revenue.values)
    b, a = np.polyfit(x, y, 1)
    res = y - (a + b * x)
    sig = res.std() or .05
    idx = pd.Series(res).groupby(pd.to_datetime(h.month + "-01").dt.month.values).mean().to_dict()
    last = pd.Period(h.month.iloc[-1], "M")
    out = []
    for k in range(1, n + 1):
        p = last + k
        mu = a + b * (len(h) - 1 + k) + .5 * idx.get(p.month, 0)
        out.append((str(p), float(np.exp(mu)), float(np.exp(mu - 1.28 * sig)), float(np.exp(mu + 1.28 * sig))))
    return out

def rfm(v, k=4):
    d = v.groupby("customer_id").agg(last=("ts", "max"), frequency=("order_id", "nunique"), monetary=("revenue", "sum")).reset_index()
    if len(d) < 12:
        d["recency"] = 0
        d["segment"] = "All customers"
        return d
    d["recency"] = (d["last"].max() + pd.Timedelta(days=1) - d["last"]).dt.days
    X = StandardScaler().fit_transform(np.log1p(d[["recency", "frequency", "monetary"]]))
    d["cl"] = KMeans(n_clusters=k, n_init=10, random_state=42).fit_predict(X)
    g = d.groupby("cl")[["recency", "frequency", "monetary"]].mean()
    sc = (-g.recency).rank() + g.frequency.rank() + g.monetary.rank()
    lab = dict(zip(sc.sort_values().index, ["Lost", "At Risk", "Loyal", "Champions"]))
    d["segment"] = d.cl.map(lab)
    return d

# ---------------------------------------------------------------- pages
@cached
def overview(vendor=None):
    s, a, v, rr, f = _a(vendor)
    g = monthly(v)
    gc = complete(g)
    fc = forecast_series(g)
    rev, orders = v.revenue.sum(), v.order_id.nunique()
    oc = v.groupby("customer_id").order_id.nunique()
    dl = a[a.status == "delivered"]
    cur = NOW().strftime("%Y-%m")
    mtd = v[v.month == cur].revenue.sum()
    canc = (a.drop_duplicates("order_id").status == "cancelled").mean() * 100
    comm = (v.revenue * v.commission_rate / 100).sum()
    k = [("Gross merchandise value" if vendor is None else "Revenue", inr(rev), f"{orders:,} orders"), ("Month to date", inr(mtd), "current month"),
         ("Average order value", inr(v.groupby("order_id").revenue.sum().mean()), "per order"), ("Repeat customers", f"{(oc > 1).mean()*100:.1f}%", f"{len(oc):,} buyers"),
         ("Return rate", f"{dl.returned.mean()*100:.1f}%", "of delivered items"), ("Cancellation rate", f"{canc:.1f}%", "of all orders"),
         ("Platform commission" if vendor is None else "Commission payable", inr(comm), "marketplace fee")]
    ins = []
    if len(gc) > 1:
        ins.append(f"Last full month ({gc.month.iloc[-1]}) revenue was {inr(gc.revenue.iloc[-1])}, {pc(gc.revenue.iloc[-1], gc.revenue.iloc[-2]):+.1f}% vs the month before.")
    if len(gc):
        b = gc.loc[gc.revenue.idxmax()]
        ins.append(f"Best month so far: {b.month} with {inr(b.revenue)}." + (" Festive-season demand (October) is the main driver." if b.month.endswith("-10") else ""))
    cs = v.groupby("category").revenue.sum().sort_values(ascending=False)
    ins.append(f"{cs.index[0]} is the largest category with {cs.iloc[0]/cs.sum()*100:.0f}% of revenue.")
    o1 = a.drop_duplicates("order_id")
    cr = o1.groupby("pay").apply(lambda x: (x.status == "cancelled").mean() * 100, include_groups=False)
    if "COD" in cr and "UPI" in cr and cr["UPI"] > 0:
        ins.append(f"Cash-on-delivery orders are cancelled {cr['COD']/cr['UPI']:.1f}x more often than UPI orders ({cr['COD']:.1f}% vs {cr['UPI']:.1f}%). Nudging buyers to prepay would cut losses.")
    rc = dl.groupby("category").returned.mean().sort_values(ascending=False)
    if len(rc):
        ins.append(f"{rc.index[0]} has the highest return rate at {rc.iloc[0]*100:.1f}%.")
    lab = gc.month.tolist() + [x[0] for x in fc]
    pad = [None] * len(gc)
    last = float(gc.revenue.iloc[-1]) if len(gc) else None
    ch1 = ch("c1", "Monthly revenue with 3-month forecast (80% band)", "line", lab, [ds("Actual", L(gc.revenue) + [None] * len(fc), PAL[0]),
        ds("Forecast", pad[:-1] + [last] + L([x[1] for x in fc]), PAL[1], True), ds("Upper", pad[:-1] + [last] + L([x[3] for x in fc]), "#c9d3de", True), ds("Lower", pad[:-1] + [last] + L([x[2] for x in fc]), "#c9d3de", True)], 2)
    pay = o1.pay.value_counts()
    st = v.groupby("state").revenue.sum().nlargest(8)
    return dict(kpis=k, insights=ins, charts=[ch1, ch("c2", "Revenue share by category", "doughnut", cs.index.tolist(), [ds("Revenue", L(cs))]),
        ch("c3", "Orders by payment method", "doughnut", pay.index.tolist(), [ds("Orders", L(pay))]), ch("c4", "Top states by revenue", "hbar", st.index.tolist(), [ds("Revenue (₹)", L(st), PAL[0])])], tables=[])

@cached
def sales(vendor=None):
    s, a, v, rr, f = _a(vendor)
    d = v.groupby("date").revenue.sum().asfreq("D", fill_value=0)
    d7 = d.rolling(7, center=True, min_periods=1).mean()
    tail = d.tail(150)
    g = complete(monthly(v))
    g["growth"] = g.revenue.pct_change() * 100
    od = v.drop_duplicates("order_id").groupby("date").size().asfreq("D", fill_value=0)
    dow = od.groupby(od.index.dayofweek).mean()
    hr = v.drop_duplicates("order_id").groupby("hour").size().reindex(range(24), fill_value=0)
    aov = v.groupby(["month", "order_id"]).revenue.sum().groupby("month").mean()
    cum = d.cumsum()
    wk = (dow.iloc[5:].mean() / dow.iloc[:5].mean() - 1) * 100
    ph = int(hr.idxmax())
    ins = [f"Peak ordering hour is {ph}:00-{ph+1}:00; {hr.iloc[19:23].sum()/hr.sum()*100:.0f}% of orders arrive between 7 pm and 11 pm.",
        f"Weekends see {wk:+.0f}% more orders per day than weekdays."]
    oct_ = g[g.month.str.endswith("-10")] 
    if len(oct_) and len(g) > 4:
        ins.append(f"October revenue is {pc(oct_.revenue.iloc[-1], g[~g.month.str.endswith('-10')].revenue.mean()):+.0f}% vs the average of other months.")
    z = (d - d7) / (d - d7).std()
    lows = z[z < -3]
    if len(lows) and vendor is None:
        ins.append(f"{lows.index[0]:%d %b %Y} shows an abnormal revenue crash ({d[lows.index[0]]/max(d7[lows.index[0]],1)*100:.0f}% of the trend): a likely outage, worth investigating.")
    return dict(kpis=[("Best day", inr(d.max()), f"{d.idxmax():%d %b %Y}"), ("Avg daily revenue", inr(d[d > 0].mean()), "active days"), ("Peak hour", f"{ph}:00", "orders"), ("Weekend lift", f"{wk:+.0f}%", "vs weekdays")], insights=ins, tables=[],
        charts=[ch("s1", "Daily revenue with 7-day moving average (last 150 days)", "line", [x.strftime("%d %b") for x in tail.index], [ds("Daily", L(tail), "#b8c7d9"), ds("7-day average", L(d7.loc[tail.index]), PAL[1])], 2),
        ch("s2", "Month-on-month growth (%)", "bar", g.month.tolist(), [ds("Growth %", L(g.growth, 1), PAL[0])]), ch("s3", "Average orders by weekday", "bar", ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"], [ds("Orders / day", L(dow, 1), PAL[2])]),
        ch("s4", "Orders by hour of day", "bar", [f"{h}h" for h in range(24)], [ds("Orders", L(hr), PAL[0])], 2), ch("s5", "Average order value by month (₹)", "line", aov.index.tolist(), [ds("AOV", L(aov), PAL[3])]),
        ch("s6", "Cumulative revenue", "line", [x.strftime("%b %y") for x in cum.index[::7]], [ds("Cumulative (₹)", L(cum.iloc[::7]), PAL[4], fill=True)])])

@cached
def customers(vendor=None):
    s, a, v, rr, f = _a(vendor)
    R = rfm(v)
    names = _c["names"]
    seg = R.groupby("segment").agg(n=("customer_id", "count"), rev=("monetary", "sum"), fr=("frequency", "mean"), rc=("recency", "mean")).reindex(["Champions", "Loyal", "At Risk", "Lost"]).dropna()
    first = v.groupby("customer_id").month.min().rename("cohort")
    x = v[["customer_id", "month"]].drop_duplicates().join(first, on="customer_id")
    x["k"] = (pd.PeriodIndex(x.month, freq="M") - pd.PeriodIndex(x.cohort, freq="M")).map(lambda o: o.n)
    pt = x.pivot_table(index="cohort", columns="k", values="customer_id", aggfunc="nunique")
    pt = pt[pt.index < partial_month()].tail(10)
    rows = [[i, int(pt.loc[i, 0])] + [("" if pd.isna(pt.loc[i, j]) else round(pt.loc[i, j] / pt.loc[i, 0] * 100)) for j in range(0, 7) if j in pt.columns][1:] for i in pt.index]
    nm = v.groupby("month").customer_id.apply(lambda c: set(c))
    seen = set()
    new, ret = [], []
    for m in nm.index:
        new.append(len(nm[m] - seen))
        ret.append(len(nm[m] & seen))
        seen |= nm[m]
    top = R.sort_values("monetary", ascending=False).head(10)
    risk = R[R.segment.isin(["At Risk", "Lost"])].sort_values("monetary", ascending=False).head(8)
    cty = v.groupby("city").revenue.sum().nlargest(8)
    ins = []
    if "Champions" in seg.index:
        ch_ = seg.loc["Champions"]
        ins.append(f"Champions are {ch_.n/seg.n.sum()*100:.0f}% of customers but generate {ch_.rev/seg.rev.sum()*100:.0f}% of revenue.")
    if "At Risk" in seg.index:
        ins.append(f"{int(seg.loc['At Risk'].n)} customers are 'At Risk' (average {seg.loc['At Risk'].rc:.0f} days since last order). A win-back offer could recover part of {inr(seg.loc['At Risk'].rev)} lifetime spend.")
    ins.append(f"Top 10% of customers contribute {R.sort_values('monetary', ascending=False).head(max(1, len(R)//10)).monetary.sum()/R.monetary.sum()*100:.0f}% of revenue.")
    return dict(kpis=[("Customers", f"{len(R):,}", "with orders"), ("Avg lifetime value", inr(R.monetary.mean()), "per customer"), ("Orders per customer", f"{R.frequency.mean():.2f}", "average"), ("Median days since last order", f"{R.recency.median():.0f}", "recency")], insights=ins,
        charts=[ch("u1", "Customer segments (RFM + K-Means)", "doughnut", seg.index.tolist(), [ds("Customers", L(seg.n))]), ch("u2", "Revenue by segment (₹)", "bar", seg.index.tolist(), [ds("Revenue", L(seg.rev), PAL[0])]),
                ch("u3", "New vs returning buyers per month", "bar", nm.index.tolist(), [ds("New", new, PAL[0]), ds("Returning", ret, PAL[1])], 2, stacked=True), ch("u4", "Top cities by revenue", "hbar", cty.index.tolist(), [ds("Revenue (₹)", L(cty), PAL[2])])],
        tables=[tb("Cohort retention: % of each monthly cohort that ordered again (M+n)", ["Cohort", "Size"] + [f"M+{j}" for j in range(1, 7)], rows, 2, True, "Dark cells = strong retention."),
                tb("Top customers by lifetime value", ["Customer", "Orders", "Spend", "Days since last", "Segment"], [[names.get(int(r.customer_id), r.customer_id), int(r.frequency), inr(r.monetary), int(r.recency), r.segment] for r in top.itertuples()], 1),
                tb("Win-back watchlist (At Risk / Lost, highest spend)", ["Customer", "Orders", "Spend", "Days since last"], [[names.get(int(r.customer_id), r.customer_id), int(r.frequency), inr(r.monetary), int(r.recency)] for r in risk.itertuples()], 1)])

@cached
def products(vendor=None):
    s, a, v, rr, f = _a(vendor)
    pr = v.groupby(["product_id", "pname", "ptype", "category"]).agg(units=("qty", "sum"), revenue=("revenue", "sum"), profit=("profit", "sum")).reset_index().sort_values("revenue", ascending=False)
    pr["cum"] = pr.revenue.cumsum() / pr.revenue.sum() * 100
    pr["abc"] = np.where(pr.cum <= 70, "A", np.where(pr.cum <= 90, "B", "C"))
    n = len(pr)
    ab = pr.abc.value_counts().reindex(["A", "B", "C"], fill_value=0)
    pts = [int(n * q / 20) for q in range(1, 21)]
    band = pd.cut(v.list_price, [0, 500, 1000, 2500, 5000, 1e7], labels=["Under ₹500", "₹500-999", "₹1,000-2,499", "₹2,500-4,999", "₹5,000+"]).value_counts().sort_index()
    avg = rr.groupby("product_id").rating.agg(["mean", "count"])
    sc = pr.merge(avg, left_on="product_id", right_index=True)
    sc = sc[sc["count"] >= 5]
    # market basket on product type: support / confidence / lift
    bs = v.groupby("order_id").ptype.apply(lambda x: sorted(set(x)))
    N = len(bs)
    single = collections.Counter(itertools.chain.from_iterable(bs))
    pair = collections.Counter(itertools.chain.from_iterable(itertools.combinations(b, 2) for b in bs if len(b) > 1))
    bk = sorted([(x, y, n_, n_ / N * 100, n_ / single[x] * 100, (n_ / single[x]) / (single[y] / N)) for (x, y), n_ in pair.items() if n_ >= (30 if vendor is None else 8)], key=lambda t: -t[5])[:10]
    fn = f.groupby("category")[["views", "cart_adds", "orders"]].sum()
    fn["cvr"] = fn.orders / fn.views * 100
    tot = f[["views", "cart_adds", "orders"]].sum()
    top = pr.head(10)
    bot = pr[pr.units > 0].tail(8)
    ins = [f"Pareto: {ab['A']} products ({ab['A']/n*100:.0f}% of the catalogue) generate 70% of revenue; {ab['C']} 'C' products add only 10%."]
    if len(bk):
        ins.append(f"Strongest bundle: customers who buy '{bk[0][0]}' are {bk[0][5]:.1f}x more likely to also buy '{bk[0][1]}' (lift {bk[0][5]:.1f}).")
    if len(tot) and tot.views and tot.cart_adds:
        ins.append(f"Overall browse-to-purchase conversion is {tot.orders/tot.views*100:.2f}%; {tot.cart_adds/tot.views*100:.1f}% of views reach the cart and {tot.orders/tot.cart_adds*100:.0f}% of carts convert.")
    tables = [tb("Top 10 products by revenue", ["Product", "Category", "Units", "Revenue", "Profit"], [[r.pname, r.category, int(r.units), inr(r.revenue), inr(r.profit)] for r in top.itertuples()], 2),
              tb("Association rules (product type pairs)", ["If customer buys", "Also buys", "Orders", "Support %", "Confidence %", "Lift"], [[x, y, n_, f"{su:.2f}", f"{co:.1f}", f"{li:.1f}"] for x, y, n_, su, co, li in bk], 2, note="Lift above 1 means the two items are bought together more than chance."),
              tb("Slow movers (lowest revenue among sold products)", ["Product", "Units", "Revenue"], [[r.pname, int(r.units), inr(r.revenue)] for r in bot.itertuples()], 1),
              tb("Browse-to-buy funnel by category", ["Category", "Views", "Cart adds", "Orders", "Conversion %"], [[i, f"{int(r.views):,}", f"{int(r.cart_adds):,}", f"{int(r.orders):,}", f"{r.cvr:.2f}"] for i, r in fn.sort_values("cvr", ascending=False).iterrows()], 1)]
    if vendor is not None:   # seller-only extras: inventory cover and price benchmark
        con = sqlite3.connect(DB)
        inv = pd.read_sql_query("SELECT id product_id, name, ptype, price, stock FROM products WHERE vendor_id=?", con, params=(vendor,))
        mk = pd.read_sql_query("SELECT ptype, AVG(price) mkt FROM products GROUP BY ptype", con)
        con.close()
        last30 = s[(s.vendor_id == vendor) & (s.status != "cancelled") & (s.ts >= s.ts.max() - pd.Timedelta(days=30))].groupby("product_id").qty.sum()
        inv["v30"] = inv.product_id.map(last30).fillna(0) / 30
        inv["cover"] = np.where(inv.v30 > 0, inv.stock / inv.v30, 999)
        low = inv[(inv.cover < 14) & (inv.v30 > 0)].sort_values("cover").head(10)
        inv = inv.merge(mk, on="ptype")
        inv["gap"] = (inv.price / inv.mkt - 1) * 100
        tables += [tb("Reorder alerts (stock cover under 14 days)", ["Product", "Stock", "Sales/day (30d)", "Days of cover"], [[r.name, int(r.stock), f"{r.v30:.1f}", f"{r.cover:.0f}"] for r in low.itertuples()], 1, note="Cover = stock / recent daily sales."),
                   tb("Price benchmark vs marketplace average (same product type)", ["Product", "Your price", "Market avg", "Gap"], [[r.name, inr(r.price), inr(r.mkt), f"{r.gap:+.0f}%"] for r in inv.reindex(inv.gap.abs().sort_values(ascending=False).index).head(10).itertuples()], 1)]
        ins.append(f"{len(low)} of your products will run out within 14 days at the current sales pace." if len(low) else "No product is at immediate risk of stock-out.")
    return dict(kpis=[("Active products", f"{n:,}", "with sales"), ("A-class products", f"{ab['A']}", "70% of revenue"), ("Gross margin", f"{v.profit.sum()/v.revenue.sum()*100:.1f}%", "on sales"), ("Units sold", f"{int(v.qty.sum()):,}", "")], insights=ins, tables=tables,
        charts=[ch("p1", "Pareto curve: cumulative revenue vs share of products", "line", [f"{q*5}%" for q in range(1, 21)], [ds("Cumulative revenue %", L(pr.cum.iloc[[max(0, i - 1) for i in pts]], 1), PAL[0], fill=True)], 2),
                ch("p2", "Units sold by price band", "bar", band.index.astype(str).tolist(), [ds("Units", L(pd.Series(v.groupby(pd.cut(v.list_price, [0, 500, 1000, 2500, 5000, 1e7], labels=band.index)).qty.sum())), PAL[2])]),
                ch("p3", "Profit by category (₹)", "bar", v.groupby("category").profit.sum().sort_values(ascending=False).index.tolist(), [ds("Profit", L(v.groupby("category").profit.sum().sort_values(ascending=False)), PAL[1])]),
                ch("p4", "Rating vs units sold (products with 5+ reviews)", "scatter", [], [ds("Products", [dict(x=round(r.mean, 2), y=int(r.units), label=r.pname) for r in sc.itertuples()], PAL[0], points=True)], 2, note="Do better-rated products sell more?")])

@cached
def quality(vendor=None):
    s, a, v, rr, f = _a(vendor)
    rt = _c["rt"]
    rt = rt if vendor is None else rt[rt.vendor_id == vendor]
    dl = a[a.status == "delivered"]
    rc = dl.groupby("category").returned.mean().sort_values(ascending=False) * 100
    dist = rr.rating.value_counts().reindex([1, 2, 3, 4, 5], fill_value=0)
    rr = rr.assign(sent=np.where(rr.rating >= 4, "Positive", np.where(rr.rating == 3, "Neutral", "Negative")))
    sent = rr.groupby(["category", "sent"]).size().unstack(fill_value=0).reindex(columns=["Positive", "Neutral", "Negative"], fill_value=0)
    stop = {"the", "a", "is", "of", "for", "and", "to", "it", "not", "as", "in", "this", "with", "within", "be", "was", "very", "than", "below"}
    words = collections.Counter(w.strip(".,").lower() for t in rr[rr.rating <= 2].comment for w in t.split() if w.lower().strip(".,") not in stop).most_common(8)
    lowp = rr.groupby(["pname"]).rating.agg(["mean", "count"])
    lowp = lowp[lowp["count"] >= 6].sort_values("mean").head(8)
    reasons = rt.reason.value_counts()
    ins = [f"Average rating is {rr.rating.mean():.2f}/5; {(rr.rating <= 2).mean()*100:.0f}% of reviews are negative (1-2 stars)."]
    if len(rc):
        ins.append(f"{rc.index[0]} returns run at {rc.iloc[0]:.1f}% versus {rc.iloc[-1]:.1f}% in {rc.index[-1]}.")
    if len(reasons):
        ins.append(f"Most common return reason: '{reasons.index[0]}' ({reasons.iloc[0]/reasons.sum()*100:.0f}% of returns).")
    if vendor is None and dl.returned.mean() > 0:
        vr = dl.groupby("shop_name").returned.mean() * 100
        ins.append(f"{vr.idxmax()} has a {vr.max():.1f}% return rate, {vr.max()/dl.returned.mean()/100:.1f}x the platform average. Recommend a seller quality review.")
    return dict(kpis=[("Average rating", f"{rr.rating.mean():.2f}", f"{len(rr):,} reviews"), ("Return rate", f"{dl.returned.mean()*100:.1f}%", "delivered items"), ("Avg delivery time", f"{dl.days.mean():.1f} days", "order to delivery"), ("Negative reviews", f"{(rr.rating <= 2).mean()*100:.0f}%", "1-2 stars")], insights=ins,
        charts=[ch("q1", "Rating distribution", "bar", ["1★", "2★", "3★", "4★", "5★"], [ds("Reviews", L(dist), PAL[1])]), ch("q2", "Review sentiment by category", "bar", sent.index.tolist(), [ds(c, L(sent[c]), col) for c, col in zip(sent.columns, [PAL[2], "#c9d3de", PAL[3]])], 1, stacked=True),
                ch("q3", "Return rate by category (%)", "hbar", rc.index.tolist(), [ds("Return %", L(rc, 1), PAL[3])]), ch("q4", "Return reasons", "doughnut", reasons.index.tolist(), [ds("Returns", L(reasons))]),
                ch("q5", "Words in 1-2 star reviews", "hbar", [w for w, _ in words], [ds("Mentions", [n for _, n in words], PAL[4])])],
        tables=[tb("Lowest rated products (6+ reviews)", ["Product", "Avg rating", "Reviews"], [[i, f"{r['mean']:.2f}", int(r["count"])] for i, r in lowp.iterrows()], 2)])

@cached
def forecast_page(vendor=None):
    s, a, v, rr, f = _a(vendor)
    g = monthly(v)
    gc = complete(g)
    fc = forecast_series(g)
    d = v.groupby("date").revenue.sum().asfreq("D", fill_value=0)
    d7 = d.rolling(15, center=True, min_periods=3).median()
    z = (d - d7) / (d - d7).std()
    an = z[z.abs() > 3]
    lab = gc.month.tolist() + [x[0] for x in fc]
    last = float(gc.revenue.iloc[-1])
    pad = [None] * (len(gc) - 1)
    o = v.groupby("order_id").agg(cust=("customer_id", "first"), total=("revenue", "sum"), nitems=("qty", "sum"), lines=("item_id", "count"), hour=("hour", "first"), cod=("pay", lambda x: int(x.iloc[0] == "COD")), status=("status", "first"), city=("city", "first"), ts=("ts", "first"))
    allo = s[s.vendor_id == vendor] if vendor else s
    o["n_prev"] = o.groupby("cust").cumcount()
    iso = IsolationForest(contamination=.002, random_state=1, n_estimators=150).fit(o[["total", "nitems", "lines", "hour", "cod", "n_prev"]])
    o["score"] = -iso.score_samples(o[["total", "nitems", "lines", "hour", "cod", "n_prev"]])
    sus = o.sort_values("score", ascending=False).head(10)
    ins = [f"Forecast: {fc[0][0]} revenue of about {inr(fc[0][1])} (80% range {inr(fc[0][2])} to {inr(fc[0][3])})." if fc else "Not enough history for a forecast.", f"{len(an)} days deviate more than 3 standard deviations from the local trend."]
    ins.append(f"Isolation Forest flags the {len(sus)} most unusual orders: their median amount is {inr(sus.total.median())} vs {inr(o.total.median())} overall, {int((sus.hour <= 5).sum())} were placed between midnight and 5 am and {int(sus.cod.sum())} used cash on delivery. Review them manually before acting.")
    return dict(kpis=[(f"Forecast {x[0]}", inr(x[1]), f"{inr(x[2])} - {inr(x[3])}") for x in fc[:3]] + [("Anomalous days", str(len(an)), "|z| > 3")], insights=ins,
        charts=[ch("f1", "Revenue forecast with prediction band", "line", lab, [ds("Actual", L(gc.revenue) + [None] * len(fc), PAL[0]), ds("Forecast", pad + [last] + L([x[1] for x in fc]), PAL[1], True), ds("Upper (90th pct)", pad + [last] + L([x[3] for x in fc]), "#c9d3de", True), ds("Lower (10th pct)", pad + [last] + L([x[2] for x in fc]), "#c9d3de", True)], 2),
                ch("f2", "Daily revenue and anomalies", "line", [x.strftime("%d %b %y") for x in d.index], [ds("Daily revenue", L(d), "#b8c7d9"), ds("Anomaly", [float(d[i]) if i in an.index else None for i in d.index], "#c7511f", points=True)], 2)],
        tables=[tb("Forecast table", ["Month", "Forecast", "Low", "High"], [[m, inr(x), inr(lo), inr(hi)] for m, x, lo, hi in fc], 1, note="Log-linear trend x seasonal index. Band from residual spread."),
                tb("Anomalous days", ["Date", "Revenue", "Local trend", "z-score"], [[f"{i:%d %b %Y}", inr(d[i]), inr(d7[i]), f"{z[i]:+.1f}"] for i in an.index[:8]], 1),
                tb("Suspicious orders (Isolation Forest)", ["Order", "Customer", "Amount", "Items", "Hour", "Payment", "Status", "Risk score"], [[f"#{i}", _c["names"].get(int(r.cust), r.cust), inr(r.total), int(r.nitems), f"{int(r.hour)}:00", "COD" if r.cod else "Prepaid", r.status, f"{r.score:.2f}"] for i, r in sus.iterrows()], 2)])

@cached
def vendors_page(vendor=None):
    s, r, f = data()
    v = s[s.status != "cancelled"]
    allp = s.drop_duplicates("order_id")
    g = v.groupby(["vendor_id", "shop_name", "commission_rate"]).agg(revenue=("revenue", "sum"), orders=("order_id", "nunique"), units=("qty", "sum")).reset_index()
    dl = s[s.status == "delivered"]
    g = g.merge(dl.groupby("vendor_id").agg(ret=("returned", "mean"), days=("days", "mean")), on="vendor_id").merge(r.groupby("vendor_id").rating.mean().rename("rating"), on="vendor_id", how="left")
    cr = s.drop_duplicates("order_id").groupby("vendor_id").apply(lambda x: (x.status == "cancelled").mean(), include_groups=False).rename("canc")
    g = g.merge(cr, on="vendor_id", how="left")
    g["rating"] = g.rating.fillna(3)
    mm = lambda x: (x - x.min()) / ((x.max() - x.min()) or 1)
    g["score"] = (35 * g.rating / 5 + 25 * (1 - mm(g.ret)) + 20 * (1 - mm(g.days)) + 20 * mm(g.revenue)).round(1)
    g["comm"] = g.revenue * g.commission_rate / 100
    g = g.sort_values("score", ascending=False)
    avg = dl.returned.mean()
    flag = lambda x: "High returns" if x.ret > 2 * avg else ("Slow delivery" if x.days > g.days.mean() * 1.4 else "OK")
    top = g.iloc[0]
    bad = g.sort_values("ret").iloc[-1]
    ins = [f"{top.shop_name} leads the leaderboard with a score of {top.score}.", (f"{bad.shop_name}: return rate {bad.ret*100:.1f}% ({bad.ret/avg:.1f}x platform average) and rating {bad.rating:.2f}: candidate for review or suspension." if avg > 0 else f"No returns data in this dataset. Slowest seller for delivery: {g.sort_values('days').iloc[-1].shop_name} ({g.days.max():.1f} days)."),
        f"Top 3 sellers hold {g.revenue.head(3).sum()/g.revenue.sum()*100:.0f}% of GMV, a concentration risk for the marketplace."]
    return dict(kpis=[("Active sellers", str(len(g)), "with sales"), ("Total commission", inr(g.comm.sum()), "earned"), ("Avg seller rating", f"{g.rating.mean():.2f}", ""), ("Avg delivery", f"{g.days.mean():.1f} days", "")], insights=ins,
        charts=[ch("v1", "Revenue vs return rate (each dot is a seller)", "scatter", [], [ds("Sellers", [dict(x=round(x.ret * 100, 2), y=round(x.revenue), label=x.shop_name) for x in g.itertuples()], PAL[0], points=True)], 2, note="Top-left is ideal: high revenue, low returns."),
                ch("v2", "Commission earned by seller", "doughnut", g.shop_name.tolist(), [ds("Commission", L(g.comm))]), ch("v3", "Average delivery days", "hbar", g.shop_name.tolist(), [ds("Days", L(g.days, 1), PAL[1])], 2)],
        tables=[tb("Seller performance scorecard", ["#", "Seller", "Revenue", "Orders", "Rating", "Return %", "Delivery (d)", "Cancel %", "Commission", "Score", "Flag"],
                   [[i + 1, x.shop_name, inr(x.revenue), x.orders, f"{x.rating:.2f}", f"{x.ret*100:.1f}", f"{x.days:.1f}", f"{x.canc*100:.1f}", inr(x.comm), x.score, flag(x)] for i, x in enumerate(g.itertuples())], 2,
                   note="Score = 35% rating + 25% low returns + 20% fast delivery + 20% revenue (min-max scaled).")])

@cached
def recommender_page(vendor=None):
    import recommender as rc
    ev, nu, cut, stt = rc.evaluate(10)
    live = rc.live_stats()
    w = rc.WTS
    nm = {k: v[0] for k, v in rc.SRC.items()}
    if ev is None:
        return dict(kpis=[("Eval shoppers", str(nu), "need 30+ repeat buyers")], charts=[], tables=[], insights=[f"Offline evaluation needs shoppers with at least 2 earlier purchases and a new purchase in the last 30 days; only {nu} qualify. This is normal for marketplaces where most customers buy once (for example Olist), where collaborative filtering has little signal. Use content-based and popularity recommendations and collect more repeat-purchase data first."])
    hy, pop = ev[ev.method.str.startswith("Hybrid")].iloc[0], ev[ev.method == "Popularity"].iloc[0]
    cf, ct = ev[ev.method.str.startswith("Item-CF")].iloc[0], ev[ev.method == "Content-based"].iloc[0]
    d_, lo_, hi_ = stt["ndcg_vs_pop"]
    sig = lo_ > 0
    ins = [f"On held-out purchases from the last 30 days ({nu} shoppers with history), the tuned hybrid reaches NDCG@10 of {hy.ndcg:.1f}% vs {pop.ndcg:.1f}% for the popularity baseline and {ev.iloc[0].ndcg:.1f}% for random.",
           f"Difference in NDCG@10 vs popularity: {d_:+.2f} percentage points, 95% bootstrap CI [{lo_:+.2f}, {hi_:+.2f}]. " + ("The interval excludes zero, so the gain is statistically distinguishable." if sig else "The interval includes zero, so the gain over popularity is NOT statistically distinguishable at this sample size."),
           (f"Item-based collaborative filtering is the strongest single signal (hit rate {cf.hit:.0f}%). Content-based alone reaches {ct.hit:.0f}%: shoppers buy complements (charger with phone), not near-duplicates, so content similarity suits the 'similar items' shelf and cold start." if cf.hit >= ct.hit else f"Content-based similarity ({ct.hit:.0f}% hit rate) beats item-based collaborative filtering ({cf.hit:.0f}%) on this data, which usually means purchase history is sparse: keep content signals prominent."),
           f"The hybrid shows {hy.coverage:.0f}% of the catalogue in top-10 lists versus {pop.coverage:.0f}% for popularity, which gives long-tail sellers more exposure. Blend weights (CF / content / popularity = {w[0]} / {w[1]} / {w[2]}) were tuned on an earlier window so the test window stays untouched."]
    lab = [m.replace(" (tuned, served)", "").replace(" (co-purchase)", "") for m in ev.method]
    kp = [("Hybrid NDCG@10", f"{hy.ndcg:.1f}%", f"{(hy.ndcg/pop.ndcg-1)*100:+.0f}% vs popularity"), ("Hit rate @10", f"{hy.hit:.1f}%", f"popularity {pop.hit:.1f}%"), ("NDCG gain 95% CI", f"[{lo_:+.1f}, {hi_:+.1f}] pp", "bootstrap, paired"), ("Catalogue coverage", f"{hy.coverage:.0f}%", f"popularity {pop.coverage:.0f}%"), ("Eval shoppers", f"{nu}", "time-based split")]
    charts = [ch("r1", "Offline accuracy by method (held-out last 30 days)", "bar", lab, [ds("Hit rate @10 (%)", L(ev.hit, 1), PAL[0]), ds("Recall @10 (%)", L(ev.recall, 1), PAL[1]), ds("NDCG @10 (%)", L(ev.ndcg, 1), PAL[2])], 2), ch("r2", "Catalogue coverage in top-10 lists (%)", "hbar", lab, [ds("Coverage %", L(ev.coverage, 0), PAL[5])])]
    tables = [tb("Offline evaluation (time-based split, shoppers with 2+ prior items)", ["Method", "Hit rate @10", "Precision @10", "Recall @10", "NDCG @10", "Coverage"], [[m, f"{r.hit:.1f}%", f"{r.precision:.1f}%", f"{r.recall:.1f}%", f"{r.ndcg:.1f}%", f"{r.coverage:.0f}%"] for m, r in zip(ev.method, ev.itertuples())], 2, note="Hit rate = shoppers with at least one purchased item in their top-10. NDCG rewards ranking purchased items higher.")]
    if len(live):
        g = live.groupby("source")[["impressions", "clicks", "carts", "purchases"]].sum()
        g["ctr"] = g.clicks / g.impressions * 100
        g["cart"] = g.carts / g.clicks * 100
        g["buy"] = g.purchases / g.carts * 100
        g = g.sort_values("ctr", ascending=False)
        tot = g.sum()
        dd = live.groupby("day")[["impressions", "clicks"]].sum().tail(45)
        ctr7 = dd.clicks.rolling(7, min_periods=1).sum() / dd.impressions.rolling(7, min_periods=1).sum() * 100
        kp += [("Recommendation CTR", f"{tot.clicks/tot.impressions*100:.1f}%", "all surfaces"), ("Attributed purchases", f"{int(tot.purchases):,}", "tracked")]
        ins.append(f"Best-converting surface: '{nm[g.index[0]]}' with {g.ctr.iloc[0]:.1f}% CTR. Click history before today is synthetic demo data; live clicks on the running site are added to it. Offline metrics do not guarantee online lift, so validate with an A/B test.")
        charts += [ch("r3", "Click-through rate by surface (%)", "hbar", [nm[i] for i in g.index], [ds("CTR %", L(g.ctr, 1), PAL[3])]), ch("r4", "7-day CTR trend, all recommendation surfaces (%)", "line", [x[5:] for x in dd.index], [ds("CTR %", L(ctr7, 2), PAL[0], fill=True)], 2)]
        tables.append(tb("Recommendation funnel by surface", ["Surface", "Impressions", "Clicks", "CTR", "Add to cart", "Purchases", "Cart to buy"], [[nm[i], f"{int(r.impressions):,}", f"{int(r.clicks):,}", f"{r.ctr:.1f}%", f"{int(r.carts):,}", f"{int(r.purchases):,}", f"{r.buy:.0f}%"] for i, r in g.iterrows()], 2))
    return dict(kpis=kp, insights=ins, charts=charts, tables=tables)

PAGES = {"overview": ("Overview", overview), "sales": ("Sales trends", sales), "customers": ("Customers", customers), "products": ("Products & basket", products), "quality": ("Quality & returns", quality), "forecast": ("Forecast & anomalies", forecast_page)}
if __name__ == "__main__":
    import json
    for k, (t, fn) in PAGES.items():
        out = fn()
        json.dumps(out)
        print(k, "OK", len(out["charts"]), "charts", len(out["tables"]), "tables")
        [print("  -", i) for i in out["insights"][:2]]
    out = vendors_page()
    json.dumps(out)
    print("vendors OK")
    [print("  -", i) for i in out["insights"]]
    for k, (t, fn) in PAGES.items():
        json.dumps(fn(vendor=3))
        print("vendor-3", k, "OK")
