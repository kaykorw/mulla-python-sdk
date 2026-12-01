"""Create a hosted checkout session and print the URL to send the customer to.

MULLA_SECRET_KEY=sk_test_... python examples/hosted_checkout.py
"""

from __future__ import annotations

import os

from mulla import MullaClient

mulla = MullaClient(os.environ["MULLA_SECRET_KEY"])
session = mulla.charges.create_checkout(
    amount=5000,
    success_url="https://shop.example/thanks",
    cancel_url="https://shop.example/cart",
    reason="Order #1043",
    metadata={"order_id": "1043"},
)
print("Redirect the customer to:", session.checkout_url)
