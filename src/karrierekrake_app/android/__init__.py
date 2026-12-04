"""Android system: everything that talks to the phone through Chaquopy (``java``). Only this package imports
``java``; the rest of the app asks here and gets a plain answer, so it runs unchanged on the computer and in tests.

Public entry:
- ``is_android()`` – running on an Android phone?
- ``make_play_billing(activity)`` – the Google Play store (``contracts.Billing``).
- ``open_view(url, get_activity)`` – open a link through an Android intent; ``None`` when not on Android.
"""
from __future__ import annotations

import sys
from typing import Callable


def is_android() -> bool:
    return hasattr(sys, "getandroidapilevel")


def make_play_billing(activity):
    from karrierekrake_app.android.play_billing import PlayBilling

    return PlayBilling(activity)


def open_view(url: str, get_activity: Callable[[], object]) -> bool | None:
    """Open ``url`` with ACTION_VIEW. None: no Chaquopy here (caller falls back); False: no app for this link."""
    try:
        from java import jclass  # Chaquopy on Android
    except ImportError:
        return None
    try:
        intent_cls, uri = jclass("android.content.Intent"), jclass("android.net.Uri")
        intent = intent_cls(intent_cls.ACTION_VIEW, uri.parse(url))
        intent.addFlags(intent_cls.FLAG_ACTIVITY_NEW_TASK)
        get_activity().startActivity(intent)
        return True
    except Exception:  # noqa: BLE001 - no app for this link on the phone
        return False
