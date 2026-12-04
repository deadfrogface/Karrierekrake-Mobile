"""App services (the phone app's core): data folder, profile, database, search, letters, applications, replies.

Plain Python without any UI or store/cloud code, so it is tested without a phone. Purchase gate and cloud AI come
in from outside (``contracts.PurchaseGate``, ``contracts.CloudAssist``); ``karrierekrake_app.wiring`` puts it together.
Numbers live in ``config.json`` next to this file.
"""
from karrierekrake_app.services.app_services import SETTINGS, AppServices, SearchOutcome

__all__ = ["SETTINGS", "AppServices", "SearchOutcome"]
