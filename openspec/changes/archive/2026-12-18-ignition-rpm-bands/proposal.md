## Why

The ignition analysis compares advance offsets inside one RPM band (default 2900-3100) that comes from the configuration. To learn whether the best advance differs at other RPMs, the band has to be edited in Settings, and that discards every scenario. The advance offset is global (it shifts every RPM column of the affected rows), so one sweep of offsets could fill many RPM ranges at once, but the analysis can only see one.

The same screen also lets the user discard only by the worst-column rule (**X**), with no confirmation, and the columns cannot be reached from the keyboard. With several bands there are many more columns, so the driver needs to pick the column to drop and to confirm it.

## What Changes

- Scenarios are keyed by gear, **RPM band** and offset instead of gear and offset. Bands are automatic: the range `ignition_tuning.rpm_min` to `ignition_tuning.rpm_max` is split into bins of `ignition_tuning.rpm_step` RPM, and every sample goes to the bin its RPM falls in. All bins accumulate in parallel.
- New setting `ignition_tuning.rpm_step` (default 200, so the default 2900-3100 is still one bin and behaves as today), with its Settings screen row. `rpm_min`, `rpm_max` and `rpm_step` are all editable in Settings.
- Invalid values of the three settings are replaced by valid ones when the configuration is loaded.
- Changing `rpm_min`, `rpm_max` or `rpm_step` discards every scenario, as changing the band does today.
- Percentage differences, best scenario, eligibility, ready notification, "discard the worst" and the analysed-time run are evaluated per gear and RPM band. Crossing a bin edge ends the continuous run but does not start settling (like a gear change).
- The tuning screen shows the scenarios of one gear and one RPM band (the shown band). The shown band follows the RPM. `Marcha` and `Faixa` become **select fields** (component of the `select-dialog` change): ← and → move the focus between them, Enter opens the focused field's dialog, which lists every gear (or every band) with `•` on those that hold scenarios.
- Key convention on the tuning screen: `[` raises and `]` lowers the advance offset (instead of ↑ and ↓); the arrows only navigate.
- **Focus with ↑ and ↓**: they move between three stops, `Marcha`, `Faixa` and the scenario columns (no wrap). ← and → keep moving between `Marcha` and `Faixa` while one of them has the focus.
- **Column selection**: with the columns focused, ← and → select one scenario column of the shown gear and band (no wrap), drawn with its own border.
- **Delete a scenario**: Delete on the selected column opens a confirmation dialog (**Enter** yes, **Esc** no); only a yes discards that scenario (eligible or not, current or not) and plays the discard sound. It stays in the results CSV as discarded.
- **BREAKING**: the **X** shortcut (discard the worst scenario) is removed, together with the analysis operation behind it; the footer is updated.
- New reusable component, `confirm-dialog`: a yes/no overlay in the application window (like the select dialog) answered with Enter and Esc.
- The results CSV keeps its 18 columns; `RPM min` / `RPM max` now carry the bounds of each scenario's band, and rows are ordered by gear, band, offset.

## Capabilities

### New Capabilities

- `confirm-dialog`: the yes/no confirmation overlay (title, message, `Enter Sim | Esc Não`), its keyboard capture and its answers.

### Modified Capabilities

- `ignition-analysis`: RPM bands, scenarios per gear, band and offset, per-band comparison and ready notification, settings applied while running; "Discard the worst scenario" is replaced by "Discard a scenario" (one given gear, band and offset).
- `ignition-tuning-screen`: shown RPM band, `Marcha` and `Faixa` select fields, three-stop focus with ↑ ↓, column selection, Delete with confirmation, X removed, `[` `]` for the offset, footer hint, per-band columns, and the gear dialog replacing ← and → for the shown gear.
- `ignition-results-log`: band bounds per row, ordering by band.
- `app-configuration`: `ignition_tuning.rpm_step`, validation of the three RPM settings, defaults, Settings row coverage, and the wording of `ignition_tuning.discard_sound` (a scenario is discarded, not the worst one).
- `settings-screen`: new `Passo de RPM` row (twelve selectable rows), written on top of the key changes of `select-dialog`.

## Dependency

This change is applied **after `select-dialog`** is applied and archived. It uses the select field component and the key convention (`[` increments, `]` decrements, arrows navigate). Its `settings-screen` delta is written on top of `select-dialog`'s version of the same requirements, so archiving it first would drop those key changes.

## Impact

- `dashboard/app/config.py`: `rpm_step` and validation of `rpm_min` / `rpm_max` / `rpm_step`.
- `dashboard/app/ui/ignition_tuning/analysis.py`: band calculation, the scenario key, and `discard_worst` replaced by a discard of one `(gear, band, offset)` scenario; `screen.py`: shown band, the two select fields, focus stops, column selection, Delete flow, keys; `results_log.py`: band bounds and ordering.
- `dashboard/app/ui/components/confirm_dialog.py` (new).
- `dashboard/app/ui/settings/screen.py`: new `NumberRow`.
- Tests: `tests/test_ignition_analysis.py`, `tests/test_ignition_tuning_screen.py`, `tests/test_ignition_results_log.py`, `tests/test_app_configuration.py`, `tests/test_settings_screen.py`, new `tests/test_confirm_dialog.py`.
- `dashboard/README.md`: keys and descriptions that mention X.
- No protocol, ECU or firmware change. Existing `config.json` files keep working (`rpm_step` defaults to 200).
