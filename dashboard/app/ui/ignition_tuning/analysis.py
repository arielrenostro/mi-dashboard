import enum
import math
from dataclasses import dataclass, field
from typing import Dict, List, NamedTuple, Optional, Tuple

from app.config import config
from app.masterinjection.signal import Signal

# Two consecutive samples further apart than this are not part of the same continuous run.
GAP_LIMIT_SECONDS = 1.0

# Signals every sample must carry.
_REQUIRED = (
    Signal.RPM, Signal.GEAR, Signal.LAMBDA_LOOP, Signal.INJ_PULSE, Signal.MAP,
    Signal.PEDAL, Signal.LAMBDA, Signal.IGN, Signal.KNOCK,
)

# Sensors compared between scenarios; lower is better for all of them.
COMPARED = (Signal.INJ_PULSE, Signal.MAP, Signal.PEDAL)


def rpm_bands(rpm_min: int, rpm_max: int, rpm_step: int) -> List[Tuple[int, int]]:
    """
    The RPM bands of the analysed range, as ascending `(lower, upper)` bounds: bins of `rpm_step` RPM from
    `rpm_min`, none going above `rpm_max` (so the last one is shorter when the range is not a multiple of the
    step), and at least one.
    """
    count = max(1, math.ceil((rpm_max - rpm_min) / rpm_step))
    return [(rpm_min + k * rpm_step, min(rpm_min + (k + 1) * rpm_step, rpm_max)) for k in range(count)]


def band_index(bands: List[Tuple[int, int]], rpm: float) -> Optional[int]:
    """
    The index of the band that holds `rpm`, or None. A band holds its lower bound up to, but not including,
    its upper bound; the last band also holds the upper bound of the range.
    """
    if not bands or rpm < bands[0][0] or rpm > bands[-1][1]:
        return None
    for index, (_, upper) in enumerate(bands):
        if rpm < upper:
            return index
    return len(bands) - 1


class Tilt(NamedTuple):
    """The inclinometer as the analysis sees it: required when a port is configured, `pitch` only while usable."""
    required: bool = False
    pitch: Optional[float] = None


NO_TILT = Tilt()


class AnalysisStatus(enum.Enum):
    PAUSED = "PAUSADO"
    WAITING_ECU = "AGUARDANDO ECU"
    WAITING_SENSOR = "AGUARDANDO SENSOR"
    TILTED = "INCLINADO"
    SETTLING = "ESTABILIZANDO"
    OUT_OF_RANGE = "FORA DA FAIXA"
    ANALYSING = "ANALISANDO"


@dataclass
class ScenarioStats:
    offset: int
    gear: int
    time_s: float
    samples: int
    inj_pulse: float
    map: float
    pedal: float
    lambda_: float
    ign: float
    knock: int
    eligible: bool = False
    # Percentage difference to the best value of each compared sensor; None when not eligible or undefined.
    diff: Dict[Signal, Optional[float]] = field(default_factory=dict)
    is_best: bool = False
    discarded: bool = False
    # The RPM band the scenario belongs to: its index in the analysis' bands and its bounds in RPM.
    band: int = 0
    rpm_min: int = 0
    rpm_max: int = 0


class _Accumulator:
    def __init__(self):
        self.time_s = 0.0
        self.samples = 0
        self.sums = {Signal.INJ_PULSE: 0.0, Signal.MAP: 0.0, Signal.PEDAL: 0.0, Signal.LAMBDA: 0.0, Signal.IGN: 0.0}
        self.knock = 0


class IgnitionAnalysis:
    """
    Filters telemetry and accumulates it per gear, RPM band and ignition offset. The offset is global; scenarios
    are only ever compared inside one gear and one band. No Qt, no clock: the caller passes a monotonic timestamp (seconds)
    with every telemetry set and every event.
    """

    def __init__(self, rpm_min: Optional[int] = None, rpm_max: Optional[int] = None,
                 rpm_step: Optional[int] = None, gears: Optional[List[int]] = None, settle_seconds: Optional[float] = None,
                 min_scenario_seconds: Optional[float] = None, max_tilt_deg: Optional[float] = None):
        cfg = config.ignition_tuning
        self.rpm_min = cfg.rpm_min if rpm_min is None else rpm_min
        self.rpm_max = cfg.rpm_max if rpm_max is None else rpm_max
        self.rpm_step = cfg.rpm_step if rpm_step is None else rpm_step
        self.gears = list(cfg.gears if gears is None else gears)
        self.settle_seconds = cfg.settle_seconds if settle_seconds is None else settle_seconds
        self.min_scenario_seconds = cfg.min_scenario_seconds if min_scenario_seconds is None else min_scenario_seconds
        self.max_tilt_deg = cfg.max_tilt_deg if max_tilt_deg is None else max_tilt_deg
        self.paused = False
        self._scenarios: Dict[Tuple[int, int, int], _Accumulator] = {}  # (gear, band, offset) -> accumulator
        self._discarded: List[ScenarioStats] = []
        # Increases with every accepted sample, discard and reset, so a consumer can tell "changed".
        self.revision = 0
        self._awaiting_write = False
        self._settle_until: Optional[float] = None
        self._loop_closed = False
        self._tilt_ok = False  # the inclination condition held at the previous set (false while it is not required)
        self._prev: Optional[tuple] = None  # (time, knock, offset, gear, band) of the previous sample of the run
        self._bands_key: Optional[tuple] = None
        self._bands: List[Tuple[int, int]] = []

    @property
    def bands(self) -> List[Tuple[int, int]]:
        """The RPM bands of the analysed range as `(lower, upper)` bounds, ascending (see `rpm_bands`)."""
        key = (self.rpm_min, self.rpm_max, self.rpm_step)
        if key != self._bands_key:
            self._bands, self._bands_key = rpm_bands(*key), key
        return list(self._bands)

    def band_of(self, rpm: float) -> Optional[int]:
        """The index of the band that holds `rpm`, None outside every band."""
        return band_index(self.bands, rpm)

    # ── Events ───────────────────────────────────────────────────────────────

    def offset_changed(self, now: float):
        """The offset changed: discard sets until the write happened and the setting settled."""
        self._awaiting_write = True
        self._prev = None

    def write_finished(self, now: float):
        """The debounced write ran (even if there was nothing to send): start settling."""
        self._awaiting_write = False
        self._settle_until = now + self.settle_seconds
        self._prev = None

    def pause(self):
        self.paused = True
        self._prev = None

    def resume(self, now: float):
        if self.paused:
            self.paused = False
            self._settle_until = now + self.settle_seconds
            self._prev = None

    def reset(self):
        """Forget every scenario of every gear and band (discarded ones included) and start from a clean, running analysis."""
        self._scenarios.clear()
        self._discarded.clear()
        self.revision += 1
        self.paused = False
        self._awaiting_write = False
        self._settle_until = None
        self._prev = None

    def discard(self, gear: int, band: int, offset: int) -> bool:
        """
        Drop the active scenario of `gear`, RPM `band` and `offset`, eligible or not, current or not. Other
        scenarios are untouched. The dropped scenario is kept, flagged, among `discarded()`; sampling at that
        key again starts a new scenario from zero. Returns whether a scenario was dropped (False when there
        is no such active scenario).
        """
        acc = self._scenarios.pop((gear, band, offset), None)
        if acc is None:
            return False
        self._discarded.append(self._stats(gear, band, offset, acc, discarded=True))
        if self._prev is not None and self._prev[2:] == (offset, gear, band):
            self._prev = None
        self.revision += 1
        return True

    def band_differs_from_config(self) -> bool:
        """Whether the configured RPM range or step is no longer the one the scenarios were analysed with."""
        cfg = config.ignition_tuning
        return (cfg.rpm_min, cfg.rpm_max, cfg.rpm_step) != (self.rpm_min, self.rpm_max, self.rpm_step)

    def reload_settings(self) -> bool:
        """
        Take the RPM range and step, the settle time, the minimum scenario time and the tilt limit from the
        configuration. A new range or step discards the scenarios of every gear and band (scenarios of
        different bands are not comparable); nothing else changes: the pause, the offset and the ECU are left
        alone. Returns whether the bands changed.
        """
        band_changed = self.band_differs_from_config()
        cfg = config.ignition_tuning
        self.rpm_min, self.rpm_max, self.rpm_step = cfg.rpm_min, cfg.rpm_max, cfg.rpm_step
        self.settle_seconds = cfg.settle_seconds
        self.min_scenario_seconds = cfg.min_scenario_seconds
        self.max_tilt_deg = cfg.max_tilt_deg
        if band_changed:
            self._scenarios.clear()
            self._discarded.clear()
            self.revision += 1
            self._prev = None
        return band_changed

    # ── Telemetry ────────────────────────────────────────────────────────────

    def process(self, signals: dict, now: float, offset: int, map_loaded: bool, tilt: Tilt = NO_TILT) -> bool:
        """
        Feed one telemetry set. Returns True when the scenario of `offset` just reached the minimum
        analysed time (the "ready" notification).
        """
        self._track_lambda_loop(signals, now)
        self._track_tilt(tilt, now)

        if (self.paused or not map_loaded or self._is_settling(now) or not self._tilt_condition(tilt)
                or not self._conditions_met(signals)):
            self._prev = None
            return False

        gear = int(signals[Signal.GEAR].value)
        band = self.band_of(signals[Signal.RPM].value)
        acc = self._scenarios.setdefault((gear, band, offset), _Accumulator())
        before = acc.time_s
        knock = int(signals[Signal.KNOCK].value)

        if self._prev is not None:
            prev_time, prev_knock, prev_offset, prev_gear, prev_band = self._prev
            dt = now - prev_time
            if (prev_offset, prev_gear, prev_band) == (offset, gear, band) and 0 < dt <= GAP_LIMIT_SECONDS:
                acc.time_s += dt
                acc.knock += max(0, knock - prev_knock)

        acc.samples += 1
        for signal in acc.sums:
            acc.sums[signal] += signals[signal].value
        self._prev = (now, knock, offset, gear, band)
        self.revision += 1

        return before < self.min_scenario_seconds <= acc.time_s

    # ── Queries ──────────────────────────────────────────────────────────────

    def status(self, signals: dict, now: float, map_loaded: bool, tilt: Tilt = NO_TILT) -> AnalysisStatus:
        """What the screen reports, in priority order."""
        if self.paused:
            return AnalysisStatus.PAUSED
        if not map_loaded:
            return AnalysisStatus.WAITING_ECU
        if tilt.required and tilt.pitch is None:
            return AnalysisStatus.WAITING_SENSOR
        if tilt.required and abs(tilt.pitch) > self.max_tilt_deg:
            return AnalysisStatus.TILTED
        if self._is_settling(now):
            return AnalysisStatus.SETTLING
        if not self._conditions_met(signals):
            return AnalysisStatus.OUT_OF_RANGE
        return AnalysisStatus.ANALYSING

    def scenarios(self, gear: int, band: int = 0) -> List[ScenarioStats]:
        """
        The active scenarios of one gear and RPM band in ascending offset order, with percentage differences
        and best flag. Scenarios of other gears and bands are never compared with these.
        """
        offsets = sorted(offset for g, b, offset in self._scenarios if (g, b) == (gear, band))
        stats = [self._stats(gear, band, offset, self._scenarios[(gear, band, offset)]) for offset in offsets]

        eligible = [s for s in stats if s.eligible]
        means = {Signal.INJ_PULSE: "inj_pulse", Signal.MAP: "map", Signal.PEDAL: "pedal"}
        for signal, attr in means.items():
            best = min((getattr(s, attr) for s in eligible), default=None)
            for s in eligible:
                value = getattr(s, attr)
                s.diff[signal] = None if not best else (value - best) / best * 100.0

        if len(eligible) >= 2:
            best_scenario = eligible[0]
            for s in eligible[1:]:
                if s.inj_pulse < best_scenario.inj_pulse:
                    best_scenario = s
            best_scenario.is_best = True
        return stats

    def gears_with_data(self) -> List[int]:
        """The gears that hold at least one active scenario, ascending."""
        return sorted({gear for gear, _, _ in self._scenarios})

    def bands_with_data(self, gear: int) -> List[int]:
        """The indices of the RPM bands in which `gear` holds at least one active scenario, ascending."""
        return sorted({band for g, band, _ in self._scenarios if g == gear})

    def discarded(self) -> List[ScenarioStats]:
        """The discarded scenarios, in the order they were discarded, as they were when discarded."""
        return list(self._discarded)

    # ── Internals ────────────────────────────────────────────────────────────

    def _stats(self, gear: int, band: int, offset: int, acc: _Accumulator, discarded: bool = False) -> ScenarioStats:
        n = acc.samples
        bands = self.bands
        low, high = bands[band] if band < len(bands) else (self.rpm_min, self.rpm_max)
        return ScenarioStats(
            offset=offset,
            gear=gear,
            time_s=acc.time_s,
            samples=n,
            inj_pulse=acc.sums[Signal.INJ_PULSE] / n,
            map=acc.sums[Signal.MAP] / n,
            pedal=acc.sums[Signal.PEDAL] / n,
            lambda_=acc.sums[Signal.LAMBDA] / n,
            ign=acc.sums[Signal.IGN] / n,
            knock=acc.knock,
            eligible=acc.time_s >= self.min_scenario_seconds,
            discarded=discarded,
            band=band,
            rpm_min=low,
            rpm_max=high,
        )

    def _track_lambda_loop(self, signals: dict, now: float):
        parsed = signals.get(Signal.LAMBDA_LOOP)
        closed = parsed is not None and parsed.value in (1, 2)
        if closed and not self._loop_closed:
            self._settle_until = now + self.settle_seconds
        if not closed:
            self._prev = None
        self._loop_closed = closed

    def _tilt_condition(self, tilt: Tilt) -> bool:
        """With an inclinometer configured: usable and within the limit. Without one: always true."""
        return not tilt.required or (tilt.pitch is not None and abs(tilt.pitch) <= self.max_tilt_deg)

    def _track_tilt(self, tilt: Tilt, now: float):
        """Becoming usable and level starts the settle wait; anything else breaks the continuous run."""
        ok = tilt.required and self._tilt_condition(tilt)
        if ok and not self._tilt_ok:
            self._settle_until = now + self.settle_seconds
        if tilt.required and not ok:
            self._prev = None
        self._tilt_ok = ok

    def _is_settling(self, now: float) -> bool:
        return self._awaiting_write or (self._settle_until is not None and now < self._settle_until)

    def _conditions_met(self, signals: dict) -> bool:
        if any(signal not in signals for signal in _REQUIRED):
            return False
        return (self.band_of(signals[Signal.RPM].value) is not None
                and signals[Signal.GEAR].value in self.gears
                and signals[Signal.LAMBDA_LOOP].value in (1, 2))
