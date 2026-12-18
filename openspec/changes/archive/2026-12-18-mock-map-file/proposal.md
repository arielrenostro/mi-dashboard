# Proposal

## Why

The mock source replays a telemetry log but invents everything else: the VE map, the ignition map, the breakpoints and the `#X02` block are fixed values in `mock_log.py`. A developer cannot rehearse the VE calibration, the ignition tuning or the engine-phase screens against the maps of a real tune. `dashboard/tests/data/mock_map.csv` already holds such a tune (a dump of the ECU's response lines), but nothing reads it.

## What Changes

- New setting `connection.mock_map`: path of a CSV file with the ECU maps (default empty = keep today's fixed values).
- When it is set and readable, the mock source loads from it: the 16 VE rows (`#F01`..`#F16`), the 16 ignition rows (`#I01`..`#I16`), the RPM and MAP breakpoints (`#I20`, `#I21`) and the `#X02` parameter block. Every other line (`#A`, `#T`, `#C`, `#G`, `#X01`, ..., blank lines) is ignored.
- Anything missing or malformed in the file falls back, piece by piece, to the fixed value in use today; an absent or unreadable file falls back entirely. The mock never reports errors.
- `dashboard/config.mock.json` points `connection.mock_map` at `tests/data/mock_map.csv`.
- `connection.mock_map` is added to the exceptions of "Every setting is on the Settings screen" instead of getting a Settings row (see design: this grows a list that the spec says may only shrink).

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `ecu-connection`: the mock publishes the VE map, the ignition map and the breakpoints, and keeps the `#X02` block, from the map file when one is configured (new requirement "Mock map file"; the three mock requirements that say "fixed" now name the file as the alternative).
- `app-configuration`: new key `connection.mock_map` in the supported settings; it joins the list of settings that stay off the Settings screen.

## Impact

- `dashboard/app/ecu_connection/mock_log.py`: map loading and fallback; `dashboard/main.py`: pass the new setting to the mock.
- `dashboard/app/config.py`: new `AppConfigConnection.mock_map` attribute.
- `dashboard/app/ui/settings/screen.py`: `SETTINGS_BACKLOG` gets one entry.
- `dashboard/config.mock.json`: new key.
- Tests: `tests/test_ecu_connection_mock.py`, `tests/test_app_configuration.py`.
- No effect on the serial source, the UI or the stored `config.json` of a real setup (the key is optional).
