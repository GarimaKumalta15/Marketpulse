# Data dictionary

| Table | Column | Meaning |
|---|---|---|
| users | id, name, email, password (hash), role (customer/vendor/admin), city, state, created_at | Everyone who can sign in |
| vendors | id, user_id, shop_name, status (pending/approved/blocked), commission_rate (%) | Sellers; only approved sellers' products are shown |
| categories | id, name | Product categories |
| products | id, vendor_id, category_id, ptype, brand, name, description, specs, color, mrp, price, cost, stock | Catalogue; `mrp` = list price, `cost` = seller's unit cost |
| orders | id, customer_id, total_amount, status (placed/shipped/delivered/cancelled), payment_method, ship_city, ship_state, created_at, delivered_at | One row per order |
| order_items | id, order_id, product_id, **vendor_id**, quantity, unit_price | One row per product per order; carries the seller (multivendor split) |
| reviews | id, product_id, customer_id, rating (1-5), comment, created_at | Ratings and text |
| returns | id, order_item_id, reason, status | Return requests (synthetic data only) |
| wishlist | id, customer_id, product_id | Saved items |
| product_funnel | month, product_id, views, cart_adds, orders | Browse-to-buy funnel (synthetic history + live increments) |
| rec_daily | day, source, impressions, clicks, carts, purchases, synthetic | Recommendation tracking per surface |
| meta | key, value | `dataset` (synthetic/olist), `currency`, assumptions |

## Synthetic data (generate_data.py)
~1,500 customers, 16 sellers, 204 products, ~17k orders over about 12 months with: festive-sale spikes, weekend and evening patterns, an outage day, customers with category tastes, complementary-product baskets, seller-quality-dependent returns and ratings, and 26 injected suspicious orders. **It is synthetic: use it to demonstrate methods, never to claim business findings.**

## Olist data (import_olist.py)
Real orders, items, payments, reviews and delivery dates from the public Brazilian marketplace dataset. Not available in Olist, so assumed: product names (generated from category), MRP (= price), unit cost (75% of price), stock (100), returns (none). Currency is R$.
