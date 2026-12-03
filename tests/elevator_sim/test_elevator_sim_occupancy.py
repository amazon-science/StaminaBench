"""Occupancy (occupancy), on hand-derived workloads."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes

# Capacity 4, A at 0 and B at 7. 0 OPEN A 0 UP; 1 BOARD aaa A, BOARD bbb A, CLOSE, DEPART A 0 UP; 2 ccc calls at 5
# DOWN and B departs from 7; 4 OPEN A 3 UP (aaa alights), OPEN B 5 DOWN, BOARD ccc B, both close and depart; 6 OPEN
# A 5 NONE (bbb alights), CLOSE; 9 OPEN B 0 NONE (ccc alights), CLOSE; END 10. The states and riders at the tally
# steps of ticks 0 to 9:
#   A: OPEN 0, MOVING 2, MOVING 2, MOVING 2, MOVING 1, MOVING 1, IDLE 0, IDLE 0, IDLE 0, IDLE 0
#   B: IDLE 0, IDLE 0, MOVING 0, MOVING 0, MOVING 1, MOVING 1, MOVING 1, MOVING 1, MOVING 1, IDLE 0
# The total riders: 0, 2, 2, 2, 2, 2, 1, 1, 1, 0.
CORE = """
    CALL at=0 name=aaa from=0 to=3
    CALL at=0 name=bbb from=0 to=5
    CALL at=2 name=ccc from=5 to=0
"""


def lines(out):
    return [line for line in out if line.startswith(("OCCUPANCY ", "BUSIEST "))]


def occupancy(states, peak, **core):
    return spec_of(starts=(0, 7, 0), **core, features={"occupancy": {"states": states, "peak": peak}})


def test_every_tick_and_the_first_busiest_tick():
    # ALL: A has 0 riders at ticks 0, 6, 7, 8, 9, 1 at 4 and 5, 2 at 1, 2 and 3; B 0 at 0 to 3 and 9, 1 at 4 to 8.
    # Five counts each, for 0 to 4 riders. The most riders are 2, first at tick 1.
    assert lines(run(occupancy("ALL", "FIRST"), CORE)) == [
        "OCCUPANCY A 5 2 3 0 0", "OCCUPANCY B 5 5 0 0 0", "BUSIEST 1 2"]


def test_moving_ticks_and_the_last_busiest_tick():
    # MOVING: A counts only ticks 1 to 5 (2, 2, 2, 1, 1 riders), B only ticks 2 to 8 (0, 0, 1, 1, 1, 1, 1). The
    # busiest tick is the last tally step with 2 total riders, whatever the state of the cars: tick 5.
    assert lines(run(occupancy("MOVING", "LAST"), CORE)) == [
        "OCCUPANCY A 0 2 3 0 0", "OCCUPANCY B 2 5 0 0 0", "BUSIEST 5 2"]


def test_counts_follow_the_capacity():
    # With capacity 2 the counts are for 0 to 2 riders; the run is the same, as A never has more than 2 riders.
    assert lines(run(occupancy("ALL", "FIRST", capacity=2), CORE)) == [
        "OCCUPANCY A 5 2 3", "OCCUPANCY B 5 5 0", "BUSIEST 1 2"]


def test_a_group_counts_by_its_riders_count():
    # Capacity 3. aaa is a group of 2: 0 OPEN A 0 UP; 1 BOARD aaa A and A departs; it reaches 1 at tick 2 and opens
    # at 2 at tick 3, where aaa alights and A closes; END 4. A: OPEN 0 at tick 0, MOVING 2 at ticks 1 and 2, IDLE 0
    # at 3; B is IDLE with 0 riders at every tally step. The total riders are 2 at ticks 1 and 2.
    spec = spec_of(starts=(0, 7, 0), capacity=3, features={"groups": {"mode": "SKIP"},
                                                           "occupancy": {"states": "ALL", "peak": "FIRST"}})
    workload = "CALL at=0 name=aaa from=0 to=2 group=2"
    assert lines(run(spec, workload)) == ["OCCUPANCY A 2 0 2 0", "OCCUPANCY B 4 0 0 0", "BUSIEST 1 2"]
    spec = spec.with_param("occupancy", "states", "MOVING").with_param("occupancy", "peak", "LAST")
    assert lines(run(spec, workload)) == ["OCCUPANCY A 0 0 2 0", "OCCUPANCY B 0 0 0 0", "BUSIEST 2 2"]


def test_no_rider_means_no_busiest_tick():
    # aaa (patience 1) calls at 6 UP; B gets the call and departs at tick 0; aaa gives up in the tally step of tick 0;
    # B halts at 6 at tick 1; END 2. Nobody ever rides: there is no busiest tick. ALL: A IDLE at ticks 0 and 1, B
    # MOVING at 0 and IDLE at 1. MOVING: only B at tick 0.
    spec = spec_of(starts=(0, 7, 0), features={"patience": {"limit": 9, "counts": "ALL"},
                                               "occupancy": {"states": "ALL", "peak": "LAST"}})
    workload = "CALL at=0 name=aaa from=6 to=7 patience=1"
    assert lines(run(spec, workload)) == ["OCCUPANCY A 2 0 0 0 0", "OCCUPANCY B 2 0 0 0 0", "BUSIEST - 0"]
    spec = spec.with_param("occupancy", "states", "MOVING")
    assert lines(run(spec, workload)) == ["OCCUPANCY A 0 0 0 0 0", "OCCUPANCY B 1 0 0 0 0", "BUSIEST - 0"]


def test_a_broken_moving_car_is_not_moving():
    # A reaches floor 1 in the motion step of tick 2 and goes on toward 2, which it would reach at tick 3; the BREAK
    # takes effect after it, in the commands step of tick 2, for 2 ticks. A is BROKEN with aaa and bbb at the tally
    # steps of ticks 2 and 3 and is repaired at the start of the commands step of tick 4, MOVING again. It reaches 2
    # at tick 3 + 2 = 5 and goes on, opens at 3 at tick 6 (aaa alights) and departs again, goes on at 4 at tick 7
    # and opens at 5 at tick 8 (bbb alights). MOVING at the tally steps: ticks 1 (2 riders), 4 (2), 5 (2), 6 (1) and
    # 7 (1); the broken ticks count in none of the counts.
    spec = spec_of(starts=(0, 7, 0), features={"breakdowns": {"calls": "KEEP"},
                                               "occupancy": {"states": "MOVING", "peak": "FIRST"}})
    workload = CORE.strip() + "\nBREAK at=2 car=A ticks=2"
    out = run(spec, workload)
    assert "2 BROKEN A" in out and "4 REPAIRED A" in out and "6 OPEN A 3 UP" in out
    assert lines(out)[0] == "OCCUPANCY A 0 2 3 0 0"
    # With ALL, the broken ticks count too: A has 0 riders at ticks 0, 8 and 9, 1 at 6 and 7, and 2 at 1 to 5. B
    # (departs at 2, opens at 5 at tick 4 where ccc boards, opens at 0 at tick 9; END 10) has 0 riders at ticks 0 to
    # 3 and 9, and 1 at 4 to 8. The total riders are 3 at ticks 4 and 5, first at tick 4.
    assert lines(run(spec.with_param("occupancy", "states", "ALL"), workload)) == [
        "OCCUPANCY A 3 2 5 0 0", "OCCUPANCY B 5 5 0 0 0", "BUSIEST 4 3"]


def test_occupancy_smoke_and_witnesses():
    smoke(["occupancy", "patience", "service", "weights", "groups", "wheelchair", "breakdowns"], n_specs=6,
          n_workloads=10)
    found = witnessed_changes("occupancy", n_specs=6)
    assert found.get("add", 0) >= 5, found
    for key in ("The `OCCUPANCY` lines", "The busiest tick of the `BUSIEST` line is"):
        assert found.get(key, 0) >= 5, found
