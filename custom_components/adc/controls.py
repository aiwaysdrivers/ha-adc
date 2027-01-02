"""The car's controls as Home Assistant entities: the shared precondition settings and one way to send.

The entities (climate, number, select, button) only act when someone uses them — nothing here starts anything on
its own. They send exactly what the `adc.*` actions send (same commands, same local double-tap guard in the client).

What the car allows this Home Assistant is not known here — the T-Box keeps that list. So preconditioning + flash are
enabled by default (every pairing includes them) and the others are created DISABLED: each user enables what their car
has; a command the car does not allow comes back as "refused" (reason "role") in the result sensor.
"""
from __future__ import annotations

from dataclasses import dataclass

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from . import channel, reasons, vehicle
from .client import AdcClient, BrokerError
from .const import DOMAIN

TEMP_MIN, TEMP_MAX, TEMP_STEP, TEMP_DEFAULT = 16.0, 32.0, 0.5, 21.0
MINUTES_MIN, MINUTES_MAX, MINUTES_DEFAULT = 1, 10, 10
SEATS = ("off", "driver", "passenger", "both")

# the precondition gate's words for the refusal message (the same as the precon_status sensor's states)
_GATE_WORDS = {
    "da": {"bereit": "Klar", "fahrzeug_an": "Bilen er tændt", "faehrt": "Kører", "nicht_in_p": "Ikke i P",
           "unbekannt": "Ukendt", "laeuft": "Klimaanlægget kører", "motorhaube_offen": "Motorhjelmen er åben",
           "soc_niedrig": "Lavt batteriniveau", "bms_fehler": "Batterifejl", "nicht_verriegelt": "Bilen er ikke låst"},
    "fr": {
        "bereit": "Prêt", "fahrzeug_an": "Contact mis", "faehrt": "En route", "nicht_in_p": "Hors position P",
        "unbekannt": "Inconnu", "laeuft": "En cours", "motorhaube_offen": "Capot ouvert",
        "soc_niedrig": "Charge trop faible", "bms_fehler": "Défaut de batterie",
        "nicht_verriegelt": "Non verrouillé",
    },
    "nl": {
        "bereit": "Gereed", "fahrzeug_an": "Auto aan", "faehrt": "Rijdt", "nicht_in_p": "Niet in P",
        "unbekannt": "Onbekend", "laeuft": "Actief", "motorhaube_offen": "Motorkap open",
        "soc_niedrig": "Laadniveau te laag", "bms_fehler": "Accustoring",
        "nicht_verriegelt": "Niet vergrendeld",
    },
    "sl": {
        "bereit": "Pripravljeno", "fahrzeug_an": "Vozilo je vklopljeno", "faehrt": "Vožnja",
        "nicht_in_p": "Prestavna ročica ni v položaju P", "unbekannt": "Neznano", "laeuft": "Deluje",
        "motorhaube_offen": "Pokrov motorja je odprt", "soc_niedrig": "Prenizka napolnjenost baterije",
        "bms_fehler": "Okvara baterije", "nicht_verriegelt": "Vozilo ni zaklenjeno",
    },
    "he": {
        "bereit": "מוכן", "fahrzeug_an": "הרכב פועל", "faehrt": "בנסיעה", "nicht_in_p": "לא במצב חניה",
        "unbekannt": "לא ידוע", "laeuft": "פעיל", "motorhaube_offen": "מכסה המנוע פתוח",
        "soc_niedrig": "רמת הטעינה נמוכה מדי", "bms_fehler": "תקלה בסוללה", "nicht_verriegelt": "לא נעול",
    },
    "de": {"bereit": "Bereit", "fahrzeug_an": "Fahrzeug an", "faehrt": "Fährt", "nicht_in_p": "Nicht in P",
           "unbekannt": "Unbekannt", "laeuft": "Läuft", "motorhaube_offen": "Motorhaube offen",
           "soc_niedrig": "Ladestand zu niedrig", "bms_fehler": "Batteriefehler",
           "nicht_verriegelt": "Nicht verriegelt"},
    "en": {"bereit": "Ready", "fahrzeug_an": "Car on", "faehrt": "Driving", "nicht_in_p": "Not in P",
           "unbekannt": "Unknown", "laeuft": "Running", "motorhaube_offen": "Bonnet open",
           "soc_niedrig": "Charge too low", "bms_fehler": "Battery fault", "nicht_verriegelt": "Not locked"},
}


@dataclass
class PreconSettings:
    """What the next precondition start uses — set by the climate (target) and the number/select entities, restored
    by each of them after a restart."""
    target: float = TEMP_DEFAULT
    minutes: int = MINUTES_DEFAULT
    seats: str = "off"
    seat_level: int = 1

    def start_request(self) -> dict:
        req: dict = {"minutes": self.minutes, "climate": self.target}
        if self.seats != "off":
            req["seats"] = {"level": self.seat_level, **seats_of(self.seats)}
        return req


def seats_of(option: str) -> dict[str, bool]:
    """off · driver · passenger · both → {"driver": bool, "passenger": bool}."""
    return {"driver": option in ("driver", "both"), "passenger": option in ("passenger", "both")}


def settings(client: AdcClient) -> PreconSettings:
    """One settings object per car, kept on its client (created on first use)."""
    s = getattr(client, "precon_settings", None)
    if s is None:
        s = client.precon_settings = PreconSettings()
    return s


def gate(client: AdcClient) -> str:
    """The precondition gate right now (precon_status: bereit / laeuft / fahrzeug_an / …; unbekannt without a state)."""
    return vehicle.precon_status(client.vstate) or "unbekannt"


def gate_word(hass: HomeAssistant, status: str) -> str:
    words = _GATE_WORDS.get(reasons.language_code(hass.config.language), _GATE_WORDS["en"])
    return words.get(status, status)


def require_ready(hass: HomeAssistant, client: AdcClient) -> None:
    """Never start a preconditioning the car cannot accept: say why, in HA's language, instead of sending a command that
    fails later."""
    status = gate(client)
    if status != "bereit":
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="precon_not_ready",
                                     translation_placeholders={"status": gate_word(hass, status)})


async def send(client: AdcClient, cmd: str, req: dict) -> str:
    """Translate known errors for both entities and adc.* actions."""
    try:
        return await client.async_send(cmd, req)
    except channel.CommandError as err:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key=err.key,
                                     translation_placeholders=err.placeholders) from err
    except BrokerError as err:
        if err.code is None:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="broker_disconnected") from err
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="publish_failed",
                                 translation_placeholders={"code": str(err.code)}) from err
    except ValueError as err:
        raise ServiceValidationError(f"{cmd}: {err}") from err
    except ConnectionError as err:
        raise HomeAssistantError(f"{cmd}: {err}") from err
