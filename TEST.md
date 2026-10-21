# Smart Inventory: Teacher Questions and Viva Preparation

This file contains likely questions, short model answers, and demonstration tasks based on the current project. These are preparation examples, not a prediction of exactly what your teacher will ask.

Use [README.md](README.md) for usage and [PROJECT_TECHNICAL_GUIDE.md](PROJECT_TECHNICAL_GUIDE.md) for detailed functions and file explanations. Explain answers in your own words and demonstrate them in the running application.

## 1. Project introduction

### Q1. What is your project about?

It is a web-based inventory management system for tracking products, quantities, expiry batches, stock movements, and adjustments. It also provides alerts, charts, reports, and role-based account access.

### Q2. What problem does it solve?

It gives users one place to check available stock, identify low or expiring stock, and record inventory changes. Batch tracking prevents a new delivery's expiry date from replacing the date of older units.

### Q3. Who uses the system?

There are two roles: User and Admin. Both can receive/issue stock, make adjustments, and view reports. Admins additionally add/edit/delete products and manage accounts.

### Q4. Why is it called Smart Inventory? Does it use AI?

It calculates stock status, expiry alerts, restock suggestions, and chart totals automatically. The current system uses rules and calculations, not an AI or machine-learning model.

### Q5. What are the main modules?

Authentication and account management; product management; stock/batch operations; adjustments and activity history; alerts; and dashboard, charts, reports, and exports.

### Q6. Give a short explanation of the whole system.

An Admin logs in and adds product records. A signed-in User or Admin selects an existing product and records stock operations. Incoming quantities are grouped by expiry date. Outgoing quantities are checked against availability and allocated to batches. Changes are recorded in history, while dashboards and reports summarize the current inventory.

## 2. Technology and architecture

### Q7. What technologies did you use?

Python and Flask for the backend, SQLite for storage, Jinja templates with HTML/CSS/JavaScript for pages, and Chart.js for charts. Werkzeug handles password hashing.

### Q8. Why did you choose Flask?

Flask provides routing, request handling, sessions, and template integration without requiring a large framework structure. That makes the application's request flow practical to understand and demonstrate.

### Q9. Why SQLite?

SQLite stores the database in one file and does not require a separate database server. It suits a small demonstration application. Higher write concurrency or a larger deployment could justify evaluating a server database such as PostgreSQL.

### Q10. What type of architecture is this?

It is a server-rendered monolithic application. One Flask app handles pages and operations. The browser displays rendered HTML and runs small scripts; SQLite stores the records.

### Q11. Is the project MVC?

It has an MVC-like separation: routes in app.py act as controllers, templates are views, and models.py represents/manages data. It is not a strict MVC framework: business rules and database access share models.py, and there is no separate controller class.

### Q12. What happens when someone opens the Products page?

The browser sends GET /products. Flask loads the current user and checks login. The route gets products and remaining batches from Inventory, then renders products.html inside the shared base layout.

### Q13. What is create_app()?

It is the application factory. It configures Flask, initializes/migrates the database, creates Inventory and UserStore, registers routes and hooks, and returns the app. Tests can use it with a temporary database.

### Q14. What is the difference between app.py and models.py?

app.py handles HTTP requests, permissions, form parsing, pages, and exports. models.py contains the data classes, validation rules, batch operations, transactions, and SQL.

### Q15. What is Jinja, and why use base.html?

Jinja is the server-side template engine that inserts values and evaluates loops/conditions. base.html provides a shared sidebar, header, messages, and layout so pages do not repeat that markup.

### Q16. What are GET and POST used for?

GET reads pages and reports. POST submits changes such as adding stock, creating products, adjusting quantities, or changing accounts. POST forms include CSRF tokens.

### Q17. Does the frontend call a REST API?

Not in the current implementation. Inventory forms submit to Flask routes, which generally return HTML or redirects. Search/filter operations run on already-rendered product rows in the browser.

## 3. Database design

### Q18. What tables are in the database?

users, products, stock_batches, stock_movements, movement_batches, and settings.

### Q19. What is the difference between a product, a batch, and a movement?

A product describes an item such as Apples. A batch groups its remaining units under an expiry date. A movement records an event that increased or decreased stock. One movement can affect multiple batches.

### Q20. What are primary and foreign keys in this project?

A primary key identifies a record, such as a batch ID. Foreign keys connect records, such as stock_batches.product_id referencing products.id and stock_movements.user_id referencing users.id.

### Q21. Why do you need movement_batches?

A single stock-out can consume units from several batches. This table records how many units came from each batch, with saved batch labels and dates, so that the movement can be explained later.

### Q22. Why store a saved product name in history?

A product can be renamed or deleted. The saved name preserves what the movement referred to at the time it was recorded.

### Q23. What happens when a product is deleted?

Its current batches are deleted. Historical movements retain the saved product name, while their live product reference becomes NULL. Saved batch allocation details remain even when their live batch references are cleared.

### Q24. Why store total quantity on products if batches already store quantities?

The product row provides a convenient aggregate for tables and statistics. This is redundant data, so stock operations must maintain the invariant that product quantity equals the sum of its batch quantities.

### Q25. How do you keep those quantities consistent?

Batch changes, aggregate product updates, movement creation, and batch allocations occur in one transaction. Product editing also updates the corresponding single batch, or rejects aggregate changes when multiple batches remain.

### Q26. What is a database migration?

A migration changes the schema while preserving existing data. init_db() adds missing columns/tables and converts old product quantities and expiry dates into initial batch records.

### Q27. Are duplicate product names allowed?

No. The product name has a unique constraint using case-insensitive comparison. A name such as Apples conflicts with apples. Usernames also have a unique constraint, but they do not have the same explicit case-insensitive collation.

## 4. Batches and expiry dates

### Q28. Why not keep just one expiry date per product?

Different deliveries of the same product can expire on different dates. A single date would hide that difference or incorrectly label all units. Separate batch quantities preserve the dates independently.

### Q29. Are batch numbers random?

No. SQLite assigns increasing IDs when batch records are created, across all products. They identify records rather than quantities or expiry order. IDs can have gaps.

### Q30. Can batch numbers reach 100 or more?

Yes. New batch records continue receiving IDs. There is no small application-level limit such as 100. Batch #100 does not mean 100 units.

### Q31. What happens when a delivery has the same product and expiry date?

The system adds its units to a matching batch rather than creating a new date group. In this implementation a batch is an expiry group, not a separate supplier lot or receipt document.

### Q32. What happens when its expiry date is different?

It creates a separate batch. For example, 5 Apples expiring on 20 October and 10 expiring on 10 November remain separate, while total Apples stock becomes 15.

### Q33. What if the expiry date is unknown?

The user can explicitly choose No expiry / date unknown. Those units are kept separate from dated stock. For a product with dated batch history, an omitted expiry choice is rejected instead of inheriting an old date silently.

### Q34. How many batches does Products display?

Every batch with units remaining, without a fixed display limit. A zero-quantity batch is hidden from this list, but its history remains saved.

### Q35. When does an expiry alert appear?

A nonempty dated batch appears if it expired before today, expires today, or expires within the next 30 days. Its alert shows that batch's remaining quantity, not all units of the product.

### Q36. Which batch is used for stock-out?

Automatic allocation uses the earliest dated expiry first, with batch ID breaking ties, then undated stock. The user may select a particular batch instead. This is expiry-based allocation, not simply choosing the lowest batch ID.

### Q37. Is that FIFO or FEFO?

The automatic policy is first-expiring-first-out, or FEFO, for dated stock. FIFO would prioritize arrival order. Here expiry date comes before batch ID in sorting.

### Q38. Can someone overwrite multiple batch dates by editing a product?

The form makes combined quantity/date read-only when multiple nonempty batches exist. The backend also rejects changes to those aggregate values, so changing HTML in the browser cannot bypass the rule.

### Q39. Does the system stop users issuing expired units?

No. Expiry alerts are informational in the current version. Automatic allocation can include expired stock. Users can select another batch or remove unusable units through an adjustment. Automatically blocking expired issues would be a future business-rule change.

## 5. Stock operations and adjustments

### Q40. How do you prevent negative stock?

The model validates a positive whole-number amount and checks the available quantity in the selected batch or automatically allocated stock. It rejects requests exceeding availability without saving stock or movement changes.

### Q41. What is the difference between stock-out and an adjustment?

Stock-out records an ordinary issue of inventory. An adjustment corrects quantities for damage, loss, found stock, or counting errors, and records a required reason plus optional notes. Both use shared transaction logic but have different movement types.

### Q42. If the system shows 50 items but only 47 usable items remain, what do you enter?

Record a decrease of 3, not a quantity of 47. Choose the appropriate reason and affected batch. The adjustment quantity is the change, not the final count.

### Q43. What information is saved for an adjustment?

The user, timestamp, product name, direction, changed quantity, reason, optional notes, and batch allocations. These appear in activity and movement exports.

### Q44. What is a transaction and rollback?

A transaction groups related writes into one operation. If a movement or allocation insert fails, rollback undoes the batch and aggregate changes too. The system should not reduce stock without recording the corresponding successful operation.

### Q45. What if two users remove stock at the same time?

The stock transaction starts with BEGIN IMMEDIATE, serializing writers before batch allocation. If only 5 units exist and both request 4, one can succeed and the other must be rejected after checking the remaining quantity.

### Q46. What is Stock activity, and what does it not record?

It shows ordinary stock-in/out operations and adjustments with audit details and date filters. Opening quantities and direct product edits are not stock movements in this version. Older movements without batch allocation data show those details as not recorded.

## 6. Authentication and security

### Q47. What is authentication versus authorization?

Authentication checks who the user is, using login credentials. Authorization checks what that authenticated user may do, such as whether they can delete products or manage accounts.

### Q48. How are passwords stored?

As hashes produced by Werkzeug, not plaintext passwords. Login uses check_password_hash to verify the entered password against the stored hash rather than decrypting it.

### Q49. What is a session? Is it encrypted?

The default Flask session is a signed browser cookie containing values such as user_id and the CSRF token. The signature detects tampering. Signing is not encryption, so sensitive secrets such as plaintext passwords should not be put into the cookie.

### Q50. What is the purpose of SECRET_KEY?

It signs session data. The app uses an explicitly supplied secret, the SECRET_KEY environment variable, or a persistent database secret, in that order. Persisting the secret avoids invalidating sessions just because the app restarts.

### Q51. What is CSRF, and what does the project do about it?

Cross-site request forgery attempts to make a user's browser submit an unwanted authenticated action. The app includes a random token in forms and compares it with the session token on POST requests, rejecting missing or incorrect tokens.

### Q52. Why are hidden Admin buttons not enough?

A user could manually send a request without using the buttons. The backend therefore checks login and role before protected operations. Adding, editing, deletion, and user management require Admin access. A User receives HTTP 403 when directly requesting or submitting /products/add, even if they manually construct the request.

### Q53. Can public signup create an Admin?

No. The signup route explicitly supplies role=user instead of accepting a role from the browser. An Admin can create or promote accounts through protected account-management routes.

### Q54. What happens when an account is disabled? Can the last Admin disappear?

A disabled account cannot log in, and an existing session is cleared when the account is checked on a later request. Account-role/status operations protect the final active Admin, and the route also rejects an Admin disabling their own account.

### Q55. How do you reduce SQL injection risk?

User-provided values are passed separately as parameters to SQLite statements, not inserted into SQL strings. The query fragments assembled for date filters are fixed application text; their dates still use placeholders.

### Q56. How do you handle HTML/script text in names or notes?

Normal HTML templates escape values, error_page escapes messages, and chart data uses Jinja's tojson filter. Entered text should be displayed as data rather than executed. These mechanisms reduce specific injection risks; they are not a claim that the whole app is automatically secure.

### Q57. Why protect CSV cells?

Spreadsheet applications may interpret text starting with characters such as = as formulas. The CSV export prefixes potentially dangerous text cells so user-controlled names or notes are less likely to execute as spreadsheet formulas.

## 7. Dashboard, charts, and reports

### Q58. What is the difference between total products and total units?

Total products counts distinct product records. Total units sums their quantities. Three products with quantities 5, 10, and 2 mean 3 products and 17 units.

### Q59. How do you calculate stock value and low-stock status?

Product stock value is quantity multiplied by price; total value sums these values. Zero units is Out of Stock. Positive quantity at or below minimum stock is Low Stock. Higher quantity is In Stock.

### Q60. How are restock suggestions calculated?

For low/out-of-stock products with positive minimum stock, the suggestion is max(0, 2 * min_stock - quantity). With minimum 5 and quantity 2, the suggestion is 8. This is a simple rule, not a sales forecast or purchase order.

### Q61. What charts are included, and why?

A doughnut shows product counts by stock status. Bars compare the eight highest product values and units by category. Grouped monthly bars compare incoming and outgoing units. Each chart answers a different inventory question.

### Q62. What does the monthly chart include?

Ordinary stock-in/out units for the current calendar month and prior eleven, with zeros for missing months. It excludes adjustments, opening quantities, and direct product edits. Therefore it should not be presented as a complete reconciliation of current stock.

### Q63. How do you filter movement reports by date?

Optional start/end values must be valid ISO dates in the correct order. Both selected days are included. Blank bounds leave that side unrestricted. Reports read full matching history, not just the ten latest movements.

### Q64. How do CSV and PDF exports work?

Flask creates a downloadable CSV from report rows using Python's csv module. The print option renders a printable report; the user selects Save as PDF in the browser dialog. There is no server-side PDF-generation package in this version.

### Q65. What happens without an internet connection?

If Python dependencies are already installed and the app is running locally, its local pages and database operations do not need an external service. Chart.js is loaded from a CDN, so charts may not render offline; the chart-data tables remain available. Bundling Chart.js locally would improve offline support.

## 8. Software engineering and testing

### Q66. Give examples of functional and nonfunctional requirements.

Functional: authenticate users, add products, validate stock-out, track batches, record adjustments, and export reports. Nonfunctional goals include preserving data consistency, enforcing access control, and making pages usable on different screen sizes. A goal such as supporting thousands of simultaneous users requires measurement before claiming it is achieved.

### Q67. What does CRUD mean in this system?

Create, Read, Update, and Delete. Product creation, editing, and deletion are restricted to Admins; reading is available to both roles.

### Q68. What would your UML diagrams show?

A use case diagram shows actors and permitted actions. A class diagram shows classes such as User, UserStore, Product, StockBatch, StockMovement, and Inventory with their relationships. A sequence diagram shows messages during a workflow such as stock-out. The Admin actor can inherit User capabilities, but Admin is not a separate Python subclass in the code.

### Q69. What testing have you used?

Automated unittest tests cover model rules and Flask routes through its test client. Model tests check calculations and transactions; integration tests check forms, authentication, permissions, page responses, and exports. Temporary databases isolate the tests from real inventory.

### Q70. Which boundary cases matter most?

Zero quantity; quantity equal to minimum stock; stock-out equal to or greater than availability; expiry yesterday/today/in 30 days/in 31 days; invalid or leap-day dates; same-date versus different-date receipts; and invalid adjustment amounts/reasons.

### Q71. How do you test rollback and concurrency?

A rollback test forces a movement insert to fail and verifies that product and batch quantities are unchanged. A concurrency test synchronizes two stock-out attempts and verifies that available stock cannot be consumed twice.

### Q72. What is the difference between validation and database constraints?

Application validation provides meaningful errors before attempting invalid operations. Database constraints provide additional enforcement, such as unique names, foreign-key relationships, and nonnegative quantities. Both serve a purpose; browser validation alone can be bypassed.

### Q73. What limitations should you acknowledge?

The app has no supplier/purchase-order workflow, supplier lot codes, email expiry notifications, or full audit of direct product edits. A batch groups an expiry date rather than representing every physical delivery separately. PDF export uses browser printing, Chart.js depends on a CDN, and expired issues are not blocked automatically.

### Q74. Is the system ready for a real production deployment?

It is currently a demonstration project. Production work would include deployment configuration, replacing demo credentials, stronger secret/backup management, operational monitoring, and testing expected traffic and recovery. Do not present the debug development server as a production deployment.

### Q75. What would you improve next?

Possible improvements include automatic expired-stock issue restrictions, auditing direct edits, unique supplier lot tracking, background notifications, pagination, consistent UTC movement timestamps with localized display, and a server database if workload requires it. These are future improvements, not existing features.

### Q76. What did you personally contribute, and what was difficult?

Answer honestly using your actual work. Explain the modules you understand, changes you made or reviewed, and problems you investigated. A technical example is resolving expiry conflicts by separating batch quantities and keeping their allocation history. Do not claim code authorship or testing you did not perform; follow your course's rules about tools and assistance.

### Q77. Can a User receive stock if they cannot add products?

Yes. Add product creates a new item record and is Admin-only. Stock In receives additional units for an existing item and is available to both Users and Admins. Users can also issue stock and record adjustments. This separates managing the product catalogue from handling day-to-day quantities.

## 9. Scenario questions with expected results

| Teacher's scenario | Expected result / explanation |
| --- | --- |
| Admin adds 5 Apples expiring 20 October; a User or Admin receives 10 expiring 10 November. | Total 15; two separate expiry groups; the original date is preserved. |
| Receive 3 more Apples for the matching November date. | Matching batch quantity increases; no new expiry group is needed. |
| First batch has 5 units, next has 10; issue 8 automatically. | First contributes 5 and next contributes 3; allocations record both. |
| Selected batch has 2 units, but the product has 20; issue 3 from that selected batch. | Rejected, because that particular batch only has 2. |
| A batch reaches zero. | It disappears from normal Products/expiry displays, while history remains. |
| Product has quantity 3 and minimum 3. | Low Stock, because the threshold includes equality. |
| Product has quantity 0 and minimum 0. | Out of Stock; restock suggestion is zero because minimum is not positive. |
| A batch expires today. | Expires today, and appears in expiry alerts if units remain. |
| A batch expires exactly 30 days from today. | Expiring soon, and included in alerts. |
| A batch expires 31 days from today. | Valid and not included in the 30-day alert list. |
| Decrease 4 units from an affected batch because of damage. | Stock decreases by 4; adjustment reason/user/time/batch details are recorded. |
| Movement insert fails after stock was changed inside the transaction. | Entire transaction rolls back; no partial quantity change should remain. |
| A User opens the Add product URL or manually submits a product-creation request. | Backend rejects GET and POST /products/add with HTTP 403; no product is created. |
| A User receives stock for an existing product. | Allowed, with quantity and expiry/batch validation. |
| A User manually submits a product-delete request. | Backend rejects it with HTTP 403. |
| A form is submitted without its CSRF token. | Backend rejects it with HTTP 400. |
| Product with historical movements is deleted. | Live product/batches are removed; saved names and allocation snapshots remain. |
| Movement date range is 1 October through 31 October. | Includes movements on both boundary days, including the last day's late times. |

## 10. Code questions: be ready to point to the implementation

| Teacher asks | Show or explain |
| --- | --- |
| Where does the app start? | app.py: create_app() and the main block calling run(). |
| Where is access checked? | app.py: load_current_user(), login_required(), admin_required(). |
| Where does the token come from? | app.py: inject_csrf_token() and hidden form inputs. |
| Where are database connections managed? | models.py: connect() and db(). |
| Where do you prevent expiry conflicts? | models.py: Inventory.change_stock() and stock_batches. |
| Where is earliest-expiry allocation implemented? | The OUT branch of Inventory.change_stock(), ordered by expiry and ID. |
| Where do you prevent simultaneous overdraw? | BEGIN IMMEDIATE before stock reads/writes. |
| Where do you calculate alerts? | Product.stock_status(), Product.expiry_status(), Inventory.get_expiry_alerts(). |
| Where is the adjustment different from ordinary stock-out? | adjust_stock() delegates with movement_type=adjustment and reason/notes. |
| Where is history stored? | stock_movements plus movement_batches; loaded by get_movements(). |
| How does the chart receive data? | Inventory.get_chart_data(), charts.html tojson, and static/charts.js. |
| Where does PDF generation happen? | report_print.html and report-print.js open browser printing; no backend PDF generator. |
| What does the decorator @dataclass do? | Generates routine methods such as initialization/representation for data classes. |
| What does @property do on value? | Allows a computed quantity * price value to be accessed like an attribute. |
| Why use functools.wraps? | Preserves the original view's metadata when wrapping it with permission checks. |
| What does None mean for expiry? | Explicitly no stored expiry date; the separate sentinel distinguishes this from an omitted argument. |

## 11. Suggested live demonstration

Use a test copy of the database rather than changing important inventory during practice.

1. Log in as a User and show stock operations and reports; demonstrate that Add product is unavailable.
2. Show that Add product, account management, and product editing/deletion are unavailable to a User; demonstrate that direct product creation is also rejected.
3. Log in as Admin to add a sample product with opening units and an expiry date.
4. Receive another quantity with a different expiry; show both batches and the total.
5. Issue units spanning two batches; show the allocation details in Stock activity.
6. Try an issue exceeding availability and show that stock remains unchanged.
7. Make a damaged-stock adjustment for a selected batch and show its reason/notes.
8. Open expiry alerts and explain the expired/today/30-day boundaries.
9. Filter a movement report and download CSV; show Print / Save PDF.
10. Open Charts and distinguish current-stock totals from ordinary monthly movements.
11. Log in as Admin and demonstrate the additional management options.
12. Run the automated tests and explain why they use temporary databases.

## 12. Quick revision checklist

- Explain the project in 30-60 seconds without reading the screen.
- Know the current User/Admin permissions, especially that only Admins can add products.
- Distinguish product, expiry batch, movement, and adjustment.
- Explain FEFO, available-stock checks, and transaction rollback with numbers.
- Know that batch IDs follow record creation, not expiry order.
- Distinguish hashing from encryption, authentication from authorization, and browser checks from server checks.
- Explain all six tables and why allocation snapshots survive deletion.
- Know which changes are and are not included in movement history and monthly charts.
- Be clear that expiry alerts are page-based, PDF saving is browser-based, and there is no AI model.
- Acknowledge limitations and describe improvements as future work.

## 13. Practice commands

From the project root:

```powershell
python -m unittest discover -s smart-inventory -p "test_*.py"
python -m unittest discover -s tests -p "test_*.py"
```

To start the application:

```powershell
cd smart-inventory
python -m pip install -r requirements.txt
python app.py
```


our current project does not require a REST API. Flask already handles pages and HTML form submissions directly.
For the additions you discussed:
Feature	REST API needed?
Barcode generation	No—Flask can return a barcode image.
USB barcode scanning	No—the scanner types into a form field, which Flask can process.
IoT sensors sending readings	An API endpoint is useful so the device can submit data.
Separate mobile app	An API would usually be useful.


For IoT, you could add one endpoint:
ESP32 → POST /api/sensor-readings → Flask → SQLite
That doesn’t require converting your whole project into a REST API. You can keep the existing pages and add only the endpoint the sensor needs.


if the teacher asks why i did not use what do i say


You can say:
“My project is a server-rendered Flask application. The browser submits forms to Flask routes, which process the request and return HTML pages. A separate REST API wasn’t necessary because I don’t currently have a separate frontend, mobile app, or IoT device consuming data. This kept the implementation simpler for the project’s scope. If I add those integrations, I can introduce API endpoints.”

If asked “Does your project still use HTTP?”, say:
“Yes. It uses HTTP GET and POST requests. Using HTTP routes doesn’t automatically make an application a REST API.”



if they ask why does my project doesn't have server like posgres sql



You can say:
“My project uses SQLite, which is an embedded database. It stores data in a local file and doesn’t need a separate database server like PostgreSQL. I chose it because it makes this small demonstration project easier to set up and run, while still supporting SQL, relationships, constraints, and transactions.”

If they ask about scaling:
“If the application needed many simultaneous writes or multiple application servers, I would consider PostgreSQL and test it against those requirements.”

Also distinguish the two servers:
“The project does have a web server to handle browser requests through Flask. It doesn’t require a separate database server because it uses SQLite.”