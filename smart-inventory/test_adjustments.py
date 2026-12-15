"""Stock adjustment validation, audit records, transactions and integration."""
import csv
import io
import os
import sqlite3
import tempfile
import unittest
from datetime import date

from app import create_app
from models import Inventory, InventoryError, UserStore, db, init_db


class AdjustmentTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = os.path.join(self.temp.name, 'adjustments.db')
        self.app = create_app(self.path, secret_key='test', legacy_ui=True)
        self.app.config['TESTING'] = True
        self.client = self.app.test_client()
        self.inventory = Inventory(self.path)
        self.inventory.add_product('Notebook', 10, 5, 3)
        self.product = self.inventory.get_products()[0]
        self.user = UserStore(self.path).get_by_username('user')

    def post(self, path, **data):
        self.client.get('/login')
        with self.client.session_transaction() as session:
            data['csrf_token'] = session['csrf_token']
        return self.client.post(path, data=data, follow_redirects=True)

    def adjust(self, **overrides):
        values = dict(product_id=self.product.id, user_id=self.user.id, direction='decrease',
                      amount='3', reason='Damaged', notes='Wet packaging')
        values.update(overrides)
        return self.inventory.adjust_stock(**values)

    def test_increase_decrease_and_audit(self):
        self.adjust()
        self.assertEqual(self.inventory.get_product(self.product.id).quantity, 7)
        self.adjust(direction='increase', amount='2', reason='Found stock', notes='Found on shelf')
        self.assertEqual(self.inventory.get_product(self.product.id).quantity, 9)
        history = self.inventory.get_recent_history()
        self.assertEqual([(m.action, m.quantity, m.movement_type, m.reason) for m in history],
                         [('IN', 2, 'adjustment', 'Found stock'), ('OUT', 3, 'adjustment', 'Damaged')])
        self.assertEqual(history[1].username, 'user')
        self.assertEqual(history[1].notes, 'Wet packaging')
        self.assertTrue(history[1].timestamp)
        self.inventory.delete_product(self.product.id)
        self.assertEqual(self.inventory.get_movements()[0].product_name, 'Notebook')
        self.assertEqual(self.inventory.get_movements()[0].reason, 'Found stock')

    def test_invalid_input_and_insufficient_stock_save_nothing(self):
        for invalid in [dict(amount='11'), dict(amount='0'), dict(amount='-2'), dict(amount='1.5'),
                        dict(amount='bad'), dict(direction='bad'), dict(reason=''), dict(reason='fake'),
                        dict(notes='x'*501), dict(product_id=999)]:
            with self.subTest(invalid=invalid), self.assertRaises(InventoryError):
                self.adjust(**invalid)
            self.assertEqual(self.inventory.get_product(self.product.id).quantity, 10)
            self.assertEqual(self.inventory.get_movements(), [])
        self.adjust(amount='10', reason='Lost')
        self.assertEqual(self.inventory.get_product(self.product.id).quantity, 0)

    def test_history_failure_rolls_back_quantity(self):
        with db(self.path) as conn:
            conn.execute("CREATE TRIGGER reject_adjustment BEFORE INSERT ON stock_movements BEGIN SELECT RAISE(ABORT, 'test failure'); END")
        with self.assertRaises(sqlite3.IntegrityError):
            self.adjust()
        self.assertEqual(self.inventory.get_product(self.product.id).quantity, 10)
        self.assertEqual(self.inventory.get_movements(), [])

    def test_forms_permissions_validation_and_reports(self):
        self.assertEqual(self.client.get('/adjustments').status_code, 302)
        for role in ['user', 'admin']:
            self.post('/login', username=role, password=role+'123')
            self.assertEqual(self.client.get('/adjustments').status_code, 200)
            self.assertEqual(self.client.post('/adjustments', data={}).status_code, 400)
            response = self.post('/adjustments', product_id=self.product.id, direction='decrease', amount='1', reason='Damaged', notes='<script>alert(1)</script>')
            self.assertEqual(response.request.path, '/activity')
            self.assertIn(b'Adjustment', response.data)
            self.assertIn(b'Damaged', response.data)
            self.assertIn(b'&lt;script&gt;', response.data)
            self.assertNotIn(b'<script>alert(1)</script>', response.data)
            invalid = self.post('/adjustments', product_id=self.product.id, direction='decrease', amount='999', reason='Lost', notes='Keep this note')
            self.assertEqual(invalid.status_code, 400)
            self.assertIn(b'Not enough stock', invalid.data)
            self.assertIn(b'Keep this note', invalid.data)
            self.post('/logout')
        self.post('/login', username='user', password='user123')
        response = self.client.get('/reports?report=movement&export=csv')
        rows = list(csv.DictReader(io.StringIO(response.data.decode('utf-8-sig'))))
        self.assertEqual(rows[0]['Type'], 'Adjustment')
        self.assertEqual(rows[0]['Reason'], 'Damaged')
        self.assertEqual(rows[0]['Units'], '1')
        self.assertIn(b'Damaged', self.client.get('/reports?report=movement&export=print').data)

    def test_ordinary_movements_and_monthly_chart_remain_distinct(self):
        self.adjust()
        self.inventory.change_stock(self.product.id, self.user.id, 'IN', 2)
        self.inventory.change_stock(self.product.id, self.user.id, 'OUT', 1)
        latest = self.inventory.get_recent_history()[0]
        self.assertEqual((latest.movement_type, latest.reason, latest.notes), ('stock', '', ''))
        chart = self.inventory.get_chart_data(today=date.today())
        self.assertEqual(sum(chart['monthly']['incoming']), 2)
        self.assertEqual(sum(chart['monthly']['outgoing']), 1)
        self.assertEqual(self.inventory.get_dashboard_stats()['total_units'], 8)

    def test_migration_keeps_old_history(self):
        with db(self.path) as conn:
            conn.execute('DROP TABLE stock_movements')
            conn.execute("CREATE TABLE stock_movements (id INTEGER PRIMARY KEY, product_id INTEGER REFERENCES products(id) ON DELETE SET NULL, product_name TEXT NOT NULL, user_id INTEGER NOT NULL REFERENCES users(id), action TEXT NOT NULL CHECK (action IN ('IN','OUT')), quantity INTEGER NOT NULL, timestamp TEXT NOT NULL)")
            conn.execute("INSERT INTO stock_movements VALUES (1, ?, 'Notebook', ?, 'IN', 4, '2026-10-14 12:00:00')", (self.product.id, self.user.id))
        init_db(self.path)
        init_db(self.path)
        movement = self.inventory.get_recent_history()[0]
        self.assertEqual((movement.quantity, movement.movement_type, movement.reason, movement.notes), (4, 'stock', '', ''))
        self.adjust()
        self.assertEqual(len(self.inventory.get_movements()), 2)


if __name__ == '__main__':
    unittest.main()
