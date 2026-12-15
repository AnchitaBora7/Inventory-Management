"""Batch QR image, lookup, and live expiry details."""
import io
import os
import tempfile
import unittest

from PIL import Image

from app import create_app
from models import Inventory, UserStore


class BatchQrTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = os.path.join(self.temp.name, "inventory.db")
        self.app = create_app(self.path, secret_key="test", legacy_ui=True)
        self.app.config["TESTING"] = True
        self.client = self.app.test_client()
        self.inventory = Inventory(self.path)
        self.user = UserStore(self.path).get_by_username("user")
        self.inventory.add_product("Apples", 5, 2, 2, "2020-01-01")
        self.product = self.inventory.get_products()[0]
        self.batch = self.inventory.get_batches(self.product.id)[0]

    def post(self, path, **data):
        self.client.get("/login")
        with self.client.session_transaction() as saved:
            data["csrf_token"] = saved["csrf_token"]
        return self.client.post(path, data=data)

    def login(self):
        self.post("/login", username="user", password="user123")

    def test_png_export_lookup_and_login_protection(self):
        detail = f"/batches/{self.batch.id}"
        png = detail + "/qr.png"
        for path in (detail, png, "/batches/scan", f"/products/{self.product.id}/batches"):
            self.assertEqual(self.client.get(path).status_code, 302)
        self.login()
        response = self.client.get(png)
        self.assertEqual(response.mimetype, "image/png")
        with Image.open(io.BytesIO(response.data)) as image:
            self.assertEqual(image.format, "PNG")
            self.assertGreaterEqual(image.width, 210)
        self.assertIn(f"batch-{self.batch.id}-qr.png", self.client.get(png + "?download=1").headers["Content-Disposition"])
        self.assertIn(f"SI-BATCH-{self.batch.id}", self.client.get(detail).get_data(as_text=True))
        found = self.post("/batches/lookup", code=f"SI-BATCH-{self.batch.id}")
        self.assertEqual(found.status_code, 302)
        self.assertEqual(found.headers["Location"], detail)
        self.assertIn("vendor/html5-qrcode-2.3.8.min.js", self.client.get("/batches/scan").get_data(as_text=True))
        vendor_response = self.client.get("/static/vendor/html5-qrcode-2.3.8.min.js")
        self.assertEqual(vendor_response.status_code, 200)
        vendor_response.close()

    def test_scanned_details_refresh_but_empty_batch_disappears_from_labels(self):
        self.login()
        detail = f"/batches/{self.batch.id}"
        self.assertIn("Expired", self.client.get(detail).get_data(as_text=True))
        self.inventory.change_stock(self.product.id, self.user.id, "OUT", 5)
        html = self.client.get(detail).get_data(as_text=True)
        self.assertIn("0 units remaining", html)
        self.assertIn("2020-01-01", html)
        labels_page = self.client.get(f"/products/{self.product.id}/batches").get_data(as_text=True)
        self.assertNotIn(f'href="{detail}"', labels_page)
        self.assertIn("No stocked batches need QR labels", labels_page)
        self.assertNotIn("Active batch QR labels", self.client.get("/products").get_data(as_text=True))
        self.inventory.change_stock(self.product.id, self.user.id, "IN", 3, expiry_date="2030-01-01")
        active_batch = self.inventory.get_batches(self.product.id)[0]
        labels_page = self.client.get(f"/products/{self.product.id}/batches").get_data(as_text=True)
        self.assertNotIn(f'href="{detail}"', labels_page)
        self.assertIn(f'/batches/{active_batch.id}', labels_page)

    def test_invalid_missing_and_deleted_batches(self):
        self.login()
        self.assertEqual(self.post("/batches/lookup", code="https://example.com").headers["Location"], "/batches/scan")
        self.assertEqual(self.post("/batches/lookup", code="SI-BATCH-999999").status_code, 404)
        self.assertEqual(self.client.get("/batches/999999/qr.png").status_code, 404)
        self.inventory.delete_product(self.product.id)
        self.assertEqual(self.client.get(f"/batches/{self.batch.id}").status_code, 404)


if __name__ == "__main__":
    unittest.main()
