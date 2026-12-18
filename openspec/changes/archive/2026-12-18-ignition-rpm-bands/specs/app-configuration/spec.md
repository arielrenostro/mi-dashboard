## MODIFIED Requirements

### Requirement: Supported settings
The system SHALL support the following settings and defaults. An `ignition_tuning.rpm_min`, `ignition_tuning.rpm_max` or `ignition_tuning.rpm_step` that is not a whole number greater than 0 (a boolean is not a number) SHALL take its default, and an `rpm_max` below `rpm_min` SHALL be replaced by `rpm_min` plus `rpm_step`, so the configuration always yields a valid range and step.

| Key | Meaning | Default |
|---|---|---|
| `connection.port` | Serial port name | empty |
| `connection.baudrate` | Serial baud rate | `115200` |
| `connection.mock` | Path of a CSV file to replay; when non-empty the mock source replaces the serial port | empty (use serial) |
| `connection.mock_skip_lines` | Number of data lines (after the header) the mock source skips on its first pass | `0` |
| `alarm.sound` | Audio file played while any alarm is firing | `alarm.wav` |
| `datalog.path` | Directory where CSV logs are created | not a usable directory (see design.md, Known issues) |
| `datalog.mark_sound` | Audio played when the user marks an event | `alarm.wav` |
| `dashboard.grid` | 2-D list of signal names for the numeric grid | 2 rows: `RPM, VSS, MAP, BOOST, CLT, IAT, POWER` / `LAMBDA, LAMBDA_TARGET, FUEL_TRIM, BOOST_TARGET, INJ_UTIL, IGN, TORQUE` |
| `dashboard.graph` | List of graph groups; each group is a list of signal names sharing one plot | 2 groups: `RPM, MAP` / `LAMBDA, LAMBDA_TARGET, FUEL_TRIM` |
| `dashboard.graph_x_size` | Number of samples kept per graph series | `150` |
| `ve_calibration.ve_sound` | Audio played after VE rows are written to the ECU | `alarm.wav` |
| `ve_calibration.closed_sound` | Audio played when the close-loop key is pressed | `alarm.wav` |
| `ve_calibration.open_sound` | Audio played when the open-loop key is pressed | `alarm.wav` |
| `ignition_tuning.rpm_min` | Lower RPM bound (inclusive) of the analysed range, where the first RPM band starts | `2900` |
| `ignition_tuning.rpm_max` | Upper RPM bound (inclusive) of the analysed range | `3100` |
| `ignition_tuning.rpm_step` | Width in RPM of each RPM band the range is split into | `200` |
| `ignition_tuning.gears` | List of gears in which samples are analysed | `[5]` |
| `ignition_tuning.max_map_kpa` | Highest MAP axis value (inclusive) of the rows changed by the advance offset | `70` |
| `ignition_tuning.max_ignition` | Highest raw ignition value (degrees) a cell can reach | `50` |
| `ignition_tuning.settle_seconds` | Seconds to discard samples after a write or a resume | `5` |
| `ignition_tuning.min_scenario_seconds` | Analysed seconds a scenario needs to be compared | `20` |
| `ignition_tuning.write_sound` | Audio played after ignition rows are written to the ECU | `alarm.wav` |
| `ignition_tuning.ready_sound` | Audio played when the current scenario has enough analysed time | `alarm.wav` |
| `ignition_tuning.pause_sound` | Audio played when the analysis is paused | `alarm.wav` |
| `ignition_tuning.resume_sound` | Audio played when the analysis is resumed | `alarm.wav` |
| `ignition_tuning.discard_sound` | Audio played when a scenario is discarded | `alarm.wav` |

#### Scenario: Mock selected by configuration
- **WHEN** `connection.mock` is a non-empty path
- **THEN** the app replays that file instead of opening a serial port

#### Scenario: Signal names in layout settings
- **WHEN** `dashboard.grid` or `dashboard.graph` contain signal names
- **THEN** each name refers to a signal identifier from the signal catalog (for example `RPM`, `VSS`, `LAMBDA_TARGET`)

#### Scenario: Skip configured
- **WHEN** `connection.mock_skip_lines` is `500`
- **THEN** the mock source starts emitting from the 501st data line of the file

#### Scenario: Mark sound configured
- **WHEN** `datalog.mark_sound` names an audio file
- **THEN** that file is played when an event is marked

#### Scenario: Ignition tuning defaults
- **WHEN** the configuration has no `ignition_tuning` section
- **THEN** the range is 2900 to 3100 RPM in bands of 200 RPM (a single band), the analysed gears are `[5]`, the MAP limit is 70, the ceiling is 50, settling is 5 seconds and the minimum scenario time is 20 seconds

#### Scenario: Ignition tuning band configured
- **WHEN** `ignition_tuning.rpm_min` is `3400` and `ignition_tuning.rpm_max` is `3600`
- **THEN** only samples with RPM from 3400 to 3600 are analysed

#### Scenario: Ignition tuning step configured
- **WHEN** `ignition_tuning.rpm_min` is `2000`, `ignition_tuning.rpm_max` is `5000` and `ignition_tuning.rpm_step` is `500`
- **THEN** the analysis has six RPM bands of 500 RPM, from 2000 to 5000

#### Scenario: Invalid step
- **WHEN** `ignition_tuning.rpm_step` is `"abc"`, `0`, `-100` or `150.5`
- **THEN** the step is 200

#### Scenario: Invalid range values
- **WHEN** `ignition_tuning.rpm_min` or `ignition_tuning.rpm_max` is not a positive whole number
- **THEN** the invalid one takes its default (2900 for the minimum, 3100 for the maximum)

#### Scenario: Maximum below the minimum
- **WHEN** `ignition_tuning.rpm_min` is `4000` and `ignition_tuning.rpm_max` is `3000`
- **THEN** the minimum is 4000 and the maximum is 4200 (the minimum plus the step)

#### Scenario: Ignition tuning gears configured
- **WHEN** `ignition_tuning.gears` is `[4, 5]`
- **THEN** samples in 4th and in 5th gear are analysed

#### Scenario: Previous gear key not read
- **WHEN** the configuration has `ignition_tuning.gear` set to `4` and no `ignition_tuning.gears`
- **THEN** the analysed gears are `[5]`

### Requirement: Every setting is on the Settings screen
Every setting of the configuration file SHALL be editable on the Settings screen (see `settings-screen`). A new setting SHALL be added together with its Settings screen row in the same change. The settings that exist today and are not yet on the screen are the exceptions below, and the list SHALL shrink as they move to the screen and SHALL NOT grow: `connection.port`, `connection.baudrate`, `connection.mock`, `connection.mock_skip_lines`, `alarm.sound`, `datalog.path`, `datalog.mark_sound`, `dashboard.grid`, `dashboard.graph`, `dashboard.graph_x_size`, `ve_calibration.ve_sound`, `ve_calibration.closed_sound`, `ve_calibration.open_sound`, `ignition_tuning.gears`, `ignition_tuning.max_map_kpa`, `ignition_tuning.max_ignition`, `ignition_tuning.write_sound`, `ignition_tuning.ready_sound`, `ignition_tuning.pause_sound`, `ignition_tuning.resume_sound` and `ignition_tuning.discard_sound`.

#### Scenario: Setting with a row
- **WHEN** the settings of the configuration are compared with the rows of the Settings screen and the exceptions
- **THEN** `gyro.port`, `ignition_tuning.max_tilt_deg`, `ignition_tuning.rpm_min`, `ignition_tuning.rpm_max`, `ignition_tuning.rpm_step`, `ignition_tuning.settle_seconds` and `ignition_tuning.min_scenario_seconds` have a row

#### Scenario: Setting without a row
- **WHEN** a setting exists in the configuration that has no Settings screen row and is not in the list of exceptions
- **THEN** the comparison fails, so a new setting cannot be added without its row
