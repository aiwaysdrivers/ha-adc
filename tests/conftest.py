"""Fixtures shared by the Home Assistant tests (the harness itself comes from pytest-homeassistant-custom-component)."""
import importlib.util
import sys
from types import ModuleType

import pytest


@pytest.fixture(autouse=True)
def _custom_integrations(enable_custom_integrations):
    """Load custom_components/adc from this repo."""
    yield


@pytest.fixture(autouse=True, scope="session")
def _frontend_package(tmp_path_factory):
    """The integration brings its own page, so Home Assistant sets up its frontend for it. The compiled frontend (80 MB) is not
    installed for the tests: an empty folder stands in for it. Menu entries, scripts and the WebSocket API are the real ones."""
    if importlib.util.find_spec("hass_frontend") is None:
        root = tmp_path_factory.mktemp("hass_frontend")
        package = ModuleType("hass_frontend")
        package.where = lambda: root
        sys.modules["hass_frontend"] = package
    yield


@pytest.fixture(autouse=True)
def _nothing_deprecated(caplog):
    """Home Assistant writes a warning into the log when an integration uses something it is going to remove. None about ours."""
    yield
    said = [r.getMessage() for when in ("setup", "call") for r in caplog.get_records(when)
            if "Detected that custom integration" in r.getMessage()]
    assert not said, said
