"""The one call to the TenneT API: GET balance-delta-high-res/latest."""

from __future__ import annotations

import asyncio

import aiohttp

from .const import BACKOFF_429, REQUEST_TIMEOUT, URL_LATEST
from .logic import retry_after


class AuthError(Exception):
    """401/403: the API key is wrong or revoked."""


class CannotConnect(Exception):
    """Network, DNS, timeout, 5xx, 429 or any other failure that is not about the key."""

    def __init__(self, message: str, retry_after: int | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after


async def fetch_latest(session: aiohttp.ClientSession, api_key: str) -> dict:
    """The /latest response as JSON. Never logs or raises with the key in it."""
    try:
        async with session.get(
            URL_LATEST,
            headers={"apikey": api_key, "Accept": "application/json"},
            timeout=aiohttp.ClientTimeout(total=REQUEST_TIMEOUT),
        ) as resp:
            if resp.status in (401, 403):
                raise AuthError(f"HTTP {resp.status}")
            if resp.status == 429:
                wait = retry_after(resp.headers.get("Retry-After")) or BACKOFF_429
                raise CannotConnect("HTTP 429 (rate limited)", wait)
            if resp.status != 200:
                raise CannotConnect(f"HTTP {resp.status}")
            return await resp.json(content_type=None)
    except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as err:
        raise CannotConnect(f"{type(err).__name__}: {err}") from err
