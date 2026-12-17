"""Constants for TenneT imbalance."""

DOMAIN = "tennet_imbalance"

URL_LATEST = "https://api.tennet.eu/publications/v1/balance-delta-high-res/latest"
URL_API_PORTAL = "https://developer.tennet.eu/register/"
REQUEST_TIMEOUT = 20  # seconds
BACKOFF_429 = 300  # seconds to wait after a 429 without Retry-After

CONF_UPDATE_INTERVAL = "update_interval"
CONF_PRICE_UNIT = "price_unit"
DEFAULT_UPDATE_INTERVAL = 120
MIN_UPDATE_INTERVAL = 60
MAX_UPDATE_INTERVAL = 900
UNIT_KWH = "EUR/kWh"
UNIT_MWH = "EUR/MWh"
DEFAULT_PRICE_UNIT = UNIT_KWH
