"""Texte für Einwilligung, Kauf und Datenschutz in der Handy-App.

TODO(Text): Alles hier ist ein sachlicher Entwurf. Finale Texte (Einwilligung, Datenschutz, Store) schreibt der
Nutzer; juristisch prüfen lassen, bevor der Verkauf startet.
"""
from __future__ import annotations

# --- Cloud-KI: was das Handy sendet (Grundlage der Einwilligung) -----------------------------------------------
# Wer etwas daran ändert, was gesendet wird, erhöht core.cloud_ai.CONSENT_VERSION: dann fragt die App erneut.

CLOUD_TITLE = ("Daten an die Cloud-KI senden?", "Send data to the cloud AI?")

CLOUD_WHAT = (
    "Die Handy-App rechnet nicht selbst, sondern nutzt eine Cloud-KI mit deinem eigenen Schlüssel.\n\n"
    "Gesendet wird an den gewählten Anbieter ({provider}):\n"
    "• Für Anschreiben: Name, Wunschberuf, Kenntnisse, Sprachen, Stationen aus deinem Profil und der Text "
    "der Stellenanzeige.\n"
    "• Für den Lebenslauf-Import: der Text deines Lebenslaufs (mit Kontaktdaten).\n\n"
    "Nicht gesendet: Passwörter, Schlüssel anderer Dienste, deine Bewerbungsliste, Mails.\n"
    "Der Anbieter sitzt oft außerhalb der EU und hat eigene Datenschutzregeln. Karrierekrake selbst speichert "
    "nichts auf eigenen Servern. Die Prüfung auf erfundene Angaben läuft auf dem Handy.\n\n"
    "Du kannst die Einwilligung jederzeit unter Einstellungen → KI-Anbieter widerrufen.",
    "The phone app does not compute itself; it uses a cloud AI with your own key.\n\n"
    "Sent to the chosen provider ({provider}):\n"
    "• For cover letters: name, wished job, skills, languages, positions from your profile and the job ad text.\n"
    "• For CV import: the text of your CV (with contact details).\n\n"
    "Not sent: passwords, keys of other services, your application list, mails.\n"
    "The provider is often outside the EU and has its own privacy rules. Karrierekrake itself stores nothing on "
    "its own servers. The check for invented claims runs on the phone.\n\n"
    "You can withdraw this consent at any time under Settings → AI provider.",
)

CLOUD_AGREE = ("Einverstanden, senden", "Agree, send")
CLOUD_REVOKED = ("Einwilligung widerrufen. Es geht nichts mehr an die Cloud-KI.",
                 "Consent withdrawn. Nothing is sent to the cloud AI any more.")

PRIVACY_DRAFT = (
    "Datenschutz (Entwurf): Karrierekrake speichert Profil, Bewerbungen und Einstellungen nur auf diesem Handy. "
    "Nur wenn du eine Cloud-KI einrichtest und einwilligst, gehen die oben genannten Daten an diesen Anbieter. "
    "Käufe wickelt Google Play ab; Karrierekrake erhält dabei keine Zahlungsdaten.",
    "Privacy (draft): Karrierekrake keeps profile, applications and settings on this phone only. "
    "Only if you set up a cloud AI and agree do the data named above go to that provider. "
    "Google Play handles purchases; Karrierekrake receives no payment details.",
)

# --- Kauf -------------------------------------------------------------------------------------------------------

TRIAL_USED = (
    "Dein Gratis-Test ist aufgebraucht ({limit} Bewerbungen). Mit der Vollversion bereitest du beliebig viele "
    "Bewerbungen vor. Hast du Karrierekrake für den Computer gekauft? Dann ist die Handy-App für dich kostenlos.",
    "Your free trial is used up ({limit} applications). The full version lets you prepare as many applications "
    "as you like. Bought Karrierekrake for the computer? Then the phone app is free for you.",
)

OUTCOME = {
    "purchased": ("Danke! Die Vollversion ist freigeschaltet.", "Thank you! The full version is unlocked."),
    "already_owned": ("Die Vollversion ist schon gekauft und jetzt freigeschaltet.",
                      "The full version was already bought and is unlocked now."),
    "pending": ("Die Zahlung ist noch nicht abgeschlossen. Die Vollversion wird frei, sobald Google Play sie "
                "bestätigt.", "The payment is not complete yet. The full version unlocks once Google Play confirms it."),
    "cancelled": ("Kauf abgebrochen.", "Purchase cancelled."),
    "unavailable": ("Google Play ist gerade nicht erreichbar.", "Google Play is not available right now."),
    "error": ("Der Kauf hat nicht geklappt. Es wurde nichts abgebucht, wenn Google Play nichts bestätigt hat.",
              "The purchase did not work. Nothing is charged unless Google Play confirms it."),
}
