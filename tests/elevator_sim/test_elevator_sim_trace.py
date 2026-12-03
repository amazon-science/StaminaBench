"""Trace (trace), on hand-derived workloads."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes

# The CORE run of test_elevator_sim_carstats.py, with two traces: ticks 3 to 5 and ticks 6 to 8. A opens at 0 in the
# departure step of tick 0 (OPEN at that tally step), closes and departs UP at tick 1 with aaa and bbb, goes on at 1
# and 2, opens at 3 at tick 4 (aaa alights), closes and departs in the same tick, goes on at 4, opens at 5 at tick 6
# (bbb alights, direction NONE) and closes: IDLE from the tally step of tick 6 on. B departs DOWN from 7 at tick 2,
# goes on at 6, opens at 5 at tick 4 (ccc boards), closes and departs in the same tick, goes on at 4, 3, 2 and 1.
CORE = """
    CALL at=0 name=aaa from=0 to=3
    CALL at=0 name=bbb from=0 to=5
    CALL at=2 name=ccc from=5 to=0
    TRACE at=3 ticks=3
    TRACE at=6 ticks=3
"""

# travel 2, dwell 2: A opens at 0 in the departure step of tick 0 with 2 open ticks; aaa boards at tick 1 (1 open
# tick left); A closes at tick 2 and departs with 2 ticks to travel; it reaches 1 at tick 4 and goes on with 2 more
# ticks; it opens at 2 at tick 6 and closes at tick 7; END 8. The second trace, ticks 7 to 11, writes only tick 7.
SLOW = """
    CALL at=0 name=aaa from=0 to=2
    TRACE at=0 ticks=6
    TRACE at=7 ticks=5
"""


def trace_lines(out):
    return [line for line in out if line.split()[1] == "TRACE"]


def core_spec(mode, field):
    return spec_of(starts=(0, 7, 0), features={"trace": {"mode": mode, "field": field}})


def test_every_car_with_the_ticks_left():
    out = run(core_spec("ALL", "LEFT"), CORE)
    # Every moving car reaches its next floor in the next tick (travel 1); an idle car has 0.
    assert trace_lines(out) == [
        "3 TRACE A 2 MOVING UP 2 1", "3 TRACE B 6 MOVING DOWN 0 1",
        "4 TRACE A 3 MOVING UP 1 1", "4 TRACE B 5 MOVING DOWN 1 1",
        "5 TRACE A 4 MOVING UP 1 1", "5 TRACE B 4 MOVING DOWN 1 1",
        "6 TRACE A 5 IDLE NONE 0 0", "6 TRACE B 3 MOVING DOWN 1 1",
        "7 TRACE A 5 IDLE NONE 0 0", "7 TRACE B 2 MOVING DOWN 1 1",
        "8 TRACE A 5 IDLE NONE 0 0", "8 TRACE B 1 MOVING DOWN 1 1",
    ]
    # The lines come at the end of the tick, after its departures.
    tick4 = [line for line in out if line.startswith("4 ")]
    assert tick4[-4:] == ["4 DEPART A 3 UP", "4 DEPART B 5 DOWN", "4 TRACE A 3 MOVING UP 1 1",
                          "4 TRACE B 5 MOVING DOWN 1 1"]


def test_changed_lines_and_the_age_of_the_state():
    # CHANGED: A, idle at 5 from tick 6 on, gets no line at ticks 7 and 8. AGE: A was OPEN at the tally step of
    # tick 0 and MOVING at ticks 1 to 5 (it opens and departs again within tick 4): 3, 4, 5 at ticks 3 to 5; IDLE
    # from tick 6: 1. B was IDLE at ticks 0 and 1 and MOVING from tick 2 on: 2 at tick 3, ..., 7 at tick 8.
    assert trace_lines(run(core_spec("CHANGED", "AGE"), CORE)) == [
        "3 TRACE A 2 MOVING UP 2 3", "3 TRACE B 6 MOVING DOWN 0 2",
        "4 TRACE A 3 MOVING UP 1 4", "4 TRACE B 5 MOVING DOWN 1 3",
        "5 TRACE A 4 MOVING UP 1 5", "5 TRACE B 4 MOVING DOWN 1 4",
        "6 TRACE A 5 IDLE NONE 0 1", "6 TRACE B 3 MOVING DOWN 1 5",
        "7 TRACE B 2 MOVING DOWN 1 6",
        "8 TRACE B 1 MOVING DOWN 1 7",
    ]


def test_open_ticks_and_travel_ticks():
    spec = spec_of(starts=(0, 7, 0), travel=2, dwell=2, features={"trace": {"mode": "ALL", "field": "LEFT"}})
    out = run(spec, SLOW)
    assert "END 8" in out
    assert trace_lines(out) == [
        "0 TRACE A 0 OPEN UP 0 2", "0 TRACE B 7 IDLE NONE 0 0",
        "1 TRACE A 0 OPEN UP 1 1", "1 TRACE B 7 IDLE NONE 0 0",
        "2 TRACE A 0 MOVING UP 1 2", "2 TRACE B 7 IDLE NONE 0 0",
        "3 TRACE A 0 MOVING UP 1 1", "3 TRACE B 7 IDLE NONE 0 0",
        "4 TRACE A 1 MOVING UP 1 2", "4 TRACE B 7 IDLE NONE 0 0",
        "5 TRACE A 1 MOVING UP 1 1", "5 TRACE B 7 IDLE NONE 0 0",
        "7 TRACE A 2 IDLE NONE 0 0", "7 TRACE B 7 IDLE NONE 0 0",
    ]
    # CHANGED: B only at tick 0; A when its riders (tick 1), state (2), floor (4) or state (7) change.
    out = run(spec.with_param("trace", "mode", "CHANGED"), SLOW)
    assert trace_lines(out) == ["0 TRACE A 0 OPEN UP 0 2", "0 TRACE B 7 IDLE NONE 0 0", "1 TRACE A 0 OPEN UP 1 1",
                                "2 TRACE A 0 MOVING UP 1 2", "4 TRACE A 1 MOVING UP 1 2", "7 TRACE A 2 IDLE NONE 0 0"]


def test_opening_and_closing_ticks():
    # Doortime with 2 opening ticks and 1 closing tick: A begins to open at tick 0 (direction NONE, 2 opening ticks,
    # 1 left after the doors step of tick 1); its door is open in the doors step of tick 2 (OPEN A 0 UP, 1 open
    # tick); aaa boards at tick 3, and A begins to close (1 closing tick); it closes and departs at tick 4.
    spec = spec_of(starts=(0, 7, 0), features={"doortime": {"opening": 2, "closing": 1, "reopen": "OFF"},
                                               "trace": {"mode": "CHANGED", "field": "LEFT"}})
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=2
        TRACE at=0 ticks=5
    """)
    assert trace_lines(out) == ["0 TRACE A 0 OPENING NONE 0 2", "0 TRACE B 7 IDLE NONE 0 0",
                                "2 TRACE A 0 OPEN UP 0 1", "3 TRACE A 0 CLOSING UP 1 1", "4 TRACE A 0 MOVING UP 1 1"]


def test_trace_smoke_and_witnesses():
    smoke(["trace", "patience", "service", "weights", "doortime", "breakdowns", "groups"], n_specs=6, n_workloads=10)
    found = witnessed_changes("trace", n_specs=6)
    assert found.get("add", 0) >= 5, found
    for key in ("A traced tick", "The last field of a `TRACE` line is"):
        assert found.get(key, 0) >= 5, found
