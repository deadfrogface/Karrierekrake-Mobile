# Handy-App: Kauf und Cloud-KI

Stand 02.12.2026. Entscheidungen stehen im DFF-Studios-Gedächtnis (Projekt „Karrierekrake Mobile“).

## Kauf (Google Play)

- Einmaliger In-App-Kauf `vollversion`, Preis in der Play Console (Vorschlag 9,99 €). Kein Abo, kein eigener Lizenzserver.
- Gratis-Test: 3 Bewerbungen (Anschreiben erstellen oder „Als beworben speichern“, je Stelle gezählt, nur Hashes).
- Schalter: `src/karrierekrake_app/purchase/store.json` → `sales_enabled` (aus = Alpha, alles frei, kein Kaufknopf).
- Code: `contracts.py` (Schnittstelle `Billing`), `android/play_billing.py` (`PlayBilling`), `billing/` (`FakeBilling` für Tests und `briefcase dev`
  mit `KARRIEREKRAKE_FAKE_BILLING=buy|owned|cancel|pending|offline`), `purchase/` (Test und Kaufstand, `store.json`).
- Android-Abhängigkeit: `com.android.billingclient:billing:7.1.1` (pyproject.toml).

### Was nur der Anbieter tun kann (vor dem Verkauf)

1. Play Console: App anlegen, In-App-Produkt `vollversion` (einmalig) anlegen und aktivieren, Preis setzen.
2. Lizenztester eintragen und einen Testkauf auf einem echten Handy machen (der Python-Teil von `PlayBilling`
   ist nur ohne Gerät getestet).
3. Support-Adresse in `store.json` (`support_email`) und am Desktop in `config/commercial_release.json` eintragen.
4. Danach `sales_enabled` auf `true` setzen.

## Desktop-Käufer: Handy-App kostenlos

- Desktop: Einstellungen → Kauf → „Handy-App kostenlos …“ (nur mit gültiger Vollversion) öffnet eine Mail an
  den Support mit Bestellnummer und Lizenz-ID.
- Handy: Einstellungen → „Desktop gekauft? Code einlösen“ erklärt das Einlösen und öffnet dieselbe Anfrage.
- Der Anbieter prüft den Kauf und schickt einen Promo-Code aus der Play Console (Monetarisieren → Promo-Codes;
  Google begrenzt die Anzahl pro Quartal). Eingelöst wird im Play Store; die App sieht den Kauf über
  „Käufe wiederherstellen“ bzw. beim nächsten Start.

## Cloud-KI (einzige KI am Handy)

- Lokale Modelle gibt es am Handy nicht. Cloud-KI nur mit eigenem Schlüssel und Einwilligung.
- Vor der ersten Übertragung fragt die App (Dialog mit Liste der gesendeten Daten, `ui/texts.py` → `CLOUD_WHAT`).
  Ohne Ja geht nichts raus; das Anschreiben bleibt das geprüfte Grundgerüst aus dem Profil.
- Widerruf: Einstellungen → „Einwilligung widerrufen“ (sofort, Schlüssel bleibt gespeichert).
- Ändert sich, was gesendet wird: `core.cloud_ai.CONSENT_VERSION` erhöhen, dann fragt die App erneut.

## Datenschutztext (Entwurf)

TODO(Text): Finale Fassung schreibt der Nutzer, juristisch prüfen lassen.

> Karrierekrake speichert Profil, Bewerbungen und Einstellungen nur auf deinem Handy. Es gibt keinen
> Karrierekrake-Server. Wenn du eine Cloud-KI einrichtest und einwilligst, sendet die App für Anschreiben
> Name, Wunschberuf, Kenntnisse, Sprachen, Stationen und den Text der Stellenanzeige, für den Lebenslauf-Import
> den Lebenslauftext an den von dir gewählten Anbieter (xAI, OpenAI, Anthropic oder Moonshot). Dafür nutzt du
> deinen eigenen Schlüssel; es gelten die Datenschutzbestimmungen des Anbieters, oft mit Verarbeitung außerhalb
> der EU. Du kannst die Einwilligung jederzeit in den Einstellungen widerrufen. Käufe wickelt Google Play ab;
> Karrierekrake erhält keine Zahlungsdaten. Für einen Promo-Code als Desktop-Käufer schreibst du selbst eine
> Mail an den Support; dabei verarbeiten wir deine Mailadresse und den Kaufnachweis nur für diese Anfrage.
