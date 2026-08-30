import sys
sys.stdout.reconfigure(encoding='utf-8')

from app.agents.buyer_agent import (
    evaluate_merchant_offer
)



decision = evaluate_merchant_offer(
    buyer_budget=800,
    merchant_price=850,
    product_name="Test Gadget"
)

print(decision)