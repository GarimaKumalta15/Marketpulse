# MarketPulse: a multivendor marketplace with an analytics and recommendation engine
![CI](https://github.com/GarimaKumalta15/Marketpulse-/actions/workflows/ci.yml/badge.svg)

![CI](https://github.com/<your-username>/<your-repo>/actions/workflows/ci.yml/badge.svg)

A portfolio project that combines a working three-portal marketplace (buyer storefront, Seller Central, Admin Console) with a data-analytics layer built on the data the marketplace generates. Built to show **data analysis methodology** (data quality, RFM, cohorts, basket analysis, forecasting, anomaly detection, recommender evaluation with confidence intervals) on top of a realistic application.

> **Be upfront about three things** when you present it: (1) the default data is **synthetic**; (2) a pipeline for the **real public Olist dataset** is included (see below), but you must run it and write your own findings; (3) the chat assistant is rule-based and the recommender is classical machine learning, not a large language model.

Add screenshots to `docs/img/` and link them here (home page, seller dashboard, admin dashboards, recommender evaluation page).

## Quick start (Windows)
```
cd marketpulse_ai            (the folder that contains app.py)
pip install -r requirements.txt
python app.py                (a demo database is included; run python generate_data.py to rebuild it)
```
Open http://127.0.0.1:5000

**Cloned from GitHub?** The database and product pictures are generated, not committed: run `python generate_data.py` once before `python app.py`.

| Portal | URL | Login |
|---|---|---|
| Buyer storefront | / | demo@customer.in / demo123 |
| Seller Central | /seller | seller1@marketpulse.in / seller123 (seller1 to seller16) |
| Admin Console | /admin | admin@marketpulse.in / admin123 |

`seller17` is pending: approve it in Admin > Sellers & commission. Use two browsers (or one normal and one private window) to be a buyer and a seller at the same time.

## Real data: the Olist marketplace
1. Download the Brazilian E-Commerce dataset (Olist) from Kaggle and unzip the CSVs: https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce
2. `python import_olist.py --folder path\to\csvs`
3. `set MARKETPULSE_DB=marketplace_olist.db` then `python app.py` (PowerShell: `$env:MARKETPULSE_DB="marketplace_olist.db"`)
4. Open `notebooks/Olist_Real_Data_Analysis.ipynb` and write your own findings.

The importer maps sellers, categories, orders, items, payments, delivery dates and review scores, and filters to Jan 2017 to Aug 2018 (the complete months). Not in Olist, so **assumed and flagged on the Data quality page**: product names, MRP, unit cost (75% of price), stock, returns. The importer was tested end-to-end on a fixture in the exact Olist file layout and on a 65,000-line synthetic copy for speed, **but not on the downloaded real files**, so check its output and report anything odd. `python tests/olist_fixture.py out_folder` creates the fake fixture.

## What's inside
**Buyer:** search with live suggestions and typo correction, filters, product pages with reviews (verified buyers only), cart, checkout, orders with tracking, wishlist, personalised "Top picks" with reasons, bundles, similar items, chat assistant.
**Seller:** catalogue, price/stock and photo upload, order fulfilment, six analytics pages for their own data (including reorder alerts and price benchmark).
**Admin:** seller approval and commission, platform analytics, seller scorecard, **AI recommender evaluation**, **data-quality audit**.

| Analytics page | Methods |
|---|---|
| Overview, Sales | KPIs, growth, moving averages, weekday/hour patterns, outage detection |
| Customers | RFM + K-Means, cohort retention, new vs returning, CLV, win-back list |
| Products & basket | Pareto/ABC, market-basket (support, confidence, lift), funnel |
| Quality & returns | ratings, sentiment, return reasons and rates |
| Forecast & anomalies | log-linear seasonal forecast with band, z-score anomalies, Isolation Forest |
| Seller scorecard | weighted score, risk flags |
| AI recommender | hybrid CF + content + popularity; time-based split; HitRate/Recall/NDCG@10; **paired bootstrap 95% CI** vs popularity; weight tuning on an earlier window |
| Data quality | integrity, validity, time, consistency and coverage checks |

Definitions are in `docs/METRICS.md`, tables in `docs/DATA_DICTIONARY.md`, design in `docs/ARCHITECTURE.md`, security in `docs/SECURITY.md`.

## Testing and quality
```
python -m unittest discover -s tests -t . -v
```
47 tests cover role separation, CSRF, login throttling, password rules, checkout and stock, seller validation and uploads, analytics pages, data-quality checks, bootstrap statistics, recommender behaviour and offline evaluation, assistant parsing, image tools and the Olist import (including booting the whole app on the imported database). GitHub Actions runs them on every push (`.github/workflows/ci.yml`). `tools/split_statements.py` is the formatter used to keep one statement per line; it only rewrites a file if the syntax tree is identical.

## Troubleshooting
- **A page shows an error or the site misbehaves:** run `python diagnose.py`. It prints your Python and library versions and tests every page for every role. Copy the whole output when asking for help.
- **Dashboard shows "This analysis could not be computed":** the rest of the portal still works. The message names the function and line; the full traceback is in the terminal where `python app.py` runs.
- **Debugger page in the browser:** only appears if `FLASK_DEBUG=1` is set. By default the debugger is off for security.

## Deploy
`Dockerfile`, `Procfile` and `render.yaml` are included. Set `MARKETPULSE_ENV=production` and a strong `SECRET_KEY`. On free hosts the disk is ephemeral, so the demo database is rebuilt at each start. **The deployment files are untested** (no hosting access when they were written): deploy, check the logs, and put the live link here.

## Real product photos
`python fetch_images.py --key YOUR_PEXELS_KEY` downloads real photos and credits them in `static/products/credits.csv` (keep the credits). Sellers can also upload photos. See the script's header for options.

## Known limitations
- Default data is synthetic; offline recommender gains are modest and tested on synthetic behaviour. Validate with an A/B test before claiming business impact.
- SQLite, in-memory login throttling and a mock payment step: a demo architecture, not production infrastructure.
- Dashboards load Chart.js from a CDN (internet needed). Product photos are generated drawings unless you add real ones.
- On Olist most customers order once, so collaborative-filtering evaluation is weak; the page says so instead of hiding it.

## Interview talking points
1. **Why a hybrid recommender?** Collaborative filtering captures complements but fails on new items; content similarity covers cold start; popularity is a strong baseline. Weights were tuned on an earlier window to avoid test leakage.
2. **How did you evaluate it honestly?** Time-based split, ranking metrics, baselines (random, popularity), coverage, and a bootstrap confidence interval; the page states when the gain is *not* statistically distinguishable.
3. **What did data quality reveal?** Show the Data quality page: what each check protects (orphan rows drop revenue, duplicate lines inflate counts, assumed costs make margins illustrative).
4. **What would you change at 10 million users?** Precompute similarities offline, use implicit-feedback matrix factorisation or a two-tower model with a vector index, a feature store, PostgreSQL, a job queue for analytics, Redis for rate limiting.
5. **Security?** CSRF, headers, validation, throttling, role checks, tested; limitations listed in `docs/SECURITY.md`.

Licence: MIT (replace the name in `LICENSE`). Olist data is published by Olist on Kaggle under its own terms: credit it if you use it.
