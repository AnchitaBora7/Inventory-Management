"""Expiry validation, migration, alert boundaries and HTTP integration."""
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import date
from unittest.mock import patch

from app import create_app
from models import Inventory, InventoryError, Product, init_db


class ExpiryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, 'expiry.db')
        self.app = create_app(self.path, secret_key='test', legacy_ui=True)
        self.app.config['TESTING'] = True
        self.inventory = Inventory(self.path)
        self.client = self.app.test_client()

    def post(self, path, **data):
        self.client.get('/login')
        with self.client.session_transaction() as session:
            data['csrf_token'] = session['csrf_token']
        return self.client.post(path, data=data, follow_redirects=True)

    def test_alert_boundaries_and_empty_stock(self):
        today = date(2026, 10, 14)
        for name, expiry, quantity in [
            ('Expired', '2026-10-13', 5), ('Today', '2026-10-14', 5),
            ('Soon', '2026-11-13', 5), ('Later', '2026-11-14', 5),
            ('Sold out', '2026-10-10', 0), ('Undated', None, 5),
        ]:
            self.inventory.add_product(name, quantity, 10, 2, expiry)
        alerts = self.inventory.get_expiry_alerts(today=today)
        self.assertEqual([p.name for p in alerts], ['Expired', 'Today', 'Soon'])
        self.assertEqual([p.expiry_status(today) for p in alerts],
                         ['Expired', 'Expires today', 'Expiring soon'])
        self.assertEqual(Product(1, 'Undated', 1, 1, 1).expiry_status(today), 'Not set')

    def test_validation_and_optional_dates(self):
        for invalid in ['2026-02-30', '20261014', '14/10/2026', 'invalid']:
            with self.subTest(invalid=invalid), self.assertRaises(InventoryError):
                self.inventory.add_product('Invalid', 5, 10, 2, invalid)
        self.assertEqual(self.inventory.get_products(), [])
        self.inventory.add_product('Plain', 5, 10, 2)
        p = self.inventory.get_products()[0]
        self.assertIsNone(p.expiry_date)
        self.inventory.update_product(p.id, p.name, 5, 10, 2, '2028-02-29')
        self.assertEqual(self.inventory.get_product(p.id).expiry_date, '2028-02-29')
        with self.assertRaises(InventoryError):
            self.inventory.update_product(p.id, p.name, 5, 10, 2, 'bad')
        self.assertEqual(self.inventory.get_product(p.id).expiry_date, '2028-02-29')
        self.inventory.update_product(p.id, p.name, 5, 10, 2, '')
        self.assertIsNone(self.inventory.get_product(p.id).expiry_date)

    def test_old_database_migration_preserves_data(self):
        path = os.path.join(self.tmp.name, 'old.db')
        with closing(sqlite3.connect(path)) as conn, conn:
            conn.execute('CREATE TABLE products (id INTEGER PRIMARY KEY, name TEXT, quantity INTEGER, price REAL, min_stock INTEGER)')
            conn.execute("INSERT INTO products VALUES (1, 'Existing', 12, 2.5, 3)")
        init_db(path)
        init_db(path)
        product = Inventory(path).get_product(1)
        self.assertEqual((product.name, product.quantity, product.price), ('Existing', 12, 2.5))
        self.assertIsNone(product.expiry_date)

    @patch('app.inventory_today', return_value=date(2026, 10, 14))
    def test_forms_alert_rendering_and_permissions(self, today):
        self.post('/login', username='admin', password='admin123')
        response = self.post('/products/add', name='Milk', quantity='5', price='10', min_stock='2', expiry_date='2026-10-14')
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'Expires today', response.data)
        product = self.inventory.get_products()[0]
        self.assertIn(b'value="2026-10-14"', self.client.get('/products/%s/edit' % product.id).data)
        self.post('/products/%s/edit' % product.id, name='Milk', quantity='5', price='10', min_stock='2', expiry_date='2026-10-13')
        self.assertEqual(self.inventory.get_product(product.id).expiry_date, '2026-10-13')
        response = self.post('/products/%s/stock' % product.id, action='OUT', amount='1')
        self.assertEqual(self.inventory.get_product(product.id).quantity, 4)
        self.assertIn(b'Expired', response.data)
        self.assertEqual(len(self.inventory.get_recent_history()), 1)
        self.post('/logout')
        self.post('/login', username='user', password='user123')
        self.assertIn(b'Expiry date alerts', self.client.get('/expiry-alerts').data)
        self.assertEqual(self.post('/products/%s/edit' % product.id, expiry_date='2030-01-01').status_code, 403)
        self.assertEqual(self.inventory.get_product(product.id).expiry_date, '2026-10-13')


if __name__ == '__main__':
    unittest.main()
