# confirm-dialog Specification

## Purpose
Defines the confirmation dialog, a keyboard-only modal overlay inside the application window that asks a yes/no question before a destructive action, answered with Enter (yes) or ESC (no).

## Requirements

### Requirement: Confirmation dialog layout
The dialog SHALL be a modal overlay drawn inside the application window, never a separate window, laid out like the select dialog (see `select-field`, "Dialog layout"): a translucent dark backdrop covering the whole application window and a centered panel with a black background and a thin gray border, kept centered when the window is resized while it is open. The panel shows from top to bottom: a title, a message (the question) right below it, a separator and the legend `Enter Sim | Esc Não`. The title and the message are provided by the owner.

#### Scenario: Inside the window
- **WHEN** the dialog opens
- **THEN** it is a child of the application window, not a top-level window, and it covers the window with the panel centered in it

#### Scenario: Title, message and legend
- **WHEN** the owner opens the dialog with the title `Descartar cenário` and a message
- **THEN** the panel shows that title, that message and the legend `Enter Sim | Esc Não`

#### Scenario: Window resized
- **WHEN** the application window is resized while the dialog is open
- **THEN** the dialog still covers the window and its panel is centered

### Requirement: Confirmation answers
Enter SHALL answer yes and ESC SHALL answer no, and the dialog closes with either one. The owner SHALL be told a yes as a confirmation and a no as a rejection. Holding Enter or ESC SHALL act once (auto-repeat is ignored). No other key answers it.

#### Scenario: Yes
- **WHEN** the dialog is open and the user presses Enter
- **THEN** the dialog closes and the owner is told it was confirmed

#### Scenario: No
- **WHEN** the dialog is open and the user presses ESC
- **THEN** the dialog closes and the owner is told it was rejected, not confirmed

#### Scenario: Held key
- **WHEN** the user holds Enter
- **THEN** the dialog answers once

### Requirement: Confirmation keyboard capture
While the dialog is open it SHALL receive every key press, and no key SHALL reach the screen under it, the global screen shortcuts included, nor be announced to the event marker. Keys other than Enter and ESC SHALL do nothing and the dialog SHALL stay open. When it closes the keyboard SHALL go back to the screen that opened it.

#### Scenario: Shortcut blocked
- **WHEN** the dialog is open and the user presses F2
- **THEN** the screen does not change and the dialog stays open

#### Scenario: Other keys ignored
- **WHEN** the dialog is open and the user presses a letter, an arrow or Delete
- **THEN** nothing changes and the dialog stays open

#### Scenario: Not announced
- **WHEN** the user presses keys inside the dialog
- **THEN** the event marker is not told about them

#### Scenario: Back to the screen
- **WHEN** the dialog closes
- **THEN** the next key press is handled by the screen that opened it
