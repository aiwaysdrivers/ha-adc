"""The texts people see: all languages carry the same keys and
placeholders; every error key the code can produce has a text; the entity names match the code (tools/gen_translations.py
wrote them); every service has a name. Plain file checks — no Home Assistant needed, collected with the HA tests."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import re
import sys

import yaml

ROOT = Path(__file__).resolve().parent.parent
ADC = ROOT / "custom_components" / "adc"
LANGUAGES = tuple(path.stem for path in (ADC / "translations").glob("*.json"))


def load(lang: str) -> dict:
    return json.loads((ADC / "translations" / f"{lang}.json").read_text(encoding="utf-8"))


def leaves(d: dict, path: str = "") -> dict[str, str]:
    out: dict[str, str] = {}
    for k, v in d.items():
        if isinstance(v, dict):
            out.update(leaves(v, f"{path}{k}."))
        else:
            out[f"{path}{k}"] = v
    return out


def generator():
    spec = importlib.util.spec_from_file_location("gen_translations", ROOT / "tools" / "gen_translations.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["gen_translations"] = mod
    spec.loader.exec_module(mod)
    return mod


def test_same_keys_and_placeholders() -> None:
    en = leaves(load("en"))
    for lang in LANGUAGES:
        translated = leaves(load(lang))
        assert en.keys() == translated.keys(), lang
        for key, text in en.items():
            assert set(re.findall(r"\{(\w+)\}", text)) == set(re.findall(r"\{(\w+)\}", translated[key])), (lang, key)
            assert translated[key].strip(), (lang, key)


def test_every_error_key_has_a_text() -> None:
    src = (ADC / "config_flow.py").read_text() + (ADC / "gate.py").read_text() + (ADC / "session.py").read_text()
    used = set(re.findall(r'"((?:short|setup|enrol|unit|acct)_[a-z_]+)"', src))
    used |= {"cannot_connect", "invalid_auth", "no_answer", "rsp_topic_denied", "login_check", "invalid_key"}
    used -= {"setup_text", "setup_parse", "setup_base", "unit_id", "enrol_car", "enrol_user", "enrol_topic",
             "unit_topic", "unit_pub", "acct_of"}                 # names in the code that are no error keys
    for lang in LANGUAGES:
        errors = load(lang)["config"]["error"]
        assert not used - set(errors), (lang, sorted(used - set(errors)))


def test_entity_names_match_the_code() -> None:
    gen = generator()
    assert set(LANGUAGES) == {"en", *gen.NAMES}
    for lang in LANGUAGES:
        assert load(lang)["entity"] == gen.section(lang), f"run tools/gen_translations.py ({lang})"


def test_position_hint_and_services() -> None:
    services = yaml.safe_load((ADC / "services.yaml").read_text())
    for lang in LANGUAGES:
        t = load(lang)
        assert "{name}" in t["issues"]["position_off"]["title"]
        # exactly what __init__.py's reset_notice passes
        assert "{name}" in t["issues"]["reset_pending"]["title"]
        assert set(re.findall(r"\{(\w+)\}", t["issues"]["reset_pending"]["description"])) == {"name", "until", "requested"}
        for issue in ("login_refused", "car_left"):
            assert set(re.findall(r"\{(\w+)\}", t["issues"][issue]["title"] + t["issues"][issue]["description"])) \
                == {"name"}, (lang, issue)
        assert "Aiways U5" in t["config"]["create_entry"]["default"]       # the window after the pairing says where the page is
        two = t["issues"]["two_interfaces"]["description"]
        assert "/u5_climate/card.js" in two and [x for x in "1234" if f"\n{x}. " not in two] == []
        assert set(t["services"]) == set(services), lang
        command = services["body_command"]["fields"]["command"]["selector"]["select"]
        assert set(t["selector"][command["translation_key"]]["options"]) == set(command["options"]), lang
        for name, spec in services.items():
            assert set(t["services"][name].get("fields", {})) == set((spec or {}).get("fields", {})), (lang, name)


def test_texts_pass_home_assistants_own_rules() -> None:
    """What hassfest checks in every text: no HTML, no web address, no quoted placeholder, no space at the ends."""
    for lang in LANGUAGES:
        for key, text in leaves(load(lang)).items():
            assert not re.search(r"<[a-z].*?>", text, re.IGNORECASE), (lang, key)
            assert "://" not in text and "www." not in text, (lang, key)
            assert not re.search(r"'\{\w+\}'", text), (lang, key)
            assert text == text.strip(), (lang, key)


def test_manifest() -> None:
    """The key order hassfest wants (domain, name, then alphabetical), what the Marketplace's catalogue requires, and one
    version for the manifest and the card."""
    manifest = json.loads((ADC / "manifest.json").read_text(encoding="utf-8"))
    keys = list(manifest)
    assert keys == ["domain", "name", *sorted(k for k in keys if k not in ("domain", "name"))]
    assert {"codeowners", "documentation", "issue_tracker", "version"} <= set(keys)
    for script in ("adc-u5.js", "adc-car-card.js"):
        assert f'const VERSION = "{manifest["version"]}";' in (ADC / "www" / script).read_text(encoding="utf-8")
