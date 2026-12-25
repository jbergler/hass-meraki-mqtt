"""Test sensor entities."""

import pytest
from pytest_homeassistant.common import (
    MockConfigEntry,
    async_fire_mqtt_message,
    mock_restore_cache_with_extra_data,
)

from custom_components.meraki_mqtt.const import DOMAIN
from homeassistant.core import HomeAssistant, State
from homeassistant.helpers import entity_registry as er

from .conftest import MT10_MAC, MT40_MAC, get_state, topic


async def _fire(hass: HomeAssistant, mac: str, metric: str, payload: str, **kw) -> None:
    async_fire_mqtt_message(hass, topic(mac, metric), payload, **kw)
    await hass.async_block_till_done()


@pytest.mark.parametrize(
    ("metric", "payload", "entity_id", "state"),
    [
        ("temperature", '{"celsius": 22.6, "fahrenheit": 72.7}', "temperature", "22.6"),
        ("humidity", '{"humidity": 62}', "humidity", "62"),
        ("batteryPercentage", '{"batteryPercentage": 87}', "battery", "87"),
        ("iaqIndex", '{"iaqIndex": 85}', "air_quality_index", "85"),
        ("CO2", '{"CO2": 1003, "units": "ppm"}', "carbon_dioxide", "1003"),
        ("PM2_5MassConcentration", '{"PM2_5MassConcentration": 6}', "pm2_5", "6"),
        ("tvoc", '{"tvoc": 32}', "volatile_organic_compounds", "32"),
        ("ambientNoise", '{"ambientNoise": 47}', "sound_pressure", "47"),
    ],
)
async def test_value_comes_from_the_payload_field(
    hass: HomeAssistant,
    setup_integration: MockConfigEntry,
    metric: str,
    payload: str,
    entity_id: str,
    state: str,
) -> None:
    """Each metric is read from the field Meraki documents for it."""
    await _fire(hass, MT10_MAC, metric, payload)

    assert get_state(hass, f"sensor.lounge_{entity_id}").state == state


async def test_mains_metrics(
    hass: HomeAssistant, setup_integration: MockConfigEntry
) -> None:
    """MT40 power metrics map to their own sensors."""
    for metric, value in {
        "mainsVolts": 122.6,
        "mainsCurrent": 0.5,
        "mainsRealPower": 60,
        "mainsApparentPower": 61,
        "mainsPowerFactor": 98,
        "mainsFrequency": 60.0,
    }.items():
        await _fire(hass, MT40_MAC, metric, f'{{"{metric}": {value}}}')

    states = {
        entity: get_state(hass, f"sensor.rack_power_{entity}").state
        for entity in (
            "voltage",
            "current",
            "power",
            "apparent_power",
            "power_factor",
            "frequency",
        )
    }
    assert states == {
        "voltage": "122.6",
        "current": "0.5",
        "power": "60",
        "apparent_power": "61",
        "power_factor": "98",
        "frequency": "60.0",
    }


async def test_aqm_scores_split_into_one_sensor_each(
    hass: HomeAssistant, setup_integration: MockConfigEntry
) -> None:
    """One aqmScores message feeds six qualitative sensors."""
    await _fire(
        hass,
        MT10_MAC,
        "aqmScores",
        '{"temperature": "Excellent", "humidity": "Good", "tvoc": "Fair",'
        ' "PM2_5MassConcentration": "NoData", "ambientNoise": "Good", "CO2": "Excellent"}',
    )

    assert {
        name: get_state(hass, f"sensor.lounge_{name}_score").state
        for name in ("temperature", "humidity", "tvoc", "pm2_5", "noise", "co2")
    } == {
        "temperature": "Excellent",
        "humidity": "Good",
        "tvoc": "Fair",
        "pm2_5": "NoData",
        "noise": "Good",
        "co2": "Excellent",
    }


async def test_rssi_says_which_gateway_heard_the_sensor(
    hass: HomeAssistant, setup_integration: MockConfigEntry
) -> None:
    """RSSI is published per gateway, so the gateway is exposed as an attribute."""
    async_fire_mqtt_message(
        hass,
        f"meraki/v1/mt/L_1/ble/{MT10_MAC.upper()}/gateway/34:56:FE:A2:D4:FA/rssi",
        '{"rssi": -69, "units": "dBm"}',
    )
    await hass.async_block_till_done()

    state = get_state(hass, "sensor.lounge_signal_strength")
    assert state.state == "-69"
    assert state.attributes["gateway"] == "34:56:fe:a2:d4:fa"
    assert state.attributes["unit_of_measurement"] == "dBm"


async def test_retained_message_creates_the_entity(
    hass: HomeAssistant, setup_integration: MockConfigEntry
) -> None:
    """The broker's replay on subscribe is what populates a fresh install."""
    await _fire(hass, MT10_MAC, "humidity", '{"humidity": 51}', retain=True)

    assert get_state(hass, "sensor.lounge_humidity").state == "51"


@pytest.mark.parametrize(
    ("topic_", "payload"),
    [
        (topic("00:00:00:00:00:99", "humidity"), '{"humidity": 1}'),
        (topic(MT10_MAC, "humidity"), "not json"),
        (topic(MT10_MAC, "humidity"), "[1, 2]"),
        (topic(MT10_MAC, "somethingNew"), '{"x": 1}'),
        (f"meraki/v1/mt/L_1/ble/{MT10_MAC}", '{"humidity": 1}'),
    ],
)
async def test_unusable_messages_are_ignored(
    hass: HomeAssistant,
    setup_integration: MockConfigEntry,
    entity_registry: er.EntityRegistry,
    topic_: str,
    payload: str,
) -> None:
    """Unknown sensors, malformed payloads and unknown metrics create nothing."""
    async_fire_mqtt_message(hass, topic_, payload)
    await hass.async_block_till_done()

    # Only the MT30's button, which exists from the start.
    assert set(entity_registry.entities) == {"event.dock_button"}


async def test_energy_sums_the_reported_deltas(
    hass: HomeAssistant, setup_integration: MockConfigEntry
) -> None:
    """Meraki reports energy used since the last message; the sensor totals it."""
    # The first live message must count, even though it also creates the entity.
    await _fire(hass, MT40_MAC, "mainsDeltaEnergy", '{"mainsDeltaEnergy": 5}')
    assert get_state(hass, "sensor.rack_power_energy").state == "5.0"

    await _fire(hass, MT40_MAC, "mainsDeltaEnergy", '{"mainsDeltaEnergy": 7}')
    assert get_state(hass, "sensor.rack_power_energy").state == "12.0"


async def test_energy_ignores_retained_replays(
    hass: HomeAssistant, setup_integration: MockConfigEntry
) -> None:
    """A reconnect replays the last delta; counting it again would inflate the total."""
    await _fire(hass, MT40_MAC, "mainsDeltaEnergy", '{"mainsDeltaEnergy": 5}')
    await _fire(
        hass, MT40_MAC, "mainsDeltaEnergy", '{"mainsDeltaEnergy": 5}', retain=True
    )

    assert get_state(hass, "sensor.rack_power_energy").state == "5.0"


async def test_energy_total_survives_a_restart(
    hass: HomeAssistant,
    mqtt_mock,
    mock_devices,
    config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
) -> None:
    """The total resumes from the restored state, with no message needed first."""
    config_entry.add_to_hass(hass)
    entity = entity_registry.async_get_or_create(
        "sensor",
        DOMAIN,
        f"{MT40_MAC}-energy",
        config_entry=config_entry,
        suggested_object_id="rack_power_energy",
    )
    mock_restore_cache_with_extra_data(
        hass,
        [
            (
                State(entity.entity_id, "500"),
                {
                    "native_value": {
                        "__type": "<class 'decimal.Decimal'>",
                        "decimal_str": "500",
                    },
                    "native_unit_of_measurement": "Wh",
                },
            )
        ],
    )
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    assert get_state(hass, entity.entity_id).state == "500.0"

    await _fire(hass, MT40_MAC, "mainsDeltaEnergy", '{"mainsDeltaEnergy": 25}')
    assert get_state(hass, entity.entity_id).state == "525.0"


async def test_registered_entities_return_without_waiting_for_a_message(
    hass: HomeAssistant,
    mqtt_mock,
    mock_devices,
    config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
) -> None:
    """After a restart entities show unknown, not 'no longer provided'."""
    config_entry.add_to_hass(hass)
    entity = entity_registry.async_get_or_create(
        "sensor",
        DOMAIN,
        f"{MT10_MAC}-humidity",
        config_entry=config_entry,
        suggested_object_id="lounge_humidity",
    )
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    state = get_state(hass, entity.entity_id)
    assert state.state == "unknown"
    assert "restored" not in state.attributes


async def _rssi(hass: HomeAssistant, gateway: str, rssi: int, ts: str, **kw) -> None:
    async_fire_mqtt_message(
        hass,
        f"meraki/v1/mt/L_1/ble/{MT10_MAC.upper()}/gateway/{gateway}/rssi",
        f'{{"ts": "{ts}", "rssi": {rssi}, "units": "dBm"}}',
        **kw,
    )
    await hass.async_block_till_done()


async def test_rssi_reports_the_strongest_recent_gateway(
    hass: HomeAssistant, setup_integration: MockConfigEntry
) -> None:
    """Gateways hear a sensor at very different strengths; the value must not flap."""
    signal = "sensor.lounge_signal_strength"
    await _rssi(hass, "cc:9c:3e:e9:fd:60", -59, "2026-12-25T23:40:00Z")
    await _rssi(hass, "34:56:fe:a3:05:07", -91, "2026-12-25T23:41:00Z")

    state = get_state(hass, signal)
    assert state.state == "-59"
    assert state.attributes["gateway"] == "cc:9c:3e:e9:fd:60"

    # A stronger one takes over.
    await _rssi(hass, "98:18:88:f6:06:20", -40, "2026-12-25T23:42:00Z")
    assert get_state(hass, signal).state == "-40"


async def test_rssi_ignores_gateways_that_stopped_hearing_the_sensor(
    hass: HomeAssistant, setup_integration: MockConfigEntry
) -> None:
    """A strong report older than 30 minutes (vs the newest) is stale."""
    await _rssi(hass, "cc:9c:3e:e9:fd:60", -40, "2026-12-25T22:00:00Z")
    await _rssi(hass, "34:56:fe:a3:05:07", -91, "2026-12-25T23:41:00Z")

    state = get_state(hass, "sensor.lounge_signal_strength")
    assert state.state == "-91"
    assert state.attributes["gateway"] == "34:56:fe:a3:05:07"


async def test_rssi_after_downtime_still_has_a_value(
    hass: HomeAssistant, setup_integration: MockConfigEntry
) -> None:
    """Retained reports may all be old; recency is relative to the newest, not now."""
    await _rssi(hass, "cc:9c:3e:e9:fd:60", -59, "2020-01-01T00:00:00Z", retain=True)

    assert get_state(hass, "sensor.lounge_signal_strength").state == "-59"
