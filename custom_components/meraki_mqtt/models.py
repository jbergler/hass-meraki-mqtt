"""Plain data types: Dashboard devices and decoded MQTT telemetry."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, NamedTuple

from homeassistant.helpers.device_registry import DeviceInfo

from .const import DOMAIN, MANUFACTURER

# Prefix segments of every Meraki MT topic; segment 3 is the network ID and
# segment 4 is the literal "ble".
_TOPIC_PREFIX = ("meraki", "v1", "mt")
_FIRST_METRIC_SEGMENT = 6


@dataclass(frozen=True, slots=True)
class MerakiDevice:
    """One MT sensor as listed by the Dashboard API."""

    mac: str
    serial: str
    name: str
    model: str
    firmware: str | None
    url: str | None
    network_id: str | None

    @classmethod
    def from_api(cls, raw: dict[str, Any]) -> MerakiDevice:
        """Build from one entry of `GET /organizations/{id}/devices`."""
        mac = str(raw["mac"]).lower()
        return cls(
            mac=mac,
            serial=raw["serial"],
            name=raw.get("name") or mac,
            model=raw["model"],
            firmware=raw.get("firmware") or None,
            url=raw.get("url") or None,
            network_id=raw.get("networkId") or None,
        )

    @property
    def sw_version(self) -> str | None:
        """Dashboard firmware `mt-3-1-0` shown as `MT 3.1.0`."""
        if self.firmware is None:
            return None
        return self.firmware.replace("-", " ", 1).replace("-", ".").upper()

    @property
    def device_info(self) -> DeviceInfo:
        """Registry description shared by every entity of this sensor."""
        return DeviceInfo(
            identifiers={(DOMAIN, self.mac)},
            manufacturer=MANUFACTURER,
            name=self.name,
            model=self.model,
            serial_number=self.serial,
            sw_version=self.sw_version,
            configuration_url=self.url,
        )


@dataclass(slots=True)
class Reading:
    """Latest payload seen for one (sensor, metric)."""

    payload: dict[str, Any]
    # Replayed by the broker from its retained store rather than reported live.
    # Fine for state, but wrong to count (energy deltas) or announce (button
    # presses) a second time after a restart.
    retained: bool = False
    # MAC of the gateway that heard the sensor; only set for rssi, which is
    # reported per gateway rather than per sensor.
    gateway: str | None = None


class TopicInfo(NamedTuple):
    """What an MT telemetry topic identifies."""

    mac: str
    metric: str
    gateway: str | None


def parse_topic(topic: str) -> TopicInfo | None:
    """Decode an MT telemetry topic, or None when it is not one.

    `meraki/v1/mt/{network}/ble/{mac}/{metric}` is the common shape. RSSI is
    reported from each gateway's point of view as
    `meraki/v1/mt/{network}/ble/{mac}/gateway/{gateway_mac}/rssi`.
    """
    parts = topic.split("/")
    if (
        len(parts) <= _FIRST_METRIC_SEGMENT
        or tuple(parts[:3]) != _TOPIC_PREFIX
        or parts[4] != "ble"
    ):
        return None

    mac = parts[5].lower()
    rest = parts[_FIRST_METRIC_SEGMENT:]
    if len(rest) == 1:
        return TopicInfo(mac, rest[0], None)
    if len(rest) == 3 and rest[0] == "gateway" and rest[2] == "rssi":
        return TopicInfo(mac, "rssi", rest[1].lower())
    return None
