"""Moving-average stock-use estimate and its explanatory page labels."""
import os
import tempfile
import unittest
from datetime import date

from app import create_app
from models import Inventory, UserStore, db


class MovingAverageForecastTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = os.path.join(self.temp.name, "forecast.db")
        self.app = create_app(self.path, secret_key="test", legacy_ui=True)
        self.app.config["TESTING"] = True
        self.client = self.app.test_client()
        self.inventory = Inventory(self.path)
        self.user = UserStore(self.path).get_by_username("user")
        self.inventory.add_product("Apples", 17, 2, 5)
        self.product = self.inventory.get_products()[0]

    def add_movement(self, day, action, quantity, movement_type="stock"):
        with db(self.path) as conn:
            conn.execute(
                "INSERT INTO stock_movements "
                "(product_id, product_name, user_id, action, quantity, timestamp, movement_type) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (self.product.id, self.product.name, self.user.id, action, quantity,
                 f"{day} 12:00:00", movement_type))

    def test_estimate_and_order_are_distinct(self):
        self.add_movement("2026-09-22", "OUT", 7)
        self.add_movement("2026-09-21", "OUT", 100)
        self.add_movement("2026-10-21", "IN", 20)
        self.add_movement("2026-10-21", "OUT", 10, "adjustment")
        row = self.inventory.get_demand_forecasts(today=date(2026, 10, 21))[0]
        self.assertEqual(row["units_out_last_30_days"], 7)
        self.assertAlmostEqual(row["average_units_out_per_day"], 7 / 30)
        self.assertEqual(row["expected_units_out_next_7_days"], 2)
        self.assertEqual(row["units_to_order"], 0)
        self.assertEqual(row["days_current_stock_lasts"], 72)

    def test_order_reaches_minimum_stock_target(self):
        self.inventory.update_product(self.product.id, "Apples", 1, 2, 5)
        self.add_movement("2026-10-21", "OUT", 7)
        row = self.inventory.get_demand_forecasts(today=date(2026, 10, 21))[0]
        self.assertEqual(row["expected_units_out_next_7_days"], 2)
        self.assertEqual(row["units_to_order"], 6)

    def test_page_has_explicit_column_names(self):
        self.assertEqual(self.client.get("/forecast").status_code, 302)
        self.client.get("/login")
        with self.client.session_transaction() as saved:
            token = saved["csrf_token"]
        self.client.post("/login", data={"username": "user", "password": "user123", "csrf_token": token})
        html = self.client.get("/forecast").get_data(as_text=True)
        for label in ("Units taken out in past 30 days",
                      "Expected units taken out in next 7 days", "Units to order",
                      "Expected units taken out is a usage estimate"):
            self.assertIn(label, html)
        self.assertNotIn("Estimated days current stock lasts", html)
        self.assertNotIn("High-demand probability", html)


if __name__ == "__main__":
    unittest.main()
