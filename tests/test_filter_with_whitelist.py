import unittest
from datetime import date, timedelta

from app.core.filter_engine import filter_product
from tests.helpers import product, profile


class FilterTests(unittest.TestCase):
    def test_all_hard_cases(self):
        for title in ["园艺种子", "盆栽化肥", "模型胶水", "LED带灯积木", "3岁以下早教", "水晶球", "USB供电置物架", "LEGO展示盒", "安全绳", "清洁啫喱", "内置电池收纳盒"]:
            with self.subTest(title=title):
                p = product(title=title)
                self.assertFalse(filter_product(p, profile()))
                self.assertEqual(p.status, "rejected")

    def test_scoped_exemptions(self):
        for title in ["亚克力展示盒", "园艺花盆花架", "模型（不含胶水）", "电池收纳盒 不含电池", "剃须刀置物架（不含刀）", "吹风机支架"]:
            with self.subTest(title=title): self.assertTrue(filter_product(product(title=title), profile()))

    def test_exemption_does_not_hide_other_risk(self):
        self.assertFalse(filter_product(product(title="不含胶水 充电发光模型支架"), profile()))

    def test_numeric_limits(self):
        for changes in [{"cost_cny": 19.99}, {"cost_cny": 200.01}, {"weight_g": 10000.1}, {"length_cm": 200.01}]:
            with self.subTest(changes=changes): self.assertFalse(filter_product(product(**changes), profile()))
        self.assertTrue(filter_product(product(cost_cny=20, weight_g=10000, length_cm=200), profile()))

    def test_missing_data_is_unknown_not_invented(self):
        p = product(weight_g=None, length_cm=None, listed_date=None, category="")
        self.assertTrue(filter_product(p, profile()))
        self.assertGreaterEqual(len(p.warnings), 4)
        self.assertIsNone(p.weight_g)

    def test_listing_date(self):
        today = date.today()
        self.assertFalse(filter_product(product(listed_date=today - timedelta(days=61)), profile()))
        self.assertTrue(filter_product(product(listed_date=today - timedelta(days=60)), profile()))
        p = product(listed_date=today + timedelta(days=1))
        filter_product(p, profile()); self.assertIn("listed_date_in_future", p.warnings)

    def test_adult_title_is_not_certification(self):
        p = product(title="14+ 成人积木", category="积木")
        self.assertTrue(filter_product(p, profile()))
        self.assertTrue(any("资质" in w for w in p.warnings))
