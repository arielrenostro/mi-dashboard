import logging
import re
import time
from typing import Any, List

from app.ecu_connection import EcuConnection
from app.ecu_connection.ecu_connection import EcuConnectionStatus
from app.masterinjection.protocol import EcuCommand
from app.state.state import vehicle_state

logger = logging.getLogger(__name__)


# #X02 line of the negative-phase map (phase value 0 at position 11).
_MOCK_X02 = [600, 400, 6, 0, 117, 8000, 6100, 6300, 5, 2000, 1750, 0, 1960, 2, 100, 2]


def _mock_ignition_row(row: int) -> list:
    """Fixed ignition row for development: less advance as MAP (row) rises, a bit more as RPM (column) rises."""
    return [max(5, 34 - 2 * row + col // 2) for col in range(16)]


_MAP_BREAKPOINTS = [20, 30, 40, 50, 60, 70, 80, 90, 100, 120, 140, 160, 180, 200, 220, 240]
_RPM_BREAKPOINTS = [400, 800, 1200, 1600, 2000, 2400, 2800, 3200, 3600, 4000, 4400, 4800, 5200, 5600, 6200, 6800]

# The fixed VE map (rows #F01..#F16, lowest MAP first).
_MOCK_VE = [
    [561, 588, 630, 636, 615, 632, 597, 588, 621, 667, 697, 701, 694, 666, 640, 615],
    [568, 587, 635, 626, 635, 672, 631, 612, 631, 679, 710, 714, 707, 678, 651, 625],
    [561, 569, 623, 622, 618, 669, 650, 636, 653, 681, 701, 708, 701, 673, 647, 622],
    [566, 594, 651, 647, 656, 703, 678, 668, 681, 730, 747, 753, 746, 718, 690, 663],
    [633, 665, 690, 692, 685, 727, 702, 695, 714, 753, 764, 771, 763, 733, 705, 678],
    [695, 730, 737, 726, 713, 736, 738, 733, 739, 773, 787, 795, 787, 756, 726, 698],
    [710, 745, 753, 747, 745, 768, 761, 757, 758, 790, 813, 821, 810, 777, 747, 720],
    [733, 770, 778, 768, 785, 800, 789, 789, 790, 814, 838, 846, 838, 806, 775, 745],
    [748, 785, 795, 782, 805, 820, 813, 812, 811, 839, 873, 881, 872, 838, 806, 775],
    [774, 813, 822, 810, 826, 846, 845, 860, 870, 888, 924, 915, 906, 870, 836, 804],
    [792, 832, 842, 829, 847, 865, 868, 896, 909, 928, 958, 948, 939, 903, 868, 835],
    [810, 851, 861, 848, 868, 886, 889, 916, 926, 945, 973, 972, 962, 924, 888, 854],
    [822, 863, 873, 861, 881, 896, 907, 934, 945, 964, 992, 990, 980, 942, 906, 871],
    [832, 874, 884, 874, 893, 906, 916, 943, 954, 974, 1002, 1000, 990, 951, 915, 879],
    [843, 885, 898, 885, 906, 916, 925, 952, 964, 984, 1012, 1010, 1000, 961, 924, 888],
    [855, 898, 909, 896, 918, 926, 934, 962, 974, 994, 1022, 1020, 1010, 971, 933, 897],
]

_MAP_FILE_LENGTH = 16
_MAP_FILE_ROW = re.compile(r'^#([FI])(\d{2})$')


def fixed_maps() -> dict:
    """The maps the mock publishes when there is no map file (or a piece of it is missing)."""
    return {
        've': [list(row) for row in _MOCK_VE],
        'ignition': [_mock_ignition_row(row) for row in range(16)],
        'rpm_breakpoints': list(_RPM_BREAKPOINTS),
        'map_breakpoints': list(_MAP_BREAKPOINTS),
        'x02': list(_MOCK_X02),
    }


def parse_map_file(text: str) -> dict:
    """
    Pieces of the maps found in the text of a map file (response lines of the ECU, `#CODE;v1;...;v16`).
    Only valid pieces are returned, under the keys of `fixed_maps()`: `ve` and `ignition` map a row index
    (0 to 15) to its 16 values. A line counts only with exactly 16 integers; blank lines, other codes and
    malformed lines are ignored, and when a code repeats the last valid line wins.
    """
    found = {'ve': {}, 'ignition': {}}
    for line in text.splitlines():
        parts = line.strip().split(';')
        if len(parts) != _MAP_FILE_LENGTH + 1:
            continue
        try:
            values = [int(v) for v in parts[1:]]
        except ValueError:
            continue
        code = parts[0]
        if code == '#I20':
            found['rpm_breakpoints'] = values
        elif code == '#I21':
            found['map_breakpoints'] = values
        elif code == '#X02':
            found['x02'] = values
        else:
            match = _MAP_FILE_ROW.match(code)
            row = int(match.group(2)) if match else 0
            if match and 1 <= row <= 16:
                found['ve' if match.group(1) == 'F' else 'ignition'][row - 1] = values
    return found


def _load_maps(map_file: str) -> dict:
    """The fixed maps with every valid piece of the map file laid over them (all fixed when there is none)."""
    maps = fixed_maps()
    if not map_file:
        return maps
    try:
        with open(map_file, 'r', encoding='utf-8') as f:
            found = parse_map_file(f.read())
    except (OSError, UnicodeDecodeError) as e:
        logger.warning(f"Mock map file {map_file} not used: {e}")
        return maps
    for kind in ('ve', 'ignition'):
        for row, values in found[kind].items():
            maps[kind][row] = values
    for key in ('rpm_breakpoints', 'map_breakpoints', 'x02'):
        if key in found:
            maps[key] = found[key]
    return maps


class EcuConnectionMock(EcuConnection):

    def __init__(self, mock_file, skip_lines: int = 0, map_file: str = ''):
        super().__init__()
        self.mock_file = mock_file
        # Data lines to skip on the first pass only; later passes replay the whole file.
        self._pending_skip_lines = skip_lines
        self._maps = _load_maps(map_file)
        self._x02 = list(self._maps['x02'])

    def send_command(self, cmd: EcuCommand, args: List[Any] | None = None) -> None:
        logger.info(f"Sending command: {cmd} {args}")

        # TODO: move ecu connection handshake out of EcuConnectionSerial
        if cmd == EcuCommand.MAP_BREAKPOINTS:
            self.emitter.emit(f'#I21;{";".join(str(v) for v in self._maps["map_breakpoints"])}')
        elif cmd == EcuCommand.RPM_BREAKPOINTS:
            self.emitter.emit(f'#I20;{";".join(str(v) for v in self._maps["rpm_breakpoints"])}')
        elif cmd == EcuCommand.PARAMETERS_X02:
            if not args:
                self.emitter.emit(f'{cmd.cmd};{";".join(str(v) for v in self._x02)}')
            elif len(args) == 16:
                self._x02 = [int(v) for v in args]

    def run(self):
        last_timestamp = None
        skip_lines, self._pending_skip_lines = self._pending_skip_lines, 0
        line_number = 0

        map_breakpoint = self._maps['map_breakpoints']
        rpm_breakpoint = self._maps['rpm_breakpoints']
        vehicle_state.set_map_breakpoints(list(map_breakpoint))
        vehicle_state.set_rpm_breakpoints(list(rpm_breakpoint))
        logger.info(f"Breakpoints RPM: {rpm_breakpoint}")
        logger.info(f"Breakpoints MAP: {map_breakpoint}")

        for ve_idx, ve_line in enumerate(self._maps['ve']):
            vehicle_state.set_ve_map(list(ve_line), ve_idx)

        ve_map = vehicle_state.get_ve_map()
        for i, ve_line in reversed(list(enumerate(ve_map))):
            logger.info(f"Fuel Map: {i} {ve_line}")

        for ign_idx, ign_line in enumerate(self._maps['ignition']):
            vehicle_state.set_ignition_row(list(ign_line), ign_idx)

        with open(self.mock_file, 'r') as f:
            log_origin = "master"
            line = f.readline().replace(',', ';').strip()

            if line.count(';') == 33:
                log_origin = "this"

            for line in f:
                line_number += 1
                if not self.running:
                    break
                if line_number <= skip_lines:
                    continue
                parts = line.split(';')

                logger.debug(f'Emitting mock line: {line}')
                self.emitter.emit(line.strip())

                if log_origin == "this" and last_timestamp is not None:
                    try:
                        timestamp = int(parts[0])
                        time.sleep(timestamp - last_timestamp)
                        last_timestamp = timestamp
                        continue
                    except:
                        pass

                time.sleep(0.1)
                last_timestamp = time.time()

    def is_connected(self) -> bool:
        return self.running

    def get_connection_status(self) -> EcuConnectionStatus:
        return EcuConnectionStatus.CONNECTED if self.running else EcuConnectionStatus.DISCONNECTED