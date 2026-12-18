## 1. Select field component

- [x] 1.1 Create `dashboard/app/ui/components/select_field.py` with `SelectField` (value text, `▾` / `☑` indicator, focused state, `open_dialog()`, change signal) and verify with tests in a new `dashboard/tests/test_select_field.py` for the scenarios of "Field appearance" and "Opening the dialog"
- [x] 1.2 Add `SelectDialog`: title, optional description, separators, items with `●` / checkboxes / extra marker, row under the cursor styled like the Home selection, legend for single and multiple choice; verify with tests in `dashboard/tests/test_select_field.py` for every scenario of "Dialog layout"
- [x] 1.6 Turn `SelectDialog` from a window-modal `QDialog` into an overlay `QWidget` child of `field.window()`, keeping `open()`, `accept()`, `reject()`, `finished` and `chosen`: translucent dark backdrop covering the window, panel centered on top, re-covered and re-centered when the window is resized, focus taken on `open()` and returned to the previous focus widget on close, stacked below the `ErrorOverlay`; verify with tests in `dashboard/tests/test_select_field.py` for "Inside the window" and "Window resized" (using a real `AppWindow`), and update the tests that assumed a top-level window (centered over the window, `isWindow()`, modality)
- [x] 1.3 Add the cursor logic (↑ ↓ with wrap, start position, window of 8 rows with `▲` / `▼`, held arrows) and verify with tests in `dashboard/tests/test_select_field.py` for every scenario of "Cursor navigation"
- [x] 1.4 Add single choice (Enter chooses and reports only a different value, ESC cancels, auto-repeat of Enter / ESC ignored) and multiple choice (Space marks, Enter confirms and reports only a changed list in item order, ESC discards, empty list allowed); verify with tests in `dashboard/tests/test_select_field.py` for every scenario of "Single choice" and "Multiple choice"
- [x] 1.5 (re-verify after 1.6, the capture now relies on the overlay owning the focus) Capture the keyboard: the dialog swallows every key it does not use, no key reaches the screen under it nor the event marker, and the focus returns to the screen when it closes; verify with tests in `dashboard/tests/test_select_field.py` using a real `AppWindow` or a stub screen for "Shortcut blocked", "Other keys ignored", "Not announced" and "Back to the screen"

## 2. Settings screen

- [x] 2.1 Make the `Porta` row a `SelectField` in `dashboard/app/ui/settings/screen.py`: Enter opens the dialog (title `Porta`, description `Porta serial do inclinômetro`, items from the port list read at opening, cursor on the configured port), a different choice sets, saves and reconnects, ESC and the same port change nothing, ← and → no longer change the port; verify with tests in `dashboard/tests/test_settings_screen.py` for every scenario of "Gyroscope port row"
- [x] 2.2 Change the numeric rows to `[` (increase) and `]` (decrease), ignore ← and →, and update the hint line to `↑↓ Navegar | [ Aumenta   ] Diminui | Enter Executar | Esc Voltar`; verify with tests in `dashboard/tests/test_settings_screen.py` for every scenario of "Numeric setting rows" (including "Arrows do not change values"), the held-key scenario of "Keys and event marker" and the hint of "Settings screen layout"
- [x] 2.3 Update the existing Settings tests that pressed ← / → on the port or on a numeric row to the new keys, so no test still relies on the old behavior; verify with `dashboard/tests/test_settings_screen.py` passing

## 3. VE calibration screen

- [x] 3.1 Move the VE edit from ↑ / ↓ to `[` / `]` in `dashboard/app/ui/ve_calibration/screen.py` (arrows do nothing, auto-repeat still repeats the edit) and update the footer hint to `[ +5 VE   ] -5 VE   O Open Loop   P Close Loop   R Resetar   ESC Voltar`; verify with tests in `dashboard/tests/test_ve_calibration_screen.py` for "Footer hints", "Increase", "Decrease", "Arrows do nothing", "No operating point" and "Reset", and update the old ↑ / ↓ tests

## 4. Wrap-up

- [x] 4.1 Run the full suite (`python -m pytest`, from `dashboard/`; WSL: `.venv-wsl/bin/python -m pytest`) and verify it passes
- [x] 4.2 Manual check, not unit testable (the real fullscreen window on Windows and on WSL): open the `Porta` dialog and verify it appears inside the fullscreen window (no separate window) with the screen dimmed under it, takes the keys, blocks F1-F12 while open, and returns the keyboard to the Settings screen when closed; on the VE screen verify `[` and `]` on the real keyboard (`[` is the upper key)
