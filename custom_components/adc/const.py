"""Constants for the ADC (AiwaysDriversCommunity) integration."""
DOMAIN = "adc"

CONF_OWNER = "owner"
CONF_VEHICLE = "vehicle"
CONF_HMAC_KEY = "hmac_key"
CONF_MODE = "mode"
CONF_SETUP = "setup"        # the short code / ADCS1 / OAE1 text (flow input only, never stored)
CONF_UNIT = "unit"          # the T-Box id (16 hex)
CONF_DEVICE = "device"      # e2e.Device.state(): this Home Assistant's keys on that T-Box (SECRET)
CONF_CLIENT_ID = "client_id"  # a private random MQTT client id, never the device id (see e2e.new_client_id)
CONF_OWN_LOGIN = "own_login"  # pending: {"password", "acct"} of the login the server has not confirmed yet (SECRET)
MODE_HMAC = "hmac"
MODE_E2E = "e2e"

DEFAULT_HOST = "aiwaysdrivers.org"
DEFAULT_PORT = 8884
DEFAULT_VEHICLE = "u5"
DEFAULT_NAME = "Aiways U5"

UNIT_WAIT_S = 8             # the retained …/e2e/unit arrives right after the SUBACK
ENROL_WAIT_S = 30           # the T-Box normally answers an enrolment within a few seconds
ACCT_WAIT_S = 45            # then the server makes this device's own login, and the T-Box passes the notice on
ACCT_FALLBACK_S = 15        # …when the setup string carries a full account: then pair on it and let the client ask again
ACCT_RETRY_S = 6 * 3600     # while the own login is pending: ask again (the T-Box gives a request up after 10 min)
RESULT_WAIT_S = 30          # no answer at all within this ⇒ the result stays "sent" with a reason
PENDING_KEEP_S = 30 * 60    # a preconditioning reports its end up to 10 min (+ stop retries) after the start
MIN_INTERVAL_S = 5          # local double-tap guard for actuations; stops are never held back
ASK_AFTER_S = 60            # opening the page asks the car once for its state when its last report is older than this
BODY_S = 8                  # a flash or the horn is over within this (the T-Box waits up to 5 s for the lamps) and keeps it busy

# the short code: the server gives the car's pairing text for it ONCE (gate.py)
GATE_PAIR_FETCH_URL = "https://aiwaysdrivers.org/gate/v1/pair/fetch"
GATE_TIMEOUT_S = 15
# position sharing (off · parked · track): the retained …/pos comes right after the SUBACK when it is on — nothing
# within this ⇒ "off" (see client._pos_check)
POS_WAIT_S = 30
ISSUE_POSITION_OFF = "position_off_{}"    # .format(entry_id): the repair "position sharing is off"
ISSUE_RESET_PENDING = "reset_pending_{}"  # .format(entry_id): the repair "a reset of the connected services was requested"
ISSUE_LOGIN_REFUSED = "login_refused_{}"  # .format(entry_id): the repair "the server refuses this Home Assistant's login"
ISSUE_CAR_LEFT = "car_left_{}"            # .format(entry_id): the repair "the car reset its connected services" (it left)
# our own login refused (bad user name or password / not authorized) this long IN A ROW ⇒ that repair: after a reset, a
# release or a sale the server removes this device's login with the car's — a passing server hiccup must not show it
LOGIN_GONE_S = 10 * 60

SIGNAL_RESULT = f"{DOMAIN}_result_{{}}_{{}}"   # .format(entry_id, kind)
SIGNAL_CONNECTION = f"{DOMAIN}_connection_{{}}"  # .format(entry_id)
SIGNAL_STATE = f"{DOMAIN}_state_{{}}"  # .format(entry_id): the car's own state / availability changed
SIGNAL_POSITION = f"{DOMAIN}_position_{{}}"  # .format(entry_id): the decrypted position or None
SIGNAL_PAGE = f"{DOMAIN}_page_{{}}"  # .format(entry_id): schedules, 12 V warning, paint or the next start's settings changed
