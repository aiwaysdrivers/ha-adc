"""Offline checks of channel.py: the signed envelope, the counter, the key and what validate() accepts and refuses.
Run: python3 tests/test_channel.py"""
import hashlib
import hmac
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "custom_components", "adc"))
import channel                                  # noqa: E402

KEY = bytes(range(32))                          # a test key, never a real one
fails = 0


def check(name, ok):
    global fails
    print(("ok   " if ok else "FAIL ") + name)
    fails += 0 if ok else 1


# 1. envelope = HMAC-SHA-256 of the compact JSON, a newline, the JSON
rid, payload = channel.envelope(KEY, "precon.start", {"minutes": 10, "climate": 21}, ctr=1792500000123,
                                now_ms=1792500000000, rid="h0123abcd")
body = json.dumps({"v": 1, "id": "h0123abcd", "ts": 1792500000000, "ctr": 1792500000123, "cmd": "precon.start",
                   "args": {"minutes": 10, "climate": 21}}, separators=(",", ":"))
check("envelope: MAC over exactly these bytes",
      payload == (hmac.new(KEY, body.encode(), hashlib.sha256).hexdigest() + "\n" + body).encode())
mac, js = payload.split(b"\n", 1)
check("mac is 64 lowercase hex", len(mac) == 64 and mac == mac.lower())
check("body round-trips", json.loads(js)["cmd"] == "precon.start" and json.loads(js)["v"] == 1)

# 2. counter
check("ctr = now when ahead", channel.next_ctr(5, now_ms=1000) == 1000)
check("ctr = last+1 when the clock lags", channel.next_ctr(5000, now_ms=1000) == 5001)

# 3. key
check("key: 64 hex ok", channel.parse_key("ab" * 32) == bytes([0xAB]) * 32)
for bad in ("ab" * 16, "zz" * 32, ""):
    try:
        channel.parse_key(bad)
        check(f"key {bad[:6]!r} refused", False)
    except ValueError:
        check(f"key {bad[:6]!r} refused", True)

# 4. validation: accept / refuse
good = [("precon.start", {"minutes": 10, "climate": 21}, {"minutes": 10, "climate": 21}),
        ("precon.start", {"minutes": 1, "climate": 16.5}, {"minutes": 1, "climate": 16.5}),
        ("precon.start", {"minutes": 5, "climate": "keep"}, {"minutes": 5, "climate": "keep"}),
        ("precon.start", {"minutes": 5, "seats": {"level": 2, "driver": True}},
         {"minutes": 5, "seats": {"level": 2, "driver": True, "passenger": False}}),
        ("climate.set", {"setpoint": 22.5}, {"setpoint": 22.5}),
        ("hv.topup", {"minutes": 30}, {"minutes": 30}),
        ("precon.stop", {}, {}), ("flash", {}, {}), ("horn", {}, {}), ("status", {}, {})]
for cmd, req, want in good:
    try:
        got = channel.validate(cmd, req)
        check(f"accept {cmd} {req}", got == want)
    except ValueError as e:
        check(f"accept {cmd} {req} ({e})", False)
bad = [("precon.start", {"minutes": 11, "climate": 21}), ("precon.start", {"minutes": 0, "climate": 21}),
       ("precon.start", {"minutes": 10, "climate": 33}), ("precon.start", {"minutes": 10, "climate": 21.3}),
       ("precon.start", {"minutes": 10}), ("precon.start", {"minutes": True, "climate": 21}),
       ("climate.set", {"setpoint": 15.5}), ("hv.topup", {"minutes": 31}),
       ("seat.set", {"level": 4, "driver": True}), ("seat.off", {}), ("sunroof.set", {"percent": 40}),
       *((c, {}) for c in ("doors.lock", "doors.unlock", "trunk.unlock", "windows.open", "windows.close"))]
for cmd, req in bad:
    try:
        channel.validate(cmd, req)
        check(f"refuse {cmd} {req}", False)
    except ValueError:
        check(f"refuse {cmd} {req}", True)

check("kinds", [channel.kind_of(c) for c in ("flash", "precon.stop", "status")] == ["body", "precon", "status"])
print(f"\n{fails} failure(s)")
sys.exit(1 if fails else 0)
