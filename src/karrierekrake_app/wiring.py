"""Composition root without UI: builds the app services and plugs in the systems they need.

Only here do the core (``services``), the purchase system, the cloud-AI adapter and the key store meet.
"""
from __future__ import annotations

from pathlib import Path

from karrierekrake_app import keystore
from karrierekrake_app.cloud_ai import CloudAi
from karrierekrake_app.purchase import Purchase
from karrierekrake_app.services import AppServices


def build_services(data_dir: str | Path) -> AppServices:
    data = Path(data_dir)
    services = AppServices(data, purchase=Purchase(data), cloud=CloudAi())
    keystore.install(services.data_dir)  # API keys go into the app's private folder, never into settings files
    return services
