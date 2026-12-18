## MODIFIED Requirements

### Requirement: Every setting is on the Settings screen
Every setting of the configuration file SHALL be editable on the Settings screen (see `settings-screen`). A new setting SHALL be added together with its Settings screen row in the same change. The settings that exist today and are not yet on the screen are the exceptions below, and the list SHALL shrink as they move to the screen and SHALL NOT grow: `connection.port`, `connection.baudrate`, `connection.mock`, `connection.mock_skip_lines`, `connection.mock_map`, `alarm.sound`, `datalog.path`, `datalog.mark_sound`, `dashboard.grid`, `dashboard.graph`, `dashboard.graph_x_size`, `ve_calibration.ve_sound`, `ve_calibration.closed_sound`, `ve_calibration.open_sound`, `ignition_tuning.gears`, `ignition_tuning.max_map_kpa`, `ignition_tuning.max_ignition`, `ignition_tuning.write_sound`, `ignition_tuning.ready_sound`, `ignition_tuning.pause_sound`, `ignition_tuning.resume_sound` and `ignition_tuning.discard_sound`.

#### Scenario: Setting with a row
- **WHEN** the settings of the configuration are compared with the rows of the Settings screen and the exceptions
- **THEN** `gyro.port`, `ignition_tuning.max_tilt_deg`, `ignition_tuning.rpm_min`, `ignition_tuning.rpm_max`, `ignition_tuning.rpm_step`, `ignition_tuning.settle_seconds` and `ignition_tuning.min_scenario_seconds` have a row

#### Scenario: Setting without a row
- **WHEN** a setting exists in the configuration that has no Settings screen row and is not in the list of exceptions
- **THEN** the comparison fails, so a new setting cannot be added without its row

## ADDED Requirements

### Requirement: Mock map setting
The system SHALL support the setting `connection.mock_map`, in addition to those in "Supported settings": the path of a CSV file with the ECU maps that the mock source loads (see `ecu-connection`). Its default SHALL be empty, which keeps the fixed maps of the mock source. The setting only matters when `connection.mock` is non-empty.

#### Scenario: Default
- **WHEN** the configuration has no `connection.mock_map`
- **THEN** it is empty

#### Scenario: Map file configured
- **WHEN** `connection.mock_map` is `tests/data/mock_map.csv`
- **THEN** the mock source loads its maps from that file

#### Scenario: Exception to the Settings screen
- **WHEN** the settings of the configuration are compared with the rows of the Settings screen and the exceptions
- **THEN** `connection.mock_map` is in the exceptions and the comparison passes
