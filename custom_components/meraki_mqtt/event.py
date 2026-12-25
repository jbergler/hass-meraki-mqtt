"""Button presses from MT sensors.

Events are only fired for live messages. The broker replays the last button
message on every reconnect, and announcing that again would look like a press
that never happened.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.event import (
    EventDeviceClass,
    EventEntity,
    EventEntityDescription,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import MerakiConfigEntry, MerakiCoordinator
from .entity import MerakiEntity, MetricMixin, async_setup_metric_entities
from .models import Reading

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class MerakiEventDescription(EventEntityDescription, MetricMixin):
    """Describes one event entity and how a payload maps to an event."""

    # Turns the payload field into one of `event_types`, or None for "no event".
    event_for: Callable[[Any], str | None]
    # Extra payload fields passed along as event attributes.
    attributes: tuple[str, ...] = ()


EVENTS: tuple[MerakiEventDescription, ...] = (
    # MT30: the action is `shortPress` or `longPress`, reported on release.
    MerakiEventDescription(
        key="button",
        translation_key="button",
        metric="buttonReleased",
        field="action",
        models=("MT30",),
        device_class=EventDeviceClass.BUTTON,
        event_types=["shortPress", "longPress"],
        event_for=lambda value: value,
        attributes=("pressDuration", "sequenceNumber"),
    ),
    # General purpose button on other models: only ever reports `true`.
    MerakiEventDescription(
        key="button_pressed",
        translation_key="button_pressed",
        metric="buttonPressed",
        field="buttonPressed",
        device_class=EventDeviceClass.BUTTON,
        event_types=["pressed"],
        event_for=lambda value: "pressed" if value is True else None,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MerakiConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create event entities as their metrics are first reported."""
    await async_setup_metric_entities(
        hass,
        entry,
        async_add_entities,
        domain="event",
        descriptions=EVENTS,
        factory=_create,
    )


def _create(
    coordinator: MerakiCoordinator, mac: str, description: MerakiEventDescription
) -> MerakiEvent:
    return MerakiEvent(coordinator, mac, description)


class MerakiEvent(MerakiEntity[MerakiEventDescription], EventEntity):
    """Fires an event for each live button message."""

    def _apply(self, reading: Reading) -> None:
        if reading.retained:
            return
        description = self._description
        event_type = description.event_for(reading.payload.get(description.field))
        if event_type not in (description.event_types or ()):
            return
        self._trigger_event(
            event_type,
            {
                name: reading.payload[name]
                for name in description.attributes
                if name in reading.payload
            },
        )
