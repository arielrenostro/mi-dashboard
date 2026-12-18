## RENAMED Requirements

- FROM: `### Requirement: Scenarios by gear and offset`
- TO: `### Requirement: Scenarios by gear, RPM band and offset`

## ADDED Requirements

### Requirement: RPM bands
The analysed RPM range, from `ignition_tuning.rpm_min` to `ignition_tuning.rpm_max` (defaults 2900 and 3100), SHALL be split into consecutive bands of `ignition_tuning.rpm_step` RPM each (default 200), the first starting at `rpm_min`. The number of bands is the range divided by the step, rounded up, and at least 1. The lower bound of band `k` (counting from 0) is `rpm_min + k * rpm_step`; its upper bound is the lower bound plus `rpm_step`, except that no band goes above `rpm_max`, so the last band is shorter when the range is not a multiple of the step. A band SHALL contain an RPM from its lower bound up to, but not including, its upper bound; the last band SHALL also contain `rpm_max`. An RPM below `rpm_min` or above `rpm_max` belongs to no band. The analysis SHALL provide the list of bands with their bounds. A sample SHALL belong to the band that contains its RPM.

#### Scenario: Default is one band
- **WHEN** `rpm_min` is 2900, `rpm_max` is 3100 and `rpm_step` is 200
- **THEN** there is one band, 2900 to 3100, and it contains 2900 and 3100

#### Scenario: Several bands
- **WHEN** `rpm_min` is 2000, `rpm_max` is 5000 and `rpm_step` is 200
- **THEN** there are 15 bands, the first 2000 to 2200 and the last 4800 to 5000

#### Scenario: Edge belongs to the upper band
- **WHEN** the bands start at 2000 with step 200 and RPM is 2200
- **THEN** the sample belongs to the band 2200 to 2400

#### Scenario: Last band includes the maximum
- **WHEN** `rpm_max` is 5000 and RPM is 5000
- **THEN** the sample belongs to the last band

#### Scenario: Short last band
- **WHEN** `rpm_min` is 2000, `rpm_max` is 2500 and `rpm_step` is 200
- **THEN** there are three bands: 2000 to 2200, 2200 to 2400 and 2400 to 2500

#### Scenario: Step larger than the range
- **WHEN** `rpm_min` is 3000, `rpm_max` is 3100 and `rpm_step` is 500
- **THEN** there is one band, 3000 to 3100

#### Scenario: Single RPM
- **WHEN** `rpm_min` and `rpm_max` are both 3000
- **THEN** there is one band and RPM 3000 belongs to it

#### Scenario: Outside every band
- **WHEN** RPM is 1900 or 5100 with the bands 2000 to 5000
- **THEN** the RPM belongs to no band

### Requirement: Discard a scenario
The analysis SHALL be able to discard one given scenario, identified by its gear, RPM band and offset, whether or not it is eligible and whether or not it is the scenario of the current offset. It SHALL discard nothing when no active scenario has that gear, band and offset. Scenarios of other gears, bands and offsets SHALL NOT be affected. Discarding SHALL take the scenario out of the active scenarios, so it no longer takes part in percentage differences or in choosing the best scenario, and the offset and the ignition map are unchanged. A discard SHALL end the continuous run when the discarded scenario was the one being sampled. Sampling at that gear, band and offset afterwards SHALL start a new scenario from zero. The result SHALL tell whether a scenario was discarded.

#### Scenario: Scenario discarded
- **WHEN** gear 5 and one band have scenarios at `0`, `+1` and `+2` and the scenario at `+1` of that gear and band is discarded
- **THEN** the scenarios at `0` and `+2` remain and the one at `+1` is retained among the discarded scenarios

#### Scenario: Not eligible scenario
- **WHEN** a scenario with less than the minimum analysed time is discarded
- **THEN** it is discarded

#### Scenario: Current scenario
- **WHEN** the scenario of the current offset is discarded while it is being sampled
- **THEN** it is discarded, and the next sample at that gear, band and offset starts a new scenario with no analysed time carried over

#### Scenario: No such scenario
- **WHEN** a gear, band and offset with no active scenario are discarded
- **THEN** nothing is discarded and the result says so

#### Scenario: Other gear untouched
- **WHEN** the scenario of gear 4 at `+1` is discarded and gear 5 also has a scenario at `+1` in the same band
- **THEN** the scenario of gear 5 remains

#### Scenario: Other band untouched
- **WHEN** the scenario at `+1` of the band 3000 to 3200 of gear 5 is discarded and the band 4000 to 4200 of gear 5 also has a scenario at `+1`
- **THEN** the scenario of the band 4000 to 4200 remains

#### Scenario: Best recomputed
- **WHEN** the best scenario of a gear and band is discarded
- **THEN** the best scenario of that gear and band is chosen again among the remaining eligible scenarios, and none when fewer than two are eligible

#### Scenario: Returning to a discarded offset
- **WHEN** the scenario of gear 5, one band and `+1` was discarded and samples are later valid at `+1` in that gear and band again
- **THEN** a new scenario for that gear, band and `+1` exists with only the new samples

## REMOVED Requirements

### Requirement: Discard the worst scenario
**Reason**: The screen no longer discards by a fixed rule (the X key is gone); the user chooses the scenario to discard, so the operation that picked the worst eligible scenario has no user left.
**Migration**: Use "Discard a scenario" with the gear, RPM band and offset of the scenario to drop.

## MODIFIED Requirements

### Requirement: Valid sample conditions
A telemetry set SHALL be counted as an analysis sample only when all of these hold: the analysis is not paused; the ignition map is loaded; RPM belongs to an RPM band (see "RPM bands"), that is, it is between `ignition_tuning.rpm_min` and `ignition_tuning.rpm_max` inclusive (defaults 2900 and 3100); GEAR equals one of the gears in `ignition_tuning.gears` (default `[5]`); LAMBDA_LOOP is `1` or `2`; the current offset has settled (see "Settling"); and RPM, GEAR, LAMBDA_LOOP, INJ_PULSE, MAP, PEDAL, LAMBDA, IGN and KNOCK are all present in the set. A set that fails any condition SHALL be discarded and SHALL NOT change any scenario.

#### Scenario: Inside the band
- **WHEN** RPM is 3000, GEAR is 5, LAMBDA_LOOP is 2, the analysis is running and the offset has settled
- **THEN** the set is a sample

#### Scenario: RPM outside the band
- **WHEN** RPM is 3200 with the default range 2900 to 3100
- **THEN** the set is discarded

#### Scenario: Band edges
- **WHEN** RPM is 2900 or 3100 with the default range
- **THEN** the set is a sample

#### Scenario: Another band of the range
- **WHEN** the range is 2000 to 5000 with step 200 and RPM is 4100
- **THEN** the set is a sample of the band 4000 to 4200

#### Scenario: Wrong gear
- **WHEN** the gears are `[5]` and GEAR is 4
- **THEN** the set is discarded

#### Scenario: Second configured gear
- **WHEN** the gears are `[4, 5]`, GEAR is 4 and every other condition holds
- **THEN** the set is a sample

#### Scenario: Gear not configured
- **WHEN** the gears are `[4, 5]` and GEAR is 3
- **THEN** the set is discarded

#### Scenario: Open lambda loop
- **WHEN** LAMBDA_LOOP is `0`
- **THEN** the set is discarded

#### Scenario: Missing signal
- **WHEN** the set has no PEDAL value
- **THEN** the set is discarded

### Requirement: Scenarios by gear, RPM band and offset
Samples SHALL be accumulated in one scenario per gear, RPM band and offset value, created on the first sample with that gear, band and offset. The advance offset is global, so one offset applies to every gear and every band. Returning to a gear, band and offset that already have a scenario SHALL add to the existing scenario. Changing gear, or moving to another RPM band, SHALL NOT start settling: the first set in the new gear or band that satisfies the other conditions is a sample. Scenarios SHALL be presented per gear and band, in ascending order of offset, and the analysis SHALL tell which gears hold at least one scenario and, for a given gear, which bands hold at least one scenario. Reset SHALL discard the scenarios of every gear and band.

#### Scenario: New offset
- **WHEN** the first sample in gear 5 and the band 2900 to 3100 arrives at offset `+1`
- **THEN** a scenario for gear 5, that band and `+1` exists, ordered after the scenario for the same gear and band at `0`

#### Scenario: Return to an offset
- **WHEN** the offset goes `0`, `+1`, `0` and samples in gear 5 and one band are valid at each
- **THEN** that gear and band have two scenarios and the second visit to `0` added to the first

#### Scenario: Same offset in two gears
- **WHEN** valid samples arrive at offset `+1` in gear 4 and in gear 5, in the same band
- **THEN** gear 4 and gear 5 each have their own scenario for `+1`, with separate statistics

#### Scenario: Same offset in two bands
- **WHEN** valid samples arrive at offset `+1` in gear 5 at RPM 3000 and at RPM 4100, with the range 2000 to 5000 and step 200
- **THEN** the bands 3000 to 3200 and 4000 to 4200 each have their own scenario for `+1`, with separate statistics

#### Scenario: Gear change without settling
- **WHEN** the gears are `[4, 5]`, the analysis was sampling in gear 5, the lambda loop stays closed and the next set is in gear 4 inside the range
- **THEN** that set is a sample of gear 4

#### Scenario: Band change without settling
- **WHEN** the analysis was sampling at RPM 3050, the lambda loop stays closed and the next set is at RPM 3250, in the next band
- **THEN** that set is a sample of the next band

#### Scenario: Gears holding data
- **WHEN** only gear 5 has scenarios
- **THEN** gear 5 is reported as holding data and gear 4 is not

#### Scenario: Bands holding data
- **WHEN** gear 5 has scenarios only in the band 3000 to 3200 and gear 4 only in the band 4000 to 4200
- **THEN** gear 5 reports the band 3000 to 3200 and gear 4 reports the band 4000 to 4200

#### Scenario: Reset
- **WHEN** the analysis is reset
- **THEN** no gear and no band has scenarios

### Requirement: Analysed time
The analysed time of a scenario SHALL be the sum of the intervals between consecutive samples of that scenario, where consecutive means at the same gear, RPM band and offset, with no discarded set between them and no more than 1 second apart (a continuous run). The first sample of a run SHALL add no time. Paused, discarded or settling periods SHALL NOT add time.

#### Scenario: Continuous samples
- **WHEN** samples arrive every 0.1 seconds for 10 seconds
- **THEN** the analysed time is 10 seconds (within one sample interval)

#### Scenario: Gap
- **WHEN** two consecutive samples of the scenario are 30 seconds apart
- **THEN** the 30 seconds are not counted

#### Scenario: Discarded set in between
- **WHEN** a set is discarded between two samples
- **THEN** the interval across it is not counted

#### Scenario: Gear change ends the run
- **WHEN** consecutive samples are in gear 5 and then in gear 4 and then in gear 5 again, 0.1 seconds apart
- **THEN** no interval across a gear change is added to any scenario and the knock counter is not compared across it

#### Scenario: Band change ends the run
- **WHEN** consecutive samples are in band 3000 to 3200, then in band 3200 to 3400, then in band 3000 to 3200 again, 0.1 seconds apart
- **THEN** no interval across a band change is added to any scenario and the knock counter is not compared across it

### Requirement: Percentage difference to the best
Within each gear and RPM band, for each of INJ_PULSE, MAP and PEDAL, the best value SHALL be the lowest mean among the eligible scenarios of that gear and band (lower is better for all three). The difference of an eligible scenario SHALL be `(mean - best) / best * 100` in percent, so the best scenario of that sensor shows 0. If the best value is 0, no percentage SHALL be produced for that sensor. Scenarios of different gears, or of different bands, SHALL NOT be compared with each other.

#### Scenario: Difference
- **WHEN** eligible scenarios of one gear and band have mean MAP 46.0 and 47.0
- **THEN** the first shows 0.0 % and the second shows 2.2 %

#### Scenario: Each sensor has its own best
- **WHEN** the lowest MAP belongs to one scenario and the lowest PEDAL to another, in the same gear and band
- **THEN** each sensor's percentages are relative to its own lowest mean

#### Scenario: Gears are independent
- **WHEN** gear 4 has eligible scenarios with mean MAP 60.0 and 61.0 and gear 5 has eligible scenarios with mean MAP 46.0 and 47.0, in the same band
- **THEN** the second scenario of gear 4 shows 1.7 % and the second of gear 5 shows 2.2 %

#### Scenario: Bands are independent
- **WHEN** the band 3000 to 3200 has eligible scenarios with mean MAP 46.0 and 47.0 and the band 4000 to 4200 of the same gear has eligible scenarios with mean MAP 60.0 and 61.0
- **THEN** the second scenario of the first band shows 2.2 % and the second of the other band shows 1.7 %

### Requirement: Best scenario
Within each gear and RPM band, the best scenario SHALL be the eligible scenario with the lowest mean INJ_PULSE. Ties SHALL go to the scenario with the lower offset. A gear and band SHALL have no best scenario unless at least two of its scenarios are eligible. MAP and PEDAL SHALL NOT influence the choice.

#### Scenario: Lowest injection time wins
- **WHEN** two eligible scenarios of one gear and band have mean INJ_PULSE 1.10 and 1.08 ms
- **THEN** the second is the best of that gear and band

#### Scenario: Single eligible scenario
- **WHEN** only one scenario of a gear and band is eligible
- **THEN** that gear and band have no best scenario

#### Scenario: Tie
- **WHEN** offsets `+1` and `+2` of one gear and band have the same lowest mean injection time
- **THEN** `+1` is the best of that gear and band

#### Scenario: One best per gear
- **WHEN** gear 4 and gear 5 each have two eligible scenarios in the same band
- **THEN** each gear has its own best scenario

#### Scenario: One best per band
- **WHEN** two bands of gear 5 each have two eligible scenarios
- **THEN** each band has its own best scenario, and the best offset may differ

### Requirement: Scenario ready notification
When the analysed time of the scenario of the gear and RPM band being sampled and the current offset reaches `ignition_tuning.min_scenario_seconds`, the analysis SHALL notify once. It SHALL notify again for that scenario only if it falls below the threshold (which can only happen after a reset) and reaches it again.

#### Scenario: Threshold reached
- **WHEN** the current scenario goes from 19.9 to 20.0 seconds
- **THEN** one notification is raised

#### Scenario: Beyond the threshold
- **WHEN** the current scenario keeps accumulating after 20 seconds
- **THEN** no further notification is raised

#### Scenario: Threshold reached in the other gear
- **WHEN** the scenario of gear 4 at the current offset reaches 20.0 seconds while gear 5 already passed it
- **THEN** one notification is raised for gear 4

#### Scenario: Threshold reached in another band
- **WHEN** the scenario of the band 4000 to 4200 at the current offset reaches 20.0 seconds while the band 3000 to 3200 already passed it
- **THEN** one notification is raised for the band 4000 to 4200

### Requirement: Discarded scenarios are retained
The analysis SHALL retain every discarded scenario, with the statistics it had when it was discarded and the RPM band it belonged to, until the next reset, and SHALL provide them separately from the active scenarios and flagged as discarded. Retained scenarios SHALL NOT take part in percentage differences, in choosing the best scenario, in the gears and bands holding data or in later discards. Several retained scenarios MAY share a gear, band and offset, when a scenario was discarded and a new one was later created at the same gear, band and offset.

#### Scenario: Discarded scenario retained
- **WHEN** the scenario of gear 5, one band and `0` is discarded
- **THEN** it is absent from the active scenarios and present among the discarded ones with its band, mean injection time and analysed time

#### Scenario: Same key twice
- **WHEN** the scenario of gear 5, one band and `+1` is discarded and a new scenario at the same gear, band and `+1` is later created and discarded
- **THEN** both are retained as discarded scenarios

#### Scenario: Discarded not compared
- **WHEN** a discarded scenario had the lowest mean MAP of its gear and band
- **THEN** the MAP percentage differences of the remaining scenarios are relative to the lowest mean among the active scenarios, and the discarded scenario is not the best scenario

#### Scenario: Cleared by reset
- **WHEN** the analysis is reset
- **THEN** there are no retained discarded scenarios

### Requirement: Settings applied while running
Changes of `ignition_tuning.rpm_min`, `ignition_tuning.rpm_max`, `ignition_tuning.rpm_step`, `ignition_tuning.settle_seconds`, `ignition_tuning.min_scenario_seconds` and `ignition_tuning.max_tilt_deg` made while the app runs SHALL be used from the next telemetry set or query, without restarting the app. A change of `rpm_min`, `rpm_max` or `rpm_step` SHALL discard the scenarios of every gear and band (as a reset of the scenarios does), because scenarios of different bands are not comparable; it SHALL NOT change the offset nor write anything to the ECU. A change of the other settings SHALL NOT discard scenarios.

#### Scenario: Band changed
- **WHEN** scenarios exist and `rpm_max` changes from 3100 to 3200
- **THEN** every scenario is discarded and the set at RPM 3150 is a sample from then on

#### Scenario: Step changed
- **WHEN** scenarios exist and `rpm_step` changes from 200 to 100
- **THEN** every scenario is discarded and the bands are the new ones from then on

#### Scenario: Settle time changed
- **WHEN** `settle_seconds` changes from 5 to 8 and the offset is changed afterwards
- **THEN** the wait after the write is 8 seconds and no scenario was discarded by the change

#### Scenario: Tilt limit changed
- **WHEN** `max_tilt_deg` changes from 3 to 5 and the pitch is 4
- **THEN** the inclination condition holds
