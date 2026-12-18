"""Spec: openspec/specs/select-field (change select-dialog)."""
from unittest.mock import Mock

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication, QWidget

from app.masterinjection.signal_processor import SignalProcessor
from app.ui.components.select_field import (
    LEGEND_MULTI, LEGEND_SINGLE, VISIBLE_ROWS, SelectField, SelectItem,
)
from app.ui.window import AppWindow
from tests.helpers import key_press

GEARS = [SelectItem(4, "4ª"), SelectItem(5, "5ª"), SelectItem(6, "6ª")]


_hosts = []


@pytest.fixture(autouse=True)
def _close_hosts():
    """The windows the dialogs are drawn in (a dialog is an overlay of its field's window)."""
    yield
    while _hosts:
        _hosts.pop().close()


def make_host(width=1000, height=700):
    host = QWidget()
    host.resize(width, height)
    host.show()
    _hosts.append(host)
    return host


def make_field(qapp, items=None, value=5, multi=False, description="", title="Marcha", parent=None):
    if parent is None:
        parent = make_host()
    field = SelectField(title, GEARS if items is None else items, value=value, multi=multi,
                        description=description, parent=parent)
    field.changes = []
    field.changed.connect(field.changes.append)
    return field


def press(widget, key, auto_repeat=False):
    """A real key event delivered the way Qt delivers it (with propagation to the parent when ignored)."""
    event = key_press(key, auto_repeat)
    QApplication.sendEvent(widget, event)
    return event


@pytest.fixture
def field(qapp):
    f = make_field(qapp)
    yield f
    if f.dialog is not None:
        f.dialog.reject()


@pytest.fixture
def opened(qapp):
    """A single-choice field with its dialog open on the second item."""
    f = make_field(qapp)
    f.open_dialog()
    yield f
    if f.dialog is not None:
        f.dialog.reject()


@pytest.fixture
def multi_opened(qapp):
    """A multiple-choice field with the first item checked and its dialog open."""
    f = make_field(qapp, value=[4], multi=True, title="Marchas")
    f.open_dialog()
    yield f
    if f.dialog is not None:
        f.dialog.reject()


# ── Field appearance ─────────────────────────────────────────────────────────────────────────────────────

def test_single_choice_reads_the_label_and_the_indicator(field):
    """Scenario: Single choice."""
    assert field.text() == "5ª ▾"


def test_marker_of_the_chosen_item_is_in_the_field(qapp):
    """Scenario: Marker in the field."""
    f = make_field(qapp, items=[SelectItem(4, "4ª"), SelectItem(5, "5ª", "•")])
    assert f.text() == "5ª • ▾"


def test_multiple_choice_lists_the_checked_labels_in_item_order(qapp):
    """Scenario: Multiple choice."""
    f = make_field(qapp, value=[6, 4], multi=True)
    assert f.text() == "4ª, 6ª ☑"


def test_nothing_chosen_reads_dashes(qapp):
    """Scenario: Nothing chosen."""
    assert make_field(qapp, value=99).text() == "-- ▾"
    assert make_field(qapp, value=[], multi=True).text() == "-- ☑"


def test_the_owner_focuses_the_field(field):
    """Scenario: Focus."""
    assert not field.focused and "#1E90FF" not in field.styleSheet()

    field.set_focused(True)
    assert field.focused and "#1E90FF" in field.styleSheet()

    field.set_focused(False)
    assert not field.focused and "#1E90FF" not in field.styleSheet()


def test_set_value_redraws_without_emitting(field):
    field.set_value(4)

    assert field.text() == "4ª ▾" and field.changes == []


# ── Opening the dialog ───────────────────────────────────────────────────────────────────────────────────

def test_enter_opens_the_dialog(field):
    """Scenario: Enter opens."""
    used = field.handle_key(key_press(Qt.Key.Key_Return))

    assert used and field.dialog is not None and field.dialog.isVisible()


def test_keypad_enter_also_opens(field):
    assert field.handle_key(key_press(Qt.Key.Key_Enter)) and field.dialog is not None


@pytest.mark.parametrize("key", [Qt.Key.Key_Space, Qt.Key.Key_Up, Qt.Key.Key_Down, Qt.Key.Key_Left, Qt.Key.Key_Right])
def test_other_keys_do_not_open(field, key):
    """Scenario: Other keys do not open."""
    assert not field.handle_key(key_press(key)) and field.dialog is None


def test_held_enter_does_not_open(field):
    assert not field.handle_key(key_press(Qt.Key.Key_Return, auto_repeat=True)) and field.dialog is None


def test_items_are_read_every_time_the_dialog_opens(qapp):
    """Scenario: Items read at opening."""
    ports = [SelectItem("", "Nenhuma")]
    f = make_field(qapp, items=lambda: list(ports), value="")
    f.open_dialog()
    assert f.dialog.row_texts() == ["● Nenhuma"]
    f.dialog.reject()

    ports.append(SelectItem("COM3", "COM3"))
    f.open_dialog()
    assert f.dialog.row_texts() == ["● Nenhuma", "  COM3"]
    f.dialog.reject()


def test_an_empty_list_does_not_open(qapp):
    """Scenario: Empty list."""
    f = make_field(qapp, items=[], value=None)

    assert not f.open_dialog() and f.dialog is None


def test_opening_does_not_change_the_value(field):
    field.open_dialog()

    assert field.value == 5 and field.changes == []


def test_a_second_open_while_open_does_nothing(field):
    field.open_dialog()
    first = field.dialog

    assert not field.open_dialog() and field.dialog is first


# ── Dialog layout ────────────────────────────────────────────────────────────────────────────────────────

def test_title_and_legend(opened):
    """Scenario: Title and legend."""
    dialog = opened.dialog

    assert dialog.title_label.text() == "Marcha"
    assert dialog.legend_label.text() == "↑↓ Navegar | Enter Selecionar | Esc Cancelar" == LEGEND_SINGLE


def test_description_is_right_below_the_title(qapp):
    """Scenario: Description."""
    f = make_field(qapp, description="Marcha cujos cenários são mostrados")
    f.open_dialog()
    dialog = f.dialog
    layout = dialog.panel.layout()

    assert dialog.description_label.text() == "Marcha cujos cenários são mostrados"
    assert layout.itemAt(0).widget() is dialog.title_label and layout.itemAt(1).widget() is dialog.description_label
    dialog.reject()


def test_no_description_shows_only_the_title(opened):
    """Scenario: No description."""
    dialog = opened.dialog

    assert dialog.description_label is None and dialog.panel.layout().itemAt(1).widget() is not dialog.title_label


def test_items_are_listed_one_below_the_other_with_the_current_one_marked(opened):
    """Scenario: Current value marked."""
    dialog = opened.dialog

    assert dialog.row_texts() == ["  4ª", "● 5ª", "  6ª"]
    assert dialog.cursor == 1


def test_the_cursor_row_is_highlighted(opened):
    labels = opened.dialog.row_labels

    assert "#1E90FF" in labels[1].styleSheet() and "#1E90FF" not in labels[0].styleSheet()


def test_multiple_choice_has_checkboxes_and_names_space_in_the_legend(multi_opened):
    """Scenario: Checkboxes."""
    dialog = multi_opened.dialog

    assert dialog.row_texts() == ["☑ 4ª", "☐ 5ª", "☐ 6ª"]
    assert dialog.legend_label.text() == "↑↓ Navegar | Espaço Marcar | Enter Confirmar | Esc Cancelar" == LEGEND_MULTI
    assert dialog.cursor == 0


def test_an_item_marker_is_shown_after_its_label(qapp):
    """Scenario: Extra marker."""
    f = make_field(qapp, items=[SelectItem(4, "4ª", "•"), SelectItem(5, "5ª")])
    f.open_dialog()

    assert f.dialog.row_texts() == ["  4ª •", "● 5ª"]
    f.dialog.reject()


def test_the_dialog_is_drawn_inside_the_application_window(qapp):
    """Scenario: Inside the window (a child of the window that covers it, the panel centered)."""
    f = make_field(qapp)
    window = f.window()
    f.open_dialog()
    dialog = f.dialog

    assert dialog.parentWidget() is window and not dialog.isWindow() and dialog.isVisible()
    assert dialog.geometry() == window.rect()
    assert dialog.panel.geometry().center() == window.rect().center() or (
        abs(dialog.panel.geometry().center().x() - window.rect().center().x()) <= 1
        and abs(dialog.panel.geometry().center().y() - window.rect().center().y()) <= 1
    )
    dialog.reject()


def test_the_backdrop_dims_the_screen_under_the_dialog(opened):
    """Requirement: Dialog layout (a translucent dark backdrop that dims the screen under it)."""
    assert "rgba(0, 0, 0," in opened.dialog.styleSheet()
    assert "black" in opened.dialog.panel.styleSheet()


def test_the_dialog_follows_a_resize_of_the_window(qapp):
    """Scenario: Window resized."""
    f = make_field(qapp)
    window = f.window()
    f.open_dialog()

    window.resize(1300, 900)
    qapp.processEvents()

    assert f.dialog.geometry() == window.rect() and window.width() == 1300
    assert abs(f.dialog.panel.geometry().center().x() - window.rect().center().x()) <= 1
    assert abs(f.dialog.panel.geometry().center().y() - window.rect().center().y()) <= 1
    f.dialog.reject()


def test_the_dialog_covers_the_real_application_window(window):
    """Scenario: Inside the window (with the real AppWindow, the one the user sees)."""
    f = make_field(None, parent=window)
    f.open_dialog()

    assert f.dialog.parentWidget() is window and not f.dialog.isWindow()
    assert f.dialog.geometry() == window.rect()
    f.dialog.reject()


def test_closing_hides_the_dialog_and_stops_following_the_window(qapp):
    f = make_field(qapp)
    window = f.window()
    f.open_dialog()
    dialog = f.dialog
    dialog.reject()
    window.resize(1100, 800)
    qapp.processEvents()

    assert not dialog.isVisible() and f.dialog is None


def test_the_error_overlay_stays_above_the_dialog(window):
    """Design: a connection error shown while the dialog is open stays visible over it."""
    f = make_field(None, parent=window)
    window.on_connection_error("falha")
    f.open_dialog()

    siblings = window.children()
    assert siblings.index(window._error_overlay) > siblings.index(f.dialog)
    f.dialog.reject()


# ── Cursor navigation ────────────────────────────────────────────────────────────────────────────────────

def test_down_moves_the_cursor(qapp):
    """Scenario: Move down."""
    f = make_field(qapp, value=4)
    f.open_dialog()

    press(f.dialog, Qt.Key.Key_Down)

    assert f.dialog.cursor == 1
    f.dialog.reject()


def test_the_cursor_wraps_at_both_ends(qapp):
    """Scenario: Wrap."""
    f = make_field(qapp, value=6)
    f.open_dialog()
    press(f.dialog, Qt.Key.Key_Down)
    assert f.dialog.cursor == 0

    press(f.dialog, Qt.Key.Key_Up)
    assert f.dialog.cursor == 2
    f.dialog.reject()


def test_a_long_list_scrolls_with_arrows(qapp):
    """Scenario: Scrolling."""
    items = [SelectItem(i, f"item {i + 1}") for i in range(15)]
    f = make_field(qapp, items=items, value=0)
    f.open_dialog()
    dialog = f.dialog
    assert len(dialog.row_texts()) == VISIBLE_ROWS == 8
    assert dialog.up_label.isHidden() and not dialog.down_label.isHidden()

    for _ in range(9):
        press(dialog, Qt.Key.Key_Down)

    texts = dialog.row_texts()
    assert len(texts) == 8 and any(text.endswith("item 10") for text in texts)
    assert not dialog.up_label.isHidden() and not dialog.down_label.isHidden()
    dialog.reject()


def test_wrapping_to_the_last_item_scrolls_to_the_end(qapp):
    items = [SelectItem(i, f"item {i + 1}") for i in range(15)]
    f = make_field(qapp, items=items, value=0)
    f.open_dialog()

    press(f.dialog, Qt.Key.Key_Up)

    assert f.dialog.cursor == 14 and f.dialog.row_texts()[-1].endswith("item 15")
    assert not f.dialog.up_label.isHidden() and f.dialog.down_label.isHidden()
    f.dialog.reject()


def test_the_cursor_starts_on_a_value_far_down_the_list(qapp):
    items = [SelectItem(i, f"item {i + 1}") for i in range(15)]
    f = make_field(qapp, items=items, value=12)
    f.open_dialog()

    assert f.dialog.cursor == 12 and any(text.endswith("item 13") for text in f.dialog.row_texts())
    f.dialog.reject()


def test_holding_an_arrow_keeps_moving(opened):
    """Scenario: Held key."""
    press(opened.dialog, Qt.Key.Key_Down, auto_repeat=True)
    press(opened.dialog, Qt.Key.Key_Down, auto_repeat=True)

    assert opened.dialog.cursor == 0  # 5ª -> 6ª -> wraps to 4ª


def test_the_cursor_starts_on_the_first_item_when_nothing_matches(qapp):
    f = make_field(qapp, value=99)
    f.open_dialog()

    assert f.dialog.cursor == 0 and f.dialog.row_texts() == ["  4ª", "  5ª", "  6ª"]
    f.dialog.reject()


# ── Single choice ────────────────────────────────────────────────────────────────────────────────────────

def test_enter_chooses_the_item_under_the_cursor(opened):
    """Scenario: Choose."""
    press(opened.dialog, Qt.Key.Key_Down)
    press(opened.dialog, Qt.Key.Key_Return)

    assert opened.changes == [6] and opened.value == 6 and opened.text() == "6ª ▾"
    assert opened.dialog is None


def test_choosing_the_current_value_tells_the_owner_nothing(opened):
    """Scenario: Choose the current value."""
    press(opened.dialog, Qt.Key.Key_Return)

    assert opened.changes == [] and opened.dialog is None


def test_escape_cancels(opened):
    """Scenario: Cancel."""
    press(opened.dialog, Qt.Key.Key_Down)
    press(opened.dialog, Qt.Key.Key_Escape)

    assert opened.changes == [] and opened.value == 5 and opened.dialog is None


def test_held_enter_and_escape_are_ignored(opened):
    """Scenario: Held Enter."""
    press(opened.dialog, Qt.Key.Key_Down)
    press(opened.dialog, Qt.Key.Key_Return, auto_repeat=True)
    press(opened.dialog, Qt.Key.Key_Escape, auto_repeat=True)

    assert opened.dialog is not None and opened.dialog.isVisible() and opened.changes == []


# ── Multiple choice ──────────────────────────────────────────────────────────────────────────────────────

def test_space_marks_and_enter_confirms(qapp):
    """Scenario: Mark and confirm."""
    f = make_field(qapp, value=[], multi=True)
    f.open_dialog()

    press(f.dialog, Qt.Key.Key_Space)
    press(f.dialog, Qt.Key.Key_Down)
    press(f.dialog, Qt.Key.Key_Space)
    assert f.dialog.row_texts() == ["☑ 4ª", "☑ 5ª", "☐ 6ª"]
    press(f.dialog, Qt.Key.Key_Return)

    assert f.changes == [[4, 5]] and f.value == [4, 5] and f.text() == "4ª, 5ª ☑" and f.dialog is None


def test_space_unmarks(multi_opened):
    """Scenario: Unmark."""
    press(multi_opened.dialog, Qt.Key.Key_Space)

    assert multi_opened.dialog.row_texts()[0] == "☐ 4ª" and multi_opened.dialog.checked == []


def test_escape_discards_the_marks(multi_opened):
    """Scenario: Cancel discards."""
    press(multi_opened.dialog, Qt.Key.Key_Down)
    press(multi_opened.dialog, Qt.Key.Key_Space)
    press(multi_opened.dialog, Qt.Key.Key_Escape)

    assert multi_opened.changes == [] and multi_opened.value == [4] and multi_opened.dialog is None


def test_confirming_without_changes_tells_the_owner_nothing(multi_opened):
    """Scenario: Unchanged."""
    press(multi_opened.dialog, Qt.Key.Key_Return)

    assert multi_opened.changes == [] and multi_opened.dialog is None


def test_unchecking_everything_is_allowed(multi_opened):
    """Scenario: Nothing checked."""
    press(multi_opened.dialog, Qt.Key.Key_Space)
    press(multi_opened.dialog, Qt.Key.Key_Return)

    assert multi_opened.changes == [[]] and multi_opened.text() == "-- ☑"


def test_the_list_is_reported_in_item_order(qapp):
    f = make_field(qapp, value=[6], multi=True)
    f.open_dialog()
    press(f.dialog, Qt.Key.Key_Space)  # 4ª on
    press(f.dialog, Qt.Key.Key_Return)

    assert f.changes == [[4, 6]]


def test_held_space_marks_only_once(multi_opened):
    press(multi_opened.dialog, Qt.Key.Key_Space)
    press(multi_opened.dialog, Qt.Key.Key_Space, auto_repeat=True)

    assert multi_opened.dialog.checked == []  # the first press unchecked it, the repeat did nothing


def test_space_does_nothing_in_a_single_choice(opened):
    press(opened.dialog, Qt.Key.Key_Space)

    assert opened.dialog.row_texts() == ["  4ª", "● 5ª", "  6ª"] and opened.dialog is not None


# ── Keyboard capture ─────────────────────────────────────────────────────────────────────────────────────

class KeyRecorder(QWidget):
    """The screen under the dialog: it records every key that reaches it."""

    def __init__(self):
        super().__init__()
        self.keys = []

    def keyPressEvent(self, event):
        self.keys.append(event.key())


@pytest.fixture
def window(qapp, request):
    w = AppWindow(SignalProcessor())
    request.addfinalizer(w.close)
    return w


def test_no_key_reaches_the_screen_under_the_dialog(qapp):
    """Scenario: Other keys ignored."""
    screen = KeyRecorder()
    screen.resize(800, 600)
    screen.show()
    _hosts.append(screen)
    f = make_field(qapp, parent=screen)
    f.open_dialog()
    before = (f.dialog.cursor, f.dialog.row_texts())

    for key in (Qt.Key.Key_A, Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_F2, Qt.Key.Key_BracketLeft):
        press(f.dialog, key)

    assert screen.keys == []
    assert (f.dialog.cursor, f.dialog.row_texts()) == before and f.dialog.isVisible()
    f.dialog.reject()


def test_global_shortcuts_are_blocked_while_the_dialog_is_open(window):
    """Scenario: Shortcut blocked."""
    f = make_field(None, parent=window)
    f.open_dialog()

    press(f.dialog, Qt.Key.Key_F2)
    press(f.dialog, Qt.Key.Key_F12)

    assert window._current_screen_name == "home" and f.dialog.isVisible()
    f.dialog.reject()


def test_the_event_marker_is_not_told_about_the_dialog_keys(window):
    """Scenario: Not announced."""
    window.show_screen("dashboard")
    announced = Mock()
    window.key_event.connect(announced)
    f = make_field(None, parent=window)
    f.open_dialog()

    for key in (Qt.Key.Key_Down, Qt.Key.Key_Space, Qt.Key.Key_Return):
        press(f.dialog, key)

    announced.assert_not_called()


def test_the_keyboard_goes_back_to_the_screen_when_the_dialog_closes(window):
    """Scenario: Back to the screen."""
    f = make_field(None, parent=window)
    f.open_dialog()
    press(f.dialog, Qt.Key.Key_Escape)
    assert f.dialog is None

    window.keyPressEvent(key_press(Qt.Key.Key_F2))

    assert window._current_screen_name == "ve_calibration"


def test_the_dialog_accepts_every_key_so_none_propagates_to_the_window(opened):
    """Requirement: Keyboard capture (Qt hands an ignored key to the parent, so the dialog accepts them all)."""
    dialog = opened.dialog

    for key in (Qt.Key.Key_A, Qt.Key.Key_F2, Qt.Key.Key_Left, Qt.Key.Key_BracketLeft, Qt.Key.Key_Tab):
        event = key_press(key)
        event.ignore()
        dialog.keyPressEvent(event)
        assert event.isAccepted(), key


def test_the_dialog_owns_the_keyboard_focus_while_open_and_gives_it_back(window):
    """Requirement: Keyboard capture (focus is what keeps the keys away from the window)."""
    window.activateWindow()
    f = make_field(None, parent=window)
    f.open_dialog()
    assert window.focusWidget() is f.dialog

    f.dialog.reject()

    assert window.focusWidget() is not f.dialog


def test_a_key_sent_to_the_focused_widget_never_reaches_the_window(window):
    """Scenario: Shortcut blocked (through the focus widget, the way a real key press is delivered)."""
    f = make_field(None, parent=window)
    f.open_dialog()
    target = window.focusWidget()
    assert target is f.dialog

    QApplication.sendEvent(target, key_press(Qt.Key.Key_F2))
    QApplication.sendEvent(target, key_press(Qt.Key.Key_F12))

    assert window._current_screen_name == "home"
    f.dialog.reject()


def test_tab_does_not_move_the_focus_out_of_the_dialog(window):
    f = make_field(None, parent=window)
    f.open_dialog()

    assert not f.dialog.focusNextPrevChild(True) and not f.dialog.focusNextPrevChild(False)
    f.dialog.reject()
