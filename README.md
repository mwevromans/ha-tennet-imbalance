# TenneT imbalance for Home Assistant

A Home Assistant integration that shows the live Dutch imbalance market: the imbalance (mid) price, the highest upward and lowest downward regulation price, and how much power TenneT is regulating right now. Useful next to your day-ahead price and home battery: is the grid short or long at this moment, and what does that cost?

> **Unofficial.** This integration is not made, endorsed or supported by TenneT TSO B.V. and is not affiliated with TenneT in any way. "TenneT" is used only to name the data source.

## Data source and terms

The data comes from the public **TenneT API** (`balance-delta-high-res`, the `/latest` endpoint: points of 12 seconds covering the last 30 minutes). You need your own free API key from the [TenneT API developer portal](https://developer.tennet.eu/register/). By using the key you accept TenneT's API Gateway terms and conditions (linked on the portal as the fair use policy). In short: the key is personal and may not be shared, the data comes as-is without warranty, and the API is rate limited (at the time of writing 1 call a second, 10 a minute, 15,000 a day). With the default interval this integration makes 720 calls a day.

## Install

1. In the Marketplace (HACS), add this repository as a custom repository of type *Integration*, install **TenneT imbalance** and restart Home Assistant.
2. Go to **Settings → Devices & services → Add integration → TenneT imbalance** and paste your API key. The key is checked with one call to TenneT and stored only in the config entry.

## Entities

All entities belong to one service device, *TenneT imbalance*.

| Entity | Unit | What it is |
| --- | --- | --- |
| Imbalance price | EUR/kWh or EUR/MWh | `mid_price` of the newest point |
| Highest upward regulation price | EUR/kWh or EUR/MWh | `max_upw_regulation_price`; unknown when TenneT sends none |
| Lowest downward regulation price | EUR/kWh or EUR/MWh | `min_downw_regulation_price`; unknown when TenneT sends none |
| Regulation power | MW | Upward minus downward regulation (aFRR, IGCC, mFRRda, PICASSO, MARI). Positive: TenneT regulates up (the grid is short). Attributes `upward_mw` and `downward_mw` hold both sums. |
| Data time | timestamp | End of the 12-second point the values come from |

The values come from the newest point that has a mid price. Prices are kept in the chosen unit (4 decimals in EUR/kWh, 2 in EUR/MWh). The price sensors have no device class, because Home Assistant does not allow the monetary class together with a measurement state class; they do keep long-term statistics.

## Options

- **Update interval**: 60 to 900 seconds, default 120.
- **Price unit**: EUR/kWh (default) or EUR/MWh. After a change, Home Assistant asks under Repairs what to do with the earlier long-term statistics of the price sensors.

## When something goes wrong

- **Network, DNS, timeouts, server errors (5xx) and rate limiting (429)**: the entities become unavailable until the next successful update. You are *not* asked to log in again. After a 429 the next call waits for the `Retry-After` time TenneT sends, or 5 minutes.
- **Old data**: if the newest point is more than 15 minutes old, the entities become unavailable instead of showing a frozen price as live.
- **Key rejected (401/403)**: Home Assistant asks for a new key (reauthentication).

## Not included

- Settlement prices (the official imbalance price per quarter hour, `settlement-prices` endpoint). TenneT only publishes those after the day, so they don't fit a live sensor. They may be added later.

## License

MIT. The icon is a generic balance scale and contains no TenneT logo or branding.
