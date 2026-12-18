# select-field Specification

## Purpose
Defines the select field, a keyboard-only component that shows the current choice and, on Enter, opens a modal dialog (an overlay inside the application window) listing the alternatives one below the other, for choosing one of them or, optionally, several with checkboxes.

## Requirements

### Requirement: Field appearance
A select field SHALL show the text of its current value followed by an indicator that tells the user the value is picked from a list: `▾` for a single choice and `☑` for a multiple choice. The text of a single choice SHALL be the label of the chosen item followed by its marker text when it has one (see "Dialog layout"), or `--` when no item matches the value. The text of a multiple choice SHALL be the labels of the checked items in item order separated by `, `, or `--` when none is checked. The field SHALL have a focused state, set by the screen that owns it, drawn with a blue border and a translucent blue background like the selected Home menu item, and an unfocused state with no border.

#### Scenario: Single choice
- **WHEN** the items are `4ª` and `5ª` and the value is the second
- **THEN** the field reads `5ª ▾`

#### Scenario: Marker in the field
- **WHEN** the chosen item has the label `5ª` and the marker `•`
- **THEN** the field reads `5ª • ▾`

#### Scenario: Multiple choice
- **WHEN** the field is multiple, the items are `4ª`, `5ª` and `6ª` and the first and the third are checked
- **THEN** the field reads `4ª, 6ª ☑`

#### Scenario: Nothing chosen
- **WHEN** the value matches no item, or a multiple field has nothing checked
- **THEN** the field reads `--` followed by its indicator

#### Scenario: Focus
- **WHEN** the owner focuses the field
- **THEN** the field shows the blue border, and loses it when the owner removes the focus

### Requirement: Opening the dialog
Enter on a focused select field SHALL open its selection dialog; no other key SHALL open it. The owner SHALL provide the items every time the dialog is about to open, so a list that changes over time is current. A field whose list is empty SHALL NOT open the dialog. Opening the dialog SHALL NOT change the value.

#### Scenario: Enter opens
- **WHEN** the field is focused with items and the user presses Enter
- **THEN** the dialog is open

#### Scenario: Other keys do not open
- **WHEN** the field is focused and the user presses Space, ↑, ↓, ← or →
- **THEN** no dialog opens

#### Scenario: Items read at opening
- **WHEN** the owner's list changed since the previous opening
- **THEN** the dialog shows the current list

#### Scenario: Empty list
- **WHEN** the owner provides no items and the user presses Enter
- **THEN** no dialog opens

### Requirement: Dialog layout
The dialog SHALL be a modal overlay drawn inside the application window, never a separate window. It SHALL cover the whole application window with a translucent dark backdrop that dims the screen under it, and SHALL show its panel, with a black background and a thin gray border, centered over the application window, also when the window is resized while it is open. The panel shows from top to bottom: a title with the name of the field (always present); an optional description, shown right below the title only when the owner provides one; the items, one below the other, with a separator above and below the list; and a legend at the bottom. The legend of a single choice SHALL read `↑↓ Navegar | Enter Selecionar | Esc Cancelar` and the legend of a multiple choice SHALL read `↑↓ Navegar | Espaço Marcar | Enter Confirmar | Esc Cancelar`. The row under the cursor SHALL be drawn with white text, a blue border and a translucent blue background, like the selected Home menu item. In a single choice the item that is the current value SHALL be marked with `●`; in a multiple choice every item SHALL have a checkbox, `☐` when unchecked and `☑` when checked. An item MAY carry an extra marker text provided by the owner (for example `•`), shown after its label.

#### Scenario: Inside the window
- **WHEN** the dialog opens
- **THEN** it is a child of the application window, not a top-level window, and it covers the window with the panel centered in it

#### Scenario: Window resized
- **WHEN** the application window is resized while the dialog is open
- **THEN** the dialog still covers the window and its panel is centered

#### Scenario: Title and legend
- **WHEN** the dialog of the field `Marcha` opens
- **THEN** its title reads `Marcha` and its legend reads `↑↓ Navegar | Enter Selecionar | Esc Cancelar`

#### Scenario: Description
- **WHEN** the owner provides a description
- **THEN** it is shown right below the title

#### Scenario: No description
- **WHEN** the owner provides none
- **THEN** only the title is shown above the list

#### Scenario: Current value marked
- **WHEN** the dialog of a single choice opens with the second item as the value
- **THEN** that item is marked with `●` and the cursor is on it

#### Scenario: Checkboxes
- **WHEN** the dialog of a multiple choice opens with the first item checked
- **THEN** the first item shows `☑`, the others show `☐` and the legend names Space as the key that marks

#### Scenario: Extra marker
- **WHEN** an item carries the marker `•`
- **THEN** the dialog shows it after the label of that item

### Requirement: Cursor navigation
↑ SHALL move the cursor to the previous item and ↓ to the next one, wrapping around at both ends. The cursor SHALL start on the item that is the current value of a single choice (on the first item when none is) and on the first item of a multiple choice. The dialog SHALL show at most 8 items at once; when there are more, it SHALL scroll to keep the cursor row visible and SHALL show `▲` above the list while there are items above and `▼` below it while there are items below. Holding ↑ or ↓ SHALL keep moving the cursor.

#### Scenario: Move down
- **WHEN** the cursor is on the first of three items and the user presses ↓
- **THEN** the cursor is on the second

#### Scenario: Wrap
- **WHEN** the cursor is on the last item and the user presses ↓, or on the first item and the user presses ↑
- **THEN** the cursor is on the first, or on the last

#### Scenario: Scrolling
- **WHEN** there are 15 items and the cursor moves to the 10th
- **THEN** 8 items are shown, the 10th among them, with `▲` above and `▼` below

#### Scenario: Held key
- **WHEN** the user holds ↓
- **THEN** the cursor keeps moving

### Requirement: Single choice
In a single choice, Enter SHALL close the dialog and choose the item under the cursor. The owner SHALL be told the chosen value only when it differs from the current value; choosing the current value SHALL change nothing. ESC SHALL close the dialog without choosing, leaving the value unchanged. Auto-repeat events of Enter and ESC SHALL be ignored.

#### Scenario: Choose
- **WHEN** the cursor is moved to another item and the user presses Enter
- **THEN** the dialog closes and the owner is told that item's value

#### Scenario: Choose the current value
- **WHEN** the dialog opens and the user presses Enter without moving
- **THEN** the dialog closes and the owner is told nothing

#### Scenario: Cancel
- **WHEN** the cursor is moved and the user presses ESC
- **THEN** the dialog closes and the value is unchanged

#### Scenario: Held Enter
- **WHEN** the user holds Enter after the dialog opened
- **THEN** the repeats are ignored

### Requirement: Multiple choice
A select field MAY be configured for a multiple choice. In a multiple choice, Space SHALL check or uncheck the item under the cursor; Enter SHALL close the dialog and confirm the checked items, telling the owner the list of their values in item order only when it differs from the previous one; ESC SHALL close the dialog discarding every change made since it opened. Auto-repeat events of Space, Enter and ESC SHALL be ignored. The checked items when the dialog opens SHALL be the current values. A multiple choice with no item checked SHALL be allowed.

#### Scenario: Mark and confirm
- **WHEN** the user presses Space on the first item, moves down, presses Space on the second and presses Enter
- **THEN** the dialog closes and the owner is told the values of both items

#### Scenario: Unmark
- **WHEN** an item is checked and the user presses Space on it
- **THEN** it becomes unchecked

#### Scenario: Cancel discards
- **WHEN** the user checks an item and presses ESC
- **THEN** the dialog closes and the field keeps its previous values

#### Scenario: Unchanged
- **WHEN** the user presses Enter without changing any checkbox
- **THEN** the dialog closes and the owner is told nothing

#### Scenario: Nothing checked
- **WHEN** the user unchecks every item and presses Enter
- **THEN** the owner is told an empty list

### Requirement: Keyboard capture
While the dialog is open it SHALL receive every key press, and no key SHALL reach the screen under it, the global screen shortcuts included, nor be announced to the event marker. Keys other than ↑, ↓, Enter, ESC and, in a multiple choice, Space SHALL do nothing. The dialog SHALL close only by Enter or ESC, and when it closes the keyboard SHALL go back to the screen that opened it.

#### Scenario: Shortcut blocked
- **WHEN** the dialog is open and the user presses F2
- **THEN** the screen does not change and the dialog stays open

#### Scenario: Other keys ignored
- **WHEN** the dialog is open and the user presses a letter, ← or →
- **THEN** nothing changes

#### Scenario: Not announced
- **WHEN** the user presses keys inside the dialog
- **THEN** the event marker is not told about them

#### Scenario: Back to the screen
- **WHEN** the dialog closes
- **THEN** the next key press is handled by the screen that opened it
