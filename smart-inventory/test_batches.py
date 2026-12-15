"""Batch expiry isolation, stock allocation, permissions, and safe migration."""
import csv
import io
import os
import tempfile
import unittest
from datetime import date
from app import create_app
from models import Inventory, InventoryError, UserStore, db, init_db


class BatchTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = os.path.join(self.temp.name, 'batches.db')
        self.app = create_app(self.path, secret_key='test', legacy_ui=True)
        self.app.config['TESTING'] = True
        self.inventory = Inventory(self.path)
        self.client = self.app.test_client()
        self.user = UserStore(self.path).get_by_username('user')
        self.inventory.add_product('Apples', 5, 10, 2, '2026-10-06', 'Fruit')
        self.product = self.inventory.get_products()[0]

    def post(self, path, **data):
        self.client.get('/login')
        with self.client.session_transaction() as session:
            data['csrf_token'] = session['csrf_token']
        return self.client.post(path, data=data, follow_redirects=True)

    def login(self, name='user'):
        self.post('/login', username=name, password=name+'123')

    def receive(self, amount=7, expiry='2026-11-01'):
        self.inventory.change_stock(self.product.id, self.user.id, 'IN', amount, expiry_date=expiry)

    def test_receipts_keep_dates_separate_and_alert_actual_batch_units(self):
        self.receive()
        batches = self.inventory.get_batches(self.product.id)
        self.assertEqual([(b.quantity, b.expiry_date) for b in batches], [(5, '2026-10-06'), (7, '2026-11-01')])
        self.assertEqual(self.inventory.get_product(self.product.id).quantity, 12)
        alerts = self.inventory.get_expiry_alerts(today=date(2026, 10, 14))
        self.assertEqual([(b.quantity, b.expiry_status(date(2026,10,14))) for b in alerts], [(5, 'Expired'), (7, 'Expiring soon')])
        self.receive(2, '2026-11-01')
        self.assertEqual(len(self.inventory.get_batches(self.product.id)), 2)
        self.assertEqual(self.inventory.get_batches(self.product.id)[1].quantity, 9)
        self.assertIn('2026-11-01', self.inventory.get_recent_history()[0].batch_details)

    def test_stock_out_consumes_earliest_expiry_then_undated(self):
        self.receive()
        self.receive(4, None)
        self.inventory.change_stock(self.product.id, self.user.id, 'OUT', 8)
        remaining = self.inventory.get_batches(self.product.id)
        self.assertEqual([(b.quantity, b.expiry_date) for b in remaining], [(4, '2026-11-01'), (4, None)])
        product = self.inventory.get_product(self.product.id)
        self.assertEqual((product.quantity, product.expiry_date), (8, '2026-11-01'))
        details = self.inventory.get_recent_history()[0].batch_details
        self.assertIn('5 units (2026-10-06)', details)
        self.assertIn('3 units (2026-11-01)', details)
        self.inventory.change_stock(self.product.id, self.user.id, 'OUT', 4)
        self.assertEqual(self.inventory.get_product(self.product.id).expiry_date, None)
        self.assertEqual(self.inventory.get_expiry_alerts(today=date(2026,10,14)), [])

    def test_selected_batch_adjustments_and_rollback(self):
        self.receive()
        original, newer = self.inventory.get_batches(self.product.id)
        self.inventory.adjust_stock(self.product.id, self.user.id, 'decrease', 2, 'Damaged', batch_id=newer.id)
        self.assertEqual([(b.id, b.quantity) for b in self.inventory.get_batches(self.product.id)], [(original.id,5),(newer.id,5)])
        before = self.inventory.get_product(self.product.id).quantity
        count = len(self.inventory.get_movements())
        for args in [dict(action='OUT', amount=6, batch_id=newer.id), dict(action='IN', amount=1), dict(action='IN', amount=1, expiry_date='invalid')]:
            with self.subTest(args=args), self.assertRaises(InventoryError):
                self.inventory.change_stock(self.product.id, self.user.id, **args)
        self.assertEqual(self.inventory.get_product(self.product.id).quantity, before)
        self.assertEqual(len(self.inventory.get_movements()), count)
        self.inventory.adjust_stock(self.product.id, self.user.id, 'increase', 1, 'Found stock', batch_id=newer.id)
        self.assertEqual(self.inventory.get_batches(self.product.id)[1].quantity, 6)

    def test_multiple_batches_cannot_be_collapsed_by_product_edit(self):
        self.receive()
        with self.assertRaises(InventoryError):
            self.inventory.update_product(self.product.id, 'Apples', 99, 10, 2, '2030-01-01', 'Fruit')
        self.inventory.update_product(self.product.id, 'Fresh Apples', 12, 11, 2, '2026-10-06', 'Fruit')
        self.assertEqual(self.inventory.get_product(self.product.id).quantity, 12)
        self.assertEqual(len(self.inventory.get_batches(self.product.id)), 2)

    def test_user_cannot_add_but_can_receive_dated_stock(self):
        self.login()
        for page in ['/', '/products', '/adjustments']:
            self.assertNotIn(b'href="/products/add"', self.client.get(page).data)
        self.assertEqual(self.client.get('/products/add').status_code, 403)
        response = self.post('/products/add', name='Bread', quantity=3, price=5, min_stock=2, expiry_date='2026-11-01')
        self.assertEqual(response.status_code, 403)
        self.assertEqual(len(self.inventory.get_products()), 1)
        self.assertEqual(self.client.get('/users').status_code, 403)
        self.assertEqual(self.client.get(f'/products/{self.product.id}/edit').status_code, 403)
        path = f'/products/{self.product.id}/stock'
        self.assertIn(b'Expiry for this delivery', self.client.get(path).data)
        self.post(path, action='IN', amount='7', expiry_mode='dated', expiry_date='2026-11-01')
        self.assertEqual(len(self.inventory.get_batches(self.product.id)), 2)
        self.assertEqual(self.inventory.get_product(self.product.id).quantity, 12)
        self.assertIn(b'Batch #', self.client.get('/products').data)
        bad = self.post(path, action='IN', amount='2', expiry_mode='dated', expiry_date='')
        self.assertIn(b'Enter the expiry date', bad.data)
        self.assertEqual(self.inventory.get_product(self.product.id).quantity, 12)
        self.post(path, action='IN', amount='2', expiry_mode='none')
        self.assertEqual(self.inventory.get_product(self.product.id).quantity, 14)
        csv_response = self.client.get('/reports?report=stock&export=csv')
        self.assertIn('2026-10-06', csv_response.data.decode('utf-8-sig'))
        self.assertIn('2026-11-01', csv_response.data.decode('utf-8-sig'))

    def test_foreign_batch_is_rejected_and_deleted_product_keeps_audit(self):
        self.inventory.add_product('Other', 2, 1, 0)
        other = next(p for p in self.inventory.get_products() if p.name == 'Other')
        batch = self.inventory.get_batches(other.id)[0]
        with self.assertRaises(InventoryError):
            self.inventory.adjust_stock(self.product.id, self.user.id, 'decrease', 1, 'Damaged', batch_id=batch.id)
        self.receive()
        details = self.inventory.get_recent_history()[0].batch_details
        self.inventory.delete_product(self.product.id)
        self.assertEqual(self.inventory.get_recent_history()[0].batch_details, details)
        self.assertEqual(self.inventory.get_batches(self.product.id), [])

    def test_migration_preserves_existing_quantity_date_and_is_idempotent(self):
        path = os.path.join(self.temp.name, 'legacy.db')
        with db(path) as conn:
            conn.execute('CREATE TABLE products (id INTEGER PRIMARY KEY, name TEXT, quantity INTEGER, price REAL, min_stock INTEGER, expiry_date TEXT)')
            conn.execute("INSERT INTO products VALUES (1, 'Legacy', 4, 10, 2, '2026-10-06')")
        init_db(path)
        init_db(path)
        batches = Inventory(path).get_batches(1)
        self.assertEqual([(b.quantity,b.expiry_date) for b in batches], [(4,'2026-10-06')])
        self.assertEqual(Inventory(path).get_product(1).quantity, 4)

    def test_audit_failure_rolls_back_batch_and_product_totals(self):
        with db(self.path) as conn:
            conn.execute("CREATE TRIGGER reject_movement BEFORE INSERT ON stock_movements BEGIN SELECT RAISE(ABORT, 'failure'); END")
        import sqlite3
        with self.assertRaises(sqlite3.IntegrityError):
            self.receive()
        self.assertEqual(self.inventory.get_product(self.product.id).quantity, 5)
        self.assertEqual(len(self.inventory.get_batches(self.product.id)), 1)


    def test_concurrent_stock_out_cannot_overdraw_batches(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        ready = Barrier(2)
        def issue():
            ready.wait()
            try:
                Inventory(self.path).change_stock(self.product.id, self.user.id, 'OUT', 4)
                return 'saved'
            except InventoryError:
                return 'rejected'
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda unused: issue(), range(2)))
        self.assertCountEqual(results, ['saved', 'rejected'])
        self.assertEqual(self.inventory.get_product(self.product.id).quantity, 1)
        self.assertEqual(sum(b.quantity for b in self.inventory.get_batches(self.product.id)), 1)
        self.assertEqual(len(self.inventory.get_movements()), 1)


if __name__ == '__main__':
    unittest.main()
