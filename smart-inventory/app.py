"""Smart Inventory - Flask routes, login and role checks.

Run:  python app.py   then open http://127.0.0.1:5000
Every protected route checks the session (and the Admin role where needed)
on the server, so hidden buttons are not the only protection.
"""
import csv
import io
from datetime import date

import os
import secrets
from functools import wraps

from flask import (Flask, abort, flash, g, redirect, render_template, request,
                   session, url_for, Response)

from markupsafe import escape

from models import Inventory, InventoryError, UserStore, get_secret_key, init_db, inventory_today, ADJUSTMENT_REASONS

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DB = os.path.join(BASE_DIR, "inventory.db")


ERROR_PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<title>Error {code} - Smart Inventory</title>
<link rel="stylesheet" href="/static/style.css"></head>
<body><main class="container"><section class="card login-card">
<h1>{code}</h1><p>{message}</p>
<a class="btn btn-primary" href="/">Back to dashboard</a>
</section></main></body></html>"""


def error_page(code, message):
    return ERROR_PAGE.format(code=code, message=escape(message)), code


def create_app(db_path=DEFAULT_DB, secret_key=None):
    app = Flask(__name__)
    init_db(db_path)
    # The session key is kept in inventory.db so logins survive a restart.
    app.config["SECRET_KEY"] = secret_key or os.environ.get("SECRET_KEY") or get_secret_key(db_path)
    app.config["DB_PATH"] = db_path

    users = UserStore(db_path)
    inventory = Inventory(db_path)

    # ------------------------------------------------------------ helpers

    @app.before_request
    def load_current_user():
        g.user = None
        user_id = session.get("user_id")
        if user_id is not None:
            user = users.get_by_id(user_id)
            if user and user.is_active:
                g.user = user
            else:
                session.clear()  # account deleted or disabled

    @app.before_request
    def check_csrf():
        """Reject POSTs that do not carry this session's form token."""
        if request.method == "POST":
            token = session.get("csrf_token")
            if not token or request.form.get("csrf_token") != token:
                abort(400, "Invalid or missing form token. Reload the page and try again.")

    @app.context_processor
    def inject_csrf_token():
        if "csrf_token" not in session:
            session["csrf_token"] = secrets.token_hex(16)
        return {"csrf_token": session["csrf_token"], "current_user": g.get("user")}

    def login_required(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if g.user is None:
                flash("Please log in first.", "error")
                return redirect(url_for("login"))
            return view(*args, **kwargs)
        return wrapped

    def admin_required(view):
        @wraps(view)
        @login_required
        def wrapped(*args, **kwargs):
            if not g.user.is_admin():
                abort(403)
            return view(*args, **kwargs)
        return wrapped

    def back_to_dashboard(anchor=""):
        endpoint = "users_page" if anchor == "#users" else "products_page"
        return redirect(url_for(endpoint))

    # ------------------------------------------------------------ login / logout

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if g.user:
            return redirect(url_for("dashboard"))
        if request.method == "POST":
            username = request.form.get("username", "").strip()
            password = request.form.get("password", "")
            user = users.get_by_username(username)
            if user and user.is_active and user.check_password(password):
                csrf = session.get("csrf_token")
                session.clear()  # fresh session after login
                session["user_id"] = user.id
                session["csrf_token"] = csrf or secrets.token_hex(16)
                return redirect(url_for("dashboard"))
            flash("Invalid username or password.", "error")
        return render_template("login.html")

    @app.route("/signup", methods=["GET", "POST"])
    def signup():
        if g.user:
            return redirect(url_for("dashboard"))
        username = ""
        if request.method == "POST":
            username = request.form.get("username", "").strip()
            password = request.form.get("password", "")
            confirmation = request.form.get("confirm_password", "")
            try:
                if not username or not password or not confirmation:
                    raise InventoryError("All fields are required.")
                if password != confirmation:
                    raise InventoryError("Passwords do not match.")
                # Public registration never accepts a role from the browser.
                users.create_user(username, password, role="user")
            except InventoryError as e:
                flash(str(e), "error")
            else:
                flash("Account created successfully. Please log in.", "success")
                return redirect(url_for("login"))
        return render_template("signup.html", username=username)

    @app.route("/logout", methods=["POST"])
    def logout():
        session.clear()
        flash("You have been logged out.", "success")
        return redirect(url_for("login"))

    # ------------------------------------------------------------ dashboard

    def render_workspace(template, title, description="", active_page=None, **context):
        return render_template(template, page_title=title, page_description=description,
                               active_page=active_page or request.endpoint, **context)

    def read_date_range():
        values = []
        for field in ("start", "end"):
            value = request.args.get(field, "").strip()
            if value:
                try:
                    if date.fromisoformat(value).isoformat() != value:
                        raise ValueError
                except ValueError:
                    abort(400, "Enter valid dates in YYYY-MM-DD format.")
            values.append(value)
        start, end = values
        if start and end and start > end:
            abort(400, "Start date must be on or before end date.")
        return start, end

    @app.route("/")
    @login_required
    def dashboard():
        products = inventory.get_products()
        return render_workspace("dashboard.html", "Inventory overview",
            "A clearer picture of your stock. A smoother day ahead.",
            stats=inventory.get_dashboard_stats(products),
            expiry_alerts=inventory.get_expiry_alerts(products))

    @app.route("/products")
    @login_required
    def products_page():
        return render_workspace("products.html", "Products", "Search your inventory and record stock in or out.",
                                products=inventory.get_products(), batches_by_product=inventory.get_batches_by_product(), today=inventory_today())

    @app.route("/stock-alerts")
    @login_required
    def stock_alerts_page():
        return render_workspace("stock_alerts.html", "Stock alerts", "Review low and out-of-stock products.",
            alerts=[p for p in inventory.get_products() if p.stock_status() != "In Stock"])

    @app.route("/expiry-alerts")
    @login_required
    def expiry_alerts_page():
        today = inventory_today()
        return render_workspace("expiry_alerts.html", "Expiry alerts", "Keep upcoming expiry dates in sight.",
                                expiry_alerts=inventory.get_expiry_alerts(today=today), today=today)

    @app.route("/activity")
    @login_required
    def activity_page():
        start, end = read_date_range()
        return render_workspace("activity.html", "Stock activity", "Browse recorded movements by date range.",
                                history=inventory.get_movements(start, end), start=start, end=end)

    def incoming_expiry():
        mode = request.form.get("expiry_mode", "")
        if mode == "none":
            return {"expiry_date": None}
        if mode == "dated":
            expiry = request.form.get("expiry_date", "").strip()
            if not expiry:
                raise InventoryError("Enter the expiry date for incoming stock.")
            return {"expiry_date": expiry}
        if mode:
            raise InventoryError("Choose an expiry date or No expiry.")
        return {}

    @app.route("/products/<int:product_id>/stock", methods=["GET"])
    @login_required
    def stock_form_page(product_id):
        product = inventory.get_product(product_id)
        if not product:
            abort(404)
        action = request.args.get("action", "IN").upper()
        if action not in ("IN", "OUT"):
            abort(400, "Choose Stock In or Stock Out.")
        return render_workspace("stock_form.html", "Stock In" if action == "IN" else "Stock Out",
            "Receive a dated batch or issue stock without changing other expiry dates.",
            active_page="products_page", product=product, action=action,
            batches=inventory.get_batches(product_id), today=inventory_today())

    @app.route("/adjustments", methods=["GET", "POST"])
    @login_required
    def adjustments_page():
        if request.method == "POST":
            try:
                try:
                    product_id = int(request.form.get("product_id", ""))
                except (ValueError, TypeError):
                    raise InventoryError("Choose a product.")
                inventory.adjust_stock(product_id, g.user.id, request.form.get("direction"),
                    request.form.get("amount"), request.form.get("reason"), request.form.get("notes", ""),
                    batch_id=request.form.get("batch_id"),
                    **(incoming_expiry() if request.form.get("direction") == "increase" else {}))
            except InventoryError as error:
                flash(str(error), "error")
                return render_workspace("adjustments.html", "Stock adjustments",
                    "Correct inventory for damaged, lost, or miscounted items.",
                    products=inventory.get_products(), batches=inventory.get_batches(), reasons=ADJUSTMENT_REASONS,
                    selected_product=request.form.get("product_id", "")), 400
            flash("Stock adjustment recorded.", "success")
            return redirect(url_for("activity_page"))
        return render_workspace("adjustments.html", "Stock adjustments",
            "Correct inventory for damaged, lost, or miscounted items.",
            products=inventory.get_products(), batches=inventory.get_batches(), reasons=ADJUSTMENT_REASONS,
            selected_product=request.args.get("product_id", ""))

    @app.route("/products/add", methods=["GET"])
    @admin_required
    def product_form_page():
        return render_workspace("product_form.html", "Add product", "Add a product to your inventory.",
                                product=None, categories=sorted({p.category for p in inventory.get_products()}))

    @app.route("/products/<int:product_id>/edit", methods=["GET"])
    @admin_required
    def edit_product_page(product_id):
        product = inventory.get_product(product_id)
        if product is None:
            abort(404)
        return render_workspace("product_form.html", "Edit product", "Update product details.",
            active_page="products_page", product=product, multi_batch=len(inventory.get_batches(product_id)) > 1,
            categories=sorted({p.category for p in inventory.get_products()}))

    @app.route("/users")
    @admin_required
    def users_page():
        return render_workspace("users.html", "Manage Users", "Manage accounts and permissions.", users=users.list_users())

    @app.route("/charts")
    @login_required
    def charts_page():
        products = inventory.get_products()
        return render_workspace("charts.html", "Charts", "Explore your inventory and recorded stock movements.",
            chart_data=inventory.get_chart_data(products), products=products,
            stats=inventory.get_dashboard_stats(products))

    @app.route("/reports")
    @login_required
    def reports_page():
        report = request.args.get("report", "stock")
        if report not in ("stock", "movement", "low-stock"):
            abort(400, "Unknown report type.")
        export = request.args.get("export", "")
        if export not in ("", "csv", "print"):
            abort(400, "Unknown export format.")
        start, end = read_date_range()
        products = inventory.get_products()
        stats = inventory.get_dashboard_stats(products)
        titles = {"stock": "Current stock report", "movement": "Movement report", "low-stock": "Low stock report"}
        if report == "movement":
            headers = ["Date and time", "User", "Product", "Type", "Action", "Reason", "Notes", "Batch details", "Units"]
            rows = [[m.timestamp, m.username, m.product_name,
                     "Adjustment" if m.movement_type == "adjustment" else "Stock movement",
                     ("Increase" if m.action == "IN" else "Decrease") if m.movement_type == "adjustment" else m.action,
                     m.reason, m.notes, m.batch_details, m.quantity]
                    for m in inventory.get_movements(start, end)]
        else:
            selected = products if report == "stock" else [p for p in products if p.stock_status() != "In Stock"]
            headers = ["Product", "Category", "Quantity", "Minimum stock", "Price (INR)", "Value (INR)", "Stock status", "Batches / expiry dates"]
            batches_by_product = inventory.get_batches_by_product()
            rows = [[p.name, p.category, p.quantity, p.min_stock, f"{p.price:.2f}", f"{p.value:.2f}",
                     p.stock_status(), "; ".join(f"Batch #{b.id}: {b.quantity} units ({b.expiry_date or 'No expiry'})" for b in batches_by_product.get(p.id, [])) or "No stock"] for p in selected]
        context = dict(report=report, report_title=titles[report], headers=headers, rows=rows,
                       start=start, end=end, stats=stats, generated=inventory_today())
        if export == "csv":
            output = io.StringIO(newline="")
            writer = csv.writer(output)
            writer.writerow(headers)
            # Keep user-controlled text from becoming spreadsheet formulas.
            def csv_cell(value):
                if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
                    return "'" + value
                return value
            writer.writerows([[csv_cell(cell) for cell in row] for row in rows])
            return Response(output.getvalue().encode("utf-8-sig"), content_type="text/csv; charset=utf-8",
                headers={"Content-Disposition": f'attachment; filename="{report}-report.csv"', "Cache-Control": "no-store"})
        if export == "print":
            return render_template("report_print.html", **context)
        return render_workspace("reports.html", "Reports", "Review your stock and export the report you need.", **context)

    # ------------------------------------------------------------ products (Admin only)

    def product_form():
        f = request.form
        return f.get("name"), f.get("quantity", 0), f.get("price", 0), f.get("min_stock", 0), f.get("expiry_date"), f.get("category", "Uncategorized")

    @app.route("/products/add", methods=["POST"])
    @admin_required
    def add_product():
        try:
            inventory.add_product(*product_form())
            flash("Product added.", "success")
        except InventoryError as e:
            flash(str(e), "error")
        return back_to_dashboard("#products")

    @app.route("/products/<int:product_id>/edit", methods=["POST"])
    @admin_required
    def edit_product(product_id):
        try:
            inventory.update_product(product_id, *product_form())
            flash("Product updated.", "success")
        except InventoryError as e:
            flash(str(e), "error")
        return back_to_dashboard("#products")

    @app.route("/products/<int:product_id>/delete", methods=["POST"])
    @admin_required
    def delete_product(product_id):
        try:
            inventory.delete_product(product_id)
            flash("Product deleted.", "success")
        except InventoryError as e:
            flash(str(e), "error")
        return back_to_dashboard("#products")

    # ------------------------------------------------------------ stock (both roles)

    @app.route("/products/<int:product_id>/stock", methods=["POST"])
    @login_required
    def change_stock(product_id):
        action = request.form.get("action")
        try:
            inventory.change_stock(product_id, g.user.id, action, request.form.get("amount"),
                batch_id=request.form.get("batch_id"),
                **(incoming_expiry() if (action or "").upper() == "IN" else {}))
            flash("Stock In recorded." if action == "IN" else "Stock Out recorded.", "success")
        except InventoryError as e:
            flash(str(e), "error")
        return back_to_dashboard("#products")

    # ------------------------------------------------------------ users (Admin only)

    @app.route("/users/add", methods=["POST"])
    @admin_required
    def add_user():
        try:
            users.create_user(request.form.get("username"), request.form.get("password"),
                              request.form.get("role", "user"))
            flash("User account created.", "success")
        except InventoryError as e:
            flash(str(e), "error")
        return back_to_dashboard("#users")

    @app.route("/users/<int:user_id>/role", methods=["POST"])
    @admin_required
    def change_role(user_id):
        try:
            users.set_role(user_id, request.form.get("role"))
            flash("Role updated.", "success")
        except InventoryError as e:
            flash(str(e), "error")
        return back_to_dashboard("#users")

    @app.route("/users/<int:user_id>/active", methods=["POST"])
    @admin_required
    def set_active(user_id):
        active = request.form.get("active") == "1"
        try:
            if not active and user_id == g.user.id:
                raise InventoryError("You cannot disable your own account.")
            users.set_active(user_id, active)
            flash("Account enabled." if active else "Account disabled.", "success")
        except InventoryError as e:
            flash(str(e), "error")
        return back_to_dashboard("#users")

    # ------------------------------------------------------------ errors

    @app.errorhandler(403)
    def forbidden(_e):
        return error_page(403, "Forbidden: only an Admin can do that.")

    @app.errorhandler(404)
    def not_found(_e):
        return error_page(404, "Page not found.")

    @app.errorhandler(400)
    def bad_request(e):
        return error_page(400, e.description)

    return app


if __name__ == "__main__":
    create_app().run(debug=True)
