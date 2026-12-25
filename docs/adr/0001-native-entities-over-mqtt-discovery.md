# Create native entities instead of publishing MQTT discovery

The Node-RED flow this integration replaces subscribed to Meraki's telemetry, then published a retained `homeassistant/<component>/<mac>/<sensor>/config` discovery message per metric, with `state_topic` pointing back at Meraki's own topic and a `value_template` to pick the field. HA's MQTT integration then created the entities.

We subscribe to the same telemetry and create the entities ourselves instead.

- **Discovery messages are state on the broker.** Retained configs outlive the flow, go stale when a sensor is renamed or removed, and need cleaning by hand. Native entities leave nothing behind.
- **Several flow behaviours were approximations of what native entities do correctly.** Energy was summed with a Jinja template reading its own previous state, which resets to zero when the entity is unavailable; a `RestoreSensor` keeps the total. The "Button Pressed" HA button had its `command_topic` set to Meraki's telemetry topic, so pressing it published back into the sensor stream; an `event` entity models a press without that. Signal strength was labelled `dB` although Meraki sends `dBm`.
- **Names and firmware need the Dashboard anyway.** Telemetry identifies a sensor only by MAC, so the Dashboard API lookup stays; doing it inside an integration gives it a config flow, reauth and a device registry entry rather than a secret node and a global context.

The cost is that entities now belong to this integration. Users migrating must delete the old retained discovery topics, and entity IDs change unless they rename the new ones.

We still depend on HA's `mqtt` integration for the broker connection, rather than opening our own, so the broker settings stay in one place.
