"""Each system of the phone app on its own: works through its public entry, without the others or Toga."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _loaded_after_import(module: str) -> set[str]:
    code = (f"import sys; sys.path[:0] = [{str(ROOT / 'src')!r}, {str(ROOT)!r}]; import {module}; "
            "print(' '.join(sorted({m.split('.')[0] for m in sys.modules})))")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    return set(out.stdout.split())


# --- Android + billing ------------------------------------------------------------------------------------------

def test_android_is_a_plain_answer_off_the_phone():
    from karrierekrake_app import android

    assert android.is_android() is False
    assert android.open_view("https://example.org", lambda: None) is None  # no Chaquopy → caller falls back


def test_android_settings_come_from_its_config():
    from karrierekrake_app.android import play_billing

    assert play_billing.TIMEOUT == 20


def test_billing_adapters_meet_the_contract():
    import asyncio

    from karrierekrake_app.billing import FakeBilling, NoBilling

    for store in (FakeBilling("buy"), NoBilling()):
        assert callable(store.available) and asyncio.iscoroutinefunction(store.purchase)
    assert asyncio.run(NoBilling().owned("vollversion")) is None


def test_billing_loads_without_toga_or_chaquopy():
    loaded = _loaded_after_import("karrierekrake_app.billing")
    assert not loaded & {"toga", "java"}


# --- purchase --------------------------------------------------------------------------------------------------

def test_purchase_keeps_its_switch_in_its_own_folder():
    from karrierekrake_app import purchase

    assert purchase.STORE_CONFIG.parent.name == "purchase" and purchase.STORE_CONFIG.is_file()


def test_purchase_is_a_gate_for_the_app_services(tmp_path):
    from karrierekrake_app.contracts import PurchaseGate
    from karrierekrake_app.purchase import Purchase, StoreConfig

    gate: PurchaseGate = Purchase(tmp_path, config=StoreConfig())
    assert gate.allowed("j1") and gate.record("j1") is None


def test_purchase_loads_without_toga_or_store_adapters():
    loaded = _loaded_after_import("karrierekrake_app.purchase")
    assert not loaded & {"toga", "java"}
    code = (f"import sys; sys.path[:0] = [{str(ROOT / 'src')!r}, {str(ROOT)!r}]; import karrierekrake_app.purchase; "
            "print('karrierekrake_app.billing' in sys.modules, 'karrierekrake_app.android' in sys.modules)")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert out.stdout.split() == ["False", "False"]


# --- cloud AI ---------------------------------------------------------------------------------------------------

def test_cloud_ai_needs_key_model_and_consent(tmp_path, monkeypatch):
    monkeypatch.setenv("KARRIEREKRAKE_DATA_DIR", str(tmp_path))
    from karrierekrake_app import keystore

    keystore.install(tmp_path)
    from karrierekrake_app import cloud_ai

    cloud = cloud_ai.CloudAi()
    assert cloud.state("cover") == "off" and cloud.provider_label() == "" and cloud.refine_cover(None, None) == ""
    cloud_ai.store_api_key("openai", "sk-test-123")
    cloud_ai.save_settings(cloud_ai.CloudAiSettings(provider="openai", model="gpt-test", use_for_cover=True))
    assert cloud.state("cover") == "needs_consent" and cloud.state("import") == "off"
    assert cloud.refine_cover(None, None) == ""  # no consent → nothing is sent
    cloud.set_consent(True)
    assert cloud.state("cover") == "on" and cloud_ai.consent_given(cloud_ai.load_settings())
    assert cloud.provider_label() == cloud_ai.PROVIDERS["openai"].label
    cloud.set_consent(False)
    assert cloud.state("cover") == "needs_consent" and cloud_ai.load_api_key("openai") == "sk-test-123"


def test_cloud_ai_loads_without_toga():
    assert "toga" not in _loaded_after_import("karrierekrake_app.cloud_ai")
