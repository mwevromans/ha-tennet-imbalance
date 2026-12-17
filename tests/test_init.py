"""Setup, sensors and how the coordinator reacts to each kind of failure."""

from datetime import timedelta

import pytest
from aiohttp import ClientConnectorDNSError
from aiohttp.client_reqrep import ConnectionKey
from freezegun.api import FrozenDateTimeFactory
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.const import CONF_API_KEY, STATE_UNAVAILABLE, STATE_UNKNOWN

from custom_components.tennet_imbalance.const import CONF_PRICE_UNIT, DOMAIN

from .conftest import KEY, LATEST, RECORDED, URL

PRICE = "sensor.tennet_imbalance_imbalance_price"
MAX_UP = "sensor.tennet_imbalance_highest_upward_regulation_price"
MIN_DOWN = "sensor.tennet_imbalance_lowest_downward_regulation_price"
POWER = "sensor.tennet_imbalance_regulation_power"
TIME = "sensor.tennet_imbalance_data_time"


@pytest.fixture
async def setup(hass, aioclient_mock, freezer: FrozenDateTimeFactory):
    """Set up with the recorded response, at the time it was recorded."""
    freezer.move_to(RECORDED)

    async def _setup(options=None):
        aioclient_mock.get(URL, json=LATEST)
        entry = MockConfigEntry(domain=DOMAIN, data={CONF_API_KEY: KEY}, options=options or {})
        entry.add_to_hass(hass)
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        return entry

    return _setup


def reauth_flows(hass):
    return [f for f in hass.config_entries.flow.async_progress() if f["context"]["source"] == SOURCE_REAUTH]


async def test_sensors(hass, setup):
    entry = await setup()
    assert entry.state is ConfigEntryState.LOADED
    price = hass.states.get(PRICE)
    assert price.state == "0.117"
    assert price.attributes["unit_of_measurement"] == "EUR/kWh"
    assert price.attributes["state_class"] == "measurement"
    assert "device_class" not in price.attributes
    assert hass.states.get(MAX_UP).state == "0.1955"
    assert hass.states.get(MIN_DOWN).state == STATE_UNKNOWN  # null in the last point
    power = hass.states.get(POWER)
    assert float(power.state) == 28.4  # 55.0 up - 26.6 down
    assert power.attributes["unit_of_measurement"] == "MW"
    assert power.attributes["upward_mw"] == 55.0
    assert power.attributes["downward_mw"] == 26.6
    assert hass.states.get(TIME).state == "2026-12-17T22:25:36+00:00"


async def test_price_unit_mwh(hass, setup):
    await setup({CONF_PRICE_UNIT: "EUR/MWh"})
    price = hass.states.get(PRICE)
    assert price.state == "117.0"
    assert price.attributes["unit_of_measurement"] == "EUR/MWh"
    assert hass.states.get(MAX_UP).state == "195.5"


async def _next_update(hass, aioclient_mock, freezer, **response):
    aioclient_mock.clear_requests()
    aioclient_mock.get(URL, **response)
    freezer.tick(timedelta(seconds=121))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


@pytest.mark.parametrize(
    "response",
    [
        {"status": 500},
        {"status": 502},
        {"exc": TimeoutError()},
        {"exc": ClientConnectorDNSError(ConnectionKey("api.tennet.eu", 443, True, True, None, None, None), OSError())},
        {"text": "not json"},
    ],
    ids=["500", "502", "timeout", "dns", "bad-json"],
)
async def test_failures_make_unavailable_without_reauth(hass, setup, aioclient_mock, freezer, response):
    entry = await setup()
    await _next_update(hass, aioclient_mock, freezer, **response)
    assert hass.states.get(PRICE).state == STATE_UNAVAILABLE
    assert entry.state is ConfigEntryState.LOADED
    assert not reauth_flows(hass)
    # and back once TenneT answers again
    await _next_update(hass, aioclient_mock, freezer, json=LATEST)
    assert hass.states.get(PRICE).state == "0.117"


async def test_429_honours_retry_after(hass, setup, aioclient_mock, freezer):
    entry = await setup()
    await _next_update(hass, aioclient_mock, freezer, status=429, headers={"Retry-After": "600"})
    assert hass.states.get(PRICE).state == STATE_UNAVAILABLE
    assert not reauth_flows(hass)
    assert entry.runtime_data.last_exception.retry_after == 600
    # the normal 120 s later nothing is fetched; after 600 s it is
    await _next_update(hass, aioclient_mock, freezer, json=LATEST)
    assert aioclient_mock.call_count == 0
    freezer.tick(timedelta(seconds=480))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert aioclient_mock.call_count == 1
    assert hass.states.get(PRICE).state == "0.117"


async def test_429_without_retry_after_backs_off(hass, setup, aioclient_mock, freezer):
    entry = await setup()
    await _next_update(hass, aioclient_mock, freezer, status=429)
    assert entry.runtime_data.last_exception.retry_after == 300


async def test_stale_data_is_unavailable(hass, setup, aioclient_mock, freezer):
    await setup()
    freezer.move_to(RECORDED + timedelta(minutes=20))
    await _next_update(hass, aioclient_mock, freezer, json=LATEST)
    assert hass.states.get(PRICE).state == STATE_UNAVAILABLE
    assert not reauth_flows(hass)


@pytest.mark.parametrize("status", [401, 403])
async def test_auth_error_starts_reauth(hass, setup, aioclient_mock, freezer, status):
    await setup()
    await _next_update(hass, aioclient_mock, freezer, status=status)
    assert len(reauth_flows(hass)) == 1


async def test_auth_error_at_setup(hass, aioclient_mock):
    aioclient_mock.get(URL, status=401)
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_API_KEY: KEY})
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_ERROR
    assert len(reauth_flows(hass)) == 1


async def test_network_error_at_setup_retries(hass, aioclient_mock):
    aioclient_mock.get(URL, status=503)
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_API_KEY: KEY})
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert not reauth_flows(hass)


async def test_unload(hass, setup):
    entry = await setup()
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED
