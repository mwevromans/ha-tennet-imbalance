"""Config flow, reauth and options."""

from aiohttp import ClientError
from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant import config_entries
from homeassistant.const import CONF_API_KEY
from homeassistant.data_entry_flow import FlowResultType

from custom_components.tennet_imbalance.const import CONF_PRICE_UNIT, CONF_UPDATE_INTERVAL, DOMAIN

from .conftest import KEY, LATEST, URL


async def test_user_flow_ok(hass, aioclient_mock):
    aioclient_mock.get(URL, json=LATEST)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    assert result["description_placeholders"]["url"].startswith("https://developer.tennet.eu/")
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_API_KEY: f"  {KEY} "})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {CONF_API_KEY: KEY}
    assert aioclient_mock.mock_calls[0][3]["apikey"] == KEY


async def _user_error(hass, aioclient_mock, **response):
    aioclient_mock.get(URL, **response)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_API_KEY: KEY})
    assert result["type"] is FlowResultType.FORM
    return result["errors"]["base"]


async def test_user_flow_401(hass, aioclient_mock):
    assert await _user_error(hass, aioclient_mock, status=401) == "invalid_auth"


async def test_user_flow_403(hass, aioclient_mock):
    assert await _user_error(hass, aioclient_mock, status=403) == "invalid_auth"


async def test_user_flow_500(hass, aioclient_mock):
    assert await _user_error(hass, aioclient_mock, status=503) == "cannot_connect"


async def test_user_flow_429(hass, aioclient_mock):
    assert await _user_error(hass, aioclient_mock, status=429) == "cannot_connect"


async def test_user_flow_network_error(hass, aioclient_mock):
    assert await _user_error(hass, aioclient_mock, exc=ClientError()) == "cannot_connect"


async def test_user_flow_timeout(hass, aioclient_mock):
    assert await _user_error(hass, aioclient_mock, exc=TimeoutError()) == "cannot_connect"


async def test_single_instance(hass):
    MockConfigEntry(domain=DOMAIN, data={CONF_API_KEY: KEY}).add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "single_instance_allowed"


async def test_reauth(hass, aioclient_mock):
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_API_KEY: "old"})
    entry.add_to_hass(hass)
    aioclient_mock.get(URL, status=401)
    result = await entry.start_reauth_flow(hass)
    assert result["step_id"] == "reauth_confirm"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_API_KEY: "still-bad"})
    assert result["errors"] == {"base": "invalid_auth"}

    aioclient_mock.clear_requests()
    aioclient_mock.get(URL, json=LATEST)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_API_KEY: "new"})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert entry.data[CONF_API_KEY] == "new"


async def test_options(hass):
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_API_KEY: KEY})
    entry.add_to_hass(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_UPDATE_INTERVAL: 300, CONF_PRICE_UNIT: "EUR/MWh"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == {CONF_UPDATE_INTERVAL: 300, CONF_PRICE_UNIT: "EUR/MWh"}
