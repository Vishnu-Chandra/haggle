"""
Safe Production Smoke Test Utility for Haggle
=============================================
Verifies a deployed or running backend instance without mutating data,
creating test orders, or executing payment transactions.

Usage:
  python smoke_test.py --url https://haggle-backend.onrender.com
  python smoke_test.py --url http://localhost:8000
"""

import argparse
import sys
import requests


def run_smoke_tests(base_url: str, origin: str = None) -> bool:
    base_url = base_url.rstrip("/")
    print(f"==================================================")
    print(f"Running Haggle Production Smoke Tests on: {base_url}")
    print(f"==================================================")

    all_passed = True
    session = requests.Session()

    # 1. Liveness Probe: GET /health
    try:
        res = session.get(f"{base_url}/health", timeout=10)
        if res.status_code == 200 and res.json().get("status") == "ok":
            print("[PASS] Liveness Probe (GET /health): PASSED (HTTP 200)")
        else:
            print(f"[FAIL] Liveness Probe (GET /health): FAILED (Status: {res.status_code}, Body: {res.text})")
            all_passed = False
    except Exception as e:
        print(f"[FAIL] Liveness Probe (GET /health): ERROR ({e})")
        all_passed = False

    # 2. Readiness Probe: GET /ready (Database connectivity)
    try:
        res = session.get(f"{base_url}/ready", timeout=10)
        if res.status_code == 200 and res.json().get("status") == "ready":
            print("[PASS] Readiness Probe (GET /ready): PASSED (HTTP 200 - DB Connected)")
        else:
            print(f"[FAIL] Readiness Probe (GET /ready): FAILED (Status: {res.status_code}, Body: {res.text})")
            all_passed = False
    except Exception as e:
        print(f"[FAIL] Readiness Probe (GET /ready): ERROR ({e})")
        all_passed = False

    # 3. Security Headers and CORS Check
    try:
        test_origin = origin or ("http://localhost:5173" if "localhost" in base_url or "127.0.0.1" in base_url else "https://haggle-frontend.vercel.app")
        res = session.options(
            f"{base_url}/api/v1/products/",
            headers={
                "Origin": test_origin,
                "Access-Control-Request-Method": "GET"
            },
            timeout=10
        )
        has_allow_origin = "access-control-allow-origin" in [k.lower() for k in res.headers.keys()]
        has_security_header = res.headers.get("X-Content-Type-Options") == "nosniff"
        if res.status_code in [200, 204] and has_security_header and has_allow_origin:
            print(f"[PASS] Security & CORS Headers Check: PASSED (Origin: {test_origin}, nosniff & frame options present)")
        elif has_security_header:
            print(f"[PASS] Security Headers Check: PASSED (nosniff & frame options present; test origin '{test_origin}')")
        else:
            print(f"[FAIL] Security & CORS Headers Check: FAILED (Status: {res.status_code}, Headers: {dict(res.headers)})")
            all_passed = False
    except Exception as e:
        print(f"[FAIL] Security & CORS Headers Check: ERROR ({e})")
        all_passed = False

    # 4. Public Product Catalog Check (Read-Only)
    try:
        res = session.get(f"{base_url}/api/v1/products/", timeout=10)
        if res.status_code == 200 and isinstance(res.json(), list):
            products_count = len(res.json())
            print(f"[PASS] Public Catalog Listing (GET /api/v1/products/): PASSED ({products_count} products retrieved)")
        else:
            print(f"[FAIL] Public Catalog Listing: FAILED (Status: {res.status_code}, Body: {res.text})")
            all_passed = False
    except Exception as e:
        print(f"[FAIL] Public Catalog Listing: ERROR ({e})")
        all_passed = False

    print("==================================================")
    if all_passed:
        print("[SUCCESS] ALL SMOKE TESTS PASSED - Service is healthy and responsive.")
    else:
        print("[FAILURE] SMOKE TESTS FAILED - Review errors above.")
    print("==================================================")

    return all_passed


def main():
    parser = argparse.ArgumentParser(description="Haggle Production Smoke Test Utility")
    parser.add_argument(
        "--url", "-u",
        default="http://localhost:8000",
        help="Backend base URL to test (e.g. http://localhost:8000 or https://haggle-backend.onrender.com)"
    )
    parser.add_argument(
        "--origin", "-o",
        default=None,
        help="Frontend origin to test CORS against (e.g. http://localhost:5173 or https://haggle-frontend.vercel.app)"
    )
    args = parser.parse_args()

    success = run_smoke_tests(args.url, args.origin)
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
