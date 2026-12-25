"""Diagnostics support for Meraki MT (MQTT)."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from .const import TO_REDACT
from .coordinator import MerakiConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: MerakiConfigEntry
) -> dict[str, Any]:
    """Return the device list and the latest payload of every metric."""
    coordinator = entry.runtime_data
    return async_redact_data(
        {
            "config_entry": entry.as_dict(),
            "last_update_success": coordinator.last_update_success,
            "devices": [asdict(device) for device in coordinator.data.values()],
            "readings": [
                {
                    "mac": mac,
                    "metric": metric,
                    "gateway": reading.gateway,
                    "retained": reading.retained,
                    "payload": reading.payload,
                }
                for (mac, metric), reading in coordinator.readings.items()
            ],
        },
        TO_REDACT,
    )
