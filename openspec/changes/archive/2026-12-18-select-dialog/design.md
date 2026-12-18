## Context

Screens are `QWidget`s in a `QStackedWidget`. `AppWindow.keyPressEvent` consumes the global shortcuts (F1-F4, F12), delivers every other key to the visible screen, then announces the non-repeating press of a data screen to the event marker (`key_event`). Selecting among alternatives exists today only as ←/→ stepping on the Settings `Porta` row (`_change_port`, without wrap, list re-read at every press). The Home, Settings and ECU screens navigate with ↑/↓; the VE and Ignition screens use ↑/↓ to change values. See proposal.md for motivation.

## Goals / Non-Goals

**Goals:**
- One reusable component for "pick from a list" that works with the keyboard only, is readable at a glance and cannot leak keys to the screen under it.
- Optional multiple choice with checkboxes, ready for later fields.
- A consistent key convention: arrows navigate, `[` increments, `]` decrements.

**Non-Goals:**
- No mouse/touch interaction.
- No search/filter inside the dialog, no grouping, no minimum or maximum number of checked items.
- No new user of the multiple-choice mode in this change (the analysed gears setting is a later candidate).
- The ECU screen is untouched: it only toggles between two options.
- The Ignition tuning screen is handled by `ignition-rpm-bands` after this change is applied.

## Decisions

**Two classes in `app/ui/components/select_field.py`: `SelectField` and `SelectDialog`.** `SelectField` is a small `QFrame` that renders the value and the indicator and exposes `set_focused(bool)`, `open_dialog()` and a signal with the new value(s). The owner sets the title (field name), the optional description, whether the choice is multiple, the current value, and a callable that returns the items (`value`, `label`, optional `marker`) each time the dialog opens. Alternative: a function that builds a one-off dialog per screen; rejected, the gear field, the band field and the port row would each re-implement the layout and the key rules.

**The dialog is an overlay widget inside the application window, not a top-level window.** `SelectDialog` is a `QWidget` child of the application window (`field.window()`). When opened it covers the whole window with a translucent dark backdrop, which dims the screen under it, and draws its panel (black, thin gray border) centered on top. It keeps the `QDialog`-like API (`open()`, `accept()`, `reject()`, a `finished` signal, plus `chosen`), so the owners and the tests that drive it with key events are unchanged. `open()` does not block, so the telemetry timers and signals keep running while it is up (the Ignition screen keeps analysing), and tests need no nested event loop. It is repositioned to cover the window on every resize, like the `ErrorOverlay`.

Why not a `QDialog`: it was the first implementation and, under WSLg (Qt on Wayland/X11 over a fullscreen window), it appeared as a separate window that could not be centered over the application. An overlay stays inside the one window on every platform.

Keyboard capture still holds without any change to `AppWindow`: Qt delivers a key press to the focused widget first and only sends it up to the parent when the widget ignores it. The overlay takes the focus when it opens and accepts every key (it swallows the ones it does not use), so the key never reaches `AppWindow.keyPressEvent`, the global shortcuts or the `key_event` announcement. Alternative: have `AppWindow` check "is a modal open?" before routing; rejected as the primary mechanism, it would make the window know about every modal, but it stays available as a fallback if the focus approach proves fragile.

The overlay stacks below the `ErrorOverlay`: a connection error shown while the dialog is open stays visible over it (the error overlay never takes focus, so it does not disturb the dialog).

**The dialog reports through a signal, only when the value differs.** Choosing the current value emits nothing, so the `Porta` row does not reconnect for no reason. Multiple choice compares the checked list to the initial one in item order.

**Scrolling is a fixed window of 8 rows.** The dialog keeps a first-visible index, moves it when the cursor leaves the window, and draws `▲` / `▼` when items are hidden. A fixed count keeps the behavior testable without depending on the screen size; 8 rows at the screen's font size fit comfortably in a 1080p window.

**Navigation wraps.** Consistent with the Home, Settings and ECU screens, and with long lists (15 bands) it saves key presses.

**Settings: key handling by role.** The Settings screen's `keyPressEvent` maps `[` to increase and `]` to decrease on numeric rows (Qt `Key_BracketLeft` / `Key_BracketRight`), and Enter on `Porta` opens the dialog (the field is the row's value display). ← and → are ignored. The `Porta` items are built from `_port_choices()` on each opening. Everything else on the screen (rows, status, wizard) is unchanged.

**VE: the same two keys.** `[` calls `_adjust_ve(+5.0)` and `]` calls `_adjust_ve(-5.0)`; ↑ and ↓ lose their handler. Auto-repeat stays enabled there, as the spec requires.

**Keyboard layout.** `Key_BracketLeft` / `Key_BracketRight` are layout-independent in Qt for the keys the user pressed. The user confirmed `[` sits above `]` on their keyboard, so `[` (increase) is the upper key.

## Risks / Trade-offs

- [`open()` returns immediately, and the capture relies on the overlay owning the keyboard focus, so a focus mistake lets keys fall through to the window] → the overlay takes focus when it opens (and gets it back if it ever loses it while visible), the focus goes back to the widget that had it when the overlay closes, and tests send real key presses through a real `AppWindow` to check that nothing leaks while it is open and that the screen gets the keys again after.
- [A hidden or stale overlay could keep the focus or cover the screen] → closing hides and deletes it; leaving the screen (`on_deactivated`) rejects it; resizing the window re-covers it. This cannot be fully exercised offscreen, so the manual-check task covers it on Windows and on WSL.
- [Moving values from ←/→ to `[` `]` changes muscle memory on Settings and VE] → requested by the user; the hint lines on both screens show the new keys.
- [Enter that opens the dialog is still announced to the event marker on data screens] → accepted, it is an ordinary key press of the screen; the keys inside the dialog are not.
- [The multiple-choice mode has no user yet] → covered by the component's tests and kept small.

## Migration Plan

No data or configuration migration. Rollback is reverting the change. `ignition-rpm-bands` must be applied after this change: its Settings and Ignition deltas assume the select field and the new key convention.
