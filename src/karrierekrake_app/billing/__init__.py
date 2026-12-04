"""Store adapters behind ``contracts.Billing``, so the purchase logic is tested without a phone or Play account.

- ``PlayBilling``: the real one on Android (lives in the Android system, ``karrierekrake_app.android``).
- ``FakeBilling``: for tests and ``briefcase dev`` (``KARRIEREKRAKE_FAKE_BILLING=buy|owned|cancel|pending``).
- ``NoBilling``: everywhere else (desktop preview, iOS for now): nothing can be bought, nothing breaks.
"""
from __future__ import annotations

import logging
import os

from karrierekrake_app import android
from karrierekrake_app.contracts import Billing, Outcome

logger = logging.getLogger(__name__)

__all__ = ["Billing", "Outcome", "NoBilling", "FakeBilling", "PlayBilling", "default_billing"]


class NoBilling:
    def available(self) -> bool:
        return False

    async def owned(self, product_id: str) -> bool | None:
        return None

    async def purchase(self, product_id: str) -> Outcome:
        return "unavailable"


class FakeBilling:
    """Store stand-in. ``mode``: buy (purchase succeeds), owned (already bought), cancel, pending, error."""

    def __init__(self, mode: str = "buy") -> None:
        self.mode = mode
        self.bought = mode == "owned"
        self.calls: list[str] = []

    def available(self) -> bool:
        return self.mode != "offline"

    async def owned(self, product_id: str) -> bool | None:
        self.calls.append(f"owned:{product_id}")
        return None if self.mode == "offline" else self.bought

    async def purchase(self, product_id: str) -> Outcome:
        self.calls.append(f"purchase:{product_id}")
        if self.bought:
            return "already_owned"
        if self.mode == "buy":
            self.bought = True
            return "purchased"
        return {"cancel": "cancelled", "pending": "pending", "offline": "unavailable"}.get(self.mode, "error")


def __getattr__(name: str):
    if name == "PlayBilling":  # kept reachable under its old name; imports Chaquopy only when used
        from karrierekrake_app.android.play_billing import PlayBilling

        return PlayBilling
    raise AttributeError(name)


def default_billing(app=None) -> Billing:
    """The billing for this run: fake when asked for, Play on Android, otherwise none."""
    fake = os.environ.get("KARRIEREKRAKE_FAKE_BILLING", "").strip()
    if fake:
        return FakeBilling(fake)
    if android.is_android() and app is not None:
        try:
            return android.make_play_billing(app._impl.native)
        except Exception:  # noqa: BLE001 - e.g. Play services missing on the device
            logger.exception("play billing: not available")
    return NoBilling()
