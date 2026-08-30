import sys
sys.stdout.reconfigure(encoding='utf-8')

from decimal import Decimal

from app.db.database import SessionLocal

from app.services.agent_orchestrator import (
    run_negotiation
)



db = SessionLocal()

try:

    result = run_negotiation(
        db=db,

        product_id=(
            "c33227b6-15ef-4b5b-a866-f14d1ce9d8b1"
        ),

        buyer_budget=Decimal("850"),

        initial_offer=Decimal("750"),

        quantity=1
    )

    print("\n==============================")
    print("NEGOTIATION RESULT")
    print("==============================")

    print(result)

finally:

    db.close()