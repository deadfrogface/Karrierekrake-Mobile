"""Eigener Kauf der Handy-App (Google Play, Gratis-Test) und Einwilligung vor Cloud-KI – ohne Play-Konto getestet."""
import asyncio
import json
from urllib.parse import unquote

import pytest

from core.models import Job
from karrierekrake_app.billing import FakeBilling, NoBilling, default_billing
from karrierekrake_app.purchase import Purchase, StoreConfig, load_store_config

SALES = StoreConfig(sales_enabled=True, product_id="vollversion", suggested_price="9,99 €", free_applications=3,
                    support_email="hilfe@example.org")


def run(coro):
    return asyncio.run(coro)


def test_shipped_config_keeps_sales_off():
    config = load_store_config()
    assert config.sales_enabled is False and config.product_id == "vollversion"


def test_broken_config_means_alpha(tmp_path):
    path = tmp_path / "store.json"
    path.write_text("{kaputt", encoding="utf-8")
    assert load_store_config(path).sales_enabled is False
    path.write_text(json.dumps({"schema": 1, "sales_enabled": True, "product_id": "../x"}), encoding="utf-8")
    assert load_store_config(path).sales_enabled is False


def test_without_sales_nothing_is_counted_or_locked(tmp_path):
    purchase = Purchase(tmp_path, config=StoreConfig())
    for i in range(10):
        assert purchase.allowed(f"j{i}")
        purchase.record(f"j{i}")
    assert purchase.status().used == 0 and not purchase.status().limited


def test_trial_allows_three_jobs_and_retries(tmp_path):
    purchase = Purchase(tmp_path, config=SALES)
    for job in ("a", "b", "c"):
        assert purchase.allowed(job)
        purchase.record(job)
        purchase.record(job)  # same job twice counts once
    assert purchase.status().used == 3 and purchase.status().left == 0
    assert purchase.allowed("a")  # an already counted job stays open (second try, edit)
    assert not purchase.allowed("d")
    raw = (tmp_path / "commerce" / "trial.json").read_text(encoding="utf-8")
    assert '"a"' not in raw  # only hashes, no job ids


def test_buying_unlocks_and_survives_offline(tmp_path):
    purchase = Purchase(tmp_path, config=SALES)
    for job in ("a", "b", "c"):
        purchase.record(job)
    store = FakeBilling("buy")
    assert run(purchase.buy(store)) == "purchased"
    assert purchase.allowed("d") and purchase.status().owned
    # A new start without network keeps the purchase.
    again = Purchase(tmp_path, config=SALES)
    assert run(again.refresh(FakeBilling("offline"))) is True and again.allowed("e")


def test_cancel_and_pending_do_not_unlock(tmp_path):
    purchase = Purchase(tmp_path, config=SALES)
    assert run(purchase.buy(FakeBilling("cancel"))) == "cancelled"
    assert run(purchase.buy(FakeBilling("pending"))) == "pending"
    assert run(purchase.buy(NoBilling())) == "unavailable"
    assert not purchase.status().owned


def test_restore_finds_promo_code_purchase_and_refund_locks_again(tmp_path):
    purchase = Purchase(tmp_path, config=SALES)
    assert run(purchase.refresh(FakeBilling("owned"))) is True  # e.g. redeemed Play promo code
    assert run(purchase.refresh(FakeBilling("buy"))) is False  # store says: not (any more) owned → refund
    assert not purchase.status().owned


def test_sales_off_never_calls_the_store(tmp_path):
    store = FakeBilling("buy")
    purchase = Purchase(tmp_path, config=StoreConfig())
    assert run(purchase.buy(store)) == "unavailable" and store.calls == []


def test_default_billing_off_the_phone(monkeypatch):
    monkeypatch.delenv("KARRIEREKRAKE_FAKE_BILLING", raising=False)
    assert isinstance(default_billing(None), NoBilling)
    monkeypatch.setenv("KARRIEREKRAKE_FAKE_BILLING", "owned")
    assert isinstance(default_billing(None), FakeBilling)


# --- in the app ----------------------------------------------------------------------------------------------

@pytest.fixture()
def app(tmp_path, monkeypatch):
    from karrierekrake_app.app import Karrierekrake

    monkeypatch.setattr(Karrierekrake, "watch_replies", lambda self: asyncio.sleep(0))
    monkeypatch.setattr(Karrierekrake, "refresh_purchase", lambda self: asyncio.sleep(0))
    monkeypatch.setenv("KARRIEREKRAKE_APP_DATA", str(tmp_path / "data"))
    monkeypatch.setenv("KARRIEREKRAKE_FAKE_BILLING", "buy")
    return Karrierekrake("Karrierekrake", "de.karrierekrake.app")


def _sales_on(app):
    app.services.purchase.config = SALES
    app.pages["settings"].refresh_purchase()


def test_alpha_shows_no_buy_button(app):
    settings = app.pages["settings"]
    assert not settings.buy_btn.enabled and "Testphase" in settings.purchase_state.text


def test_trial_blocks_the_fourth_application_then_purchase_unlocks(app):
    _sales_on(app)
    services = app.services
    for i in range(3):
        job = Job(id=f"j{i}", source="bundesagentur", title="Bürokraft", company="Muster GmbH")
        services.db.upsert_job(job)
        assert services.record_application(job)
    fourth = Job(id="j4", source="bundesagentur", title="Bürokraft", company="Muster GmbH")
    services.db.upsert_job(fourth)
    assert services.record_application(fourth) == ""
    assert services.draft_cover_letter(fourth) == ("", "trial_used")
    settings = app.pages["settings"]
    settings.refresh_purchase()
    assert settings.buy_btn.enabled and "noch 0 von 3" in settings.purchase_state.text
    run(settings.buy())
    assert services.purchase.status().owned and services.record_application(fourth)
    assert "freigeschaltet" in settings.purchase_state.text and not settings.buy_btn.enabled


def test_redeem_page_explains_and_links_the_request(app):
    _sales_on(app)
    settings = app.pages["settings"]
    settings.show_redeem()
    assert settings.stack.depth == 2
    assert "Geschenkcode einlösen" in settings.redeem_steps()
    mail = settings.request_mailto()
    assert mail.startswith("mailto:hilfe@example.org") and "Handy-App" in unquote(mail)
    settings.show_purchase()
    assert settings.stack.depth == 1


def test_cloud_needs_consent_before_anything_is_sent_and_can_be_withdrawn(app):
    from core import cloud_ai

    services = app.services
    assert services.cloud_state("cover") == "off"
    cloud_ai.store_api_key("openai", "sk-test-123")
    cloud_ai.save_settings(cloud_ai.CloudAiSettings(provider="openai", model="gpt-test", use_for_cover=True))
    assert services.cloud_state("cover") == "needs_consent"
    assert cloud_ai.active_settings("cover") is None  # no consent → the core sends nothing
    services.set_cloud_consent(True)
    assert services.cloud_state("cover") == "on" and cloud_ai.active_settings("cover") is not None
    settings = app.pages["settings"]
    settings.revoke_consent()
    assert services.cloud_state("cover") == "needs_consent" and cloud_ai.active_settings("cover") is None
    assert "nichts" in settings.consent_state.text
    assert cloud_ai.load_api_key("openai") == "sk-test-123"  # withdrawing consent does not lose the key


def test_consent_text_names_what_is_sent(app):
    settings = app.pages["settings"]
    text = settings.cloud_details()
    for word in ("Stellenanzeige", "Lebenslauf", "widerrufen", "außerhalb der EU"):
        assert word in text


def test_draft_asks_for_consent_first(app, monkeypatch):
    from core import cloud_ai

    cloud_ai.store_api_key("openai", "sk-test-123")
    cloud_ai.save_settings(cloud_ai.CloudAiSettings(provider="openai", model="gpt-test", use_for_cover=True))
    jobs = app.pages["jobs"]
    asked = []

    async def fake_dialog(dialog):
        asked.append(type(dialog).__name__)
        return False  # user says no

    monkeypatch.setattr(app.main_window, "dialog", fake_dialog)
    assert run(jobs.ask_cloud_consent()) is False
    assert asked == ["ConfirmDialog"] and app.services.cloud_state("cover") == "needs_consent"
