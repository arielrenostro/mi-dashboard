# Design

## Context

`EcuConnectionMock` (`dashboard/app/ecu_connection/mock_log.py`) holds the maps inline: the VE rows in a string in `run()`, the breakpoints as two hardcoded `#I20`/`#I21` strings (used both in `run()` and to answer the breakpoint commands in `send_command()`), a formula for the ignition rows (`_mock_ignition_row`) and the list `_MOCK_X02`. `main.py` builds it with `connection.mock` and `connection.mock_skip_lines`. `dashboard/tests/data/mock_map.csv` has the same response lines the real ECU sends (`#F01`..`#F16`, `#I01`..`#I16`, `#I20`, `#I21`, `#X02`, plus `#A`, `#T`, `#C`, `#G`, `#X01`, ... that no screen uses), 16 integers per line, rows numbered from 01.

## Goals / Non-Goals

**Goals:**
- One place that turns a map file into the maps the mock publishes, with the fixed values as the fallback per piece.
- Keep the mock's contract: it never reports errors and never needs hardware.

**Non-Goals:**
- Loading other blocks of the file (`#A`, `#T`, `#C`, `#G`, `#X01`, `#X03`..`#X15`): no screen reads them.
- Writing back to the file when the VE, ignition or phase screens write rows (writes still only reach the shared state, as today).
- Reading a datalog-format file or reloading the file while the app runs.

## Decisions

**1. A small pure parser, separate from the thread code.**
`parse_map_file(text) -> dict` returns only the pieces that are valid: `ve` (row index → list), `ignition` (row index → list), `rpm_breakpoints`, `map_breakpoints`, `x02`. The mock merges it over a `FIXED` set of defaults built from the current constants. This is testable without threads, sleeps or Qt. *Alternative:* parse inside `run()` — rejected, it is already long and untestable in isolation.

**2. The file is read once, in `__init__`, not in `run()`.**
Reading at construction makes `send_command()` (which answers the breakpoint requests, and can be called before `run()` starts) and `run()` agree on the same breakpoints, and keeps file I/O off the replay thread. An unreadable file (`OSError`, `UnicodeDecodeError`) is logged at warning level and treated as an empty file, so every piece falls back to the fixed value.

**3. Validation is per line: exactly 16 integers, else the line is "not provided".**
This is the contract of `set_ve_map` / `set_ignition_row` (which silently drop rows of another length) and of `#X02` (`X02_LENGTH = 16`). Applying it in the parser means the shared state never receives a half-valid map, and a bad row keeps its fixed row instead of leaving a hole. The last valid line of a repeated code wins (plain dict overwrite). Codes are matched with a strict `#F`/`#I` + two digits pattern, so `#F30`, `#F40`, `#I30`, `#I40` (other ECU tables) are ignored and `#I20`/`#I21` are handled explicitly.

**4. Breakpoint answers use the loaded breakpoints.**
`send_command(MAP_BREAKPOINTS / RPM_BREAKPOINTS)` builds its `#I21;...` / `#I20;...` line from the same values published in `run()`, instead of a second hardcoded string. With no file the lines are identical to today's.

**5. `connection.mock_map` is not on the Settings screen (deviation).**
The project rule (CLAUDE.md, `openspec/config.yaml`, spec "Every setting is on the Settings screen") says a new setting ships with its Settings row and that the list of exceptions may only shrink. This change does the opposite: it adds `connection.mock_map` to `SETTINGS_BACKLOG` and to the exceptions in the spec. Reasons: the Settings screen has no row type for a file path (the same reason `connection.mock` and every sound setting are still exceptions), building one is a change of its own, and the key is a development aid for the mock. It was chosen with that trade-off explained. Alternatives: (a) a path row on the Settings screen — correct by the rule but much larger; (b) no setting, the mock looking for a `mock_map.csv` next to the log file — no rule broken, but implicit. The exception goes away together with the others when path rows exist. A relative path resolves against the working directory, like `connection.mock`.

## Risks / Trade-offs

- [The exception list grows, against its own rule] → recorded here and in the spec delta; it is a single, mock-only key listed next to `connection.mock`.

- [A map file with a different shape than a real ECU] → ignored per line, fixed fallback; nothing crashes and nothing is reported (a warning is logged for an unreadable file only).
- [Rows written by a screen are not saved to the file] → same as today with the fixed maps; non-goal.

## Migration Plan

None: the key is optional and defaults to empty. Rollback is removing the key (or the change).
