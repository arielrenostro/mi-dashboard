# Tasks

## 1. Setting `connection.mock_map`

- [x] 1.1 Add `mock_map: str` (default `''`) to `AppConfigConnection` in `dashboard/app/config.py`.
- [x] 1.2 Add `connection.mock_map` to `SETTINGS_BACKLOG` in `dashboard/app/ui/settings/screen.py` (deviation recorded in design.md, decision 5); no Settings row.
- [x] 1.3 Pass `config.connection.mock_map` to `EcuConnectionMock` in `dashboard/main.py`.
- [x] 1.4 Add `"mock_map": "tests/data/mock_map.csv"` to `connection` in `dashboard/config.mock.json`.
- [x] 1.5 Tests in `dashboard/tests/test_app_configuration.py`: default is empty ("Mock map setting / Default"), a configured path is read ("Map file configured"), and the coverage test still passes with the key in the exceptions ("Exception to the Settings screen").

## 2. Map file parser

- [x] 2.1 In `dashboard/app/ecu_connection/mock_log.py`, add a pure function that parses the text of a map file into the valid pieces (`#F01`..`#F16`, `#I01`..`#I16`, `#I20`, `#I21`, `#X02`; exactly 16 integers; other codes, blank lines and malformed lines ignored; last valid line wins).
- [x] 2.2 Tests in `dashboard/tests/test_ecu_connection_mock.py` (new section "map file"), through the real `tests/data/mock_map.csv` and small inline texts: rows by number, breakpoints and `#X02` ("Mock map file content"), other lines ignored, partial file, malformed row (15 values, `abc`), repeated code ("Mock map file fallback").

## 3. Mock uses the map file

- [x] 3.1 `EcuConnectionMock.__init__` takes `map_file` (default empty), reads it once, and merges the parsed pieces over the fixed maps; an unreadable file is logged as a warning and treated as empty.
- [x] 3.2 `run()` publishes the merged VE rows, ignition rows and breakpoints; `send_command()` answers the breakpoint commands from the merged breakpoints (same lines as today when there is no file); the kept `#X02` block starts from the merged block.
- [x] 3.3 Tests in `dashboard/tests/test_ecu_connection_mock.py` for "Mock map file source" (file configured, setting empty keeps the fixed maps, missing file falls back and the replay still runs without errors), "Mock ignition map" and "Mock parameter block" with a file (`#X02` request answered with the file's block; write then request still works), and breakpoint command answers with a file.
- [x] 3.4 Keep the existing mock tests unchanged and passing (no file = same behavior).

## 4. Verification

- [x] 4.1 Run the full suite (`python -m pytest`, from `dashboard/`) and confirm it passes.
- [x] 4.2 Manual check (the screens need a display): run `MI_DASHBOARD_CONFIG_FILE=config.mock.json python main.py` and confirm the VE calibration and ignition tuning screens show the rows of `tests/data/mock_map.csv` (for example VE row 1 starts with 450, ignition row 1 with 16).
