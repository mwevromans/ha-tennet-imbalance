"""Polls /latest and turns it into the newest usable point."""

from __future__ import annotations

import logging
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_API_KEY
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import AuthError, CannotConnect, fetch_latest
from .const import CONF_UPDATE_INTERVAL, DEFAULT_UPDATE_INTERVAL, DOMAIN
from .logic import NoData, parse_latest

_LOGGER = logging.getLogger(__name__)

type TennetConfigEntry = ConfigEntry[TennetCoordinator]


class TennetCoordinator(DataUpdateCoordinator[dict]):
    """Only a 401/403 asks for a new key; everything else makes the entities unavailable."""

    config_entry: TennetConfigEntry

    def __init__(self, hass: HomeAssistant, entry: TennetConfigEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(
                seconds=entry.options.get(CONF_UPDATE_INTERVAL, DEFAULT_UPDATE_INTERVAL)
            ),
        )

    async def _async_update_data(self) -> dict:
        session = async_get_clientsession(self.hass)
        try:
            body = await fetch_latest(session, self.config_entry.data[CONF_API_KEY])
        except AuthError as err:
            raise ConfigEntryAuthFailed(f"TenneT rejected the API key ({err})") from err
        except CannotConnect as err:
            raise UpdateFailed(f"TenneT API: {err}", retry_after=err.retry_after) from err
        try:
            return parse_latest(body, dt_util.utcnow())
        except NoData as err:
            raise UpdateFailed(f"No usable imbalance data: {err}") from err
