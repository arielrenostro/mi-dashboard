## MODIFIED Requirements

### Requirement: Screen layout
The screen SHALL consist of a top bar of live values, a central area with the VE table on the left (natural size) and the VE graph filling the rest, and a footer with the key hints `[ +5 VE   ] -5 VE   O Open Loop   P Close Loop   R Resetar   ESC Voltar`. Zones SHALL be separated by thin dark lines on a black background.

#### Scenario: Footer hints
- **WHEN** the screen is shown
- **THEN** the footer lists the keys `[`, `]`, O, P, R and ESC

### Requirement: Keyboard editing
On this screen: `[` SHALL increase and `]` SHALL decrease VE by 5 raw units (0.5 % VE) at the current operating point; R SHALL reset the map; ESC SHALL return to Home. `[` and `]` SHALL do nothing if RPM or MAP has never been received. Each `[`, `]` or R SHALL start (restart) the write delay of the ve-write capability. Auto-repeat events SHALL NOT be ignored, so holding `[` or `]` repeats the edit. The arrow keys SHALL do nothing on this screen.

#### Scenario: Increase
- **WHEN** the operating point is exactly on one cell and the user presses `[`
- **THEN** that cell increases by 5 raw units

#### Scenario: Decrease
- **WHEN** the operating point is exactly on one cell and the user presses `]`
- **THEN** that cell decreases by 5 raw units

#### Scenario: Arrows do nothing
- **WHEN** the user presses ↑ or ↓
- **THEN** the map is unchanged and nothing is written

#### Scenario: No operating point
- **WHEN** RPM was never received and the user presses `[`
- **THEN** the map is unchanged

#### Scenario: Reset
- **WHEN** the user presses R
- **THEN** all cells return to their ECU-confirmed values and a write is scheduled
