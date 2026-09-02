"""
Idempotent Primary Demo Commerce Setup & Migration
===================================================

Ensures that the demo environment uses a single primary Commerce:
- ID: 'comm-haggle-primary'
- Name: 'Haggle Commerce'

Consolidates all active demo merchants and bundles under this primary commerce.
Removes leftover test fixture commerce records ('Platform Commerce 1', 'Platform Commerce 2') from the dev SQLite DB.
Safe and completely idempotent.
"""

import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from sqlalchemy import or_
from app.db.database import SessionLocal
from app.models.commerce import Commerce
from app.models.merchant import Merchant
from app.models.bundle import Bundle
from app.models.growth_action import GrowthAction


def setup_primary_demo_commerce():
    db = SessionLocal()
    try:
        PRIMARY_COMMERCE_ID = "comm-haggle-primary"
        PRIMARY_COMMERCE_NAME = "Haggle Commerce"

        # 1. Look for existing primary commerce or create with stable ID
        primary_comm = db.query(Commerce).filter(
            or_(
                Commerce.id == PRIMARY_COMMERCE_ID,
                Commerce.name == PRIMARY_COMMERCE_NAME
            )
        ).first()

        if not primary_comm:
            primary_comm = Commerce(id=PRIMARY_COMMERCE_ID, name=PRIMARY_COMMERCE_NAME)
            db.add(primary_comm)
            db.flush()
            print(f"Created primary commerce '{PRIMARY_COMMERCE_NAME}' ({PRIMARY_COMMERCE_ID})")
        else:
            if primary_comm.name != PRIMARY_COMMERCE_NAME:
                primary_comm.name = PRIMARY_COMMERCE_NAME
            print(f"Found primary commerce '{primary_comm.name}' ({primary_comm.id})")

        # 2. Identify leftover test fixture commerces
        test_comms = db.query(Commerce).filter(
            Commerce.name.in_(["Platform Commerce 1", "Platform Commerce 2"]),
            Commerce.id != primary_comm.id
        ).all()
        test_comm_ids = [tc.id for tc in test_comms]

        # 3. Associate all active demo merchants with the primary commerce
        merchants = db.query(Merchant).all()
        updated_merchants = 0
        for m in merchants:
            if m.commerce_id is None or m.commerce_id in test_comm_ids:
                m.commerce_id = primary_comm.id
                updated_merchants += 1

        # 4. Associate all bundles with primary commerce
        bundles = db.query(Bundle).all()
        updated_bundles = 0
        for b in bundles:
            if b.commerce_id is None or b.commerce_id in test_comm_ids:
                b.commerce_id = primary_comm.id
                updated_bundles += 1

        # 5. Associate all growth actions with primary commerce
        actions = db.query(GrowthAction).all()
        for a in actions:
            if a.commerce_id is None or a.commerce_id in test_comm_ids:
                a.commerce_id = primary_comm.id

        # 6. Delete leftover test fixture commerce records if present
        deleted_comms = 0
        for tc in test_comms:
            db.delete(tc)
            deleted_comms += 1

        db.commit()
        print(f"Updated {updated_merchants} merchants and {updated_bundles} bundles to primary commerce.")
        if deleted_comms > 0:
            print(f"Cleaned up {deleted_comms} leftover test fixture commerce records.")
        print("Primary demo commerce setup completed successfully.")
    except Exception as e:
        db.rollback()
        print("Error setting up demo commerce:", e)
    finally:
        db.close()


if __name__ == "__main__":
    setup_primary_demo_commerce()
