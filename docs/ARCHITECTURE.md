# Architecture

```mermaid
flowchart LR
  subgraph Browser
    S[Storefront<br/>buyers] --- SC[Seller Central] --- AD[Admin Console]
  end
  Browser -->|HTTP, CSRF-protected forms + JSON APIs| F[Flask app: app.py]
  F --> DB[(SQLite: marketplace.db)]
  F --> AN[analytics.py<br/>pandas, scikit-learn]
  F --> RC[recommender.py<br/>CF + content + popularity]
  F --> DQ[data_quality.py]
  AN --> DB
  RC --> DB
  DQ --> DB
  GEN[generate_data.py<br/>synthetic data] --> DB
  OL[import_olist.py<br/>real Olist data] --> DB
  DB --> PBI[export_powerbi.py<br/>star-schema CSVs]
```

## Request flow
1. `before_request` creates/validates the CSRF token; `after_request` adds security headers.
2. Routes in `app.py` read/write SQLite through small helpers (`q`, `ex`).
3. Dashboard pages call `analytics.<page>(vendor=None|id)`; results are cached per page/seller until the database changes (or 2 minutes).
4. The recommender builds a sparse user-item matrix, an item-item similarity matrix and a TF-IDF content matrix (cached 90 s), then blends them.

## Key design decisions
- **`vendor_id` lives on `order_items`**: one cart splits across sellers; seller analytics filter on it.
- **One analytics engine, two audiences**: every analysis takes `vendor=None` (platform) or a seller id, so the admin and seller portals share code.
- **Datasets are swappable**: `MARKETPULSE_DB` points the whole app at synthetic data or the imported Olist data; a `meta` table stores dataset name and currency.
- **"Today" is the latest order date**, so historic data (Olist, 2018) is analysed correctly.
- **SQLite on purpose**: zero setup for a portfolio project. For production move to PostgreSQL and a task queue for the analytics.

## Known scaling limits
Analytics are recomputed in pandas (cached); the item-item matrices are dense (fine up to a few thousand products, which is why the Olist importer keeps the top 1,500 products by default). Measured on a 65,000-order-line dataset: first dashboard load under 2 seconds, peak memory about 400 MB.
