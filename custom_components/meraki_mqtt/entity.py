"""Shared entity base and on-demand entity creation for the platforms.

Entities are created per (sensor, metric) as telemetry shows up rather than
from a per-model table: the Dashboard lists a sensor's model but not which
metrics it reports, and the same metric appears on several models. See
`async_setup_metric_entities`.
"""

from __future__ import annotations

from abc import abstractmethod
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Protocol, cast

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import Entity, EntityDescription
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .coordinator import MerakiConfigEntry, MerakiCoordinator
from .models import Reading


@dataclass(frozen=True, kw_only=True)
class MetricMixin:
    """Mixed into every platform's entity description."""

    # Last topic segment the entity reads, e.g. `temperature`.
    metric: str
    # Key inside that topic's JSON payload, e.g. `celsius`.
    field: str
    # Sensor models that always get this entity, before any telemetry arrives.
    # For metrics that are only sent on a physical action (a button press), so
    # the entity would otherwise not exist until the first one.
    models: tuple[str, ...] = ()


class _MetricDescription(Protocol):
    @property
    def key(self) -> str: ...
    @property
    def metric(self) -> str: ...
    @property
    def models(self) -> tuple[str, ...]: ...


def unique_id(mac: str, key: str) -> str:
    """Entity unique ID. MACs contain no `-`, so the first one separates the key."""
    return f"{mac}-{key}"


class MerakiEntity[D: EntityDescription](CoordinatorEntity[MerakiCoordinator]):
    """One reading of one sensor, kept current by dispatcher signals.

    Not available when the Dashboard stops listing the sensor. A failing
    Dashboard poll does not affect availability: readings come over MQTT.
    """

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(
        self, coordinator: MerakiCoordinator, mac: str, description: D
    ) -> None:
        """Initialize and adopt the latest reading, if one is already known."""
        super().__init__(coordinator)
        self.entity_description = description
        self._description = description
        self._mac = mac
        # Every platform's description class mixes in MetricMixin.
        self._metric = cast(MetricMixin, description).metric
        self._reading: Reading | None = None
        self._attr_unique_id = unique_id(mac, description.key)
        self._attr_device_info = coordinator.data[mac].device_info
        if reading := coordinator.readings.get((mac, self._metric)):
            self._take(reading)

    @property
    def available(self) -> bool:
        """Whether the Dashboard still lists this sensor."""
        return self._mac in self.coordinator.data

    async def async_added_to_hass(self) -> None:
        """Listen for this sensor's readings."""
        await super().async_added_to_hass()
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass,
                self.coordinator.signal_reading(self._mac, self._metric),
                self._handle_reading,
            )
        )

    @callback
    def _handle_reading(self, reading: Reading) -> None:
        if self._take(reading):
            self.async_write_ha_state()

    def _take(self, reading: Reading) -> bool:
        """Apply a reading once.

        A brand-new metric reaches the entity twice - through the state
        it was constructed from and through the signal that follows - so the
        same reading must not be applied twice (it would double-count energy).
        """
        if reading is self._reading:
            return False
        self._reading = reading
        self._apply(reading)
        return True

    @abstractmethod
    def _apply(self, reading: Reading) -> None:
        """Copy the reading into the entity's state attributes."""


async def async_setup_metric_entities[D: _MetricDescription](
    hass: HomeAssistant,
    entry: MerakiConfigEntry,
    async_add_entities: AddEntitiesCallback,
    *,
    domain: str,
    descriptions: Sequence[D],
    factory: Callable[[MerakiCoordinator, str, D], Entity],
) -> None:
    """Create a platform's entities as their metrics are first seen.

    Entities already in the registry are recreated immediately, so a restart
    shows them unknown rather than "no longer provided" until the broker
    replays its retained messages or the sensor reports again.
    """
    coordinator = entry.runtime_data
    by_metric: dict[str, list[D]] = {}
    for description in descriptions:
        by_metric.setdefault(description.metric, []).append(description)
    by_key = {description.key: description for description in descriptions}
    created: set[str] = set()

    def build(mac: str, description: D) -> Entity | None:
        uid = unique_id(mac, description.key)
        if uid in created or mac not in coordinator.data:
            return None
        created.add(uid)
        return factory(coordinator, mac, description)

    @callback
    def add_metric(mac: str, metric: str) -> None:
        entities = [
            entity
            for description in by_metric.get(metric, ())
            if (entity := build(mac, description))
        ]
        if entities:
            async_add_entities(entities)

    @callback
    def add_by_model() -> None:
        entities = [
            entity
            for mac, device in coordinator.data.items()
            for description in descriptions
            if device.model in description.models
            and (entity := build(mac, description))
        ]
        if entities:
            async_add_entities(entities)

    registry = er.async_get(hass)
    restored = []
    for reg_entry in er.async_entries_for_config_entry(registry, entry.entry_id):
        if reg_entry.domain != domain:
            continue
        mac, _, key = reg_entry.unique_id.partition("-")
        if (description := by_key.get(key)) and (entity := build(mac, description)):
            restored.append(entity)
    if restored:
        async_add_entities(restored)

    entry.async_on_unload(
        async_dispatcher_connect(hass, coordinator.signal_new_metric, add_metric)
    )
    add_by_model()
    # Sensors the Dashboard lists later.
    entry.async_on_unload(coordinator.async_add_listener(add_by_model))
    # Readings that arrived before this platform finished loading.
    for mac, metric in list(coordinator.readings):
        add_metric(mac, metric)
