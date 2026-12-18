"""Spec: openspec/specs/ignition-analysis (changes ignition-tuning-screen and ignition-multi-gear)."""
import pytest

from app.masterinjection.signal import Signal
from app.masterinjection.signal_processor import SignalProcessor
from app.config import config
from app.ui.ignition_tuning.analysis import (
    NO_TILT, AnalysisStatus, IgnitionAnalysis, Tilt, band_index, rpm_bands)
from tests.helpers import SAMPLE_FRAME, frame_with

DEFAULT = dict(rpm=3000, gear=5, loop=2, pulse=108, map=45, pedal=495, knock=40, lam=1000, ign=40)


@pytest.fixture(scope="module")
def processor():
    return SignalProcessor()


def make_set(processor, **fields):
    """A parsed telemetry set built through the real frame parser. Fields are raw frame values."""
    f = {**DEFAULT, **fields}
    frame = frame_with({1: f["rpm"], 2: f["map"], 6: f["lam"], 7: f["pulse"], 10: f["ign"], 11: f["knock"],
                        24: f["loop"], 29: f["pedal"], 33: f["gear"]}, SAMPLE_FRAME)
    received = []
    processor.emitter.connect(received.append)
    try:
        processor.process_line(frame)
    finally:
        processor.emitter.disconnect(received.append)
    data = received[0]
    for name in f.get("drop", ()):
        data.pop(name)
    return data


class Rig:
    """Drives an IgnitionAnalysis with a fake clock and keeps the offset like the screen does."""

    def __init__(self, processor, step=0.5, **kwargs):
        settings = dict(rpm_min=2900, rpm_max=3100, gears=[5], settle_seconds=5, min_scenario_seconds=20)
        settings.update(kwargs)
        self.a = IgnitionAnalysis(**settings)
        self.processor = processor
        self.step = step
        self.t = 0.0
        self.offset = 0
        self.loaded = True
        self.tilt = NO_TILT
        self.ready = 0

    def feed(self, seconds, drop=(), **fields):
        n = round(seconds / self.step)
        for _ in range(n):
            self.one(drop=drop, **fields)

    def one(self, drop=(), **fields):
        signals = make_set(self.processor, drop=drop, **fields)
        if self.a.process(signals, self.t, self.offset, self.loaded, self.tilt):
            self.ready += 1
        self.t += self.step

    def status(self, **fields):
        return self.a.status(make_set(self.processor, **fields), self.t, self.loaded, self.tilt)

    def settled(self):
        """Arm the lambda-loop settling and wait it out, so that the next set is a sample."""
        self.feed(5.0)
        return self

    def change_offset(self, delta):
        self.offset += delta
        self.a.offset_changed(self.t)

    def write(self):
        self.a.write_finished(self.t)

    def go_to(self, offset, **fields):
        """Change the offset, run the write and wait for settling, like the driver pressing Up/Down."""
        self.change_offset(offset - self.offset)
        self.write()
        self.feed(5.0, **fields)

    def stats(self, gear=5, band=0):
        return {s.offset: s for s in self.a.scenarios(gear, band)}


def discard_the_worst(rig, gear=5, band=0):
    """Setup helper: discard the eligible scenario of `gear` and `band` with the highest mean injection time
    (ties to the lower offset), unless it is the current offset's or fewer than two are eligible."""
    eligible = [s for s in rig.a.scenarios(gear, band) if s.eligible]
    if len(eligible) < 2:
        return False
    worst = max(eligible, key=lambda s: (s.inj_pulse, -s.offset))
    if worst.offset == rig.offset:
        return False
    return rig.a.discard(gear, band, worst.offset)


@pytest.fixture
def rig(processor):
    return Rig(processor).settled()


# -------------------------------------------------------------- valid sample conditions

def test_a_set_inside_the_band_is_a_sample(rig):
    """Scenario: Inside the band."""
    rig.feed(2.0)

    assert rig.stats()[0].samples == 4


def test_a_set_with_rpm_outside_the_band_is_discarded(rig):
    """Scenario: RPM outside the band."""
    rig.feed(2.0, rpm=3200)

    assert rig.stats() == {}


@pytest.mark.parametrize("rpm", [2900, 3100])
def test_band_edges_are_inclusive(rig, rpm):
    """Scenario: Band edges."""
    rig.feed(1.0, rpm=rpm)

    assert rig.stats()[0].samples == 2


@pytest.mark.parametrize("rpm", [2899, 3101])
def test_just_outside_the_band_is_discarded(rig, rpm):
    rig.feed(1.0, rpm=rpm)

    assert rig.stats() == {}


def test_a_set_in_the_wrong_gear_is_discarded(rig):
    """Scenario: Wrong gear."""
    rig.feed(2.0, gear=4)

    assert rig.stats() == {}


def test_the_gear_comes_from_the_settings(processor):
    rig = Rig(processor, gears=[4]).settled()

    rig.feed(1.0, gear=4)

    assert rig.stats(4)[0].samples == 2


def test_a_set_with_the_lambda_loop_open_is_discarded(rig):
    """Scenario: Open lambda loop."""
    rig.feed(2.0, loop=0)

    assert rig.stats() == {}


@pytest.mark.parametrize("loop", [1, 2])
def test_both_closed_loop_values_are_accepted(processor, loop):
    rig = Rig(processor).settled()

    rig.feed(1.0, loop=loop)

    assert rig.stats()[0].samples == 2


def test_a_set_missing_a_required_signal_is_discarded(rig):
    """Scenario: Missing signal."""
    rig.feed(2.0, drop=[Signal.PEDAL])

    assert rig.stats() == {}


def test_nothing_is_counted_while_the_ignition_map_is_not_loaded(rig):
    """Requirement: Valid sample conditions (the ignition map is loaded)."""
    rig.loaded = False

    rig.feed(2.0)

    assert rig.stats() == {}


# ----------------------------------------------------------------------------- settling

def test_sets_are_discarded_while_waiting_for_the_write(rig):
    """Scenario: Waiting for the write."""
    rig.change_offset(+1)

    rig.feed(10.0)

    assert rig.stats() == {}


def test_sets_become_samples_five_seconds_after_the_write(rig):
    """Scenario: Settled after the write."""
    rig.change_offset(+1)
    rig.write()
    start = rig.t

    rig.feed(5.0)
    assert rig.stats() == {}

    rig.feed(1.0)
    assert rig.stats()[1].samples == 2
    assert rig.t - start == 6.0


def test_changing_the_offset_again_restarts_the_wait(rig):
    """Scenario: Offset changed again."""
    rig.change_offset(+1)
    rig.write()
    rig.feed(3.0)
    rig.change_offset(+1)

    rig.feed(5.0)
    assert rig.stats() == {}

    rig.write()
    rig.feed(4.5)
    assert rig.stats() == {}

    rig.feed(1.5)  # the sets 4.5 s, 5.0 s and 5.5 s after the new write: the last two count
    assert rig.stats()[2].samples == 2


def test_a_write_with_nothing_to_send_still_releases_the_analysis(rig):
    """Design D5: an undone edit sends nothing but the analysis must not wait forever."""
    rig.change_offset(+1)
    rig.change_offset(-1)
    rig.write()

    rig.feed(6.0)

    assert rig.stats()[0].samples > 0


def test_resuming_discards_sets_for_five_seconds(rig):
    """Scenario: Resume."""
    rig.a.pause()
    rig.feed(3.0)
    rig.a.resume(rig.t)

    rig.feed(5.0)
    assert rig.stats() == {}

    rig.feed(1.0)
    assert rig.stats()[0].samples == 2


def test_the_loop_closing_again_discards_sets_for_five_seconds(rig):
    """Scenario: Lambda loop closes again."""
    rig.feed(2.0)
    rig.feed(2.0, loop=0)

    rig.feed(5.0)
    assert rig.stats()[0].samples == 4  # nothing added since the loop closed

    rig.feed(1.0)
    assert rig.stats()[0].samples == 6


def test_a_loop_excursion_outside_the_band_still_triggers_the_settle_time(rig):
    """Scenario: Loop opened outside the band."""
    rig.feed(2.0, rpm=3600, loop=0)
    rig.feed(2.0, rpm=3600, loop=2)  # closes again, still outside the band

    rig.feed(2.0)  # back in the band: 2 s after the loop closed, the 5 s have not passed
    assert rig.stats() == {}

    rig.feed(1.0)  # 4 s after the loop closed
    assert rig.stats() == {}

    rig.feed(1.0)  # 5 s after the loop closed
    assert rig.stats()[0].samples > 0


# -------------------------------------------------------------------- scenarios by gear and offset

def test_the_first_sample_at_a_new_offset_creates_its_scenario(rig):
    """Scenario: New offset."""
    rig.feed(2.0)
    rig.go_to(+1)

    rig.feed(1.0)

    assert [s.offset for s in rig.a.scenarios(5)] == [0, 1]


def test_returning_to_an_offset_adds_to_its_scenario(rig):
    """Scenario: Return to an offset."""
    rig.feed(2.0)
    first_visit = rig.stats()[0].samples
    rig.go_to(+1)
    rig.feed(2.0)
    rig.go_to(0)
    rig.feed(2.0)

    stats = rig.stats()
    assert sorted(stats) == [0, 1]
    assert stats[0].samples > first_visit


def test_scenarios_are_ordered_by_offset_not_by_time(rig):
    rig.go_to(+1)
    rig.feed(1.0)
    rig.go_to(-1)
    rig.feed(1.0)
    rig.go_to(0)
    rig.feed(1.0)

    assert [s.offset for s in rig.a.scenarios(5)] == [-1, 0, 1]


def test_reset_discards_every_scenario_and_resumes(rig):
    """Scenario: Reset."""
    rig.feed(2.0)
    rig.a.pause()

    rig.a.reset()

    assert rig.a.scenarios(5) == []
    assert rig.a.paused is False


# ---------------------------------------------------------------------------- analysed time

def test_continuous_samples_add_up_to_the_elapsed_time(processor):
    """Scenario: Continuous samples."""
    rig = Rig(processor, step=0.1).settled()

    rig.feed(10.0)

    assert rig.stats()[0].time_s == pytest.approx(10.0, abs=0.3)  # within a few sample intervals


def test_the_first_sample_of_a_run_adds_no_time(rig):
    rig.feed(0.5)

    assert rig.stats()[0].time_s == 0.0


def test_a_gap_between_samples_is_not_counted(rig):
    """Scenario: Gap."""
    rig.feed(2.0)
    before = rig.stats()[0].time_s
    rig.t += 30.0

    rig.feed(2.0)

    assert rig.stats()[0].time_s == pytest.approx(before + 1.5)  # 4 sets, 3 intervals of 0.5 s


def test_an_interval_across_a_discarded_set_is_not_counted(rig):
    """Scenario: Discarded set in between."""
    rig.feed(1.0)
    before = rig.stats()[0].time_s
    rig.one(rpm=3600)  # discarded

    rig.feed(1.0)

    assert rig.stats()[0].time_s == pytest.approx(before + 0.5)  # only the interval inside the second run


def test_a_pause_adds_no_time(rig):
    rig.feed(2.0)
    before = rig.stats()[0].time_s
    rig.a.pause()
    rig.feed(10.0)
    rig.a.resume(rig.t)

    assert rig.stats()[0].time_s == before


# ------------------------------------------------------------------------- statistics

def test_means_are_taken_over_the_samples(rig):
    """Scenario: Means."""
    for pulse in (100, 110, 120):
        rig.one(pulse=pulse, map=40 + (pulse - 100) // 10, pedal=300, lam=1000, ign=38)

    s = rig.stats()[0]
    assert s.inj_pulse == pytest.approx(1.10)
    assert s.map == pytest.approx(41.0)
    assert s.pedal == pytest.approx(300 / 990 * 100)
    assert s.lambda_ == pytest.approx(1.0)
    assert s.ign == pytest.approx(38.0)
    assert s.samples == 3


def test_knock_counts_the_increase_of_the_counter(rig):
    """Scenario: Knock counted."""
    for knock in (40, 40, 42, 43):
        rig.one(knock=knock)

    assert rig.stats()[0].knock == 3


def test_knock_increases_while_sets_are_discarded_are_not_counted(rig):
    """Scenario: Knock while discarded."""
    rig.one(knock=43)
    rig.one(knock=50, gear=4)  # discarded

    rig.one(knock=50)

    assert rig.stats()[0].knock == 0


def test_a_counter_restart_adds_nothing(rig):
    """Scenario: Counter restart."""
    rig.one(knock=43)
    rig.one(knock=2)
    rig.one(knock=3)

    assert rig.stats()[0].knock == 1  # only the 2 -> 3 step


def test_knock_is_kept_per_scenario(rig):
    rig.one(knock=40)
    rig.one(knock=41)
    rig.go_to(+1, knock=41)
    rig.one(knock=41)
    rig.one(knock=45)

    stats = rig.stats()
    assert (stats[0].knock, stats[1].knock) == (1, 4)


# ---------------------------------------------------------------------------- eligibility

def test_a_short_scenario_has_no_percentages_and_cannot_be_best(rig):
    """Scenario: Short scenario."""
    rig.feed(21.0, pulse=110)
    rig.go_to(+1, pulse=100)
    rig.feed(12.0, pulse=100)  # not enough time

    stats = rig.stats()
    assert stats[0].eligible and not stats[1].eligible
    assert stats[1].diff == {}
    assert not stats[1].is_best


# --------------------------------------------------------------- percentages and best

def two_scenarios(rig, first, second):
    """Two eligible scenarios (offsets 0 and +1) with the given raw frame fields."""
    rig.feed(21.0, **first)
    rig.go_to(+1, **second)
    rig.feed(21.0, **second)
    return rig.stats()


def test_difference_is_relative_to_the_lowest_mean(rig):
    """Scenario: Difference."""
    stats = two_scenarios(rig, dict(map=46), dict(map=47))

    assert stats[0].diff[Signal.MAP] == pytest.approx(0.0)
    assert stats[1].diff[Signal.MAP] == pytest.approx(2.1739, abs=1e-3)


def test_each_sensor_has_its_own_best(rig):
    """Scenario: Each sensor has its own best."""
    stats = two_scenarios(rig, dict(map=46, pedal=500, pulse=110), dict(map=47, pedal=400, pulse=110))

    assert stats[0].diff[Signal.MAP] == pytest.approx(0.0)
    assert stats[1].diff[Signal.PEDAL] == pytest.approx(0.0)
    assert stats[0].diff[Signal.PEDAL] == pytest.approx(25.0)
    assert stats[1].diff[Signal.MAP] > 0


def test_the_lowest_injection_time_is_the_best_scenario(rig):
    """Scenario: Lowest injection time wins."""
    stats = two_scenarios(rig, dict(pulse=110), dict(pulse=108))

    assert (stats[0].is_best, stats[1].is_best) == (False, True)


def test_map_and_pedal_do_not_influence_the_best_scenario(rig):
    """Requirement: Best scenario (MAP and PEDAL SHALL NOT influence the choice)."""
    stats = two_scenarios(rig, dict(pulse=110, map=40, pedal=300), dict(pulse=108, map=60, pedal=700))

    assert stats[1].is_best and not stats[0].is_best


def test_there_is_no_best_with_a_single_eligible_scenario(rig):
    """Scenario: Single eligible scenario."""
    rig.feed(21.0)

    assert [s.is_best for s in rig.a.scenarios(5)] == [False]


def test_a_tie_goes_to_the_lower_offset(rig):
    """Scenario: Tie."""
    stats = two_scenarios(rig, dict(pulse=108), dict(pulse=108))

    assert (stats[0].is_best, stats[1].is_best) == (True, False)


def test_only_one_scenario_is_best(rig):
    rig.feed(21.0, pulse=110)
    rig.go_to(+1, pulse=108)
    rig.feed(21.0, pulse=108)
    rig.go_to(+2, pulse=109)
    rig.feed(21.0, pulse=109)

    assert [s.is_best for s in rig.a.scenarios(5)] == [False, True, False]


def test_a_zero_best_value_gives_no_percentage(rig):
    stats = two_scenarios(rig, dict(pedal=0), dict(pedal=100))

    assert stats[0].diff[Signal.PEDAL] is None
    assert stats[1].diff[Signal.PEDAL] is None


# ----------------------------------------------------------------------- discard a scenario

def three_scenarios(rig, pulses=(112, 110, 108)):
    """Eligible scenarios at offsets 0, +1, +2 (the rig ends at +2, the current offset)."""
    rig.feed(21.0, pulse=pulses[0])
    for offset, pulse in enumerate(pulses[1:], start=1):
        rig.go_to(offset, pulse=pulse)
        rig.feed(21.0, pulse=pulse)


def test_a_chosen_scenario_is_discarded_and_retained(rig):
    """Scenario: Scenario discarded."""
    three_scenarios(rig)

    assert rig.a.discard(5, 0, 1) is True

    assert sorted(rig.stats()) == [0, 2]
    [kept] = rig.a.discarded()
    assert (kept.gear, kept.band, kept.offset, kept.discarded) == (5, 0, 1, True)


def test_discarding_changes_neither_the_other_scenarios_nor_their_best(rig):
    three_scenarios(rig)
    before = {o: (s.samples, s.time_s, s.inj_pulse) for o, s in rig.stats().items() if o != 0}

    rig.a.discard(5, 0, 0)

    assert {o: (s.samples, s.time_s, s.inj_pulse) for o, s in rig.stats().items()} == before
    assert [s.is_best for s in rig.a.scenarios(5)] == [False, True]


def test_a_scenario_that_is_not_eligible_can_be_discarded(rig):
    """Scenario: Not eligible scenario."""
    rig.feed(21.0)
    rig.go_to(+1)
    rig.feed(5.0)
    assert not rig.stats()[1].eligible

    assert rig.a.discard(5, 0, 1) is True

    assert sorted(rig.stats()) == [0]


def test_the_current_scenario_can_be_discarded_and_starts_again_from_zero(rig):
    """Scenario: Current scenario."""
    three_scenarios(rig)
    assert rig.offset == 2

    assert rig.a.discard(5, 0, 2) is True
    assert 2 not in rig.stats()
    rig.feed(1.0, pulse=108)

    scenario = rig.stats()[2]
    assert scenario.samples == 2 and scenario.time_s == pytest.approx(0.5)  # no time carried over


def test_discarding_ends_the_run_of_the_scenario_being_sampled(rig):
    rig.feed(2.0)
    rig.a.discard(5, 0, 0)

    rig.one()

    assert rig.stats()[0].samples == 1 and rig.stats()[0].time_s == 0


def test_nothing_is_discarded_when_there_is_no_such_scenario(rig):
    """Scenario: No such scenario."""
    rig.feed(2.0)
    revision = rig.a.revision

    assert rig.a.discard(5, 0, 3) is False
    assert rig.a.discard(4, 0, 0) is False
    assert rig.a.discard(5, 1, 0) is False

    assert sorted(rig.stats()) == [0] and rig.a.discarded() == [] and rig.a.revision == revision


def test_discarding_twice_discards_once(rig):
    rig.feed(2.0)

    assert [rig.a.discard(5, 0, 0), rig.a.discard(5, 0, 0)] == [True, False]
    assert len(rig.a.discarded()) == 1


def test_the_best_is_chosen_again_after_discarding_it(rig):
    """Scenario: Best recomputed."""
    three_scenarios(rig, pulses=(112, 110, 108))
    assert [s.is_best for s in rig.a.scenarios(5)] == [False, False, True]

    rig.a.discard(5, 0, 2)

    assert [(s.offset, s.is_best) for s in rig.a.scenarios(5)] == [(0, False), (1, True)]
    rig.a.discard(5, 0, 0)
    assert [s.is_best for s in rig.a.scenarios(5)] == [False]


def test_returning_to_a_discarded_offset_starts_a_new_scenario(rig):
    """Scenario: Returning to a discarded offset."""
    three_scenarios(rig)
    rig.a.discard(5, 0, 0)
    assert 0 not in rig.stats()

    rig.go_to(0, pulse=112)
    rig.feed(3.0, pulse=112)

    s = rig.stats()[0]
    assert s.samples == 6 and s.time_s == pytest.approx(2.5)
    assert not s.eligible


# ---------------------------------------------------------------------------------- pause

def test_nothing_is_counted_while_paused(rig):
    """Scenario: Paused."""
    rig.feed(2.0)
    before = rig.stats()[0].samples
    rig.a.pause()

    rig.feed(10.0)

    assert rig.stats()[0].samples == before


def test_the_offset_can_change_while_paused_without_creating_a_scenario(rig):
    """Scenario: Offset change while paused."""
    rig.a.pause()

    rig.go_to(+1)

    assert rig.stats() == {}


def test_pausing_and_resuming_do_not_change_scenarios(rig):
    rig.feed(2.0)
    before = rig.stats()[0]

    rig.a.pause()
    rig.a.resume(rig.t)

    after = rig.stats()[0]
    assert (after.samples, after.time_s, after.knock) == (before.samples, before.time_s, before.knock)


# ------------------------------------------------------------------ ready notification

def test_one_notification_when_the_threshold_is_reached(processor):
    """Scenario: Threshold reached."""
    rig = Rig(processor, step=1.0).settled()  # whole seconds: no rounding doubts

    rig.feed(20.0)  # 20 samples, 19 s
    assert rig.ready == 0

    rig.feed(1.0)
    assert rig.ready == 1
    assert rig.stats()[0].time_s == 20.0


def test_no_further_notification_beyond_the_threshold(processor):
    """Scenario: Beyond the threshold."""
    rig = Rig(processor, step=1.0).settled()

    rig.feed(40.0)

    assert rig.ready == 1


def test_returning_to_an_eligible_scenario_does_not_notify_again(processor):
    rig = Rig(processor, step=1.0).settled()
    rig.feed(21.0)
    rig.go_to(+1)
    rig.go_to(0)

    rig.feed(5.0)

    assert rig.ready == 1


# ------------------------------------------------------------------------------- status

def test_status_analysing(rig):
    """Scenario: Analysing."""
    rig.feed(1.0)

    assert rig.status() == AnalysisStatus.ANALYSING


def test_status_out_of_range(rig):
    """Scenario: Out of range."""
    assert rig.status(rpm=3400) == AnalysisStatus.OUT_OF_RANGE
    assert rig.status(gear=3) == AnalysisStatus.OUT_OF_RANGE
    assert rig.status(loop=0) == AnalysisStatus.OUT_OF_RANGE


def test_status_paused_has_priority(rig):
    """Scenario: Paused has priority."""
    rig.a.pause()

    assert rig.status(rpm=3400) == AnalysisStatus.PAUSED


def test_status_waits_for_the_ecu_when_the_map_is_not_loaded(rig):
    """Scenario: Map not loaded."""
    rig.loaded = False

    assert rig.status() == AnalysisStatus.WAITING_ECU


def test_status_settling_after_a_write_has_priority_over_out_of_range(rig):
    rig.change_offset(+1)

    assert rig.status(rpm=3400) == AnalysisStatus.SETTLING

    rig.write()
    assert rig.status() == AnalysisStatus.SETTLING

    rig.t += 5.0
    assert rig.status() == AnalysisStatus.ANALYSING


def test_status_settling_after_the_loop_closes_again(rig):
    """Scenario: Settling after the loop closes."""
    rig.one(loop=0)
    rig.one(loop=1)

    assert rig.status() == AnalysisStatus.SETTLING

    rig.t += 5.0
    assert rig.status() == AnalysisStatus.ANALYSING


def test_defaults_come_from_the_configuration(processor):
    from app.config import config

    a = IgnitionAnalysis()

    assert (a.rpm_min, a.rpm_max, a.gears) == (
        config.ignition_tuning.rpm_min, config.ignition_tuning.rpm_max, config.ignition_tuning.gears)
    assert (a.settle_seconds, a.min_scenario_seconds) == (5, 20)


# ----------------------------------------------------------------- several gears (ignition-multi-gear)

def two_gear_rig(processor, **kwargs):
    return Rig(processor, gears=[4, 5], **kwargs).settled()


def visit(rig, gear, pulses, **fields):
    """Eligible scenarios of `gear` at offsets 0, +1, ... with one mean injection time (raw) each."""
    for offset, pulse in enumerate(pulses):
        rig.go_to(offset, gear=gear, pulse=pulse, **fields)
        rig.feed(21.0, gear=gear, pulse=pulse, **fields)


def test_a_second_configured_gear_is_analysed(processor):
    """Scenario: Second configured gear."""
    rig = two_gear_rig(processor)

    rig.feed(1.0, gear=4)

    assert rig.stats(4)[0].samples == 2


def test_a_gear_that_is_not_configured_is_discarded(processor):
    """Scenario: Gear not configured."""
    rig = two_gear_rig(processor)

    rig.feed(2.0, gear=3)

    assert rig.a.gears_with_data() == []
    assert rig.stats(3) == {}


def test_the_same_offset_in_two_gears_makes_two_scenarios(processor):
    """Scenario: Same offset in two gears."""
    rig = two_gear_rig(processor)
    rig.feed(2.0, gear=5, pulse=100)
    rig.feed(1.0, gear=4, pulse=120)

    assert rig.stats(5)[0].samples == 4 and rig.stats(5)[0].inj_pulse == pytest.approx(1.00)
    assert rig.stats(4)[0].samples == 2 and rig.stats(4)[0].inj_pulse == pytest.approx(1.20)


def test_changing_gear_does_not_start_settling(processor):
    """Scenario: Gear change without settling."""
    rig = two_gear_rig(processor)
    rig.feed(2.0, gear=5)

    rig.one(gear=4)

    assert rig.stats(4)[0].samples == 1
    assert rig.status(gear=4) == AnalysisStatus.ANALYSING


def test_a_gear_change_ends_the_continuous_run(processor):
    """Scenario: Gear change ends the run."""
    rig = two_gear_rig(processor, step=0.1)

    rig.one(gear=5, knock=40)
    rig.one(gear=4, knock=45)
    rig.one(gear=5, knock=50)

    for gear in (4, 5):
        assert rig.stats(gear)[0].time_s == 0.0
        assert rig.stats(gear)[0].knock == 0


def test_the_gears_holding_data_are_listed(processor):
    """Scenario: Gears holding data."""
    rig = two_gear_rig(processor)
    rig.feed(1.0, gear=5)

    assert rig.a.gears_with_data() == [5]

    rig.feed(1.0, gear=4)

    assert rig.a.gears_with_data() == [4, 5]


def test_reset_clears_the_scenarios_of_every_gear(processor):
    """Scenario: Reset (every gear)."""
    rig = two_gear_rig(processor)
    rig.feed(1.0, gear=5)
    rig.feed(1.0, gear=4)

    rig.a.reset()

    assert rig.a.gears_with_data() == []
    assert rig.stats(4) == {} and rig.stats(5) == {}


def test_percentages_are_relative_inside_each_gear(processor):
    """Scenario: Gears are independent."""
    rig = two_gear_rig(processor)
    rig.feed(21.0, gear=5, map=46)
    rig.go_to(1, gear=5, map=47)
    rig.feed(21.0, gear=5, map=47)
    rig.feed(21.0, gear=4, map=60)
    rig.go_to(0, gear=4, map=61)
    rig.feed(21.0, gear=4, map=61)

    assert rig.stats(5)[1].diff[Signal.MAP] == pytest.approx(2.174, abs=0.01)
    assert rig.stats(4)[0].diff[Signal.MAP] == pytest.approx(1.667, abs=0.01)
    assert rig.stats(4)[1].diff[Signal.MAP] == pytest.approx(0.0)


def test_each_gear_has_its_own_best_scenario(processor):
    """Scenario: One best per gear."""
    rig = two_gear_rig(processor)
    visit(rig, 5, (110, 108))
    visit(rig, 4, (120, 125))

    assert [s.is_best for s in rig.a.scenarios(5)] == [False, True]
    assert [s.is_best for s in rig.a.scenarios(4)] == [True, False]


def test_the_ready_notification_is_raised_in_each_gear(processor):
    """Scenario: Threshold reached in the other gear."""
    rig = two_gear_rig(processor, step=1.0)
    rig.feed(21.0, gear=5)
    assert rig.ready == 1

    rig.feed(21.0, gear=4)

    assert rig.ready == 2


def test_discarding_acts_on_the_given_gear_only(processor):
    """Scenario: Other gear untouched."""
    rig = two_gear_rig(processor)
    visit(rig, 5, (112, 110))
    visit(rig, 4, (130, 128, 126))
    before = [(s.offset, s.samples, s.time_s) for s in rig.a.scenarios(5)]

    assert discard_the_worst(rig, 4) is True

    assert [s.offset for s in rig.a.scenarios(4)] == [1, 2]
    assert [(s.offset, s.samples, s.time_s) for s in rig.a.scenarios(5)] == before


def test_a_discarded_scenario_is_retained_with_its_statistics(rig):
    """Scenario: Discarded scenario retained."""
    three_scenarios(rig)

    discard_the_worst(rig, 5)

    assert sorted(rig.stats()) == [1, 2]
    [gone] = rig.a.discarded()
    assert (gone.gear, gone.offset, gone.discarded) == (5, 0, True)
    assert gone.inj_pulse == pytest.approx(1.12) and gone.time_s > 20


def test_the_same_gear_and_offset_can_be_retained_twice(rig):
    """Scenario: Same key twice."""
    three_scenarios(rig)
    discard_the_worst(rig, 5)
    rig.go_to(0, pulse=115)
    rig.feed(21.0, pulse=115)
    rig.go_to(2)

    assert discard_the_worst(rig, 5) is True

    assert [(s.gear, s.offset) for s in rig.a.discarded()] == [(5, 0), (5, 0)]
    assert [round(s.inj_pulse, 2) for s in rig.a.discarded()] == [1.12, 1.15]


def test_a_discarded_scenario_takes_no_part_in_the_comparison(rig):
    """Scenario: Discarded not compared."""
    rig.feed(21.0, pulse=112, map=40)  # worst injection time, lowest MAP
    rig.go_to(1, pulse=110, map=46)
    rig.feed(21.0, pulse=110, map=46)
    rig.go_to(2, pulse=108, map=47)
    rig.feed(21.0, pulse=108, map=47)

    discard_the_worst(rig, 5)

    stats = rig.stats()
    assert sorted(stats) == [1, 2]
    assert stats[1].diff[Signal.MAP] == pytest.approx(0.0)
    assert stats[2].diff[Signal.MAP] == pytest.approx(2.174, abs=0.01)
    assert [o for o, s in stats.items() if s.is_best] == [2]


def test_reset_clears_the_discarded_scenarios(rig):
    """Scenario: Cleared by reset."""
    three_scenarios(rig)
    discard_the_worst(rig, 5)

    rig.a.reset()

    assert rig.a.discarded() == []


def test_the_revision_changes_with_samples_discards_and_resets(rig):
    revision = rig.a.revision

    rig.feed(1.0, rpm=3400)  # discarded sets
    assert rig.a.revision == revision

    rig.feed(1.0)
    assert rig.a.revision > revision
    revision = rig.a.revision

    rig.a.pause()
    rig.a.resume(rig.t)
    assert rig.a.revision == revision

    rig.a.reset()
    assert rig.a.revision > revision

    three_scenarios(rig)
    revision = rig.a.revision
    discard_the_worst(rig, 5)
    assert rig.a.revision > revision


# ----------------------------------------------------------------- inclination (gyro-inclination)

LEVEL = Tilt(True, 1.2)
NOT_USABLE = Tilt(True, None)


def tilt_rig(processor, tilt=LEVEL, **kwargs):
    """A settled rig with the inclinometer required and `max_tilt_deg` 3."""
    rig = Rig(processor, max_tilt_deg=3, **kwargs)
    rig.tilt = tilt
    return rig.settled()


def test_a_level_set_is_a_sample(processor):
    """Scenario: Level."""
    rig = tilt_rig(processor)

    rig.feed(2.0)

    assert rig.stats()[0].samples == 4


@pytest.mark.parametrize("pitch", [3.0, -3.0])
def test_the_tilt_limit_is_inclusive(processor, pitch):
    """Scenario: Limit is inclusive."""
    rig = tilt_rig(processor, Tilt(True, pitch))

    rig.feed(1.0)

    assert rig.stats()[0].samples == 2


@pytest.mark.parametrize("pitch", [4.2, -4.2, 3.01])
def test_uphill_or_downhill_sets_are_discarded(processor, pitch):
    """Scenario: Uphill or downhill."""
    rig = tilt_rig(processor, Tilt(True, pitch))

    rig.feed(2.0)

    assert rig.stats() == {}


def test_a_device_that_is_not_usable_discards_the_sets(processor):
    """Scenario: Not zeroed."""
    rig = tilt_rig(processor, NOT_USABLE)

    rig.feed(2.0)

    assert rig.stats() == {}


def test_sensor_lost_in_the_middle_of_a_run_stops_the_sampling_until_it_is_back_and_settled(processor):
    """Scenario: Sensor lost in the middle of a run."""
    rig = tilt_rig(processor)
    rig.feed(2.0)
    assert rig.stats()[0].samples == 4

    rig.tilt = NOT_USABLE
    rig.feed(3.0)
    assert rig.stats()[0].samples == 4

    rig.tilt = LEVEL
    rig.feed(4.5)
    assert rig.stats()[0].samples == 4
    rig.feed(1.5)
    assert rig.stats()[0].samples == 6


def test_the_analysis_only_knows_the_pitch(processor):
    """Scenario: Roll ignored. The roll is not an input of the analysis."""
    assert Tilt._fields == ("required", "pitch")


def test_without_a_configured_sensor_the_pitch_is_ignored(processor):
    """Scenario: Sensor not configured."""
    rig = Rig(processor).settled()
    rig.tilt = Tilt(False, 45.0)

    rig.feed(1.0)

    assert rig.stats()[0].samples == 2


def test_level_again_settles_before_sampling(processor):
    """Scenario: Level again."""
    rig = tilt_rig(processor, Tilt(True, 5.0))
    rig.feed(2.0)
    assert rig.stats() == {}

    rig.tilt = LEVEL
    rig.feed(4.5)
    assert rig.stats() == {}
    rig.feed(1.5)
    assert rig.stats()[0].samples == 2


def test_the_first_usable_reading_settles(processor):
    """Scenario: First usable reading."""
    rig = Rig(processor, max_tilt_deg=3).settled()
    rig.tilt = LEVEL

    rig.feed(4.5)
    assert rig.stats() == {}
    rig.feed(1.5)
    assert rig.stats()[0].samples == 2


def test_the_inclination_is_tracked_while_another_condition_fails(processor):
    """Scenario: Tracked while another condition fails."""
    rig = Rig(processor, max_tilt_deg=3).settled()
    rig.tilt = LEVEL

    rig.feed(2.0, rpm=3400)
    rig.feed(2.5)
    assert rig.stats() == {}
    rig.feed(1.5)
    assert rig.stats()[0].samples == 2


def test_crossing_the_limit_again_restarts_the_wait(processor):
    """Scenario: Crossing again."""
    rig = tilt_rig(processor)
    rig.feed(3.0)
    samples = rig.stats()[0].samples

    rig.tilt = Tilt(True, 5.0)
    rig.feed(1.0)
    rig.tilt = LEVEL
    rig.feed(4.5)
    assert rig.stats()[0].samples == samples
    rig.feed(1.5)
    assert rig.stats()[0].samples == samples + 2


def test_a_pitch_that_changes_without_a_configured_sensor_starts_no_wait(processor):
    """Scenario: Not required."""
    rig = Rig(processor).settled()
    rig.tilt = Tilt(False, 9.0)
    rig.feed(1.0)
    rig.tilt = Tilt(False, 0.5)

    rig.feed(1.0)

    assert rig.stats()[0].samples == 4


def test_a_continuous_run_is_not_bridged_over_a_tilted_period(processor):
    rig = tilt_rig(processor)
    rig.feed(2.0)
    time_before = rig.stats()[0].time_s

    rig.tilt = Tilt(True, 6.0)
    rig.feed(0.5)
    rig.tilt = LEVEL
    rig.feed(5.0)
    rig.feed(0.5)

    assert rig.stats()[0].time_s == time_before  # the gap is not counted as analysed time


# -- statuses

def test_status_waits_for_the_sensor(processor):
    """Scenario: Waiting for the sensor."""
    rig = tilt_rig(processor, NOT_USABLE)

    assert rig.status() == AnalysisStatus.WAITING_SENSOR


def test_the_sensor_has_priority_over_the_band(processor):
    """Scenario: Sensor has priority over the band."""
    rig = tilt_rig(processor, NOT_USABLE)

    assert rig.status(rpm=3400) == AnalysisStatus.WAITING_SENSOR


def test_status_is_tilted_above_the_limit(processor):
    """Scenario: Tilted."""
    rig = tilt_rig(processor, Tilt(True, 4.5))

    assert rig.status() == AnalysisStatus.TILTED


def test_status_settles_when_the_car_is_level_again(processor):
    """Scenario: Settling after the inclination is level."""
    rig = tilt_rig(processor, Tilt(True, 4.5))
    rig.feed(1.0)
    rig.tilt = LEVEL
    rig.one()

    assert rig.status() == AnalysisStatus.SETTLING
    rig.feed(5.0)
    assert rig.status() == AnalysisStatus.ANALYSING


@pytest.mark.parametrize("tilt", [Tilt(False, None), Tilt(False, 20.0)])
def test_the_sensor_statuses_never_show_without_a_configured_sensor(processor, tilt):
    """Scenario: No sensor configured."""
    rig = Rig(processor).settled()
    rig.tilt = tilt

    assert rig.status() == AnalysisStatus.ANALYSING


def test_paused_and_map_not_loaded_keep_their_priority_over_the_sensor(processor):
    rig = tilt_rig(processor, NOT_USABLE)
    rig.loaded = False
    assert rig.status() == AnalysisStatus.WAITING_ECU
    rig.loaded = True
    rig.a.pause()

    assert rig.status() == AnalysisStatus.PAUSED


# -- settings applied while running

def test_tilt_limit_comes_from_the_configuration(processor):
    config.ignition_tuning.max_tilt_deg = 2.5

    assert IgnitionAnalysis().max_tilt_deg == 2.5


def test_a_new_rpm_band_discards_every_scenario(processor):
    """Scenario: Band changed."""
    rig = Rig(processor).settled()
    rig.feed(2.0)
    assert rig.stats()

    config.ignition_tuning.rpm_max = 3200
    assert rig.a.band_differs_from_config() is True
    assert rig.a.reload_settings() is True

    assert rig.stats() == {} and rig.a.discarded() == []
    rig.feed(1.0, rpm=3150)
    assert rig.stats(band=1)[0].samples == 2


def test_a_new_rpm_step_discards_every_scenario(processor):
    """Scenario: Step changed."""
    rig = Rig(processor, rpm_min=2000, rpm_max=5000).settled()
    rig.feed(2.0, rpm=2100)
    assert rig.stats()

    config.ignition_tuning.rpm_min, config.ignition_tuning.rpm_max = 2000, 5000
    config.ignition_tuning.rpm_step = 100
    assert rig.a.band_differs_from_config() is True
    assert rig.a.reload_settings() is True

    assert rig.stats() == {} and rig.a.discarded() == [] and len(rig.a.bands) == 30
    rig.feed(1.0, rpm=2150)
    assert rig.stats(band=1)[0].samples == 2


def test_a_new_band_keeps_the_pause_and_the_offset(processor):
    rig = Rig(processor).settled()
    rig.a.pause()
    config.ignition_tuning.rpm_min = 2800

    rig.a.reload_settings()

    assert rig.a.paused is True and (rig.a.rpm_min, rig.a.rpm_max) == (2800, 3100)


def test_reloading_without_a_band_change_keeps_the_scenarios(processor):
    """Scenario: Settle time changed (no scenario is discarded)."""
    rig = Rig(processor).settled()
    rig.feed(2.0)
    config.ignition_tuning.settle_seconds = 8
    config.ignition_tuning.min_scenario_seconds = 30
    config.ignition_tuning.max_tilt_deg = 5

    assert rig.a.reload_settings() is False

    assert rig.stats()[0].samples == 4
    assert (rig.a.settle_seconds, rig.a.min_scenario_seconds, rig.a.max_tilt_deg) == (8, 30, 5)


def test_the_new_settle_time_is_used_after_the_next_write(processor):
    """Scenario: Settle time changed."""
    rig = Rig(processor).settled()
    config.ignition_tuning.settle_seconds = 8
    rig.a.reload_settings()

    rig.change_offset(1)
    rig.write()

    rig.feed(5.0)
    assert rig.status() == AnalysisStatus.SETTLING
    rig.feed(3.0)
    assert rig.status() == AnalysisStatus.ANALYSING


def test_a_new_tilt_limit_is_used_at_once(processor):
    """Scenario: Tilt limit changed."""
    rig = tilt_rig(processor, Tilt(True, 4.0))
    rig.feed(1.0)
    assert rig.stats() == {}

    config.ignition_tuning.max_tilt_deg = 5
    rig.a.reload_settings()
    rig.feed(4.5)
    assert rig.stats() == {}
    rig.feed(1.5)

    assert rig.stats()[0].samples == 2


# ------------------------------------------------------------------------------- RPM bands

def test_the_default_is_one_band_holding_both_edges(processor):
    """Scenario: Default is one band."""
    a = IgnitionAnalysis(rpm_min=2900, rpm_max=3100, rpm_step=200)

    assert a.bands == [(2900, 3100)]
    assert a.band_of(2900) == 0 and a.band_of(3100) == 0


def test_the_default_configuration_has_one_band(processor):
    assert IgnitionAnalysis().bands == [(2900, 3100)]


def test_several_bands():
    """Scenario: Several bands."""
    bands = rpm_bands(2000, 5000, 200)

    assert len(bands) == 15 and bands[0] == (2000, 2200) and bands[-1] == (4800, 5000)
    assert all(bands[k][1] == bands[k + 1][0] for k in range(len(bands) - 1))


def test_an_edge_belongs_to_the_upper_band():
    """Scenario: Edge belongs to the upper band."""
    bands = rpm_bands(2000, 5000, 200)

    assert band_index(bands, 2200) == 1 and bands[1] == (2200, 2400)
    assert band_index(bands, 2199.9) == 0


def test_the_last_band_includes_the_maximum():
    """Scenario: Last band includes the maximum."""
    bands = rpm_bands(2000, 5000, 200)

    assert band_index(bands, 5000) == len(bands) - 1
    assert band_index(bands, 4999) == len(bands) - 1


def test_the_last_band_is_short_when_the_range_is_not_a_multiple():
    """Scenario: Short last band."""
    bands = rpm_bands(2000, 2500, 200)

    assert bands == [(2000, 2200), (2200, 2400), (2400, 2500)]
    assert band_index(bands, 2500) == 2


def test_a_step_larger_than_the_range_gives_one_band():
    """Scenario: Step larger than the range."""
    assert rpm_bands(3000, 3100, 500) == [(3000, 3100)]


def test_a_single_rpm_range_has_one_band_holding_it():
    """Scenario: Single RPM."""
    bands = rpm_bands(3000, 3000, 200)

    assert len(bands) == 1 and band_index(bands, 3000) == 0
    assert band_index(bands, 3001) is None and band_index(bands, 2999) is None


@pytest.mark.parametrize("rpm", [1900, 1999.9, 5000.1, 5100])
def test_an_rpm_outside_every_band_belongs_to_none(rpm):
    """Scenario: Outside every band."""
    assert band_index(rpm_bands(2000, 5000, 200), rpm) is None


def test_the_analysis_bands_follow_its_range_and_step(processor):
    a = IgnitionAnalysis(rpm_min=2000, rpm_max=5000, rpm_step=200)

    assert len(a.bands) == 15 and a.band_of(4100) == 10 and a.band_of(5100) is None


def test_a_set_in_another_band_of_the_range_is_a_sample(processor):
    """Scenario: Another band of the range."""
    rig = Rig(processor, rpm_min=2000, rpm_max=5000, rpm_step=200).settled()

    rig.feed(1.0, rpm=4100)

    scenario = rig.stats(band=10)[0]
    assert scenario.samples == 2 and (scenario.rpm_min, scenario.rpm_max) == (4000, 4200)
    assert rig.stats(band=0) == {}


def test_a_set_outside_the_whole_range_is_discarded(processor):
    rig = Rig(processor, rpm_min=2000, rpm_max=5000, rpm_step=200).settled()

    rig.feed(1.0, rpm=5100)

    assert rig.a.gears_with_data() == []
    assert rig.status(rpm=5100) == AnalysisStatus.OUT_OF_RANGE


# --------------------------------------------------------------------- scenarios by band

def band_rig(processor, **kwargs):
    return Rig(processor, rpm_min=2000, rpm_max=5000, rpm_step=200, min_scenario_seconds=2, **kwargs).settled()


def test_the_same_offset_in_two_bands_has_separate_scenarios(processor):
    """Scenario: Same offset in two bands."""
    rig = band_rig(processor)
    rig.go_to(1)

    rig.feed(1.0, rpm=3000, map=45)
    rig.feed(1.0, rpm=4100, map=60)

    low, high = rig.stats(band=5)[1], rig.stats(band=10)[1]
    assert (low.samples, high.samples) == (2, 2)
    assert (low.rpm_min, low.rpm_max, high.rpm_min, high.rpm_max) == (3000, 3200, 4000, 4200)
    assert low.map != high.map and low.band == 5 and high.band == 10


def test_a_band_change_does_not_start_settling(processor):
    """Scenario: Band change without settling."""
    rig = band_rig(processor)
    rig.feed(1.0, rpm=3050)

    rig.one(rpm=3250)

    assert rig.stats(band=6)[0].samples == 1
    assert rig.status(rpm=3250) == AnalysisStatus.ANALYSING


def test_a_band_change_ends_the_run(processor):
    """Scenario: Band change ends the run."""
    rig = band_rig(processor, step=0.5)
    rig.feed(2.0, rpm=3050, knock=40)
    rig.feed(2.0, rpm=3250, knock=45)
    rig.feed(2.0, rpm=3050, knock=50)

    first, second = rig.stats(band=5)[0], rig.stats(band=6)[0]
    # 4 samples 0.5 s apart per stretch: 1.5 s inside each one, nothing across the band changes
    assert first.time_s == pytest.approx(3.0) and second.time_s == pytest.approx(1.5)
    assert first.knock == 0 and second.knock == 0


def test_the_bands_holding_data_are_reported_per_gear(processor):
    """Scenario: Bands holding data."""
    rig = band_rig(processor, gears=[4, 5])
    rig.feed(1.0, rpm=3050, gear=5)
    rig.feed(1.0, rpm=4100, gear=4)

    assert rig.a.bands_with_data(5) == [5] and rig.a.bands_with_data(4) == [10]
    assert rig.a.bands_with_data(3) == [] and rig.a.gears_with_data() == [4, 5]


def test_reset_leaves_no_band_with_data(processor):
    """Scenario: Reset (bands)."""
    rig = band_rig(processor)
    rig.feed(1.0, rpm=3050)

    rig.a.reset()

    assert rig.a.bands_with_data(5) == [] and rig.a.gears_with_data() == []


def two_bands_with_two_offsets(processor, **low_high):
    """Offsets 0 and +1 in the bands 3000-3200 (5) and 4000-4200 (10); every scenario has 4 analysed seconds."""
    rig = band_rig(processor, step=0.5)
    rig.feed(2.5, rpm=3050, **low_high.get("low0", {}))
    rig.feed(2.5, rpm=4050, **low_high.get("high0", {}))
    rig.go_to(1)
    rig.feed(2.5, rpm=3050, **low_high.get("low1", {}))
    rig.feed(2.5, rpm=4050, **low_high.get("high1", {}))
    return rig


def test_the_percentage_differences_are_per_band(processor):
    """Scenario: Bands are independent."""
    rig = two_bands_with_two_offsets(
        processor, low0=dict(map=46), low1=dict(map=47), high0=dict(map=60), high1=dict(map=61))

    low, high = rig.stats(band=5), rig.stats(band=10)

    assert low[0].eligible and low[1].eligible and high[0].eligible and high[1].eligible
    assert low[1].diff[Signal.MAP] == pytest.approx(2.17, abs=0.01)
    assert high[1].diff[Signal.MAP] == pytest.approx(1.67, abs=0.01)


def test_each_band_has_its_own_best_scenario(processor):
    """Scenario: One best per band."""
    rig = two_bands_with_two_offsets(
        processor, low0=dict(pulse=100), low1=dict(pulse=110), high0=dict(pulse=120), high1=dict(pulse=105))

    low, high = rig.stats(band=5), rig.stats(band=10)

    assert [o for o, s in low.items() if s.is_best] == [0]
    assert [o for o, s in high.items() if s.is_best] == [1]


def test_a_band_with_one_eligible_scenario_has_no_best(processor):
    rig = band_rig(processor, step=0.5)
    rig.feed(2.5, rpm=3050)
    rig.feed(2.5, rpm=4050)
    rig.go_to(1)
    rig.feed(2.5, rpm=3050)

    assert [o for o, s in rig.stats(band=5).items() if s.is_best] == [0]  # two eligible: a tie goes to offset 0
    assert not any(s.is_best for s in rig.stats(band=10).values())


def test_discarding_in_one_band_leaves_the_other_untouched(processor):
    """Scenario: Other band untouched."""
    rig = two_bands_with_two_offsets(
        processor, low0=dict(pulse=120), low1=dict(pulse=100), high0=dict(pulse=120), high1=dict(pulse=100))
    rig.go_to(2)
    rig.feed(2.5, rpm=3050, pulse=100)
    rig.feed(2.5, rpm=4050, pulse=100)

    assert discard_the_worst(rig, 5, 5) is True

    assert sorted(rig.stats(band=5)) == [1, 2]
    assert sorted(rig.stats(band=10)) == [0, 1, 2]


def test_a_discarded_scenario_keeps_its_band(processor):
    """Scenario: Discarded scenario retained (with its band)."""
    rig = two_bands_with_two_offsets(processor, low0=dict(pulse=120), low1=dict(pulse=100))
    rig.go_to(2)
    rig.feed(2.5, rpm=3050, pulse=100)

    assert discard_the_worst(rig, 5, 5) is True

    [kept] = rig.a.discarded()
    assert (kept.gear, kept.band, kept.offset, kept.discarded) == (5, 5, 0, True)
    assert (kept.rpm_min, kept.rpm_max) == (3000, 3200)
    assert kept.inj_pulse == pytest.approx(1.20) and kept.time_s == pytest.approx(2.0)


def test_returning_to_a_discarded_offset_of_a_band_starts_a_new_scenario(processor):
    """Scenario: Returning to a discarded offset."""
    rig = two_bands_with_two_offsets(processor, low0=dict(pulse=120), low1=dict(pulse=100))
    rig.go_to(2)
    rig.feed(2.5, rpm=3050, pulse=100)
    discard_the_worst(rig, 5, 5)
    rig.go_to(0)

    rig.feed(1.0, rpm=3050)

    assert rig.stats(band=5)[0].samples == 2


def test_the_ready_notification_is_per_band(processor):
    """Scenario: Threshold reached in another band."""
    rig = Rig(processor, rpm_min=2000, rpm_max=5000, rpm_step=200, min_scenario_seconds=2).settled()
    rig.feed(2.5, rpm=3050)
    assert rig.ready == 1

    rig.feed(1.5, rpm=4050)
    assert rig.ready == 1
    rig.feed(1.0, rpm=4050)

    assert rig.ready == 2
    rig.feed(3.0, rpm=3050)
    assert rig.ready == 2
