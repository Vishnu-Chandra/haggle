#!/usr/bin/env python3
"""
CLI utility to bootstrap the initial COMMERCE_ADMIN user.
Usage:
    python scripts/create_admin.py --email admin@example.com --password StrongPassword123! --commerce-id comm-haggle-primary
"""

import argparse
import sys
from pathlib import Path

# Add backend to sys.path
backend_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(backend_dir))

from app.core.security import hash_password
from app.db.database import SessionLocal
from app.models.commerce import Commerce
from app.models.user import User


def create_admin(email: str, password: str, commerce_id: str, commerce_name: str = "Haggle Commerce"):
    email = email.strip().lower()
    db = SessionLocal()
    try:
        commerce = db.query(Commerce).filter(Commerce.id == commerce_id).first()
        if not commerce:
            commerce = Commerce(id=commerce_id, name=commerce_name)
            db.add(commerce)
            db.flush()
            print(f"Created Commerce: {commerce.name} ({commerce.id})")

        user = db.query(User).filter(User.email == email).first()
        if user:
            user.role = "COMMERCE_ADMIN"
            user.commerce_id = commerce_id
            user.hashed_password = hash_password(password)
            user.is_active = True
            db.commit()
            print(f"Successfully updated existing user {email} to COMMERCE_ADMIN for commerce {commerce_id}.")
        else:
            new_user = User(
                email=email,
                hashed_password=hash_password(password),
                role="COMMERCE_ADMIN",
                commerce_id=commerce_id,
                merchant_id=None,
                is_active=True,
            )
            db.add(new_user)
            db.commit()
            print(f"Successfully created COMMERCE_ADMIN {email} for commerce {commerce_id}.")
    finally:
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Bootstrap initial commerce admin.")
    parser.add_argument("--email", required=True, help="Administrator email address")
    parser.add_argument("--password", required=True, help="Administrator password (min 8 chars)")
    parser.add_argument("--commerce-id", default="comm-haggle-primary", help="Target Commerce ID")
    parser.add_argument("--commerce-name", default="Haggle Commerce", help="Commerce Name if creating new")

    args = parser.parse_args()
    if len(args.password) < 8:
        print("Error: Password must be at least 8 characters long.")
        sys.exit(1)

    create_admin(args.email, args.password, args.commerce_id, args.commerce_name)

