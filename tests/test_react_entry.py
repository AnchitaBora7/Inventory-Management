"""The shipped app exposes one React interface while Flask keeps its API."""
import os
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), "smart-inventory"))

from app import create_app  # noqa: E402


class ReactEntryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.app = create_app(os.path.join(self.temp.name, "inventory.db"), secret_key="test")
        self.client = self.app.test_client()

    def test_single_interface_and_api(self):
        page = self.client.get("/")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b'/assets/', page.data)
        self.assertIn(b'Smart Inventory React', page.data)
        page.close()
        self.assertEqual(self.client.get("/products").location, "/")
        self.assertEqual(self.client.get("/login").location, "/")
        self.assertEqual(self.client.get("/api/session").status_code, 200)

        token = self.client.get("/api/session").json["csrf_token"]
        login = self.client.post("/api/login", data={
            "username": "admin", "password": "admin123", "csrf_token": token,
        })
        self.assertEqual(login.status_code, 200)
        self.assertEqual(self.client.get("/api/workspace").status_code, 200)
        self.assertEqual(self.client.get("/reports?export=csv").status_code, 200)
        pdf = self.client.get("/api/report?report=stock&export=pdf")
        self.assertEqual(pdf.status_code, 200)
        self.assertEqual(pdf.mimetype, "application/pdf")
        self.assertTrue(pdf.data.startswith(b"%PDF-"))
        self.assertIn('attachment; filename="stock-report.pdf"', pdf.headers["Content-Disposition"])

    def test_live_adjustments_only_remove_damaged_or_lost_stock(self):
        token = self.client.get("/api/session").json["csrf_token"]
        self.client.post("/api/login", data={
            "username": "admin", "password": "admin123", "csrf_token": token,
        })
        self.assertEqual(self.client.post("/api/products", data={
            "csrf_token": token, "name": "Test item", "quantity": "5",
            "price": "1", "min_stock": "1",
        }).status_code, 201)
        product_id = self.client.get("/api/workspace").json["products"][0]["id"]
        base = {"csrf_token": token, "product_id": product_id, "amount": "1"}
        self.assertEqual(self.client.post("/api/adjustments", data={
            **base, "direction": "increase", "reason": "Damaged",
        }).status_code, 400)
        self.assertEqual(self.client.post("/api/adjustments", data={
            **base, "direction": "decrease", "reason": "Counting error",
        }).status_code, 400)
        self.assertEqual(self.client.post("/api/adjustments", data={
            **base, "direction": "decrease", "reason": "Damaged", "notes": "ignored",
        }).status_code, 200)
        workspace = self.client.get("/api/workspace").json
        self.assertEqual(workspace["products"][0]["quantity"], 4)
        self.assertEqual(workspace["recent"][0]["notes"], "")


if __name__ == "__main__":
    unittest.main()
