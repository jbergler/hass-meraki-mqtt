# hass-meraki-mqtt

A Home Assistant integration that exposes Meraki MT sensors, whose telemetry Meraki publishes to an MQTT broker.

## Language

**Sensor**:
One Meraki MT device (MT10, MT14, MT30, MT40, ...), identified on the wire by its MAC address and in the Dashboard by its serial. Becomes one Home Assistant device.
_Avoid_: device (ambiguous with HA's device registry), node

**Telemetry**:
The JSON messages a Meraki gateway (an MR access point or MV camera) publishes to the broker on `meraki/v1/mt/{network}/ble/{mac}/{metric}`. Sensors never talk to the broker themselves.
_Avoid_: events, updates

**Metric**:
The last topic segment of a telemetry message (`temperature`, `door`, `aqmScores`, ...). One metric can feed several entities (`aqmScores` feeds six).

**Reading**:
The latest payload received for one (sensor, metric). Entities are created from readings and update from them.

**Retained replay**:
The broker re-delivering the last message of each topic when a client subscribes. Right for state, wrong for anything cumulative or momentary (energy deltas, button presses), so those ignore it.

**Dashboard**:
The Meraki cloud API. Only used to list an organization's sensors so telemetry (MAC only) can be given a name, model and firmware. Never carries readings.

**Organization**:
The Dashboard tenant a config entry follows. One config entry per organization.
