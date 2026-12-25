"""Cisco Meraki Dashboard API client.

Only what the integration needs: list the organizations an API key can see,
and list an organization's MT sensors so telemetry (which identifies a sensor
by MAC alone) can be tied to a name, model and firmware.

Auth is the `X-Cisco-Meraki-API-Key` header. List endpoints paginate through
an RFC 5988 `Link: <...>; rel=next` header. The API redirects to the
organization's shard; aiohttp follows that and keeps custom headers.
"""

from __future__ import annotations

import re
from typing import Any

from aiohttp import ClientSession, ClientTimeout

from .models import MerakiDevice

API_BASE = "https://api.meraki.com/api/v1"
REQUEST_TIMEOUT = ClientTimeout(total=30)
_AUTH_STATUSES = frozenset({401, 403})
PAGE_SIZE = 1000
_NEXT_LINK = re.compile(r'<([^>]+)>\s*;\s*rel="?next"?')


class InvalidAuth(Exception):
    """The Dashboard rejected the API key."""


class MerakiApi:
    """Thin client over the Dashboard API."""

    def __init__(self, session: ClientSession, api_key: str) -> None:
        """Initialize with the shared HA session and a Dashboard API key."""
        self._session = session
        self._headers = {"X-Cisco-Meraki-API-Key": api_key}

    async def _get_all(
        self, path: str, params: dict[str, Any] | None = None
    ) -> list[dict[str, Any]]:
        """GET a list endpoint, following `rel=next` pagination links."""
        items: list[dict[str, Any]] = []
        url: str | None = f"{API_BASE}{path}"
        while url:
            async with self._session.get(
                url, headers=self._headers, params=params, timeout=REQUEST_TIMEOUT
            ) as resp:
                if resp.status in _AUTH_STATUSES:
                    raise InvalidAuth
                resp.raise_for_status()
                items.extend(await resp.json())
                match = _NEXT_LINK.search(resp.headers.get("Link", ""))
                url = match.group(1) if match else None
            # The next link already carries every query parameter.
            params = None
        return items

    async def get_organizations(self) -> list[dict[str, Any]]:
        """Return `{id, name, ...}` for every organization the key can see."""
        return await self._get_all("/organizations")

    async def get_devices(self, org_id: str) -> dict[str, MerakiDevice]:
        """Return the organization's MT sensors keyed by lowercase MAC."""
        raw = await self._get_all(
            f"/organizations/{org_id}/devices",
            {"productTypes[]": "sensor", "perPage": PAGE_SIZE},
        )
        devices = (
            MerakiDevice.from_api(item)
            for item in raw
            if str(item.get("model", "")).startswith("MT")
        )
        return {device.mac: device for device in devices}
