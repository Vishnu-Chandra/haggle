import razorpay

from app.core.config import settings


print("Key ID:")
print(settings.RAZORPAY_KEY_ID)

print(
    "Secret loaded:",
    bool(settings.RAZORPAY_KEY_SECRET)
)


client = razorpay.Client(
    auth=(
        settings.RAZORPAY_KEY_ID,
        settings.RAZORPAY_KEY_SECRET
    )
)


try:

    result = client.order.all({
        "count": 1
    })

    print("\nSUCCESS")
    print("Razorpay authentication works.")

except Exception as e:

    print("\nFAILED")
    print(type(e).__name__)
    print(str(e))