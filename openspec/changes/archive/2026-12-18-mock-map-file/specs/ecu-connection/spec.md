## MODIFIED Requirements

### Requirement: Mock replay
The mock source SHALL, when started, publish a set of breakpoints and a VE map to the shared state: the fixed ones, or those of the map file when `connection.mock_map` is set (see "Mock map file source"). It SHALL skip the first line of the file (the header), then, on its first pass only, skip the number of data lines given by `connection.mock_skip_lines` (default `0`), then emit every following line (trimmed) at one line every 0.1 seconds, and restart from the first data line when it ends without skipping again. Lines that do not start with `#D01` are ignored by downstream consumers. Commands sent to the mock SHALL have no effect on the replay.

#### Scenario: Replay pace
- **WHEN** the mock is running
- **THEN** one line is emitted every 0.1 seconds

#### Scenario: End of file
- **WHEN** the last line has been emitted
- **THEN** the replay restarts from the second line of the file

#### Scenario: Configured skip
- **WHEN** `connection.mock_skip_lines` is `500`
- **THEN** the first emitted line is the 501st data line

#### Scenario: Restart after skip
- **WHEN** the end of the file is reached after a first pass that skipped lines
- **THEN** the replay restarts from the first data line

### Requirement: Mock ignition map
The mock source SHALL, when started, also publish an ignition map (16 rows of 16 values, with the lowest-MAP row at index 0) to the shared state, so the ignition tuning screen can be exercised without hardware. The map is the fixed one, or the one of the map file when `connection.mock_map` is set (see "Mock map file source").

#### Scenario: Mock start
- **WHEN** the mock source starts
- **THEN** all 16 rows of the shared ignition map are published

### Requirement: Mock parameter block
The mock source SHALL keep an initial `#X02` parameter block (16 values): the fixed one (phase Negativa), or the one of the map file when `connection.mock_map` is set (see "Mock map file source"). It SHALL answer an `#X02` command without arguments by emitting the line `#X02;` followed by the current 16 values joined by `;`. An `#X02` command with 16 arguments SHALL replace the kept block and SHALL NOT emit anything. Commands with a different number of arguments SHALL be ignored. This SHALL NOT affect the replay.

#### Scenario: Request
- **WHEN** `#X02` is sent to the mock without arguments
- **THEN** the mock emits `#X02;` plus the 16 initial values

#### Scenario: Write then request
- **WHEN** `#X02` is sent to the mock with 16 values and then without arguments
- **THEN** the second answer carries the values that were written

#### Scenario: Write is silent
- **WHEN** `#X02` is sent to the mock with 16 values
- **THEN** nothing is emitted

#### Scenario: Wrong argument count
- **WHEN** `#X02` is sent to the mock with 5 values
- **THEN** the kept block does not change

## ADDED Requirements

### Requirement: Mock map file source
When `connection.mock_map` is a non-empty path, the mock source SHALL read that file when it starts and use its maps instead of the fixed ones. When the setting is empty, or the file cannot be read, the mock source SHALL use the fixed maps and SHALL NOT report an error.

#### Scenario: Map file configured
- **WHEN** `connection.mock_map` names a readable file with a VE row `#F01`
- **THEN** that row is the one published to the shared state at start

#### Scenario: Setting empty
- **WHEN** `connection.mock_map` is empty
- **THEN** the fixed breakpoints, VE map, ignition map and `#X02` block are used

#### Scenario: File missing
- **WHEN** `connection.mock_map` names a file that does not exist
- **THEN** the fixed maps are used, the replay still runs and no error is reported

### Requirement: Mock map file content
Each line of the map file SHALL be a response line of the ECU: a code starting with `#`, then integers separated by `;`. The mock source SHALL use `#F01` to `#F16` as VE rows 0 to 15, `#I01` to `#I16` as ignition rows 0 to 15, `#I20` as the RPM breakpoints, `#I21` as the MAP breakpoints and `#X02` as the parameter block. A line SHALL be used only with exactly 16 integers; blank lines and every other code SHALL be ignored.

#### Scenario: Rows by number
- **WHEN** the file has `#I03` with 16 integers
- **THEN** row index 2 of the shared ignition map is that line

#### Scenario: Breakpoints and block
- **WHEN** the file has `#I20`, `#I21` and `#X02` with 16 integers each
- **THEN** the shared RPM and MAP breakpoints are the first two, and an `#X02` request is answered with the third

#### Scenario: Other lines ignored
- **WHEN** the file has `#A05`, `#T01`, `#X01` and blank lines
- **THEN** none of them changes any published map

### Requirement: Mock map file fallback
A piece of the maps that the map file does not provide validly SHALL keep its fixed value, independently of the other pieces. A line with a number of values other than 16, or with a value that is not an integer, SHALL count as not provided; when a code appears more than once, the last valid line SHALL win.

#### Scenario: Partial file
- **WHEN** the file has only `#F01` to `#F16`
- **THEN** the VE map is the file's and the ignition map, breakpoints and `#X02` block are the fixed ones

#### Scenario: Malformed row
- **WHEN** the file has `#F05` with 15 values or with a value `abc`
- **THEN** VE row 4 keeps its fixed values and the other rows are the file's

#### Scenario: Repeated code
- **WHEN** the file has two valid `#F01` lines
- **THEN** VE row 0 is the second one
