# Architektur – Karrierekrake Handy-App (BeeWare/Toga)

Die Handy-App (`src/karrierekrake_app`) nutzt den Kern aus dem Desktop-Stamm (`core`, `search`, `integrations`,
`guenther`) und baut darauf eigene, getrennte Systeme. (`mobile/` ist der alte Flutter-Versuch und wird nicht gebaut.)

## Systemkarte

```
                 app.py  (Toga-App, Einstieg)          __main__.py
                   │  baut Bildschirme, holt Store
        ┌──────────┼──────────────┐
        ▼          ▼              ▼
      ui/        wiring.py      billing/ ──► android/  (einziges Paket mit java/Chaquopy)
  (Toga: Helfer,   │ Kompositionswurzel ohne UI
   screens/,       ├──► services/   Kern der App (kein Toga, keine Adapter)
   texts.py)       ├──► purchase/   Kauf: Gratis-Test, Kaufstand, store.json
        │          ├──► cloud_ai/   Cloud-KI mit Einwilligung (einziger Weg zu core.cloud_ai)
        │          └──► keystore/   API-Schlüssel im App-Ordner
        └──► cloud_ai/, android/ (Links)

  alle ──► contracts.py  (Billing, Outcome, PurchaseGate, CloudAssist – nur Schnittstellen)
  services/, purchase/, cloud_ai/ ──► Desktop-Stamm core/, search/ (gemeinsam mit dem Desktop)
```

| System | Ordner | Einstieg | Konfiguration | Tests |
|---|---|---|---|---|
| Verträge | `contracts.py` | Protokolle `Billing`, `PurchaseGate`, `CloudAssist`, Typ `Outcome` | – | `test_systems.py` |
| Kern (App-Dienste) | `services/` | `AppServices`, `SearchOutcome` | `services/config.json` | `test_systems.py`, `test_app.py` |
| Kauf | `purchase/` | `Purchase`, `StoreConfig`, `load_store_config` | `purchase/store.json` | `test_purchase.py`, `test_systems.py` |
| Store-Adapter | `billing/` | `default_billing`, `FakeBilling`, `NoBilling` | Umgebung `KARRIEREKRAKE_FAKE_BILLING` | `test_purchase.py` |
| Android | `android/` | `is_android`, `make_play_billing`, `open_view` | `android/config.json` | `test_systems.py` |
| Cloud-KI | `cloud_ai/` | `CloudAi`, `consent_given` + Einstellungen | Einstellungen des Kerns (`cloud_ai.json`) | `test_systems.py`, `test_purchase.py` |
| Schlüsselablage | `keystore/` | `install`, `AppFolderKeyring` | – | `test_app.py` |
| Zusammenbau | `wiring.py` | `build_services(data_dir)` | – | `test_systems.py` |
| Oberfläche | `ui/` | Helfer in `ui/__init__.py`, `ui/screens/*`, `ui/texts.py` | `ui/config.json` | `test_app.py`, `test_purchase.py` |
| App | `app.py` | `main()` | – | `test_app.py` |

## Abhängigkeitsregeln (geprüft von `tests_mobile/test_architecture.py`)

1. Ein System nutzt ein anderes nur über dessen Paket-Einstieg (`karrierekrake_app.purchase`, nicht
   `karrierekrake_app.purchase.logic`). Ausnahme: `app.py` baut die Bildschirme aus `ui.screens`.
2. Erlaubt: `services` → nur `contracts` (+ Desktop-Stamm); `purchase`, `cloud_ai`, `keystore`, `android` → nur
   `contracts`; `billing` → `android`; `wiring` → `services`, `purchase`, `cloud_ai`, `keystore`;
   `ui` → `cloud_ai`, `android`; `app` → `ui`, `wiring`, `billing`.
3. Kein Toga in Kern und Adaptern (`contracts`, `services`, `purchase`, `billing`, `cloud_ai`, `keystore`,
   `android`, `wiring`) – sie laufen ohne Fenster und ohne Handy.
4. `java` (Chaquopy) nur in `android/`.
5. `core.cloud_ai` und `core.cover_quality` nur aus `cloud_ai/` (Einwilligung bleibt an einer Stelle).
6. Der Desktop-Stamm (`core`, `search`, `integrations`, `guenther`) importiert weder Toga noch `java` noch die Handy-App.
7. Zahlen und Farben stehen in der `config.json` des Systems, nicht im Code.

## Tests

```
set KARRIEREKRAKE_DATA_DIR=<leerer Temp-Ordner>\data
set KARRIEREKRAKE_MODELS_DIR=<leerer Temp-Ordner>\models
python -m pytest -q -p no:cacheprovider tests_mobile
```

`tests/` ist die Suite des Desktop-Stamms (braucht die Desktop-Pakete, z. B. PySide6) und läuft in Teil-Läufen.
