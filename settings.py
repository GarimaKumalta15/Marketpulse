"""Central configuration. Override with environment variables:
  MARKETPULSE_DB    path to the SQLite database (default: marketplace.db next to the code)
  MARKETPULSE_ENV   set to "production" to require SECRET_KEY and send secure cookies
  SECRET_KEY        session signing key (required in production)"""
import os, sqlite3, time
HERE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("MARKETPULSE_DB", os.path.join(HERE, "marketplace.db"))
IMG_DIR = os.environ.get("MP_IMG_DIR", os.path.join(HERE, "static", "products"))     # product pictures (tests point this at a temp folder)
PRODUCTION = os.environ.get("MARKETPULSE_ENV", "dev").lower() == "production"
_meta = {}
def meta(key, default=None):
    """Read a value from the small `meta` table (dataset name, currency ...). Cached for 30 seconds."""
    hit = _meta.get((DB_PATH, key))
    if hit and time.time() - hit[0] < 30:
        return hit[1]
    try:
        con = sqlite3.connect(DB_PATH)
        row = con.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        con.close()
        val = row[0] if row else default
    except Exception:
        val = default
    _meta[(DB_PATH, key)] = (time.time(), val)
    return val
