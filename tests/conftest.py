"""Fixtures shared by the Home Assistant tests (the harness itself comes from pytest-homeassistant-custom-component)."""
import pytest


@pytest.fixture(autouse=True)
def _custom_integrations(enable_custom_integrations):
    """Load custom_components/adc from this repo."""
    yield
