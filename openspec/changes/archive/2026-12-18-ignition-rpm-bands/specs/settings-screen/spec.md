## MODIFIED Requirements

### Requirement: Settings screen layout
The Settings screen (name `settings`) SHALL have a black background, the title `Configurações` in large bold white text, a vertical list of rows grouped under the headings `Giroscópio` and `Ajuste de Ignição`, a status line and the hint `↑↓ Navegar | [ Aumenta   ] Diminui | Enter Executar | Esc Voltar` in gray at the bottom. The selectable rows SHALL be, in this order: under `Giroscópio`, `Porta`, `Conectar` (or `Desconectar`), `Zerar inclinação`, `Calibrar acelerômetro`, `Ver calibração` and `Restaurar calibração`; under `Ajuste de Ignição`, `Inclinação máxima`, `RPM mínimo`, `RPM máximo`, `Passo de RPM`, `Estabilização` and `Tempo mínimo do cenário`. Under the gyroscope rows, non-selectable lines SHALL show the inclinometer state, the pitch, the roll, the temperature, the latest device message and the calibration. The selected row SHALL be drawn with white text, a blue border and a translucent blue background, like the selected Home menu item. The status line SHALL show the latest status message (empty when there is none). While the calibration wizard is open (see "Calibration wizard") it SHALL replace the list of rows and the non-selectable lines.

#### Scenario: Initial content
- **WHEN** the Settings screen is shown for the first time
- **THEN** it shows the title `Configurações`, the row `Porta` selected, the twelve selectable rows, the hint and an empty status line

### Requirement: Numeric setting rows
The ignition tuning rows SHALL edit these settings with `[` (increase) and `]` (decrease) by the step shown, clamped to the range shown, without wrapping:

| Row | Setting | Step | Range | Shown as |
|---|---|---|---|---|
| `Inclinação máxima` | `ignition_tuning.max_tilt_deg` | 0.5 | 0.5 to 20 | `3.0°` |
| `RPM mínimo` | `ignition_tuning.rpm_min` | 100 | 500 up to `rpm_max` | `2900 rpm` |
| `RPM máximo` | `ignition_tuning.rpm_max` | 100 | `rpm_min` up to 9000 | `3100 rpm` |
| `Passo de RPM` | `ignition_tuning.rpm_step` | 50 | 50 to 1000 | `200 rpm` |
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

#### Scenario: Increase the RPM step
- **WHEN** `rpm_step` is 200 and the user presses `[` on `Passo de RPM`
- **THEN** the row reads `250 rpm`, 250 is saved and every ignition scenario is discarded

#### Scenario: RPM step bounds
- **WHEN** `rpm_step` is 50 and the user presses `]`, or it is 1000 and the user presses `[`
- **THEN** it stays 50, or 1000

#### Scenario: Arrows do not change values
- **WHEN** a numeric row is selected and the user presses ← or →
- **THEN** the value is unchanged

#### Scenario: Enter does nothing
- **WHEN** the user presses Enter on `RPM mínimo`
- **THEN** nothing changes

#### Scenario: Value outside the range
- **WHEN** `settle_seconds` is 100 and the user presses `]`
- **THEN** the row reads `60 s` (99 clamped to the range) and 60 is saved
