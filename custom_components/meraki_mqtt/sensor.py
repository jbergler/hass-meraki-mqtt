"""Numeric and text readings from MT sensors."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from homeassistant.components.sensor import (
    RestoreSensor,
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    EntityCategory,
    UnitOfApparentPower,
    UnitOfDensity,
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfEnergy,
    UnitOfFrequency,
    UnitOfPower,
    UnitOfRatio,
    UnitOfSoundPressure,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import MerakiConfigEntry, MerakiCoordinator
from .entity import MerakiEntity, MetricMixin, async_setup_metric_entities
from .models import Reading

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class MerakiSensorDescription(SensorEntityDescription, MetricMixin):
    """Describes one sensor entity and where its value comes from."""

    # The payload carries the energy used since the previous report, not a
    # running total, so the entity sums the deltas itself.
    accumulate: bool = False


SENSORS: tuple[MerakiSensorDescription, ...] = (
    MerakiSensorDescription(
        key="temperature",
        metric="temperature",
        field="celsius",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    MerakiSensorDescription(
        key="humidity",
        metric="humidity",
        field="humidity",
        device_class=SensorDeviceClass.HUMIDITY,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    MerakiSensorDescription(
        key="battery",
        metric="batteryPercentage",
        field="batteryPercentage",
        device_class=SensorDeviceClass.BATTERY,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    MerakiSensorDescription(
        key="signal_strength",
        metric="rssi",
        field="rssi",
        device_class=SensorDeviceClass.SIGNAL_STRENGTH,
        native_unit_of_measurement=SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    MerakiSensorDescription(
        key="air_quality",
        metric="iaqIndex",
        field="iaqIndex",
        device_class=SensorDeviceClass.AQI,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    MerakiSensorDescription(
        key="tvoc",
        metric="tvoc",
        field="tvoc",
        device_class=SensorDeviceClass.VOLATILE_ORGANIC_COMPOUNDS,
        native_unit_of_measurement=UnitOfDensity.MICROGRAMS_PER_CUBIC_METER,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    MerakiSensorDescription(
        key="co2",
        metric="CO2",
        field="CO2",
        device_class=SensorDeviceClass.CO2,
        native_unit_of_measurement=UnitOfRatio.PARTS_PER_MILLION,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    MerakiSensorDescription(
        key="pm25",
        metric="PM2_5MassConcentration",
        field="PM2_5MassConcentration",
        device_class=SensorDeviceClass.PM25,
        native_unit_of_measurement=UnitOfDensity.MICROGRAMS_PER_CUBIC_METER,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    MerakiSensorDescription(
        key="noise",
        metric="ambientNoise",
        field="ambientNoise",
        device_class=SensorDeviceClass.SOUND_PRESSURE,
        native_unit_of_measurement=UnitOfSoundPressure.WEIGHTED_DECIBEL_A,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    MerakiSensorDescription(
        key="voltage",
        metric="mainsVolts",
        field="mainsVolts",
        device_class=SensorDeviceClass.VOLTAGE,
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    MerakiSensorDescription(
        key="current",
        metric="mainsCurrent",
        field="mainsCurrent",
        device_class=SensorDeviceClass.CURRENT,
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    MerakiSensorDescription(
        key="power",
        metric="mainsRealPower",
        field="mainsRealPower",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    MerakiSensorDescription(
        key="apparent_power",
        metric="mainsApparentPower",
        field="mainsApparentPower",
        device_class=SensorDeviceClass.APPARENT_POWER,
        native_unit_of_measurement=UnitOfApparentPower.VOLT_AMPERE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    MerakiSensorDescription(
        key="power_factor",
        metric="mainsPowerFactor",
        field="mainsPowerFactor",
        device_class=SensorDeviceClass.POWER_FACTOR,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    MerakiSensorDescription(
        key="frequency",
        metric="mainsFrequency",
        field="mainsFrequency",
        device_class=SensorDeviceClass.FREQUENCY,
        native_unit_of_measurement=UnitOfFrequency.HERTZ,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    MerakiSensorDescription(
        key="energy",
        metric="mainsDeltaEnergy",
        field="mainsDeltaEnergy",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.WATT_HOUR,
        state_class=SensorStateClass.TOTAL_INCREASING,
        accumulate=True,
    ),
    # aqmScores carries a qualitative rating (Excellent, Good, Fair, ...) for
    # each air quality metric in one message.
    MerakiSensorDescription(
        key="temperature_score",
        translation_key="temperature_score",
        metric="aqmScores",
        field="temperature",
    ),
    MerakiSensorDescription(
        key="humidity_score",
        translation_key="humidity_score",
        metric="aqmScores",
        field="humidity",
    ),
    MerakiSensorDescription(
        key="tvoc_score",
        translation_key="tvoc_score",
        metric="aqmScores",
        field="tvoc",
    ),
    MerakiSensorDescription(
        key="noise_score",
        translation_key="noise_score",
        metric="aqmScores",
        field="ambientNoise",
    ),
    MerakiSensorDescription(
        key="co2_score",
        translation_key="co2_score",
        metric="aqmScores",
        field="CO2",
    ),
    MerakiSensorDescription(
        key="pm25_score",
        translation_key="pm25_score",
        metric="aqmScores",
        field="PM2_5MassConcentration",
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MerakiConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create sensors as their metrics are first reported."""
    await async_setup_metric_entities(
        hass,
        entry,
        async_add_entities,
        domain="sensor",
        descriptions=SENSORS,
        factory=_create,
    )


def _create(
    coordinator: MerakiCoordinator, mac: str, description: MerakiSensorDescription
) -> MerakiSensor:
    cls = MerakiEnergySensor if description.accumulate else MerakiSensor
    return cls(coordinator, mac, description)


class MerakiSensor(MerakiEntity[MerakiSensorDescription], SensorEntity):
    """A sensor whose state is one field of the latest payload."""

    def _apply(self, reading: Reading) -> None:
        self._attr_native_value = reading.payload.get(self._description.field)
        # RSSI is reported per gateway; say which one the value is from.
        self._attr_extra_state_attributes = (
            {"gateway": reading.gateway} if reading.gateway else {}
        )


class MerakiEnergySensor(MerakiSensor, RestoreSensor):
    """Running energy total built from the per-report deltas Meraki sends.

    The total survives restarts through the restored state. Retained messages
    are not counted: the broker replays the last delta on every reconnect, and
    it was already counted when it first arrived.
    """

    _total: float = 0.0

    async def async_added_to_hass(self) -> None:
        """Pick the running total back up after a restart."""
        await super().async_added_to_hass()
        last = await self.async_get_last_sensor_data()
        if last and isinstance(last.native_value, int | float | Decimal):
            # Add rather than assign: a delta may already have been counted
            # between construction and now.
            self._total += float(last.native_value)
            self._attr_native_value = self._total
            self.async_write_ha_state()

    def _apply(self, reading: Reading) -> None:
        delta = reading.payload.get(self._description.field)
        if not reading.retained and isinstance(delta, int | float):
            self._total += delta
        self._attr_native_value = self._total
