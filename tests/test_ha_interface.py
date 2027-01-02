"""The tests of the JavaScript run with the others: the page and its card (interface.test.mjs), and djnuller's for the card of ADC 0.6, which
dashboards may still have (card-units.cjs, test_card.cjs). Needs Node."""
from __future__ import annotations

from pathlib import Path
import shutil
import subprocess

import pytest

HERE = Path(__file__).resolve().parent
NODE = shutil.which("node") or shutil.which("node", path="/opt/homebrew/bin:/usr/local/bin")


@pytest.mark.skipif(NODE is None, reason="needs Node")
@pytest.mark.parametrize("name", ["interface.test.mjs", "card-units.cjs", "test_card.cjs"])
def test_javascript(name: str) -> None:
    done = subprocess.run([NODE, "--test", "--test-timeout=10000", str(HERE / name)], capture_output=True, text=True, timeout=60, check=False)
    assert done.returncode == 0, done.stdout + done.stderr
