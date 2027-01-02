"""The page's words (www/adc-u5-texts.js): every language complete, every word used, the reasons the same as in reasons.py. Needs Node."""
from __future__ import annotations

import json
from pathlib import Path
import re
import shutil
import subprocess

import pytest

from custom_components.adc import reasons

WWW = Path(__file__).resolve().parent.parent / "custom_components" / "adc" / "www"
NODE = shutil.which("node") or shutil.which("node", path="/opt/homebrew/bin:/usr/local/bin")
pytestmark = pytest.mark.skipif(NODE is None, reason="needs Node")


def node(script: str):
    """Run a script with the texts module as `m`; what it returns comes back as Python data."""
    code = f"import * as m from {json.dumps((WWW / 'adc-u5-texts.js').as_uri())};\nconsole.log(JSON.stringify((() => {{{script}}})()));"
    done = subprocess.run([NODE, "--input-type=module", "-e", code], capture_output=True, text=True, timeout=30, check=False)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


@pytest.fixture(scope="module")
def texts() -> dict:
    return node("return m.TEXTS;")


def shape(v):
    """The same places for values, the same number of words, nothing empty."""
    if isinstance(v, str):
        assert v.strip() == v and v, v
        return sorted(re.findall(r"{\w+}", v))
    if isinstance(v, list):
        return [shape(x) for x in v]
    return {k: shape(x) for k, x in v.items()}


def test_seven_languages_and_all_of_them_complete(texts) -> None:
    assert set(texts) == {"de", "en", "da", "nl", "fr", "he", "sl"}
    for lang, t in texts.items():
        assert shape(t) == shape(texts["en"]), lang


def test_every_word_is_used_and_every_used_word_is_there(texts) -> None:
    page = (WWW / "adc-u5.js").read_text(encoding="utf-8")
    used = set(re.findall(r"\bt\.([a-zA-Z]+)\b", page)) | set(re.findall(r': "(\w+)"', "".join(re.findall(
        r"const (?:VEHICLE|GATE) = {(.*?)};", page, re.DOTALL))))
    used |= {"warning", "critical", "recovery", "refused", "failed"}         # looked up by a name that is a value: t[k], t[mine]
    used |= {"cardText"} if ").cardText" in page else set()
    used -= {"length"}
    there = set(texts["en"])
    assert used - there == set()
    assert there - used == set()


def test_the_reasons_are_the_integrations(texts) -> None:
    assert set(texts) == set(reasons._TEXT)
    for lang, t in texts.items():
        assert t["reasons"] == reasons._TEXT[lang], lang                       # written in reasons.py, the same here


def test_nothing_that_breaks_the_page(texts) -> None:
    """Words go into attributes and HTML as they are — except these, which are only ever set as plain text."""
    plain = {"thresholdError", "noCar", "hisTimer", "pairAgain", "reasons"}
    for lang, t in texts.items():
        for key, word in t.items():
            for w in [word] if isinstance(word, str) else word:
                assert key in plain or not re.search(r'["<>&`]', w), (lang, key, w)


def test_which_language(texts) -> None:
    pick = lambda hass: node(f"return m.textsFor({json.dumps(hass)}).locale;")  # noqa: E731
    assert [pick(h) for h in ({"language": "de-AT"}, {"language": "de", "locale": {"language": "da"}}, {"language": "pt-BR"}, {})] \
        == ["de", "da", "en", "en"]
    assert node('return ["he","de","en","ar"].map(m.isRtl);') == [True, False, False, True]


def test_the_days_begin_with_monday() -> None:
    assert node('return [m.dayNames("de")[0], m.dayNames("en")[6], m.dayNames("he")[0], m.dayNames("en", "short").join(" ")];') == [
        "Montag", "Sunday", "יום שני", "Mon Tue Wed Thu Fri Sat Sun"]
    assert node('return m.format("{a} of {b}{c}", {a: 1, b: "x"});') == "1 of x"
