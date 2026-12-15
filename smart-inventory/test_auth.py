"""Authentication and permission regression checks using isolated SQLite files."""
import os
import tempfile
import unittest

from app import create_app
from models import Inventory, UserStore, db, init_db
from werkzeug.security import generate_password_hash


class AuthenticationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = os.path.join(self.temp.name, 'inventory.db')
        self.app = create_app(self.path, legacy_ui=True)
        self.app.config['TESTING'] = True
        self.client = self.app.test_client()
        self.users = UserStore(self.path)

    def post(self, path, **data):
        self.client.get('/login')
        with self.client.session_transaction() as session:
            data['csrf_token'] = session['csrf_token']
        return self.client.post(path, data=data, follow_redirects=True)

    def login(self, username, password):
        return self.post('/login', username=username, password=password)

    def test_demo_accounts_login_and_logout(self):
        page = self.client.get('/login').get_data(as_text=True)
        self.assertNotIn('Demo Accounts', page)
        for username, password, role in [('admin', 'admin123', 'admin'), ('user', 'user123', 'user')]:
            with self.subTest(role=role):
                user = self.users.get_by_username(username)
                self.assertEqual(user.role, role)
                self.assertNotEqual(user.password_hash, password)
                self.assertTrue(user.check_password(password))
                self.assertFalse(user.check_password('wrong'))
                response = self.login(username, password)
                self.assertEqual(response.status_code, 200)
                self.assertIn(b'Total products', response.data)
                self.assertEqual(b'Manage Users' in response.data, role == 'admin')
                self.assertNotIn(user.password_hash.encode(), response.data)
                self.post('/logout')
                self.assertEqual(self.client.get('/').status_code, 302)
        self.assertIn(b'Invalid username or password', self.login('admin', 'wrong').data)

    def test_signup_validation_and_fixed_role(self):
        for data, message in [
            ({'username': '', 'password': 'abcdefgh', 'confirm_password': 'abcdefgh'}, b'All fields'),
            ({'username': 'new', 'password': '', 'confirm_password': ''}, b'All fields'),
            ({'username': 'new', 'password': 'abcdefgh', 'confirm_password': 'different'}, b'do not match'),
            ({'username': 'new', 'password': 'short', 'confirm_password': 'short'}, b'at least 8'),
            ({'username': 'admin', 'password': 'abcdefgh', 'confirm_password': 'abcdefgh'}, b'already exists'),
        ]:
            with self.subTest(data=data):
                self.assertIn(message, self.post('/signup', **data).data)
        response = self.post('/signup', username='student', password='student123',
                             confirm_password='student123', role='admin')
        self.assertIn(b'Account created successfully', response.data)
        user = self.users.get_by_username('student')
        self.assertEqual(user.role, 'user')
        self.assertTrue(user.created_at)
        self.assertTrue(user.check_password('student123'))
        self.assertIn(b'already exists', self.post('/signup', username='student',
                      password='another123', confirm_password='another123').data)
        self.assertIn(b'Total products', self.login('student', 'student123').data)

    def test_user_cannot_call_any_admin_mutation(self):
        self.login('user', 'user123')
        for path in ['/products/add', '/products/1/edit', '/products/1/delete',
                     '/users/add', '/users/1/role', '/users/1/active']:
            with self.subTest(path=path):
                self.assertEqual(self.post(path, username='intruder', password='password123',
                                 role='admin', active='0').status_code, 403)
        self.assertIsNone(self.users.get_by_username('intruder'))
        self.assertEqual(self.client.post('/users/add').status_code, 400)

    def test_inventory_and_admin_management_still_work(self):
        self.login('admin', 'admin123')
        self.post('/products/add', name='Notebook', quantity='3', price='25', min_stock='5')
        inventory = Inventory(self.path)
        product = inventory.get_products()[0]
        self.post(f'/products/{product.id}/edit', name='Notebook', quantity='4', price='30', min_stock='5')
        self.post('/users/add', username='managed', password='password123', role='user')
        managed = self.users.get_by_username('managed')
        self.post(f'/users/{managed.id}/active', active='0')
        self.assertFalse(self.users.get_by_id(managed.id).is_active)
        self.post('/logout')
        self.login('user', 'user123')
        for action in ['IN', 'OUT']:
            self.post(f'/products/{product.id}/stock', action=action, amount='2')
        self.assertEqual(inventory.get_products()[0].quantity, 4)
        self.assertEqual(len(inventory.get_recent_history()), 2)
        page = self.client.get('/products').data
        for text in [b'Search products', b'Low Stock', b'Notebook']:
            self.assertIn(text, page)
        self.assertIn(b'Notebook', self.client.get('/activity').data)
        self.post('/logout')
        self.login('admin', 'admin123')
        self.post(f'/products/{product.id}/delete')
        self.assertEqual(inventory.get_products(), [])
        self.assertEqual(len(inventory.get_recent_history()), 2)

    def test_restart_preserves_accounts_passwords_and_roles(self):
        self.users.create_user('persisted', 'password123')
        with db(self.path) as conn:
            conn.execute('UPDATE users SET password_hash = ?, role = ?, is_active = 0 WHERE username = ?',
                         (generate_password_hash('changed123'), 'user', 'admin'))
            before = [tuple(r) for r in conn.execute('SELECT * FROM users ORDER BY id')]
        create_app(self.path, legacy_ui=True)
        create_app(self.path, legacy_ui=True)
        with db(self.path) as conn:
            after = [tuple(r) for r in conn.execute('SELECT * FROM users ORDER BY id')]
        self.assertEqual(before, after)
        self.assertTrue(self.users.get_by_username('admin').check_password('changed123'))

    def test_existing_schema_migration_preserves_old_accounts(self):
        path = os.path.join(self.temp.name, 'legacy.db')
        with db(path) as conn:
            conn.execute('CREATE TABLE users (id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, '
                         'password_hash TEXT NOT NULL, role TEXT NOT NULL, is_active INTEGER NOT NULL DEFAULT 1)')
            saved_hash = generate_password_hash('original123')
            conn.execute('INSERT INTO users VALUES (7, ?, ?, ?, 1)', ('admin', saved_hash, 'admin'))
        init_db(path)
        init_db(path)
        store = UserStore(path)
        self.assertEqual(store.get_by_username('admin').password_hash, saved_hash)
        self.assertIsNone(store.get_by_username('admin').created_at)
        self.assertEqual(len(store.list_users()), 2)
        store.create_user('new', 'password123')
        self.assertTrue(store.get_by_username('new').created_at)


if __name__ == '__main__':
    unittest.main()
