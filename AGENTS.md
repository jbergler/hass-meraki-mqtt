# hass-meraki-mqtt

A Home Assistant custom integration (HACS) that turns Cisco Meraki MT sensor telemetry from an MQTT broker into native entities. Domain: `meraki_mqtt`. It replaces a Node-RED flow that published MQTT discovery configs.

## Must not

- **Never commit or push without being asked.**
- **Never restructure `custom_components/meraki_mqtt/` into subpackages** (no `helpers/`, `utils/`, etc.). It is flat on purpose.
- **Never publish MQTT discovery messages** or write to the broker. Entities are native; see `docs/adr/0001-native-entities-over-mqtt-discovery.md`.
- **Never make entity availability depend on the Dashboard poll succeeding.** Readings arrive over MQTT and must survive a Dashboard outage. See `docs/architecture.md`.
- **Never suppress a `ty` diagnostic or a pytest warning without first checking it isn't a real bug.** See `docs/testing.md`.

## Feedback loop

`script/check` **must pass before every push that opens or updates a PR**: lint, type-check, then the full test suite, in that order, matching CI.

```
script/check
```

No network, broker or real credentials required; the tests use HA's MQTT mock and `aioclient_mock`.

Narrower steps for iteration:

- `script/lint` - ruff format and auto-fix
- `script/lint-check` - ruff format/check without writing (CI parity)
- `script/type-check` - `ty check`
- `script/test [-k name] [-x]` - pytest, extra args pass through

## Conventions

- `translations/en.json` is the source of truth; `strings.json` mirrors it. Entity names that match their device class need no translation key.
- Payload field names (`celsius`, `batteryPercentage`, ...) mirror Meraki's wire format. Keep them exact; the Meraki MQTT guide is the reference.

## Where to look next

- **`docs/architecture.md`** - data flow, entity creation, file map. Read before editing anything under `custom_components/meraki_mqtt/`.
- **`docs/testing.md`** - strict pytest and `ty` detail.
- **`CONTEXT.md`** - domain glossary. Use these exact terms.
- **`docs/adr/`** - architectural decisions.
