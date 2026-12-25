"""Constants for the Meraki MT (MQTT) integration."""

from datetime import timedelta

DOMAIN = "meraki_mqtt"

CONF_ORG_ID = "org_id"

MANUFACTURER = "Cisco Meraki"

# Meraki publishes `meraki/v1/mt/{network_id}/ble/{sensor_mac}/{metric}` (and
# `.../ble/{sensor_mac}/gateway/{gateway_mac}/rssi`). Fixed by Meraki, so not a
# user setting - see models.parse_topic.
MQTT_TOPIC = "meraki/v1/mt/+/ble/#"

# How often the Dashboard device list (names, firmware, model) is refreshed.
# Telemetry itself is pushed over MQTT and never waits on this.
DEVICE_POLL_INTERVAL = timedelta(minutes=5)

TO_REDACT = {
    "api_key",
    "org_id",
    "mac",
    "serial",
    "url",
    "network_id",
    "gateway",
    "name",
    "title",
    "unique_id",
}
