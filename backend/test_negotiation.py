from decimal import Decimal

from app.services.negotiation_service import (
    generate_counter_offer
)


result = generate_counter_offer(
    original_price=Decimal("4799"),
    cost_price=Decimal("3800"),
    buyer_price=Decimal("4200"),
    max_discount_percent=Decimal("7"),
    min_margin_percent=Decimal("18"),
    max_order_value=Decimal("20000")
)

print(result)