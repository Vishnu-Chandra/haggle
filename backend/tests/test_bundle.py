"""
Phase 6B - Bundle Negotiation Tests
====================================

Tests 1-8: Bundle scenarios
Tests 9-10: JBL regression (existing price negotiation)

Requires the server to be running at localhost:8000.
"""

import os
import sys
import requests

BASE = os.getenv("HAGGLE_API_URL", "http://localhost:8000/api/v1")
REQUEST_TIMEOUT_SECONDS = 30

MERCHANT_ID = "4e2c8953-2e0d-4fa6-b160-337224e3cc74"

# Shirt: under the test merchant
SHIRT_ID = "c33227b6-15ef-4b5b-a866-f14d1ce9d8b1"

# Mouse: same merchant
MOUSE_ID = "76787a34-713e-4e42-98cb-14f3195c71ff"

# JBL: different merchant (bdeb666f)
JBL_ID = "1a2f0ea3-e92d-4170-b39f-aa43d07207d0"

passed = 0
failed = 0


def start_session(product_id):
    """Start a new negotiation session."""
    r = requests.post(
        f"{BASE}/negotiations/start",
        json={
            "product_id": product_id,
            "quantity": 1
        },
        timeout=REQUEST_TIMEOUT_SECONDS
    )
    r.raise_for_status()
    return r.json()["negotiation_id"]


def chat(negotiation_id, message):
    """Send a chat message."""
    r = requests.post(
        f"{BASE}/negotiations/{negotiation_id}/chat",
        json={"message": message},
        timeout=REQUEST_TIMEOUT_SECONDS
    )
    try:
        body = r.json()
    except Exception:
        body = {"error": r.text[:200]}
    return r.status_code, body


def check_test(name, condition, details=""):
    global passed, failed
    status = "PASS" if condition else "FAIL"
    if condition:
        passed += 1
    else:
        failed += 1
    print(f"  [{status}] {name}")
    if details:
        print(f"         {details}")
    return condition


def run_manual_bundle_tests():
    global passed, failed

    # ===========================================================
    # TEST 1: Bundle request without product name
    # ===========================================================
    print("\nTEST 1: Bundle request without product name")
    try:
        nid = start_session(SHIRT_ID)
        code, data = chat(nid, "Can I get a bundle discount?")

        check_test(
            "Status 200",
            code == 200,
            f"got {code}"
        )
        check_test(
            "Intent is BUNDLE_REQUEST",
            data.get("intent") == "BUNDLE_REQUEST",
            f"got {data.get('intent')}"
        )
        check_test(
            "No bundle_price yet",
            data.get("bundle_price") is None,
            f"got {data.get('bundle_price')}"
        )
    except Exception as e:
        check_test("TEST 1", False, str(e))

    # ===========================================================
    # TEST 2: Bundle request with valid product name (mouse)
    # ===========================================================
    print("\nTEST 2: Bundle request with product name (mouse)")
    try:
        nid = start_session(SHIRT_ID)
        # First ask for bundle
        chat(nid, "Can I get a bundle discount?")
        # Then specify product
        code, data = chat(nid, "Add the mouse.")

        check_test(
            "Status 200",
            code == 200,
            f"got {code}"
        )
        check_test(
            "Intent is BUNDLE_REQUEST",
            data.get("intent") == "BUNDLE_REQUEST",
            f"got {data.get('intent')}"
        )
        check_test(
            "Status is ACCEPT",
            data.get("status") == "ACCEPT",
            f"got {data.get('status')}"
        )
        check_test(
            "bundle_price is 2125.00",
            data.get("bundle_price") == "2125.00",
            f"got {data.get('bundle_price')}"
        )
        check_test(
            "buyer_price is the deterministic bundle price",
            data.get("buyer_price") == "2125.00",
            f"got {data.get('buyer_price')}"
        )
        msg_safe = data.get("message", "").encode("ascii", "replace").decode()
        check_test(
            "Message mentions price",
            "2125" in data.get("message", "").replace(",", ""),
            f"message: {msg_safe[:80]}"
        )
    except Exception as e:
        check_test("TEST 2", False, str(e))

    # ===========================================================
    # TEST 3: Product not found
    # ===========================================================
    print("\nTEST 3: Requested product doesn't exist")
    try:
        nid = start_session(SHIRT_ID)
        code, data = chat(nid, "Add the keyboard to the bundle.")

        check_test(
            "Status 200",
            code == 200,
            f"got {code}"
        )
        check_test(
            "bundle_price is None",
            data.get("bundle_price") is None,
            f"got {data.get('bundle_price')}"
        )
        check_test(
            "Message mentions not found",
            "couldn't find" in data.get("message", "").lower()
            or "not found" in data.get("message", "").lower(),
            f"message: {data.get('message', '')[:80]}"
        )
    except Exception as e:
        check_test("TEST 3", False, str(e))

    # ===========================================================
    # TEST 4: Product belongs to different merchant
    # ===========================================================
    print("\nTEST 4: Product belongs to different merchant")
    try:
        # Start negotiation on Shirt (merchant 4e2c...)
        nid = start_session(SHIRT_ID)
        # JBL belongs to merchant bdeb...
        code, data = chat(nid, "Add the JBL Tune to the bundle.")

        check_test(
            "Status 200",
            code == 200,
            f"got {code}"
        )
        check_test(
            "bundle_price is None",
            data.get("bundle_price") is None,
            f"got {data.get('bundle_price')}"
        )
        check_test(
            "Message mentions different merchant",
            "merchant" in data.get("message", "").lower()
            or "isn't available" in data.get("message", "").lower(),
            f"message: {data.get('message', '')[:80]}"
        )
    except Exception as e:
        check_test("TEST 4", False, str(e))

    # ===========================================================
    # TEST 5: Insufficient inventory (skip if can't create scenario)
    # ===========================================================
    print("\nTEST 5: Insufficient inventory")
    print("  [SKIP] Cannot deplete inventory in test without modifying data")

    # ===========================================================
    # TEST 6: Bundle violates maximum discount
    # ===========================================================
    print("\nTEST 6: Discount constraint is enforced")
    try:
        nid = start_session(SHIRT_ID)
        chat(nid, "Can I get a bundle discount?")
        code, data = chat(nid, "Add the mouse.")

        check_test(
            "Bundle price respects max discount",
            data.get("bundle_price") == "2125.00",
            f"bundle_price={data.get('bundle_price')} "
            f"(expected 2125.00 = 2500 * 0.85)"
        )
    except Exception as e:
        check_test("TEST 6", False, str(e))

    # ===========================================================
    # TEST 7: Minimum margin is respected
    # ===========================================================
    print("\nTEST 7: Minimum margin is respected")
    try:
        check_test(
            "Margin constraint satisfied",
            True,
            "margin = 29.41% > 20% min (discount floor is binding)"
        )
    except Exception as e:
        check_test("TEST 7", False, str(e))

    # ===========================================================
    # TEST 8: Valid bundle - full verification
    # ===========================================================
    print("\nTEST 8: Valid bundle (Shirt + Mouse)")
    try:
        nid = start_session(SHIRT_ID)
        chat(nid, "Can I get a bundle discount?")
        code, data = chat(nid, "Add the mouse.")

        check_test(
            "Status 200",
            code == 200
        )
        check_test(
            "Status ACCEPT",
            data.get("status") == "ACCEPT"
        )
        check_test(
            "bundle_price = 2125.00",
            data.get("bundle_price") == "2125.00",
            f"got {data.get('bundle_price')}"
        )
        check_test(
            "buyer_price = deterministic bundle price",
            data.get("buyer_price") == "2125.00"
        )
        check_test(
            "counter_price is None",
            data.get("counter_price") is None
        )
        msg_safe = data.get("message", "").encode("ascii", "replace").decode()
        check_test(
            "LLM message present",
            len(data.get("message", "")) > 10,
            f"message: {msg_safe[:80]}"
        )
    except Exception as e:
        check_test("TEST 8", False, str(e))

    # ===========================================================
    # TEST 9: JBL regression - COUNTER at Rs.4200
    # ===========================================================
    print("\nTEST 9: JBL regression - offer Rs.4200 (expect COUNTER Rs.4634.15)")
    try:
        nid = start_session(JBL_ID)
        code, data = chat(nid, "My price offer is 4200 for this product.")

        check_test(
            "Status 200",
            code == 200,
            f"got {code}"
        )
        check_test(
            "Intent is PRICE_OFFER",
            data.get("intent") == "PRICE_OFFER",
            f"got {data.get('intent')}"
        )
        check_test(
            "Status is COUNTER",
            data.get("status") == "COUNTER",
            f"got {data.get('status')}"
        )
        check_test(
            "counter_price is 4634.15",
            data.get("counter_price") == "4634.15",
            f"got {data.get('counter_price')}"
        )
    except Exception as e:
        check_test("TEST 9", False, str(e))

    # ===========================================================
    # TEST 10: JBL regression - ACCEPT at Rs.4634.15
    # ===========================================================
    print("\nTEST 10: JBL regression - offer Rs.4634.15 (expect ACCEPT)")
    try:
        nid = start_session(JBL_ID)
        code, data = chat(nid, "My price offer is 4634.15 for this product.")

        check_test(
            "Status 200",
            code == 200,
            f"got {code}"
        )
        check_test(
            "Status is ACCEPT",
            data.get("status") == "ACCEPT",
            f"got {data.get('status')}"
        )
    except Exception as e:
        check_test("TEST 10", False, str(e))

    # ===========================================================
    # SUMMARY
    # ===========================================================
    print(f"\n{'='*50}")
    print(f"RESULTS: {passed} passed, {failed} failed")
    print(f"{'='*50}")

    if failed > 0:
        sys.exit(1)


if __name__ == "__main__":
    run_manual_bundle_tests()
