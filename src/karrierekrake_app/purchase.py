"""Vollversion der Handy-App: eigener Kauf über Google Play, mit Gratis-Test.

- Solange ``sales_enabled`` in ``store.json`` aus ist (Alpha), gibt es keine Grenze und keinen Kaufknopf.
- Mit Verkauf: drei Bewerbungen sind gratis (Anschreiben erstellen oder als beworben speichern, gezählt je Stelle,
  ohne personenbezogene Daten: nur gehashte Job-IDs, wie am Desktop in core/commercial/trial.py).
  Danach braucht das die Vollversion (In-App-Kauf ``vollversion``).
- Käufer der Desktop-Version bekommen einen Google-Play-Promo-Code (core/commercial/mobile_offer.py) und lösen ihn
  im Play Store ein; danach meldet Google Play den Kauf ganz normal.
- Der Kaufstand wird in ``purchase.json`` gemerkt, damit die App offline weiß, dass gekauft wurde; beim Start und
  bei „Käufe wiederherstellen“ fragt sie Google Play erneut.
"""
from __future__ import annotations

import json
import os
import tempfile
import threading
from dataclasses import dataclass
from pathlib import Path

from core.commercial.trial import _key, _load, _save
from core.models import utc_now_iso
from karrierekrake_app.contracts import Billing, Outcome

STORE_CONFIG = Path(__file__).with_name("store.json")
_LOCK = threading.Lock()


@dataclass(frozen=True)
class StoreConfig:
    sales_enabled: bool = False
    product_id: str = "vollversion"
    suggested_price: str = ""
    free_applications: int = 3
    support_email: str = ""


def load_store_config(path: Path | None = None) -> StoreConfig:
    """Broken or missing config → Alpha behaviour (nothing locked)."""
    try:
        raw = json.loads((path or STORE_CONFIG).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return StoreConfig()
    if not isinstance(raw, dict) or raw.get("schema") != 1:
        return StoreConfig()
    product = str(raw.get("product_id") or "vollversion")
    if not product.replace("_", "").replace(".", "").isalnum() or not product[:1].isalnum():
        return StoreConfig()
    try:
        free = max(0, min(50, int(raw.get("free_applications", 3))))
    except (TypeError, ValueError):
        free = 3
    return StoreConfig(sales_enabled=raw.get("sales_enabled") is True, product_id=product,
                       suggested_price=str(raw.get("suggested_price") or ""), free_applications=free,
                       support_email=str(raw.get("support_email") or ""))


@dataclass(frozen=True)
class PurchaseStatus:
    sales_enabled: bool
    owned: bool
    used: int
    limit: int

    @property
    def limited(self) -> bool:
        return self.sales_enabled and not self.owned

    @property
    def left(self) -> int:
        return max(0, self.limit - self.used) if self.limited else self.limit


class Purchase:
    def __init__(self, data_dir: str | Path, *, config: StoreConfig | None = None) -> None:
        self.data_dir = Path(data_dir)
        self.config = config or load_store_config()
        self.state_path = self.data_dir / "purchase.json"
        self.trial_path = self.data_dir / "commerce" / "trial.json"

    # --- state ------------------------------------------------------------------------------------------------
    def _owned(self) -> bool:
        try:
            data = json.loads(self.state_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return False
        return isinstance(data, dict) and data.get("owned") is True and data.get("product") == self.config.product_id

    def _set_owned(self, owned: bool) -> None:
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".purchase-", dir=self.state_path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump({"schema": 1, "product": self.config.product_id, "owned": owned,
                           "checked_at": utc_now_iso()}, handle)
            os.replace(tmp, self.state_path)
        finally:
            Path(tmp).unlink(missing_ok=True)

    def status(self) -> PurchaseStatus:
        return PurchaseStatus(sales_enabled=self.config.sales_enabled, owned=self._owned(),
                              used=len(_load(self.trial_path)), limit=self.config.free_applications)

    # --- trial ------------------------------------------------------------------------------------------------
    def allowed(self, job_id: str) -> bool:
        """May the user prepare/record an application for this job? A job already counted stays allowed."""
        state = self.status()
        if not state.limited:
            return True
        return _key(job_id) in _load(self.trial_path) or state.used < state.limit

    def record(self, job_id: str) -> None:
        """Count one application (idempotent per job); only while the trial applies."""
        if not self.status().limited:
            return
        with _LOCK:
            used = _load(self.trial_path)
            key = _key(job_id)
            if key not in used:
                _save(self.trial_path, used + [key])

    # --- store ------------------------------------------------------------------------------------------------
    async def refresh(self, billing: Billing) -> bool:
        """Ask the store whether the full version is owned (start, „Käufe wiederherstellen“). Offline: keep state."""
        if not self.config.sales_enabled or not billing.available():
            return self._owned()
        owned = await billing.owned(self.config.product_id)
        if owned is not None:
            self._set_owned(owned)
        return self._owned()

    async def buy(self, billing: Billing) -> Outcome:
        if not self.config.sales_enabled:
            return "unavailable"
        if not billing.available():
            return "unavailable"
        outcome = await billing.purchase(self.config.product_id)
        if outcome in ("purchased", "already_owned"):
            self._set_owned(True)
        return outcome
