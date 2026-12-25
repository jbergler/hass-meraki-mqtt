# hass-meraki-mqtt

Home Assistant integration for Cisco Meraki MT sensors. It reads the telemetry Meraki publishes to your MQTT broker and creates native entities. The Meraki Dashboard API supplies sensor names, models and firmware.

It replaces the Node-RED flow that published MQTT discovery messages for the same data.

## Features

- Temperature, humidity, air quality (IAQ, TVOC, CO2, PM2.5, noise), battery and signal strength
- Door, water leak, tamper, USB power, battery cover and cable state
- MT30 button presses and general purpose button presses as event entities
- MT40 power metrics: volts, amps, watts, apparent power, power factor, frequency, and a running energy total
- Entities are created when a sensor first reports a metric, so there is no per-model list to maintain
- Sensor names and firmware stay in sync with the Dashboard

## What you need

| Goal | What you need |
|---|---|
| Receive telemetry | An MQTT broker, the Home Assistant [MQTT integration](https://www.home-assistant.io/integrations/mqtt/) connected to it, and [MT MQTT](https://documentation.meraki.com/IoT/MT_-_Sensors/Design_and_Configure/MT_MQTT_Setup_Guide) enabled in the Dashboard |
| Name sensors | A Dashboard API key with read access to the organization |

Meraki publishes `meraki/v1/mt/{network}/ble/{mac}/{metric}` through the MR access points and MV cameras the sensors connect to. The topic is fixed by Meraki; if you bridge it under another prefix, this integration will not see it.

## Installation

1. Install from the Home Assistant Marketplace and restart Home Assistant.

   [![Open your Home Assistant instance and open this repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=jbergler&repository=hass-meraki-mqtt&category=integration)

   The link opens HACS on Home Assistant before 2026.11.
2. Add the integration.

   [![Open your Home Assistant instance and start setting up Meraki MT (MQTT).](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=meraki_mqtt)
3. Enter a Dashboard API key (**My profile > API access**). If the key sees several organizations, pick one. Add the integration again for each further organization.

Sensors appear as they report. Most report every 20 minutes. If your broker keeps retained messages, entities fill in as soon as the integration subscribes.

## Entities

| Sensor | Entities |
|---|---|
| MT10, MT11, MT14, MT15 | Temperature, humidity, and on MT14/MT15 air quality index, TVOC, CO2, PM2.5, noise and a qualitative score for each |
| MT12 | Moisture, cable connected |
| MT20 | Door |
| MT30 | Button (short press, long press) |
| MT40 | Voltage, current, power, apparent power, power factor, frequency, energy, downstream power, remote power control, power cycle |
| All | Battery, signal strength, tamper, USB power, PoE power, battery cover where reported |

Signal strength is the strongest report from any gateway in the last 30 minutes, with that gateway as an attribute, because several gateways usually hear each sensor at very different strengths.

Energy is a running total. Meraki reports the energy used since the last message, and the integration adds those up. The total survives restarts, and starts at zero when the entity is first created.

## Replacing the Node-RED flow

1. Stop or delete the flow.
2. Remove the retained discovery messages it left on the broker, or the old entities stay behind as duplicates. With Mosquitto:

   ```
   mosquitto_sub -h <broker> -t 'homeassistant/+/+/+/config' -v --retained-only -W 2
   mosquitto_pub -h <broker> -t '<each topic that belongs to a Meraki sensor>' -r -n
   ```

   Discovery topics from this flow have the shape `homeassistant/<component>/<mac-with-dashes>/<sensor>/config`.
3. Add this integration. Entity IDs change; rename the new entities if automations depend on the old IDs.

Differences from the flow:

- Signal strength is in dBm, as Meraki sends it, rather than dB.
- The flow's "Button Pressed" HA button is now an event entity. The button published back to Meraki's telemetry topic when pressed; the event entity only reports presses.
- Numeric sensors have a state class, so they appear in long-term statistics.

## Development

```
script/check
```

runs lint, type-check and the tests. See `AGENTS.md` and `docs/` for the layout and decisions.
