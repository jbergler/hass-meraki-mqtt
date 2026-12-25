"""True/false states from MT sensors."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import MerakiConfigEntry, MerakiCoordinator
from .entity import MerakiEntity, MetricMixin, async_setup_metric_entities
from .models import Reading

PARALLEL_UPDATES = 0


def _boolean(value: Any) -> bool | None:
    """A JSON boolean as is; anything else (a truthy string) is unknown."""
    return value if isinstance(value, bool) else None


def _is(expected: str) -> Callable[[Any], bool | None]:
    """On when the field is `expected`, for fields Meraki sends as words."""
    return lambda value: value == expected if isinstance(value, str) else None


@dataclass(frozen=True, kw_only=True)
class MerakiBinarySensorDescription(BinarySensorEntityDescription, MetricMixin):
    """Describes one binary sensor and where its value comes from."""

    is_on_fn: Callable[[Any], bool | None] = _boolean


BINARY_SENSORS: tuple[MerakiBinarySensorDescription, ...] = (
    MerakiBinarySensorDescription(
        key="door",
        metric="door",
        field="open",
        device_class=BinarySensorDeviceClass.DOOR,
    ),
    MerakiBinarySensorDescription(
        key="moisture",
        metric="waterDetection",
        field="wet",
        device_class=BinarySensorDeviceClass.MOISTURE,
    ),
    MerakiBinarySensorDescription(
        key="usb_power",
        translation_key="usb_power",
        metric="usbPowered",
        field="usbPowered",
        device_class=BinarySensorDeviceClass.POWER,
        entity_category=EntityCategory.DIAGNOSTIC,
        icon="mdi:power-plug",
    ),
    MerakiBinarySensorDescription(
        key="tamper",
        metric="tamperDetection",
        field="tamperDetection",
        device_class=BinarySensorDeviceClass.TAMPER,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    MerakiBinarySensorDescription(
        key="battery_cover",
        translation_key="battery_cover",
        metric="batteryCoverPresent",
        field="batteryCoverPresent",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    MerakiBinarySensorDescription(
        key="poe_power",
        translation_key="poe_power",
        metric="poePowered",
        field="poePowered",
        device_class=BinarySensorDeviceClass.POWER,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    # MT40: whether the outlet the sensor controls is live, whether the
    # physical lockout switch allows remote control, and a power cycle running.
    MerakiBinarySensorDescription(
        key="downstream_power",
        translation_key="downstream_power",
        metric="downstreamPowerStatus",
        field="downstreamPower",
        device_class=BinarySensorDeviceClass.POWER,
        is_on_fn=_is("on"),
    ),
    MerakiBinarySensorDescription(
        key="remote_power_control",
        translation_key="remote_power_control",
        metric="downstreamPowerStatus",
        field="remotePowerControl",
        entity_category=EntityCategory.DIAGNOSTIC,
        is_on_fn=_is("enabled"),
    ),
    MerakiBinarySensorDescription(
        key="power_cycle",
        translation_key="power_cycle",
        metric="downstreamPowerStatus",
        field="powerCycleState",
        device_class=BinarySensorDeviceClass.RUNNING,
        is_on_fn=_is("running"),
    ),
    MerakiBinarySensorDescription(
        key="cable_connected",
        translation_key="cable_connected",
        metric="cableConnected",
        field="cableConnected",
        device_class=BinarySensorDeviceClass.PLUG,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MerakiConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create binary sensors as their metrics are first reported."""
    await async_setup_metric_entities(
        hass,
        entry,
        async_add_entities,
        domain="binary_sensor",
        descriptions=BINARY_SENSORS,
        factory=_create,
    )


def _create(
    coordinator: MerakiCoordinator,
    mac: str,
    description: MerakiBinarySensorDescription,
) -> MerakiBinarySensor:
    return MerakiBinarySensor(coordinator, mac, description)


class MerakiBinarySensor(
    MerakiEntity[MerakiBinarySensorDescription], BinarySensorEntity
):
    """A binary sensor whose state is one boolean field of the latest payload."""

    def _apply(self, reading: Reading) -> None:
        self._attr_is_on = self._description.is_on_fn(
            reading.payload.get(self._description.field)
        )
