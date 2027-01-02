"""Why a command did not succeed, in words: the unit's `reason` → a short text in Home Assistant's language.

A reason not listed here is shown as the T-Box sent it — never hidden, never guessed. Older T-Box software says only
`not_confirmed` when the car does not take a start: then the last known lock state is named next to it, as what it is (the
last known state), not as the cause.
"""
from __future__ import annotations

_TEXT = {
    "da": {
        "not_locked": "Bilen er ikke låst",
        "not_armed": "Alarmen er endnu ikke aktiveret",
        "closure_open": "En dør eller bagklappen er åben",
        "window_not_closed": "En rude er ikke lukket",
        "bcm_refused": "Bilen afviste kommandoen",
        "not_confirmed": "Bilen accepterede ikke kommandoen – det skyldes ofte, at den ikke er låst",
        "not_confirmed_locked": "Bilen accepterede ikke kommandoen",
        "not_confirmed_unlocked": "Bilen accepterede ikke kommandoen – den var ulåst ved seneste opdatering",
        "start_failed": "Startkommandoen blev ikke sendt – prøv igen",
        "step_failed": "Et trin mislykkedes",
        "lost_sight": "Der kommer ikke længere data fra bilen – status er ukendt",
        "no_answer": "Intet svar fra bilen",
        "role": "Home Assistant har ikke tilladelse",
        "rate_limited": "For mange kommandoer – prøv igen senere",
        "busy": "Bilens T-Box er optaget",
        "e2e_required": "Home Assistant skal parres igen",
        "not_enabled": "Ikke aktiveret på denne T-Box",
        "DriverOn": "Bilen er tændt", "SessionActive": "Allerede i gang", "NotInPark": "Ikke i P", "Moving": "Kører",
        "BonnetOpen": "Motorhjelmen er åben", "HvSocLow": "Lavt batteriniveau", "Fault": "Fejl på bilen",
        "DcdcLvLow": "Spændingen på 12 V-batteriet er for lav",
    },
    "de": {
        "not_locked": "Auto nicht verriegelt",
        "not_armed": "Alarmanlage noch nicht scharf",
        "closure_open": "Tür oder Heckklappe offen",
        "window_not_closed": "Fenster nicht geschlossen",
        "bcm_refused": "Vom Auto abgelehnt",
        "not_confirmed": "Vom Auto nicht angenommen – oft nicht verriegelt",
        "not_confirmed_locked": "Vom Auto nicht angenommen",
        "not_confirmed_unlocked": "Vom Auto nicht angenommen – zuletzt entriegelt",
        "start_failed": "Start nicht gesendet – bitte erneut versuchen",
        "step_failed": "Ein Schritt ist fehlgeschlagen",
        "lost_sight": "Keine Werte vom Auto mehr – Zustand unbekannt",
        "no_answer": "Keine Antwort vom Auto",
        "role": "Für Home Assistant nicht freigegeben",
        "rate_limited": "Zu viele Befehle – später erneut versuchen",
        "busy": "T-Box beschäftigt",
        "e2e_required": "Home Assistant muss neu gekoppelt werden",
        "not_enabled": "Auf dieser T-Box nicht freigegeben",
        "DriverOn": "Fahrzeug an", "SessionActive": "Läuft bereits", "NotInPark": "Nicht in P", "Moving": "Fährt",
        "BonnetOpen": "Motorhaube offen", "HvSocLow": "Ladestand zu niedrig", "Fault": "Störung am Auto",
        "DcdcLvLow": "12-V-Spannung zu niedrig",
    },
    "en": {
        "not_locked": "Car not locked",
        "not_armed": "Alarm not armed yet",
        "closure_open": "A door or the tailgate is open",
        "window_not_closed": "A window is not closed",
        "bcm_refused": "Refused by the car",
        "not_confirmed": "Not accepted by the car – often not locked",
        "not_confirmed_locked": "Not accepted by the car",
        "not_confirmed_unlocked": "Not accepted by the car – last seen unlocked",
        "start_failed": "Start not sent – please try again",
        "step_failed": "A step failed",
        "lost_sight": "No more values from the car – state unknown",
        "no_answer": "No answer from the car",
        "role": "Not allowed for Home Assistant",
        "rate_limited": "Too many commands – try again later",
        "busy": "T-Box busy",
        "e2e_required": "Home Assistant must be paired again",
        "not_enabled": "Not enabled on this T-Box",
        "DriverOn": "Car on", "SessionActive": "Already running", "NotInPark": "Not in P", "Moving": "Driving",
        "BonnetOpen": "Bonnet open", "HvSocLow": "SoC too low", "Fault": "Fault on the car",
        "DcdcLvLow": "12 V too low",
    },
}


def language_code(language: str | None) -> str:
    """Use the base language for regional variants such as da-DK."""
    return (language or "en").lower().replace("_", "-").split("-", 1)[0]


def _key(reason: str) -> str:
    """`refused: Fault("x", 1)` → Fault · `lost_sight: MaxTime` → lost_sight · `busy_hold` → busy · else as it is."""
    head, _, tail = reason.partition(": ")
    if head in ("refused", "not_permitted") and tail:
        return tail.split("(")[0].split(" ")[0]
    if head.startswith("busy"):
        return "busy"
    if reason.startswith("no answer within"):
        return "no_answer"
    return head


def text(result: dict, language: str | None, unlocked: bool | None = None) -> str | None:
    """The reason of an unsuccessful result; None for a success or an answer still to come. `unlocked` = the last
    known lock state (None = unknown), only used for a precondition start the car did not confirm."""
    reason = result.get("reason")
    if result.get("result") not in ("failed", "refused") and not (result.get("result") == "sent" and reason):
        return None
    if not reason:
        return None
    words = _TEXT.get(language_code(language), _TEXT["en"])
    key = _key(str(reason))
    if key == "not_confirmed":
        if result.get("cmd") != "precon.start" or unlocked is False:
            key = "not_confirmed_locked"          # the lock is no explanation here
        elif unlocked:
            key = "not_confirmed_unlocked"
    out = words.get(key, str(reason))
    if key == "bcm_refused" and result.get("bcm_fail_text"):
        out += f": {result['bcm_fail_text']}"
    return out
