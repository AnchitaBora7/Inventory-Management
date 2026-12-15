"""History pages are bounded while their CSV downloads remain complete."""
import csv
import io
import os
import tempfile
import unittest

from app import create_app
from models import Inventory, UserStore, db


class MovementPaginationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        path = os.path.join(temp.name, "pagination.db")
        app = create_app(path, secret_key="test", legacy_ui=True)
        app.config["TESTING"] = True
        self.client = app.test_client()
        inventory = Inventory(path)
        inventory.add_product("Notebook", 1, 1, 0)
        product = inventory.get_products()[0]
        user = UserStore(path).get_by_username("admin")
        with db(path) as conn:
            for number in range(1, 112):
                kind = "adjustment" if number <= 55 else "stock"
                day = "2026-10-20" if number <= 60 else "2026-10-21"
                conn.execute(
                    "INSERT INTO stock_movements "
                    "(product_id, product_name, user_id, action, quantity, timestamp, movement_type, reason, notes) "
                    "VALUES (?, ?, ?, 'IN', 1, ?, ?, ?, ?)",
                    (product.id, product.name, user.id, f"{day} 12:00:00", kind,
                     "Found stock" if kind == "adjustment" else "", f"Record {number}"))
        self.client.get("/login")
        with self.client.session_transaction() as session:
            token = session["csrf_token"]
        self.client.post("/login", data={"username": "admin", "password": "admin123", "csrf_token": token})

    def csv_rows(self, url):
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        return list(csv.DictReader(io.StringIO(response.data.decode("utf-8-sig"))))

    def test_activity_pages_and_full_export(self):
        first = self.client.get("/activity").get_data(as_text=True)
        second = self.client.get("/activity?page=2").get_data(as_text=True)
        third = self.client.get("/activity?page=3").get_data(as_text=True)
        self.assertIn("Showing 1–50 of 111", first)
        self.assertIn("Showing 51–100 of 111", second)
        self.assertIn("Showing 101–111 of 111", third)
        self.assertEqual(first.count('class="movement-notes"'), 50)
        self.assertEqual(second.count('class="movement-notes"'), 50)
        self.assertEqual(third.count('class="movement-notes"'), 11)
        self.assertIn("Record 111", first)
        self.assertNotIn("Record 1</td>", first)
        self.assertEqual(len(self.csv_rows("/reports?report=movement&export=csv&page=1")), 111)

    def test_adjustment_pages_filter_and_full_export(self):
        first = self.client.get("/adjustments").get_data(as_text=True)
        second = self.client.get("/adjustments?page=2").get_data(as_text=True)
        self.assertIn("Showing 1–50 of 55", first)
        self.assertIn("Showing 51–55 of 55", second)
        self.assertEqual(first.count('class="movement-notes"'), 50)
        self.assertEqual(second.count('class="movement-notes"'), 5)
        self.assertNotIn("Record 111", first)
        self.assertEqual(len(self.csv_rows("/reports?report=adjustment&export=csv")), 55)
        filtered = self.client.get("/adjustments?start=2026-10-20&end=2026-10-20").get_data(as_text=True)
        self.assertIn("Showing 1–50 of 55", filtered)
        self.assertIn("start=2026-10-20", filtered)
        self.assertIn("end=2026-10-20", filtered)
        self.assertEqual(len(self.csv_rows("/reports?report=adjustment&start=2026-10-21&end=2026-10-21&export=csv")), 0)
        self.assertEqual(len(self.csv_rows("/reports?report=movement&start=2026-10-21&end=2026-10-21&export=csv")), 51)

    def test_invalid_and_out_of_range_pages(self):
        for page in ("0", "abc", "-1"):
            self.assertEqual(self.client.get(f"/activity?page={page}").status_code, 400)
            self.assertEqual(self.client.get(f"/adjustments?page={page}").status_code, 400)
        self.assertIn("Page 3 of 3", self.client.get("/activity?page=999").get_data(as_text=True))
        self.assertIn("Page 2 of 2", self.client.get("/adjustments?page=999").get_data(as_text=True))


if __name__ == "__main__":
    unittest.main()
