"""Data classes and database access for the Smart Inventory app.

Classes match the class diagram: User, Product, StockMovement, Inventory.
All SQL lives here so the Flask routes in app.py stay small.
"""
import secrets
import sqlite3
from math import ceil
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

from werkzeug.security import check_password_hash, generate_password_hash

ROLES = ("admin", "user")
_EXPIRY_UNSET = object()
ADJUSTMENT_REASONS = ("Damaged", "Lost", "Counting error", "Found stock", "Other")

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT    NOT NULL UNIQUE,
    password_hash TEXT    NOT NULL,
    role          TEXT    NOT NULL CHECK (role IN ('admin', 'user')),
    is_active     INTEGER NOT NULL DEFAULT 1,
    created_at    TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS products (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    name      TEXT    NOT NULL UNIQUE COLLATE NOCASE,
    quantity  INTEGER NOT NULL DEFAULT 0 CHECK (quantity >= 0),
    price     REAL    NOT NULL DEFAULT 0 CHECK (price >= 0),
    min_stock INTEGER NOT NULL DEFAULT 0 CHECK (min_stock >= 0),
    expiry_date TEXT,
    category TEXT NOT NULL DEFAULT 'Uncategorized'
);

CREATE TABLE IF NOT EXISTS stock_movements (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id   INTEGER REFERENCES products(id) ON DELETE SET NULL,
    product_name TEXT    NOT NULL,
    user_id      INTEGER NOT NULL REFERENCES users(id),
    action       TEXT    NOT NULL CHECK (action IN ('IN', 'OUT')),
    quantity     INTEGER NOT NULL CHECK (quantity > 0),
    timestamp    TEXT    NOT NULL,
    movement_type TEXT NOT NULL DEFAULT 'stock',
    reason TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS stock_batches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    quantity INTEGER NOT NULL CHECK (quantity >= 0),
    expiry_date TEXT
);
CREATE TABLE IF NOT EXISTS movement_batches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    movement_id INTEGER NOT NULL REFERENCES stock_movements(id) ON DELETE CASCADE,
    batch_id INTEGER REFERENCES stock_batches(id) ON DELETE SET NULL,
    batch_label INTEGER NOT NULL,
    expiry_date TEXT,
    quantity INTEGER NOT NULL CHECK (quantity > 0)
);
CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


def connect(db_path):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def db(db_path):
    """Open a connection, commit on success (roll back on error), always close."""
    conn = connect(db_path)
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def init_db(db_path):
    with db(db_path) as conn:
        conn.executescript(SCHEMA)
        columns = {row['name'] for row in conn.execute('PRAGMA table_info(users)')}
        if 'created_at' not in columns:
            # SQLite cannot add a column with a nonconstant timestamp default.
            # Leave historical creation dates unknown rather than inventing them.
            conn.execute('ALTER TABLE users ADD COLUMN created_at TEXT')
        product_columns = {row['name'] for row in conn.execute('PRAGMA table_info(products)')}
        if 'expiry_date' not in product_columns:
            conn.execute('ALTER TABLE products ADD COLUMN expiry_date TEXT')
        if 'category' not in product_columns:
            conn.execute("ALTER TABLE products ADD COLUMN category TEXT NOT NULL DEFAULT 'Uncategorized'")
        movement_columns = {row['name'] for row in conn.execute('PRAGMA table_info(stock_movements)')}
        for column, default in (("movement_type", "stock"), ("reason", ""), ("notes", "")):
            if column not in movement_columns:
                conn.execute(f"ALTER TABLE stock_movements ADD COLUMN {column} TEXT NOT NULL DEFAULT '{default}'")
        # Preserve each existing product's quantity and expiry as its first batch.
        conn.execute("INSERT INTO stock_batches (product_id, quantity, expiry_date) "
                     "SELECT p.id, p.quantity, p.expiry_date FROM products p "
                     "WHERE NOT EXISTS (SELECT 1 FROM stock_batches b WHERE b.product_id = p.id)")
        for username, password, role in (
            ('admin', 'admin123', 'admin'), ('user', 'user123', 'user')
        ):
            if not conn.execute('SELECT 1 FROM users WHERE username = ?', (username,)).fetchone():
                conn.execute(
                    'INSERT INTO users (username, password_hash, role, created_at) '
                    'VALUES (?, ?, ?, CURRENT_TIMESTAMP) ON CONFLICT(username) DO NOTHING',
                    (username, generate_password_hash(password), role),
                )


def get_secret_key(db_path):
    """Flask session key, generated once and stored in the database."""
    with db(db_path) as conn:
        conn.execute("INSERT OR IGNORE INTO settings (key, value) VALUES ('secret_key', ?)",
                     (secrets.token_hex(32),))
        return conn.execute("SELECT value FROM settings WHERE key = 'secret_key'").fetchone()[0]


class InventoryError(Exception):
    """Raised for invalid inventory or user operations (shown to the user)."""


# ---------------------------------------------------------------- User

@dataclass
class User:
    id: int
    username: str
    password_hash: str
    role: str
    is_active: bool
    created_at: str | None = None

    @classmethod
    def from_row(cls, row):
        return cls(row["id"], row["username"], row["password_hash"],
                   row["role"], bool(row["is_active"]), row["created_at"])

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    def is_admin(self):
        return self.role == "admin"


class UserStore:
    """Loads and manages user accounts in SQLite."""

    def __init__(self, db_path):
        self.db_path = db_path

    def get_by_id(self, user_id):
        with db(self.db_path) as conn:
            row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return User.from_row(row) if row else None

    def get_by_username(self, username):
        with db(self.db_path) as conn:
            row = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        return User.from_row(row) if row else None

    def list_users(self):
        with db(self.db_path) as conn:
            rows = conn.execute("SELECT * FROM users ORDER BY username").fetchall()
        return [User.from_row(r) for r in rows]

    def create_user(self, username, password, role="user"):
        username = (username or "").strip()
        if not username:
            raise InventoryError("Username is required.")
        if len(password or "") < 8:
            raise InventoryError("Password must be at least 8 characters.")
        if role not in ROLES:
            raise InventoryError("Invalid role.")
        try:
            with db(self.db_path) as conn:
                conn.execute(
                    "INSERT INTO users (username, password_hash, role, is_active, created_at) "
                    "VALUES (?, ?, ?, 1, CURRENT_TIMESTAMP)",
                    (username, generate_password_hash(password), role),
                )
        except sqlite3.IntegrityError:
            raise InventoryError(f"Username '{username}' already exists.")

    def count_active_admins(self, conn):
        return conn.execute(
            "SELECT COUNT(*) FROM users WHERE role = 'admin' AND is_active = 1"
        ).fetchone()[0]

    def set_role(self, user_id, role):
        if role not in ROLES:
            raise InventoryError("Invalid role.")
        with db(self.db_path) as conn:
            user = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
            if not user:
                raise InventoryError("User not found.")
            if (user["role"] == "admin" and user["is_active"] and role != "admin"
                    and self.count_active_admins(conn) <= 1):
                raise InventoryError("At least one active Admin must remain.")
            conn.execute("UPDATE users SET role = ? WHERE id = ?", (role, user_id))

    def set_active(self, user_id, active):
        with db(self.db_path) as conn:
            user = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
            if not user:
                raise InventoryError("User not found.")
            if (not active and user["role"] == "admin" and user["is_active"]
                    and self.count_active_admins(conn) <= 1):
                raise InventoryError("At least one active Admin must remain.")
            conn.execute("UPDATE users SET is_active = ? WHERE id = ?", (int(active), user_id))


# ---------------------------------------------------------------- Product

@dataclass
class Product:
    id: int
    name: str
    quantity: int
    price: float
    min_stock: int
    expiry_date: str | None = None
    category: str = "Uncategorized"

    @classmethod
    def from_row(cls, row):
        return cls(row["id"], row["name"], row["quantity"], row["price"], row["min_stock"], row["expiry_date"], row["category"])

    def days_until_expiry(self, today=None):
        if not self.expiry_date:
            return None
        today = today or inventory_today()
        return (date.fromisoformat(self.expiry_date) - today).days

    def expiry_status(self, today=None):
        days = self.days_until_expiry(today)
        if days is None:
            return "Not set"
        if days < 0:
            return "Expired"
        if days == 0:
            return "Expires today"
        if days <= 30:
            return "Expiring soon"
        return "Valid"

    def stock_status(self):
        if self.quantity == 0:
            return "Out of Stock"
        if self.quantity <= self.min_stock:
            return "Low Stock"
        return "In Stock"

    def suggest_restock(self):
        """Simple formula (not AI): refill up to twice the minimum stock."""
        if self.min_stock > 0 and self.stock_status() != "In Stock":
            return max(0, 2 * self.min_stock - self.quantity)
        return 0

    @property
    def value(self):
        return self.quantity * self.price


@dataclass
class StockBatch:
    id: int
    product_id: int
    name: str
    quantity: int
    expiry_date: str | None

    def days_until_expiry(self, today=None):
        return Product.days_until_expiry(self, today)

    def expiry_status(self, today=None):
        return Product.expiry_status(self, today)


# ---------------------------------------------------------------- StockMovement

@dataclass
class StockMovement:
    """Represents one stock change (who, what, IN/OUT, how many, when)."""
    id: int
    product_id: int
    product_name: str
    user_id: int
    username: str
    action: str
    quantity: int
    timestamp: str
    movement_type: str = "stock"
    reason: str = ""
    notes: str = ""
    batch_details: str = ""


# ---------------------------------------------------------------- Inventory

def _parse_product_fields(name, quantity, price, min_stock):
    name = (name or "").strip()
    if not name:
        raise InventoryError("Product name is required.")
    try:
        quantity = int(quantity)
        min_stock = int(min_stock)
        price = round(float(price), 2)
    except (TypeError, ValueError):
        raise InventoryError("Quantity and minimum stock must be whole numbers; price must be a number.")
    if quantity < 0 or min_stock < 0 or price < 0:
        raise InventoryError("Quantity, price and minimum stock cannot be negative.")
    return name, quantity, price, min_stock


def inventory_today():
    """Use the workspace's India timezone consistently across hosts."""
    return datetime.now(timezone(timedelta(hours=5, minutes=30))).date()


def _parse_expiry_date(value):
    value = (value or "").strip()
    if not value:
        return None
    try:
        parsed = date.fromisoformat(value)
        if parsed.isoformat() != value:
            raise ValueError
    except ValueError:
        raise InventoryError("Expiry date must be a valid date in YYYY-MM-DD format.")
    return parsed.isoformat()


class Inventory:
    """Manages Product records and their StockMovement history."""

    def __init__(self, db_path):
        self.db_path = db_path

    def get_products(self):
        with db(self.db_path) as conn:
            rows = conn.execute("SELECT * FROM products ORDER BY name").fetchall()
        return [Product.from_row(r) for r in rows]

    def get_product(self, product_id):
        with db(self.db_path) as conn:
            row = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
        return Product.from_row(row) if row else None

    def add_product(self, name, quantity, price, min_stock, expiry_date=None, category="Uncategorized"):
        name, quantity, price, min_stock = _parse_product_fields(name, quantity, price, min_stock)
        expiry_date = _parse_expiry_date(expiry_date)
        category = (category or "").strip() or "Uncategorized"
        if len(category) > 60:
            raise InventoryError("Category must be 60 characters or fewer.")
        try:
            with db(self.db_path) as conn:
                cursor = conn.execute(
                    "INSERT INTO products (name, quantity, price, min_stock, expiry_date, category) VALUES (?, ?, ?, ?, ?, ?)",
                    (name, quantity, price, min_stock, expiry_date, category),
                )
                conn.execute("INSERT INTO stock_batches (product_id, quantity, expiry_date) VALUES (?, ?, ?)",
                             (cursor.lastrowid, quantity, expiry_date))
        except sqlite3.IntegrityError:
            raise InventoryError(f"A product named '{name}' already exists.")

    def update_product(self, product_id, name, quantity, price, min_stock, expiry_date=None, category="Uncategorized"):
        name, quantity, price, min_stock = _parse_product_fields(name, quantity, price, min_stock)
        expiry_date = _parse_expiry_date(expiry_date)
        category = (category or "").strip() or "Uncategorized"
        if len(category) > 60:
            raise InventoryError("Category must be 60 characters or fewer.")
        try:
            with db(self.db_path) as conn:
                conn.execute("BEGIN IMMEDIATE")
                current = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
                if not current:
                    raise InventoryError("Product not found.")
                active = conn.execute("SELECT * FROM stock_batches WHERE product_id = ? AND quantity > 0", (product_id,)).fetchall()
                if len(active) > 1 and (quantity != current["quantity"] or expiry_date != current["expiry_date"]):
                    raise InventoryError("This product has multiple batches. Use Stock In, Stock Out or an adjustment to change quantities and expiry dates.")
                if len(active) <= 1:
                    batch = active[0] if active else conn.execute("SELECT * FROM stock_batches WHERE product_id = ? ORDER BY id DESC LIMIT 1", (product_id,)).fetchone()
                    conn.execute("UPDATE stock_batches SET quantity = ?, expiry_date = ? WHERE id = ?", (quantity, expiry_date, batch["id"]))
                cur = conn.execute(
                    "UPDATE products SET name = ?, quantity = ?, price = ?, min_stock = ?, expiry_date = ?, category = ? WHERE id = ?",
                    (name, quantity, price, min_stock, expiry_date, category, product_id),
                )
        except sqlite3.IntegrityError:
            raise InventoryError(f"A product named '{name}' already exists.")
        if cur.rowcount == 0:
            raise InventoryError("Product not found.")

    def delete_product(self, product_id):
        with db(self.db_path) as conn:
            cur = conn.execute("DELETE FROM products WHERE id = ?", (product_id,))
        if cur.rowcount == 0:
            raise InventoryError("Product not found.")

    def adjust_stock(self, product_id, user_id, direction, amount, reason, notes="", *, batch_id=None, expiry_date=_EXPIRY_UNSET):
        if direction not in ("increase", "decrease"):
            raise InventoryError("Choose Increase or Decrease.")
        return self.change_stock(product_id, user_id, "IN" if direction == "increase" else "OUT",
                                 amount, movement_type="adjustment", reason=reason, notes=notes, batch_id=batch_id, expiry_date=expiry_date)

    def change_stock(self, product_id, user_id, action, amount, *, movement_type="stock", reason="", notes="", expiry_date=_EXPIRY_UNSET, batch_id=None):
        """Stock In / Stock Out. Updates quantity and logs a StockMovement
        in one transaction; nothing is saved if stock would go below zero."""
        if movement_type not in ("stock", "adjustment"):
            raise InventoryError("Invalid movement type.")
        reason = (reason or "").strip()
        notes = (notes or "").strip()
        if movement_type == "adjustment" and reason not in ADJUSTMENT_REASONS:
            raise InventoryError("Choose a reason for the adjustment.")
        if len(notes) > 500:
            raise InventoryError("Notes must be 500 characters or fewer.")
        if movement_type == "stock":
            reason, notes = "", ""
        action = (action or "").upper()
        if action not in ("IN", "OUT"):
            raise InventoryError("Action must be Stock In or Stock Out.")
        try:
            amount = int(amount)
        except (TypeError, ValueError):
            raise InventoryError("Amount must be a whole number.")
        if amount <= 0:
            raise InventoryError("Amount must be greater than zero.")

        with db(self.db_path) as conn:  # serialize batch selection and its updates
            conn.execute("BEGIN IMMEDIATE")
            product = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
            if not product:
                raise InventoryError("Product not found.")
            allocations = []
            selected_batch = None
            if batch_id not in (None, ""):
                try:
                    batch_id = int(batch_id)
                except (TypeError, ValueError):
                    raise InventoryError("Choose a valid batch.")
                selected_batch = conn.execute("SELECT * FROM stock_batches WHERE id = ? AND product_id = ?", (batch_id, product_id)).fetchone()
                if not selected_batch:
                    raise InventoryError("The selected batch does not belong to this product.")
            if action == "OUT":
                batches = [selected_batch] if selected_batch else conn.execute(
                    "SELECT * FROM stock_batches WHERE product_id = ? AND quantity > 0 "
                    "ORDER BY expiry_date IS NULL, expiry_date, id", (product_id,)).fetchall()
                available = sum(batch["quantity"] for batch in batches)
                if amount > available:
                    raise InventoryError(f"Not enough stock: only {available} units available in the selected stock.")
                remaining = amount
                for batch in batches:
                    used = min(remaining, batch["quantity"])
                    if used:
                        conn.execute("UPDATE stock_batches SET quantity = quantity - ? WHERE id = ? AND quantity >= ?", (used, batch["id"], used))
                        allocations.append((batch["id"], batch["expiry_date"], used))
                        remaining -= used
                    if not remaining:
                        break
            else:
                if selected_batch:
                    expiry = selected_batch["expiry_date"]
                    if expiry_date is not _EXPIRY_UNSET and _parse_expiry_date(expiry_date) != expiry:
                        raise InventoryError("Expiry date must match the selected batch.")
                    batch = selected_batch
                else:
                    if expiry_date is _EXPIRY_UNSET:
                        dated = conn.execute("SELECT 1 FROM stock_batches WHERE product_id = ? AND expiry_date IS NOT NULL LIMIT 1", (product_id,)).fetchone()
                        if dated:
                            raise InventoryError("Choose an expiry date or explicitly select No expiry for incoming stock.")
                        expiry = None
                    else:
                        expiry = _parse_expiry_date(expiry_date)
                    batch = conn.execute("SELECT * FROM stock_batches WHERE product_id = ? AND expiry_date IS ? ORDER BY (quantity > 0) DESC, id LIMIT 1", (product_id, expiry)).fetchone()
                if batch:
                    conn.execute("UPDATE stock_batches SET quantity = quantity + ? WHERE id = ?", (amount, batch["id"]))
                    incoming_id = batch["id"]
                else:
                    incoming_id = conn.execute("INSERT INTO stock_batches (product_id, quantity, expiry_date) VALUES (?, ?, ?)", (product_id, amount, expiry)).lastrowid
                allocations.append((incoming_id, expiry, amount))
            totals = conn.execute("SELECT SUM(quantity) AS quantity, MIN(CASE WHEN quantity > 0 THEN expiry_date END) AS expiry FROM stock_batches WHERE product_id = ?", (product_id,)).fetchone()
            conn.execute("UPDATE products SET quantity = ?, expiry_date = ? WHERE id = ?", (totals["quantity"], totals["expiry"], product_id))
            movement = conn.execute(
                "INSERT INTO stock_movements (product_id, product_name, user_id, action, quantity, timestamp, movement_type, reason, notes)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (product_id, product["name"], user_id, action, amount,
                 datetime.now().strftime("%Y-%m-%d %H:%M:%S"), movement_type, reason, notes),
            )
            conn.executemany("INSERT INTO movement_batches (movement_id, batch_id, batch_label, expiry_date, quantity) VALUES (?, ?, ?, ?, ?)",
                             [(movement.lastrowid, bid, bid, expiry, units) for bid, expiry, units in allocations])

    def get_batches(self, product_id=None, include_empty=False):
        where, params = [], []
        if product_id is not None:
            where.append("b.product_id = ?")
            params.append(product_id)
        if not include_empty:
            where.append("b.quantity > 0")
        clause = " WHERE " + " AND ".join(where) if where else ""
        with db(self.db_path) as conn:
            rows = conn.execute("SELECT b.*, p.name FROM stock_batches b JOIN products p ON p.id = b.product_id" + clause +
                                " ORDER BY b.expiry_date IS NULL, b.expiry_date, b.id", params).fetchall()
        return [StockBatch(r["id"], r["product_id"], r["name"], r["quantity"], r["expiry_date"]) for r in rows]

    def get_batches_by_product(self):
        grouped = {}
        for batch in self.get_batches():
            grouped.setdefault(batch.product_id, []).append(batch)
        return grouped

    def get_batch(self, batch_id):
        """Find a batch even when its remaining quantity is zero."""
        with db(self.db_path) as conn:
            row = conn.execute(
                "SELECT b.*, p.name FROM stock_batches b "
                "JOIN products p ON p.id = b.product_id WHERE b.id = ?",
                (batch_id,)).fetchone()
        if row is None:
            return None
        return StockBatch(row["id"], row["product_id"], row["name"],
                          row["quantity"], row["expiry_date"])

    def get_demand_forecasts(self, today=None):
        """Estimate seven-day outgoing units from the last 30 calendar days."""
        today = today or inventory_today()
        start = (today - timedelta(days=29)).isoformat()
        with db(self.db_path) as conn:
            rows = conn.execute(
                "SELECT product_id, SUM(quantity) AS units FROM stock_movements "
                "WHERE action = 'OUT' AND movement_type = 'stock' "
                "AND substr(timestamp, 1, 10) BETWEEN ? AND ? "
                "AND product_id IS NOT NULL GROUP BY product_id",
                (start, today.isoformat())).fetchall()
        observed = {row["product_id"]: row["units"] for row in rows}
        forecasts = []
        for product in self.get_products():
            units = observed.get(product.id, 0)
            daily_rate = units / 30
            expected_units = ceil(daily_rate * 7)
            forecasts.append({
                "product": product,
                "units_out_last_30_days": units,
                "average_units_out_per_day": daily_rate,
                "expected_units_out_next_7_days": expected_units,
                "units_to_order": max(0, expected_units + product.min_stock - product.quantity),
                "days_current_stock_lasts": int(product.quantity / daily_rate) if daily_rate else None,
            })
        return forecasts

    def _movements_from_rows(self, rows):
        if not rows:
            return []
        details = {}
        with db(self.db_path) as conn:
            ids = [row["id"] for row in rows]
            for start in range(0, len(ids), 500):
                chunk = ids[start:start + 500]
                placeholders = ",".join("?" for _ in chunk)
                allocations = conn.execute(
                    f"SELECT * FROM movement_batches WHERE movement_id IN ({placeholders}) ORDER BY id",
                    chunk).fetchall()
                for allocation in allocations:
                    details.setdefault(allocation["movement_id"], []).append(
                        f"Batch #{allocation['batch_label']}: {allocation['quantity']} units ({allocation['expiry_date'] or 'No expiry'})")
        return [StockMovement(r["id"], r["product_id"], r["product_name"], r["user_id"],
                              r["username"], r["action"], r["quantity"], r["timestamp"],
                              r["movement_type"], r["reason"], r["notes"], "; ".join(details.get(r["id"], [])))
                for r in rows]

    def get_dashboard_stats(self, products=None):
        products = self.get_products() if products is None else products
        return {
            "total_products": len(products),
            "total_units": sum(p.quantity for p in products),
            "low_stock": sum(1 for p in products if p.stock_status() == "Low Stock"),
            "out_of_stock": sum(1 for p in products if p.stock_status() == "Out of Stock"),
            "total_value": sum(p.value for p in products),
        }

    def get_expiry_alerts(self, products=None, today=None):
        today = today or inventory_today()
        allowed = {p.id for p in products} if products is not None else None
        return [batch for batch in self.get_batches()
                if (allowed is None or batch.product_id in allowed) and batch.expiry_date
                and batch.days_until_expiry(today) <= 30]

    def get_recent_history(self, limit=10):
        with db(self.db_path) as conn:
            rows = conn.execute(
                "SELECT m.*, u.username FROM stock_movements m"
                " JOIN users u ON u.id = m.user_id"
                " ORDER BY m.id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return self._movements_from_rows(rows)


    @staticmethod
    def _movement_where(start=None, end=None, movement_type=None):
        conditions, params = [], []
        if start:
            conditions.append("substr(m.timestamp, 1, 10) >= ?")
            params.append(start)
        if end:
            conditions.append("substr(m.timestamp, 1, 10) <= ?")
            params.append(end)
        if movement_type is not None:
            if movement_type not in ("stock", "adjustment"):
                raise ValueError("Unknown movement type")
            conditions.append("m.movement_type = ?")
            params.append(movement_type)
        where = " WHERE " + " AND ".join(conditions) if conditions else ""
        return where, params

    def count_movements(self, start=None, end=None, movement_type=None):
        where, params = self._movement_where(start, end, movement_type)
        with db(self.db_path) as conn:
            return conn.execute(
                "SELECT COUNT(*) FROM stock_movements m JOIN users u ON u.id = m.user_id" + where,
                params).fetchone()[0]

    def get_movements(self, start=None, end=None, *, movement_type=None, limit=None, offset=0):
        where, params = self._movement_where(start, end, movement_type)
        pagination = ""
        if limit is not None:
            if limit < 1 or offset < 0:
                raise ValueError("Invalid movement page")
            pagination = " LIMIT ? OFFSET ?"
            params += [limit, offset]
        with db(self.db_path) as conn:
            rows = conn.execute(
                "SELECT m.*, u.username FROM stock_movements m"
                " JOIN users u ON u.id = m.user_id" + where +
                " ORDER BY m.timestamp DESC, m.id DESC" + pagination, params
            ).fetchall()
        return self._movements_from_rows(rows)

    def get_chart_data(self, products=None, today=None):
        products = self.get_products() if products is None else products
        today = today or inventory_today()
        stats = self.get_dashboard_stats(products)
        categories = {}
        for product in products:
            categories[product.category] = categories.get(product.category, 0) + product.quantity
        current_month = today.year * 12 + today.month - 1
        months = [f"{index // 12:04d}-{index % 12 + 1:02d}"
                  for index in range(current_month - 11, current_month + 1)]
        monthly = {month: {"IN": 0, "OUT": 0} for month in months}
        with db(self.db_path) as conn:
            rows = conn.execute(
                "SELECT substr(timestamp, 1, 7) AS month, action, SUM(quantity) AS units"
                " FROM stock_movements WHERE movement_type = 'stock' AND substr(timestamp, 1, 7) >= ?"
                " AND substr(timestamp, 1, 7) <= ? GROUP BY month, action",
                (months[0], months[-1]),
            ).fetchall()
        for row in rows:
            if row["month"] in monthly:
                monthly[row["month"]][row["action"]] = row["units"]
        return {
            "status": [stats["total_products"] - stats["low_stock"] - stats["out_of_stock"],
                       stats["low_stock"], stats["out_of_stock"]],
            "products": [{"name": p.name, "value": p.value} for p in products],
            "categories": {"labels": sorted(categories),
                           "units": [categories[name] for name in sorted(categories)]},
            "monthly": {"labels": months, "incoming": [monthly[m]["IN"] for m in months],
                        "outgoing": [monthly[m]["OUT"] for m in months]},
        }
