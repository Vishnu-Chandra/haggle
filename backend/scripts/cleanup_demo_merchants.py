"""
Safe Optional Demo Merchant Cleanup Script
===========================================

Cleans up orphan disposable demo/test merchants from previous manual test runs.
"""

import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from sqlalchemy import or_
from app.db.database import SessionLocal
from app.models.merchant import Merchant
from app.models.product import Product
from app.models.inventory import Inventory
from app.models.policy import MerchantPolicy


def cleanup_disposable_demo_merchants():
    db = SessionLocal()
    try:
        orphan_merchants = db.query(Merchant).filter(
            or_(
                Merchant.name.in_([
                    "Empty Merchant",
                    "Completely Empty Merchant",
                    "Single Product Merchant",
                    "Other Commerce Merchant",
                    "Demo Merchant",
                    "Demo Merchant 2"
                ]),
                Merchant.id.like("m-empty%"),
                Merchant.id.like("m-single%"),
                Merchant.id.like("m3-%")
            )
        ).all()

        print(f"Found {len(orphan_merchants)} disposable demo merchant records.")
        if not orphan_merchants:
            print("No disposable merchants to clean up.")
            return

        for m in orphan_merchants:
            # Clean up policies, products, inventories safely
            db.query(MerchantPolicy).filter(MerchantPolicy.merchant_id == m.id).delete()
            products = db.query(Product).filter(Product.merchant_id == m.id).all()
            for p in products:
                db.query(Inventory).filter(Inventory.product_id == p.id).delete()
                db.delete(p)
            db.delete(m)

        db.commit()
        print(f"Successfully cleaned up {len(orphan_merchants)} disposable demo records.")
    except Exception as e:
        db.rollback()
        print(f"Error during cleanup: {e}")
    finally:
        db.close()


if __name__ == "__main__":
    cleanup_disposable_demo_merchants()
