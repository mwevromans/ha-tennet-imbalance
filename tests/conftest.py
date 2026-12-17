"""Shared fixtures for the Home Assistant tests (pytest-homeassistant-custom-component)."""

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

pytest_plugins = "pytest_homeassistant_custom_component"

URL = "https://api.tennet.eu/publications/v1/balance-delta-high-res/latest"
KEY = "test-key"  # not a real key
# Real /latest response, recorded 2026-12-17 22:27:47 UTC; its last point ends 22:25:36.
LATEST = json.loads((Path(__file__).parent / "fixtures" / "latest.json").read_text())
RECORDED = datetime(2026, 12, 17, 22, 27, 47, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield
