<<<<<<< HEAD
# Smart Inventory Management System

A Flask and SQLite inventory application with separate workspace pages, role-based access, batch expiry tracking, stock adjustments, charts, and reports.

## Run the application

From the project root:

```powershell
cd smart-inventory
python -m pip install -r requirements.txt
python app.py
```

Open http://127.0.0.1:5000. Startup creates missing demonstration accounts and automatically migrates existing databases; no manual admin setup is required.

| Role | Username | Password |
| --- | --- | --- |
| Admin | admin | admin123 |
| User | user | user123 |

Existing passwords, roles, account status, and inventory are preserved on restart. Demonstration credentials are not displayed on the login page. Public signup creates a User account and requires matching passwords of at least 8 characters. These accounts and the development server are intended for project demonstrations.

## Pages and permissions

| Page or action | Admin | User |
| --- | :---: | :---: |
| Overview and dashboard cards | Yes | Yes |
| View, search, and filter products | Yes | Yes |
| Add products | Yes | No |
| Edit or delete products | Yes | No |
| Stock In and Stock Out | Yes | Yes |
| Stock adjustments | Yes | Yes |
| Stock alerts and restock suggestions | Yes | Yes |
| Expiry alerts | Yes | Yes |
| Stock activity and date filters | Yes | Yes |
| Charts, reports, and exports | Yes | Yes |
| Create users, change roles, enable or disable accounts | Yes | No |

Sidebar items open separate pages. Adding, editing, deleting, and user management are protected on the server, not just hidden in the interface. Only Admins see Add product in Overview, Products, and the sidebar. A User requesting either GET or POST /products/add receives HTTP 403. Users can still receive stock for existing products; receiving units does not create a new product. Passwords are hashed, forms use CSRF tokens, and disabled accounts cannot continue using their sessions. An Admin cannot disable their own account, and at least one active Admin must remain.

## Project documentation

- [Application README](smart-inventory/README.md): quick setup and usage.
- [Technical guide](PROJECT_TECHNICAL_GUIDE.md): architecture, functions, files, and packages.
- [Teacher questions and viva preparation](TEST.md): model answers, scenarios, and demonstration checklist.

## Products and dashboard

Products have a name, category, price, minimum stock level, and stock quantities tracked by expiry batch. Categories default to `Uncategorized` when none is provided.

Overview shows total products, total units, total stock value, low-stock count, and out-of-stock count.

Stock status is calculated as follows:

- **Out of Stock:** quantity is zero.
- **Low Stock:** quantity is positive and at or below minimum stock.
- **In Stock:** quantity exceeds minimum stock.

For low or out-of-stock products with a positive minimum, the suggested restock is `max(0, 2 * min_stock - quantity)`.

## Batches and expiry dates

A batch groups units of one product under the same expiry date. The batch number identifies that group; it does not represent its quantity or expiry order.

### How batch numbers work

Batch IDs are assigned in increasing order as new batches are created in the database, across all products. They can reach #100, #1,000, and beyond. IDs may have gaps and are not renumbered per product.

For example:

| Creation order | Product | Batch | Quantity | Expiry date |
| --- | --- | --- | --- | --- |
| First | Apples | #1 | 5 | 2026-10-20 |
| Second | Bread | #2 | 4 | 2026-10-18 |
| Third | Apples | #3 | 10 | 2026-11-10 |

Apples has 15 units total, split between batches #1 and #3. Receiving more Apples with the same expiry date adds to the matching batch instead of creating another number. A product created with zero opening units can also have an initial batch record, which stays hidden while empty.

### How expiry conflicts are avoided

- Same product and same expiry date: incoming quantity is added to a matching batch.
- Same product and different expiry date: quantity is kept in a separate batch.
- No expiry or unknown date: units are tracked separately from dated stock.
- Receiving new stock does not overwrite the expiry date of existing stock.

The Products page displays **all batches with units remaining**, without a fixed display limit. Each shows its ID, remaining quantity, expiry date, and expiry status. A batch disappears from this list when its quantity reaches zero; movement history remains saved.

The separate Expiry alerts page shows only stocked batches that are expired, expire today, or expire within the next 30 days. Alerts use India time (UTC+05:30) and show the affected batch quantity, not the whole product quantity. They refresh when the page loads. Expiry alerts do not automatically block stock transactions.

Products with multiple remaining batches cannot have their combined quantity or expiry date overwritten through Edit product. Use Stock In, Stock Out, or adjustments to preserve their separate dates.

## Stock In and Stock Out

Open the appropriate form from Products:

- **Stock In:** enter the number of units received and choose the delivery expiry date or explicitly select `No expiry / date unknown`.
- **Stock Out:** enter the number of units removed. Automatic allocation uses the earliest-expiring dated stock first, followed by undated stock. Alternatively, select a particular batch.

A stock-out request cannot exceed the quantity available in the chosen stock. Quantity updates, batch allocation, and movement history are saved in one transaction. Concurrent stock operations are serialized to prevent overdraws.

## Stock adjustments

Use Stock adjustments to correct damaged, lost, found, or miscounted stock.

The form includes product, increase/decrease, positive whole-number quantity, required reason, optional notes up to 500 characters, and an optional batch selection. Reasons are `Damaged`, `Lost`, `Counting error`, `Found stock`, and `Other`.

Enter the **number of units changed**, not the final stock count. For example, decreasing 50 notebooks by 3 damaged units leaves 47.

Select the affected batch for damage or loss. A decrease without a batch uses the earliest-expiring stock first. An increase can use an existing batch or a chosen expiry date. A decrease cannot exceed the available quantity. Invalid adjustments leave quantities and history unchanged.

## Stock activity

Stock activity records ordinary stock movements and adjustments, including:

- Date and time, user, and saved product name.
- Movement type, direction, and quantity.
- Adjustment reason and notes, where applicable.
- Batch IDs, expiry dates, and quantities allocated.

Activity can be filtered by date range, including both selected days. Either date can be left blank. Deleted products retain their saved names and batch details in movement history.

Opening quantities and direct edits through Edit product are not recorded as stock movements. Records created before batch tracking retain their original history but show batch details as not recorded.

## Charts and reports

Charts has its own page with:

1. Stock health by product status.
2. The eight products with the highest stock value.
3. Current stock units by category.
4. Monthly stock-in versus stock-out units for the last 12 calendar months, including the current month.

Months without movements show zero. Monthly in/out totals exclude adjustments, opening quantities, and direct product edits. Current stock totals, values, and category charts reflect adjustments. Chart.js loads from a CDN; readable data tables remain available if it cannot load.

Reports includes:

- **Current stock report:** products, categories, quantities, prices, values, status, and remaining batch expiry details.
- **Movement report:** complete recorded history, with an optional inclusive date range and adjustment/batch details.
- **Low stock report:** low-stock and out-of-stock products.

Each report offers a direct **CSV download** and **Print / Save PDF**. The PDF option opens a printable report; select Save as PDF in the browser print dialog. Both exports preserve the selected report and movement date range. CSV text is protected against spreadsheet formula interpretation.

## Data storage and migration

The database is `smart-inventory/inventory.db`, resolved relative to `app.py` regardless of the working directory. It stores accounts, products, batches, movements, batch allocations, and the persistent session key.

Startup automatically adds required columns and tables. Existing products become initial batches with their saved quantities and expiry dates. Existing accounts and movement history are preserved. Back up the database before moving or replacing it.

## Project files

```text
smart-inventory/
  app.py                 Routes, authentication, permissions, and exports
  models.py              Data classes, SQLite schema, migrations, inventory logic
  inventory.db           Persistent database
  requirements.txt       Python dependencies
  templates/             Shared layout and separate workspace pages
  static/                Styles, JavaScript, Chart.js configuration, and SVG assets
  test_*.py              Authentication, expiry, reports, adjustments, batch tests
tests/test_app.py        General application regression tests
```

## Run tests

From the project root:

```powershell
python -m unittest discover -s smart-inventory -p "test_*.py"
python -m unittest discover -s tests -p "test_*.py"
```

Tests use isolated temporary databases. Coverage includes authentication, permissions, migrations, stock validation, adjustments, report filters and exports, batch expiry isolation, audit records, transaction rollback, and concurrent stock-out requests.
=======
# Inventory-Management
Build a system that tracks stock levels in real time, records every stock movement, alerts the user when items run low, and gives useful reports and predictions to help manage inventory.
>>>>>>> 134d043bba5a2280c4a568f431b7f04e971b6ff0
