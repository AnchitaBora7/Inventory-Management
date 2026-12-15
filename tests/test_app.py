"""Automated tests for Smart Inventory.  Run from the project root:
    python -m unittest discover -s tests -v
"""
import os
import re
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True  # keep smart-inventory/ free of __pycache__
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "smart-inventory"))

from app import create_app  # noqa: E402
from models import Inventory, Product, UserStore  # noqa: E402


class SmartInventoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmp.name, "test.db")
        self.app = create_app(self.db_path, secret_key="test", legacy_ui=True)
        self.users = UserStore(self.db_path)
        self.inventory = Inventory(self.db_path)
        self.users.create_user("alice", "alice123", "user")
        self.client = self.app.test_client()

    def tearDown(self):
        self.tmp.cleanup()

    # -------------------------------------------------------------- helpers

    def token(self):
        html = self.client.get("/login").get_data(as_text=True)
        if "csrf_token" not in html:  # already logged in -> dashboard has it too
            html = self.client.get("/").get_data(as_text=True)
        return re.search(r'name="csrf_token" value="([^"]+)"', html).group(1)

    def post(self, url, **data):
        data["csrf_token"] = self.token()
        return self.client.post(url, data=data)

    def login(self, username, password):
        return self.post("/login", username=username, password=password)

    def add(self, name="Pen", quantity=10, price=5, min_stock=3):
        self.inventory.add_product(name, quantity, price, min_stock)
        return next(p for p in self.inventory.get_products() if p.name == name)

    # -------------------------------------------------------------- login

    def test_valid_login_and_logout(self):
        r = self.login("alice", "alice123")
        self.assertEqual(r.status_code, 302)
        self.assertIn("alice", self.client.get("/").get_data(as_text=True))
        self.post("/logout")
        self.assertEqual(self.client.get("/").status_code, 302)

    def test_invalid_login(self):
        r = self.login("alice", "wrong")
        self.assertIn("Invalid username or password", r.get_data(as_text=True))
        self.assertEqual(self.client.get("/").status_code, 302)

    def test_passwords_are_hashed(self):
        self.assertNotEqual(self.users.get_by_username("alice").password_hash, "alice123")

    def test_disabled_user_cannot_log_in(self):
        alice = self.users.get_by_username("alice")
        self.users.set_active(alice.id, False)
        self.assertIn("Invalid", self.login("alice", "alice123").get_data(as_text=True))

    def test_post_without_csrf_token_rejected(self):
        r = self.client.post("/login", data={"username": "alice", "password": "alice123"})
        self.assertEqual(r.status_code, 400)

    # -------------------------------------------------------------- permissions

    def test_user_cannot_manage_products_or_accounts(self):
        p = self.add()
        self.login("alice", "alice123")
        self.assertEqual(self.post(f"/products/{p.id}/edit", name="Y", quantity=1, price=1, min_stock=0).status_code, 403)
        self.assertEqual(self.post(f"/products/{p.id}/delete").status_code, 403)
        self.assertEqual(self.post("/users/add", username="bob", password="bob12345", role="admin").status_code, 403)
        self.assertEqual(self.post("/users/2/role", role="admin").status_code, 403)
        self.assertEqual(self.post("/users/1/active", active="0").status_code, 403)
        self.assertEqual(len(self.inventory.get_products()), 1)
        self.assertEqual(self.inventory.get_products()[0].name, "Pen")
        self.assertIsNone(self.users.get_by_username("bob"))
        self.assertNotIn("User management", self.client.get("/").get_data(as_text=True))

    def test_logged_out_requests_redirect_to_login(self):
        r = self.post("/products/add", name="X", quantity=1, price=1, min_stock=0)
        self.assertEqual(r.status_code, 302)
        self.assertIn("/login", r.headers["Location"])
        self.assertEqual(self.inventory.get_products(), [])

    def test_admin_can_add_edit_delete_product(self):
        self.login("admin", "admin123")
        self.post("/products/add", name="Notebook", quantity=20, price=40, min_stock=5)
        p = self.inventory.get_products()[0]
        self.assertEqual((p.name, p.quantity, p.price, p.min_stock), ("Notebook", 20, 40.0, 5))
        self.post(f"/products/{p.id}/edit", name="Notebook A4", quantity=15, price=45, min_stock=5)
        self.assertEqual(self.inventory.get_product(p.id).name, "Notebook A4")
        self.post(f"/products/{p.id}/delete")
        self.assertEqual(self.inventory.get_products(), [])

    def test_invalid_product_rejected(self):
        self.login("admin", "admin123")
        self.post("/products/add", name="Bad", quantity=-1, price=1, min_stock=0)
        self.assertEqual(self.inventory.get_products(), [])
        self.assertIn("cannot be negative", self.client.get("/").get_data(as_text=True))

    # -------------------------------------------------------------- stock

    def test_stock_in_and_out_record_history(self):
        p = self.add(quantity=10)
        self.login("alice", "alice123")
        self.post(f"/products/{p.id}/stock", action="IN", amount=5)
        self.post(f"/products/{p.id}/stock", action="OUT", amount=12)
        self.assertEqual(self.inventory.get_product(p.id).quantity, 3)
        history = self.inventory.get_recent_history()
        self.assertEqual([(m.action, m.quantity, m.username) for m in history],
                         [("OUT", 12, "alice"), ("IN", 5, "alice")])

    def test_insufficient_stock_saves_nothing(self):
        p = self.add(quantity=4)
        self.login("alice", "alice123")
        self.post(f"/products/{p.id}/stock", action="OUT", amount=5)
        self.assertEqual(self.inventory.get_product(p.id).quantity, 4)
        self.assertEqual(self.inventory.get_recent_history(), [])
        self.assertIn("Not enough stock", self.client.get("/").get_data(as_text=True))

    def test_zero_or_negative_amount_rejected(self):
        p = self.add(quantity=4)
        self.login("alice", "alice123")
        self.post(f"/products/{p.id}/stock", action="IN", amount=-3)
        self.post(f"/products/{p.id}/stock", action="OUT", amount=0)
        self.assertEqual(self.inventory.get_product(p.id).quantity, 4)

    def test_history_shows_latest_10(self):
        p = self.add(quantity=0)
        alice = self.users.get_by_username("alice")
        for i in range(1, 13):
            self.inventory.change_stock(p.id, alice.id, "IN", i)
        history = self.inventory.get_recent_history(10)
        self.assertEqual(len(history), 10)
        self.assertEqual(history[0].quantity, 12)

    def test_history_kept_after_product_deleted(self):
        p = self.add()
        self.inventory.change_stock(p.id, 1, "OUT", 1)
        self.inventory.delete_product(p.id)
        self.assertEqual(self.inventory.get_recent_history()[0].product_name, "Pen")

    # -------------------------------------------------------------- status, stats, suggestions

    def test_stock_status_and_suggestion(self):
        self.assertEqual(Product(1, "a", 10, 1, 3).stock_status(), "In Stock")
        self.assertEqual(Product(1, "a", 3, 1, 3).stock_status(), "Low Stock")
        self.assertEqual(Product(1, "a", 0, 1, 3).stock_status(), "Out of Stock")
        self.assertEqual(Product(1, "a", 2, 1, 5).suggest_restock(), 8)
        self.assertEqual(Product(1, "a", 0, 1, 5).suggest_restock(), 10)
        self.assertEqual(Product(1, "a", 0, 1, 0).suggest_restock(), 0)
        self.assertEqual(Product(1, "a", 50, 1, 5).suggest_restock(), 0)

    def test_dashboard_stats(self):
        self.add("Pen", 10, 5, 3)       # in stock, value 50
        self.add("Pencil", 2, 2.5, 5)   # low, value 5
        self.add("Eraser", 0, 3, 2)     # out
        stats = self.inventory.get_dashboard_stats()
        self.assertEqual(stats, {"total_products": 3, "total_units": 12, "low_stock": 1,
                                 "out_of_stock": 1, "total_value": 55.0})
        self.login("alice", "alice123")
        html = self.client.get("/").get_data(as_text=True)
        self.assertIn("55.00", html)
        self.assertIn("+8", self.client.get("/stock-alerts").get_data(as_text=True))
        self.assertIn('data-name="pencil"', self.client.get("/products").get_data(as_text=True))

    # -------------------------------------------------------------- user management

    def test_admin_creates_user_and_changes_role(self):
        self.login("admin", "admin123")
        self.post("/users/add", username="bob", password="bob12345", role="user")
        bob = self.users.get_by_username("bob")
        self.assertEqual(bob.role, "user")
        self.post(f"/users/{bob.id}/role", role="admin")
        self.assertTrue(self.users.get_by_username("bob").is_admin())

    def test_last_active_admin_is_protected(self):
        admin = self.users.get_by_username("admin")
        self.login("admin", "admin123")
        self.post(f"/users/{admin.id}/role", role="user")
        self.assertTrue(self.users.get_by_id(admin.id).is_admin())
        self.post(f"/users/{admin.id}/active", active="0")
        self.assertTrue(self.users.get_by_id(admin.id).is_active)

    def test_disabled_user_session_ends(self):
        self.login("alice", "alice123")
        self.users.set_active(self.users.get_by_username("alice").id, False)
        self.assertEqual(self.client.get("/").status_code, 302)

    # -------------------------------------------------------------- persistence

    def test_data_persists_after_restart(self):
        self.add("Stapler", 7, 120, 2)
        restarted = create_app(self.db_path, secret_key="test", legacy_ui=True)
        client = restarted.test_client()
        html = client.get("/login").get_data(as_text=True)
        token = re.search(r'name="csrf_token" value="([^"]+)"', html).group(1)
        client.post("/login", data={"username": "alice", "password": "alice123", "csrf_token": token})
        self.assertIn("Stapler", client.get("/products").get_data(as_text=True))


if __name__ == "__main__":
    unittest.main()
