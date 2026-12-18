"""Spec: openspec/specs/confirm-dialog (change ignition-rpm-bands)."""
from unittest.mock import Mock

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication, QWidget

from app.masterinjection.signal_processor import SignalProcessor
from app.ui.components.confirm_dialog import LEGEND_CONFIRM, ConfirmDialog
from app.ui.window import AppWindow
from tests.helpers import key_press

TITLE = "Descartar cenário"
MESSAGE = "Descartar o cenário +1° da marcha 5ª, faixa 3000-3200?"

_hosts = []


@pytest.fixture(autouse=True)
def _close_hosts():
    yield
    while _hosts:
        _hosts.pop().close()


def make_host(width=1000, height=700):
    host = QWidget()
    host.resize(width, height)
    host.show()
    _hosts.append(host)
    return host


class Opened:
    """A dialog open over a host, recording how it was answered."""

    def __init__(self, parent=None):
        self.host = make_host() if parent is None else parent
        self.dialog = ConfirmDialog(TITLE, MESSAGE, parent=self.host)
        self.confirmed = Mock()
        self.finished = Mock()
        self.dialog.confirmed.connect(self.confirmed)
        self.dialog.finished.connect(self.finished)
        self.dialog.open()

    def press(self, key, auto_repeat=False):
        QApplication.sendEvent(self.dialog, key_press(key, auto_repeat))


@pytest.fixture
def opened(qapp):
    o = Opened()
    yield o
    o.dialog.reject()


@pytest.fixture
def window(qapp, request):
    w = AppWindow(SignalProcessor())
    request.addfinalizer(w.close)
    return w


# ------------------------------------------------------------------------------ layout

def test_the_dialog_is_drawn_inside_the_application_window(qapp):
    """Scenario: Inside the window."""
    o = Opened()
    window = o.host

    assert o.dialog.parentWidget() is window and not o.dialog.isWindow() and o.dialog.isVisible()
    assert o.dialog.geometry() == window.rect()
    assert abs(o.dialog.panel.geometry().center().x() - window.rect().center().x()) <= 1
    assert abs(o.dialog.panel.geometry().center().y() - window.rect().center().y()) <= 1
    assert "rgba(0, 0, 0," in o.dialog.styleSheet() and "black" in o.dialog.panel.styleSheet()
    o.dialog.reject()


def test_the_panel_shows_the_title_the_message_and_the_legend(opened):
    """Scenario: Title, message and legend."""
    dialog = opened.dialog

    assert dialog.title_label.text() == TITLE
    assert dialog.message_label.text() == MESSAGE
    assert dialog.legend_label.text() == LEGEND_CONFIRM == "Enter Sim | Esc Não"


def test_the_dialog_follows_a_resize_of_the_window(qapp):
    """Scenario: Window resized."""
    o = Opened()
    o.host.resize(1300, 900)
    qapp.processEvents()

    assert o.dialog.geometry() == o.host.rect() and o.host.width() == 1300
    assert abs(o.dialog.panel.geometry().center().x() - o.host.rect().center().x()) <= 1
    assert abs(o.dialog.panel.geometry().center().y() - o.host.rect().center().y()) <= 1
    o.dialog.reject()


# ------------------------------------------------------------------------------ answers

@pytest.mark.parametrize("key", [Qt.Key.Key_Return, Qt.Key.Key_Enter])
def test_enter_answers_yes(opened, key):
    """Scenario: Yes."""
    opened.press(key)

    assert not opened.dialog.isVisible()
    opened.confirmed.assert_called_once()
    opened.finished.assert_called_once_with(1)


def test_escape_answers_no(opened):
    """Scenario: No."""
    opened.press(Qt.Key.Key_Escape)

    assert not opened.dialog.isVisible()
    opened.confirmed.assert_not_called()
    opened.finished.assert_called_once_with(0)


@pytest.mark.parametrize("key", [Qt.Key.Key_Return, Qt.Key.Key_Escape])
def test_a_held_key_acts_once(opened, key):
    """Scenario: Held key."""
    opened.press(key, auto_repeat=True)

    assert opened.dialog.isVisible()
    opened.confirmed.assert_not_called()
    opened.finished.assert_not_called()
    opened.press(key)
    opened.press(key, auto_repeat=True)
    assert opened.finished.call_count == 1


# ------------------------------------------------------------------------ keyboard capture

class KeyRecorder(QWidget):
    def __init__(self):
        super().__init__()
        self.keys = []

    def keyPressEvent(self, event):
        self.keys.append(event.key())


def test_other_keys_do_nothing_and_never_reach_the_screen(qapp):
    """Scenario: Other keys ignored."""
    screen = KeyRecorder()
    screen.resize(800, 600)
    screen.show()
    _hosts.append(screen)
    o = Opened(parent=screen)

    for key in (Qt.Key.Key_A, Qt.Key.Key_Left, Qt.Key.Key_Up, Qt.Key.Key_Space, Qt.Key.Key_Delete,
                Qt.Key.Key_BracketLeft, Qt.Key.Key_Tab, Qt.Key.Key_F2):
        o.press(key)

    assert screen.keys == [] and o.dialog.isVisible()
    o.confirmed.assert_not_called()
    o.finished.assert_not_called()
    o.dialog.reject()


def test_the_dialog_accepts_every_key_so_none_propagates_to_the_window(opened):
    """Requirement: Confirmation keyboard capture."""
    for key in (Qt.Key.Key_A, Qt.Key.Key_F2, Qt.Key.Key_Left, Qt.Key.Key_Delete):
        event = key_press(key)
        event.ignore()
        opened.dialog.keyPressEvent(event)
        assert event.isAccepted(), key


def test_global_shortcuts_are_blocked_while_the_dialog_is_open(window):
    """Scenario: Shortcut blocked."""
    o = Opened(parent=window)

    o.press(Qt.Key.Key_F2)
    o.press(Qt.Key.Key_F12)

    assert window._current_screen_name == "home" and o.dialog.isVisible()
    o.dialog.reject()


def test_the_event_marker_is_not_told_about_the_dialog_keys(window):
    """Scenario: Not announced."""
    window.show_screen("dashboard")
    announced = Mock()
    window.key_event.connect(announced)
    o = Opened(parent=window)

    for key in (Qt.Key.Key_Down, Qt.Key.Key_Space, Qt.Key.Key_Return):
        o.press(key)

    announced.assert_not_called()


def test_the_keyboard_goes_back_to_the_screen_when_the_dialog_closes(window):
    """Scenario: Back to the screen."""
    o = Opened(parent=window)
    o.press(Qt.Key.Key_Escape)

    window.keyPressEvent(key_press(Qt.Key.Key_F2))

    assert window._current_screen_name == "ve_calibration"
