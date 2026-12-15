"""Smart Inventory - Flask routes, login and role checks.

Run:  python app.py   then open http://127.0.0.1:5000
Every protected route checks the session (and the Admin role where needed)
on the server, so hidden buttons are not the only protection.
"""
import csv
import io
from datetime import date, timedelta

import os
import re
import secrets
from dataclasses import asdict
from functools import wraps

import qrcode
from flask import (Flask, abort, flash, g, jsonify, redirect, render_template, request,
                   session, url_for, Response)

from markupsafe import escape
from werkzeug.exceptions import BadRequest

from models import Inventory, InventoryError, UserStore, get_secret_key, init_db, inventory_today, ADJUSTMENT_REASONS

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DB = os.path.join(BASE_DIR, "inventory.db")
FRONTEND_DIST = os.path.join(BASE_DIR, "frontend", "dist")
LEGACY_TEMPLATES = os.path.join(BASE_DIR, "..", "tests", "legacy_templates")
LEGACY_STATIC = os.path.join(BASE_DIR, "..", "tests", "legacy_static")


ERROR_PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<title>Error {code} - Smart Inventory</title>
<link rel="stylesheet" href="/static/style.css"></head>
<body><main class="container"><section class="card login-card">
<h1>{code}</h1><p>{message}</p>
<a class="btn btn-primary" href="/">Back to dashboard</a>
</section></main></body></html>"""


def error_page(code, message):
    return ERROR_PAGE.format(code=code, message=escape(message)), code


def create_app(db_path=DEFAULT_DB, secret_key=None, *, legacy_ui=False):
    app = Flask(__name__,
                template_folder=LEGACY_TEMPLATES,
                static_folder=LEGACY_STATIC if legacy_ui else FRONTEND_DIST,
                static_url_path="/static" if legacy_ui else "")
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
                if request.path.startswith("/api/"):
                    return jsonify({"error": "Invalid or missing form token. Reload the page and try again."}), 400
                abort(400, "Invalid or missing form token. Reload the page and try again.")

    @app.before_request
    def use_react_ui():
        if legacy_ui:
            return None
        if request.endpoint == "reports_page" and request.args.get("export") == "csv":
            return None
        old_pages = {
            "login", "signup", "logout", "products_page", "product_batches_page",
            "batch_detail_page", "scan_batch_page", "lookup_batch", "forecast_page",
            "stock_alerts_page", "expiry_alerts_page", "activity_page", "stock_form_page",
            "adjustments_page", "product_form_page", "edit_product_page", "users_page",
            "charts_page", "reports_page", "add_product", "edit_product", "delete_product",
            "change_stock", "add_user", "change_role", "set_active",
        }
        if request.endpoint in old_pages:
            if request.method == "GET":
                return redirect("/")
            return jsonify({"error": "Use the React interface at /."}), 410
        return None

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

    # JSON endpoints for the React frontend. Keep authentication and CSRF
    # checks on the server, as with the existing HTML routes.
    @app.route("/api/session")
    def api_session():
        token = session.get("csrf_token")
        if not token:
            token = secrets.token_hex(16)
            session["csrf_token"] = token
        user = g.user
        return jsonify({
            "csrf_token": token,
            "user": {"id": user.id, "username": user.username, "role": user.role}
            if user else None,
        })

    @app.route("/api/login", methods=["POST"])
    def api_login():
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        user = users.get_by_username(username)
        if not user or not user.is_active or not user.check_password(password):
            return jsonify({"error": "Invalid username or password."}), 401
        csrf = session["csrf_token"]
        session.clear()
        session["user_id"] = user.id
        session["csrf_token"] = csrf
        return jsonify({"user": {"id": user.id, "username": user.username, "role": user.role},
                        "csrf_token": csrf})

    @app.route("/api/signup", methods=["POST"])
    def api_signup():
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        if password != request.form.get("confirm_password", ""):
            return jsonify({"error": "Passwords do not match."}), 400
        try:
            users.create_user(username, password, role="user")
        except InventoryError as error:
            return jsonify({"error": str(error)}), 400
        return jsonify({"message": "Account created. Please log in."}), 201

    @app.route("/api/logout", methods=["POST"])
    def api_logout():
        session.clear()
        token = secrets.token_hex(16)
        session["csrf_token"] = token
        return jsonify({"user": None, "csrf_token": token})

    @app.route("/api/products")
    def api_products():
        if g.user is None:
            return jsonify({"error": "Please log in first."}), 401
        return jsonify([{
            "id": p.id,
            "name": p.name,
            "quantity": p.quantity,
            "price": p.price,
            "min_stock": p.min_stock,
            "expiry_date": p.expiry_date,
            "category": p.category,
        } for p in inventory.get_products()])

    def api_auth(admin=False):
        if g.user is None:
            return jsonify({"error": "Please log in first."}), 401
        if admin and not g.user.is_admin():
            return jsonify({"error": "Admin access required."}), 403
        return None

    def api_product_data(product):
        return {**asdict(product), "stock_status": product.stock_status(),
                "value": product.value, "suggest_restock": product.suggest_restock()}

    def api_batch_data(batch):
        return {**asdict(batch), "expiry_status": batch.expiry_status(),
                "days_until_expiry": batch.days_until_expiry()}

    @app.route("/api/workspace")
    def api_workspace():
        denied = api_auth()
        if denied:
            return denied
        products = inventory.get_products()
        today = inventory_today()
        forecasts = inventory.get_demand_forecasts(today=today)
        data = {
            "today": today.isoformat(),
            "stats": inventory.get_dashboard_stats(products),
            "products": [api_product_data(p) for p in products],
            "batches": [api_batch_data(b) for b in inventory.get_batches()],
            "expiry_alerts": [api_batch_data(b) for b in inventory.get_expiry_alerts(products, today=today)],
            "forecast": [{**{key: value for key, value in row.items() if key != "product"},
                          "product": api_product_data(row["product"])} for row in forecasts],
            "charts": inventory.get_chart_data(products, today=today),
            "recent": [asdict(m) for m in inventory.get_recent_history()],
            "adjustment_reasons": ("Damaged", "Lost"),
        }
        if g.user.is_admin():
            data["users"] = [{"id": u.id, "username": u.username, "role": u.role,
                              "is_active": u.is_active, "created_at": u.created_at}
                             for u in users.list_users()]
        return jsonify(data)

    @app.route("/api/movements")
    def api_movements():
        denied = api_auth()
        if denied:
            return denied
        try:
            start, end = read_date_range()
            movement_type = request.args.get("type") or None
            if movement_type not in (None, "stock", "adjustment"):
                return jsonify({"error": "Unknown movement type."}), 400
            page = int(request.args.get("page", "1"))
            if page < 1:
                raise ValueError
        except ValueError:
            return jsonify({"error": "Invalid date, type, or page."}), 400
        total = inventory.count_movements(start, end, movement_type)
        page_count = max(1, (total + 49) // 50)
        page = min(page, page_count)
        rows = inventory.get_movements(start, end, movement_type=movement_type,
                                       limit=50, offset=(page - 1) * 50)
        return jsonify({"rows": [asdict(m) for m in rows], "page": page,
                        "page_count": page_count, "total": total})

    @app.route("/api/report")
    def api_report():
        denied = api_auth()
        if denied:
            return denied
        report = request.args.get("report", "stock")
        if report not in ("stock", "low-stock", "movement", "adjustment"):
            return jsonify({"error": "Unknown report type."}), 400
        export = request.args.get("export", "")
        if export not in ("", "pdf"):
            return jsonify({"error": "Unknown export format."}), 400
        try:
            start, end = read_date_range()
        except BadRequest as error:
            return jsonify({"error": error.description}), 400
        if report in ("movement", "adjustment"):
            headers = ["Date and time", "User", "Product", "Type", "Action", "Reason", "Notes", "Batch details", "Units"]
            rows = [[m.timestamp, m.username, m.product_name,
                     "Adjustment" if m.movement_type == "adjustment" else "Stock movement",
                     ("Increase" if m.action == "IN" else "Decrease") if m.movement_type == "adjustment" else m.action,
                     m.reason, m.notes, m.batch_details, m.quantity]
                    for m in inventory.get_movements(start, end,
                        movement_type="adjustment" if report == "adjustment" else None)]
        else:
            products = inventory.get_products()
            selected = products if report == "stock" else [p for p in products if p.stock_status() != "In Stock"]
            batches_by_product = inventory.get_batches_by_product()
            headers = ["Product", "Category", "Quantity", "Minimum stock", "Price (INR)", "Value (INR)", "Stock status", "Batches / expiry dates"]
            rows = [[p.name, p.category, p.quantity, p.min_stock, f"{p.price:.2f}", f"{p.value:.2f}",
                     p.stock_status(), "; ".join(f"Batch #{b.id}: {b.quantity} units ({b.expiry_date or 'No expiry'})"
                     for b in batches_by_product.get(p.id, [])) or "No stock"] for p in selected]
        if export == "pdf":
            from pdf_reports import build_report_pdf
            titles = {"stock": "Current stock report", "low-stock": "Low stock report",
                      "movement": "Movement report", "adjustment": "Adjustment report"}
            pdf = build_report_pdf(titles[report], headers, rows, start=start, end=end,
                                   generated=inventory_today().isoformat())
            return Response(pdf, mimetype="application/pdf", headers={
                "Content-Disposition": f'attachment; filename="{report}-report.pdf"',
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
            })
        return jsonify({"headers": headers, "rows": rows})

    @app.route("/api/batches/<int:batch_id>")
    def api_batch(batch_id):
        denied = api_auth()
        if denied:
            return denied
        batch = inventory.get_batch(batch_id)
        if not batch:
            return jsonify({"error": "Batch not found."}), 404
        return jsonify(api_batch_data(batch))

    @app.route("/api/products", methods=["POST"])
    def api_create_product():
        denied = api_auth(admin=True)
        if denied:
            return denied
        try:
            inventory.add_product(*product_form())
        except InventoryError as error:
            return jsonify({"error": str(error)}), 400
        return jsonify({"message": "Product added."}), 201

    @app.route("/api/products/<int:product_id>", methods=["POST"])
    def api_update_product(product_id):
        denied = api_auth(admin=True)
        if denied:
            return denied
        try:
            inventory.update_product(product_id, *product_form())
        except InventoryError as error:
            return jsonify({"error": str(error)}), 400
        return jsonify({"message": "Product updated."})

    @app.route("/api/products/<int:product_id>/delete", methods=["POST"])
    def api_delete_product(product_id):
        denied = api_auth(admin=True)
        if denied:
            return denied
        try:
            inventory.delete_product(product_id)
        except InventoryError as error:
            return jsonify({"error": str(error)}), 400
        return jsonify({"message": "Product deleted."})

    @app.route("/api/products/<int:product_id>/stock", methods=["POST"])
    def api_change_stock(product_id):
        denied = api_auth()
        if denied:
            return denied
        action = request.form.get("action", "").upper()
        try:
            inventory.change_stock(product_id, g.user.id, action, request.form.get("amount"),
                batch_id=request.form.get("batch_id"),
                **(incoming_expiry() if action == "IN" else {}))
        except InventoryError as error:
            return jsonify({"error": str(error)}), 400
        return jsonify({"message": "Stock movement recorded."})

    @app.route("/api/adjustments", methods=["POST"])
    def api_adjust_stock():
        denied = api_auth()
        if denied:
            return denied
        if request.form.get("direction") != "decrease":
            return jsonify({"error": "Stock adjustments can only decrease damaged or lost stock."}), 400
        reason = request.form.get("reason")
        if reason not in ("Damaged", "Lost"):
            return jsonify({"error": "Choose Damaged or Lost as the reason."}), 400
        try:
            product_id = int(request.form.get("product_id", ""))
            inventory.adjust_stock(product_id, g.user.id, "decrease", request.form.get("amount"),
                reason, "", batch_id=request.form.get("batch_id"))
        except (InventoryError, ValueError) as error:
            return jsonify({"error": str(error) if isinstance(error, InventoryError) else "Choose a product."}), 400
        return jsonify({"message": "Stock adjustment recorded."})

    @app.route("/api/users", methods=["POST"])
    def api_create_user():
        denied = api_auth(admin=True)
        if denied:
            return denied
        try:
            users.create_user(request.form.get("username"), request.form.get("password"),
                              request.form.get("role", "user"))
        except InventoryError as error:
            return jsonify({"error": str(error)}), 400
        return jsonify({"message": "User account created."}), 201

    @app.route("/api/users/<int:user_id>/role", methods=["POST"])
    def api_user_role(user_id):
        denied = api_auth(admin=True)
        if denied:
            return denied
        try:
            users.set_role(user_id, request.form.get("role"))
        except InventoryError as error:
            return jsonify({"error": str(error)}), 400
        return jsonify({"message": "Role updated."})

    @app.route("/api/users/<int:user_id>/active", methods=["POST"])
    def api_user_active(user_id):
        denied = api_auth(admin=True)
        if denied:
            return denied
        try:
            active = request.form.get("active") == "1"
            if not active and user_id == g.user.id:
                raise InventoryError("You cannot disable your own account.")
            users.set_active(user_id, active)
        except InventoryError as error:
            return jsonify({"error": str(error)}), 400
        return jsonify({"message": "Account updated."})

    # ------------------------------------------------------------ dashboard

    def render_workspace(template, title, description="", active_page=None, **context):
        products = inventory.get_products()
        today = inventory_today()
        return render_template(template, page_title=title, page_description=description,
                               active_page=active_page or request.endpoint,
                               stock_alert_count=sum(p.stock_status() != "In Stock" for p in products),
                               expiry_alert_count=len(inventory.get_expiry_alerts(products, today=today)),
                               **context)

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

    def movement_page_context(movement_type=None):
        start, end = read_date_range()
        raw_page = request.args.get("page", "1")
        if not raw_page.isascii() or not raw_page.isdecimal() or len(raw_page) > 9 or int(raw_page) < 1:
            abort(400, "Page must be a positive number.")
        total = inventory.count_movements(start, end, movement_type)
        page_count = max(1, (total + 49) // 50)
        page = min(int(raw_page), page_count)
        history = inventory.get_movements(start, end, movement_type=movement_type,
                                          limit=50, offset=(page - 1) * 50)
        return dict(history=history, start=start, end=end, page=page,
                    page_count=page_count, total=total,
                    first_row=(page - 1) * 50 + 1 if total else 0,
                    last_row=min(page * 50, total))

    @app.route("/")
    def dashboard():
        if not legacy_ui:
            if not os.path.isfile(os.path.join(FRONTEND_DIST, "index.html")):
                return error_page(503, "Build the React frontend first: npm.cmd run build in smart-inventory/frontend.")
            return app.send_static_file("index.html")
        if g.user is None:
            return redirect(url_for("login"))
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

    @app.route("/products/<int:product_id>/batches")
    @login_required
    def product_batches_page(product_id):
        product = inventory.get_product(product_id)
        if product is None:
            abort(404)
        return render_workspace("product_batches.html", f"{product.name} batches",
                                "View and export QR labels for batches with stock remaining.",
                                active_page="products_page", product=product,
                                batches=inventory.get_batches(product_id),
                                today=inventory_today())

    @app.route("/batches/<int:batch_id>")
    @login_required
    def batch_detail_page(batch_id):
        batch = inventory.get_batch(batch_id)
        if batch is None:
            abort(404)
        return render_workspace("batch_detail.html", f"Batch #{batch.id}",
                                "Current batch information and QR label.",
                                active_page="products_page", batch=batch, today=inventory_today())

    @app.route("/batches/<int:batch_id>/qr.png")
    @login_required
    def batch_qr_png(batch_id):
        if inventory.get_batch(batch_id) is None:
            abort(404)
        code = qrcode.QRCode(box_size=10, border=4)
        code.add_data(f"SI-BATCH-{batch_id}")
        code.make(fit=True)
        output = io.BytesIO()
        code.make_image(fill_color="black", back_color="white").save(output, format="PNG")
        response = Response(output.getvalue(), mimetype="image/png")
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        if request.args.get("download") == "1":
            response.headers["Content-Disposition"] = f'attachment; filename="batch-{batch_id}-qr.png"'
        return response

    @app.route("/batches/scan")
    @login_required
    def scan_batch_page():
        return render_workspace("scan_batch.html", "Scan a batch",
                                "Use your camera, upload a QR image, or enter a batch code.",
                                active_page="scan_batch_page")

    @app.route("/batches/lookup", methods=["POST"])
    @login_required
    def lookup_batch():
        value = request.form.get("code", "").strip()
        match = re.fullmatch(r"SI-BATCH-([1-9][0-9]{0,17})", value, re.IGNORECASE)
        if match is None:
            flash("Enter a valid batch code, such as SI-BATCH-6.", "error")
            return redirect(url_for("scan_batch_page"))
        batch_id = int(match.group(1))
        if inventory.get_batch(batch_id) is None:
            abort(404)
        return redirect(url_for("batch_detail_page", batch_id=batch_id))

    @app.route("/forecast")
    @login_required
    def forecast_page():
        today = inventory_today()
        return render_workspace("forecast.html", "Demand forecast",
                                "Estimate outgoing stock for the next seven days.",
                                forecasts=inventory.get_demand_forecasts(today=today),
                                start_date=today - timedelta(days=29), today=today)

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
        return render_workspace("activity.html", "Stock activity", "Browse recorded movements by date range.",
                                **movement_page_context())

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
                    selected_product=request.form.get("product_id", ""),
                    **movement_page_context("adjustment")), 400
            flash("Stock adjustment recorded.", "success")
            return redirect(url_for("activity_page"))
        return render_workspace("adjustments.html", "Stock adjustments",
            "Correct inventory for damaged, lost, or miscounted items.",
            products=inventory.get_products(), batches=inventory.get_batches(), reasons=ADJUSTMENT_REASONS,
            selected_product=request.args.get("product_id", ""),
            **movement_page_context("adjustment"))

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
        if report not in ("stock", "movement", "adjustment", "low-stock"):
            abort(400, "Unknown report type.")
        export = request.args.get("export", "")
        if export not in ("", "csv", "print"):
            abort(400, "Unknown export format.")
        start, end = read_date_range()
        products = inventory.get_products()
        stats = inventory.get_dashboard_stats(products)
        titles = {"stock": "Current stock report", "movement": "Movement report",
                  "adjustment": "Adjustment report", "low-stock": "Low stock report"}
        if report in ("movement", "adjustment"):
            headers = ["Date and time", "User", "Product", "Type", "Action", "Reason", "Notes", "Batch details", "Units"]
            rows = [[m.timestamp, m.username, m.product_name,
                     "Adjustment" if m.movement_type == "adjustment" else "Stock movement",
                     ("Increase" if m.action == "IN" else "Decrease") if m.movement_type == "adjustment" else m.action,
                     m.reason, m.notes, m.batch_details, m.quantity]
                    for m in inventory.get_movements(start, end,
                        movement_type="adjustment" if report == "adjustment" else None)]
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
