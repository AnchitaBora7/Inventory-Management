"""Legacy local setup helper; app startup now creates demo accounts.

Usage:  python setup_admin.py
Public signup creates User accounts only. Admins can create other accounts
from the dashboard's Manage Users section.
"""
import getpass
import sys

from app import DEFAULT_DB
from models import InventoryError, UserStore, db, init_db


def main():
    init_db(DEFAULT_DB)
    with db(DEFAULT_DB) as conn:
        admins = conn.execute("SELECT COUNT(*) FROM users WHERE role = 'admin'").fetchone()[0]
    if admins:
        print("An Admin account already exists. Run 'python app.py' and log in to manage users.")
        return

    username = input("Admin username: ").strip()
    password = getpass.getpass("Admin password (min 8 chars): ")
    if password != getpass.getpass("Confirm password: "):
        print("Passwords do not match.")
        sys.exit(1)
    try:
        UserStore(DEFAULT_DB).create_user(username, password, role="admin")
    except InventoryError as e:
        print(e)
        sys.exit(1)
    print(f"Admin '{username}' created. Run 'python app.py' and log in.")


if __name__ == "__main__":
    main()
