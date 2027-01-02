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
        "no_values": "Bilen sender ingen data lige nu", "no_session": "Klimaanlægget kører ikke",
        "not_sent": "Ikke sendt – prøv igen",
    },
    "fr": {
        "not_locked": "Véhicule non verrouillé", "not_armed": "Alarme pas encore activée",
        "closure_open": "Une porte ou le hayon est ouvert", "window_not_closed": "Une vitre n’est pas fermée",
        "bcm_refused": "Commande refusée par le véhicule",
        "not_confirmed": "Commande non acceptée par le véhicule – souvent parce qu’il n’est pas verrouillé",
        "not_confirmed_locked": "Commande non acceptée par le véhicule",
        "not_confirmed_unlocked": "Commande non acceptée par le véhicule – déverrouillé au dernier relevé",
        "start_failed": "Commande de démarrage non envoyée – réessayez", "step_failed": "Échec d’une étape",
        "lost_sight": "Plus de données du véhicule – état inconnu", "no_answer": "Aucune réponse du véhicule",
        "role": "Home Assistant n’est pas autorisé à effectuer cette action",
        "rate_limited": "Trop de commandes – réessayez plus tard", "busy": "T-Box occupée",
        "e2e_required": "Home Assistant doit être appairé à nouveau",
        "not_enabled": "Fonction non activée sur cette T-Box", "DriverOn": "Contact mis",
        "SessionActive": "Déjà en cours", "NotInPark": "Hors position P", "Moving": "En route",
        "BonnetOpen": "Capot ouvert", "HvSocLow": "Charge trop faible", "Fault": "Défaut du véhicule",
        "DcdcLvLow": "Tension de la batterie 12 V trop faible",
        "no_values": "Le véhicule n’envoie pas de données en ce moment", "no_session": "Aucun préconditionnement en cours",
        "not_sent": "Commande non envoyée – réessayez",
    },
    "nl": {
        "not_locked": "Auto niet vergrendeld", "not_armed": "Alarm nog niet ingeschakeld",
        "closure_open": "Een portier of de achterklep staat open",
        "window_not_closed": "Een raam is niet gesloten", "bcm_refused": "Geweigerd door de auto",
        "not_confirmed": "Auto heeft de opdracht niet geaccepteerd – vaak is de auto niet vergrendeld",
        "not_confirmed_locked": "Auto heeft de opdracht niet geaccepteerd",
        "not_confirmed_unlocked": "Auto heeft de opdracht niet geaccepteerd – laatst bekende status was ontgrendeld",
        "start_failed": "Startopdracht niet verzonden – probeer het opnieuw",
        "step_failed": "Een stap is mislukt", "lost_sight": "Geen gegevens meer van de auto – status onbekend",
        "no_answer": "Geen antwoord van de auto", "role": "Home Assistant heeft geen toestemming",
        "rate_limited": "Te veel opdrachten – probeer het later opnieuw", "busy": "T-Box bezig",
        "e2e_required": "Home Assistant moet opnieuw worden gekoppeld",
        "not_enabled": "Niet ingeschakeld op deze T-Box", "DriverOn": "Auto aan", "SessionActive": "Al actief",
        "NotInPark": "Niet in P", "Moving": "Rijdt", "BonnetOpen": "Motorkap open",
        "HvSocLow": "Laadniveau te laag", "Fault": "Storing in de auto", "DcdcLvLow": "12V-spanning te laag",
        "no_values": "De auto stuurt nu geen gegevens", "no_session": "De klimaatregeling is niet actief",
        "not_sent": "Niet verzonden – probeer het opnieuw",
    },
    "sl": {
        "not_locked": "Vozilo ni zaklenjeno", "not_armed": "Alarm še ni aktiviran",
        "closure_open": "Odprta so vrata vozila ali prtljažnika", "window_not_closed": "Eno od oken ni zaprto",
        "bcm_refused": "Vozilo je zavrnilo ukaz",
        "not_confirmed": "Vozilo ni sprejelo ukaza – pogosto zato, ker ni zaklenjeno",
        "not_confirmed_locked": "Vozilo ni sprejelo ukaza",
        "not_confirmed_unlocked": "Vozilo ni sprejelo ukaza – ob zadnji posodobitvi je bilo odklenjeno",
        "start_failed": "Ukaz za zagon ni bil poslan – poskusite znova",
        "step_failed": "Eden od korakov ni uspel",
        "lost_sight": "Vozilo ne pošilja več podatkov – stanje ni znano", "no_answer": "Vozilo se ne odziva",
        "role": "Home Assistant nima dovoljenja", "rate_limited": "Preveč ukazov – poskusite znova pozneje",
        "busy": "Enota T-Box je zasedena", "e2e_required": "Home Assistant je treba znova seznaniti",
        "not_enabled": "Na tej enoti T-Box ni omogočeno", "DriverOn": "Vozilo je vklopljeno",
        "SessionActive": "Že deluje", "NotInPark": "Prestavna ročica ni v položaju P", "Moving": "Vožnja",
        "BonnetOpen": "Pokrov motorja je odprt", "HvSocLow": "Prenizka napolnjenost baterije",
        "Fault": "Napaka na vozilu", "DcdcLvLow": "Prenizka napetost 12-voltnega akumulatorja",
        "no_values": "Vozilo trenutno ne pošilja podatkov", "no_session": "Predklimatizacija ne deluje",
        "not_sent": "Ukaz ni bil poslan – poskusite znova",
    },
    "he": {
        "not_locked": "הרכב אינו נעול", "not_armed": "מערכת האזעקה טרם נדרכה",
        "closure_open": "דלת או דלת תא המטען פתוחה", "window_not_closed": "אחד החלונות אינו סגור",
        "bcm_refused": "הרכב דחה את הפקודה",
        "not_confirmed": "הרכב לא קיבל את הפקודה. לעיתים קרובות הסיבה היא שהרכב אינו נעול",
        "not_confirmed_locked": "הרכב לא קיבל את הפקודה",
        "not_confirmed_unlocked": "הרכב לא קיבל את הפקודה. בעדכון האחרון הרכב לא היה נעול",
        "start_failed": "פקודת ההפעלה לא נשלחה. נסו שוב", "step_failed": "אחד השלבים נכשל",
        "lost_sight": "הנתונים מהרכב הפסיקו להגיע ומצבו לא ידוע", "no_answer": "אין תשובה מהרכב",
        "role": "אין ל־Home Assistant הרשאה לפעולה זו",
        "rate_limited": "נשלחו יותר מדי פקודות. נסו שוב מאוחר יותר", "busy": "ה־T-Box עסוק",
        "e2e_required": "יש לצמד מחדש את Home Assistant", "not_enabled": "הפעולה אינה מופעלת ב־T-Box הזה",
        "DriverOn": "הרכב פועל", "SessionActive": "כבר פועל", "NotInPark": "לא במצב חניה", "Moving": "בנסיעה",
        "BonnetOpen": "מכסה המנוע פתוח", "HvSocLow": "רמת הטעינה נמוכה מדי", "Fault": "תקלה ברכב",
        "DcdcLvLow": "מתח מצבר 12 וולט נמוך מדי",
        "no_values": "הרכב אינו שולח נתונים כרגע", "no_session": "המיזוג מראש אינו פועל",
        "not_sent": "הפקודה לא נשלחה. נסו שוב",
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
        "no_values": "Das Auto liefert gerade keine Werte",
        "no_session": "Es läuft keine Vorklimatisierung",
        "not_sent": "Nicht gesendet – bitte erneut versuchen",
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
        "no_values": "The car sends no values right now",
        "no_session": "No preconditioning is running",
        "not_sent": "Not sent – please try again",
        "role": "Not allowed for Home Assistant",
        "rate_limited": "Too many commands – try again later",
        "busy": "T-Box busy",
        "e2e_required": "Home Assistant must be paired again",
        "not_enabled": "Not enabled on this T-Box",
        "DriverOn": "Car on", "SessionActive": "Already running", "NotInPark": "Not in P", "Moving": "Driving",
        "BonnetOpen": "Bonnet open", "HvSocLow": "Charge too low", "Fault": "Fault on the car",
        "DcdcLvLow": "12 V too low",
    },
}


# the T-Box's own words for things that are the same to whoever reads them
_SAME = {"no": "no_values", "UnknownValue": "no_values", "Stale": "no_values", "not_started": "busy", "queue_full": "busy",
         "mcu_not_ready": "busy", "not_enrolled": "e2e_required"}


def language_code(language: str | None) -> str:
    """Use the base language for regional variants such as da-DK."""
    return (language or "en").lower().replace("_", "-").split("-", 1)[0]


def _key(reason: str) -> str:
    """`refused: Fault("x", 1)` → Fault · `refused: no fresh A,B` → no_values · `lost_sight: MaxTime` → lost_sight ·
    `busy_hold` → busy · else as it is."""
    head, _, tail = reason.partition(": ")
    if head in ("refused", "not_permitted") and tail:
        head = tail.split("(")[0].split(" ")[0]
    if head.startswith("busy"):
        return "busy"
    if reason.startswith("no answer within"):
        return "no_answer"
    return _SAME.get(head, head)


def key(result: dict, unlocked: bool | None = None) -> str | None:
    """Which reason an unsuccessful result has: a key of _TEXT, or the T-Box's own word when it is not listed; None for a
    success or an answer still to come. The page has its own text for each key, in the language of whoever looks at it.
    `unlocked` = the last known lock state (None = unknown), only used for a precondition start the car did not confirm."""
    reason = result.get("reason")
    if result.get("result") not in ("failed", "refused") and not (result.get("result") == "sent" and reason):
        return None
    if not reason:
        return None
    found = _key(str(reason))
    if found == "not_confirmed":
        if result.get("cmd") != "precon.start" or unlocked is False:
            return "not_confirmed_locked"         # the lock is no explanation here
        if unlocked:
            return "not_confirmed_unlocked"
    return found


def text(result: dict, language: str | None, unlocked: bool | None = None) -> str | None:
    """The same in words, in this language; English where there are none."""
    if (found := key(result, unlocked)) is None:
        return None
    words = _TEXT.get(language_code(language), _TEXT["en"])
    out = words.get(found, str(result["reason"]))
    if found == "bcm_refused" and result.get("bcm_fail_text"):
        out += f": {result['bcm_fail_text']}"
    return out
