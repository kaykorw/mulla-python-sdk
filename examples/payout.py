"""Send money to a mobile money wallet.

MULLA_SECRET_KEY=sk_test_... python examples/payout.py 0731234567 2000
"""

from __future__ import annotations

import os
import sys
import uuid

from mulla import MullaClient, provider_for_phone_number

phone, amount = sys.argv[1], int(sys.argv[2])
provider = provider_for_phone_number(phone)
if provider is None:
    sys.exit(f"{phone} is not an MTN or Airtel Rwanda number.")

mulla = MullaClient(os.environ["MULLA_SECRET_KEY"])
payout = mulla.payouts.initiate(
    provider=provider,
    amount=amount,
    phone_number=phone,
    reason="SDK example payout",
    # Store this key with your own record so a retry after a crash can never pay twice.
    options={"idempotency_key": str(uuid.uuid4())},
)
payout = mulla.payouts.wait_for_final_status(payout.id)
print(payout.id, payout.status)
