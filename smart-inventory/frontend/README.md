# Smart Inventory interface

This React frontend uses the existing Flask inventory app and SQLite database. It provides login and signup, overview, product management, stock in/out, batches and QR labels, alerts, adjustments, activity, demand forecast, charts, reports, batch scanning, and admin user management. Flask still enforces the roles, stock rules, and CSRF protection.

Reports can be downloaded directly as CSV or PDF. The PDF button does not open a print dialog.

The React app is in `smart-inventory/frontend`. Build it once after installing packages:

```powershell
cd frontend
npm.cmd install
npm.cmd run build
cd ..
```

From `smart-inventory`, start the app:

```powershell
..\venv\Scripts\python.exe app.py
```

Open http://127.0.0.1:5000. Flask serves the built React interface and its JSON API from one server. Use the existing demo login or an account you created in the app.

The batch scanner uses the locally bundled QR library. Camera access requires permission and works on localhost; image upload and manual code entry are available on the same page.

When editing React components, run `npm.cmd run build` again. The output is in `frontend/dist`. You can use `npm.cmd run dev` from this folder for hot reload during development, but it is optional.
