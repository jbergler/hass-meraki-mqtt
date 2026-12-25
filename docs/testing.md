# Testing and type checking

## Strict pytest

`pyproject.toml` sets `filterwarnings = ["error"]` and `--strict-markers`. An unaddressed deprecation warning **fails** the suite. Treat a new warning as a signal, not noise to suppress.

If a warning legitimately originates from a dependency, add a narrowly-scoped `ignore::` entry to `[tool.pytest.ini_options].filterwarnings`.

HA also logs deprecations of its own APIs as `WARNING` lines (for example a deprecated constant) without failing the run. Read the captured log when a test fails and fix those too.

## Fixtures

`tests/conftest.py` holds the shared setup: a config entry, the Dashboard device list served through `aioclient_mock`, and `setup_integration`, which loads the entry against HA's mocked MQTT broker (`mqtt_mock`). Tests inject telemetry with `async_fire_mqtt_message`; pass `retain=True` to simulate the broker's retained replay.

The MQTT client leaves a periodic timer behind, so `conftest.py` overrides `expected_lingering_timers`.

No test needs a network, a broker or real credentials.

## Type checker: `ty`

This repo uses [`ty`](https://github.com/astral-sh/ty). Where `ty` flags a genuine stub-precision limitation, the fix is a narrow `# ty: ignore[rule] - reason` on that exact line. Before reaching for one, check that the diagnostic is not a real bug.
