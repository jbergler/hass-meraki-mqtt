"""Test topic decoding and Dashboard device mapping."""

import pytest

from custom_components.meraki_mqtt.models import MerakiDevice, TopicInfo, parse_topic

from .conftest import MT10_MAC, NETWORK, api_device


@pytest.mark.parametrize(
    ("topic", "expected"),
    [
        (
            f"meraki/v1/mt/{NETWORK}/ble/54:6C:0E:8A:9E:81/temperature",
            TopicInfo(MT10_MAC, "temperature", None),
        ),
        (
            f"meraki/v1/mt/{NETWORK}/ble/54:6C:0E:8A:9E:81/PM2_5MassConcentration",
            TopicInfo(MT10_MAC, "PM2_5MassConcentration", None),
        ),
        (
            f"meraki/v1/mt/{NETWORK}/ble/54:6C:0E:8A:9E:81/gateway/34:56:FE:A2:D4:FA/rssi",
            TopicInfo(MT10_MAC, "rssi", "34:56:fe:a2:d4:fa"),
        ),
    ],
)
def test_parse_topic(topic: str, expected: TopicInfo) -> None:
    """MACs are lower-cased and per-gateway RSSI becomes the rssi metric."""
    assert parse_topic(topic) == expected


@pytest.mark.parametrize(
    "topic",
    [
        "meraki/v1/mv/N_1/ble/54:6C:0E:8A:9E:81/temperature",
        f"meraki/v1/mt/{NETWORK}/ble/54:6C:0E:8A:9E:81",
        f"meraki/v1/mt/{NETWORK}/wifi/54:6C:0E:8A:9E:81/temperature",
        f"meraki/v1/mt/{NETWORK}/ble/54:6C:0E:8A:9E:81/gateway/34:56:FE:A2:D4:FA/snr",
        f"meraki/v1/mt/{NETWORK}/ble/54:6C:0E:8A:9E:81/a/b",
    ],
)
def test_parse_topic_rejects_other_topics(topic: str) -> None:
    """Anything that is not MT telemetry is ignored rather than guessed at."""
    assert parse_topic(topic) is None


@pytest.mark.parametrize(
    ("firmware", "expected"),
    [("mt-3-1-0", "MT 3.1.0"), ("mt-12-4-10", "MT 12.4.10"), (None, None), ("", None)],
)
def test_sw_version(firmware: str | None, expected: str | None) -> None:
    """Dashboard firmware names are shown as `MT x.y.z`."""
    device = MerakiDevice.from_api(
        api_device("54:6C:0E:8A:9E:81", "Q3CA", "MT10", "x", firmware=firmware)
    )
    assert device.sw_version == expected


def test_unnamed_device_is_named_after_its_mac() -> None:
    """A sensor without a Dashboard name still gets a usable device name."""
    device = MerakiDevice.from_api(api_device("54:6C:0E:8A:9E:81", "Q3CA", "MT10", ""))
    assert device.mac == MT10_MAC
    assert device.name == MT10_MAC
