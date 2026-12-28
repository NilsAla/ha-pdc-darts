"""Einrichtung über die Oberfläche."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.util import dt as dt_util

from .api import DartsApi, DartsApiError
from .const import DOMAIN


class DartsConfigFlow(ConfigFlow, domain=DOMAIN):
    """Fragt nichts ab, prüft nur die Datenquelle."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Einziger Schritt: bestätigen."""
        errors: dict[str, str] = {}
        if user_input is not None:
            api = DartsApi(async_get_clientsession(self.hass))
            try:
                await api.find_tournament(dt_util.now().date())
            except DartsApiError:
                errors["base"] = "cannot_connect"
            else:
                return self.async_create_entry(title="Darts-WM", data={})
        return self.async_show_form(
            step_id="user", data_schema=vol.Schema({}), errors=errors
        )
