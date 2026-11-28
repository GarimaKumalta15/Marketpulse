CREATE TABLE users (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, email TEXT UNIQUE NOT NULL, password TEXT NOT NULL,
  role TEXT NOT NULL CHECK(role IN ('customer','vendor','admin')), city TEXT, state TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE vendors (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL REFERENCES users(id), shop_name TEXT NOT NULL, description TEXT,
  status TEXT DEFAULT 'pending' CHECK(status IN ('pending','approved','blocked')), commission_rate REAL DEFAULT 10, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE categories (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE NOT NULL);
CREATE TABLE products (id INTEGER PRIMARY KEY AUTOINCREMENT, vendor_id INTEGER NOT NULL REFERENCES vendors(id), category_id INTEGER NOT NULL REFERENCES categories(id),
  ptype TEXT, brand TEXT, name TEXT NOT NULL, description TEXT, specs TEXT, color TEXT, mrp REAL, price REAL NOT NULL, cost REAL NOT NULL,
  stock INTEGER DEFAULT 0, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE orders (id INTEGER PRIMARY KEY AUTOINCREMENT, customer_id INTEGER NOT NULL REFERENCES users(id), total_amount REAL NOT NULL,
  status TEXT DEFAULT 'placed' CHECK(status IN ('placed','shipped','delivered','cancelled')), payment_method TEXT, ship_city TEXT, ship_state TEXT,
  created_at TEXT DEFAULT CURRENT_TIMESTAMP, delivered_at TEXT);
-- vendor_id lives on order_items: one cart splits across vendors (the key multivendor design point)
CREATE TABLE order_items (id INTEGER PRIMARY KEY AUTOINCREMENT, order_id INTEGER NOT NULL REFERENCES orders(id), product_id INTEGER NOT NULL REFERENCES products(id),
  vendor_id INTEGER NOT NULL REFERENCES vendors(id), quantity INTEGER NOT NULL, unit_price REAL NOT NULL);
CREATE TABLE reviews (id INTEGER PRIMARY KEY AUTOINCREMENT, product_id INTEGER NOT NULL REFERENCES products(id), customer_id INTEGER NOT NULL REFERENCES users(id),
  rating INTEGER CHECK(rating BETWEEN 1 AND 5), comment TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE returns (id INTEGER PRIMARY KEY AUTOINCREMENT, order_item_id INTEGER NOT NULL REFERENCES order_items(id), reason TEXT, status TEXT DEFAULT 'requested');
CREATE TABLE wishlist (id INTEGER PRIMARY KEY AUTOINCREMENT, customer_id INTEGER NOT NULL REFERENCES users(id), product_id INTEGER NOT NULL REFERENCES products(id), UNIQUE(customer_id, product_id));
-- monthly browsing funnel per product (synthetic history + live increments from the running site)
CREATE TABLE product_funnel (month TEXT, product_id INTEGER, views INTEGER DEFAULT 0, cart_adds INTEGER DEFAULT 0, orders INTEGER DEFAULT 0, PRIMARY KEY(month, product_id));
CREATE INDEX idx_oi_vendor ON order_items(vendor_id); CREATE INDEX idx_oi_product ON order_items(product_id); CREATE INDEX idx_oi_order ON order_items(order_id);
CREATE INDEX idx_orders_date ON orders(created_at); CREATE INDEX idx_orders_cust ON orders(customer_id); CREATE INDEX idx_products_vendor ON products(vendor_id);
-- dataset metadata: dataset name (synthetic / olist), currency symbol, assumptions
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
