# Smart Inventory Management System

A React inventory app backed by Flask and a local SQLite database. It tracks products, expiry batches, stock movements, and adjustments, with alerts, QR labels, demand estimates, charts, and reports. Flask serves the built React app at the main URL.

## Run locally

From the project root in PowerShell:

```powershell
cd smart-inventory
python -m pip install -r requirements.txt
cd frontend
npm.cmd install
npm.cmd run build
cd ..
..\venv\Scripts\python.exe app.py
```

Open http://127.0.0.1:5000. The React build and npm installation are needed only after a fresh checkout or frontend change; subsequent runs need just the final Python command. The app creates `smart-inventory/inventory.db` if needed and migrates older local schemas on startup. Existing account and inventory data are preserved.

| Demo role | Username | Password |
| --- | --- | --- |
| Admin | `admin` | `admin123` |
| User | `user` | `user123` |

These credentials are for a local demonstration. The login page does not display them. Public signup creates a User account; an Admin manages product records and accounts. Both roles can receive or issue stock for existing products, record adjustments, and view reports.

## What the app does

- **Products and stock:** Admins add, edit, or delete products. Stock In and Stock Out update quantities and record who made each change.
- **Expiry batches:** Units are grouped by product and expiry date. Automatic Stock Out uses the earliest dated batch first, followed by undated stock. Batch numbers are database IDs across all products.
- **QR labels:** A product's active batches have labels that can be viewed and downloaded as PNG. Scan with a camera, upload a QR image, or enter a code such as `SI-BATCH-6` to see current batch quantity and expiry details. Empty batches disappear from the active label list, but previously printed codes can still show an empty batch's details.
- **Alerts:** Separate pages show low or out-of-stock products and nonempty batches that have expired or will expire within 30 days. A `!` appears beside each existing sidebar icon only while that alert type has entries.
- **Adjustments and history:** Remove damaged or lost stock with a required reason. Stock activity and adjustment history show 50 records per page and support date filters. Their CSV exports include all matching rows, independent of the current page.
- **Demand forecast:** A 30-day average of recorded ordinary Stock Out units estimates the next seven days of use. The suggested order also considers current stock and the minimum stock target. This is a moving-average calculation, not logistic regression.
- **Charts and reports:** View stock health, stock value, category units, and monthly movements. Download current stock, low-stock, movement, or adjustment reports as CSV or PDF.

Opening quantities, direct product edits, and adjustments are excluded from the demand estimate. Expiry alerts are informational; the app does not automatically block issuing expired stock.

## Storage and deployment

The current code uses SQLite through Python's `sqlite3` module. `inventory.db` sits beside `app.py`. The repository already tracks that database file, even though `.gitignore` now lists it; changes to a tracked file can still appear in Git. Flask serves the React build and its JSON API from one server. There is no PostgreSQL integration. The Flask development server and demo credentials are intended for local use, not a public deployment.

## Tests

From the project root:

```powershell
python -m unittest discover -s smart-inventory -p "test_*.py"
python -m unittest discover -s tests -p "test_*.py"
```

Tests create temporary databases and do not change your `inventory.db`.

## More documentation

- [App setup and feature details](smart-inventory/README.md)
- [Technical guide](PROJECT_TECHNICAL_GUIDE.md)
- [Viva questions and demo checklist](TEST.md)
