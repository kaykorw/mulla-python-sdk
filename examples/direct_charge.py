"""Charge a phone number and wait for the result.

MULLA_SECRET_KEY=sk_test_... python examples/direct_charge.py 0788123456
"""

from __future__ import annotations

import os
import sys

from mulla import ApiError, MullaClient, provider_for_phone_number

phone = sys.argv[1] if len(sys.argv) > 1 else "0788123456"
provider = provider_for_phone_number(phone)
if provider is None:
    sys.exit(f"{phone} is not an MTN or Airtel Rwanda number.")

with MullaClient(os.environ["MULLA_SECRET_KEY"]) as mulla:
    try:
        charge = mulla.charges.initiate(
            provider=provider, amount=100, phone_number=phone, reason="SDK example"
        )
    except ApiError as error:
        sys.exit(f"Charge refused: {error}")

    print(f"Charge {charge.id} sent to {charge.phone_number}. Approve it on the phone...")
    charge = mulla.charges.wait_for_final_status(charge.id, timeout=120)
    print(f"Final status: {charge.status}")
