"""The device side of the T-Box's end-to-end protocol, free of Home Assistant imports so it is tested on its own.

* the setup string `ADCS1:` and the car's QR text `OAE1:` — broker login, T-Box id, one-time code (Crockford base32);
* this device's keys: Ed25519 to sign, X25519 to receive the data key;
* the enrolment: the device's public keys, authenticated with the one-time code (HMAC) and the device's own signature;
* commands signed by the device with a strictly rising counter; answers signed by the T-Box;
* the data key wrapped for this device (X25519 + HKDF-SHA256 + AES-256-GCM) and the position encrypted with it.
"unit" = the T-Box. Its id is the start of the SHA-256 of its public key, so a wrong key on the broker is noticed.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import secrets
import time
import unicodedata

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ed25519, x25519
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

SETUP_PREFIX = "ADCS1:"
SETUP_ROLES = ("owner", "driver", "integration", "viewer")
CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
CHECK_SYMBOLS = CROCKFORD + "*~$=U"
_RAW = dict(encoding=serialization.Encoding.Raw, format=serialization.PublicFormat.Raw)


class E2EError(Exception):
    """A refusal on the device side (bad string, bad signature, wrong unit …); the text is shown to the user."""


def b64u(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def unb64u(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def compact(obj) -> str:
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=False)


def now_ms() -> int:
    return int(time.time() * 1000)


# ---- codes -------------------------------------------------------------------------------------------------
def code_parse(text: str) -> bytes | None:
    """The typed code → its 10 bytes, or None for a typo (refused HERE: it never costs one of the unit's 5 attempts)."""
    t = text.upper().replace("-", "").replace(" ", "").translate(str.maketrans("ILO", "110"))
    if len(t) != 17 or any(c not in CROCKFORD for c in t[:16]) or t[16] not in CHECK_SYMBOLS:
        return None
    n = 0
    for c in t[:16]:
        n = (n << 5) | CROCKFORD.index(c)
    if n % 37 != CHECK_SYMBOLS.index(t[16]):
        return None
    return n.to_bytes(10, "big")


def code_text(secret: bytes) -> str:
    n = int.from_bytes(secret, "big")
    s = "".join(CROCKFORD[(n >> (75 - 5 * i)) & 31] for i in range(16))
    return "-".join(s[i:i + 4] for i in range(0, 16, 4)) + "-" + CHECK_SYMBOLS[n % 37]


# ---- the setup string ---------------------------------------------------------------------------------------
def setup_parse(text: str, now: int | None = None) -> dict:
    """Return the normalized fields of an ADCS1 string or raise E2EError(<an error code>)."""
    now = now_ms() if now is None else now
    t = text.strip()
    if t.startswith(ENROL_QR_PREFIX):                          # the head unit's "Add a device" QR → the same ADCS1
        t = setup_from_oae1(t)
    if not t.startswith(SETUP_PREFIX):
        raise E2EError("prefix")
    body = t[len(SETUP_PREFIX):]
    if not body or not re.fullmatch(r"[A-Za-z0-9_-]+", body) or len(body) % 4 == 1:
        raise E2EError("base64")
    try:
        raw = unb64u(body)
        if b64u(raw) != body:                                   # non-canonical trailing bits
            raise E2EError("base64")

        def no_dupes(pairs):
            if len({k for k, _ in pairs}) != len(pairs):
                raise ValueError("duplicate key")
            return dict(pairs)

        j = json.loads(raw.decode("utf-8"), object_pairs_hook=no_dupes)
    except (ValueError, UnicodeDecodeError) as err:
        raise E2EError("json") from err
    if not isinstance(j, dict):
        raise E2EError("json")
    if j.get("v") != 1:
        raise E2EError("version")
    out: dict = {}
    for key, pat, maxlen in (("h", r"[A-Za-z0-9.-]+", 253), ("u", r"[\x21-\x7e]+", 128),
                             ("pw", r"[\x21-\x7e]+", 128), ("o", r"[A-Za-z0-9_-]+", 64)):
        v = j.get(key)
        if not (isinstance(v, str) and 0 < len(v) <= maxlen and re.fullmatch(pat, v)):
            raise E2EError("field:" + key)
        out[key] = v
    port = j.get("p")
    if not isinstance(port, int) or isinstance(port, bool) or not 1 <= port <= 65535:
        raise E2EError("field:p")
    out["p"] = port
    unit = j.get("i")
    if not isinstance(unit, str) or not re.fullmatch(r"[0-9A-Fa-f]{16}", unit):
        raise E2EError("field:i")
    out["i"] = unit.lower()
    code = j.get("k")
    if not isinstance(code, str):
        raise E2EError("field:k")
    secret = code_parse(code)
    if secret is None:
        raise E2EError("code")
    out["k"] = code_text(secret)
    out["secret"] = secret.hex()
    exp = j.get("x", 0)
    if not isinstance(exp, int) or isinstance(exp, bool) or exp < 0:
        raise E2EError("field:x")
    if exp and now > exp:
        raise E2EError("expired")
    out["x"] = exp
    if "t" in j:
        tb = j["t"]
        if not isinstance(tb, str) or not re.fullmatch(r"oa/v1/" + re.escape(out["o"]) + r"/[A-Za-z0-9_-]+", tb):
            raise E2EError("field:t")
        out["t"] = tb
    if "r" in j:
        if j["r"] not in SETUP_ROLES:
            raise E2EError("field:r")
        out["r"] = j["r"]
    return out


ENROL_QR_PREFIX = "OAE1:"


def setup_text(fields: dict) -> str:
    """`ADCS1:` + base64url (no padding) of the compact JSON."""
    return SETUP_PREFIX + b64u(compact(fields).encode())


def setup_from_oae1(text: str) -> str:
    """The head unit's "Add a device" QR text (`OAE1:`) → the SAME secret as an ADCS1 string.
    h/p/pw from b, u = the enrol login from t, o from t, i = SHA-256(unit pub)[0..8], k = the code of c, x = exp, t, r.
    Refuses an OAE1 without b.pw (a T-Box the server does not know yet)."""
    t = text.strip()
    if not t.startswith(ENROL_QR_PREFIX):
        raise E2EError("prefix")
    try:
        q = json.loads(unb64u(t[len(ENROL_QR_PREFIX):]).decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as err:
        raise E2EError("json") from err
    if not isinstance(q, dict) or q.get("v") != 1:
        raise E2EError("version")
    b, base = q.get("b"), q.get("t")
    if not isinstance(b, dict) or not isinstance(base, str) or not re.fullmatch(r"oa/v1/[A-Za-z0-9_-]+/[A-Za-z0-9_-]+", base):
        raise E2EError("field:t")
    if not b.get("pw"):
        raise E2EError("no_enrol_login")
    try:
        pub, secret = bytes.fromhex(q["u"]), unb64u(q["c"])
    except (KeyError, ValueError, TypeError) as err:
        raise E2EError("field:u") from err
    if len(pub) != 32:
        raise E2EError("field:u")
    fields = {"v": 1, "h": b.get("h"), "p": b.get("p"), "u": enrol_user(base), "pw": b["pw"], "o": base.split("/")[2],
              "i": unit_id_of(pub.hex()), "k": code_text(secret), "x": int(q.get("exp", 0)), "t": base}
    if q.get("r") in SETUP_ROLES:
        fields["r"] = q["r"]
    return setup_text(fields)


# ---- the device's own broker login ----------------------------------------------------------------
ACCT_ITERATIONS = 101       # mosquitto's default; the password has 144 random bits, iterations add nothing


def new_password() -> str:
    """A broker password = 18 random bytes, base64url (24 characters)."""
    return b64u(secrets.token_bytes(18))


def new_client_id() -> str:
    """A PRIVATE MQTT client id — 16 random bytes, hex; never the device id (others can learn that one, and a second
    CONNECT with the same client id takes the first one over)."""
    return secrets.token_hex(16)


def acct_of(password: str, salt: bytes | None = None, iterations: int = ACCT_ITERATIONS) -> dict:
    """What the device sends instead of its broker password — PBKDF2-HMAC-SHA512 = mosquitto 2.0's `$7$` entry."""
    salt = secrets.token_bytes(12) if salt is None else salt
    return {"i": iterations, "s": b64u(salt),
            "h": b64u(hashlib.pbkdf2_hmac("sha512", password.encode(), salt, iterations, 64))}


def enrol_user(base: str) -> str:
    """The car's enrol-only login, from its topic base oa/v1/<o>/<v>."""
    _, _, o, v = base.split("/")
    return f"{o}-{v}.enrol"


def setup_base(read: dict) -> str | None:
    """`t`; else derived from u = <o>-<v>.enrol with the string's o; None = a full account (then a search over
    oa/v1/<o>/+/e2e/unit)."""
    if "t" in read:
        return read["t"]
    o, u = read["o"], read["u"]
    pre, suf = o + "-", ".enrol"
    if u.startswith(pre) and u.endswith(suf) and re.fullmatch(r"[A-Za-z0-9_-]+", u[len(pre):-len(suf)] or "!"):
        return f"oa/v1/{o}/{u[len(pre):-len(suf)]}"
    return None


# ---- the unit -----------------------------------------------------------------------------------------------------
def unit_id_of(unit_pub_hex: str) -> str:
    return hashlib.sha256(bytes.fromhex(unit_pub_hex)).hexdigest()[:16]


def check_unit_topic(payload: bytes | str, unit_id: str) -> str:
    """A retained …/e2e/unit message → the unit's public key, refused unless it IS the confirmed unit id."""
    u = json.loads(payload)
    if not isinstance(u, dict) or u.get("unit") != unit_id or unit_id_of(u.get("pub", "")) != unit_id:
        raise E2EError("the broker's unit key does not belong to that T-Box ID")
    return u["pub"]


def verify(unit_pub_hex: str, msg: dict) -> dict:
    """The unit's Ed25519 signature over the exact bytes of `p` FIRST, then `p` parsed."""
    try:
        ed25519.Ed25519PublicKey.from_public_bytes(bytes.fromhex(unit_pub_hex)).verify(
            bytes.fromhex(msg["sig"]), msg["p"].encode())
    except Exception as err:                                   # noqa: BLE001 — any failure = not from that unit
        raise E2EError("an answer that is NOT signed by the unit") from err
    body = json.loads(msg["p"])
    if not isinstance(body, dict):
        raise E2EError("a signed answer that is not an object")
    return body


def device_name(text: str) -> str:
    """What this device calls itself towards the unit: 1-32 printable ASCII characters. Umlauts spelled out."""
    t = text.translate(str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue", "ß": "ss"}))
    t = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode()
    t = "".join(c for c in t if " " <= c <= "~").strip()[:32].strip()
    return t or "Home Assistant"


def result_view(body: dict) -> dict:
    """A verified `result` → the result sensors' vocabulary, the same as the HMAC mode's evt answers: `result` =
    the engine's stage (a key-manager result has none: ok → done, else refused), `reason` = the engine's reason or the
    unit's `err` (e.g. role), `cmd`, `ctr`, `ts_ms`, and the engine's `data` fields alongside."""
    data = body.get("data")
    out = dict(data) if isinstance(data, dict) else {}
    out.update(result=body.get("stage") or ("done" if body.get("ok") else "refused"),
               reason=body.get("reason") or body.get("err"), cmd=body.get("cmd"), ctr=body.get("ctr"),
               ts_ms=body.get("ts"))
    return out


# ---- the device ---------------------------------------------------------------------------------------------------
class Device:
    """One enrolled (or enrolling) device on one unit: its keys, role, counter and the unwrapped data key."""

    def __init__(self, *, unit_pub: str, base: str, dev: str, name: str, sign_priv: str, agree_priv: str,
                 role: str | None = None, epoch: int = 0, data_key: str | None = None, ctr: int = 0) -> None:
        self.unit_pub, self.unit_id, self.base = unit_pub, unit_id_of(unit_pub), base
        self.dev, self.name, self.role, self.epoch, self.data_key, self.ctr = dev, name, role, epoch, data_key, ctr
        self._sign = ed25519.Ed25519PrivateKey.from_private_bytes(bytes.fromhex(sign_priv))
        self._agree = x25519.X25519PrivateKey.from_private_bytes(bytes.fromhex(agree_priv))
        self.sign_priv, self.agree_priv = sign_priv, agree_priv

    @classmethod
    def new(cls, unit_pub: str, base: str, name: str) -> "Device":
        sign, agree = ed25519.Ed25519PrivateKey.generate(), x25519.X25519PrivateKey.generate()
        raw = lambda k: k.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw,  # noqa: E731
                                        serialization.NoEncryption()).hex()
        return cls(unit_pub=unit_pub, base=base, dev=secrets.token_hex(8), name=name, sign_priv=raw(sign),
                   agree_priv=raw(agree))

    def state(self) -> dict:
        """What the HA config entry keeps (SECRET: the private keys and the data key)."""
        return {"unit_pub": self.unit_pub, "base": self.base, "dev": self.dev, "name": self.name, "role": self.role,
                "epoch": self.epoch, "data_key": self.data_key, "ctr": self.ctr,
                "sign_priv": self.sign_priv, "agree_priv": self.agree_priv}

    @property
    def sign_pub(self) -> str:
        return self._sign.public_key().public_bytes(**_RAW).hex()

    @property
    def agree_pub(self) -> str:
        return self._agree.public_key().public_bytes(**_RAW).hex()

    @property
    def req_topic(self) -> str:
        return f"{self.base}/e2e/req"

    @property
    def rsp_topic(self) -> str:
        return f"{self.base}/e2e/rsp/{self.dev}"

    @property
    def enrol_topic(self) -> str:
        """The pairing answers (enrolled / refused / acct notices) of a device that sent an acct."""
        return f"{self.base}/e2e/enrol/{self.dev}"

    @property
    def user(self) -> str:
        """This device's own broker login, made by the server after the pairing."""
        return f"{self.base.split('/')[2]}.{self.dev}"

    def enrol_car(self, secret: bytes, ts: int | None = None, acct: dict | None = None) -> str:
        """Enrol with a code from the car (or from an owner's app) — the role comes from the code. With `acct` (the hash of this device's chosen broker password) the unit asks the server for the device's own
        login, and every pairing answer comes on enrol_topic instead of rsp_topic."""
        body = {"t": "enrol", "unit": self.unit_id, "dev": self.dev, "name": self.name, "sign": self.sign_pub,
                "agree": self.agree_pub, "via": "car"}
        if acct is not None:
            body["acct"] = acct
        body["ts"] = now_ms() if ts is None else ts
        p = compact(body)
        return compact({"t": "enrol", "p": p, "mac": hmac.new(secret, p.encode(), hashlib.sha256).hexdigest(),
                        "sig_dev": self._sign.sign(p.encode()).hex()})

    def next_ctr(self, now: int | None = None) -> int:
        """Per device, strictly increasing; persist BEFORE sending (the caller saves state())."""
        self.ctr = max(self.ctr + 1, now_ms() if now is None else now)
        return self.ctr

    def command(self, cmd: str, args: dict, ctr: int, ts: int | None = None) -> str:
        p = compact({"t": "cmd", "unit": self.unit_id, "dev": self.dev, "ctr": ctr,
                     "ts": now_ms() if ts is None else ts, "cmd": cmd, "args": args})
        return compact({"t": "cmd", "p": p, "sig": self._sign.sign(p.encode()).hex()})

    def answer(self, msg: dict) -> dict:
        """One message from …/e2e/rsp/<dev>, verified; enrolled/claimed/rekey also unwrap the data key into self.
        Fields this version does not know are ignored."""
        body = verify(self.unit_pub, msg)
        if body.get("unit") != self.unit_id or body.get("dev") != self.dev:
            raise E2EError("an answer for another unit or device")
        if body.get("t") in ("enrolled", "claimed", "rekey"):
            try:
                key, epoch = self.unwrap(body), int(body["e"])
            except E2EError:
                raise
            except Exception as err:                           # noqa: BLE001 — a wrap that does not open
                raise E2EError("the wrapped data key does not open with this device's key") from err
            self.data_key, self.epoch = key.hex(), epoch
            self.role = body.get("role", self.role)
        return body

    def unwrap(self, body: dict) -> bytes:
        """X25519 with the ephemeral key → HKDF → AES-256-GCM; the key id must match."""
        w = body["wrap"]
        eph = bytes.fromhex(w["eph"])
        shared = self._agree.exchange(x25519.X25519PublicKey.from_public_bytes(eph))
        kek = HKDF(algorithm=hashes.SHA256(), length=32, salt=eph + bytes.fromhex(self.agree_pub),
                   info=b"oa-e2e/1 wrap" + self.unit_id.encode() + self.dev.encode()).derive(shared)
        aad = b"oa-e2e/1 dk" + int(body["e"]).to_bytes(4, "big") + self.dev.encode()
        key = AESGCM(kek).decrypt(unb64u(w["n"]), unb64u(w["c"]), aad)
        if hashlib.sha256(key).hexdigest()[:16] != body["k"]:
            raise E2EError("the unwrapped key does not match its key id")
        return key

    def position(self, envelope: dict) -> dict | None:
        """The encrypted position → its plaintext, or None for another epoch (revoked / not yet rekeyed)."""
        if not self.data_key or envelope.get("e") != self.epoch:
            return None
        aad = b"oa-e2e/1 pos" + self.unit_id.encode() + int(envelope["e"]).to_bytes(4, "big")
        plain = AESGCM(bytes.fromhex(self.data_key)).decrypt(unb64u(envelope["n"]), unb64u(envelope["c"]), aad)
        return json.loads(plain)
