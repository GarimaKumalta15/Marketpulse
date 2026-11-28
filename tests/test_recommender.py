import unittest
import numpy as np
from tests import base
import recommender as rc

class Recommender(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = rc.model()
        cls.user = int(cls.m["users"][3])
    def test_never_recommends_already_bought_items(self):
        bought = set(self.m["pid"][self.m["R"][self.m["uidx"][self.user]].toarray().ravel() > 0])
        recs = {r["id"] for r in rc.recommend(self.user, k=12)}
        self.assertTrue(recs and not (recs & {int(b) for b in bought}))
    def test_recommendations_have_reasons_and_variety(self):
        recs = rc.recommend(self.user, k=12)
        self.assertTrue(all(r["reason"] for r in recs))
        types = [self.m["prods"].set_index("id").ptype[r["id"]] for r in recs]
        self.assertLessEqual(max(types.count(t) for t in set(types)), 2)
    def test_cold_start_returns_trending(self):
        self.assertEqual(len(rc.recommend(None, k=8)), 8)
    def test_similar_and_bundle_rules(self):
        sim = rc.similar(1, 6)
        self.assertNotIn(1, sim)
        self.assertTrue(sim)
        pt = self.m["prods"].set_index("id").ptype
        self.assertTrue(all(pt[b] != pt[1] for b in rc.bought_together(1, 2)))
    def test_session_signals_change_the_picks(self):
        a = [r["id"] for r in rc.recommend(None, [5], k=6)]
        b = [r["id"] for r in rc.recommend(None, [150], k=6)]
        self.assertNotEqual(a, b)
    def test_offline_evaluation_is_sane(self):
        ev, nu, cut, stats = rc.evaluate(10)
        self.assertGreater(nu, 30)
        e = ev.set_index("method")
        self.assertGreater(e.loc["Hybrid (tuned, served)", "ndcg"], e.loc["Random", "ndcg"] * 2)
        self.assertGreaterEqual(e.loc["Hybrid (tuned, served)", "ndcg"], e.loc["Popularity", "ndcg"] * .9)
        self.assertTrue(((ev[["hit", "precision", "recall", "ndcg", "coverage"]] >= 0).all() & (ev[["hit", "precision", "recall", "ndcg", "coverage"]] <= 100).all()).all())
        self.assertEqual(len(stats["ndcg_vs_pop"]), 3)
    def test_tuned_weights_are_valid(self):
        self.assertEqual(len(rc.WTS), 3)
        self.assertTrue(all(w >= 0 for w in rc.WTS))

class Assistant(unittest.TestCase):
    def setUp(self):
        self.P = rc.model()["prods"].set_index("id")
    def test_budget_and_product_type(self):
        r = rc.assistant("cheapest earbuds under 2500")
        self.assertEqual(r["intent"], "products")
        self.assertTrue(all(self.P.price[i] <= 2500 and "Earbuds" in self.P.ptype[i] for i in r["ids"]))
    def test_price_range_and_k_suffix(self):
        r = rc.assistant("speaker between 1000 and 3k")
        self.assertTrue(all(1000 <= self.P.price[i] <= 3000 for i in r["ids"]))
    def test_brand_filter(self):
        self.assertTrue(all(self.P.brand[i] == "Sonara" for i in rc.assistant("sonara earbuds")["ids"]))
    def test_typo_tolerance(self):
        self.assertTrue(all("Headphones" in self.P.ptype[i] for i in rc.assistant("best headfones")["ids"]))
    def test_gift_ideas_use_relevant_categories(self):
        self.assertTrue(all(self.P.category[i] in ("Beauty", "Home & Kitchen") for i in rc.assistant("gift for mom under 3000")["ids"]))
    def test_intents(self):
        self.assertEqual(rc.assistant("hi")["intent"], "greet")
        self.assertEqual(rc.assistant("track my order")["intent"], "track")
        self.assertEqual(rc.assistant("what can you do")["intent"], "help")
        self.assertEqual(rc.assistant("zzzzqqq")["intent"], "none")
if __name__ == "__main__":
    unittest.main()
