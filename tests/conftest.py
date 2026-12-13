"""Test fixtures."""

from unittest.mock import patch

import pytest

from homeassistant.components.frontend import DATA_EXTRA_MODULE_URL


@pytest.fixture(autouse=True)
def stub_frontend():
    """The test env has no built frontend; stub its setup but keep the URL registry."""

    async def _setup(hass, config):
        hass.data.setdefault(DATA_EXTRA_MODULE_URL, set())
        return True

    with patch("homeassistant.components.frontend.async_setup", _setup):
        yield
