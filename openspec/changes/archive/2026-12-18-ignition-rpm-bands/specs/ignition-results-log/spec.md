## MODIFIED Requirements

### Requirement: Results file content
The file SHALL start with the header `Gear;Offset;RPM min;RPM max;Time s;Samples;Inj. Pulse;MAP;Pedal;Lambda;Ign. Adv.;Knock;Eligible;Inj. Pulse diff %;MAP diff %;Pedal diff %;Best;Discarded`, followed by one row for each scenario of the run, active or discarded, ordered by gear, then RPM band, then offset, then active before discarded. Each row SHALL hold: the gear number; the offset in whole degrees; the lower and upper bound of the RPM band the scenario belongs to (see `ignition-analysis`, "RPM bands"); the analysed time in seconds with one decimal; the number of samples; the means of injection time (two decimals), MAP (one), pedal (one), lambda (three) and IGN (one); the knock count; `1` or `0` for eligible; the three percentage differences with one decimal, empty when the scenario is not eligible, has no percentage or is discarded; `1` or `0` for best; and `1` or `0` for discarded. Decimals SHALL use a dot. A discarded scenario SHALL carry the statistics it had when it was discarded, `0` as best and `1` as discarded.

#### Scenario: Header
- **WHEN** the file is read
- **THEN** its first line is the header and it has 18 columns

#### Scenario: Active row
- **WHEN** the active scenario of gear 5 at `+1` in the band 2900 to 3100 has 38.4 seconds, 380 samples, mean injection time 1.08 ms, MAP 45.9, pedal 21.0, lambda 0.912, IGN 33.0, knock 0, is eligible, is the best and has the lowest mean of each compared sensor
- **THEN** its row reads `5;1;2900;3100;38.4;380;1.08;45.9;21.0;0.912;33.0;0;1;0.0;0.0;0.0;1;0`

#### Scenario: Discarded row
- **WHEN** the scenario of gear 4 at `0` was discarded
- **THEN** its row has empty difference columns, Best `0` and Discarded `1`

#### Scenario: Not eligible row
- **WHEN** a scenario has 12 seconds of analysed time
- **THEN** its Eligible is `0` and its difference columns are empty

#### Scenario: Both gears in one file
- **WHEN** gear 4 and gear 5 have scenarios
- **THEN** the file has the rows of gear 4 before the rows of gear 5

#### Scenario: Bands in one file
- **WHEN** gear 5 has scenarios in the bands 3200 to 3400 and 3000 to 3200
- **THEN** the rows of the band 3000 to 3200 come before those of the band 3200 to 3400, and each row carries the bounds of its own band

#### Scenario: Same key discarded and active
- **WHEN** the scenario of gear 5 at `+1` in one band was discarded and a new one exists at the same gear, band and offset
- **THEN** the file has two rows for gear 5, that band and `+1`, the active one first and the discarded one second
