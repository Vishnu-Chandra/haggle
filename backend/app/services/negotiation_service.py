from decimal import Decimal, ROUND_HALF_UP


def money(value: Decimal) -> Decimal:
    return value.quantize(
        Decimal("0.01"),
        rounding=ROUND_HALF_UP
    )


def calculate_margin(
    selling_price: Decimal,
    cost_price: Decimal
) -> Decimal:

    if selling_price <= 0:
        return Decimal("0")

    margin = (
        (selling_price - cost_price)
        / selling_price
    ) * Decimal("100")

    return money(margin)


def calculate_minimum_price(
    cost_price: Decimal,
    min_margin_percent: Decimal
) -> Decimal:

    margin_fraction = min_margin_percent / Decimal("100")

    if margin_fraction >= Decimal("1"):
        raise ValueError(
            "Minimum margin must be less than 100%"
        )

    minimum_price = (
        cost_price /
        (Decimal("1") - margin_fraction)
    )

    return money(minimum_price)


def calculate_max_discount_price(
    original_price: Decimal,
    max_discount_percent: Decimal
) -> Decimal:

    discount_fraction = (
        max_discount_percent / Decimal("100")
    )

    minimum_price = (
        original_price *
        (Decimal("1") - discount_fraction)
    )

    return money(minimum_price)


def calculate_minimum_allowed_price(
    product,
    policy,
    quantity: int = 1
) -> dict:
    unit_price = money(Decimal(str(product.price)))
    unit_cost = money(Decimal(str(product.cost_price)))
    quantity = int(quantity)

    original_total = money(unit_price * quantity)
    cost_total = money(unit_cost * quantity)

    max_discount_percent = Decimal(str(policy.max_discount_percent))
    min_margin_percent = Decimal(str(policy.min_margin_percent))
    max_order_value = Decimal(str(policy.max_order_value))

    discount_floor = calculate_max_discount_price(
        original_total,
        max_discount_percent
    )

    margin_floor = calculate_minimum_price(
        cost_total,
        min_margin_percent
    )

    minimum_allowed_price = money(max(discount_floor, margin_floor))

    if minimum_allowed_price > max_order_value:
        return {
            "status": "REJECT",
            "reason": "exceeds_max_order_value",
            "message": "The total order value exceeds the merchant's allowed limit.",
            "quantity": quantity,
            "original_total": original_total,
            "minimum_allowed_price": minimum_allowed_price,
            "allowed_max_order_value": max_order_value
        }

    margin_percent = calculate_margin(
        minimum_allowed_price,
        cost_total
    )

    discount_percent = money(
        ((original_total - minimum_allowed_price) / original_total) * Decimal("100")
    )

    return {
        "status": "COUNTER",
        "reason": "minimum_allowed_price_inquiry",
        "quantity": quantity,
        "original_total": original_total,
        "counter_price": minimum_allowed_price,
        "discount_percent": discount_percent,
        "margin_percent": margin_percent,
        "discount_floor": discount_floor,
        "margin_floor": margin_floor
    }



def validate_offer(
    original_price: Decimal,
    cost_price: Decimal,
    offered_price: Decimal,
    max_discount_percent: Decimal,
    min_margin_percent: Decimal,
    max_order_value: Decimal
) -> dict:

    original_price = money(original_price)
    cost_price = money(cost_price)
    offered_price = money(offered_price)

    violations = []
    checks = []

    # ------------------------------------------------
    # 1. Price validity
    # ------------------------------------------------

    if offered_price <= 0:
        violations.append({
            "rule": "positive_price",
            "message": "Offer price must be greater than zero"
        })
    else:
        checks.append({
            "rule": "positive_price",
            "passed": True
        })

    # ------------------------------------------------
    # 2. Discount
    # ------------------------------------------------

    discount_percent = (
        (original_price - offered_price)
        / original_price
    ) * Decimal("100")

    discount_percent = money(discount_percent)

    if discount_percent > max_discount_percent:

        violations.append({
            "rule": "maximum_discount",
            "requested": float(discount_percent),
            "allowed": float(max_discount_percent),
            "message": "Maximum discount exceeded"
        })

        checks.append({
            "rule": "maximum_discount",
            "passed": False
        })

    else:

        checks.append({
            "rule": "maximum_discount",
            "passed": True
        })

    # ------------------------------------------------
    # 3. Margin
    # ------------------------------------------------

    margin_percent = calculate_margin(
        offered_price,
        cost_price
    )

    if margin_percent < min_margin_percent:

        violations.append({
            "rule": "minimum_margin",
            "actual": float(margin_percent),
            "required": float(min_margin_percent),
            "message": "Minimum margin requirement violated"
        })

        checks.append({
            "rule": "minimum_margin",
            "passed": False
        })

    else:

        checks.append({
            "rule": "minimum_margin",
            "passed": True
        })

    # ------------------------------------------------
    # 4. Maximum order value
    # ------------------------------------------------

    if offered_price > max_order_value:

        violations.append({
            "rule": "maximum_order_value",
            "amount": float(offered_price),
            "allowed": float(max_order_value),
            "message": "Maximum order value exceeded"
        })

        checks.append({
            "rule": "maximum_order_value",
            "passed": False
        })

    else:

        checks.append({
            "rule": "maximum_order_value",
            "passed": True
        })

    # ------------------------------------------------
    # 5. Final decision
    # ------------------------------------------------

    if violations:

        return {
            "status": "REJECT",
            "reason": "policy_violation",

            "offered_price": offered_price,

            "discount_percent": discount_percent,
            "margin_percent": margin_percent,

            "checks": checks,
            "violations": violations
        }

    return {
        "status": "ACCEPT",
        "reason": "offer_passed_all_policies",

        "offered_price": offered_price,

        "discount_percent": discount_percent,
        "margin_percent": margin_percent,

        "checks": checks,
        "violations": []
    }


def generate_counter_offer(
    original_price: Decimal,
    cost_price: Decimal,
    buyer_price: Decimal,
    max_discount_percent: Decimal,
    min_margin_percent: Decimal,
    max_order_value: Decimal
) -> dict:

    original_price = money(original_price)
    cost_price = money(cost_price)
    buyer_price = money(buyer_price)

    # Calculate the minimum price allowed by margin requirement
    margin_min_price = calculate_minimum_price(
        cost_price,
        min_margin_percent
    )

    # Calculate the minimum price allowed by maximum discount requirement
    discount_min_price = calculate_max_discount_price(
        original_price,
        max_discount_percent
    )

    # Merchant must satisfy BOTH constraints
    minimum_allowed_price = max(
        margin_min_price,
        discount_min_price
    )

    minimum_allowed_price = money(minimum_allowed_price)

    # If the buyer's price is already valid, accept it
    validation = validate_offer(
        original_price=original_price,
        cost_price=cost_price,
        offered_price=buyer_price,
        max_discount_percent=max_discount_percent,
        min_margin_percent=min_margin_percent,
        max_order_value=max_order_value
    )

    if validation["status"] == "ACCEPT":
        return {
            "status": "ACCEPT",
            "offered_price": buyer_price,
            "reason": "buyer_offer_is_valid"
        }

    # If minimum allowed price exceeds max_order_value
    if minimum_allowed_price > max_order_value:
        return {
            "status": "REJECT",
            "reason": "no_valid_counter_offer"
        }

    # If buyer offered more than minimum allowed price but validation failed for another reason
    if buyer_price >= minimum_allowed_price:
        return {
            "status": "REJECT",
            "reason": "offer_failed_non_price_constraint"
        }

    counter_price = minimum_allowed_price

    counter_margin = calculate_margin(
        counter_price,
        cost_price
    )

    counter_discount = (
        (original_price - counter_price)
        / original_price
    ) * Decimal("100")

    counter_discount = money(counter_discount)

    return {
        "status": "COUNTER",
        "reason": "buyer_price_below_minimum_allowed_price",
        "buyer_price": buyer_price,
        "counter_price": counter_price,
        "discount_percent": counter_discount,
        "margin_percent": counter_margin,
        "minimum_allowed_price": minimum_allowed_price,
        "margin_constraint_price": margin_min_price,
        "discount_constraint_price": discount_min_price
    }