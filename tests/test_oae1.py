"""OAE1 (the head unit's "Add a device" QR text) → ADCS1: byte for byte what tests/oae1_vectors.json says, and
setup_parse must read it. The vectors hold made-up values only."""
import json, os, pathlib, sys
import pytest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "custom_components", "adc"))
import e2e  # noqa: E402

V = json.loads((pathlib.Path(__file__).parent / "oae1_vectors.json").read_text())


@pytest.mark.parametrize("name", sorted(V["cases"]))
def test_oae1_matches_reference(name):
    case = V["cases"][name]
    kind, want = case["ref"]
    if kind == "ok":
        assert e2e.setup_from_oae1(case["qr"]) == want
        direct, via_qr = e2e.setup_parse(want, V["now_ms"]), e2e.setup_parse(case["qr"], V["now_ms"])
        assert direct == via_qr
        assert via_qr["u"].endswith(".enrol") and via_qr["t"].startswith("oa/v1/")
    else:
        with pytest.raises(e2e.E2EError) as err:
            e2e.setup_parse(case["qr"], V["now_ms"])
        assert str(err.value) == want or err.value.args[0] == want
