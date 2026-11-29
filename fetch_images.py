"""Download REAL product photos for every product and save them as static/products/<id>.jpg (the site prefers .jpg over the drawn picture).

  python fetch_images.py --key YOUR_PEXELS_KEY          recommended (free key: https://www.pexels.com/api/)
  python fetch_images.py --source openverse             no key, Creative Commons photos (may be rate-limited)
  python fetch_images.py --folder my_photos             use your own photos: files named <product_id>.jpg, or folders named after the product type

Photos are matched to products of the same type, choosing the photo whose colour is closest to the product's colour. Credits are saved to static/products/credits.csv.
Please keep the photographer credits (for example on your About page or in your report). Products without a photo keep their generated drawing."""
import argparse, csv, io, json, os, re, sqlite3, sys, time, urllib.parse, urllib.request
from collections import defaultdict
from PIL import Image
from imgtools import to_square_jpg, avg_color
from catalog import COLORS
HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(HERE, "marketplace.db")
OUT = os.path.join(HERE, "static", "products")
Q = {"Wireless Earbuds with Mic": "wireless earbuds", "Portable Bluetooth Speaker": "bluetooth speaker", "Smart Watch with AMOLED Display": "smartwatch", "Power Bank 20000mAh": "power bank", "Over-Ear Wireless Headphones": "over ear headphones",
     "5G Smartphone 8GB RAM 128GB": "smartphone", "65W Fast Charger with Cable": "phone charger cable", "Men's Cotton Round Neck T-Shirt": "men t-shirt", "Men's Slim Fit Stretch Jeans": "jeans", "Unisex Hooded Sweatshirt": "hoodie",
     "Men's Running Shoes": "running shoes", "Stainless Steel Pressure Cooker 5L": "pressure cooker", "Mixer Grinder 750W with 3 Jars": "kitchen blender mixer", "Insulated Steel Water Bottle 1L": "steel water bottle", "LED Study Table Lamp": "desk lamp",
     "Electric Kettle 1.5L": "electric kettle", "Vitamin C Face Serum 30ml": "face serum bottle", "Matte Liquid Lipstick": "lipstick", "Foaming Face Wash 150ml": "face wash tube", "Ceramide Moisturising Cream 100g": "face cream jar",
     "Anti-Skid Yoga Mat 6mm": "yoga mat", "Adjustable Dumbbell Set 20kg": "dumbbells", "Match Football Size 5": "football soccer ball", "Kashmir Willow Cricket Bat": "cricket bat", "Book": "book"}
UA = {"User-Agent": "MarketPulse-student-project/1.0"}
def get(url, headers=None, binary=False, tries=3):
    err = None
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={**UA, **(headers or {})}), timeout=25) as r:
                data = r.read()
            return data if binary else json.loads(data)
        except Exception as e:
            err = e
            time.sleep(1.5 * (i + 1))
    raise RuntimeError(err)
def search_pexels(q, n, key):
    d = get("https://api.pexels.com/v1/search?" + urllib.parse.urlencode(dict(query=q, per_page=min(80, n * 2), orientation="square")), {"Authorization": key})
    return [dict(url=p["src"]["large"], credit=p.get("photographer", ""), page=p.get("url", ""), source="Pexels") for p in d.get("photos", [])]
def search_openverse(q, n, key=None):
    d = get("https://api.openverse.org/v1/images/?" + urllib.parse.urlencode(dict(q=q, page_size=min(20, n * 2), license_type="commercial", category="photograph", aspect_ratio="square", extension="jpg")))
    return [dict(url=r["url"], alt=r.get("thumbnail"), credit=f'{r.get("creator") or "unknown"} ({str(r.get("license", "")).upper()} {r.get("license_version", "")})', page=r.get("foreign_landing_url", ""), source="Openverse") for r in d.get("results", [])]
def download(c):
    for u in (c["url"], c.get("alt")):
        if not u:
            continue
        try:
            im = Image.open(io.BytesIO(get(u, binary=True, tries=2)))
            im.load()
            return im
        except Exception:
            pass
    return None
def assign(products, cands):
    """products: [(pid, '#rrggbb')]; cands: [(PIL image, meta)] -> {pid: (image, meta)}. Closest colour first; photos are reused only when they run out."""
    cols = [avg_color(im) for im, _ in cands]
    used = set()
    out = {}
    for pid, hx in products:
        want = tuple(int(hx[i:i + 2], 16) for i in (1, 3, 5))
        order = sorted(range(len(cands)), key=lambda i: sum((a - b) ** 2 for a, b in zip(cols[i], want)))
        pick = next((i for i in order if i not in used), order[0])
        used.add(pick)
        out[pid] = cands[pick]
        if len(used) == len(cands):
            used.clear()
    return out
def slug(s):
    return re.sub(r"[^a-z0-9]+", "", s.lower())
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--key")
    ap.add_argument("--source", choices=["pexels", "openverse"])
    ap.add_argument("--folder")
    ap.add_argument("--per-type", type=int, default=10)
    ap.add_argument("--skip-existing", action="store_true")
    a = ap.parse_args()
    src = a.source or ("pexels" if a.key else "openverse")
    if not os.path.exists(DB) and (a.key or a.folder or src != "pexels"):
        sys.exit("marketplace.db not found. Run python generate_data.py first.")
    if src == "pexels" and not a.key and not a.folder:
        sys.exit("Pexels needs a free API key: python fetch_images.py --key YOUR_KEY   (get one at https://www.pexels.com/api/)")
    os.makedirs(OUT, exist_ok=True)
    prods = sqlite3.connect(DB).execute("SELECT id, ptype, color FROM products ORDER BY id").fetchall()
    by = defaultdict(list)
    credits = []
    done = 0
    for pid, pt, col in prods:
        by[pt].append((pid, COLORS.get(col, "#888888")))
    if a.folder:
        types = {slug(t): t for t in by}
        for root, _, files in os.walk(a.folder):
            pool = []
            for f in files:
                if not f.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
                    continue
                try:
                    im = Image.open(os.path.join(root, f))
                    im.load()
                except Exception:
                    print("  skipped unreadable file", f)
                    continue
                st = os.path.splitext(f)[0]
                if st.isdigit():
                    to_square_jpg(im, os.path.join(OUT, f"{int(st)}.jpg"))
                    done += 1
                else:
                    pool.append((im, dict(credit="own photo", page="", source="own")))
            t = types.get(slug(os.path.basename(root)))
            if pool and t:
                for pid, (im, m) in assign(by[t], pool).items():
                    to_square_jpg(im, os.path.join(OUT, f"{pid}.jpg"))
                    credits.append((pid, m["source"], m["credit"], m["page"]))
                    done += 1
    else:
        for pt, plist in by.items():
            if a.skip_existing:
                plist = [x for x in plist if not os.path.exists(os.path.join(OUT, f"{x[0]}.jpg"))]
            if not plist:
                continue
            n = min(30, max(a.per_type, len(plist)))
            print(f"{pt}: searching '{Q.get(pt, pt)}' ...", end=" ", flush=True)
            try:
                res = search_pexels(Q.get(pt, pt), n, a.key) if src == "pexels" else search_openverse(Q.get(pt, pt), n)
            except Exception as e:
                print("search failed:", str(e)[:80])
                continue
            cands = []
            for c in res:
                im = download(c)
                if im is not None:
                    cands.append((im, c))
                if len(cands) >= n:
                    break
                time.sleep(.2)
            if not cands:
                print("no photos downloaded")
                continue
            for pid, (im, m) in assign(plist, cands).items():
                to_square_jpg(im, os.path.join(OUT, f"{pid}.jpg"))
                credits.append((pid, m["source"], m["credit"], m["page"]))
                done += 1
            print(f"{len(plist)} products updated from {len(cands)} photos")
    if credits:
        new = not os.path.exists(os.path.join(OUT, "credits.csv"))
        with open(os.path.join(OUT, "credits.csv"), "a", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            new and w.writerow(["product_id", "source", "credit", "page"])
            w.writerows(credits)
    if done == 0:
        sys.exit("\nNo photos were saved. Check your internet connection and API key (or use --folder with your own photos).")
    print(f"\nDone: {done} of {len(prods)} products now have real photos. Restart the site (python app.py) and refresh with Ctrl+F5.")
if __name__ == "__main__":
    main()
