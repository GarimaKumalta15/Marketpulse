"""Writes a small fake dataset in EXACTLY the Olist CSV layout, so import_olist.py can be tested without downloading anything.
   python tests/olist_fixture.py out_folder [n_orders]     (this is NOT real data)"""
import os, sys
import numpy as np, pandas as pd
def make(folder, n_orders=600, n_products=80, n_sellers=15, n_customers=400, seed=1):
    rng = np.random.default_rng(seed)
    os.makedirs(folder, exist_ok=True)
    hid = lambda n: ["".join(rng.choice(list("0123456789abcdef"), 32)) for _ in range(n)]
    pt = ["beleza_saude", "informatica_acessorios", "esporte_lazer", "moveis_decoracao", "cama_mesa_banho", "utilidades_domesticas", "telefonia", "brinquedos"]
    en = ["health_beauty", "computers_accessories", "sports_leisure", "furniture_decor", "bed_bath_table", "housewares", "telephony", "toys"]
    pd.DataFrame(dict(product_category_name=pt, product_category_name_english=en)).to_csv(os.path.join(folder, "product_category_name_translation.csv"), index=False)
    pids, sids = hid(n_products), hid(n_sellers)
    owner = rng.choice(sids, n_products)
    cat = [rng.choice(pt) if rng.random() > .05 else np.nan for _ in pids]
    pd.DataFrame(dict(product_id=pids, product_category_name=cat, product_weight_g=rng.integers(100, 5000, n_products))).to_csv(os.path.join(folder, "olist_products_dataset.csv"), index=False)
    pd.DataFrame(dict(seller_id=sids, seller_zip_code_prefix=1000, seller_city=rng.choice(["sao paulo", "curitiba", "rio de janeiro"], n_sellers), seller_state="SP")).to_csv(os.path.join(folder, "olist_sellers_dataset.csv"), index=False)
    uniq = hid(n_customers)
    oids = hid(n_orders)
    cids = hid(n_orders)
    who = rng.choice(uniq, n_orders)
    pd.DataFrame(dict(customer_id=cids, customer_unique_id=who, customer_zip_code_prefix=2000, customer_city=rng.choice(["sao paulo", "belo horizonte", "salvador"], n_orders), customer_state=rng.choice(["SP", "MG", "BA"], n_orders))).to_csv(os.path.join(folder, "olist_customers_dataset.csv"), index=False)
    t0 = pd.Timestamp("2016-10-01") + pd.to_timedelta(rng.integers(0, 760, n_orders), unit="D") + pd.to_timedelta(rng.integers(0, 86400, n_orders), unit="s")
    status = rng.choice(["delivered", "shipped", "canceled", "processing", "unavailable"], n_orders, p=[.9, .03, .03, .02, .02])
    dd = t0 + pd.to_timedelta(rng.integers(3, 25, n_orders), unit="D")
    pd.DataFrame(dict(order_id=oids, customer_id=cids, order_status=status, order_purchase_timestamp=t0, order_approved_at=t0, order_delivered_carrier_date=t0, order_delivered_customer_date=np.where(status == "delivered", dd, pd.NaT), order_estimated_delivery_date=dd)).to_csv(os.path.join(folder, "olist_orders_dataset.csv"), index=False)
    w = 1 / np.arange(1, n_products + 1) ** .9
    w /= w.sum()
    rows = []
    for o in oids:
        for k, p in enumerate(rng.choice(n_products, rng.choice([1, 1, 1, 2, 3]), p=w)):
            rows.append((o, k + 1, pids[p], owner[p], round(float(rng.lognormal(4.3, .7)), 2), round(float(rng.uniform(5, 30)), 2)))
    pd.DataFrame(rows, columns=["order_id", "order_item_id", "product_id", "seller_id", "price", "freight_value"]).to_csv(os.path.join(folder, "olist_order_items_dataset.csv"), index=False)
    pd.DataFrame(dict(order_id=oids, payment_sequential=1, payment_type=rng.choice(["credit_card", "boleto", "voucher", "debit_card"], n_orders, p=[.75, .19, .04, .02]), payment_installments=1, payment_value=50.0)).to_csv(os.path.join(folder, "olist_order_payments_dataset.csv"), index=False)
    has = rng.random(n_orders) < .7
    r = [o for o, h in zip(oids, has) if h]
    msgs = [np.nan, "Produto chegou rapido, recomendo", "Nao gostei, qualidade ruim", "Entrega no prazo"]
    pd.DataFrame(dict(review_id=hid(len(r)), order_id=r, review_score=rng.choice([1, 2, 3, 4, 5], len(r), p=[.1, .05, .1, .25, .5]), review_comment_title=np.nan, review_comment_message=rng.choice(msgs, len(r)), review_creation_date=t0[has] + pd.Timedelta(days=10), review_answer_timestamp=t0[has] + pd.Timedelta(days=12))).to_csv(os.path.join(folder, "olist_order_reviews_dataset.csv"), index=False)
if __name__ == "__main__":
    make(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 600)
    print("fixture written (fake data in Olist format)")
