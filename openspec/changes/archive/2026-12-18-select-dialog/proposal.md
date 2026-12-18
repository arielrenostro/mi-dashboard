## Why

Choosing among alternatives with ← and → (the gyroscope port on the Settings screen, and soon the gear and the RPM band on the Ignition tuning screen) steps through the options one at a time and never shows them together. With many options (15 RPM bands, a list of serial ports) that is slow and hides what is available. The keys also mix two roles: the arrows both navigate and change values. The new convention is: arrows only navigate, `[` increments and `]` decrements.

## What Changes

- New reusable **select field** component: a field that shows its current value with a visual cue that it opens a list (`▾` for a single choice, `☑` for a multiple choice). Enter opens a modal dialog with the field name as title, an optional description, the alternatives listed one below the other, and a legend at the bottom. Arrows navigate, Enter chooses, ESC cancels. The dialog can optionally be configured for a multiple choice with checkboxes (Space marks, Enter confirms).
- The dialog is a modal **overlay inside the application window**, not a separate window: it dims the screen under it and draws its panel centered over it. It captures the keyboard: global shortcuts and the event marker do not see its keys.
- The Settings screen's `Porta` row becomes a select field; ← and → no longer change values there.
- The numeric rows of the Settings screen and the VE edit on the VE calibration screen use `[` (increase) and `]` (decrease) instead of the arrow keys. The arrows keep only navigation.
- Not in this change: the Ignition tuning screen (gear and RPM band fields, `[` `]` for the advance) is done in `ignition-rpm-bands`, which depends on this change and is applied after it.

## Capabilities

### New Capabilities

- `select-field`: the select field and its modal selection dialog (single and optional multiple choice, keyboard behavior, layout, capture of the keyboard).

### Modified Capabilities

- `settings-screen`: hint line, `Porta` row as a select field, `[` `]` on the numeric rows, held-key scenario.
- `ve-calibration-screen`: footer hint and `[` `]` instead of ↑ ↓ for the VE edit.

## Impact

- New `dashboard/app/ui/components/select_field.py` (field and dialog).
- `dashboard/app/ui/settings/screen.py`: `Porta` row, key handling, hint. `dashboard/app/ui/ve_calibration/screen.py`: key handling and hint.
- Tests: new `dashboard/tests/test_select_field.py`; updates to `tests/test_settings_screen.py` and `tests/test_ve_calibration_screen.py` (names to be confirmed in the tasks).
- No protocol, ECU or configuration change. The multiple-choice mode has no user in this change; it is covered by the component's own tests and is meant for later fields (for example the analysed gears).
