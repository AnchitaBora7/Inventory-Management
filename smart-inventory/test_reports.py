"""Navigation, category migration, reporting, exports and chart aggregation."""
import csv
import io
import json
import os
import re
import tempfile
import unittest
from datetime import date
from unittest.mock import patch

from app import create_app
from models import Inventory, InventoryError, UserStore, db, init_db


class ReportsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = os.path.join(self.temp.name, 'reports.db')
        self.app = create_app(self.path, secret_key='test', legacy_ui=True)
        self.app.config['TESTING'] = True
        self.client = self.app.test_client()
        self.inventory = Inventory(self.path)
        self.users = UserStore(self.path)

    def post(self, path, **data):
        self.client.get('/login')
        with self.client.session_transaction() as session:
            data['csrf_token'] = session['csrf_token']
        return self.client.post(path, data=data, follow_redirects=True)

    def login(self, name='admin'):
        self.post('/login', username=name, password=name+'123')

    def add(self, name='Notebook', quantity=10, category='Office'):
        self.inventory.add_product(name, quantity, 2.5, 3, category=category)
        return next(p for p in self.inventory.get_products() if p.name == name)

    def test_sidebar_badges_follow_current_alerts_without_replacing_icons(self):
        self.login()

        def alert_links():
            html = self.client.get('/products').get_data(as_text=True)
            return tuple(re.search(r'<a[^>]*href="/' + path + r'"[^>]*>(.*?)</a>', html, re.S).group(0)
                         for path in ('stock-alerts', 'expiry-alerts'))

        with patch('app.inventory_today', return_value=date(2026, 10, 21)):
            stock_link, expiry_link = alert_links()
            self.assertIn('&#9888;', stock_link)
            self.assertIn('&#9201;', expiry_link)
            self.assertNotIn('nav-alert-badge', stock_link)
            self.assertNotIn('nav-alert-badge', expiry_link)

            low = self.add('Low', quantity=1)
            stock_link, expiry_link = alert_links()
            self.assertIn('nav-alert-badge', stock_link)
            self.assertIn('&#9888;', stock_link)
            self.assertIn('1 active alert', stock_link)
            self.assertNotIn('nav-alert-badge', expiry_link)
            self.assertIn('&#9201;', expiry_link)

            self.inventory.add_product('Dated', 10, 1, 2, expiry_date='2026-10-23')
            stock_link, expiry_link = alert_links()
            self.assertIn('nav-alert-badge', expiry_link)
            self.assertIn('&#9201;', expiry_link)
            self.assertIn('1 active alert', expiry_link)

            self.inventory.change_stock(low.id, self.users.get_by_username('admin').id, 'IN', 3)
            stock_link, expiry_link = alert_links()
            self.assertNotIn('nav-alert-badge', stock_link)
            self.assertIn('&#9888;', stock_link)
            self.assertIn('nav-alert-badge', expiry_link)

    def move(self, product, action, amount, timestamp):
        self.inventory.change_stock(product.id, self.users.get_by_username('admin').id, action, amount)
        with db(self.path) as conn:
            conn.execute('UPDATE stock_movements SET timestamp = ? WHERE id = (SELECT MAX(id) FROM stock_movements)', (timestamp,))

    def test_separate_pages_and_permissions(self):
        public_pages = ['/', '/products', '/stock-alerts', '/expiry-alerts', '/activity', '/charts', '/reports']
        admin_pages = ['/products/add', '/users']
        for path in public_pages + admin_pages + ['/reports?export=csv', '/reports?export=print']:
            self.assertEqual(self.client.get(path).status_code, 302)
        self.login('user')
        for path in public_pages:
            self.assertEqual(self.client.get(path).status_code, 200, path)
        for path in admin_pages:
            self.assertEqual(self.client.get(path).status_code, 403)
        html = self.client.get('/').get_data(as_text=True)
        self.assertNotIn('id="product-table"', html)
        self.assertNotIn('<canvas', html)
        self.assertNotIn('id="users"', html)
        self.assertNotIn('href="#', html)
        self.assertIn('href="/charts"', html)
        self.assertIn('aria-current="page"', self.client.get('/reports').get_data(as_text=True))
        self.assertEqual(self.client.get('/reports?export=csv').status_code, 200)

    def test_product_pages_save_categories_and_expiry(self):
        self.login()
        response = self.post('/products/add', name='Milk', price='3.5', quantity='5', min_stock='2', category='Dairy', expiry_date='2030-01-01')
        self.assertEqual(response.request.path, '/products')
        product = self.inventory.get_products()[0]
        self.assertEqual((product.category, product.expiry_date), ('Dairy', '2030-01-01'))
        form = self.client.get(f'/products/{product.id}/edit').get_data(as_text=True)
        self.assertIn('value="Dairy"', form)
        self.assertIn('value="2030-01-01"', form)
        self.post(f'/products/{product.id}/edit', name='Milk', price='3.5', quantity='5', min_stock='2', category='Chilled', expiry_date='')
        self.assertEqual(self.inventory.get_product(product.id).category, 'Chilled')
        self.assertIsNone(self.inventory.get_product(product.id).expiry_date)
        self.assertEqual(self.client.get('/products/999/edit').status_code, 404)
        with self.assertRaises(InventoryError):
            self.add('Bad', category='x'*61)

    def test_inclusive_movement_range_exports_and_deleted_products(self):
        self.login()
        product = self.add()
        self.move(product, 'IN', 4, '2026-10-01 00:00:00')
        self.move(product, 'OUT', 2, '2026-10-31 23:59:59')
        self.move(product, 'IN', 9, '2026-11-01 00:00:00')
        self.inventory.delete_product(product.id)
        movements = self.inventory.get_movements('2026-10-01', '2026-10-31')
        self.assertEqual([m.quantity for m in movements], [2, 4])
        url = '/reports?report=movement&start=2026-10-01&end=2026-10-31'
        response = self.client.get(url+'&export=csv')
        rows = list(csv.reader(io.StringIO(response.data.decode('utf-8-sig'))))
        self.assertEqual(len(rows), 3)
        self.assertEqual([row[-1] for row in rows[1:]], ['2', '4'])
        self.assertEqual(response.mimetype, 'text/csv')
        self.assertIn('attachment;', response.headers['Content-Disposition'])
        printable = self.client.get(url+'&export=print').get_data(as_text=True)
        self.assertIn('Notebook', printable)
        self.assertNotIn('2026-11-01', printable)
        self.assertIn('2026-10-31', printable)
        self.assertIn('report-print.js', printable)
        self.assertIn(b'Notebook', self.client.get('/activity?start=2026-10-31&end=2026-10-31').data)
        self.assertNotIn(b'2026-10-01 00:00:00', self.client.get('/activity?start=2026-10-31&end=2026-10-31').data)

    def test_invalid_report_filters(self):
        self.login()
        for query in ['report=other', 'export=exe', 'start=bad', 'end=2026-02-30', 'start=2026-11-01&end=2026-10-01']:
            self.assertEqual(self.client.get('/reports?'+query).status_code, 400)
        self.assertEqual(self.client.get('/activity?start=2026-02-30').status_code, 400)

    def test_current_low_stock_csv_and_formula_safety(self):
        self.login()
        self.add('Healthy', 10)
        self.add('Low', 3)
        self.add('Empty', 0)
        self.add('=SUM(1,2)', 4)
        response = self.client.get('/reports?report=stock&export=csv')
        rows = list(csv.reader(io.StringIO(response.data.decode('utf-8-sig'))))
        self.assertEqual(len(rows), 5)
        self.assertIn("'=SUM(1,2)", [row[0] for row in rows[1:]])
        low = self.client.get('/reports?report=low-stock&export=csv')
        rows = list(csv.reader(io.StringIO(low.data.decode('utf-8-sig'))))
        self.assertEqual({row[0] for row in rows[1:]}, {'Low', 'Empty'})
        self.assertIn(b'Current stock report', self.client.get('/reports').data)

    def test_chart_aggregation_uses_all_history_and_zero_fills_months(self):
        a = self.add('Paper', 10, 'Office')
        self.add('Pens', 4, 'Office')
        self.add('Food', 8, 'Groceries')
        for unused in range(12):
            self.move(a, 'IN', 2, '2026-10-10 12:00:00')
        self.move(a, 'OUT', 5, '2026-09-10 12:00:00')
        data = self.inventory.get_chart_data(today=date(2026, 10, 14))
        self.assertEqual(data['monthly']['labels'][0], '2025-11')
        self.assertEqual(data['monthly']['incoming'][-1], 24)
        self.assertEqual(data['monthly']['outgoing'][-2], 5)
        self.assertEqual(data['monthly']['incoming'][0], 0)
        self.assertEqual(dict(zip(data['categories']['labels'], data['categories']['units'])), {'Office': 33, 'Groceries': 8})
        self.login()
        html = self.client.get('/charts').get_data(as_text=True)
        for identifier in ['stock-health-chart', 'stock-value-chart', 'category-chart', 'monthly-chart']:
            self.assertIn(identifier, html)
        payload = re.search(r'<script id="inventory-chart-data" type="application/json">(.*?)</script>', html, re.S).group(1)
        self.assertEqual(len(json.loads(payload)['monthly']['labels']), 12)

    def test_category_migration_preserves_existing_products(self):
        path = os.path.join(self.temp.name, 'legacy.db')
        with db(path) as conn:
            conn.execute('CREATE TABLE products (id INTEGER PRIMARY KEY, name TEXT, quantity INTEGER, price REAL, min_stock INTEGER, expiry_date TEXT)')
            conn.execute("INSERT INTO products VALUES (1, 'Legacy', 10, 2, 3, '2030-01-01')")
        init_db(path)
        init_db(path)
        product = Inventory(path).get_product(1)
        self.assertEqual((product.name, product.quantity, product.expiry_date, product.category), ('Legacy', 10, '2030-01-01', 'Uncategorized'))


if __name__ == '__main__':
    unittest.main()
