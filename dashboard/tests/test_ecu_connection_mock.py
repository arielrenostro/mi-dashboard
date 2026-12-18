"""Spec: openspec/specs/ecu-connection (Mock replay, Connection status) and app-configuration (mock_skip_lines)."""
import os

import pytest

import app.ecu_connection.mock_log as mock_module
from app.ecu_connection.ecu_connection import EcuConnectionStatus
from app.ecu_connection.mock_log import EcuConnectionMock, fixed_maps, parse_map_file
from app.masterinjection.protocol import EcuCommand
from app.state.state import vehicle_state
from tests.conftest import RecordingEmitter

MAP_BREAKPOINTS = [20, 30, 40, 50, 60, 70, 80, 90, 100, 120, 140, 160, 180, 200, 220, 240]
RPM_BREAKPOINTS = [400, 800, 1200, 1600, 2000, 2400, 2800, 3200, 3600, 4000, 4400, 4800, 5200, 5600, 6200, 6800]


@pytest.fixture
def sleeps(monkeypatch):
    """Replace time.sleep in the mock so replays are instant, and record the pauses."""
    calls = []
    monkeypatch.setattr(mock_module.time, "sleep", calls.append)
    return calls


def write_log(path, count, header="Timestamp,Event,Mess 1,RPM"):
    """A replay file: one header line followed by `count` data lines #D01;1 .. #D01;<count>."""
    path.write_text(header + "\n" + "".join(f"#D01;{i}\n" for i in range(1, count + 1)))
    return str(path)


def make_mock(path, skip=None, running=True):
    mock = EcuConnectionMock(path) if skip is None else EcuConnectionMock(path, skip_lines=skip)
    mock.emitter = RecordingEmitter()
    mock.running = running
    return mock


def emitted_numbers(mock):
    return [int(line.split(";")[1]) for line in mock.emitter.lines]


# ------------------------------------------------------------------ start-up data

def test_start_publishes_fixed_breakpoints(tmp_path, sleeps):
    """Requirement: Mock replay (fixed breakpoints)."""
    make_mock(write_log(tmp_path / "log.csv", 0)).run()

    assert vehicle_state.get_map_breakpoints() == MAP_BREAKPOINTS
    assert vehicle_state.get_rpm_breakpoints() == RPM_BREAKPOINTS


def test_start_publishes_the_fixed_ve_map(tmp_path, sleeps):
    """Requirement: Mock replay (fixed VE map)."""
    make_mock(write_log(tmp_path / "log.csv", 0)).run()
    ve_map = vehicle_state.get_ve_map()

    assert ve_map[0][:3] == [561, 588, 630]  # #F01, lowest MAP
    assert ve_map[15][:3] == [855, 898, 909]  # #F16, highest MAP
    assert all(len(row) == 16 for row in ve_map)


def test_start_publishes_a_fixed_ignition_map(tmp_path, sleeps):
    """Requirement: Mock ignition map (16 rows of 16 values, lowest MAP first)."""
    make_mock(write_log(tmp_path / "log.csv", 0)).run()
    ignition_map = vehicle_state.get_ignition_map()

    assert all(len(row) == 16 for row in ignition_map)
    assert all(0 < value <= 50 for row in ignition_map for value in row)
    assert ignition_map[0][0] > ignition_map[15][0]  # less advance at high MAP


# ----------------------------------------------------------------------- replay

def test_header_is_skipped_and_every_data_line_is_emitted_in_order(tmp_path, sleeps):
    mock = make_mock(write_log(tmp_path / "log.csv", 5))

    mock.run()

    assert mock.emitter.lines == [f"#D01;{i}" for i in range(1, 6)]


def test_lines_are_emitted_trimmed(tmp_path, sleeps):
    path = tmp_path / "log.csv"
    path.write_bytes(b"Header\r\n#D01;1;2  \r\n#D01;3;4\t\r\n")
    mock = make_mock(str(path))

    mock.run()

    assert mock.emitter.lines == ["#D01;1;2", "#D01;3;4"]


def test_one_line_is_emitted_every_tenth_of_a_second(tmp_path, sleeps):
    """Scenario: Replay pace."""
    make_mock(write_log(tmp_path / "log.csv", 4)).run()

    assert sleeps == [0.1] * 4


def test_replay_stops_when_the_source_is_stopped(tmp_path, sleeps):
    mock = make_mock(write_log(tmp_path / "log.csv", 10))
    mock.emitter.emit = lambda line, original=mock.emitter.emit: (original(line), setattr(mock, "running", len(mock.emitter.lines) < 2))

    mock.run()

    assert len(mock.emitter.lines) == 2


# ------------------------------------------------------------------- skip lines

def test_nothing_is_skipped_by_default(tmp_path, sleeps):
    """Requirement: Supported settings (default 0)."""
    mock = make_mock(write_log(tmp_path / "log.csv", 6))

    mock.run()

    assert emitted_numbers(mock) == [1, 2, 3, 4, 5, 6]


@pytest.mark.parametrize("skip", [1, 3, 5])
def test_configured_skip_starts_at_the_following_data_line(tmp_path, sleeps, skip):
    """Scenario: Configured skip (skip N -> first emitted is data line N+1)."""
    mock = make_mock(write_log(tmp_path / "log.csv", 8), skip=skip)

    mock.run()

    assert emitted_numbers(mock) == list(range(skip + 1, 9))


def test_skip_applies_to_the_first_pass_only(tmp_path, sleeps):
    """Scenario: Restart after skip."""
    mock = make_mock(write_log(tmp_path / "log.csv", 6), skip=4)

    mock.run()
    first_pass = emitted_numbers(mock)
    mock.emitter.lines.clear()
    mock.run()

    assert first_pass == [5, 6]
    assert emitted_numbers(mock) == [1, 2, 3, 4, 5, 6]


def test_replay_restarts_from_the_first_data_line(tmp_path, sleeps):
    """Scenario: End of file."""
    mock = make_mock(write_log(tmp_path / "log.csv", 3))

    mock.run()
    mock.run()

    assert emitted_numbers(mock) == [1, 2, 3, 1, 2, 3]


def test_skip_larger_than_the_file_consumes_only_the_first_pass(tmp_path, sleeps):
    """Requirement: Mock replay (skip applies to the first pass only, even if it swallows the whole file)."""
    mock = make_mock(write_log(tmp_path / "log.csv", 3), skip=10)

    mock.run()
    assert mock.emitter.lines == []

    mock.run()
    assert emitted_numbers(mock) == [1, 2, 3]


# ----------------------------------------------------------- commands and status

def test_commands_do_not_affect_the_replay(tmp_path, sleeps):
    """Requirement: Mock replay (commands have no effect)."""
    mock = make_mock(write_log(tmp_path / "log.csv", 2))

    mock.send_command(EcuCommand.LAMBDA_LOOP_OPEN)
    mock.send_command(EcuCommand.VE_ROW_3, [1] * 16)
    assert mock.emitter.lines == []

    mock.run()
    assert emitted_numbers(mock) == [1, 2]


@pytest.mark.parametrize(
    "running,status", [(True, EcuConnectionStatus.CONNECTED), (False, EcuConnectionStatus.DISCONNECTED)]
)
def test_status_is_connected_only_while_running(tmp_path, running, status):
    """Requirement: Connection status (mock source)."""
    mock = make_mock(write_log(tmp_path / "log.csv", 0), running=running)

    assert mock.get_connection_status() == status
    assert mock.is_connected() is running


def test_the_mock_source_never_reports_errors(tmp_path, sleeps):
    """Requirement: Connection error reporting (the mock source does not report errors)."""
    mock = make_mock(write_log(tmp_path / "log.csv", 5))
    mock.error_emitter = RecordingEmitter()

    mock.run()
    mock.send_command(EcuCommand.LAMBDA_LOOP_OPEN)

    assert mock.error_emitter.lines == []


# ------------------------------------------------------------ parameter block X02

X02_INITIAL = "#X02;600;400;6;0;117;8000;6100;6300;5;2000;1750;0;1960;2;100;2"


def test_x02_request_is_answered_with_the_initial_block(tmp_path):
    """Scenario: Request (Mock parameter block)."""
    mock = make_mock(write_log(tmp_path / "log.csv", 0))

    mock.send_command(EcuCommand.PARAMETERS_X02)

    assert mock.emitter.lines == [X02_INITIAL]


def test_x02_write_then_request_returns_the_written_values(tmp_path):
    """Scenario: Write then request."""
    mock = make_mock(write_log(tmp_path / "log.csv", 0))
    written = list(range(10, 26))

    mock.send_command(EcuCommand.PARAMETERS_X02, written)
    mock.send_command(EcuCommand.PARAMETERS_X02)

    assert mock.emitter.lines == ["#X02;" + ";".join(map(str, written))]


def test_x02_write_is_silent(tmp_path):
    """Scenario: Write is silent."""
    mock = make_mock(write_log(tmp_path / "log.csv", 0))

    mock.send_command(EcuCommand.PARAMETERS_X02, [1] * 16)

    assert mock.emitter.lines == []


def test_x02_write_with_the_wrong_argument_count_is_ignored(tmp_path):
    """Scenario: Wrong argument count."""
    mock = make_mock(write_log(tmp_path / "log.csv", 0))

    mock.send_command(EcuCommand.PARAMETERS_X02, [1] * 5)
    mock.send_command(EcuCommand.PARAMETERS_X02)

    assert mock.emitter.lines == [X02_INITIAL]


def test_x02_commands_do_not_affect_the_replay(tmp_path, sleeps):
    """Requirement: Mock parameter block (does not affect the replay)."""
    mock = make_mock(write_log(tmp_path / "log.csv", 3))

    mock.send_command(EcuCommand.PARAMETERS_X02, [1] * 16)
    mock.run()

    assert emitted_numbers(mock) == [1, 2, 3]


# ------------------------------------------------------------------- map file
# Spec: openspec/specs/ecu-connection (Mock map file source / content / fallback) and the
# modified Mock replay, Mock ignition map and Mock parameter block requirements.

SAMPLE_MAP = os.path.join(os.path.dirname(__file__), "data", "mock_map.csv")
VALUES = ";".join(str(i) for i in range(1, 17))


def write_map(path, text):
    path.write_text(text)
    return str(path)


def make_mock_with_map(tmp_path, map_file, **kwargs):
    mock = EcuConnectionMock(write_log(tmp_path / "log.csv", 0), map_file=map_file, **kwargs)
    mock.emitter = RecordingEmitter()
    mock.running = True
    return mock


def test_map_file_ve_rows_are_published_by_number(tmp_path, sleeps):
    """Scenario: Map file configured; Mock map file content / Rows by number."""
    make_mock_with_map(tmp_path, SAMPLE_MAP).run()
    ve_map = vehicle_state.get_ve_map()

    assert ve_map[0][:3] == [450, 473, 501]  # #F01 of the file, not the fixed 561
    assert ve_map[15][:3] == [743, 773, 796]  # #F16 of the file


def test_map_file_ignition_rows_are_published_by_number(tmp_path, sleeps):
    """Scenario: Rows by number (#I03 is row index 2)."""
    make_mock_with_map(tmp_path, write_map(tmp_path / "m.csv", f"#I03;{VALUES}\n")).run()
    ignition_map = vehicle_state.get_ignition_map()

    assert ignition_map[2] == list(range(1, 17))
    assert ignition_map[0] == fixed_maps()["ignition"][0]  # the other rows stay fixed


def test_map_file_breakpoints_are_published_and_answered(tmp_path, sleeps):
    """Scenario: Breakpoints and block (#I20 RPM, #I21 MAP), also in the answers to the commands."""
    rpm = list(range(100, 1700, 100))
    map_ = list(range(10, 170, 10))
    path = write_map(tmp_path / "m.csv", f"#I20;{';'.join(map(str, rpm))}\n#I21;{';'.join(map(str, map_))}\n")
    mock = make_mock_with_map(tmp_path, path)
    mock.run()
    mock.send_command(EcuCommand.RPM_BREAKPOINTS)
    mock.send_command(EcuCommand.MAP_BREAKPOINTS)

    assert vehicle_state.get_rpm_breakpoints() == rpm
    assert vehicle_state.get_map_breakpoints() == map_
    assert mock.emitter.lines[-2:] == [f"#I20;{';'.join(map(str, rpm))}", f"#I21;{';'.join(map(str, map_))}"]


def test_map_file_x02_block_answers_the_request(tmp_path):
    """Scenario: Breakpoints and block; Mock parameter block with a map file."""
    mock = make_mock_with_map(tmp_path, SAMPLE_MAP)
    mock.send_command(EcuCommand.PARAMETERS_X02)

    assert mock.emitter.lines == ["#X02;940;670;6;0;117;8000;6100;6300;5;2000;1750;0;1960;2;100;2"]


def test_map_file_x02_write_then_request_still_works(tmp_path):
    """Mock parameter block: a write replaces the block loaded from the file."""
    mock = make_mock_with_map(tmp_path, SAMPLE_MAP)
    mock.send_command(EcuCommand.PARAMETERS_X02, list(range(16)))
    mock.send_command(EcuCommand.PARAMETERS_X02)

    assert mock.emitter.lines == ["#X02;" + ";".join(str(v) for v in range(16))]


def test_other_lines_of_the_map_file_change_nothing(tmp_path, sleeps):
    """Scenario: Other lines ignored (#A, #T, #X01, blank lines)."""
    text = f"\n#A05;{VALUES}\n#T01;{VALUES}\n#X01;{VALUES}\n#F30;{VALUES}\n#I40;{VALUES}\n\n"
    make_mock_with_map(tmp_path, write_map(tmp_path / "m.csv", text)).run()

    fixed = fixed_maps()
    assert vehicle_state.get_ve_map() == fixed["ve"]
    assert vehicle_state.get_ignition_map() == fixed["ignition"]
    assert vehicle_state.get_rpm_breakpoints() == fixed["rpm_breakpoints"]


def test_empty_setting_keeps_the_fixed_maps(tmp_path, sleeps):
    """Scenario: Setting empty."""
    mock = make_mock_with_map(tmp_path, "")
    mock.run()
    mock.send_command(EcuCommand.PARAMETERS_X02)
    fixed = fixed_maps()

    assert vehicle_state.get_ve_map() == fixed["ve"]
    assert vehicle_state.get_ignition_map() == fixed["ignition"]
    assert vehicle_state.get_map_breakpoints() == fixed["map_breakpoints"]
    assert mock.emitter.lines == ["#X02;" + ";".join(str(v) for v in fixed["x02"])]


def test_missing_map_file_falls_back_and_the_replay_still_runs(tmp_path, sleeps):
    """Scenario: File missing (no error reported, the replay runs)."""
    mock = EcuConnectionMock(write_log(tmp_path / "log.csv", 2), map_file=str(tmp_path / "nope.csv"))
    mock.emitter = RecordingEmitter()
    mock.running = True
    mock.run()

    assert vehicle_state.get_ve_map() == fixed_maps()["ve"]
    assert emitted_numbers(mock) == [1, 2]
    assert mock.error_emitter is None


def test_map_file_that_is_not_text_falls_back(tmp_path, sleeps):
    """Scenario: File missing (an unreadable file counts the same)."""
    path = tmp_path / "m.csv"
    path.write_bytes(b"\xff\xfe\x00\x80")
    make_mock_with_map(tmp_path, str(path)).run()

    assert vehicle_state.get_ve_map() == fixed_maps()["ve"]


def test_partial_map_file_keeps_the_other_pieces_fixed(tmp_path, sleeps):
    """Scenario: Partial file (only #F rows)."""
    text = "".join(f"#F{n:02d};{VALUES}\n" for n in range(1, 17))
    make_mock_with_map(tmp_path, write_map(tmp_path / "m.csv", text)).run()
    fixed = fixed_maps()

    assert vehicle_state.get_ve_map() == [list(range(1, 17))] * 16
    assert vehicle_state.get_ignition_map() == fixed["ignition"]
    assert vehicle_state.get_rpm_breakpoints() == fixed["rpm_breakpoints"]
    assert vehicle_state.get_map_breakpoints() == fixed["map_breakpoints"]


@pytest.mark.parametrize("bad", [";".join(str(i) for i in range(1, 16)), VALUES.replace("3", "abc", 1), VALUES + ";17"])
def test_malformed_row_keeps_its_fixed_values(tmp_path, sleeps, bad):
    """Scenario: Malformed row (15 values, a non-integer, 17 values)."""
    text = f"#F05;{bad}\n#F06;{VALUES}\n"
    make_mock_with_map(tmp_path, write_map(tmp_path / "m.csv", text)).run()
    ve_map = vehicle_state.get_ve_map()

    assert ve_map[4] == fixed_maps()["ve"][4]
    assert ve_map[5] == list(range(1, 17))


def test_last_valid_line_of_a_repeated_code_wins(tmp_path, sleeps):
    """Scenario: Repeated code."""
    other = ";".join(str(i) for i in range(101, 117))
    text = f"#F01;{VALUES}\n#F01;{other}\n"
    make_mock_with_map(tmp_path, write_map(tmp_path / "m.csv", text)).run()

    assert vehicle_state.get_ve_map()[0] == list(range(101, 117))


def test_a_malformed_repeat_does_not_replace_a_valid_line():
    """Fallback: only valid lines count, so a bad repeat leaves the earlier valid one."""
    found = parse_map_file(f"#F01;{VALUES}\n#F01;1;2;3\n")

    assert found["ve"] == {0: list(range(1, 17))}


def test_parser_ignores_codes_out_of_range_and_carriage_returns():
    """Content: only #F01..#F16 and #I01..#I16 are rows; Windows line endings are accepted."""
    text = f"#F00;{VALUES}\r\n#F17;{VALUES}\r\n#I16;{VALUES}\r\n"
    found = parse_map_file(text)

    assert found["ve"] == {}
    assert found["ignition"] == {15: list(range(1, 17))}


def test_the_sample_map_file_is_fully_recognised():
    """The versioned tests/data/mock_map.csv gives 16 VE rows, 16 ignition rows, both breakpoints and the block."""
    with open(SAMPLE_MAP) as f:
        found = parse_map_file(f.read())

    assert sorted(found["ve"]) == list(range(16))
    assert sorted(found["ignition"]) == list(range(16))
    assert len(found["rpm_breakpoints"]) == len(found["map_breakpoints"]) == len(found["x02"]) == 16
