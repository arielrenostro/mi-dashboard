## MODIFIED Requirements

### Requirement: Settings screen layout
The Settings screen (name `settings`) SHALL have a black background, the title `Configurações` in large bold white text, a vertical list of rows grouped under the headings `Giroscópio` and `Ajuste de Ignição`, a status line and the hint `↑↓ Navegar | [ Aumenta   ] Diminui | Enter Executar | Esc Voltar` in gray at the bottom. The selectable rows SHALL be, in this order: under `Giroscópio`, `Porta`, `Conectar` (or `Desconectar`), `Zerar inclinação`, `Calibrar acelerômetro`, `Ver calibração` and `Restaurar calibração`; under `Ajuste de Ignição`, `Inclinação máxima`, `RPM mínimo`, `RPM máximo`, `Estabilização` and `Tempo mínimo do cenário`. Under the gyroscope rows, non-selectable lines SHALL show the inclinometer state, the pitch, the roll, the temperature, the latest device message and the calibration. The selected row SHALL be drawn with white text, a blue border and a translucent blue background, like the selected Home menu item. The status line SHALL show the latest status message (empty when there is none). While the calibration wizard is open (see "Calibration wizard") it SHALL replace the list of rows and the non-selectable lines.

#### Scenario: Initial content
- **WHEN** the Settings screen is shown for the first time
- **THEN** it shows the title `Configurações`, the row `Porta` selected, the eleven selectable rows, the hint and an empty status line

### Requirement: Gyroscope port row
The `Porta` row SHALL be a select field (see `select-field`) that shows the value of `gyro.port`, or `Nenhuma` when it is empty. Enter on it SHALL open the selection dialog, titled `Porta` and described as `Porta serial do inclinômetro`, listing one below the other `Nenhuma` followed by the serial ports available on the machine in ascending order. When `gyro.port` names a port that is not available it SHALL also be in the list, shown as `<port> (indisponível)`. The list SHALL be read again every time the dialog opens, and the cursor SHALL start on the configured port. Choosing a different item SHALL set `gyro.port` (`Nenhuma` sets it empty), save it and reconnect as described in `gyro-connection`; ESC SHALL leave `gyro.port` unchanged. ← and → SHALL NOT change the port.

#### Scenario: Ports offered
- **WHEN** the machine has `COM3` and `COM7`, `gyro.port` is empty and the user presses Enter on `Porta`
- **THEN** the dialog lists `Nenhuma`, `COM3` and `COM7` with the cursor on `Nenhuma`

#### Scenario: Choose a port
- **WHEN** the dialog is open on `Porta` and the user moves to `COM7` and presses Enter
- **THEN** `gyro.port` is saved as `COM7`, the connection is reopened on it and the row shows `COM7`

#### Scenario: Choose none
- **WHEN** `gyro.port` is `COM7` and the user chooses `Nenhuma` in the dialog
- **THEN** `gyro.port` is saved as empty and the connection is closed

#### Scenario: Configured port not available
- **WHEN** `gyro.port` is `COM9` and the machine has only `COM3`
- **THEN** the row reads `COM9 (indisponível)` and the dialog lists `Nenhuma`, `COM3` and `COM9 (indisponível)`

#### Scenario: Cancel
- **WHEN** the dialog is open, the cursor is moved to another port and the user presses ESC
- **THEN** `gyro.port` is unchanged and nothing is saved

#### Scenario: Same port chosen
- **WHEN** `gyro.port` is `COM7` and the user opens the dialog and presses Enter without moving
- **THEN** nothing is saved and the connection is not reopened

#### Scenario: End of the list
- **WHEN** the dialog is open with the cursor on the last choice and the user presses ↓
- **THEN** the cursor goes to `Nenhuma` and nothing is saved

#### Scenario: Arrows do not change the port
- **WHEN** `Porta` is selected and the user presses ← or →
- **THEN** `gyro.port` is unchanged and no dialog opens

### Requirement: Numeric setting rows
The ignition tuning rows SHALL edit these settings with `[` (increase) and `]` (decrease) by the step shown, clamped to the range shown, without wrapping:

| Row | Setting | Step | Range | Shown as |
|---|---|---|---|---|
| `Inclinação máxima` | `ignition_tuning.max_tilt_deg` | 0.5 | 0.5 to 20 | `3.0°` |
| `RPM mínimo` | `ignition_tuning.rpm_min` | 100 | 500 up to `rpm_max` | `2900 rpm` |
| `RPM máximo` | `ignition_tuning.rpm_max` | 100 | `rpm_min` up to 9000 | `3100 rpm` |
| `Estabilização` | `ignition_tuning.settle_seconds` | 1 | 0 to 60 | `5 s` |
| `Tempo mínimo do cenário` | `ignition_tuning.min_scenario_seconds` | 5 | 5 to 600 | `20 s` |

Enter SHALL do nothing on these rows. Every change SHALL take effect immediately, as described in `ignition-analysis`, and SHALL be saved. A configured value outside its range or off its step SHALL be shown as it is; a press SHALL apply the step to it and clamp the result to the range.

#### Scenario: Increase the tilt limit
- **WHEN** `ignition_tuning.max_tilt_deg` is 3 and the user presses `[` on `Inclinação máxima`
- **THEN** the row reads `3.5°` and 3.5 is saved

#### Scenario: Lower bound
- **WHEN** `max_tilt_deg` is 0.5 and the user presses `]`
- **THEN** it stays 0.5

#### Scenario: Band cannot cross
- **WHEN** `rpm_min` is 3100 and `rpm_max` is 3100 and the user presses `[` on `RPM mínimo`
- **THEN** `rpm_min` stays 3100

#### Scenario: Maximum RPM bound
- **WHEN** `rpm_max` is 9000 and the user presses `[`
- **THEN** it stays 9000

#### Scenario: Arrows do not change values
- **WHEN** a numeric row is selected and the user presses ← or →
- **THEN** the value is unchanged

#### Scenario: Enter does nothing
- **WHEN** the user presses Enter on `RPM mínimo`
- **THEN** nothing changes

#### Scenario: Value outside the range
- **WHEN** `settle_seconds` is 100 and the user presses `]`
- **THEN** the row reads `60 s` (99 clamped to the range) and 60 is saved

### Requirement: Keys and event marker
Auto-repeat events SHALL be ignored on every key. The Settings screen is not a data screen: key presses on it SHALL NOT be announced to the event marker, and it SHALL play no sound.

#### Scenario: Held key
- **WHEN** the user holds `[` on a numeric row
- **THEN** the value changes only once

#### Scenario: Enter not announced
- **WHEN** the user presses Enter on `Conectar`
- **THEN** the key is not announced to the event marker
