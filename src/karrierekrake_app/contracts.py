"""Shared contracts between the phone app's systems: small interfaces and result types, no logic, no imports of
other systems. A system talks to another one only through these (or through the other system's package entry).
"""
from __future__ import annotations

from typing import Literal, Protocol

# --- store (billing adapter ↔ purchase logic) --------------------------------------------------------------------

Outcome = Literal["purchased", "pending", "cancelled", "already_owned", "unavailable", "error"]


class Billing(Protocol):
    """A store that sells the one-time full version (Google Play on Android, a fake in tests)."""

    def available(self) -> bool: ...

    async def owned(self, product_id: str) -> bool | None:
        """True/False when the store answered, None when it could not be asked (offline, no store)."""

    async def purchase(self, product_id: str) -> Outcome: ...


# --- purchase gate (purchase logic → app services) -----------------------------------------------------------------

class PurchaseGate(Protocol):
    """May the user prepare one more application? Counting is per job and idempotent."""

    def allowed(self, job_id: str) -> bool: ...

    def record(self, job_id: str) -> None: ...
