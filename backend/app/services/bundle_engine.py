"""
Deterministic Bundle Pricing Engine
====================================

Calculates a bundle price for two products under one merchant.

FORMULA:
    combined_original = product_A.price + product_B.price
    combined_cost     = product_A.cost_price + product_B.cost_price

    # Price floor from maximum discount constraint
    discount_min_price = combined_original × (1 - max_discount_percent / 100)

    # Price floor from minimum margin constraint
    margin_min_price = combined_cost / (1 - min_margin_percent / 100)

    # The merchant must satisfy BOTH constraints
    minimum_bundle_price = MAX(discount_min_price, margin_min_price)

    # Cap at max_order_value
    if minimum_bundle_price > max_order_value → REJECT

    # The bundle offer price is the best deal the merchant can give
    bundle_price = minimum_bundle_price

NO LLM is involved in this calculation.
All arithmetic uses Decimal for financial precision.
"""

from decimal import Decimal

from app.services.negotiation_service import (
    money,
    calculate_margin,
    calculate_minimum_price,
    calculate_max_discount_price
)


def evaluate_bundle(
    primary_product,
    bundle_product,
    policy,
    primary_quantity: int = 1,
    bundle_quantity: int = 1
) -> dict:
    """
    Deterministic bundle evaluation.

    Parameters
    ----------
    primary_product : Product  — the product being negotiated
    bundle_product  : Product  — the product added to the bundle
    policy          : MerchantPolicy — the merchant's policy
    primary_quantity : int
    bundle_quantity  : int

    Returns
    -------
    dict with status (ACCEPT/COUNTER/REJECT), prices, checks, violations
    """

    checks = []
    violations = []

    # ---------------------------------------------------------
    # 1. Bundle enabled?
    # ---------------------------------------------------------

    if not policy.bundle_enabled:
        return {
            "status": "REJECT",
            "reason": "bundle_disabled",
            "message": "Bundle negotiation is disabled for this merchant.",
            "checks": [],
            "violations": [{
                "rule": "bundle_enabled",
                "message": "Bundle negotiation is not enabled"
            }]
        }

    checks.append({
        "rule": "bundle_enabled",
        "passed": True
    })

    # ---------------------------------------------------------
    # 2. Same merchant?
    # ---------------------------------------------------------

    if primary_product.merchant_id != bundle_product.merchant_id:
        return {
            "status": "REJECT",
            "reason": "different_merchant",
            "message": (
                "That product isn't available from this merchant, "
                "so I can't include it in this bundle."
            ),
            "checks": checks,
            "violations": [{
                "rule": "same_merchant",
                "message": "Products belong to different merchants"
            }]
        }

    checks.append({
        "rule": "same_merchant",
        "passed": True
    })

    # ---------------------------------------------------------
    # 3. Both products active?
    # ---------------------------------------------------------

    if not primary_product.active:
        violations.append({
            "rule": "product_active",
            "message": f"{primary_product.name} is not active"
        })

    if not bundle_product.active:
        violations.append({
            "rule": "product_active",
            "message": f"{bundle_product.name} is not active"
        })

    if violations:
        return {
            "status": "REJECT",
            "reason": "product_inactive",
            "message": "One or more products are not available.",
            "checks": checks,
            "violations": violations
        }

    checks.append({
        "rule": "products_active",
        "passed": True
    })

    # ---------------------------------------------------------
    # 4. Calculate combined prices (Decimal arithmetic)
    # ---------------------------------------------------------

    primary_price = money(Decimal(str(primary_product.price)))
    bundle_price_unit = money(Decimal(str(bundle_product.price)))

    primary_cost = money(Decimal(str(primary_product.cost_price)))
    bundle_cost_unit = money(Decimal(str(bundle_product.cost_price)))

    combined_original = money(
        primary_price * primary_quantity +
        bundle_price_unit * bundle_quantity
    )

    combined_cost = money(
        primary_cost * primary_quantity +
        bundle_cost_unit * bundle_quantity
    )

    max_discount_percent = Decimal(str(policy.max_discount_percent))
    min_margin_percent = Decimal(str(policy.min_margin_percent))
    max_order_value = Decimal(str(policy.max_order_value))

    # ---------------------------------------------------------
    # 5. Maximum discount constraint
    #    discount_min_price = combined_original × (1 - discount/100)
    # ---------------------------------------------------------

    discount_min_price = calculate_max_discount_price(
        combined_original,
        max_discount_percent
    )

    checks.append({
        "rule": "maximum_discount",
        "discount_floor_price": str(discount_min_price),
        "passed": True
    })

    # ---------------------------------------------------------
    # 6. Minimum margin constraint
    #    margin_min_price = combined_cost / (1 - margin/100)
    # ---------------------------------------------------------

    margin_min_price = calculate_minimum_price(
        combined_cost,
        min_margin_percent
    )

    checks.append({
        "rule": "minimum_margin",
        "margin_floor_price": str(margin_min_price),
        "passed": True
    })

    # ---------------------------------------------------------
    # 7. Final minimum allowed bundle price = MAX of both
    # ---------------------------------------------------------

    minimum_bundle_price = money(max(
        discount_min_price,
        margin_min_price
    ))

    # ---------------------------------------------------------
    # 8. Max order value check
    # ---------------------------------------------------------

    if minimum_bundle_price > max_order_value:
        violations.append({
            "rule": "maximum_order_value",
            "amount": str(minimum_bundle_price),
            "allowed": str(max_order_value),
            "message": "Bundle price exceeds maximum order value"
        })

        checks.append({
            "rule": "maximum_order_value",
            "passed": False
        })

        return {
            "status": "REJECT",
            "reason": "exceeds_max_order_value",
            "message": (
                "The bundle total exceeds the merchant's "
                "maximum order value."
            ),
            "products": [
                {
                    "id": primary_product.id,
                    "name": primary_product.name,
                    "price": str(primary_price),
                    "quantity": primary_quantity
                },
                {
                    "id": bundle_product.id,
                    "name": bundle_product.name,
                    "price": str(bundle_price_unit),
                    "quantity": bundle_quantity
                }
            ],
            "original_total": str(combined_original),
            "combined_cost": str(combined_cost),
            "checks": checks,
            "violations": violations
        }

    checks.append({
        "rule": "maximum_order_value",
        "passed": True
    })

    # ---------------------------------------------------------
    # 9. Calculate final bundle metrics
    # ---------------------------------------------------------

    bundle_price = minimum_bundle_price

    discount_percent = money(
        (combined_original - bundle_price)
        / combined_original
        * Decimal("100")
    )

    margin_percent = calculate_margin(
        bundle_price,
        combined_cost
    )

    savings = money(combined_original - bundle_price)

    # ---------------------------------------------------------
    # 10. Return ACCEPT result
    # ---------------------------------------------------------

    return {
        "status": "ACCEPT",
        "reason": "bundle_offer_valid",
        "products": [
            {
                "id": primary_product.id,
                "name": primary_product.name,
                "price": str(primary_price),
                "cost_price": str(primary_cost),
                "quantity": primary_quantity
            },
            {
                "id": bundle_product.id,
                "name": bundle_product.name,
                "price": str(bundle_price_unit),
                "cost_price": str(bundle_cost_unit),
                "quantity": bundle_quantity
            }
        ],
        "original_total": str(combined_original),
        "combined_cost": str(combined_cost),
        "bundle_price": str(bundle_price),
        "savings": str(savings),
        "discount_percent": str(discount_percent),
        "margin_percent": str(margin_percent),
        "discount_floor_price": str(discount_min_price),
        "margin_floor_price": str(margin_min_price),
        "checks": checks,
        "violations": []
    }
