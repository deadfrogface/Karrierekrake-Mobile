"""Settings tab: full version (Google Play), cloud AI with the user's own key and consent, pop-ups, archive,
move settings and profile between devices."""
from __future__ import annotations

import toga
from toga.style import Pack

from core import cloud_ai
from core.commercial import mobile_offer
from karrierekrake_app import texts, ui
from karrierekrake_app.ui import t


class SettingsScreen:
    def __init__(self, app, services) -> None:
        self.app = app
        self.services = services
        self.stack = ui.PageStack()
        names = [p.label for p in cloud_ai.PROVIDERS.values()]
        self._ids = list(cloud_ai.PROVIDERS)
        self.provider = toga.Selection(items=[t("Keiner (ohne KI)", "None (no AI)")] + names, style=Pack(height=ui.TOUCH))
        self.key = toga.PasswordInput(placeholder=t("API-Schlüssel", "API key"), style=Pack(height=ui.TOUCH))
        self.model = toga.Selection(items=[], style=Pack(height=ui.TOUCH))
        self.use_cover = ui.switch(t("Für Anschreiben nutzen", "Use for cover letters"))
        self.use_import = ui.switch(t("Für Lebenslauf-Import", "For CV import"))
        self.consent = ui.switch(t("Einverstanden, dass diese Daten an den Anbieter gehen",
                                   "I agree that these data go to the provider"))
        self.consent_state = ui.text("", muted=True)
        self.popups = ui.switch(t("Pop-up bei Antworten", "Pop-up on replies"))
        self.archive_days = toga.NumberInput(min=0, max=365, step=1, style=Pack(height=ui.TOUCH, width=120))
        self.status = ui.text("", muted=True)
        # Full version
        self.purchase_state = ui.text("")
        self.buy_btn = ui.button(t("Vollversion kaufen", "Buy full version"), self.buy, primary=True)
        self.restore_btn = ui.button(t("Käufe wiederherstellen", "Restore purchases"), self.restore)
        self.purchase_box = ui.column(
            ui.heading(t("Vollversion", "Full version")), self.purchase_state, self.buy_btn, self.restore_btn,
            ui.button(t("Desktop gekauft? Code einlösen", "Bought for desktop? Redeem code"), self.show_redeem),
            margin=0)
        self.stack.show(ui.column(
            ui.title(t("Einstellungen", "Settings")),
            self.purchase_box,
            ui.heading(t("KI-Anbieter", "AI provider")),
            ui.warning(t("Auf dem Handy arbeitet Karrierekrake nur mit Cloud-KI und deinem eigenen Schlüssel. "
                         "Bevor etwas gesendet wird, fragt die App dich. Die Prüfung auf erfundene Angaben läuft "
                         "trotzdem hier auf dem Handy.",
                         "On the phone Karrierekrake uses cloud AI only, with your own key. The app asks you "
                         "before anything is sent. The check for invented claims still runs here on the phone.")),
            self.provider, self.key, ui.button(t("Modelle laden", "Load models"), self.load_models), self.model,
            self.use_cover, self.use_import,
            ui.button(t("Was wird gesendet?", "What is sent?"), self.show_cloud_details),
            self.consent, self.consent_state,
            ui.button(t("KI-Einstellungen speichern", "Save AI settings"), self.save_ai, primary=True),
            ui.button(t("Einwilligung widerrufen", "Withdraw consent"), self.revoke_consent),
            ui.heading(t("Bewerbungen", "Applications")), self.popups,
            ui.text(t("Ohne Aktivität archivieren nach (Tagen, 0 = nie)", "Archive without activity after (days, 0 = never)"),
                    muted=True), self.archive_days,
            ui.button(t("Speichern", "Save"), self.save_general),
            ui.heading(t("Gerät wechseln", "Change device")),
            ui.text(t("Überträgt Einstellungen, Profil und Kenntnisse auf ein anderes Gerät (auch zum Computer).",
                      "Moves settings, profile and skills to another device (also to the computer)."), muted=True),
            ui.button(t("Profil exportieren", "Export profile"), self.export_all),
            ui.button(t("Profil importieren …", "Import profile …"), self.import_all),
            ui.heading(t("Datenschutz", "Privacy")),
            ui.text(t(*texts.PRIVACY_DRAFT), muted=True),  # TODO(Text)
            self.status), root=True)
        self.load()
        self.refresh_purchase()

    @property
    def widget(self) -> toga.Widget:
        return self.stack.container

    # --- full version ---------------------------------------------------------------------------------------------
    def refresh_purchase(self) -> None:
        state = self.services.purchase.status()
        config = self.services.purchase.config
        if not state.sales_enabled:
            self.purchase_state.text = ui.wrap(t("Testphase: Alles ist frei, es gibt noch nichts zu kaufen.",
                                                 "Test phase: everything is free, nothing to buy yet."))
        elif state.owned:
            self.purchase_state.text = ui.wrap(t("Vollversion freigeschaltet ✓", "Full version unlocked ✓"))
        else:
            price = f" ({config.suggested_price})" if config.suggested_price else ""
            self.purchase_state.text = ui.wrap(t(
                f"Gratis-Test: noch {state.left} von {state.limit} Bewerbungen. Vollversion als einmaliger Kauf{price}.",
                f"Free trial: {state.left} of {state.limit} applications left. Full version as a one-time purchase{price}."))
        self.buy_btn.enabled = state.limited and self.app_billing_available()
        self.restore_btn.enabled = state.sales_enabled and self.app_billing_available()

    def app_billing_available(self) -> bool:
        billing = getattr(self.app, "billing", None)
        return bool(billing is not None and billing.available())

    def show_purchase(self) -> None:
        while self.stack.depth > 1:
            self.stack.back()
        self.refresh_purchase()

    async def buy(self, _widget=None) -> None:
        self.buy_btn.enabled = False
        outcome = await self.services.purchase.buy(self.app.billing)
        self.status.text = ui.wrap(t(*texts.OUTCOME.get(outcome, texts.OUTCOME["error"])))
        self.refresh_purchase()

    async def restore(self, _widget=None) -> None:
        owned = await self.services.purchase.refresh(self.app.billing)
        self.status.text = ui.wrap(t("Vollversion freigeschaltet ✓", "Full version unlocked ✓") if owned
                                   else t("Kein Kauf gefunden. Gleiches Google-Konto wie beim Kauf?",
                                          "No purchase found. Same Google account as for the purchase?"))
        self.refresh_purchase()

    def redeem_steps(self) -> str:
        return t(mobile_offer.REDEEM_STEPS_DE, mobile_offer.REDEEM_STEPS_EN)

    def request_mailto(self) -> str:
        return mobile_offer.request_mailto(self.services.purchase.config.support_email, source="mobile")

    def show_redeem(self, _widget=None) -> None:
        # TODO(Text): Erklärung zum Promo-Code.
        self.stack.show(ui.column(
            ui.title(t("Desktop gekauft?", "Bought for desktop?")),
            ui.text(t("Wer Karrierekrake für den Computer gekauft hat, bekommt die Handy-App kostenlos: "
                      "Du erhältst einen Google-Play-Code und löst ihn im Play Store ein.",
                      "If you bought Karrierekrake for the computer, the phone app is free: you get a Google Play "
                      "code and redeem it in the Play Store.")),
            ui.heading(t("Noch keinen Code?", "No code yet?")),
            ui.text(t("Am Computer: Einstellungen → Kauf → „Handy-App kostenlos …“. Oder hier eine Mail mit "
                      "Kaufbeleg bzw. Bestellnummer an den Support schreiben.",
                      "On the computer: Settings → Purchase → “Phone app for free …”. Or write a mail with the "
                      "receipt or order number to support here."), muted=True),
            ui.button(t("Code per Mail anfragen", "Request code by mail"), lambda w: ui.open_url(self.request_mailto())),
            ui.heading(t("Code einlösen", "Redeem code")),
            ui.text(self.redeem_steps()),
            ui.button(t("Play Store: Code einlösen", "Play Store: redeem code"),
                      lambda w: ui.open_url(mobile_offer.PLAY_REDEEM_URL)),
            ui.button(t("Käufe wiederherstellen", "Restore purchases"), self.restore),
            ui.button(t("Zurück", "Back"), self.stack.back)))

    # --- cloud AI -------------------------------------------------------------------------------------------------
    def cloud_details(self) -> str:
        provider = self.provider.value if self._provider_id() else t("Cloud-Anbieter", "cloud provider")
        return t(*texts.CLOUD_WHAT).format(provider=provider)

    def show_cloud_details(self, _widget=None) -> None:
        self.stack.show(ui.column(ui.title(t(*texts.CLOUD_TITLE)), ui.text(self.cloud_details()),
                                  ui.button(t("Zurück", "Back"), self.stack.back)))

    def _show_consent_state(self, settings: cloud_ai.CloudAiSettings) -> None:
        agreed = settings.consent_version >= cloud_ai.CONSENT_VERSION
        self.consent_state.text = ui.wrap(t("Einwilligung erteilt – Daten gehen nur an den gewählten Anbieter."
                                            if agreed else "Keine Einwilligung – es geht nichts an eine Cloud-KI.",
                                            "Consent given – data go to the chosen provider only." if agreed
                                            else "No consent – nothing goes to a cloud AI."))

    def load(self) -> None:
        settings = cloud_ai.load_settings()
        if settings.provider in self._ids:
            self.provider.value = cloud_ai.PROVIDERS[settings.provider].label
            if settings.model:
                self.model.items = [settings.model]
                self.model.value = settings.model
        self.use_cover.value, self.use_import.value = settings.use_for_cover, settings.use_for_import
        self.consent.value = settings.consent_version >= cloud_ai.CONSENT_VERSION
        self._show_consent_state(settings)
        config = self.services.load_config()
        self.popups.value = bool(getattr(config.settings, "reply_popups", True))
        self.archive_days.value = int(getattr(config.settings, "archive_after_days", 14))

    def _provider_id(self) -> str:
        labels = [cloud_ai.PROVIDERS[i].label for i in self._ids]
        return self._ids[labels.index(self.provider.value)] if self.provider.value in labels else ""

    async def load_models(self, _widget=None) -> None:
        provider, key = self._provider_id(), (self.key.value or "").strip() or cloud_ai.load_api_key(self._provider_id())
        if not provider or not key:
            self.status.text = t("Bitte Anbieter wählen und Schlüssel eingeben.", "Please choose a provider and enter the key.")
            return
        try:
            models = await ui.in_background(cloud_ai.list_models, provider, key)
        except cloud_ai.CloudAiError as error:
            self.status.text = str(error)
            return
        self.model.items = models
        self.status.text = t(f"{len(models)} Modelle gefunden.", f"{len(models)} models found.")

    def save_ai(self, _widget=None) -> None:
        provider = self._provider_id()
        try:
            if provider and (self.key.value or "").strip():
                cloud_ai.store_api_key(provider, self.key.value)
                self.key.value = ""
        except ValueError:
            self.status.text = t("Der Schlüssel sieht nicht gültig aus.", "The key does not look valid.")
            return
        settings = cloud_ai.CloudAiSettings(
            provider=provider, model=str(self.model.value or "") if provider else "",
            use_for_cover=bool(self.use_cover.value), use_for_import=bool(self.use_import.value),
            consent_version=cloud_ai.CONSENT_VERSION if (self.consent.value and provider) else 0)
        cloud_ai.save_settings(settings)
        self._show_consent_state(settings)
        self.status.text = t("Gespeichert ✓", "Saved ✓")

    def revoke_consent(self, _widget=None) -> None:
        self.services.set_cloud_consent(False)
        self.consent.value = False
        self._show_consent_state(cloud_ai.load_settings())
        self.status.text = ui.wrap(t(*texts.CLOUD_REVOKED))

    # --- general --------------------------------------------------------------------------------------------------
    def save_general(self, _widget=None) -> None:
        config = self.services.load_config()
        config.settings.reply_popups = bool(self.popups.value)
        config.settings.archive_after_days = int(self.archive_days.value or 0)
        self.services.save_config(config)
        self.status.text = t("Gespeichert ✓", "Saved ✓")

    def export_all(self, _widget=None) -> None:
        from core.settings_transfer import export_all

        target = self.services.data_dir / "Karrierekrake_Einstellungen.json"
        export_all(self.services.load_config(), target)
        self.status.text = t(f"Gespeichert: {target}", f"Saved: {target}")

    async def import_all(self, _widget=None) -> None:
        from core.settings_transfer import SettingsImportError, import_all

        path = await self.app.main_window.dialog(toga.OpenFileDialog(t("Datei wählen", "Choose file"), file_types=["json"]))
        if not path:
            return
        try:
            config, applied, skipped, _ = import_all(self.services.load_config(), path)
        except (OSError, ValueError, SettingsImportError):
            self.status.text = t("Diese Datei kann nicht übernommen werden.", "This file cannot be imported.")
            return
        self.services.save_config(config)
        self.load()
        self.status.text = t("Profil und Einstellungen übernommen ✓", "Profile and settings imported ✓")
