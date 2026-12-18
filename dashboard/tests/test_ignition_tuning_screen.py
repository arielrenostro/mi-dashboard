"""Spec: openspec/specs/ignition-tuning-screen (changes ignition-tuning-screen and ignition-multi-gear)."""
import csv
import os
from datetime import datetime, timedelta
from unittest.mock import Mock

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication, QLabel

import app.ui.ignition_tuning.ignition_write_controller as write_module
from app.config import config
from app.gyro.state import GyroSnapshot, GyroStatus
from app.masterinjection.protocol import EcuCommand
from app.masterinjection.signal import Signal
from app.masterinjection.signal_processor import SignalProcessor
from app.state.state import vehicle_state
from app.ui.ignition_tuning.analysis import IgnitionAnalysis
from app.ui.ignition_tuning.ignition_map_state import IgnitionMapState
from app.ui.ignition_tuning.results_log import IgnitionResultsLog
from app.ui.ignition_tuning.screen import (
    IgnitionTuningScreen, diff_color, format_band, format_column_offset, format_diff, format_offset, format_time,
)
from tests.helpers import MAP_AXIS, frame_with, ignition_set, key_press

AFFECTED = 7  # MAP_AXIS 10..70 kPa are rows 0..6


def base_row(row):
    return [20 + row + col for col in range(16)]


class RecordingConnection:
    def __init__(self):
        self.sent = []

    def send_command(self, cmd, args=None):
        self.sent.append((cmd, list(args or [])))


class Env:
    """The screen with a fake clock, a recording ECU connection and mocked players."""

    def __init__(self, screen, connection, clock, results_dir=None):
        self.screen = screen
        self.results_dir = results_dir
        self.connection = connection
        self.clock = clock
        self.close = screen.close_fn

    @property
    def state(self):
        return self.screen._state

    def press(self, key, auto_repeat=False):
        self.screen.keyPressEvent(key_press(key, auto_repeat))

    def publish(self, **fields):
        data = ignition_set(**fields)
        vehicle_state.update(data)
        self.screen.on_signal_received(data)

    def feed(self, seconds, step=0.5, **fields):
        for _ in range(round(seconds / step)):
            self.publish(**fields)
            self.clock[0] += step

    def settle(self):
        """Closed-loop settling after the first set, so the next sets are samples."""
        self.feed(5.0)

    def write_now(self):
        """Let the 1 s write delay elapse."""
        self.screen._writer._timer.timeout.emit()

    def go_to(self, offset, **fields):
        """Press Up/Down until `offset`, write, wait for settling."""
        while self.state.offset != offset:
            self.press(Qt.Key.Key_BracketLeft if offset > self.state.offset else Qt.Key.Key_BracketRight)
        self.write_now()
        self.feed(5.0, **fields)

    def columns(self):
        return self.screen._columns

    def dialog_press(self, dialog, key):
        QApplication.sendEvent(dialog, key_press(key))

    def focus_columns(self):
        """↓ ↓: from `Marcha` through `Faixa` to the scenario columns."""
        self.press(Qt.Key.Key_Down)
        self.press(Qt.Key.Key_Down)

    def selected(self):
        """The offsets of the columns drawn as selected."""
        return [c.offset for c in self.columns() if c.is_selected]

    def select(self, offset):
        """Move the selection with ← / → to the column of this offset (the columns are focused)."""
        offsets = [c.offset for c in self.columns()]
        while self.selected() != [offset]:
            here = offsets.index(self.selected()[0])
            self.press(Qt.Key.Key_Left if here > offsets.index(offset) else Qt.Key.Key_Right)

    @property
    def confirm(self):
        return self.screen._confirm

    def delete(self, answer=None):
        """Press Delete; with `answer` True / False also answer the confirmation with Enter / Esc."""
        self.press(Qt.Key.Key_Delete)
        if answer is not None:
            dialog = self.confirm
            assert dialog is not None
            self.dialog_press(dialog, Qt.Key.Key_Return if answer else Qt.Key.Key_Escape)
            assert self.confirm is None

    def field(self, which):
        return self.screen.gear_field if which == "gear" else self.screen.band_field

    def open_dialog(self, which):
        """Focus the `gear` or `band` field with the arrows and open its dialog with Enter."""
        self.press(Qt.Key.Key_Up)
        self.press(Qt.Key.Key_Up)  # whatever had the focus, it is on `Marcha` now
        if which == "band":
            self.press(Qt.Key.Key_Right)
        self.press(Qt.Key.Key_Return)
        dialog = self.field(which).dialog
        assert dialog is not None
        return dialog

    def choose(self, which, label):
        """Open the dialog of the field, move the cursor to the item with this label and press Enter."""
        dialog = self.open_dialog(which)
        target = [item.label for item in self.field(which).items()].index(label)
        while dialog.cursor != target:
            self.dialog_press(dialog, Qt.Key.Key_Down)
        self.dialog_press(dialog, Qt.Key.Key_Return)
        assert self.field(which).dialog is None

    def texts(self, column_index, name):
        return self.columns()[column_index].labels[name].text()


def make_screen(clock, tmp_path, gears, state=None, gyro=None, **range_):
    """A screen whose results go to `tmp_path` and whose clock is `clock[0]`; `range_` sets rpm_min/max/step."""
    state = IgnitionMapState(max_map_kpa=70, ceiling=50) if state is None else state
    settings = dict(rpm_min=2900, rpm_max=3100, gears=gears, settle_seconds=5, min_scenario_seconds=20)
    analysis = IgnitionAnalysis(**{**settings, **range_})
    wall = datetime(2026, 10, 15, 14, 0, 0)
    results = IgnitionResultsLog(analysis, directory=str(tmp_path), clock=lambda: clock[0],
                                 wall_clock=lambda: wall + timedelta(seconds=clock[0]))
    return IgnitionTuningScreen(close_fn=Mock(), state=state, analysis=analysis, clock=lambda: clock[0],
                                results=results, gyro=gyro)


@pytest.fixture
def env(qapp, tmp_path):
    connection = RecordingConnection()
    clock = [100.0]

    write_module_original = write_module.get_ecu_connection
    write_module.get_ecu_connection = lambda: connection
    screen = make_screen(clock, tmp_path, [5])
    screen._players = {name: Mock() for name in screen._players}
    screen._writer._player = Mock()
    # The ECU publishes the axis and the rows to the shared state; the screen reacts to those events.
    vehicle_state.set_map_breakpoints(MAP_AXIS)
    for row in range(16):
        vehicle_state.set_ignition_row(base_row(row), row)
    screen.on_activated()
    yield Env(screen, connection, clock, tmp_path)
    screen.on_deactivated()
    write_module.get_ecu_connection = write_module_original


@pytest.fixture
def two_gears(qapp, tmp_path):
    """A screen analysing 4th and 5th gear."""
    connection = RecordingConnection()
    clock = [100.0]
    write_module_original = write_module.get_ecu_connection
    write_module.get_ecu_connection = lambda: connection
    screen = make_screen(clock, tmp_path, [4, 5])
    screen._players = {name: Mock() for name in screen._players}
    screen._writer._player = Mock()
    vehicle_state.set_map_breakpoints(MAP_AXIS)
    for row in range(16):
        vehicle_state.set_ignition_row(base_row(row), row)
    screen.on_activated()
    yield Env(screen, connection, clock, tmp_path)
    screen.on_deactivated()
    write_module.get_ecu_connection = write_module_original


@pytest.fixture
def make_env(qapp, tmp_path):
    """Builds a screen with the given gears and RPM range / step (rpm_min, rpm_max, rpm_step)."""
    original = write_module.get_ecu_connection
    screens = []

    def build(gears=(5,), **range_):
        connection = RecordingConnection()
        clock = [100.0]
        write_module.get_ecu_connection = lambda: connection
        screen = make_screen(clock, tmp_path, list(gears), **range_)
        screen._players = {name: Mock() for name in screen._players}
        screen._writer._player = Mock()
        vehicle_state.set_map_breakpoints(MAP_AXIS)
        for row in range(16):
            vehicle_state.set_ignition_row(base_row(row), row)
        screen.on_activated()
        screens.append(screen)
        return Env(screen, connection, clock, tmp_path)

    yield build
    for screen in screens:
        screen.on_deactivated()
    write_module.get_ecu_connection = original


BANDS = dict(rpm_min=3000, rpm_max=3400, rpm_step=200)  # two bands: 3000-3200 and 3200-3400
WIDE = dict(rpm_min=2000, rpm_max=5000, rpm_step=200)  # fifteen bands


@pytest.fixture
def unloaded(qapp, tmp_path):
    """A screen whose ECU data (axis and rows) never arrived."""
    connection = RecordingConnection()
    clock = [100.0]
    write_module_original = write_module.get_ecu_connection
    write_module.get_ecu_connection = lambda: connection
    screen = make_screen(clock, tmp_path, [5])
    screen._players = {name: Mock() for name in screen._players}
    screen._writer._player = Mock()
    screen.on_activated()
    yield Env(screen, connection, clock)
    screen.on_deactivated()
    write_module.get_ecu_connection = write_module_original


# ------------------------------------------------------------------------ formatting

def test_formatting_helpers():
    assert (format_offset(2), format_offset(0), format_offset(-1)) == ("+2°", "0°", "-1°")
    assert (format_column_offset(1), format_column_offset(0), format_column_offset(-1)) == ("+1°", "0° orig", "-1°")
    assert (format_time(0), format_time(38), format_time(70)) == ("00:00", "00:38", "01:10")
    assert (format_diff(None), format_diff(0.0), format_diff(0.04), format_diff(2.2), format_diff(-1.5)) == (
        "--", "0.0%", "0.0%", "+2.2%", "-1.5%")
    assert diff_color(0.0) == "#2ECC71"
    assert diff_color(1.0) != diff_color(6.0)


# ------------------------------------------------------------------------------ layout

def test_footer_lists_the_keys(env):
    """Scenario: Footer hints."""
    hint = env.screen.hint_label.text()

    for key in ("[", "]", "↑↓", "←→", "Enter", "Delete", "Espaço", "R", "G", "ESC"):
        assert key in hint
    assert hint == ("[ +1°   ] -1°   ↑↓ Campo   ←→ Coluna   Enter Selecionar   Delete Descartar   Espaço Pausa   "
                    "R Resetar   G Zerar inclinação   ESC Voltar")
    assert "X " not in hint


def test_top_bar_shows_the_live_values_and_the_offset(env):
    """Requirement: Top bar."""
    env.publish(rpm=3012, map=47, gear=5, ign=41)
    env.screen._refresh()

    cards = {signal.name: card.big_label.text() for signal, card in env.screen._top_bar_cards.items()}
    assert (cards["RPM"], cards["MAP"], cards["GEAR"], cards["IGN"]) == ("3012", "47", "5", "41")
    assert set(cards) == {"RPM", "MAP", "PEDAL", "GEAR", "IGN", "LAMBDA"}
    assert env.screen.offset_label.text() == "0°"


def test_values_never_received_show_dashes(env):
    env.screen._refresh()

    assert all(card.big_label.text() == "--" for card in env.screen._top_bar_cards.values())


# ------------------------------------------------------------------------------ status

def test_status_analysing(env):
    """Scenario: Analysing."""
    env.settle()
    env.feed(1.0)
    env.screen._refresh()

    assert env.screen.status_label.text() == "ANALISANDO"


def test_status_out_of_range(env):
    """Scenario: Out of range."""
    env.settle()
    env.publish(rpm=3400)
    env.screen._refresh()

    assert env.screen.status_label.text() == "FORA DA FAIXA"


def test_status_paused_has_priority(env):
    """Scenario: Paused has priority."""
    env.settle()
    env.press(Qt.Key.Key_Space)
    env.publish(rpm=3400)

    assert env.screen.status_label.text() == "PAUSADO"


def test_status_waits_for_the_ecu_when_the_map_is_not_loaded(unloaded):
    """Scenario: Map not loaded."""
    unloaded.publish()
    unloaded.screen._refresh()

    assert unloaded.screen.status_label.text() == "AGUARDANDO ECU"


def test_status_settling_after_the_loop_closes_again(env):
    """Scenario: Settling after the loop closes."""
    env.settle()
    env.publish(loop=0)
    env.clock[0] += 1.0
    env.publish(loop=1)
    env.screen._refresh()

    assert env.screen.status_label.text() == "ESTABILIZANDO"

    env.clock[0] += 5.0
    env.screen._refresh()
    assert env.screen.status_label.text() == "ANALISANDO"


# ------------------------------------------------------------------------------ columns

def test_empty_state_message_when_there_are_no_scenarios(env):
    """Scenario: Empty."""
    env.screen._refresh()

    assert env.columns() == []
    assert not env.screen.empty_label.isHidden()


def test_column_shows_the_scenario(env):
    """Scenario: Column content."""
    env.settle()
    env.go_to(+1, pulse=108, map=46, pedal=495)
    env.feed(39.5, pulse=108, map=46, pedal=495)  # 79 sets: 39 s of intervals
    env.screen._refresh()

    assert env.screen.empty_label.isHidden()
    column = [c for c in env.columns() if c.offset == 1][0]
    labels = {name: label.text() for name, label in column.labels.items()}
    assert labels["header"] == "+1°"
    assert "band" not in labels
    assert labels["time"] == "00:39"
    assert labels["inj"] == "1.08 ms"
    assert labels["map"] == "46.0 kPa"
    assert labels["pedal"] == "50.0 %"
    assert labels["ign"].endswith("40.0")
    assert labels["knock"] == "Knock 0"


def test_columns_are_ordered_by_offset(env):
    """Scenario: Ordering."""
    env.settle()
    env.feed(1.0)
    env.go_to(+1)
    env.feed(1.0)
    env.go_to(-1)
    env.feed(1.0)
    env.screen._refresh()

    assert [c.labels["header"].text() for c in env.columns()] == ["-1°", "0° orig", "+1°"]


def test_ineligible_scenario_shows_dashes_for_the_percentages(env):
    """Scenario: Not eligible."""
    env.settle()
    env.feed(3.0)
    env.screen._refresh()

    column = env.columns()[0]
    assert [column.labels[n].text() for n in ("inj_diff", "map_diff", "pedal_diff")] == ["--", "--", "--"]


def test_eligible_scenarios_show_percentages_and_the_best_has_the_border(env):
    """Scenario: Best border."""
    env.settle()
    env.feed(21.0, pulse=110, map=47)
    env.go_to(+1, pulse=108, map=46)
    env.feed(21.0, pulse=108, map=46)
    env.screen._refresh()

    first, second = env.columns()
    assert (first.is_best, second.is_best) == (False, True)
    assert "#2ECC71" in second.styleSheet() and "#2ECC71" not in first.styleSheet()
    assert second.labels["inj_diff"].text() == "0.0%"
    assert first.labels["inj_diff"].text() == "+1.9%"
    assert first.labels["map_diff"].text() == "+2.2%"


def test_no_border_without_two_eligible_scenarios(env):
    """Scenario: No best."""
    env.settle()
    env.feed(21.0)
    env.screen._refresh()

    assert [c.is_best for c in env.columns()] == [False]


def test_current_offset_column_is_marked(env):
    env.settle()
    env.feed(2.0)
    env.go_to(+1)
    env.feed(2.0)
    env.screen._refresh()

    assert [c.is_current for c in env.columns()] == [False, True]


def test_columns_are_updated_in_place_when_nothing_new_appears(env):
    env.settle()
    env.feed(2.0)
    env.screen._refresh()
    column = env.columns()[0]

    env.feed(2.0)
    env.screen._refresh()

    assert env.columns()[0] is column


# ---------------------------------------------------------------------------------- keys

def test_up_raises_the_offset(env):
    """Scenario: Raise."""
    env.press(Qt.Key.Key_BracketLeft)

    assert env.state.offset == 1
    assert env.screen.offset_label.text() == "+1°"


def test_down_lowers_the_offset(env):
    env.press(Qt.Key.Key_BracketRight)

    assert env.state.offset == -1
    assert env.screen.offset_label.text() == "-1°"


@pytest.mark.parametrize("key", [Qt.Key.Key_BracketLeft, Qt.Key.Key_BracketRight, Qt.Key.Key_Space, Qt.Key.Key_R,
                                 Qt.Key.Key_Escape])
def test_held_keys_act_only_once(env, key):
    """Scenario: Held key."""
    env.press(key, auto_repeat=True)

    assert env.state.offset == 0
    assert not env.screen._analysis.paused
    env.close.assert_not_called()
    assert env.screen._writer._timer.isActive() is False


def test_holding_up_changes_the_offset_once(env):
    env.press(Qt.Key.Key_BracketLeft)
    env.press(Qt.Key.Key_BracketLeft, auto_repeat=True)
    env.press(Qt.Key.Key_BracketLeft, auto_repeat=True)

    assert env.state.offset == 1


def test_up_does_nothing_while_the_map_is_not_loaded(unloaded):
    """Scenario: Map not loaded."""
    unloaded.press(Qt.Key.Key_BracketLeft)
    unloaded.write_now()

    assert unloaded.state.offset == 0
    assert unloaded.connection.sent == []
    assert not unloaded.screen._writer._timer.isActive()


def test_space_toggles_the_pause(env):
    """Scenario: Pause toggle."""
    env.press(Qt.Key.Key_Space)
    assert env.screen._analysis.paused

    env.press(Qt.Key.Key_Space)
    assert not env.screen._analysis.paused


def test_reset_restores_everything_and_writes_all_rows(env):
    """Scenario: Reset."""
    env.settle()
    env.go_to(+3)
    env.feed(2.0)
    env.press(Qt.Key.Key_Space)
    env.connection.sent.clear()

    env.press(Qt.Key.Key_R)

    assert env.state.offset == 0
    assert env.screen._analysis.scenarios(5) == []
    assert not env.screen._analysis.paused
    assert env.screen._writer._timer.isActive()
    env.write_now()
    assert [cmd for cmd, _ in env.connection.sent] == [EcuCommand[f"IGN_ROW_{n}"] for n in range(1, 17)]
    assert env.connection.sent[2][1] == base_row(2)


def three_eligible_scenarios(env, pulses=(112, 110, 108)):
    """Eligible scenarios at offsets 0, +1, +2 with the given injection pulses; the current offset is +2."""
    env.settle()
    env.feed(21.0, pulse=pulses[0])
    for offset, pulse in enumerate(pulses[1:], start=1):
        env.go_to(offset, pulse=pulse)
        env.feed(21.0, pulse=pulse)
    env.screen._refresh()


def test_confirming_a_delete_discards_the_scenario_without_touching_the_map(env):
    """Scenario: Yes."""
    three_eligible_scenarios(env)
    env.screen._writer._timer.stop()  # the helper only simulated the 1 s delay elapsing
    env.connection.sent.clear()
    pending_before = env.state.get_pending_rows()
    env.focus_columns()
    env.select(1)

    env.delete(True)

    assert [c.offset for c in env.columns()] == [0, 2]
    assert env.state.offset == 2 and not env.screen._analysis.paused
    assert env.state.get_pending_rows() == pending_before == []
    assert not env.screen._writer._timer.isActive()
    env.write_now()
    assert env.connection.sent == []
    env.screen._players["discard"].stop.assert_called_once()
    env.screen._players["discard"].play.assert_called_once()


def test_delete_asks_first_and_every_column_remains(env):
    """Scenario: Ask first."""
    three_eligible_scenarios(env)
    env.focus_columns()
    env.select(1)

    env.delete()

    assert env.confirm is not None and not env.confirm.isHidden()
    assert env.confirm.title_label.text() == "Descartar cenário"
    assert env.confirm.message_label.text() == "Descartar o cenário +1° da marcha 5ª, faixa 2900-3100?"
    assert [c.offset for c in env.columns()] == [0, 1, 2]
    env.screen._players["discard"].play.assert_not_called()
    env.dialog_press(env.confirm, Qt.Key.Key_Escape)


def test_answering_no_discards_nothing_and_plays_no_sound(env):
    """Scenario: No."""
    three_eligible_scenarios(env)
    env.focus_columns()

    env.delete(False)

    assert [c.offset for c in env.columns()] == [0, 1, 2]
    env.screen._players["discard"].play.assert_not_called()


def test_the_scenario_of_the_current_offset_can_be_discarded(env):
    """Scenario: Current scenario."""
    three_eligible_scenarios(env)
    env.focus_columns()
    assert env.selected() == [2] and env.state.offset == 2

    env.delete(True)
    assert [c.offset for c in env.columns()] == [0, 1]
    env.feed(1.0, pulse=108)
    env.screen._refresh()

    assert [c.offset for c in env.columns()] == [0, 1, 2]
    assert env.texts(2, "time") == "00:00"


def test_a_scenario_that_is_not_eligible_can_be_deleted(env):
    """Scenario: Scenario not eligible."""
    env.settle()
    env.feed(21.0)
    env.go_to(+1)
    env.feed(5.0)  # too short to be eligible
    env.screen._refresh()
    env.focus_columns()
    env.select(1)

    env.delete(True)

    assert [c.offset for c in env.columns()] == [0]


def test_the_scenario_may_be_gone_when_the_answer_is_yes(env):
    """Scenario: Scenario gone meanwhile."""
    three_eligible_scenarios(env)
    env.focus_columns()
    env.select(1)
    env.press(Qt.Key.Key_Delete)
    assert env.screen._analysis.discard(5, 0, 1)

    env.dialog_press(env.confirm, Qt.Key.Key_Return)

    assert [s.offset for s in env.screen._analysis.scenarios(5)] == [0, 2]
    env.screen._players["discard"].play.assert_not_called()


def test_delete_with_no_scenario_asks_nothing(env):
    """Scenario: No column."""
    env.focus_columns()

    env.press(Qt.Key.Key_Left)
    env.press(Qt.Key.Key_Right)
    env.press(Qt.Key.Key_Delete)

    assert env.columns() == [] and env.selected() == [] and env.confirm is None
    env.screen._players["discard"].play.assert_not_called()


def test_x_does_nothing(env):
    """Scenario: X does nothing."""
    three_eligible_scenarios(env)
    env.focus_columns()

    env.press(Qt.Key.Key_X)

    assert [c.offset for c in env.columns()] == [0, 1, 2] and env.confirm is None
    env.screen._players["discard"].play.assert_not_called()


@pytest.mark.parametrize("stop", ["gear", "band"])
def test_delete_does_nothing_while_a_field_has_the_focus(env, stop):
    """Scenario: Not on the columns."""
    three_eligible_scenarios(env)
    env.focus_columns()
    env.press(Qt.Key.Key_Up)
    if stop == "gear":
        env.press(Qt.Key.Key_Up)

    env.press(Qt.Key.Key_Delete)

    assert env.confirm is None and [c.offset for c in env.columns()] == [0, 1, 2]


def test_a_held_delete_asks_once(env):
    """Scenario: Held key (Delete)."""
    three_eligible_scenarios(env)
    env.focus_columns()

    env.press(Qt.Key.Key_Delete, auto_repeat=True)
    assert env.confirm is None

    env.press(Qt.Key.Key_Delete)
    first = env.confirm
    env.press(Qt.Key.Key_Delete)
    assert env.confirm is first
    env.dialog_press(first, Qt.Key.Key_Escape)


def test_the_analysis_continues_while_the_confirmation_is_open(env):
    """Requirement: Delete a scenario (the analysis keeps running underneath)."""
    three_eligible_scenarios(env)
    env.focus_columns()
    env.press(Qt.Key.Key_Delete)
    before = env.screen._analysis.scenarios(5)[2].samples

    env.feed(2.0, pulse=108)

    assert env.screen._analysis.scenarios(5)[2].samples == before + 4
    env.dialog_press(env.confirm, Qt.Key.Key_Escape)


def test_keys_do_not_reach_the_screen_while_the_confirmation_is_open(env):
    """Requirement: Delete a scenario (the confirmation captures the keyboard)."""
    three_eligible_scenarios(env)
    env.focus_columns()
    env.press(Qt.Key.Key_Delete)

    env.dialog_press(env.confirm, Qt.Key.Key_BracketLeft)
    env.dialog_press(env.confirm, Qt.Key.Key_Left)

    assert env.state.offset == 2 and env.selected() == [2] and env.confirm is not None
    env.dialog_press(env.confirm, Qt.Key.Key_Escape)


def test_leaving_the_screen_closes_an_open_confirmation(env):
    three_eligible_scenarios(env)
    env.focus_columns()
    env.press(Qt.Key.Key_Delete)
    dialog = env.confirm

    env.screen.on_deactivated()

    assert env.confirm is None and dialog.isHidden()
    assert [c.offset for c in env.columns()] == [0, 1, 2]


def test_escape_returns_to_home(env):
    """Scenario: Back to Home."""
    env.press(Qt.Key.Key_Escape)

    env.close.assert_called_once()


def test_up_and_down_move_the_focus_and_nothing_else(env):
    """Scenario: Navigation keys change nothing else."""
    env.settle()
    env.feed(2.0)
    before = [(s.offset, s.samples) for s in env.screen._analysis.scenarios(5)]

    for key in (Qt.Key.Key_Down, Qt.Key.Key_Down, Qt.Key.Key_Up, Qt.Key.Key_Up):
        env.press(key)

    assert env.state.offset == 0 and not env.screen._analysis.paused
    assert [(s.offset, s.samples) for s in env.screen._analysis.scenarios(5)] == before
    assert not env.screen._writer._timer.isActive() and env.connection.sent == []


def test_other_keys_change_nothing(env):
    for key in (Qt.Key.Key_A, Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Return):
        env.press(key)
    env.dialog_press(env.screen.band_field.dialog, Qt.Key.Key_Escape)

    assert env.state.offset == 0
    assert not env.screen._analysis.paused
    env.close.assert_not_called()
    assert not env.screen._writer._timer.isActive()


# ------------------------------------------------------------------- hidden / refresh

def test_state_is_kept_while_the_screen_is_hidden(env):
    """Scenario: Leave and return."""
    env.settle()
    env.go_to(+2)
    env.feed(3.0)
    before = [(s.offset, s.samples) for s in env.screen._analysis.scenarios(5)]

    env.screen.on_deactivated()
    env.screen.on_activated()

    assert env.state.offset == 2
    assert [(s.offset, s.samples) for s in env.screen._analysis.scenarios(5)] == before


def test_telemetry_is_not_analysed_while_hidden(env):
    """Scenario: Hidden."""
    env.settle()
    env.feed(2.0)
    before = env.screen._analysis.scenarios(5)[0].samples
    env.screen.on_deactivated()

    env.feed(10.0)

    assert env.screen._analysis.scenarios(5)[0].samples == before


def test_refresh_runs_every_100_ms_while_active_and_stops_when_hidden(env):
    """Scenario: Refresh stops when hidden."""
    assert env.screen._refresh_timer.isActive()
    assert env.screen._refresh_timer.interval() == 100

    env.screen.on_deactivated()

    assert not env.screen._refresh_timer.isActive()


# ----------------------------------------------------------------------- ECU data in

def test_axis_and_rows_published_to_the_shared_state_reach_the_model(env):
    assert env.state.is_loaded()
    assert env.state.map_axis == MAP_AXIS
    assert env.state.original[3] == base_row(3)


# ---------------------------------------------------------------------------- write

def test_burst_of_presses_makes_a_single_write_with_the_final_offset(env):
    """Scenario: Burst."""
    for _ in range(3):
        env.press(Qt.Key.Key_BracketLeft)

    assert env.screen._writer._timer.isActive()
    assert env.screen._writer._timer.interval() == 1000
    assert env.connection.sent == []

    env.write_now()

    assert len(env.connection.sent) == AFFECTED
    assert env.connection.sent[0][1] == [v + 3 for v in base_row(0)]


def test_rows_are_written_in_order_with_sixteen_values(env):
    """Scenario: Rows written."""
    env.press(Qt.Key.Key_BracketLeft)
    env.write_now()

    assert [cmd for cmd, _ in env.connection.sent] == [EcuCommand[f"IGN_ROW_{n}"] for n in range(1, 8)]
    assert all(len(values) == 16 for _, values in env.connection.sent)
    cmd, values = env.connection.sent[5]
    assert f"{cmd.cmd};" + ";".join(map(str, values)) == "#I06;" + ";".join(str(v + 1) for v in base_row(5))


def test_rows_above_the_limit_are_never_written(env):
    env.press(Qt.Key.Key_BracketLeft)
    env.press(Qt.Key.Key_BracketLeft)
    env.write_now()

    assert EcuCommand.IGN_ROW_8 not in [cmd for cmd, _ in env.connection.sent]


def test_an_offset_raised_and_lowered_within_the_delay_sends_nothing(env):
    """Scenario: Not written."""
    env.press(Qt.Key.Key_BracketLeft)
    env.press(Qt.Key.Key_BracketRight)
    env.write_now()

    assert env.connection.sent == []
    env.screen._writer._player.play.assert_not_called()


def test_write_on_memory_is_never_sent(env):
    """Scenario: No persistence."""
    env.press(Qt.Key.Key_BracketLeft)
    env.write_now()
    env.press(Qt.Key.Key_R)
    env.write_now()

    assert EcuCommand.WRITE_ON_MEMORY not in [cmd for cmd, _ in env.connection.sent]


def test_the_analysis_starts_settling_when_the_write_runs(env):
    env.settle()
    env.press(Qt.Key.Key_BracketLeft)
    env.feed(3.0)  # still waiting for the write
    assert env.screen._analysis.scenarios(5) == []

    env.write_now()
    env.feed(4.5)
    assert env.screen._analysis.scenarios(5) == []

    env.feed(1.0)
    assert env.screen._analysis.scenarios(5)[0].offset == 1


# ---------------------------------------------------------------------------- sounds

def test_write_sound_plays_once_when_rows_are_queued(env):
    """Scenario: Write sound."""
    env.press(Qt.Key.Key_BracketLeft)
    env.write_now()

    env.screen._writer._player.stop.assert_called_once()
    env.screen._writer._player.play.assert_called_once()


def test_ready_sound_plays_once_when_the_scenario_has_enough_time(env):
    """Scenario: Ready sound."""
    env.settle()
    env.feed(19.0, step=1.0)
    env.screen._players["ready"].play.assert_not_called()

    env.feed(3.0, step=1.0)

    env.screen._players["ready"].play.assert_called_once()


def test_discard_sound_plays_once_when_a_scenario_is_discarded(env):
    """Scenario: Discard sound."""
    three_eligible_scenarios(env)
    env.focus_columns()
    env.select(0)

    env.delete(True)

    env.screen._players["discard"].stop.assert_called_once()
    env.screen._players["discard"].play.assert_called_once()


def test_no_sound_when_the_discard_is_refused(env):
    """Scenario: Nothing discarded."""
    three_eligible_scenarios(env, pulses=(108, 110, 112))
    env.focus_columns()

    env.delete(False)

    env.screen._players["discard"].play.assert_not_called()


def test_pause_and_resume_sounds(env):
    """Scenario: Pause and resume sounds."""
    env.press(Qt.Key.Key_Space)
    env.screen._players["pause"].play.assert_called_once()
    env.screen._players["resume"].play.assert_not_called()

    env.press(Qt.Key.Key_Space)

    env.screen._players["resume"].play.assert_called_once()
    env.screen._players["pause"].play.assert_called_once()


def test_the_write_beep_is_muted_while_the_screen_is_hidden(env):
    """Requirement: Audible cues (only while the screen is active)."""
    env.screen.on_deactivated()
    assert env.screen._writer._audio_output.isMuted()

    env.screen.on_activated()

    assert not env.screen._writer._audio_output.isMuted()


# ------------------------------------------------- several gears (ignition-multi-gear)

def temperatures(clt_raw, iat_raw):
    """Publish a frame with the given raw CLT and IAT (both are the value plus 273)."""
    processor = SignalProcessor()
    received = []
    processor.emitter.connect(received.append)
    processor.process_line(frame_with({19: clt_raw, 20: iat_raw}))
    vehicle_state.update(received[0])


def eligible_in(env, gear, pulse, seconds=21.0):
    env.feed(seconds, gear=gear, pulse=pulse)


def test_the_second_line_shows_coolant_and_intake_temperature(env):
    """Scenario: Coolant and intake temperature."""
    temperatures(360, 314)
    env.screen._refresh()

    cards = env.screen._second_line_cards
    assert (cards[Signal.CLT].big_label.text(), cards[Signal.IAT].big_label.text()) == ("87", "41")


def test_temperatures_never_received_show_dashes(env):
    """Scenario: Temperatures never received."""
    env.screen._refresh()

    assert [c.big_label.text() for c in env.screen._second_line_cards.values()] == ["--", "--"]


def test_the_second_line_shows_the_analysed_rpm_band(env):
    """Scenario: Analysed RPM band."""
    env.screen._refresh()

    assert env.screen.band_field.text() == "2900-3100 ▾"


def test_the_fields_are_preceded_by_their_names(env):
    """Requirement: Top bar (`Marcha` and `Faixa`, each preceded by its name)."""
    names = [label.text() for label in env.screen.findChildren(QLabel)]

    assert "Marcha" in names and "Faixa" in names
    assert env.screen.gear_field.title == "Marcha" and env.screen.band_field.title == "Faixa"


def test_a_band_with_data_is_marked_in_the_field(make_env):
    """Scenario: Band with data."""
    env = make_env(**WIDE)
    env.settle()
    env.feed(2.0, rpm=3050)
    env.screen._refresh()

    assert env.screen.band_field.text() == "3000-3200 • ▾"


def test_the_gear_dialog_marks_the_gears_with_data(two_gears):
    """Scenario: Gear indicator."""
    two_gears.screen._refresh()
    assert two_gears.screen.gear_field.text() == "5ª ▾"

    two_gears.settle()
    two_gears.feed(2.0, gear=4)
    two_gears.choose("gear", "5ª")
    two_gears.screen._refresh()

    assert two_gears.screen.gear_field.text() == "5ª ▾"
    assert two_gears.open_dialog("gear").row_texts() == ["  4ª •", "● 5ª"]


def test_the_shown_gear_with_data_has_the_dot_in_the_field(two_gears):
    """Scenario: Shown gear with data."""
    two_gears.settle()
    two_gears.feed(2.0, gear=5)
    two_gears.feed(2.0, gear=4)
    two_gears.choose("gear", "5ª")

    assert two_gears.screen.gear_field.text() == "5ª • ▾"


def test_a_single_configured_gear_is_still_shown(env):
    """Scenario: Single configured gear."""
    env.screen._refresh()

    assert env.screen.gear_field.text() == "5ª ▾"


# ------------------------------------------------------------ field focus and dialogs

def test_the_gear_field_has_the_focus_initially(env):
    """Scenario: Initial focus."""
    assert env.screen.gear_field.focused and not env.screen.band_field.focused


def test_right_and_left_move_the_focus_between_the_fields(env):
    """Scenario: Move the focus."""
    env.press(Qt.Key.Key_Right)
    assert env.screen.band_field.focused and not env.screen.gear_field.focused

    env.press(Qt.Key.Key_Left)
    assert env.screen.gear_field.focused and not env.screen.band_field.focused


def test_the_focus_does_not_wrap(env):
    """Scenario: No wrap."""
    env.press(Qt.Key.Key_Left)
    assert env.screen.gear_field.focused

    env.press(Qt.Key.Key_Right)
    env.press(Qt.Key.Key_Right)
    assert env.screen.band_field.focused and not env.screen.gear_field.focused


def test_enter_opens_the_dialog_of_the_focused_field(env):
    """Scenario: Enter opens the focused field."""
    env.press(Qt.Key.Key_Return)
    assert env.screen.gear_field.dialog is not None and env.screen.band_field.dialog is None
    env.dialog_press(env.screen.gear_field.dialog, Qt.Key.Key_Escape)

    env.press(Qt.Key.Key_Right)
    env.press(Qt.Key.Key_Return)

    assert env.screen.band_field.dialog is not None and env.screen.gear_field.dialog is None
    dialog = env.screen.band_field.dialog
    assert dialog.title_label.text() == "Faixa" and dialog.description_label.text() == "Faixa de RPM cujos cenários são mostrados"


def test_the_gear_dialog_has_its_title_and_description(env):
    dialog = env.open_dialog("gear")

    assert dialog.title_label.text() == "Marcha"
    assert dialog.description_label.text() == "Marcha cujos cenários são mostrados"


def test_down_moves_the_focus_through_the_fields_to_the_columns(env):
    """Scenario: Move down."""
    env.press(Qt.Key.Key_Down)
    assert env.screen.band_field.focused and not env.screen.gear_field.focused

    env.press(Qt.Key.Key_Down)
    assert env.screen._focus == 2 and not env.screen.band_field.focused and not env.screen.gear_field.focused


def test_up_moves_the_focus_back_up(env):
    """Scenario: Move up."""
    env.focus_columns()

    env.press(Qt.Key.Key_Up)
    assert env.screen.band_field.focused

    env.press(Qt.Key.Key_Up)
    assert env.screen.gear_field.focused


def test_the_vertical_focus_does_not_wrap(env):
    """Scenario: No wrap vertically."""
    env.press(Qt.Key.Key_Up)
    assert env.screen.gear_field.focused

    env.focus_columns()
    env.press(Qt.Key.Key_Down)
    assert env.screen._focus == 2


def test_the_sideways_keys_stop_at_the_fields_and_do_not_wrap(env):
    """Scenario: No wrap sideways."""
    env.press(Qt.Key.Key_Left)
    assert env.screen.gear_field.focused

    env.press(Qt.Key.Key_Down)
    env.press(Qt.Key.Key_Right)
    assert env.screen.band_field.focused  # a field never hands the focus to the columns sideways


def test_neither_field_shows_the_focus_while_the_columns_have_it(env):
    """Scenario: Focus border."""
    env.focus_columns()

    assert "transparent" in env.screen.gear_field.styleSheet() and "transparent" in env.screen.band_field.styleSheet()
    assert not env.screen.gear_field.focused and not env.screen.band_field.focused


def test_enter_on_the_columns_does_nothing(env):
    """Scenario: Enter on the columns."""
    three_eligible_scenarios(env)
    env.focus_columns()

    env.press(Qt.Key.Key_Return)

    assert env.screen.gear_field.dialog is None and env.screen.band_field.dialog is None
    assert env.confirm is None and [c.offset for c in env.columns()] == [0, 1, 2]


def test_enter_opens_the_dialog_of_the_field_reached_with_the_vertical_keys(env):
    """Scenario: Enter opens the focused field (vertical keys)."""
    env.press(Qt.Key.Key_Down)
    env.press(Qt.Key.Key_Return)

    assert env.screen.band_field.dialog is not None and env.screen.gear_field.dialog is None
    env.dialog_press(env.screen.band_field.dialog, Qt.Key.Key_Escape)


# ------------------------------------------------------------------- column selection

def test_entering_the_columns_selects_the_column_of_the_current_offset(env):
    """Scenario: Entering the columns."""
    three_eligible_scenarios(env)
    env.go_to(1)  # the driver is at +1 and the three scenarios are shown
    env.screen._refresh()

    env.focus_columns()

    assert env.selected() == [1]
    assert "#FFFFFF" in env.columns()[1].styleSheet() and "#FFFFFF" not in env.columns()[0].styleSheet()


def test_entering_the_columns_without_the_current_offset_selects_the_first_column(env):
    """Scenario: Current offset not shown."""
    three_eligible_scenarios(env)
    env.go_to(3)
    env.screen._refresh()
    assert [c.offset for c in env.columns()] == [0, 1, 2]

    env.focus_columns()

    assert env.selected() == [0]


def test_left_and_right_move_the_selection(env):
    """Scenario: Move the selection."""
    three_eligible_scenarios(env)
    env.go_to(1)
    env.focus_columns()
    assert env.selected() == [1]

    env.press(Qt.Key.Key_Right)
    assert env.selected() == [2]
    env.press(Qt.Key.Key_Left)
    assert env.selected() == [1]
    env.press(Qt.Key.Key_Left)
    assert env.selected() == [0]


def test_the_selection_does_not_wrap(env):
    """Scenario: No wrap."""
    three_eligible_scenarios(env)
    env.focus_columns()
    env.press(Qt.Key.Key_Right)
    assert env.selected() == [2]

    env.select(0)
    env.press(Qt.Key.Key_Left)

    assert env.selected() == [0]


def test_the_selection_follows_its_scenario_when_a_column_appears(env):
    """Scenario: Selection follows its scenario."""
    three_eligible_scenarios(env)
    env.focus_columns()
    env.select(1)

    env.go_to(-1)
    env.feed(2.0)
    env.screen._refresh()

    assert [c.offset for c in env.columns()] == [-1, 0, 1, 2]
    assert env.selected() == [1]


def test_after_a_discard_the_selection_takes_the_next_column_or_the_last(env):
    """Scenario: Selection after a discard."""
    three_eligible_scenarios(env)
    env.focus_columns()
    env.select(1)
    env.delete(True)
    assert env.selected() == [2]

    env.delete(True)  # +2 was selected, the last one: the selection goes to the new last column
    assert env.selected() == [0]


def test_with_no_column_nothing_is_selected(env):
    """Scenario: No column (selection)."""
    env.focus_columns()

    assert env.columns() == [] and env.selected() == []


def test_the_selection_border_is_only_drawn_while_the_columns_have_the_focus(env):
    """Scenario: Border only with the focus."""
    three_eligible_scenarios(env)
    env.focus_columns()
    assert env.selected() == [2]

    env.press(Qt.Key.Key_Up)

    assert env.selected() == []
    env.press(Qt.Key.Key_Down)
    assert env.selected() == [2]  # the selection was kept


def test_another_gear_drops_the_selection(two_gears):
    """Scenario: Another gear or band (gear)."""
    two_gears.settle()
    eligible_in(two_gears, 5, 112)
    two_gears.go_to(+1, gear=5, pulse=110)
    eligible_in(two_gears, 5, 110)
    two_gears.focus_columns()
    two_gears.select(0)
    assert two_gears.selected() == [0]

    two_gears.choose("gear", "4ª")
    two_gears.choose("gear", "5ª")
    two_gears.focus_columns()

    assert two_gears.selected() == [1]  # the default again: the column of the current offset


def test_another_band_drops_the_selection(make_env):
    """Scenario: Another gear or band (band)."""
    env = make_env(**BANDS)
    two_bands_of_data(env)  # the band 3000-3200 has 0 and +1, the band 3200-3400 has 0; the offset is 0
    env.choose("band", "3000-3200")
    env.focus_columns()
    env.select(1)
    assert env.selected() == [1]

    env.choose("band", "3200-3400")
    env.choose("band", "3000-3200")
    env.focus_columns()

    assert env.selected() == [0]  # the default (the current offset), not the earlier selection


def test_the_selected_column_has_the_selection_border_even_when_it_is_the_best(env):
    """Scenario: Selected and best."""
    three_eligible_scenarios(env)  # +2 has the lowest injection time and is the current offset
    env.focus_columns()

    column = env.columns()[2]
    assert column.is_best and column.is_selected
    assert "#FFFFFF" in column.styleSheet() and "#2ECC71" not in column.styleSheet()
    env.press(Qt.Key.Key_Up)
    assert "#2ECC71" in env.columns()[2].styleSheet()


def test_the_analysis_continues_while_a_dialog_is_open(env):
    """Scenario: Analysis continues."""
    env.settle()
    env.feed(1.0)
    env.open_dialog("band")
    before = env.screen._analysis.scenarios(5)[0].samples

    env.feed(2.0)

    assert env.screen._analysis.scenarios(5)[0].samples == before + 4


def test_opening_and_cancelling_a_dialog_changes_nothing_else(env):
    """Scenario: Field keys change nothing else."""
    env.settle()
    env.go_to(+1)
    env.feed(2.0)
    before = [(s.offset, s.samples) for s in env.screen._analysis.scenarios(5)]
    env.screen._writer._timer.stop()
    env.connection.sent.clear()

    env.press(Qt.Key.Key_Right)
    env.press(Qt.Key.Key_Left)
    dialog = env.open_dialog("gear")
    env.dialog_press(dialog, Qt.Key.Key_Escape)
    dialog = env.open_dialog("band")
    env.dialog_press(dialog, Qt.Key.Key_Escape)

    assert env.state.offset == 1 and not env.screen._analysis.paused
    assert [(s.offset, s.samples) for s in env.screen._analysis.scenarios(5)] == before
    assert not env.screen._writer._timer.isActive() and env.connection.sent == []


@pytest.mark.parametrize("key", [Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Return])
def test_held_field_keys_act_only_once(env, key):
    """Scenario: Held key (field keys)."""
    env.press(key, auto_repeat=True)

    assert env.screen.gear_field.focused and env.screen.gear_field.dialog is None


def test_leaving_the_screen_closes_an_open_dialog(env):
    dialog = env.open_dialog("band")

    env.screen.on_deactivated()

    assert env.screen.band_field.dialog is None and not dialog.isVisible()


# ------------------------------------------------------------------------ shown gear

def test_the_columns_show_only_the_shown_gear(two_gears):
    """Scenario: Only the shown gear."""
    two_gears.settle()
    two_gears.feed(2.0, gear=4)
    two_gears.go_to(+1, gear=4)
    two_gears.feed(2.0, gear=4)
    two_gears.feed(2.0, gear=5)  # offset +1 in gear 5; gear 5 is shown now
    two_gears.screen._refresh()

    assert [c.offset for c in two_gears.columns()] == [1]


def test_a_gear_without_scenarios_shows_the_empty_message(two_gears):
    """Scenario: Empty gear."""
    two_gears.settle()
    two_gears.feed(2.0, gear=4)
    two_gears.choose("gear", "5ª")

    assert two_gears.screen._shown_gear == 5
    assert two_gears.columns() == []
    assert not two_gears.screen.empty_label.isHidden()


def test_the_best_border_belongs_to_the_shown_gear(two_gears):
    """Scenario: Best of the other gear."""
    two_gears.settle()
    eligible_in(two_gears, 4, 120)
    two_gears.go_to(+1, gear=4, pulse=118)
    eligible_in(two_gears, 4, 118)
    two_gears.feed(1.0, gear=5, pulse=108)
    two_gears.screen._refresh()

    assert two_gears.screen._shown_gear == 5
    assert [c.is_best for c in two_gears.columns()] == [False]
    two_gears.choose("gear", "4ª")
    assert [c.is_best for c in two_gears.columns()] == [False, True]


def test_the_initial_shown_gear_is_the_highest_configured_one(two_gears):
    """Scenario: Initial gear."""
    assert two_gears.screen._shown_gear == 5


def test_the_shown_gear_follows_the_engaged_gear(two_gears):
    """Scenario: Follows the engaged gear."""
    two_gears.settle()
    two_gears.feed(1.0, gear=5)

    two_gears.feed(1.0, gear=4)

    assert two_gears.screen._shown_gear == 4


@pytest.mark.parametrize("gear", [3, 0])
def test_a_gear_that_is_not_configured_keeps_the_shown_gear(two_gears, gear):
    """Scenario: Not a configured gear."""
    two_gears.settle()
    two_gears.feed(1.0, gear=4)

    two_gears.feed(1.0, gear=gear)

    assert two_gears.screen._shown_gear == 4


def test_choosing_a_gear_in_the_dialog_changes_the_shown_gear_only(two_gears):
    """Scenario: Manual change."""
    two_gears.settle()
    two_gears.go_to(+1)
    two_gears.feed(2.0, gear=5)
    before = [(s.offset, s.samples) for s in two_gears.screen._analysis.scenarios(5)]
    two_gears.screen._writer._timer.stop()  # the helper only simulated the 1 s delay elapsing
    two_gears.connection.sent.clear()

    two_gears.choose("gear", "4ª")

    assert two_gears.screen._shown_gear == 4
    assert two_gears.screen.gear_field.text() == "4ª ▾"
    assert two_gears.state.offset == 1
    assert [(s.offset, s.samples) for s in two_gears.screen._analysis.scenarios(5)] == before
    assert not two_gears.screen._writer._timer.isActive()
    assert two_gears.connection.sent == []


def test_a_manual_choice_lasts_until_the_engaged_gear_changes(two_gears):
    """Scenario: Manual choice kept."""
    two_gears.settle()
    two_gears.feed(1.0, gear=5)
    two_gears.choose("gear", "4ª")

    two_gears.feed(3.0, gear=5)
    assert two_gears.screen._shown_gear == 4

    two_gears.feed(1.0, gear=4)
    two_gears.feed(1.0, gear=5)
    assert two_gears.screen._shown_gear == 5


def test_the_gear_dialog_lists_every_gear_with_the_cursor_on_the_shown_one(two_gears):
    dialog = two_gears.open_dialog("gear")

    assert dialog.row_texts() == ["  4ª", "● 5ª"] and dialog.cursor == 1


def test_the_end_of_the_gear_list_wraps_inside_the_dialog(two_gears):
    """Scenario: End of the list."""
    dialog = two_gears.open_dialog("gear")
    assert dialog.cursor == 1

    two_gears.dialog_press(dialog, Qt.Key.Key_Down)

    assert dialog.cursor == 0 and two_gears.screen._shown_gear == 5


def test_the_gear_dialog_with_a_single_gear_changes_nothing(env):
    """Scenario: Single gear."""
    dialog = env.open_dialog("gear")
    assert dialog.row_texts() == ["● 5ª"]

    env.dialog_press(dialog, Qt.Key.Key_Return)

    assert env.screen.gear_field.dialog is None and env.screen._shown_gear == 5


def test_cancelling_the_gear_dialog_keeps_the_shown_gear(two_gears):
    """Scenario: Cancel (gear)."""
    dialog = two_gears.open_dialog("gear")
    two_gears.dialog_press(dialog, Qt.Key.Key_Up)

    two_gears.dialog_press(dialog, Qt.Key.Key_Escape)

    assert two_gears.screen._shown_gear == 5 and two_gears.screen.gear_field.dialog is None


def test_sampling_goes_on_in_the_engaged_gear_while_another_is_shown(two_gears):
    """Scenario: Sampling is independent of the display."""
    two_gears.settle()
    two_gears.feed(2.0, gear=4)
    two_gears.feed(1.0, gear=5)
    two_gears.choose("gear", "4ª")
    two_gears.screen._refresh()
    shown_time = two_gears.texts(0, "time")
    samples = two_gears.screen._analysis.scenarios(5)[0].samples

    two_gears.feed(6.0, gear=5)

    assert two_gears.screen._analysis.scenarios(5)[0].samples > samples
    assert two_gears.texts(0, "time") == shown_time


def test_delete_discards_only_in_the_shown_gear(two_gears):
    """Scenario: Only the shown gear and band (gear)."""
    two_gears.settle()
    eligible_in(two_gears, 5, 112)
    two_gears.go_to(+1, gear=5, pulse=110)
    eligible_in(two_gears, 5, 110)
    eligible_in(two_gears, 4, 130)  # gear 4 at +1: shown while engaged
    two_gears.choose("gear", "5ª")
    assert two_gears.screen._shown_gear == 5
    two_gears.focus_columns()
    two_gears.select(1)

    two_gears.delete(True)

    assert [s.offset for s in two_gears.screen._analysis.scenarios(5)] == [0]
    assert [s.offset for s in two_gears.screen._analysis.scenarios(4)] == [1]


def test_reset_clears_the_scenarios_of_every_gear(two_gears):
    """Scenario: Reset."""
    two_gears.settle()
    two_gears.go_to(+3)
    two_gears.feed(2.0, gear=5)
    two_gears.feed(2.0, gear=4)

    two_gears.press(Qt.Key.Key_R)

    assert two_gears.state.offset == 0
    assert two_gears.screen._analysis.gears_with_data() == []
    two_gears.screen._refresh()
    assert two_gears.columns() == []


# ------------------------------------------------------------------- shown RPM band

def test_the_first_band_is_shown_initially(make_env):
    """Scenario: Initial band."""
    env = make_env(**WIDE)

    assert env.screen._shown_band == 0 and env.screen.band_field.text() == "2000-2200 ▾"


def test_the_shown_band_follows_the_rpm(make_env):
    """Scenario: Follows the RPM."""
    env = make_env(**WIDE)
    env.feed(1.0, rpm=3050)
    env.screen._refresh()
    assert env.screen.band_field.text() == "3000-3200 ▾"

    env.feed(1.0, rpm=3250)
    env.screen._refresh()

    assert env.screen._shown_band == 6 and env.screen.band_field.text() == "3200-3400 ▾"


def test_the_shown_band_stays_when_the_rpm_leaves_the_range(make_env):
    """Scenario: RPM outside the range."""
    env = make_env(**WIDE)
    env.feed(1.0, rpm=3050)

    env.feed(1.0, rpm=1200)

    assert env.screen._shown_band == 5


def test_the_band_dialog_lists_every_band(make_env):
    """Scenario: Every band is listed."""
    env = make_env(**WIDE)
    env.settle()
    env.feed(2.0, rpm=3050)
    env.feed(2.0, rpm=4100)

    dialog = env.open_dialog("band")

    items = env.screen.band_field.items()
    assert len(items) == 15 and items[0].label == "2000-2200" and items[-1].label == "4800-5000"
    assert [item.label for item in items if item.marker] == ["3000-3200", "4000-4200"]
    assert dialog.cursor == 10 and dialog.row_texts()[dialog.cursor - 3] == "● 4000-4200 •"


def test_the_band_marks_follow_the_shown_gear(make_env):
    """Requirement: Shown RPM band (`•` on the bands that hold scenarios of the shown gear)."""
    env = make_env(gears=(4, 5), **WIDE)
    env.settle()
    env.feed(2.0, gear=5, rpm=3050)
    env.feed(2.0, gear=4, rpm=4100)

    assert [i.label for i in env.screen.band_field.items() if i.marker] == ["4000-4200"]
    env.choose("gear", "5ª")

    assert [i.label for i in env.screen.band_field.items() if i.marker] == ["3000-3200"]


def test_choosing_a_band_in_the_dialog_changes_the_shown_band_only(make_env):
    """Scenario: Manual choice."""
    env = make_env(**WIDE)
    env.settle()
    env.go_to(+1)
    env.feed(2.0)
    before = [(s.offset, s.samples) for s in env.screen._analysis.scenarios(5, 5)]
    env.screen._writer._timer.stop()
    env.connection.sent.clear()
    env.choose("band", "4000-4200")
    assert env.screen._shown_band == 10

    env.choose("band", "3000-3200")

    assert env.screen._shown_band == 5 and env.screen.band_field.text() == "3000-3200 • ▾"
    assert env.state.offset == 1
    assert [(s.offset, s.samples) for s in env.screen._analysis.scenarios(5, 5)] == before
    assert not env.screen._writer._timer.isActive() and env.connection.sent == []


def test_a_manual_band_choice_lasts_until_the_rpm_moves_to_another_band(make_env):
    """Scenario: Manual choice kept (band)."""
    env = make_env(**WIDE)
    env.feed(1.0, rpm=2100)
    env.choose("band", "3000-3200")

    env.feed(3.0, rpm=2100)
    assert env.screen._shown_band == 5

    env.feed(1.0, rpm=2300)
    assert env.screen._shown_band == 1


def test_cancelling_the_band_dialog_keeps_the_shown_band(make_env):
    """Scenario: Cancel (band)."""
    env = make_env(**WIDE)
    env.feed(1.0, rpm=3050)
    dialog = env.open_dialog("band")
    env.dialog_press(dialog, Qt.Key.Key_Down)

    env.dialog_press(dialog, Qt.Key.Key_Escape)

    assert env.screen._shown_band == 5 and env.screen.band_field.dialog is None


def test_a_single_band_is_listed(env):
    """Scenario: Single band."""
    assert env.open_dialog("band").row_texts() == ["● 2900-3100"]


def test_a_change_of_the_shown_gear_does_not_change_the_shown_band(make_env):
    """Requirement: Shown RPM band (a change of the shown gear leaves the band)."""
    env = make_env(gears=(4, 5), **WIDE)
    env.feed(1.0, rpm=3050)

    env.choose("gear", "4ª")

    assert env.screen._shown_band == 5


def test_sampling_goes_on_in_the_sampled_band_while_another_is_shown(make_env):
    """Scenario: Sampling is independent of the display (band)."""
    env = make_env(**WIDE)
    env.settle()
    env.feed(2.0, rpm=3050)
    env.feed(1.0, rpm=3250)
    env.choose("band", "3000-3200")
    env.screen._refresh()
    shown_time = env.texts(0, "time")
    samples = env.screen._analysis.scenarios(5, 6)[0].samples

    env.feed(6.0, rpm=3250)

    assert env.screen._shown_band == 5
    assert env.screen._analysis.scenarios(5, 6)[0].samples > samples
    assert env.texts(0, "time") == shown_time


def test_a_new_step_shows_the_band_that_holds_the_current_rpm(make_env):
    """Scenario: Range changed."""
    env = make_env(**WIDE)
    env.feed(1.0, rpm=3250)
    assert env.screen._shown_band == 6
    config.ignition_tuning.rpm_min, config.ignition_tuning.rpm_max = 2000, 5000
    config.ignition_tuning.rpm_step = 100

    env.screen.on_setting_changed("ignition_tuning", "rpm_step")

    assert env.screen._shown_band == 12 and env.screen.band_field.text() == "3200-3300 ▾"


def test_a_new_range_without_the_current_rpm_shows_the_first_band(make_env):
    env = make_env(**WIDE)
    env.feed(1.0, rpm=3250)
    config.ignition_tuning.rpm_min, config.ignition_tuning.rpm_max = 3300, 3500
    config.ignition_tuning.rpm_step = 100

    env.screen.on_setting_changed("ignition_tuning", "rpm_max")

    assert env.screen._shown_band == 0 and env.screen.band_field.text() == "3300-3400 ▾"


# ------------------------------------------------------- columns of the shown band

def two_bands_of_data(env):
    """Scenarios 0 and +1 in the band 3000-3200 and 0 in the band 3200-3400 (offset left at 0)."""
    env.settle()
    env.feed(2.0, rpm=3050)
    env.go_to(+1, rpm=3050)
    env.feed(2.0, rpm=3050)
    env.go_to(0, rpm=3250)
    env.feed(2.0, rpm=3250)


def test_the_columns_show_only_the_shown_band(make_env):
    """Scenario: Only the shown band."""
    env = make_env(**BANDS)
    two_bands_of_data(env)

    env.choose("band", "3000-3200")

    assert [c.offset for c in env.columns()] == [0, 1]
    env.choose("band", "3200-3400")
    assert [c.offset for c in env.columns()] == [0]


def test_a_band_without_scenarios_shows_the_empty_message(make_env):
    """Scenario: Empty band."""
    env = make_env(**BANDS)
    env.settle()
    env.feed(2.0, rpm=3050)

    env.choose("band", "3200-3400")

    assert env.columns() == [] and not env.screen.empty_label.isHidden()


def test_the_best_border_belongs_to_the_shown_band(make_env):
    """Scenario: Best of the other band."""
    env = make_env(**BANDS)
    env.settle()
    env.feed(21.0, pulse=112, rpm=3050)
    env.go_to(+1, pulse=110, rpm=3050)
    env.feed(21.0, pulse=110, rpm=3050)
    env.feed(2.0, pulse=110, rpm=3250)  # the other band: one scenario, not eligible

    assert env.screen._shown_band == 1
    env.screen._refresh()
    assert [c.is_best for c in env.columns()] == [False]
    env.choose("band", "3000-3200")
    assert [c.is_best for c in env.columns()] == [False, True]


def test_delete_discards_only_in_the_shown_band(make_env):
    """Scenario: Only the shown gear and band (band)."""
    env = make_env(**BANDS)
    env.settle()
    env.feed(21.0, pulse=112, rpm=3050)
    env.go_to(+1, pulse=110, rpm=3050)
    env.feed(21.0, pulse=110, rpm=3050)
    env.feed(21.0, pulse=130, rpm=3250)
    env.choose("band", "3000-3200")
    env.focus_columns()
    env.select(1)

    env.delete(True)

    analysis = env.screen._analysis
    assert [s.offset for s in analysis.scenarios(5, 0)] == [0]
    assert [s.offset for s in analysis.scenarios(5, 1)] == [1]
    env.screen._players["discard"].play.assert_called_once()


def test_reset_clears_every_gear_and_band(make_env):
    """Scenario: Reset (bands)."""
    env = make_env(gears=(4, 5), **BANDS)
    env.settle()
    env.go_to(+3)
    env.feed(2.0, gear=5, rpm=3050)
    env.feed(2.0, gear=4, rpm=3250)
    env.connection.sent.clear()

    env.press(Qt.Key.Key_R)

    analysis = env.screen._analysis
    assert env.state.offset == 0 and analysis.gears_with_data() == []
    assert analysis.bands_with_data(4) == [] and analysis.bands_with_data(5) == []
    assert env.screen._writer._timer.isActive()


def test_the_ready_sound_is_for_the_sampled_band_not_the_shown_one(make_env):
    """Requirement: Audible cues (ready sound for the gear and band being sampled)."""
    env = make_env(**BANDS)
    env.settle()
    env.feed(10.0, step=1.0, rpm=3250)
    env.choose("band", "3000-3200")
    env.screen._players["ready"].play.assert_not_called()

    env.feed(12.0, step=1.0, rpm=3250)

    assert env.screen._shown_band == 0
    env.screen._players["ready"].play.assert_called_once()


# -------------------------------------------------------------------- results file

def result_files(env):
    return sorted(f for f in os.listdir(env.results_dir) if f.startswith("ignition_results_"))


def result_rows(env, name):
    with open(os.path.join(env.results_dir, name), newline="") as f:
        return list(csv.reader(f, delimiter=";"))[1:]


def test_an_accepted_sample_creates_the_results_file(env):
    env.settle()
    assert result_files(env) == []

    env.feed(1.0)

    assert len(result_files(env)) == 1


def test_leaving_the_screen_writes_the_pending_results(env):
    env.settle()
    env.feed(3.0)  # the first sample wrote the file; the rest is inside the interval

    env.screen.on_deactivated()

    [name] = result_files(env)
    assert result_rows(env, name)[0][5] == "6"


def test_a_reset_closes_the_file_and_the_next_run_opens_another(env):
    env.settle()
    env.feed(3.0)

    env.press(Qt.Key.Key_R)
    env.write_now()
    env.settle()
    env.feed(1.0)

    names = result_files(env)
    assert len(names) == 2
    assert result_rows(env, names[0])[0][5] == "6"


def test_a_discarded_scenario_stays_in_the_file(env):
    """Scenario: Recorded as discarded."""
    three_eligible_scenarios(env)
    env.focus_columns()
    env.select(0)
    env.delete(True)
    env.screen.on_deactivated()

    [name] = result_files(env)
    assert [(row[1], row[17]) for row in result_rows(env, name)] == [("0", "1"), ("1", "0"), ("2", "0")]


def test_an_unusable_results_directory_does_not_stop_the_analysis(env, tmp_path):
    env.screen._results._directory = str(tmp_path / "missing")
    env.settle()

    env.feed(3.0)
    env.screen.on_deactivated()

    assert env.screen._analysis.scenarios(5)[0].samples == 6
    assert result_files(env) == []


# ------------------------------------------------------------------ inclinometer (gyro-inclination)

class FakeGyro:
    """The inclinometer as the screen sees it."""

    def __init__(self, status=GyroStatus.DISABLED, pitch=None):
        self.status = status
        self.pitch = pitch
        self.zero_calls = 0

    def snapshot(self):
        return GyroSnapshot(self.status, self.pitch if self.status is GyroStatus.USABLE else None, None, "")

    def zero(self):
        self.zero_calls += 1
        return self.status not in (GyroStatus.DISABLED, GyroStatus.DISCONNECTED)

    def use(self, pitch):
        self.status, self.pitch = GyroStatus.USABLE, pitch


@pytest.fixture
def tilt_env(qapp, tmp_path):
    """The screen with a configured inclinometer (usable, level) and a settled analysis."""
    connection = RecordingConnection()
    clock = [100.0]
    gyro = FakeGyro(GyroStatus.USABLE, 0.5)
    write_module_original = write_module.get_ecu_connection
    write_module.get_ecu_connection = lambda: connection
    screen = make_screen(clock, tmp_path, [5], gyro=gyro)
    screen._players = {name: Mock() for name in screen._players}
    screen._writer._player = Mock()
    vehicle_state.set_map_breakpoints(MAP_AXIS)
    for row in range(16):
        vehicle_state.set_ignition_row(base_row(row), row)
    screen.on_activated()
    environment = Env(screen, connection, clock, tmp_path)
    environment.gyro = gyro
    yield environment
    screen.on_deactivated()
    write_module.get_ecu_connection = write_module_original


def box(env):
    env.screen._refresh()
    label = env.screen.inclination_label
    return label.text(), label.styleSheet()


@pytest.mark.parametrize("pitch, text, color", [
    (1.37, "Inclinação: +1.4° ↓", "#2ECC71"),       # Scenario: Nose down
    (-2.04, "Inclinação: -2.0° ↑", "#2ECC71"),      # Scenario: Nose up
    (0.02, "Inclinação: 0.0°", "#2ECC71"),          # Scenario: Flat
    (-0.04, "Inclinação: 0.0°", "#2ECC71"),
    (4.5, "Inclinação: +4.5° ↓", "#E74C3C"),        # Scenario: Above the limit
    (-4.5, "Inclinação: -4.5° ↑", "#E74C3C"),
    (3.0, "Inclinação: +3.0° ↓", "#2ECC71"),
])
def test_inclination_box_when_usable(tilt_env, pitch, text, color):
    """Spec: Inclination box (nose down, nose up, flat, above the limit)."""
    tilt_env.gyro.use(pitch)

    shown, style = box(tilt_env)

    assert shown == text
    assert color in style


@pytest.mark.parametrize("status, text, color", [
    (GyroStatus.NOT_ZEROED, "Inclinação: sem zero (G)", "#FF8800"),     # Scenario: Not zeroed
    (GyroStatus.NO_SIGNAL, "Inclinação: sem sinal", "#FF8800"),         # Scenario: No signal
    (GyroStatus.DISCONNECTED, "Inclinação: desconectada", "#FF8800"),   # Scenario: Disconnected
    (GyroStatus.DISABLED, "Inclinação: desligada", "#777777"),          # Scenario: Disabled
])
def test_inclination_box_when_not_usable(tilt_env, status, text, color):
    tilt_env.gyro.status = status

    shown, style = box(tilt_env)

    assert shown == text
    assert color in style


def test_inclination_box_never_reads_calibrating(tilt_env):
    """Scenario: Calibrating. An old firmware's retired `#C;CALIBRANDO;` reply changes nothing in the box."""
    from app.gyro.state import GyroState
    state = GyroState()
    state.set_enabled(True)
    state.opened()
    state.feed("#D;100;1.0;0.0;0.0;0.0;1.0;27.0;")
    before = state.snapshot().status

    state.feed("#C;CALIBRANDO;")
    tilt_env.gyro.status = state.snapshot().status
    shown, _ = box(tilt_env)

    assert state.snapshot().status is before is GyroStatus.NOT_ZEROED
    assert shown == "Inclinação: sem zero (G)"
    assert "calibrando" not in shown


def test_inclination_box_follows_the_configured_limit(tilt_env):
    tilt_env.gyro.use(4.5)
    config.ignition_tuning.max_tilt_deg = 5
    tilt_env.screen.on_setting_changed("ignition_tuning", "max_tilt_deg")

    assert "#2ECC71" in box(tilt_env)[1]


def status(env):
    env.screen._refresh()
    return env.screen.status_label.text()


def test_status_waits_for_the_sensor(tilt_env):
    """Scenario: Waiting for the sensor."""
    tilt_env.gyro.status = GyroStatus.NOT_ZEROED

    assert status(tilt_env) == "AGUARDANDO SENSOR"


def test_the_sensor_has_priority_over_the_band(tilt_env):
    """Scenario: Sensor has priority over the band."""
    tilt_env.gyro.status = GyroStatus.DISCONNECTED
    tilt_env.publish(rpm=3400)

    assert status(tilt_env) == "AGUARDANDO SENSOR"


def test_status_is_tilted_above_the_limit(tilt_env):
    """Scenario: Tilted."""
    tilt_env.gyro.use(4.5)

    assert status(tilt_env) == "INCLINADO"


def test_status_settles_and_then_analyses_after_the_car_is_level(tilt_env):
    """Scenario: Settling after the inclination is level."""
    tilt_env.gyro.use(4.5)
    tilt_env.feed(1.0)
    tilt_env.gyro.use(1.0)
    tilt_env.publish()

    assert status(tilt_env) == "ESTABILIZANDO"
    tilt_env.feed(5.5)
    assert status(tilt_env) == "ANALISANDO"


def test_status_never_shows_the_sensor_states_without_a_configured_sensor(env):
    """Scenario: No sensor configured."""
    env.settle()
    env.feed(1.0)
    env.screen._refresh()

    assert env.screen.status_label.text() == "ANALISANDO"
    assert env.screen.inclination_label.text() == "Inclinação: desligada"


def test_a_tilted_car_is_not_analysed(tilt_env):
    tilt_env.gyro.use(5.0)
    tilt_env.feed(8.0)

    assert tilt_env.screen._analysis.gears_with_data() == []


def test_a_level_car_is_analysed(tilt_env):
    tilt_env.feed(8.0)
    tilt_env.feed(2.0)

    assert tilt_env.screen._analysis.gears_with_data() == [5]


def test_g_zeroes_the_inclinometer_and_changes_nothing_else(tilt_env):
    """Scenario: Zero the inclination."""
    tilt_env.settle()
    tilt_env.feed(1.0)
    offset, paused = tilt_env.state.offset, tilt_env.screen._analysis.paused
    revision = tilt_env.screen._analysis.revision

    tilt_env.press(Qt.Key.Key_G)

    assert tilt_env.gyro.zero_calls == 1
    assert (tilt_env.state.offset, tilt_env.screen._analysis.paused) == (offset, paused)
    assert tilt_env.screen._analysis.revision == revision
    assert tilt_env.connection.sent == []


def test_g_is_ignored_when_held(tilt_env):
    tilt_env.press(Qt.Key.Key_G, auto_repeat=True)

    assert tilt_env.gyro.zero_calls == 0


def test_g_without_a_sensor_sends_nothing_and_changes_nothing(env):
    """Scenario: Zero without a sensor. The default inclinometer is disabled, so it drops the command."""
    env.settle()
    offset = env.state.offset

    env.press(Qt.Key.Key_G)

    assert env.state.offset == offset
    assert env.connection.sent == []
    assert env.screen._gyro.zero() is False


# -- settings changed on the Settings screen

def test_a_new_rpm_band_writes_the_previous_run_with_its_own_band_and_starts_a_new_file(tilt_env):
    """Spec: a change of the RPM band ends the results of the run, written with the old band."""
    tilt_env.feed(8.0)
    tilt_env.feed(2.0)
    assert tilt_env.screen._analysis.gears_with_data() == [5]

    config.ignition_tuning.rpm_max = 3200
    tilt_env.screen.on_setting_changed("ignition_tuning", "rpm_max")

    first = result_files(tilt_env)
    assert len(first) == 1
    assert {row[3] for row in result_rows(tilt_env, first[0])} == {"3100"}
    assert tilt_env.screen._analysis.gears_with_data() == []
    assert tilt_env.screen._analysis.rpm_max == 3200

    tilt_env.feed(1.0, rpm=3150)
    files = result_files(tilt_env)
    assert len(files) == 2
    assert {row[3] for row in result_rows(tilt_env, files[1])} == {"3200"}


def test_a_new_rpm_step_writes_the_previous_run_and_starts_a_new_file(env):
    """Spec: a change of `rpm_step` ends the results of the run like a change of the range."""
    env.settle()
    env.feed(2.0)
    assert env.screen._analysis.gears_with_data() == [5]

    config.ignition_tuning.rpm_step = 100
    env.screen.on_setting_changed("ignition_tuning", "rpm_step")

    first = result_files(env)
    assert len(first) == 1
    assert {(row[2], row[3]) for row in result_rows(env, first[0])} == {("2900", "3100")}
    assert env.screen._analysis.gears_with_data() == [] and env.screen._analysis.rpm_step == 100
    env.feed(1.0)
    files = result_files(env)
    assert len(files) == 2
    assert {(row[2], row[3]) for row in result_rows(env, files[1])} == {("3000", "3100")}


def test_another_ignition_setting_keeps_the_scenarios_and_the_run(tilt_env):
    tilt_env.feed(8.0)
    tilt_env.feed(2.0)
    config.ignition_tuning.settle_seconds = 8

    tilt_env.screen.on_setting_changed("ignition_tuning", "settle_seconds")

    assert len(result_files(tilt_env)) == 1 and tilt_env.screen._results.path is not None
    assert tilt_env.screen._analysis.gears_with_data() == [5]
    assert tilt_env.screen._analysis.settle_seconds == 8


def test_settings_of_other_sections_are_ignored(tilt_env):
    tilt_env.feed(8.0)
    tilt_env.feed(2.0)
    config.ignition_tuning.rpm_max = 3200  # changed behind the screen's back

    tilt_env.screen.on_setting_changed("gyro", "port")

    assert tilt_env.screen._analysis.rpm_max == 3100
    assert tilt_env.screen._analysis.gears_with_data() == [5]


def test_both_top_bar_lines_share_columns_and_the_box_sits_right_of_the_temperatures(tilt_env):
    """Spec: Top bar (second line order and column widths) and Inclination box (position)."""
    screen = tilt_env.screen
    screen.resize(1920, 1080)
    screen.show()
    screen._refresh()
    cards = screen._top_bar_cards
    clt, iat = (screen._second_line_cards[signal] for signal in screen._second_line_cards)
    rpm, pedal = cards[Signal.RPM], cards[Signal.PEDAL]

    assert abs(clt.width() - rpm.width()) <= 2 and abs(iat.width() - pedal.width()) <= 2
    def left(widget):
        return widget.mapTo(screen, widget.rect().topLeft()).x()

    def right(widget):
        return widget.mapTo(screen, widget.rect().topRight()).x()

    def top(widget):
        return widget.mapTo(screen, widget.rect().topLeft()).y()

    box = screen.inclination_label
    assert left(clt) < left(iat) < left(box) < left(screen.gear_field) < left(screen.band_field)
    assert right(iat) <= left(box) and right(box) <= left(screen.gear_field)
    assert top(box) > top(rpm)  # on the second line
    screen.hide()
