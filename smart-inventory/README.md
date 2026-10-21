# Smart Inventory Management System

Flask and SQLite inventory application. See the [main project README](../README.md) for the full feature guide, permissions, reporting, database details, and test commands.

## Run from this folder

```powershell
python -m pip install -r requirements.txt
python app.py
```

Open http://127.0.0.1:5000. Startup creates missing demonstration accounts and migrates existing databases automatically; no manual setup script is required.

| Role | Username | Password |
| --- | --- | --- |
| Admin | admin | admin123 |
| User | user | user123 |

These are demonstration accounts. Existing passwords, roles, and account status are preserved. The login page does not display demo credentials. Public signup creates a User account with a password of at least 8 characters.

## Workspace

Separate pages provide Overview, Products, Stock alerts, Expiry alerts, Stock activity, Stock adjustments, Charts, and Reports. Add product is available only to Admins in the sidebar and the Overview/Products pages.

Both signed-in Users and Admins can receive or issue stock for existing products, make adjustments, view charts, and export reports. Adding, editing, or deleting products and managing accounts require an Admin. Users cannot open the Add product form or submit a product-creation request: both GET and POST /products/add return HTTP 403.

Adding a product creates a new item record. Stock In adds units to an existing item and remains available to both roles.

See the [technical guide](../PROJECT_TECHNICAL_GUIDE.md) and [viva questions](../TEST.md) for implementation details and preparation.

## Batch numbering and expiry tracking

A batch groups stock for one product under one expiry date. IDs such as #1, #2, and #3 are assigned in creation order across all products. They identify batches, not quantities or expiry order. Numbers can grow beyond #100 and may have gaps.

Example: Apples may have batch #1 with 5 units expiring on 2026-10-20 and batch #3 with 10 units expiring on 2026-11-10. The total is 15 units, but only the first 5 expire on 2026-10-20.

- Stock received for the same product and expiry date adds to a matching batch.
- A different expiry date stays in a separate batch without overwriting existing dates.
- Undated units are tracked separately from dated stock.
- Products displays every batch with units remaining, without a fixed display limit.
- Empty batches disappear from the Products list; movement history remains saved.
- Expiry alerts lists only stocked batches that are expired, expire today, or expire within 30 days, using India time.

Existing products migrate into initial batches with their quantities and dates preserved. Products with multiple remaining batches must use stock forms or adjustments to change quantities and dates rather than overwriting them through Edit product.

## Stock operations and adjustments

Stock In asks for the delivery quantity and its expiry date or `No expiry / date unknown`. Stock Out uses the earliest-expiring dated units first, then undated units, unless a specific batch is chosen. It rejects quantities greater than the available stock.

Stock adjustments record an increase or decrease, positive whole-number quantity, required reason, optional notes, and optional batch selection. Reasons include Damaged, Lost, Counting error, Found stock, and Other. Enter the number of units changed, not the final stock count. For damage or loss, select the affected batch; increases use an existing batch or a chosen expiry date.

Activity and movement exports record the user, timestamp, direction, quantity, adjustment details, and batch allocations. Opening quantities and direct product edits are not stock movements. Quantity changes and audit records commit together; failed operations roll back.

## Charts and reports

Charts includes stock health, top-eight product values, stock units by category, and monthly in/out units for 12 calendar months. Monthly movement totals exclude adjustments, opening quantities, and direct edits. Data tables remain available if the Chart.js CDN cannot load.

Reports includes current stock, low stock (including out-of-stock products), and movement history filtered by an inclusive date range. CSV downloads and browser Print / Save PDF preserve the selected report filters. Choose Save as PDF in the browser print dialog.

## Database and tests

`inventory.db` beside `app.py` stores accounts, products, batches, movements, allocations, and the persistent session key. Startup migrations preserve existing data. Earlier movement records retain their history without inventing batch allocations.

Run this folder's tests:

```powershell
python -m unittest discover -p "test_*.py"
```

From the project root, also run:

```powershell
python -m unittest discover -s tests -p "test_*.py"
```
