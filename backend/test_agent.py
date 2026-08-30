from app.agents.merchant_agent import (
    chat_with_merchant_agent
)


response = chat_with_merchant_agent(
    "A buyer is looking for wireless headphones under ₹5000."
)

print(response)