"""Builds marketplace.db: 12+ months of realistic synthetic marketplace data plus a product image for every product.
Run:  python generate_data.py"""
import sqlite3, os, random, itertools
from datetime import datetime, timedelta
from werkzeug.security import generate_password_hash
from catalog import *
from settings import DB_PATH, IMG_DIR
from product_images import make_svg
random.seed(11)
N_CUST = int(os.environ.get('MP_CUSTOMERS', 1500))
BASE_ORDERS = int(os.environ.get('MP_BASE_ORDERS', 36))
HERE = os.path.dirname(os.path.abspath(__file__))
DB = DB_PATH
IMG = IMG_DIR
os.makedirs(IMG, exist_ok=True)
for f in os.listdir(IMG):
    if f.endswith(".svg"):
        os.remove(os.path.join(IMG, f))
if os.path.exists(DB):
    os.remove(DB)
c = sqlite3.connect(DB)
c.executescript(open(os.path.join(HERE, "sql", "schema.sql")).read())
now = datetime.now()
start = datetime(now.year - 1, now.month, 1)
NDAYS = (now - start).days
OUTAGE = 190
cum = lambda w: list(itertools.accumulate(w))
iso = lambda t: t.isoformat(sep=" ", timespec="seconds")
PW = {k: generate_password_hash(v) for k, v in dict(a="admin123", v="seller123", c="demo123").items()}
for n in CATEGORIES:
    c.execute("INSERT INTO categories(name) VALUES(?)", (n,))
CID = {n: i + 1 for i, n in enumerate(CATEGORIES)}
CITIES = [("Mumbai","Maharashtra",12),("Delhi","Delhi",12),("Bengaluru","Karnataka",10),("Hyderabad","Telangana",7),("Chennai","Tamil Nadu",6),("Pune","Maharashtra",6),
          ("Kolkata","West Bengal",5),("Ahmedabad","Gujarat",5),("Jaipur","Rajasthan",4),("Lucknow","Uttar Pradesh",4),("Dehradun","Uttarakhand",3),("Haldwani","Uttarakhand",2),
          ("Mathura","Uttar Pradesh",2),("Chandigarh","Chandigarh",3),("Indore","Madhya Pradesh",3),("Patna","Bihar",2),("Kochi","Kerala",3),("Nagpur","Maharashtra",2)]
FIRST = "Aarav Vivaan Aditya Arjun Rohan Karan Ishaan Kabir Riya Ananya Diya Aanya Meera Kavya Saanvi Priya Neha Pooja Rahul Amit Sneha Tanvi Harsh Nikhil Simran".split()
LAST = "Sharma Verma Gupta Singh Patel Reddy Nair Iyer Kapoor Joshi Mehta Bansal Rawat Bisht Kumar Das Chauhan Malhotra Agarwal Thakur".split()
# ---- admin + sellers
c.execute("INSERT INTO users(name,email,password,role,created_at) VALUES('Platform Admin','admin@marketpulse.in',?,'admin',?)", (PW["a"], iso(start)))
SHOPS = ["TechNest Retail","UrbanThreads","HomeHarbor Stores","PageTurner Books","GlowLab Beauty","FitZone Sports","GadgetGuru","StyleStreet Fashion","KitchenKing","Bookworm Hub",
         "BeautyBay","SportsArena","SmartHub Mobiles","DesiDrapes","CozyCorner Living","Everyday Essentials","NewLeaf Traders"]
Q = {i: random.uniform(.72, 1) for i in range(len(SHOPS))}
Q[6] = .42
Q[11] = .6          # GadgetGuru is the 'problem seller'
vend, vcats = [], {}
for i, s in enumerate(SHOPS):
    uid = c.execute("INSERT INTO users(name,email,password,role,created_at) VALUES(?,?,?,'vendor',?)", (s + " Owner", f"seller{i+1}@marketpulse.in", PW["v"], iso(start))).lastrowid
    vid = c.execute("INSERT INTO vendors(user_id,shop_name,description,status,commission_rate,created_at) VALUES(?,?,?,?,?,?)",
                    (uid, s, f"{s} - trusted seller on MarketPulse since {start.year}.", "pending" if i == len(SHOPS) - 1 else "approved", random.choice([8, 10, 12, 15]), iso(start))).lastrowid
    vend.append(vid)
    vcats[vid] = {CATEGORIES[(i + k) % 7] for k in (0, 2, 4)}
approved = vend[:-1]
QV = {vend[i]: Q[i] for i in range(len(vend))}
# ---- products
P = []
def add_product(cat, ptype, kind, brand, color, price, specs, name, desc):
    v = random.choice([x for x in approved if cat in vcats[x]])
    price = int(round(price / 10) * 10 - 1)
    mrp = int(round(price * random.uniform(1.15, 1.9) / 10) * 10 - 1)
    cost = round(price * random.uniform(.55, .78), 2)
    stock = random.choice([random.randint(0, 9), random.randint(10, 300), random.randint(40, 400), random.randint(40, 400)])
    pid = c.execute("INSERT INTO products(vendor_id,category_id,ptype,brand,name,description,specs,color,mrp,price,cost,stock,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (v, CID[cat], ptype, brand, name, desc, specs, color, mrp, price, cost, stock, iso(start))).lastrowid
    open(os.path.join(IMG, f"{pid}.svg"), "w").write(make_svg(kind, COLORS.get(color, "#3b5b8c"), brand, name if kind == "book" else ""))
    P.append(dict(id=pid, vendor_id=v, price=price, cost=cost, cat=cat, ptype=ptype, brand=brand))
    return pid
for cat, ptype, kind, lo, hi, specs in TYPES:
    for brand in random.sample(BRANDS[cat], min(4, len(BRANDS[cat]))):
        for color in random.sample(list(COLORS), 2):
            add_product(cat, ptype, kind, brand, color, random.uniform(lo, hi), specs, f"{brand} {ptype} - {color}",
                        f"{brand} {ptype}. Genuine product with 7-day replacement and 1-year brand warranty.")
for t, a, pr in BOOKS:
    brand = random.choice(BRANDS["Books"])
    add_product("Books", "Book", "book", brand, random.choice(list(COLORS)), pr * random.uniform(.95, 1.1),
        f"Paperback|English|{random.randint(180, 520)} pages|Author: {a}|Publisher: {brand}", t, f"{t} by {a}. Published by {brand}.")
# ---- customers
CW = [w for _, _, w in CITIES]
cust, uid0 = [], c.execute("SELECT MAX(id) FROM users").fetchone()[0]
rows = []
for i in range(N_CUST):
    city, state, _ = random.choices(CITIES, CW)[0]
    fn, ln = random.choice(FIRST), random.choice(LAST)
    joined = start + timedelta(days=random.randint(-250, NDAYS - 10), minutes=random.randint(0, 1400))
    email = "demo@customer.in" if i == 0 else f"{fn}.{ln}{i}@example.com".lower()
    rows.append((f"{fn} {ln}", email, PW["c"], "customer", city, state, iso(joined)))
    cust.append(dict(id=uid0 + 1 + i, joined=joined, city=city, state=state, w=random.paretovariate(1.35) if i else 30, pref=random.sample(CATEGORIES, 2)))
c.executemany("INSERT INTO users(name,email,password,role,city,state,created_at) VALUES(?,?,?,?,?,?,?)", rows)
ccw = cum([x["w"] for x in cust])
# ---- orders
SEASON = {1:.9,2:.8,3:.85,4:.9,5:.9,6:.9,7:.95,8:1,9:1.05,10:1.1,11:1.1,12:1.1}
CATW = {"Electronics":22,"Mobiles & Accessories":12,"Fashion":24,"Home & Kitchen":16,"Books":6,"Beauty":10,"Sports":6}
CATM = {(10,"Electronics"):1.8,(10,"Mobiles & Accessories"):1.8,(10,"Fashion"):1.6,(10,"Home & Kitchen"):1.8,(11,"Electronics"):1.4,(11,"Fashion"):1.4,(1,"Fashion"):1.3,(1,"Sports"):1.6,
        (1,"Books"):1.5,(6,"Books"):1.4,(7,"Books"):1.4,(12,"Beauty"):1.5}
HOUR = cum([1,1,1,1,1,2,3,5,7,8,8,8,8,8,7,7,8,9,11,13,14,12,8,4])
byc, bycw, byt = {k: [] for k in CATEGORIES}, {}, {}
for p in random.sample(P, len(P)):
    byc[p["cat"]].append(p)
for k, lst in byc.items():
    bycw[k] = cum([1 / (i + 1) ** .85 for i in range(len(lst))])
for p in P:
    byt.setdefault(p["ptype"], []).append(p)
RET = {"Fashion":.12,"Electronics":.06,"Mobiles & Accessories":.05,"Home & Kitchen":.04,"Beauty":.05,"Books":.01,"Sports":.04}
RR = {"Fashion":["Size issue","Not as described","Colour mismatch"],"Electronics":["Defective","Not as described","Stopped working"],"Mobiles & Accessories":["Defective","Not compatible","Wrong item"],
      "Home & Kitchen":["Damaged in transit","Defective","Not as described"],"Books":["Damaged in transit","Wrong item"],"Beauty":["Skin reaction","Not as described","Damaged in transit"],"Sports":["Poor quality","Wrong size","Not as described"]}
ADJ = {5:["Excellent {x}. Totally worth the money.","Great {x}, fast delivery and well packed.","Loved it. The {x} is better than expected.","Superb {x}, would buy again."],
       4:["Good {x} for the price.","Happy with the purchase, {x} is good.","Nice product, {x} is decent."],3:["Average {x}, okay for the price.","It is fine, nothing special about the {x}."],
       2:["{x} is below expectations.","Disappointed with the {x}, not as described."],1:["Very poor {x}. Waste of money.","Terrible {x}, broke within a week.","Not as described, poor {x}."]}
XS = {"Electronics":["sound quality","battery life","build quality"],"Mobiles & Accessories":["charging speed","performance","build"],"Fashion":["fit","fabric","stitching"],"Home & Kitchen":["build quality","performance","finish"],
      "Books":["content","print quality","writing"],"Beauty":["texture","fragrance","results"],"Sports":["grip","durability","quality"]}
O, OI, RV, RT, FUN, ids = [], [], [], [], {}, [0, 0]
def make_order(cu, day, picks, status=None, cod=False):
    ids[0] += 1
    oid = ids[0]
    ts = day + timedelta(seconds=0)
    pay = "COD" if cod else random.choices(["UPI","Card","COD","NetBanking","Wallet"], [48,22,20,6,4])[0]
    fest = (day.month == 10 and 8 <= day.day <= 24) or (day.month == 1 and 20 <= day.day <= 26)
    q = QV[picks[0][0]["vendor_id"]]
    age = (now - day).days
    dd = max(1, round(2 + (1 - q) * 7 + random.gauss(0, 1)))
    st = status or ("cancelled" if random.random() < (.09 if pay == "COD" else .04) else "placed" if age <= 1 else "shipped" if age < dd + 1 else "delivered")
    total = 0
    its = []
    for p, qty in picks:
        ids[1] += 1
        up = round(p["price"] * (.92 if fest else 1), 0)
        total += up * qty
        OI.append((ids[1], oid, p["id"], p["vendor_id"], qty, up))
        its.append((ids[1], p, qty))
        if st != "cancelled":
            FUN[(day.strftime("%Y-%m"), p["id"])] = FUN.get((day.strftime("%Y-%m"), p["id"]), 0) + 1
    O.append((oid, cu["id"], total, st, pay, cu["city"], cu["state"], iso(day), iso(day + timedelta(days=dd)) if st == "delivered" else None))
    if st == "delivered":
        for iid, p, qty in its:
            qv = QV[p["vendor_id"]]
            if random.random() < RET[p["cat"]] * (1 + (1 - qv) * 3):
                RT.append((iid, random.choice(RR[p["cat"]]), random.choice(["requested", "approved", "refunded"])))
            if random.random() < .14:
                r = min(5, max(1, round(random.gauss(2.4 + 2.3 * qv, .9))))
                RV.append((p["id"], cu["id"], r, random.choice(ADJ[r]).format(x=random.choice(XS[p["cat"]])), iso(day + timedelta(days=dd + random.randint(1, 12)))))
for d in range(NDAYS):
    day0 = start + timedelta(days=d)
    fest = (day0.month == 10 and 8 <= day0.day <= 24) or (day0.month == 1 and 20 <= day0.day <= 26)
    mult = SEASON[day0.month] * (1 + .0012 * d) * (1.15 if day0.weekday() >= 5 else 1) * (1.45 if fest else 1) * (.05 if d == OUTAGE else 1)
    cwb = [CATW[k] * CATM.get((day0.month, k), 1) for k in CATEGORIES]
    for _ in range(max(1, int(random.gauss(BASE_ORDERS, 5) * mult))):
        for _t in range(4):
            cu = random.choices(cust, cum_weights=ccw)[0]
            if cu["joined"] <= day0:
                break
        else:
            continue
        cw = cum([cwb[i] * (5 if CATEGORIES[i] in cu['pref'] else 1) for i in range(7)])   # each customer has taste: 2 preferred categories
        k = random.choices(CATEGORIES, cum_weights=cw)[0]
        first = random.choices(byc[k], cum_weights=bycw[k])[0]
        chosen = {first["id"]: first}
        for _i in range(random.choices([0, 1, 2, 3], [50, 30, 14, 6])[0]):
            if random.random() < .45 and first["ptype"] in AFFINITY:
                part = random.choice(byt[random.choice(AFFINITY[first["ptype"]])])
                chosen[part["id"]] = part
            else:
                k2 = random.choices(CATEGORIES, cum_weights=cw)[0]
                p2 = random.choices(byc[k2], cum_weights=bycw[k2])[0]
                chosen[p2["id"]] = p2
        hr = random.choices(range(24), cum_weights=HOUR)[0]
        make_order(cu, day0 + timedelta(hours=hr, minutes=random.randint(0, 59), seconds=random.randint(0, 59)), [(p, random.choice([1, 1, 1, 2, 3])) for p in chosen.values()])
for _ in range(26):   # injected suspicious orders (for the anomaly-detection module)
    cu = random.choice([x for x in cust if (now - x["joined"]).days < 45])
    day = now - timedelta(days=random.randint(1, 40))
    day = day.replace(hour=random.randint(1, 4))
    pricey = sorted(P, key=lambda p: -p["price"])[:40]
    make_order(cu, day, [(p, random.randint(4, 9)) for p in random.sample(pricey, random.randint(4, 7))], status=random.choice(["placed", "cancelled"]), cod=True)
c.executemany("INSERT INTO orders VALUES(?,?,?,?,?,?,?,?,?)", O)
c.executemany("INSERT INTO order_items VALUES(?,?,?,?,?,?)", OI)
c.executemany("INSERT INTO reviews(product_id,customer_id,rating,comment,created_at) VALUES(?,?,?,?,?)", RV)
c.executemany("INSERT INTO returns(order_item_id,reason,status) VALUES(?,?,?)", RT)
c.executemany("INSERT INTO product_funnel VALUES(?,?,?,?,?)", [(m, pid, int(n * random.uniform(16, 38)), int(n * random.uniform(3, 5.5)), n) for (m, pid), n in FUN.items()])
c.executemany('INSERT INTO meta VALUES(?,?)', [('dataset', 'synthetic'), ('currency', '₹')])
c.commit()
for t in ("users", "vendors", "products", "orders", "order_items", "reviews", "returns", "product_funnel"):
    print(f"{t:15}", c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0])
print("images:", len(os.listdir(IMG)), "\nadmin@marketpulse.in/admin123 | seller1@marketpulse.in/seller123 | demo@customer.in/demo123")
