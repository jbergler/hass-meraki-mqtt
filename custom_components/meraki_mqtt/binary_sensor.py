"""True/false states from MT sensors."""

from __future__ import annotations

from dataclasses import dataclass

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


@dataclass(frozen=True, kw_only=True)
class MerakiBinarySensorDescription(BinarySensorEntityDescription, MetricMixin):
    """Describes one binary sensor and where its value comes from."""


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
        value = reading.payload.get(self._description.field)
        self._attr_is_on = value if isinstance(value, bool) else None
