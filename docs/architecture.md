# Architecture

Read this before editing anything under `custom_components/meraki_mqtt/`; per-module detail lives in each file's docstring.

## Data flow

Two independent inputs meet in `MerakiCoordinator`:

1. **Telemetry (push).** One subscription to `meraki/v1/mt/+/ble/#` through HA's own `mqtt` integration. `coordinator.async_handle_message` decodes the topic (`models.parse_topic`), stores the payload as a `Reading`, and fires dispatcher signals.
2. **Device list (poll).** `GET /organizations/{id}/devices` every 5 minutes. Supplies name, model, firmware and serial per MAC, and pushes renames into the device registry.

A message from a MAC the Dashboard has not listed yet is dropped; the sensor reports again within 20 minutes.

**Don't** make readings depend on the poll: a Dashboard outage must not make live sensors unavailable. Entity availability only checks that the Dashboard still lists the sensor.

## Entity creation

There is no per-model table of what a sensor reports. `entity.async_setup_metric_entities` creates a platform's entities the first time a (sensor, metric) is seen (`signal_new_metric`), and on startup recreates every entity already in the entity registry so a restart shows them as unknown instead of "no longer provided". After a restart the broker's retained messages normally repopulate state immediately.

Each platform declares a tuple of entity descriptions (`SENSORS`, `BINARY_SENSORS`, `EVENTS`) carrying the `metric` and payload `field` they read.

## Retained replay

`Reading.retained` is set from the MQTT message. Energy (`MerakiEnergySensor`) and events (`MerakiEvent`) ignore retained readings; everything else uses them as state. See `CONTEXT.md`.

## File map

- `api.py` - Dashboard client: organizations, MT device list with pagination.
- `config_flow.py` - API key, organization choice, reauth.
- `const.py` - domain, config keys, topic filter, poll interval, diagnostics redaction.
- `coordinator.py` - `MerakiCoordinator`: device poll, telemetry handling, dispatcher signals.
- `diagnostics.py` - device list and latest payloads, redacted.
- `entity.py` - `MerakiEntity` base and on-demand entity creation.
- `models.py` - `MerakiDevice`, `Reading`, `parse_topic`.
- `sensor.py`, `binary_sensor.py`, `event.py` - entity platforms and their descriptions.
- `translations/` - `en.json` is the source of truth.
