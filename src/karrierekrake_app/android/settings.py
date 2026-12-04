"""The Android adapter's own settings (``config.json`` next to this file)."""
from __future__ import annotations

import json
from pathlib import Path

CONFIG = Path(__file__).with_name("config.json")
SETTINGS: dict = json.loads(CONFIG.read_text(encoding="utf-8"))
