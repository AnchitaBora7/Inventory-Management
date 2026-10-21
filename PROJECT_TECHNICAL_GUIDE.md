# Smart Inventory: Technical Guide

This guide explains the current system architecture, functions, files, and packages. For setup and everyday use, see [README.md](README.md).

Descriptions are based on the application source and tests. Existing diagram artifacts are listed as documentation files, not used as the source of truth for current behavior.

## 1. System architecture

This is a server-rendered Flask monolith: one Python application handles login, inventory operations, page rendering, and exports. SQLite stores data in a local file. There is no separate frontend server, background worker, or standalone API service.

```text
User / Admin
    |
    | Opens pages and submits HTML forms
    v
Web browser
    HTML + CSS + JavaScript + SVG illustrations
    Chart.js draws charts; browser print dialog saves PDF
    |
    | HTTP GET: read pages and reports
    | HTTP POST: submit changes with a CSRF token
    v
app.py: Flask routes and request handling
    Authentication, permissions, form parsing, flash messages, exports
    |                                  |
    | Calls domain methods             | Renders with Jinja2
    v                                  v
models.py                         templates/*.html
    UserStore, Inventory,              |
    data classes and SQL               | Completed HTML response
    |                                  v
    v                              Web browser
inventory.db: SQLite
    Accounts, products, batches, movements, allocations, settings
```

| Layer | Components | Responsibility |
| --- | --- | --- |
| Presentation | Templates and static assets | Pages, forms, navigation, styling, local filtering, and charts. |
| Request handling | `app.py` | Read requests, check access, call model methods, return HTML/redirects/downloads. |
| Domain and data access | `models.py` | Represent records, enforce inventory rules, and execute SQL. These responsibilities share one module. |
| Persistence | SQLite through `sqlite3` | Store accounts, quantities, expiry dates, history, and settings. |
| Verification | Test files | Exercise routes and business rules using temporary databases. |

The separation resembles MVC: route functions act as controllers, templates provide views, and model classes represent/manage data. There is no custom controller class or ORM.

    In your Smart Inventory Management System, an HTML form is used to collect information from users, while a CSRF token helps protect that information from unauthorized requests.
    HTML Form	                        CSRF Token
Collects user input	                    Helps secure submitted requests
Written in HTML	                        Generated and validated by the backend
Contains input fields and buttons	    Usually stored in a hidden field
Sends data to Flask	                    Helps verify request legitimacy

### Startup

1. Running `python app.py` calls `create_app()` and starts the development server.
2. `init_db()` creates missing tables and migrates old schemas.
3. Products without batch records receive initial batches preserving saved quantities/dates.
4. Missing demo accounts are seeded without resetting existing accounts.
5. The session secret comes from the supplied argument, `SECRET_KEY` environment variable, or persistent database setting, in that order.
6. `UserStore` and `Inventory` are constructed and request hooks/routes are registered.

Tests call `create_app()` with a temporary database instead of starting an HTTP server.

### Request lifecycle

1. `load_current_user()` loads the active session account into request-local `g.user`.
2. `check_csrf()` validates tokens on POST requests.
3. Protected routes run `login_required` or `admin_required` checks.
4. The route reads form/query values and calls the model.
5. The model queries or changes SQLite.
6. Flask renders a template, returns an export, or redirects with a flash message.

Flask's default session is a signed browser cookie. Signing detects tampering; it does not encrypt cookie contents. The signing secret is persistent in `settings` unless overridden.

## 2. What every project file does

Paths are relative to the project root. Generated virtual-environment and bytecode files are grouped instead of documenting third-party internals individually.

### Root and backend

| File/folder | Purpose |
| --- | --- |
| `README.md` | Main setup and feature guide. |
| `PROJECT_TECHNICAL_GUIDE.md` | This architecture, function, file, and dependency reference. |
| `smart_inventory_project.md` | Original project plan. Some original permissions differ from current behavior; the code/current README take precedence. |
| `smart-inventory/README.md` | Shorter app-folder setup and feature guide. |
| `smart-inventory/app.py` | Application factory, authentication, page/action routes, reports, exports, and error handling. |
| `smart-inventory/models.py` | Schema/migrations, transactions, data classes, account management, inventory/batch rules, alerts, history, and chart aggregation. |
| `smart-inventory/setup_admin.py` | Legacy interactive setup helper. Calls initialization first, so it normally reports that a seeded Admin already exists. Not required for startup. |
| `smart-inventory/requirements.txt` | Direct Python dependency declaration: `Flask>=3.0`. |
| `smart-inventory/inventory.db` | Persistent SQLite data, not executable code. Its location is resolved relative to `app.py`. |
| `venv/` | Local Python interpreter environment, installed dependencies, and tooling. Not an application module. |
| `__pycache__/` folders | Generated Python bytecode caches, not manually maintained source. |
| `diagrams se project.mdj` | Supporting diagram-project artifact; not loaded at runtime. Contents not reviewed for this guide. |
| `diagrams.docx` | Supporting Word artifact named for diagrams; not loaded at runtime. Contents not reviewed. |
| `Sample SRS document.docx` | Supporting requirements-document artifact; not loaded at runtime. Contents not reviewed. |

`smart-inventory/` is an application directory, not a Python package defined by `__init__.py`. Running the app makes sibling modules such as `models` importable.

### Templates

Files under `smart-inventory/templates/` mix HTML with server-side Jinja expressions. Flask fills values and URLs before the browser receives the HTML.

| File | Purpose |
| --- | --- |
| `base.html` | Shared authenticated layout: sidebar, active link, account information, logout, messages, and content/script blocks. |
| `login.html` | Login form and signup link; demo credentials are not displayed. |
| `signup.html` | Public User registration and password confirmation. |
| `dashboard.html` | Overview greeting, illustration, summary cards, and workspace links. |
| `stats.html` | Reusable partial showing total products/units/value and low/out-of-stock counts. |
| `products.html` | Product search/filter, remaining batches, expiry statuses, stock links, Add product, and Admin actions. |
| `product_form.html` | Shared Add/Edit form. Combined quantity/date are read-only for multiple remaining batches, also enforced by the backend. |
| `stock_form.html` | Dedicated incoming/outgoing stock form with receipt expiry or batch allocation controls. |
| `batch_table.html` | Reusable remaining-batch quantity/date/status table. |
| `stock_alerts.html` | Low/out-of-stock products and restock suggestions. |
| `expiry_alerts.html` | Expired/soon-expiring batches, their quantities, and time remaining/overdue. |
| `activity.html` | Complete movement history, inclusive date filters, adjustment/batch details, and export link. |
| `adjustments.html` | Increase/decrease form with product, quantity, reason, notes, batch, and incoming-expiry controls. |
| `users.html` | Admin account list and account creation/role/status forms. |
| `charts.html` | Four chart canvases, JSON data, and readable fallback data tables. |
| `reports.html` | Report selection/date filters, result table, CSV download, and print link. |
| `report_print.html` | Printable report without sidebar; browser printing supports Save as PDF. |

### Static assets

Files under `smart-inventory/static/` are served to the browser.

| File | Purpose |
| --- | --- |
| `style.css` | Colors, typography, navigation, cards, tables, forms, responsive layout, batches, and print styles. Later matching rules can override earlier ones. |
| `script.js` | Local product search/status filtering and delete confirmation. |
| `charts.js` | Builds stock-health, top-product-value, category-stock, and monthly in/out charts from server-prepared JSON. Supports reduced motion and unavailable-library fallback. |
| `stock-form.js` | Enables/requires incoming date controls only when applicable; existing adjustment batches supply their own expiry. |
| `report-print.js` | Connects the print button to `window.print()`. |
| `warehouse.svg` | Flat vector warehouse illustration on authentication and Overview pages. |

### Tests

| File | Coverage |
| --- | --- |
| `smart-inventory/test_auth.py` | Login/signup, roles, account management, persistence, and user-schema migration. |
| `smart-inventory/test_expiry.py` | Date validation, optional/cleared dates, expiry boundaries, legacy migration, and expiry page access. |
| `smart-inventory/test_reports.py` | Separate pages, category migration, date filters, CSV/print output, spreadsheet safety, and chart totals. |
| `smart-inventory/test_adjustments.py` | Adjustment validation, audit records, stock checks, rollback, permissions, exports, and movement-schema migration. |
| `smart-inventory/test_batches.py` | Date isolation, batch selection/allocation, edit protection, User product creation, migration, rollback, and concurrent stock-out requests. |
| `tests/test_app.py` | General authentication, permissions, product/stock operations, statistics, account rules, and restart persistence. |

Tests use isolated temporary databases. Their helper/test functions are indexed at the end of this guide.

### Supporting diagrams

These files are documentation artifacts, not runtime modules. Their contents were not used to infer the current architecture.

| PlantUML source | PNG export |
| --- | --- |
| `diagram-sources/use-case.puml` | `smart-inventory/diagrams/use-case.png` |
| `diagram-sources/class.puml` | `smart-inventory/diagrams/class.png` |
| `diagram-sources/sequence-login.puml` | `smart-inventory/diagrams/sequence-login.png` |
| `diagram-sources/sequence-add-product.puml` | `smart-inventory/diagrams/sequence-add-product.png` |
| `diagram-sources/sequence-stock-out.puml` | `smart-inventory/diagrams/sequence-stock-out.png` |
| `diagram-sources/sequence-dashboard.puml` | `smart-inventory/diagrams/sequence-dashboard.png` |

## 3. Functions in app.py

Most helpers/routes are nested inside `create_app()` and share its `users` and `inventory` objects. They are functions, not methods of a custom controller class.

### Startup and helpers

| Function | Purpose |
| --- | --- |
| `error_page(code, message)` | Builds an HTML error response, escapes the message, and returns the supplied HTTP status. |
| `create_app(db_path, secret_key)` | Initializes storage, configures Flask, constructs stores, registers hooks/routes, and returns the app. |
| `load_current_user()` | Loads the session user before a request; clears sessions for missing/disabled accounts. |
| `check_csrf()` | Rejects a POST with a missing/incorrect form token using HTTP 400. |
| `inject_csrf_token()` | Creates a session token if absent and exposes `csrf_token`/`current_user` to templates. |
| `login_required(view)` | Decorator requiring an active authenticated user. |
| `login_required.wrapped()` | Inner wrapper that checks login then calls the protected view, or redirects to login. |
| `admin_required(view)` | Decorator combining login protection and the Admin-role check. |
| `admin_required.wrapped()` | Inner wrapper rejecting authenticated non-Admins with HTTP 403. |
| `back_to_dashboard(anchor)` | Legacy name: now redirects to Products, or Manage Users for `#users`, rather than Overview. |
| `render_workspace(...)` | Renders a workspace template with title, description, and active navigation item. |
| `read_date_range()` | Reads optional start/end query parameters, validates ISO dates and order, and returns both bounds. |
| `incoming_expiry()` | Converts the receipt expiry choice into a date, explicit `None`, or an omitted expiry argument; rejects invalid choices/missing required dates. |
| `product_form()` | Reads product name, quantity, price, minimum, expiry, and category from a form. Model functions perform validation. |

### Page routes and actions

Signed in means an active User or Admin. Login/signup redirect already-authenticated accounts to Overview.

| Function | Method and route | Access / behavior |
| --- | --- | --- |
| `login()` | GET/POST `/login` | Public. Shows login or verifies the active account's password and starts a fresh authenticated session. |
| `signup()` | GET/POST `/signup` | Public. Validates fields/password confirmation and creates only a User. |
| `logout()` | POST `/logout` | Clears the session and redirects to login; POST CSRF validation applies. |
| `dashboard()` | GET `/` | Signed in. Loads summary cards and expiry-alert count. |
| `products_page()` | GET `/products` | Signed in. Loads products, remaining batches, and today's date. |
| `stock_alerts_page()` | GET `/stock-alerts` | Signed in. Loads low-stock and out-of-stock products. |
| `expiry_alerts_page()` | GET `/expiry-alerts` | Signed in. Loads expired/soon-expiring nonempty batches. |
| `activity_page()` | GET `/activity` | Signed in. Loads complete history with optional inclusive date bounds. |
| `stock_form_page(product_id)` | GET `/products/<product_id>/stock` | Signed in. Opens Stock In/Out according to the `action` query parameter. |
| `adjustments_page()` | GET/POST `/adjustments` | Signed in. Shows/records an adjustment. Errors re-render with HTTP 400; success redirects to activity. |
| `product_form_page()` | GET `/products/add` | Signed in. Shows Add product and category suggestions. |
| `edit_product_page(product_id)` | GET `/products/<product_id>/edit` | Admin. Loads product and multi-batch edit restrictions; missing product returns 404. |
| `users_page()` | GET `/users` | Admin. Loads account management. |
| `charts_page()` | GET `/charts` | Signed in. Prepares chart datasets and current statistics. |
| `reports_page()` | GET `/reports` | Signed in. Builds stock/movement/low-stock reports and returns HTML, CSV, or print view. |
| `add_product()` | POST `/products/add` | Signed in. Creates product/initial batch, flashes result, redirects to Products. |
| `edit_product(product_id)` | POST `/products/<product_id>/edit` | Admin. Updates validated details without collapsing multiple batches. |
| `delete_product(product_id)` | POST `/products/<product_id>/delete` | Admin. Deletes product/batches while retaining history snapshots. |
| `change_stock(product_id)` | POST `/products/<product_id>/stock` | Signed in. Passes action, amount, optional batch, and receipt expiry to Inventory. |
| `add_user()` | POST `/users/add` | Admin. Creates an account with a valid selected role. |
| `change_role(user_id)` | POST `/users/<user_id>/role` | Admin. Changes role while preserving an active Admin. |
| `set_active(user_id)` | POST `/users/<user_id>/active` | Admin. Enables/disables accounts; rejects self-disable and protects the last active Admin. |

`reports_page()` accepts `report=stock`, `movement`, or `low-stock`; optional `start`/`end`; and `export=csv` or `print`. Its nested `csv_cell(value)` prefixes dangerous spreadsheet text so it is not interpreted as a formula. CSV output uses UTF-8 with a byte-order mark for spreadsheet compatibility. PDF saving happens in the browser, not a Python PDF generator.

| Error handler | Purpose |
| --- | --- |
| `forbidden(_e)` | Returns the Admin-only access error for HTTP 403. |
| `not_found(_e)` | Returns the missing-page/resource response for HTTP 404. |
| `bad_request(e)` | Returns the request-error description for HTTP 400. |

## 4. Functions and classes in models.py

### Shared functions and constants

| Function/constant | Purpose |
| --- | --- |
| `SCHEMA` | SQL table definitions and constraints. |
| `ROLES` | Valid roles: admin and user. |
| `ADJUSTMENT_REASONS` | Allowed reasons used by both model validation and the form. |
| `_EXPIRY_UNSET` | Internal sentinel distinguishing an omitted expiry argument from explicit no-expiry (`None`). |
| `connect(db_path)` | Opens SQLite with foreign keys enabled and column-name row access. |
| `db(db_path)` | Context manager committing successful writes, rolling back failures, and closing connections. |
| `init_db(db_path)` | Creates/migrates tables, backfills initial batches, and seeds missing demo accounts. |
| `get_secret_key(db_path)` | Creates/retrieves the persistent random session-signing secret. |
| `_parse_product_fields(...)` | Requires/trims name, converts quantity/minimum to integers, rounds price, and rejects negative values. |
| `inventory_today()` | Returns today's date in India time using UTC+05:30. |
| `_parse_expiry_date(value)` | Converts blank to None; otherwise requires a real date in exact YYYY-MM-DD form. |
| `InventoryError` | Exception for user-facing validation errors that routes catch and display. |

### User and UserStore

`User` contains ID, username, password hash, role, enabled status, and optional creation timestamp. Admin is a role on User, not a separate class.

| Method | Purpose |
| --- | --- |
| `User.from_row(row)` | Builds a User from a database row, converting account status to Boolean. |
| `User.check_password(password)` | Checks the submitted password against the stored Werkzeug hash. |
| `User.is_admin()` | Tests whether role is admin. |
| `UserStore.__init__(db_path)` | Stores the database location for account operations. |
| `UserStore.get_by_id(user_id)` | Returns the matching User or None. |
| `UserStore.get_by_username(username)` | Looks up an account by username. |
| `UserStore.list_users()` | Returns all accounts ordered by username. |
| `UserStore.create_user(username, password, role)` | Validates name, minimum password length and role; hashes password; inserts account; rejects duplicate usernames. |
| `UserStore.count_active_admins(conn)` | Counts enabled Admins using the supplied connection. |
| `UserStore.set_role(user_id, role)` | Changes a valid account's role while protecting the final active Admin. |
| `UserStore.set_active(user_id, active)` | Changes enabled status while protecting the final active Admin. The route separately rejects self-disable. |

### Product, StockBatch, and StockMovement

`Product` contains ID, name, aggregate quantity, price, minimum stock, summary expiry, and category.

| Method/property | Purpose |
| --- | --- |
| `Product.from_row(row)` | Converts a database product row into an object. |
| `Product.days_until_expiry(today)` | Date difference in days, or None when no expiry exists; defaults to India today. |
| `Product.expiry_status(today)` | Returns Not set, Expired, Expires today, Expiring soon (within 30 days), or Valid. |
| `Product.stock_status()` | Zero quantity is Out of Stock; positive quantity at/below minimum is Low Stock; otherwise In Stock. |
| `Product.suggest_restock()` | For affected products with positive minimum: max(0, 2 * min_stock - quantity); otherwise zero. |
| `Product.value` | Computed quantity * price property, accessed without parentheses. |
| `StockBatch.days_until_expiry(today)` | Reuses the product date calculation for this batch's own expiry. |
| `StockBatch.expiry_status(today)` | Reuses the product expiry-status calculation for this batch. |

After stock transactions, the product's summary date is the earliest dated expiry among its nonempty batches, or None if none exists. It is not the source of all batch dates; Products and expiry alerts read batches directly.

`StockBatch` holds batch ID, product ID, joined product name, remaining quantity, and expiry. Its IDs increase across all products; equal-date receipts normally reuse a matching batch. Empty batch rows remain stored but are normally hidden.

`StockMovement` holds movement ID, product reference/saved name, user reference/joined username, IN/OUT action, positive units, timestamp, movement type, reason, notes, and formatted batch details. It has no custom business methods. `username` comes from a join; `batch_details` is assembled from allocation records.

User, Product, StockBatch, and StockMovement are dataclasses: Python generates routine initialization/representation methods for them.

### Inventory methods

| Method | Purpose |
| --- | --- |
| `Inventory.__init__(db_path)` | Stores the database path. |
| `Inventory.get_products()` | Loads all products sorted by name. |
| `Inventory.get_product(product_id)` | Loads one product, or None. |
| `Inventory.add_product(...)` | Validates fields/category/expiry and inserts product plus initial batch in one transaction. |
| `Inventory.update_product(...)` | Updates details and the single remaining batch's quantity/date; blocks aggregate quantity/date changes when multiple nonempty batches exist. |
| `Inventory.delete_product(product_id)` | Deletes product and batches while preserving saved movement/allocation details. |
| `Inventory.adjust_stock(...)` | Validates increase/decrease, translates to IN/OUT, delegates to change_stock with adjustment metadata. |
| `Inventory.change_stock(...)` | Validates action/amount/metadata/expiry/batch, changes batch quantities, recalculates product totals, and records movement plus allocations together. |
| `Inventory.get_batches(product_id, include_empty)` | Loads batches joined to names; optionally filters a product/includes empty batches. Default order is dated expiry first, then undated. |
| `Inventory.get_batches_by_product()` | Groups remaining batches by product ID for templates and reports. |
| `Inventory._movements_from_rows(rows)` | Converts rows to movements and adds formatted saved batch/date/quantity details. |
| `Inventory.get_dashboard_stats(products)` | Computes total products, units, low/out-of-stock counts, and value; can reuse a loaded product list. |
| `Inventory.get_expiry_alerts(products, today)` | Loads nonempty dated batches expired or expiring within 30 days; optionally restricts to supplied products. |
| `Inventory.get_recent_history(limit)` | Returns latest movements by ID, default ten. Activity/report pages instead use complete filtered history. |
| `Inventory.get_movements(start, end)` | Returns all matching joined movements, ordered by timestamp/ID descending, with optional inclusive date bounds. |
| `Inventory.get_chart_data(products, today)` | Builds status counts, product values, category quantities, and twelve months of ordinary IN/OUT units with zero-filled gaps. |

## 5. Database and important workflows

| Table | Data and relationships |
| --- | --- |
| `users` | Unique username, password hash, role, enabled status, creation timestamp. |
| `products` | Unique case-insensitive name, aggregate quantity, price, minimum, summary expiry, category. |
| `stock_batches` | Product reference, nonnegative remaining quantity, optional expiry; product deletion cascades to batches. |
| `stock_movements` | Saved product name, optional live product reference, user, IN/OUT, positive units, timestamp, type, reason, notes. Product deletion sets the live product reference to NULL. |
| `movement_batches` | Movement reference, optional live batch reference, saved batch ID/date, allocated units. Batch deletion clears the live reference but preserves the snapshot. |
| `settings` | Key/value settings, including persistent session signing secret. |

A product's quantity should equal the sum of its batch quantities. Stock methods maintain this invariant and update the summary expiry.

### Stock In

1. Browser submits quantity and a date or explicit no-expiry choice.
2. Route parses expiry and calls Inventory.change_stock.
3. Model verifies product, expiry, and any selected batch.
4. Matching product/date stock is increased, or a new batch is created for a different date.
5. Product totals and movement/allocation records are updated and committed.

An omitted date is rejected for a product with dated batch history rather than silently inheriting an old expiry. A selected existing batch supplies its date; an explicit conflicting date is rejected.

### Stock Out and adjustments

A selected batch must belong to the product. Otherwise automatic allocation uses earliest dated expiry first, batch ID as tie-breaker, then undated stock. Excess quantities are rejected. An adjustment uses the same transaction logic but records a required reason and optional notes as a separate movement type.

Expiry alerts are informational: the implementation does not automatically block issuing expired units. Specific batches can be selected, and adjustments can remove unusable stock.

Stock changes start with `BEGIN IMMEDIATE` so concurrent writers cannot independently consume the same units. Batch updates, aggregate totals, movements, and allocations commit together or roll back together. Product editing also uses an immediate transaction for its batch checks/updates. Form values are passed as SQL parameters.

### Reports and charts

Reports use database records and Python-prepared rows. CSV uses csv.writer; print uses Jinja and the browser dialog. No Python PDF-generation package is used.

Charts use get_chart_data, Jinja's tojson filter, and Chart.js. Monthly data includes the current calendar month and prior eleven; it excludes adjustments, opening quantities, and direct product edits. Current stock/value/category totals reflect adjustments.

### Migration and time handling

Startup adds missing columns/tables and converts existing product quantities/dates to initial batches. Historical allocation details are not invented.

Expiry/current-date calculations use India time. Movement timestamps currently use datetime.now in the server's local timezone and are stored as text. Movement filters compare their saved YYYY-MM-DD portion inclusively; they do not convert historical timestamps between timezones.

## 6. JavaScript functions and browser behavior

| File / function | Purpose |
| --- | --- |
| `script.js`: DOMContentLoaded callback | Locates search/filter controls and registers handlers when the DOM is ready. |
| `script.js`: applyFilters() | Matches product name and status, hides nonmatching rows, updates the no-results message. Runs locally on rendered rows. |
| `script.js`: delete submit callback | Asks for confirmation and cancels deletion if declined. |
| `stock-form.js`: immediate function | Locates expiry controls, optional adjustment direction, and batch selector. |
| `stock-form.js`: update() | Disables new-expiry controls for decreases/selected batches; requires a date only for dated incoming units. |
| `charts.js`: immediate function | Reads JSON, checks library/canvas availability, and creates up to four charts. |
| `charts.js`: tooltip callbacks | Format stock counts, percentages, and INR values. |
| `charts.js`: tick callbacks | Format compact currency and shorten long product labels without changing stored names. |
| `charts.js`: sort/map callbacks | Rank the top eight product values and prepare chart labels/series. |
| `report-print.js`: click callback | Opens the browser print/Save as PDF dialog with window.print(). |

These scripts use browser APIs without a frontend build step. Inventory forms submit to Flask; there is no fetch-based inventory API. Browser validation is supplemented by server checks.

## 7. What each package or module does

### External Python packages

Only Flask is declared directly in requirements.txt. The others below are installed as Flask dependencies.

| Package | Role |
| --- | --- |
| Flask | Application object, routes, request/response objects, sessions, hooks, messages, template integration, and test client. |
| Werkzeug | Flask HTTP/WSGI utilities and development-server support. Directly used for password hashing/checking. |
| Jinja2 | Template inheritance, includes, loops, conditions, values, and filters through Flask. |
| MarkupSafe | Escaped/safe HTML strings; app.py directly imports escape for error messages. |
| itsdangerous | Signing support behind Flask's default session cookies. |
| click | Flask command-line tooling dependency; no custom project Click commands. |
| blinker | Flask signal infrastructure dependency; no custom project signal handlers. |

pip is package-installation tooling. venv isolates installed dependencies. SQLAlchemy is not used: database access uses handwritten SQL and Python sqlite3. Packages inside venv are third-party/environment files, not inventory modules to edit.

### Browser library and APIs

| Component | Role |
| --- | --- |
| Chart.js 4.4.8 | Chart rendering; loaded from the pinned jsDelivr CDN URL in charts.html, not installed with pip. |
| Intl.NumberFormat | INR and compact numeric formatting. |
| window.matchMedia | Detects reduced-motion preferences for chart animations. |
| window.print | Opens printing and browser Save as PDF. |
| HTML date/number inputs | Browser input controls; submitted values are also validated on the server. |
| SVG | Vector illustration format; no Python image package is needed for warehouse.svg. |

If Chart.js cannot load, canvases are hidden and an explanatory message is shown; HTML chart-data tables remain available.

### Python standard library

These ship with Python rather than being separately declared application dependencies.

| Module/object | Use |
| --- | --- |
| sqlite3 | Connections, rows, SQL, transactions, and integrity errors. |
| contextlib.contextmanager | Defines the shared db() transaction context manager. |
| dataclasses.dataclass | Generates routine initialization/representation methods for data records. |
| datetime.date / datetime.datetime | Date validation/differences, current dates, and movement timestamps. |
| datetime.timedelta / datetime.timezone | Fixed India UTC+05:30 offset. |
| secrets | Random CSRF tokens and session-signing key. |
| os | File paths and environment-variable configuration. |
| functools.wraps | Preserves view metadata through permission decorators. |
| csv | CSV export and export verification in tests. |
| io.StringIO | In-memory CSV generation/parsing. |
| getpass | Hidden interactive password input in legacy setup. |
| sys | Legacy setup exit status and test import-path/bytecode settings. |
| unittest / unittest.mock | Test discovery, assertions, and controlled dates. |
| tempfile | Temporary isolated test database directories. |
| contextlib.closing | Closes manually opened database connections in migration tests. |
| re | Extracts tokens/chart payloads in tests. |
| json | Decodes chart payloads in tests. |
| concurrent.futures.ThreadPoolExecutor | Runs simultaneous stock operations in the concurrency test. |
| threading.Barrier | Synchronizes the competing test requests. |

### Legacy setup function

`setup_admin.py: main()` initializes storage, then checks for an Admin. Because initialization seeds an Admin, the helper normally exits with an account-already-exists message. Its remaining interactive branch reads a username and hidden password confirmation, validates them through UserStore.create_user, and exits with an error status on failure.

## 8. Where to change a feature

| Change | Primary location |
| --- | --- |
| Sidebar labels/links | templates/base.html and page routes in app.py. |
| Product fields | models.py schema/migrations/parser/Inventory methods, app.py product_form, product_form.html. |
| Batch allocation order | Inventory.change_stock; update form explanations and tests too. |
| Adjustment reasons | ADJUSTMENT_REASONS in models.py, passed to the form by its route. |
| Expiry alert window | Product.expiry_status and Inventory.get_expiry_alerts, plus template descriptions and tests. |
| Chart aggregation | Inventory.get_chart_data. |
| Chart presentation | charts.js, charts.html, style.css. |
| Report columns/CSV | app.py reports_page; the same rows/headers drive print output. |
| Print/PDF layout | report_print.html, print CSS, report-print.js. |
| Authentication/roles | Request hooks/decorators/routes in app.py and account methods in models.py. |

## 9. Running verification

From the project root:

```powershell
python -m unittest discover -s smart-inventory -p "test_*.py"
python -m unittest discover -s tests -p "test_*.py"
```

Tests initialize temporary databases rather than depending on production data. They call model functions directly or submit requests through Flask's test client.

## 10. Test function index

The index below lists current test functions and helpers. Test names describe the scenario they check. The class names keep similarly named helpers unambiguous.

### `smart-inventory/test_adjustments.py`

| Function | Scenario or helper |
| --- | --- |
| `AdjustmentTests.setUp()` | Creates the isolated app, database, client, and starting data. |
| `AdjustmentTests.post()` | Submits a form with a valid CSRF token. |
| `AdjustmentTests.adjust()` | Makes a model-level adjustment with overridable defaults. |
| `AdjustmentTests.test_increase_decrease_and_audit()` | Increase decrease and audit. |
| `AdjustmentTests.test_invalid_input_and_insufficient_stock_save_nothing()` | Invalid input and insufficient stock save nothing. |
| `AdjustmentTests.test_history_failure_rolls_back_quantity()` | History failure rolls back quantity. |
| `AdjustmentTests.test_forms_permissions_validation_and_reports()` | Forms permissions validation and reports. |
| `AdjustmentTests.test_ordinary_movements_and_monthly_chart_remain_distinct()` | Ordinary movements and monthly chart remain distinct. |
| `AdjustmentTests.test_migration_keeps_old_history()` | Migration keeps old history. |

### `smart-inventory/test_auth.py`

| Function | Scenario or helper |
| --- | --- |
| `AuthenticationTests.setUp()` | Creates the isolated app, database, client, and starting data. |
| `AuthenticationTests.post()` | Submits a form with a valid CSRF token. |
| `AuthenticationTests.login()` | Authenticates the test client. |
| `AuthenticationTests.test_demo_accounts_login_and_logout()` | Demo accounts login and logout. |
| `AuthenticationTests.test_signup_validation_and_fixed_role()` | Signup validation and fixed role. |
| `AuthenticationTests.test_user_cannot_call_any_admin_mutation()` | User cannot call any admin mutation. |
| `AuthenticationTests.test_inventory_and_admin_management_still_work()` | Inventory and admin management still work. |
| `AuthenticationTests.test_restart_preserves_accounts_passwords_and_roles()` | Restart preserves accounts passwords and roles. |
| `AuthenticationTests.test_existing_schema_migration_preserves_old_accounts()` | Existing schema migration preserves old accounts. |

### `smart-inventory/test_batches.py`

| Function | Scenario or helper |
| --- | --- |
| `BatchTests.setUp()` | Creates the isolated app, database, client, and starting data. |
| `BatchTests.post()` | Submits a form with a valid CSRF token. |
| `BatchTests.login()` | Authenticates the test client. |
| `BatchTests.receive()` | Receives a controlled quantity and expiry for batch checks. |
| `BatchTests.test_receipts_keep_dates_separate_and_alert_actual_batch_units()` | Receipts keep dates separate and alert actual batch units. |
| `BatchTests.test_stock_out_consumes_earliest_expiry_then_undated()` | Stock out consumes earliest expiry then undated. |
| `BatchTests.test_selected_batch_adjustments_and_rollback()` | Selected batch adjustments and rollback. |
| `BatchTests.test_multiple_batches_cannot_be_collapsed_by_product_edit()` | Multiple batches cannot be collapsed by product edit. |
| `BatchTests.test_signed_in_user_can_add_and_receive_dated_stock()` | Signed in user can add and receive dated stock. |
| `BatchTests.test_foreign_batch_is_rejected_and_deleted_product_keeps_audit()` | Foreign batch is rejected and deleted product keeps audit. |
| `BatchTests.test_migration_preserves_existing_quantity_date_and_is_idempotent()` | Migration preserves existing quantity date and is idempotent. |
| `BatchTests.test_audit_failure_rolls_back_batch_and_product_totals()` | Audit failure rolls back batch and product totals. |
| `BatchTests.test_concurrent_stock_out_cannot_overdraw_batches()` | Concurrent stock out cannot overdraw batches. |

### `smart-inventory/test_expiry.py`

| Function | Scenario or helper |
| --- | --- |
| `ExpiryTests.setUp()` | Creates the isolated app, database, client, and starting data. |
| `ExpiryTests.post()` | Submits a form with a valid CSRF token. |
| `ExpiryTests.test_alert_boundaries_and_empty_stock()` | Alert boundaries and empty stock. |
| `ExpiryTests.test_validation_and_optional_dates()` | Validation and optional dates. |
| `ExpiryTests.test_old_database_migration_preserves_data()` | Old database migration preserves data. |
| `ExpiryTests.test_forms_alert_rendering_and_permissions()` | Forms alert rendering and permissions. |

### `smart-inventory/test_reports.py`

| Function | Scenario or helper |
| --- | --- |
| `ReportsTests.setUp()` | Creates the isolated app, database, client, and starting data. |
| `ReportsTests.post()` | Submits a form with a valid CSRF token. |
| `ReportsTests.login()` | Authenticates the test client. |
| `ReportsTests.add()` | Creates and returns a product for a test. |
| `ReportsTests.move()` | Records a movement and sets its timestamp for date/month checks. |
| `ReportsTests.test_separate_pages_and_permissions()` | Separate pages and permissions. |
| `ReportsTests.test_product_pages_save_categories_and_expiry()` | Product pages save categories and expiry. |
| `ReportsTests.test_inclusive_movement_range_exports_and_deleted_products()` | Inclusive movement range exports and deleted products. |
| `ReportsTests.test_invalid_report_filters()` | Invalid report filters. |
| `ReportsTests.test_current_low_stock_csv_and_formula_safety()` | Current low stock csv and formula safety. |
| `ReportsTests.test_chart_aggregation_uses_all_history_and_zero_fills_months()` | Chart aggregation uses all history and zero fills months. |
| `ReportsTests.test_category_migration_preserves_existing_products()` | Category migration preserves existing products. |

### `tests/test_app.py`

| Function | Scenario or helper |
| --- | --- |
| `SmartInventoryTests.setUp()` | Creates the isolated app, database, client, and starting data. |
| `SmartInventoryTests.tearDown()` | Cleans up the temporary directory. |
| `SmartInventoryTests.token()` | Retrieves the rendered form token. |
| `SmartInventoryTests.post()` | Submits a form with a valid CSRF token. |
| `SmartInventoryTests.login()` | Authenticates the test client. |
| `SmartInventoryTests.add()` | Creates and returns a product for a test. |
| `SmartInventoryTests.test_valid_login_and_logout()` | Valid login and logout. |
| `SmartInventoryTests.test_invalid_login()` | Invalid login. |
| `SmartInventoryTests.test_passwords_are_hashed()` | Passwords are hashed. |
| `SmartInventoryTests.test_disabled_user_cannot_log_in()` | Disabled user cannot log in. |
| `SmartInventoryTests.test_post_without_csrf_token_rejected()` | Post without csrf token rejected. |
| `SmartInventoryTests.test_user_cannot_manage_products_or_accounts()` | User cannot manage products or accounts. |
| `SmartInventoryTests.test_logged_out_requests_redirect_to_login()` | Logged out requests redirect to login. |
| `SmartInventoryTests.test_admin_can_add_edit_delete_product()` | Admin can add edit delete product. |
| `SmartInventoryTests.test_invalid_product_rejected()` | Invalid product rejected. |
| `SmartInventoryTests.test_stock_in_and_out_record_history()` | Stock in and out record history. |
| `SmartInventoryTests.test_insufficient_stock_saves_nothing()` | Insufficient stock saves nothing. |
| `SmartInventoryTests.test_zero_or_negative_amount_rejected()` | Zero or negative amount rejected. |
| `SmartInventoryTests.test_history_shows_latest_10()` | History shows latest 10. |
| `SmartInventoryTests.test_history_kept_after_product_deleted()` | History kept after product deleted. |
| `SmartInventoryTests.test_stock_status_and_suggestion()` | Stock status and suggestion. |
| `SmartInventoryTests.test_dashboard_stats()` | Dashboard stats. |
| `SmartInventoryTests.test_admin_creates_user_and_changes_role()` | Admin creates user and changes role. |
| `SmartInventoryTests.test_last_active_admin_is_protected()` | Last active admin is protected. |
| `SmartInventoryTests.test_disabled_user_session_ends()` | Disabled user session ends. |
| `SmartInventoryTests.test_data_persists_after_restart()` | Data persists after restart. |

app.py handles the website’s requests. It:
- Shows pages such as Products, Charts, and Reports.
- Handles login, logout, and signup.
- Checks whether the user has permission to perform an action.
- Reads submitted forms and calls functions in models.py.
- Returns a page, redirect, message, or CSV download.
models.py handles inventory rules and database operations. It:
- Defines data classes such as User, Product, StockBatch, and StockMovement.
- Creates and updates database tables.
- Adds, updates, and retrieves records.
- Checks available stock and manages expiry batches.
- Saves stock changes and their history together.
- Calculates alerts, totals, and chart data.
For example, when you submit Stock Out:
1. app.py checks your login and reads the product and quantity.
2. models.py checks availability, deducts units from the correct batches, and saves the movement.
3. app.py sends you back to Products with a success or error message.


12:19 AM
**Flask** is the Python web framework that connects your browser to your project’s Python code. It receives requests, runs the appropriate function, and sends back a page or response.

**Routing** decides which function runs for a particular URL and request method. In your `app.py`:

```python
@app.route("/products")
@login_required
def products_page():
    ...
```

When you open `/products`, Flask runs `products_page()`. A GET request displays information; a POST request submits an action, such as adding stock.

**Templates** are HTML files with placeholders, loops, and conditions. Flask fills them with your actual data before sending the page to the browser. For example, in `products.html`:

```html
{% for p in products %}
  <p>{{ p.name }} — {{ p.quantity }} units</p>
{% endfor %}
```

If the database contains Apples with quantity 10, the browser displays:

```text
Apples — 10 units
```

In your project, the flow is:

```text
Browser opens /products
        ↓
Flask finds the matching route in app.py
        ↓
The route gets inventory data through models.py
        ↓
Flask fills products.html with that data
        ↓
The browser displays the completed page
```