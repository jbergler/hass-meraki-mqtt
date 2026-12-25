"""The coordinator: Dashboard device list (polled) plus MQTT telemetry (pushed).

Telemetry arrives on `MQTT_TOPIC` and never waits on the Dashboard: the poll
only supplies the device registry details (name, model, firmware) that
telemetry lacks, keyed by MAC. A message from a MAC the Dashboard has not
listed yet is dropped; the sensor reports again within 20 minutes, by which
time a poll has usually picked it up.

Entities find out about telemetry through dispatcher signals, so a poll
failure never makes live readings unavailable:

- `signal_new_metric` fires once per (MAC, metric) first seen. Platforms use
  it to create entities on demand - there is no up-front list of what each
  sensor model reports.
- `signal_reading` fires for every message of one (MAC, metric).
"""

from __future__ import annotations

from datetime import datetime, timedelta
import logging

from aiohttp import ClientError

from homeassistant.components.mqtt import ReceiveMessage
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util
from homeassistant.util.json import json_loads_object

from .api import InvalidAuth, MerakiApi
from .const import CONF_ORG_ID, DEVICE_POLL_INTERVAL, DOMAIN
from .models import MerakiDevice, Reading, parse_topic

# Sensors report every 20 minutes. A gateway that has not heard a sensor for
# longer than this (measured against the newest report) no longer counts.
RSSI_RECENT = timedelta(minutes=30)

type MerakiConfigEntry = ConfigEntry[MerakiCoordinator]

_LOGGER = logging.getLogger(__name__)


class MerakiCoordinator(DataUpdateCoordinator[dict[str, MerakiDevice]]):
    """Owns the device list and the latest reading of every (sensor, metric)."""

    config_entry: MerakiConfigEntry

    def __init__(
        self, hass: HomeAssistant, entry: MerakiConfigEntry, api: MerakiApi
    ) -> None:
        """Initialize; the first refresh is the caller's job."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=DEVICE_POLL_INTERVAL,
        )
        self.api = api
        self.readings: dict[tuple[str, str], Reading] = {}
        # mac -> gateway mac -> (when reported, payload). RSSI is reported by
        # every gateway in range, at very different strengths.
        self._gateway_rssi: dict[str, dict[str, tuple[datetime, dict]]] = {}

    @property
    def signal_new_metric(self) -> str:
        """Dispatcher signal sent with (mac, metric) the first time one is seen."""
        return f"{DOMAIN}_{self.config_entry.entry_id}_new_metric"

    def signal_reading(self, mac: str, metric: str) -> str:
        """Dispatcher signal sent with the Reading for every message."""
        return f"{DOMAIN}_{self.config_entry.entry_id}_{mac}_{metric}"

    async def _async_update_data(self) -> dict[str, MerakiDevice]:
        """Fetch the MT sensors and push changed details into the registry."""
        try:
            devices = await self.api.get_devices(self.config_entry.data[CONF_ORG_ID])
        except InvalidAuth as err:
            raise ConfigEntryAuthFailed from err
        except (ClientError, TimeoutError) as err:
            raise UpdateFailed(f"Error fetching Meraki devices: {err}") from err

        self._sync_device_registry(devices)
        return devices

    @callback
    def _sync_device_registry(self, devices: dict[str, MerakiDevice]) -> None:
        """Propagate Dashboard renames and firmware changes to existing devices.

        Entities only hand their device_info to the registry when they are
        first added, so without this a rename in the Dashboard would never
        show up.
        """
        registry = dr.async_get(self.hass)
        for device in devices.values():
            if entry := registry.async_get_device_by_identifier(
                (DOMAIN, device.mac), self.config_entry.entry_id
            ):
                registry.async_update_device(
                    entry.id,
                    name=device.name,
                    model=device.model,
                    serial_number=device.serial,
                    sw_version=device.sw_version,
                    configuration_url=device.url,
                )

    @callback
    def async_handle_message(self, msg: ReceiveMessage) -> None:
        """Record one telemetry message and tell the entities about it."""
        if (topic := parse_topic(msg.topic)) is None:
            _LOGGER.debug("Ignoring unrecognized topic %s", msg.topic)
            return
        if topic.mac not in self.data:
            _LOGGER.debug("Ignoring telemetry from unlisted sensor %s", topic.mac)
            return
        try:
            payload = json_loads_object(msg.payload)
        except ValueError:
            _LOGGER.debug("Ignoring non-object payload on %s", msg.topic)
            return

        if topic.gateway is not None:
            reading = self._strongest_gateway(
                topic.mac, topic.gateway, payload, msg.retain
            )
        else:
            reading = Reading(payload, msg.retain)
        key = (topic.mac, topic.metric)
        is_new = key not in self.readings
        self.readings[key] = reading

        if is_new:
            async_dispatcher_send(
                self.hass, self.signal_new_metric, topic.mac, topic.metric
            )
        async_dispatcher_send(
            self.hass, self.signal_reading(topic.mac, topic.metric), reading
        )

    def _strongest_gateway(
        self, mac: str, gateway: str, payload: dict, retained: bool
    ) -> Reading:
        """Fold one gateway's RSSI into a reading from the strongest recent one.

        Reporting just the latest message would make the value jump between
        gateways. "Recent" is relative to the newest report rather than to now,
        so a restart after downtime, when every retained report is old, still
        yields a value.
        """
        reported = (
            dt_util.parse_datetime(str(payload.get("ts", ""))) or dt_util.utcnow()
        )
        gateways = self._gateway_rssi.setdefault(mac, {})
        gateways[gateway] = (reported, payload)

        newest = max(when for when, _ in gateways.values())
        best_gateway, (_, best) = max(
            (
                (gw, entry)
                for gw, entry in gateways.items()
                if newest - entry[0] <= RSSI_RECENT
                and isinstance(entry[1].get("rssi"), int | float)
            ),
            key=lambda item: item[1][1]["rssi"],
            default=(gateway, (reported, payload)),
        )
        return Reading(best, retained, best_gateway)
