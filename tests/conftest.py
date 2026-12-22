"""Shared fixtures for Midgley integration tests."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict
from unittest.mock import patch

import pytest

pytest_plugins = "pytest_homeassistant_custom_component"

FIXTURES = Path(__file__).parent / "fixtures"
PROD = "https://midgley.starfleetengineers.com"


def load_feed(name: str, fresh: bool = True) -> Dict[str, Any]:
    """Load a recorded combined feed; stamp it as fresh unless told not to."""
    data = json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))
    if fresh and "timestamp" in data:
        data["timestamp"] = datetime.now(timezone.utc).replace(tzinfo=None).isoformat()
    return data


def static_url(locale: str, base: str = PROD) -> str:
    return f"{base}/api/v1/combined_{locale}.json"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Load custom_components/ in every test."""
    yield


@pytest.fixture(autouse=True)
def skip_frontend(hass):
    """Treat the frontend/http dependencies as loaded and skip card registration."""
    hass.config.components.add("http")
    hass.config.components.add("frontend")
    with patch("custom_components.midgley.async_register_frontend"):
        yield
