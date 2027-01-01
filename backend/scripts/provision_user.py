"""Secure Interactive CLI User Provisioning Script (Step 07).

Never uses default passwords or prints password values.
Usage:
  backend\\.venv_nova_sdk\\Scripts\\python.exe backend\\scripts\\provision_user.py --email user@example.com
"""
from __future__ import annotations

import argparse
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db.session import SessionLocal
from app.services.auth_service import create_user


def main() -> int:
    parser = argparse.ArgumentParser(description="Provision an authenticated AI Tutor user securely.")
    parser.add_argument("--email", required=True, help="Normalized user email address.")
    args = parser.parse_args()

    pw1 = getpass.getpass("Enter password (min 8 chars): ")
    pw2 = getpass.getpass("Confirm password: ")
    if pw1 != pw2:
        print("ERROR: Passwords do not match.")
        return 1

    db = SessionLocal()
    try:
        user = create_user(db, args.email, pw1)
        print(f"PROVISIONED_USER id={user.id} email={user.email} is_active={user.is_active}")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
