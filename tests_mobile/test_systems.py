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


# --- app services (core) ----------------------------------------------------------------------------------------

class _Gate:
    def __init__(self, free: int) -> None:
        self.free, self.used = free, []

    def allowed(self, job_id: str) -> bool:
        return job_id in self.used or len(self.used) < self.free

    def record(self, job_id: str) -> None:
        if job_id not in self.used:
            self.used.append(job_id)


class _Cloud:
    def __init__(self, text: str = "") -> None:
        self.text, self.consent = text, None

    def state(self, task: str = "cover") -> str:
        return "on" if self.text else "off"

    def provider_label(self) -> str:
        return "Test-KI"

    def set_consent(self, agreed: bool) -> None:
        self.consent = agreed

    def refine_cover(self, job, config) -> str:
        return self.text


def test_services_work_with_any_gate_and_cloud(tmp_path):
    from core.models import Job
    from karrierekrake_app.services import AppServices

    gate, cloud = _Gate(free=1), _Cloud()
    services = AppServices(tmp_path / "data", purchase=gate, cloud=cloud)
    first, second = (Job(id=i, source="bundesagentur", title="Bürokraft", company="Muster GmbH") for i in ("a", "b"))
    for job in (first, second):
        services.db.upsert_job(job)
    assert services.record_application(first) and services.record_application(second) == ""
    assert services.draft_cover_letter(second) == ("", "trial_used") and gate.used == ["a"]
    services.set_cloud_consent(True)
    assert cloud.consent is True and services.cloud_state() == "off" and services.cloud_provider_label() == "Test-KI"


def test_services_numbers_come_from_their_config():
    from karrierekrake_app.services import SETTINGS

    assert SETTINGS["search_max_results"] == 40 and SETTINGS["search_default_radius_km"] == 25
    assert SETTINGS["fit_lines_max"] == 8 and SETTINGS["cover_letter_max_chars"] == 20000


def test_services_load_without_toga_store_or_cloud_adapter():
    code = (f"import sys; sys.path[:0] = [{str(ROOT / 'src')!r}, {str(ROOT)!r}]; import karrierekrake_app.services; "
            "print(sorted(m for m in sys.modules if m.split('.')[0] in ('toga', 'java') or m.startswith("
            "('karrierekrake_app.purchase', 'karrierekrake_app.billing', 'karrierekrake_app.cloud_ai', "
            "'karrierekrake_app.android', 'karrierekrake_app.keystore', 'karrierekrake_app.ui'))))")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "[]"


def test_wiring_builds_the_real_systems(tmp_path):
    from karrierekrake_app.cloud_ai import CloudAi
    from karrierekrake_app.purchase import Purchase
    from karrierekrake_app.wiring import build_services

    services = build_services(tmp_path / "data")
    assert isinstance(services.purchase, Purchase) and isinstance(services.cloud, CloudAi)
    import keyring

    assert type(keyring.get_keyring()).__name__ == "AppFolderKeyring"


# --- UI ---------------------------------------------------------------------------------------------------------

def test_ui_sizes_and_colours_come_from_its_config():
    from karrierekrake_app import ui

    assert ui.TOUCH == 48 and ui.WRAP == 38 and ui.TEAL == "#18A999"
    assert ui.open_url("http://example.org") is False  # only https:// and mailto: links are opened
