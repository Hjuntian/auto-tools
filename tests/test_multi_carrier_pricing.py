import unittest

from app.core.pricing_engine import price_product, round_price, select_best_carrier
from tests.helpers import product, profile


class PricingTests(unittest.TestCase):
    def test_both_profit_modes_reverse_verified(self):
        for mode in ["margin_on_price", "roi_on_cost"]:
            with self.subTest(mode=mode):
                config = profile().pricing; config.mode = mode
                p = product()
                self.assertTrue(price_product(p, config))
                self.assertGreaterEqual(p.profit_cny, config.min_profit_cny - 1e-8)
                self.assertGreaterEqual(p.margin if mode == "margin_on_price" else p.roi, config.target_margin_rate if mode == "margin_on_price" else config.target_roi_rate)
                self.assertAlmostEqual(p.profit_cny, p.price_rub / config.cny_to_rub_rate * (1-sum(config.variable_rates.values())-config.fx_buffer_rate)-p.fixed_cost_cny)

    def test_cheapest_eligible_carrier(self):
        cost, name, weight = select_best_carrier(product(), profile().pricing)
        self.assertEqual(name, "超级轻小件")
        self.assertAlmostEqual(cost, 19.4)
        self.assertEqual(weight, 400)

    def test_large_freight(self):
        p = product(weight_g=3500, length_cm=60, width_cm=30, height_cm=20)
        self.assertTrue(price_product(p, profile().pricing))
        self.assertIn("大件", p.selected_carrier)
        self.assertEqual(p.charge_weight_g, 4500)

    def test_volumetric_weight_exceeds_channel(self):
        p = product(weight_g=3500, length_cm=120, width_cm=40, height_cm=30)
        self.assertFalse(price_product(p, profile().pricing))
        self.assertIn("no_available_carrier", p.reasons)

    def test_fragile_packaging(self):
        a, b = product(), product(category="树脂品")
        config = profile().pricing
        price_product(a, config); price_product(b, config)
        self.assertAlmostEqual(b.fixed_cost_cny - a.fixed_cost_cny, 4)

    def test_denominator_and_price_cap(self):
        config = profile().pricing
        config.target_margin_rate = .9
        self.assertFalse(price_product(product(), config))
        config = profile().pricing; config.max_price_rub = 100
        self.assertFalse(price_product(product(), config))

    def test_minimum_profit_and_rounding(self):
        config = profile().pricing; config.min_profit_cny = 300
        for mode in ["ceil_1", "ceil_10", "ending_9", "ending_90"]:
            with self.subTest(mode=mode):
                config.rounding_mode = mode
                p = product()
                self.assertTrue(price_product(p, config))
                self.assertGreaterEqual(p.profit_cny, 300)
                for value in [0.01, 8.9, 9.1, 90.01, 1234.5]: self.assertGreaterEqual(round_price(value, mode) + 1e-8, value)
