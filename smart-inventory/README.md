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

Each batch has a QR label containing a stable code such as `SI-BATCH-6`. Open **Active batch QR labels** on a product to view and download PNG labels for batches with units remaining. Depleted batches disappear from that list. **Scan batch** accepts a camera scan, an uploaded QR image, or a typed code. Camera and image scanning use the locally bundled `html5-qrcode` library in the browser; the uploaded image stays in the browser and only its decoded code is submitted to Flask. Camera access needs permission and HTTPS or localhost. A previously printed label for a depleted batch still opens its current details so the scan can identify it as empty. The details page reads the current product, remaining quantity, expiry date, and expiry status from SQLite each time it opens. A deleted product's batch labels are no longer available.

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

Activity and movement exports record the user, timestamp, direction, quantity, adjustment details, and batch allocations. Stock activity and adjustment history show 50 records per page, with date filters and Previous/Next navigation. Their CSV exports include every record matching the selected dates, regardless of the page shown. The adjustment CSV contains only adjustments. Opening quantities and direct product edits are not stock movements. Quantity changes and audit records commit together; failed operations roll back.

## Charts and reports

**Demand forecast** uses a 30-day moving average of each product's recorded Stock Out units. It divides the units taken out over the past 30 calendar days by 30, then multiplies by seven and rounds up to estimate units likely to be taken out in the next seven days. **Units to order** is a separate calculation: expected seven-day use plus the minimum stock target minus current stock, floored at zero. The table also shows estimated days of stock cover. Stock In, adjustments, and opening quantities are excluded. Days with no movement count as zero. The estimate can miss demand when an item was out of stock.

Charts includes stock health, top-eight product values, stock units by category, and monthly in/out units for 12 calendar months. Monthly movement totals exclude adjustments, opening quantities, and direct edits. Data tables remain available if the Chart.js CDN cannot load.

Reports includes current stock, low stock (including out-of-stock products), movement history, and adjustment history filtered by an inclusive date range. CSV downloads and browser Print / Save PDF preserve the selected report filters. Choose Save as PDF in the browser print dialog.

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
