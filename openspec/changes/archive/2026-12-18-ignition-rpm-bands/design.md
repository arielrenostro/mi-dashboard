## Context

`IgnitionAnalysis` (`dashboard/app/ui/ignition_tuning/analysis.py`) keeps scenarios in a dict keyed by `(gear, offset)` and filters samples with one RPM window, `rpm_min`..`rpm_max`, read from the configuration. `reload_settings()` already discards every scenario when that window changes. The tuning screen shows one gear (`_shown_gear`, followed from the engaged gear, ←→ to change), a gear indicator and a static `Faixa <min>-<max>` label. The `select-dialog` change (applied first) provides `SelectField` / `SelectDialog` and the `[` `]` key convention. The results log already writes `RPM min` / `RPM max` per row, always the configured window. The advance offset is global (`IgnitionMapState.offset` shifts every RPM column of the affected rows), so one offset applies to every RPM band at once. See proposal.md for motivation.

## Goals / Non-Goals

**Goals:**
- Split the configured range into automatic bands and keep scenarios per `(gear, band, offset)`, all bands accumulating in parallel.
- Keep today's behavior exactly with the default configuration (2900-3100, step 200 = one band).
- Make the screen usable without looking at it: the shown band follows the RPM, like the shown gear.

**Non-Goals:**
- No per-band offsets and no change to how the ECU map is written: the offset stays global.
- No overview table of all bands, no automatic recommendation of the best offset per band.
- No migration of old scenarios or old CSV files; changing the range or step still starts over.
- No new configuration beyond `rpm_step`; gears, `settle_seconds` and the others are untouched.

## Decisions

**Bands are computed, not stored.** A pure function turns `(rpm_min, rpm_max, rpm_step)` into the ordered list of `(lower, upper)` bounds and another maps an RPM to a band index (or none). Bins are half-open `[lower, upper)`, the last one also holds `rpm_max`, and no band goes above `rpm_max`. With the defaults this gives a single band 2900-3100 with both edges included, so the existing "Band edges" scenarios still hold. Alternative considered: a configured list of explicit bands; rejected because it does not fit a `NumberRow` on the Settings screen and the project requires every setting to be editable there.

**Scenario key is `(gear, band_index, offset)`.** The band index is stable for a run because any change of `rpm_min`, `rpm_max` or `rpm_step` already clears every scenario (`reload_settings`). `ScenarioStats` carries the band index and its bounds, so retained discarded scenarios and the CSV do not need the live configuration. Alternative: key by the lower bound in RPM; rejected, the index sorts naturally and the bounds are derived from it.

**The continuous run includes the band.** `_prev` becomes `(time, knock, offset, gear, band)`, so crossing a band edge ends the run exactly as a gear change does, and does not start settling. All band-scoped operations (`scenarios`, `discard_worst`, best, percentage differences) take the gear and the band. `gears_with_data()` stays and `bands_with_data(gear)` is added for the screen.

**Wipe on any change of the three settings.** `band_differs_from_config()` compares `(rpm_min, rpm_max, rpm_step)`. Extending only `rpm_max` would keep the earlier bands valid, but the rule stays simple and matches the existing behavior. Alternative: keep scenarios whose band is unchanged; rejected, more cases for little gain.

**Validation in the configuration loader, following `_gears` / `_tilt`.** `AppConfigIgnitionTuning` replaces an invalid `rpm_min`, `rpm_max` or `rpm_step` (not an `int`, a bool, or not greater than 0) with its default, then replaces an `rpm_max` below `rpm_min` with `rpm_min + rpm_step`. A step larger than the range is valid and yields one band, so no further case is needed. The Settings rows only produce valid values; the loader covers hand-edited files.

**Shown band mirrors the shown gear, both are select fields.** The screen keeps the shown band index and the band the RPM was last in. A change of the RPM's band (outside every band changes nothing) sets the shown band. The second line of the top bar holds two `SelectField`s, `Marcha` and `Faixa`: a focus index over three stops (`Marcha`, `Faixa`, the columns; see "Focus, selection and deletion") says which has the focus, and Enter calls `open_dialog()` on the focused field. The `Marcha` items are the configured gears; the `Faixa` items are all the bands, labelled `<lower>-<upper>`, both with the `•` marker for items that hold active scenarios (of the shown gear for the bands). The dialogs are single choice and their callbacks set the shown gear / band exactly as the automatic following does, so a manual choice lasts until the engaged gear / the RPM band changes. Alternatives: PgUp / PgDn to step through bands, and ←→ / ↑↓ to step gear and band (the first proposal); rejected in favor of the dialogs, which show every option at once and keep the arrows for navigation only. The shown band index is recomputed from the current RPM after a settings reload changes the bands.

**Offset keys.** `[` / `]` replace ↑ / ↓ for `_change_offset(+1 / -1)`. `Key_BracketLeft` is the upper key on the user's keyboard and increases.

**Focus, selection and deletion.** The screen keeps one focus index over three stops: `Marcha`, `Faixa` and the columns. ↑ / ↓ move it without wrap; ← / → move it between the two fields while one of them is focused (the behavior of the first version, kept) and move the selection among the columns while the columns are focused. The selection is stored as the offset of the selected scenario, not as a position, so it follows its scenario when columns come and go; `_update_columns` reconciles it after every rebuild (still shown: keep; gone: the column that took its position, else the last, else none), and a change of the shown gear or band drops it. `ScenarioColumn` gets a `selected` look (white border, same width as the others so the layout never shifts) that is drawn only while the columns have the focus; it wins over the best border when both apply. Enter on the columns does nothing. Delete (only on the columns, with a selection) captures `(gear, band, offset)` of the selected column and opens a `ConfirmDialog`; on confirmation it calls the analysis' discard for exactly that key, and plays the discard sound only when something was discarded (defensive: nothing else can drop it while the dialog holds the keyboard, but the analysis keeps running underneath). Alternative: ← / → always select a column and the fields are reached only with ↑ / ↓; rejected, it removes the first version's way of switching fields and makes Delete reachable with no visible context. Alternative: Delete without confirmation; rejected, the discard is not reversible.

**The analysis discards a given scenario.** `discard_worst(gear, band, current_offset)` is replaced by `discard(gear, band, offset)`: it pops the active accumulator, keeps its statistics (with the band) among the retained discarded scenarios, ends the continuous run when it was the one being sampled, bumps the revision and returns whether something was discarded. No eligibility or current-offset rule applies: the user chose it, and the confirmation dialog is the guard. The selection of a best scenario and the percentage differences are recomputed on the next query as always.

**A reusable confirmation dialog.** `ConfirmDialog` (`app/ui/components/confirm_dialog.py`) reuses the overlay mechanics of `SelectDialog` (child of the window, backdrop covering it, panel centered, keyboard capture, focus given back when it closes) with its own panel (title, message, legend `Enter Sim | Esc Não`) and its own keys: Enter accepts, Esc rejects, auto-repeat and every other key are swallowed. The owner connects to `finished` and treats result 1 as yes. Alternative: a `SelectDialog` with the items `Sim` and `Não`; rejected, its legend and keys (↑ ↓ Enter Esc) do not match the Enter-yes / Esc-no shortcuts that were asked for, and the cursor would let Enter mean either answer.

**Results log needs no new column.** The 18-column header stays; `RPM min` / `RPM max` take the scenario's own band, and the sort key is `(gear, band, offset, discarded)`.

**Settings row.** `NumberRow("ignition_tuning", "rpm_step", "Passo de RPM", step 50, 50 to 1000, " rpm")` after `RPM máximo`, so `test_app_configuration.py` (which compares settings with rows) stays green and `SETTINGS_ON_SCREEN` grows by one.

## Risks / Trade-offs

- [Many bands times many offsets leave each scenario with little data] → the default step of 200 over the default range is a single band, so nothing changes until the user widens the range; `min_scenario_seconds` already keeps thin scenarios out of the comparison.
- [Narrow bands make a sample's RPM jitter across an edge and break runs often, slowing the analysed time] → a step of 200 is wider than normal cruising jitter; the step is a setting, so it can be widened.
- [Changing the range or the step discards the work done] → consistent with the existing behavior, and the results of the run are written to its CSV before the scenarios are cleared (`on_setting_changed` already ends the run first).
- [A dialog open on the road hides the columns and takes the keys] → the analysis keeps running underneath, the dialog is closed with ESC, and the shown gear and band follow the engaged gear and the RPM by themselves, so the dialogs are for looking at other data, not for driving.
- [Deleting a scenario by mistake loses its data on the screen] → the confirmation dialog (Enter yes, Esc no, only on the explicitly selected column) is the guard, and the discarded scenario stays in the results CSV with Discarded `1`.
- [The white selection border hides the green best border of the same column] → the selection is only drawn while the columns have the focus, a moment of reviewing and not of driving; the best column is again marked as soon as the focus leaves the columns.
- [Stale `.pyc` can mask test results after edits within the same second] → clear `__pycache__` if a result looks impossible (see CLAUDE.md).

## Migration Plan

No data migration. This change requires `select-dialog` to be applied first (see proposal.md, Dependency). Existing `config.json` files work unchanged because `rpm_step` defaults to 200. Rollback is reverting the change; a `rpm_step` key left in `config.json` is ignored by the older code.
