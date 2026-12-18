# ignition-tuning-screen Specification

## Purpose

Defines the Ignition tuning screen used on the road to find the best spark advance for light-load cruising: the layout, the very small set of keys, the audible cues, the pause, and how the changed ignition map is written to the ECU.

## Requirements

### Requirement: Screen layout
The screen SHALL consist of a top bar of live values and status on two lines (the second line holds the inclination box, see "Inclination box"), a central area with one column per scenario of the shown gear and the shown RPM band (see ignition-analysis, "Shown gear" and "Shown RPM band"), and a footer with the key hints `[ +1°   ] -1°   ↑↓ Campo   ←→ Coluna   Enter Selecionar   Delete Descartar   Espaço Pausa   R Resetar   G Zerar inclinação   ESC Voltar`. The background SHALL be black and zones SHALL be separated by thin dark lines. Text SHALL be large enough to be read at a glance.

#### Scenario: Footer hints
- **WHEN** the screen is shown
- **THEN** the footer lists the keys `[`, `]`, ↑↓, ←→, Enter, Delete, Space, R, G and ESC, and does not list X

### Requirement: Top bar
The first line of the top bar SHALL show the live display strings of RPM, MAP, PEDAL, GEAR, IGN and LAMBDA, the current offset (for example `+2°`, `0°`, `-1°`), and a status label. The second line SHALL show the live display strings of CLT and IAT, the inclination box (see "Inclination box"), the `Marcha` field and the `Faixa` field, in that order from the left; both lines SHALL share the same column widths, so CLT and IAT are as wide as the cards of the first line. `Marcha` and `Faixa` SHALL be select fields (see `select-field` and "Field focus and dialogs"), each preceded by its name. The `Marcha` field SHALL show the shown gear as `<n>ª`, followed by `•` when that gear holds at least one active scenario. The `Faixa` field SHALL show the shown RPM band (see "Shown RPM band") as `<lower>-<upper>`, followed by `•` when that band holds at least one active scenario of the shown gear. The status SHALL be exactly one of, in this priority: `PAUSADO` while the analysis is paused; `AGUARDANDO ECU` while the ignition map is not loaded; `AGUARDANDO SENSOR` while `gyro.port` is not empty and the inclination is not usable (see `gyro-connection`); `INCLINADO` while the inclination is usable and the absolute pitch is above `ignition_tuning.max_tilt_deg`; `ESTABILIZANDO` while samples are being discarded for settling (after a write, a resume, the lambda loop closing again or the inclination becoming usable and level); `FORA DA FAIXA` while RPM (outside the range from `rpm_min` to `rpm_max`), gear or lambda loop do not satisfy the sample conditions; `ANALISANDO` otherwise. Values that were never received SHALL be shown as `--`.

#### Scenario: Analysing
- **WHEN** RPM is 3000, gear 5, lambda loop 2, the offset has settled and the analysis is running
- **THEN** the status reads `ANALISANDO`

#### Scenario: Out of range
- **WHEN** RPM is 3400
- **THEN** the status reads `FORA DA FAIXA`

#### Scenario: Paused has priority
- **WHEN** the analysis is paused and RPM is 3400
- **THEN** the status reads `PAUSADO`

#### Scenario: Map not loaded
- **WHEN** the ignition map has not been fully received
- **THEN** the status reads `AGUARDANDO ECU`

#### Scenario: Settling after the loop closes
- **WHEN** the lambda loop has just gone from `0` to `1` with RPM and gear in range
- **THEN** the status reads `ESTABILIZANDO` for the settle time and then `ANALISANDO`

#### Scenario: Waiting for the sensor
- **WHEN** `gyro.port` is `COM7`, the device is connected but not zeroed and the map is loaded
- **THEN** the status reads `AGUARDANDO SENSOR`

#### Scenario: Sensor has priority over the band
- **WHEN** `gyro.port` is `COM7`, the port cannot be opened and RPM is 3400
- **THEN** the status reads `AGUARDANDO SENSOR`

#### Scenario: Tilted
- **WHEN** the inclination is usable, the pitch is 4.5 and `max_tilt_deg` is 3
- **THEN** the status reads `INCLINADO`

#### Scenario: Settling after the inclination is level
- **WHEN** the pitch comes back from 4.5 to 1.0 with every other condition holding
- **THEN** the status reads `ESTABILIZANDO` for the settle time and then `ANALISANDO`

#### Scenario: No sensor configured
- **WHEN** `gyro.port` is empty
- **THEN** the status never reads `AGUARDANDO SENSOR` nor `INCLINADO`

#### Scenario: Coolant and intake temperature
- **WHEN** CLT is 87 and IAT is 41
- **THEN** the second line shows `87` and `41`

#### Scenario: Temperatures never received
- **WHEN** no CLT or IAT value has been received
- **THEN** the second line shows `--` for both

#### Scenario: Analysed RPM band
- **WHEN** `ignition_tuning.rpm_min` is 2900, `ignition_tuning.rpm_max` is 3100, `rpm_step` is 200 and the shown gear holds no scenario
- **THEN** the second line shows the `Faixa` field reading `2900-3100 ▾`

#### Scenario: Band with data
- **WHEN** the range is 2000 to 5000 with step 200, the shown band is 3000 to 3200 and the shown gear holds a scenario in it
- **THEN** the `Faixa` field reads `3000-3200 • ▾`

#### Scenario: Gear indicator
- **WHEN** the gears are `[4, 5]`, gear 5 is shown and only gear 4 holds active scenarios
- **THEN** the `Marcha` field reads `5ª ▾` and the `Marcha` dialog marks `4ª` with `•`

#### Scenario: Shown gear with data
- **WHEN** the gears are `[4, 5]`, gear 5 is shown and both gears hold active scenarios
- **THEN** the `Marcha` field reads `5ª • ▾`

#### Scenario: Single configured gear
- **WHEN** the gears are `[5]` and gear 5 holds no scenario
- **THEN** the `Marcha` field reads `5ª ▾`

### Requirement: Scenario columns
For each active scenario of the shown gear and the shown RPM band, in ascending offset order from left to right, the screen SHALL show one column with, from top to bottom: the offset (`+1°`, `0° orig` for zero, `-1°`); the analysed time as `mm:ss`; the mean IGN; the mean injection time in ms with its percentage difference; the mean MAP with its percentage difference; the mean PEDAL with its percentage difference; the mean LAMBDA; and the knock count. The columns SHALL NOT repeat the RPM band, which the top bar shows. A scenario that is not eligible SHALL show `--` instead of percentage differences. The column of the current offset SHALL be marked distinctly from the others. When the shown gear and band have no active scenario the central area SHALL show an empty-state message.

#### Scenario: Column content
- **WHEN** the scenario at `+1` of the shown gear has 38 seconds, mean injection time 1.08 ms, mean MAP 45.9 and mean PEDAL 21.0
- **THEN** its column shows `+1°`, `00:38`, `1.08`, `45.9` and `21.0` with their percentage differences, and no RPM band

#### Scenario: Ordering
- **WHEN** scenarios exist for `+1`, `-1` and `0` in the shown gear and band
- **THEN** the columns read `-1°`, `0° orig`, `+1°` from left to right

#### Scenario: Only the shown gear
- **WHEN** gear 4 has scenarios at `0` and `+1`, gear 5 has a scenario at `0` and gear 5 is shown
- **THEN** one column is shown

#### Scenario: Not eligible
- **WHEN** a scenario has less than the minimum analysed time
- **THEN** its percentage differences read `--`

#### Scenario: Empty
- **WHEN** no sample has been accepted yet
- **THEN** an empty-state message is shown in the central area

#### Scenario: Only the shown band
- **WHEN** the shown gear has scenarios at `0` and `+1` in the band 3000 to 3200 and at `0` in the band 3200 to 3400, and the first band is shown
- **THEN** two columns are shown

#### Scenario: Empty gear
- **WHEN** gear 4 has scenarios, gear 5 has none and gear 5 is shown
- **THEN** the empty-state message is shown

#### Scenario: Empty band
- **WHEN** the shown gear has scenarios only in the band 3000 to 3200 and the band 3200 to 3400 is shown
- **THEN** the empty-state message is shown

### Requirement: Percentage indicator and best highlight
Each percentage difference SHALL be shown with a sign and one decimal (for example `+2.2%`, `0.0%`), in green when it is 0 and in a warmer color the larger it is. The best scenario of the shown gear and band (see ignition-analysis) SHALL be highlighted with a border around its whole column, and no other column SHALL have that border.

#### Scenario: Best border
- **WHEN** the scenario at `+1` is the best scenario of the shown gear and band
- **THEN** its column has the highlight border and no other column has it

#### Scenario: No best
- **WHEN** fewer than two scenarios of the shown gear and band are eligible
- **THEN** no column has the highlight border

#### Scenario: Best of the other band
- **WHEN** the band 3000 to 3200 has a best scenario, the band 3200 to 3400 has none and the latter is shown
- **THEN** no column has the highlight border

#### Scenario: Best of the other gear
- **WHEN** gear 4 has a best scenario, gear 5 has none and gear 5 is shown
- **THEN** no column has the highlight border

### Requirement: State kept while the screen is hidden
Leaving the screen with ESC SHALL NOT change the offset, the written map or the scenarios, and returning SHALL show them as they were. Telemetry received while the screen is hidden SHALL NOT be analysed.

#### Scenario: Leave and return
- **WHEN** the offset is `+2`, the user presses ESC and opens the screen again
- **THEN** the offset is still `+2` with the same scenarios

#### Scenario: Hidden
- **WHEN** valid telemetry arrives while Home is shown
- **THEN** no scenario changes

### Requirement: Live refresh
While the screen is active it SHALL refresh the top bar and the columns every 100 ms. The analysis SHALL consume every telemetry set received while the screen is active.

#### Scenario: Refresh stops when hidden
- **WHEN** the user presses ESC
- **THEN** the periodic refresh stops

### Requirement: Ignition write
Every offset change or reset SHALL (re)start a 1000 ms single-shot delay. Only when 1000 ms pass without another change SHALL pending rows be written. Pending rows SHALL be written in ascending order, each as the ECU ignition row command for that row (row index + 1) carrying all 16 current working values of the row. Each row SHALL be marked as sent before its command is queued. The write-on-memory command SHALL NOT be sent. When no row is pending, nothing SHALL be sent and no sound SHALL play. The moment the rows are queued is the moment settling starts (see ignition-analysis).

#### Scenario: Burst
- **WHEN** the user presses ↑ three times within one second each
- **THEN** a single write happens 1 second after the last press, with the offset `+3` values

#### Scenario: Rows written
- **WHEN** the offset is raised and rows 0 to 5 are pending
- **THEN** `#I01;…` to `#I06;…` are queued in that order, each with 16 values

#### Scenario: Not written
- **WHEN** the offset is raised and lowered back within the delay
- **THEN** no command is sent

#### Scenario: Reset writes everything
- **WHEN** the user presses R and 1 second passes
- **THEN** 16 row commands are queued with the original values

#### Scenario: No persistence
- **WHEN** rows are written
- **THEN** `#D04` is never sent

### Requirement: Audible cues
The driver is not expected to look at the screen, so the screen SHALL play: `ignition_tuning.write_sound` once (restarting it if playing) when a write has been queued; `ignition_tuning.ready_sound` when the scenario of the current offset, in the gear and RPM band being sampled, reaches the minimum analysed time; `ignition_tuning.pause_sound` when the analysis is paused; and `ignition_tuning.resume_sound` when it is resumed; and `ignition_tuning.discard_sound` when the user confirmed the discard of a scenario and it was discarded (nothing plays when the user answers no or nothing was discarded). Sounds SHALL be played only while the screen is active.

#### Scenario: Write sound
- **WHEN** rows are queued
- **THEN** the write sound plays once

#### Scenario: Ready sound
- **WHEN** the current scenario reaches the minimum analysed time
- **THEN** the ready sound plays once

#### Scenario: Discard sound
- **WHEN** the user confirms the discard of a scenario
- **THEN** the discard sound plays once

#### Scenario: Nothing discarded
- **WHEN** the user answers no to the discard confirmation
- **THEN** no sound plays

#### Scenario: Pause and resume sounds
- **WHEN** the user pauses and then resumes
- **THEN** the pause sound plays and then the resume sound plays

### Requirement: Shown gear
The screen SHALL show the scenarios of exactly one configured gear, the shown gear. Initially the shown gear SHALL be the highest configured gear. Each time the engaged gear (GEAR telemetry) changes to a configured gear, the shown gear SHALL become that gear; while the engaged gear is not a configured gear (neutral, another gear, never received) the shown gear SHALL stay as it is. The `Marcha` dialog (title `Marcha`, description `Marcha cujos cenários são mostrados`) SHALL list every configured gear in ascending order as `<n>ª`, marking with `•` each gear that holds at least one active scenario, with the cursor on the shown gear; choosing a gear SHALL show it without changing the offset, the analysis or the ECU. A manual choice SHALL last until the engaged gear changes to a configured gear. Changing the shown gear SHALL NOT change which gear is being sampled.

#### Scenario: Initial gear
- **WHEN** the gears are `[4, 5]` and the screen is created
- **THEN** gear 5 is shown

#### Scenario: Follows the engaged gear
- **WHEN** gear 5 is shown and the engaged gear changes to 4
- **THEN** gear 4 is shown

#### Scenario: Not a configured gear
- **WHEN** gear 4 is shown and the engaged gear changes to 3 or to neutral
- **THEN** gear 4 stays shown

#### Scenario: Manual change
- **WHEN** gear 5 is shown and the user opens the `Marcha` dialog and chooses `4ª`
- **THEN** gear 4 is shown, and the offset, the scenarios and the analysis are unchanged

#### Scenario: Manual choice kept
- **WHEN** the user chose gear 4 in the dialog and telemetry in gear 5 keeps arriving
- **THEN** gear 4 stays shown while the engaged gear stays 5

#### Scenario: End of the list
- **WHEN** the `Marcha` dialog is open with the cursor on the highest configured gear and the user presses ↓
- **THEN** the cursor goes to the lowest configured gear

#### Scenario: Single gear
- **WHEN** the gears are `[5]` and the user opens the `Marcha` dialog
- **THEN** it lists only `5ª` and choosing it changes nothing

#### Scenario: Cancel
- **WHEN** the user opens the `Marcha` dialog, moves the cursor and presses ESC
- **THEN** the shown gear is unchanged

#### Scenario: Sampling is independent of the display
- **WHEN** gear 4 is shown by a manual choice and valid samples arrive in gear 5
- **THEN** the scenarios of gear 5 accumulate and the columns of gear 4 do not change

### Requirement: Inclination box
The second line of the top bar SHALL have, right of CLT and IAT, a box with the vehicle inclination, refreshed with the rest of the screen. The box SHALL read `Inclinação: <value>`, where `<value>` is, by the inclinometer state: `desligada` (disabled), `desconectada` (disconnected), `sem sinal` (no signal), `sem zero (G)` (not zeroed), and, when usable, the pitch with sign and one decimal followed by `°` and an arrow (`+1.4° ↓` for a positive pitch, nose down; `-1.4° ↑` for a negative pitch, nose up; `0.0°` without arrow for a pitch that rounds to zero). While usable, the box SHALL be green when the absolute pitch is within `ignition_tuning.max_tilt_deg` and red when it is above. While `gyro.port` is set and the state is not usable the box SHALL be orange, and while the sensor is disabled it SHALL be gray. The box SHALL be shown in every state.

#### Scenario: Nose down
- **WHEN** the inclination is usable with pitch 1.37
- **THEN** the box reads `Inclinação: +1.4° ↓` in green

#### Scenario: Nose up
- **WHEN** the inclination is usable with pitch -2.04 and `max_tilt_deg` is 3
- **THEN** the box reads `Inclinação: -2.0° ↑` in green

#### Scenario: Flat
- **WHEN** the inclination is usable with pitch 0.02
- **THEN** the box reads `Inclinação: 0.0°`

#### Scenario: Above the limit
- **WHEN** the inclination is usable with pitch 4.5 and `max_tilt_deg` is 3
- **THEN** the box reads `Inclinação: +4.5° ↓` in red

#### Scenario: Not zeroed
- **WHEN** the device is connected but not zeroed
- **THEN** the box reads `Inclinação: sem zero (G)` in orange

#### Scenario: No signal
- **WHEN** the device stopped sending data
- **THEN** the box reads `Inclinação: sem sinal` in orange

#### Scenario: Disconnected
- **WHEN** `gyro.port` is set and the port is not open
- **THEN** the box reads `Inclinação: desconectada` in orange

#### Scenario: Calibrating
- **WHEN** an old firmware sends the retired calibration reply `#C;CALIBRANDO;`
- **THEN** the box never reads `calibrando…` and keeps showing the state it had

#### Scenario: Disabled
- **WHEN** `gyro.port` is empty
- **THEN** the box reads `Inclinação: desligada` in gray

### Requirement: Screen keys
On this screen: `[` SHALL raise the offset by 1 degree; `]` SHALL lower it by 1 degree; ↑ and ↓ SHALL move the focus between `Marcha`, `Faixa` and the scenario columns, and ← and → SHALL move it between `Marcha` and `Faixa` or select a scenario column, depending on where the focus is (see "Field focus and dialogs" and "Column selection"); Enter SHALL open the dialog of the focused field; Delete SHALL ask whether to discard the selected scenario (see "Delete a scenario"); Space SHALL toggle pause and resume; R SHALL reset (offset to 0, original map restored, the scenarios of every gear and band cleared, analysis resumed); G SHALL send the zero command to the inclinometer (see "Inclination box") and nothing else; ESC SHALL return to Home. X SHALL do nothing. Auto-repeat events SHALL be ignored for every key, so holding a key acts once. `[`, `]` and R SHALL schedule the ignition write. `[` and `]` SHALL do nothing while the ignition map is not loaded. No other key SHALL change the offset, the map or the analysis.

#### Scenario: Raise
- **WHEN** the map is loaded and the user presses `[`
- **THEN** the offset becomes `+1`

#### Scenario: Lower
- **WHEN** the map is loaded and the user presses `]`
- **THEN** the offset becomes `-1`

#### Scenario: Held key
- **WHEN** the user holds `[`
- **THEN** the offset changes only once

#### Scenario: Map not loaded
- **WHEN** the ignition map is not loaded and the user presses `[`
- **THEN** the offset stays `0` and nothing is written

#### Scenario: Pause toggle
- **WHEN** the user presses Space twice
- **THEN** the analysis is paused and then running again

#### Scenario: X does nothing
- **WHEN** the shown gear and band have eligible scenarios and the user presses X
- **THEN** every column remains, nothing is asked and no sound plays

#### Scenario: Reset
- **WHEN** the offset is `+3` with scenarios in gears 4 and 5 and in several bands and the user presses R
- **THEN** the offset is `0`, the scenarios of both gears and every band are cleared, the analysis is running and a write of all 16 rows is scheduled

#### Scenario: Navigation keys change nothing else
- **WHEN** the user moves the focus, selects columns, or opens and cancels a dialog
- **THEN** the offset, the scenarios, the pause state and the ECU are unchanged

#### Scenario: Zero the inclination
- **WHEN** the inclinometer port is open and the user presses G
- **THEN** the zero command is sent and the offset, the scenarios, the pause state and the ECU are unchanged

#### Scenario: Zero without a sensor
- **WHEN** `gyro.port` is empty or the port is closed and the user presses G
- **THEN** nothing is sent and nothing else changes

#### Scenario: Back to Home
- **WHEN** the user presses ESC
- **THEN** the Home screen is shown

### Requirement: Shown RPM band
The screen SHALL show the scenarios of exactly one RPM band (see `ignition-analysis`, "RPM bands"), the shown band. Initially the shown band SHALL be the first one (the lowest RPM). Each time the RPM telemetry moves into a band different from the one it was in, the shown band SHALL become that band; while the RPM is outside every band (or never received) the shown band SHALL stay as it is. The `Faixa` dialog (title `Faixa`, description `Faixa de RPM cujos cenários são mostrados`) SHALL list every band in ascending order as `<lower>-<upper>`, marking with `•` each band that holds at least one active scenario of the shown gear, with the cursor on the shown band; choosing a band SHALL show it without changing the offset, the analysis or the ECU. A manual choice SHALL last until the RPM moves into a different band. Changing the shown band SHALL NOT change which band is being sampled. A change of the shown gear SHALL NOT change the shown band. After a change of the range or the step the shown band SHALL be the band that contains the current RPM, or the first one when there is none.

#### Scenario: Initial band
- **WHEN** the screen is created
- **THEN** the first band is shown

#### Scenario: Follows the RPM
- **WHEN** the band 3000 to 3200 is shown and the RPM moves to 3250
- **THEN** the band 3200 to 3400 is shown

#### Scenario: RPM outside the range
- **WHEN** the band 3000 to 3200 is shown and the RPM drops to 1200, below `rpm_min`
- **THEN** the band 3000 to 3200 stays shown

#### Scenario: Every band is listed
- **WHEN** the range has 15 bands and the user opens the `Faixa` dialog
- **THEN** all 15 bands are listed, the ones with scenarios of the shown gear marked with `•`, and the cursor is on the shown band

#### Scenario: Manual choice
- **WHEN** the first band is shown and the user opens the `Faixa` dialog and chooses `3000-3200`
- **THEN** the band 3000 to 3200 is shown, and the offset, the scenarios and the analysis are unchanged

#### Scenario: Manual choice kept
- **WHEN** the user chose the band 3000 to 3200 and telemetry keeps arriving with the RPM in the band it was already in
- **THEN** the band 3000 to 3200 stays shown until the RPM moves into a different band

#### Scenario: Cancel
- **WHEN** the user opens the `Faixa` dialog, moves the cursor and presses ESC
- **THEN** the shown band is unchanged

#### Scenario: Single band
- **WHEN** the range has a single band
- **THEN** the `Faixa` dialog lists that one band

#### Scenario: Sampling is independent of the display
- **WHEN** the band 3000 to 3200 is shown by a manual choice and valid samples arrive in the band 3200 to 3400
- **THEN** the scenarios of the band 3200 to 3400 accumulate and the columns of the band 3000 to 3200 do not change

#### Scenario: Range changed
- **WHEN** the shown band exists and `rpm_step` changes while the RPM is 3250
- **THEN** the shown band is the new band that contains 3250

### Requirement: Field focus and dialogs
The `Marcha` and `Faixa` fields SHALL be select fields. Exactly one of three focus stops SHALL have the focus at any time: `Marcha`, `Faixa` and the scenario columns, initially `Marcha`. ↓ SHALL move the focus from `Marcha` to `Faixa` and from `Faixa` to the columns, and ↑ SHALL move it back, without wrapping. While `Marcha` or `Faixa` has the focus, → SHALL move it from `Marcha` to `Faixa` and ← from `Faixa` to `Marcha`, without wrapping. The field that has the focus SHALL show the focus border of `select-field`; no field shows it while the columns have the focus. Enter SHALL open the dialog of the focused field and SHALL do nothing while the columns have the focus; while a dialog is open it captures the keyboard (see `select-field`, "Keyboard capture"), so the telemetry keeps being analysed but no key reaches the screen. The dialogs SHALL be single choice.

#### Scenario: Initial focus
- **WHEN** the screen is created
- **THEN** the `Marcha` field has the focus

#### Scenario: Move down
- **WHEN** `Marcha` has the focus and the user presses ↓, and then ↓ again
- **THEN** `Faixa` has the focus and then the columns have it

#### Scenario: Move up
- **WHEN** the columns have the focus and the user presses ↑, and then ↑ again
- **THEN** `Faixa` has the focus and then `Marcha` has it

#### Scenario: No wrap vertically
- **WHEN** `Marcha` has the focus and the user presses ↑, or the columns have it and the user presses ↓
- **THEN** the focus stays where it is

#### Scenario: Sideways between the fields
- **WHEN** `Marcha` has the focus and the user presses →, and then ←
- **THEN** `Faixa` has the focus and then `Marcha` has it again

#### Scenario: No wrap sideways
- **WHEN** `Faixa` has the focus and the user presses →, or `Marcha` has it and the user presses ←
- **THEN** the focus stays where it is

#### Scenario: Focus border
- **WHEN** the columns have the focus
- **THEN** neither `Marcha` nor `Faixa` shows the focus border

#### Scenario: Enter opens the focused field
- **WHEN** `Faixa` has the focus and the user presses Enter
- **THEN** the `Faixa` dialog opens

#### Scenario: Enter on the columns
- **WHEN** the columns have the focus and the user presses Enter
- **THEN** nothing happens

#### Scenario: Analysis continues
- **WHEN** a dialog is open and valid telemetry arrives
- **THEN** the samples are accumulated

### Requirement: Column selection
While the columns have the focus, exactly one scenario column of the shown gear and band SHALL be selected, drawn with a white border of the same width as the other columns' borders; where the selected column is also the best one, the selection border SHALL be the one drawn. ← SHALL select the previous column (the next lower offset) and → the next one, without wrapping. The selection SHALL follow its scenario, not its position: it stays on the same offset when other columns appear or disappear. When the columns get the focus, the selected column SHALL be the one selected before if it is still shown, otherwise the column of the current offset if it is shown, otherwise the first column. When the selected scenario disappears (discarded or reset), the selection SHALL go to the column that takes its position, or to the last column, and to none when there is no column. A change of the shown gear or band SHALL drop the selection. While a field has the focus no selection border is drawn. With nothing selected, ←, → and Delete do nothing.

#### Scenario: Entering the columns
- **WHEN** the shown band has the columns `0°`, `+1°` and `+2°`, the current offset is `+1` and the user moves the focus to the columns
- **THEN** the `+1°` column is selected and has the selection border

#### Scenario: Current offset not shown
- **WHEN** the columns are `0°` and `+1°`, the current offset is `+3` and the user moves the focus to the columns
- **THEN** the `0°` column is selected

#### Scenario: Move the selection
- **WHEN** the columns are `0°`, `+1°` and `+2°` with `+1°` selected and the user presses →, and then ←, ←
- **THEN** the selection is on `+2°`, then `+1°`, then `0°`

#### Scenario: No wrap
- **WHEN** the last column is selected and the user presses →, or the first one is selected and the user presses ←
- **THEN** the selection stays where it is

#### Scenario: Selection follows its scenario
- **WHEN** `+1°` is selected and a scenario at `-1` appears to its left
- **THEN** `+1°` is still the selected column

#### Scenario: Selection after a discard
- **WHEN** `+1°` is selected among `0°`, `+1°` and `+2°` and it is discarded
- **THEN** the selection is on `+2°`; and when `+2°` was the one discarded, on `+1°`

#### Scenario: No column
- **WHEN** the shown gear and band have no scenario and the columns have the focus
- **THEN** nothing is selected and ←, → and Delete do nothing

#### Scenario: Border only with the focus
- **WHEN** a column is selected and the user moves the focus to `Faixa`
- **THEN** no column has the selection border

#### Scenario: Another gear or band
- **WHEN** a column is selected and the user chooses another gear or band
- **THEN** the selection is dropped and, with the focus on the columns again, the default column is selected

#### Scenario: Selected and best
- **WHEN** the selected column is the best column of the shown gear and band
- **THEN** it has the selection border

### Requirement: Delete a scenario
With the columns focused and a column selected, Delete SHALL open the confirmation dialog (see `confirm-dialog`) with the title `Descartar cenário` and the message `Descartar o cenário <offset> da marcha <n>ª, faixa <lower>-<upper>?`, where `<offset>` is written as in the column header (`+1°`, `0° orig`, `-1°`). Enter (yes) SHALL discard that scenario (see `ignition-analysis`, "Discard a scenario"), whether it is eligible or not and whether it is the current one or not, and play `ignition_tuning.discard_sound`; ESC (no) SHALL discard nothing. The scenario concerned is the one selected when Delete was pressed: if it no longer exists when the answer is yes, nothing is discarded and no sound plays. Discarding SHALL NOT change the offset, the pause state or the ECU. Delete does nothing while a field has the focus or nothing is selected. The discarded scenario SHALL be written to the results file as discarded (see `ignition-results-log`).

#### Scenario: Ask first
- **WHEN** `+1°` is selected and the user presses Delete
- **THEN** the confirmation dialog opens with the message `Descartar o cenário +1° da marcha 5ª, faixa 3000-3200?` and every column remains

#### Scenario: Yes
- **WHEN** the dialog is open for `+1°` and the user presses Enter
- **THEN** the `+1°` column disappears, the other columns remain, the offset is unchanged, nothing is written to the ECU and the discard sound plays once

#### Scenario: No
- **WHEN** the dialog is open and the user presses ESC
- **THEN** every column remains and no sound plays

#### Scenario: Current scenario
- **WHEN** the selected column is the one of the current offset and the user confirms
- **THEN** its column disappears and a new column of that offset appears with the next valid sample

#### Scenario: Scenario not eligible
- **WHEN** the selected column has less than the minimum analysed time and the user confirms
- **THEN** the column is discarded

#### Scenario: Only the shown gear and band
- **WHEN** gear 4 and another band of gear 5 also have a scenario at the offset of the selected column and the user confirms
- **THEN** only the selected scenario is discarded

#### Scenario: Scenario gone meanwhile
- **WHEN** the dialog is open and the selected scenario is discarded before the user answers yes
- **THEN** nothing more is discarded and no sound plays

#### Scenario: Not on the columns
- **WHEN** `Marcha` or `Faixa` has the focus and the user presses Delete
- **THEN** nothing is asked

#### Scenario: Held key
- **WHEN** the user holds Delete
- **THEN** the dialog opens once

#### Scenario: Recorded as discarded
- **WHEN** the user confirms the discard of a scenario
- **THEN** the results file has its row with Discarded `1` at the next write
