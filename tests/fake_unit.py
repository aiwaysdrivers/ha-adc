"""A minimal T-Box for the tests — the car's side of the end-to-end protocol: its own Ed25519 key, the retained …/e2e/unit, "enrol via car" with a one-time code (the MAC first;
the 5th wrong one drops the code), the data key wrapped for the device, signed results (a remote function: accepted,
then its closing result), key.get (+ rekey), refusals WITHOUT a counter. It is NOT the real T-Box
software."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ed25519, x25519
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from fake_schedules import Schedules

RAW = dict(encoding=serialization.Encoding.Raw, format=serialization.PublicFormat.Raw)
DEFAULT_ALLOW = ["status", "precon.start", "precon.stop", "climate.set"]
SESSION_CMDS = ("precon.start", "hv.topup")                  # accepted first, the closing result later


def b64u(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def compact(obj) -> str:
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=False)


def setup_text(fields: dict) -> str:
    return "ADCS1:" + b64u(compact(fields).encode())


def mosq_line(user: str, acct: dict) -> str:
    """An acct as mosquitto 2.0's password-file line `user:$7$<i>$<base64 salt>$<base64 hash>` (standard base64)."""
    def raw(text: str) -> str:
        return base64.b64encode(base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))).decode()
    return f"{user}:$7${acct['i']}${raw(acct['s'])}${raw(acct['h'])}"


class FakeUnit:
    """`own_logins` = the T-Box asks the server for each device's own login: it announces "acct":true, answers a pairing that carries acct on …/e2e/enrol/<dev>, asks
    `mediator(user, acct) -> (ok, err)` for the device's own login and sends the signed acct notice (held back while
    `hold_notices` is set — `release()` gives them out). Without it acct is ignored, as older T-Box software does."""

    def __init__(self, base: str, secret: bytes | None, role: str = "integration", allow: list | None = None,
                 claimed: bool = True, own_logins: bool = False, mediator=None) -> None:
        self._sk = ed25519.Ed25519PrivateKey.generate()
        self.pub = self._sk.public_key().public_bytes(**RAW).hex()
        self.id = hashlib.sha256(bytes.fromhex(self.pub)).hexdigest()[:16]
        self.base, self.secret, self.role, self.claimed = base, secret, role, claimed
        self.allow = list(DEFAULT_ALLOW if allow is None else allow)
        self.bad = 0
        self.epoch, self.data_key = 1, os.urandom(32)
        self.devices: dict[str, dict] = {}
        self.log: list[str] = []
        self.closing: dict[str, tuple] = {}                  # cmd → (stage, reason, data) of its closing result
        self.own_logins, self.mediator = own_logins, mediator or (lambda user, acct: (True, None))
        self.hold_notices = False
        self.held: list[tuple[str, str]] = []
        self.schedules = Schedules()                         # its own four; also in every state
        self.values: dict = {}                               # what its state says besides them

    # ---- what the unit publishes -----------------------------------------------------------------------------
    @property
    def unit_topic(self) -> str:
        return f"{self.base}/e2e/unit"

    def unit_message(self) -> str:
        return compact({"v": 1, "unit": self.id, "pub": self.pub, **({"acct": True} if self.own_logins else {})})

    def state(self) -> dict:
        """What it publishes on …/state and answers to `status`."""
        return {**self.values, "schedules": self.schedules.block()}

    def rsp(self, dev: str) -> str:
        return f"{self.base}/e2e/rsp/{dev}"

    def enrol_topic(self, dev: str) -> str:
        return f"{self.base}/e2e/enrol/{dev}"

    def user_of(self, dev: str) -> str:
        return f"{self.base.split('/')[2]}.{dev}"

    def _acct_notice(self, dev: str, acct: dict) -> list[tuple[str, str]]:
        """Ask the server's mediator for <owner>.<device>; its answer becomes the signed acct notice on …/e2e/enrol/<dev>."""
        user = self.user_of(dev)
        answer = self.mediator(user, acct)
        if answer is None:                                   # no mediator on the server: nobody answers, no notice
            self.log.append(f"acct {user}: no answer")
            return []
        ok, err = answer
        self.log.append(f"acct {user}: {'ok' if ok else err}")
        notice = (self.enrol_topic(dev), self._signed("acct", {"t": "acct", "unit": self.id, "dev": dev, "user": user,
                                                                "ok": ok, "err": err, "ts": int(time.time() * 1000)}))
        if self.hold_notices:
            self.held.append(notice)
            return []
        return [notice]

    def release(self) -> list[tuple[str, str]]:
        out, self.held = self.held, []
        return out

    def _signed(self, t: str, body: dict) -> str:
        p = compact(body)
        return compact({"t": t, "p": p, "sig": self._sk.sign(p.encode()).hex()})

    def refused(self, dev: str, what: str, why: str, topic: str | None = None) -> tuple[str, str]:
        self.log.append(f"{what} from {dev} refused: {why}")
        return topic or self.rsp(dev), self._signed("refused", {"t": "refused", "unit": self.id, "dev": dev, "what": what,
                                                       "why": why, "ts": int(time.time() * 1000)})

    def key_answer(self, t: str, dev: str, topic: str | None = None) -> tuple[str, str]:
        d = self.devices[dev]
        eph = x25519.X25519PrivateKey.generate()
        eph_pub, agree = eph.public_key().public_bytes(**RAW), bytes.fromhex(d["agree"])
        shared = eph.exchange(x25519.X25519PublicKey.from_public_bytes(agree))
        kek = HKDF(algorithm=hashes.SHA256(), length=32, salt=eph_pub + agree,
                   info=b"oa-e2e/1 wrap" + self.id.encode() + dev.encode()).derive(shared)
        n = os.urandom(12)
        c = AESGCM(kek).encrypt(n, self.data_key, b"oa-e2e/1 dk" + self.epoch.to_bytes(4, "big") + dev.encode())
        body = {"t": t, "unit": self.id, "dev": dev, "role": d["role"], "e": self.epoch,
                "k": hashlib.sha256(self.data_key).hexdigest()[:16],
                "wrap": {"eph": eph_pub.hex(), "n": b64u(n), "c": b64u(c)}, "ts": int(time.time() * 1000)}
        return topic or self.rsp(dev), self._signed(t, body)

    def result(self, dev: str, ctr: int, cmd: str, ok: bool, err: str | None = None,
               topic: str | None = None) -> tuple[str, str]:
        body = {"t": "result", "unit": self.id, "dev": dev, "ctr": ctr, "cmd": cmd, "ok": ok}
        if err:
            body["err"] = err
        body["ts"] = int(time.time() * 1000)
        return topic or self.rsp(dev), self._signed("result", body)

    def engine_result(self, dev: str, ctr: int, cmd: str, stage: str, reason=None, data=None) -> tuple[str, str]:
        return self.rsp(dev), self._signed("result", {
            "t": "result", "unit": self.id, "dev": dev, "ctr": ctr, "cmd": cmd, "ok": stage in ("accepted", "done"),
            "stage": stage, "reason": reason, "data": data, "ts": int(time.time() * 1000)})

    def rekey(self) -> list[tuple[str, str]]:
        """A revocation elsewhere: a new epoch, wrapped for every device."""
        self.epoch, self.data_key = self.epoch + 1, os.urandom(32)
        return [self.key_answer("rekey", dev) for dev in self.devices]

    # ---- one request on …/e2e/req → the answers (topic, payload) -------------------------------------------------
    def handle(self, payload: bytes | str) -> list[tuple[str, str]]:
        m = json.loads(payload)
        t, p = m.get("t", ""), m.get("p", "")
        body = json.loads(p)
        dev = body.get("dev", "")
        if t == "enrol":
            acct = body.get("acct") if self.own_logins else None   # older T-Box software never looks at it
            to = self.enrol_topic(dev) if acct is not None else None
            if not self.claimed:
                return [self.refused(dev, t, "unclaimed", to)]
            if self.secret is None:
                return [self.refused(dev, t, "no_code", to)]
            if not hmac.compare_digest(hmac.new(self.secret, p.encode(), hashlib.sha256).hexdigest(), m.get("mac", "")):
                self.bad += 1
                if self.bad >= 5:
                    self.secret = None
                return [self.refused(dev, t, "mac", to)]
            try:
                ed25519.Ed25519PublicKey.from_public_bytes(bytes.fromhex(body["sign"])).verify(
                    bytes.fromhex(m["sig_dev"]), p.encode())
            except Exception:                                  # noqa: BLE001
                return [self.refused(dev, t, "sig_dev", to)]
            if body.get("unit") != self.id or body.get("via") != "car":
                return [self.refused(dev, t, "unit", to)]
            self.devices[dev] = {"sign": body["sign"], "agree": body["agree"], "name": body["name"], "ctr": 0,
                                 "role": self.role, "acct": acct}
            self.secret = None
            self.log.append(f"enrolled {dev} ({body['name']}) as {self.role}" + (" with acct" if acct else ""))
            return [self.key_answer("enrolled", dev, to)] + (self._acct_notice(dev, acct) if acct is not None else [])
        if t == "cmd":
            d = self.devices.get(dev)
            if d is None:
                return [self.refused(dev, t, "not_enrolled")]
            try:
                ed25519.Ed25519PublicKey.from_public_bytes(bytes.fromhex(d["sign"])).verify(
                    bytes.fromhex(m["sig"]), p.encode())
            except Exception:                                  # noqa: BLE001
                return [self.refused(dev, t, "sig")]
            ctr = body["ctr"]
            if ctr <= d["ctr"]:
                return [self.refused(dev, t, "replay")]
            d["ctr"] = ctr
            cmd = body["cmd"]
            self.log.append(f"{cmd} {compact(body['args'])} by {dev} ctr {ctr}")
            if cmd == "key.get":
                return [self.result(dev, ctr, cmd, True), self.key_answer("rekey", dev)]
            if cmd == "acct.set":
                if not self.own_logins:
                    return [self.result(dev, ctr, cmd, False, "unknown_cmd")]
                d["acct"] = body["args"]
                return [self.result(dev, ctr, cmd, True, topic=self.enrol_topic(dev))] + \
                    self._acct_notice(dev, body["args"])
            if d["role"] == "integration" and cmd not in self.allow:
                return [self.result(dev, ctr, cmd, False, "role")]
            return self.run(dev, ctr, cmd, body["args"])
        return []

    def run(self, dev: str, ctr: int, cmd: str, args: dict) -> list[tuple[str, str]]:
        """What the car does with a command the device may send (tools/realtest/car.py has a car that takes its time)."""
        if cmd == "status":                                    # a read: answered, published nowhere
            return [self.engine_result(dev, ctr, cmd, "done", None, {"state": self.state()})]
        if cmd.startswith("schedule."):
            return [self.engine_result(dev, ctr, cmd, *self.schedules.handle(cmd, args))]
        if cmd in SESSION_CMDS:
            return [self.engine_result(dev, ctr, cmd, "accepted"),
                    self.engine_result(dev, ctr, cmd, *self.closing.get(cmd, ("done", "time_up", None)))]
        return [self.engine_result(dev, ctr, cmd, *self.closing.get(cmd, ("done", "confirmed", None)))]
