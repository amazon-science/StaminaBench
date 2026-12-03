"""Earthquake on hand-derived workloads."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_moving_car_stops_and_riders_wait_again():
    # A carries aaa up from 0 (departs at 1). The quake at 2 lasts until 5. A, which reached 1 at 2, stops at the
    # next floor, 2, at 3, opens with NONE, and aaa alights and waits again at 2 (WAIT). No call is assigned and A
    # does not depart during the quake. At 5, QUAKE_END comes before the assignment: 2 UP goes to A, which opens.
    spec = spec_of(starts=(0, 7, 0), features={"earthquake": {"riders": "WAIT", "calls": "DROP"}})
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=5
        QUAKE at=2 ticks=3
    """)
    assert out == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "2 QUAKE 5",
        "3 OPEN A 2 NONE", "3 ALIGHT aaa A", "3 CALL aaa 2 UP", "3 CLOSE A 2",
        "5 QUAKE_END", "5 ASSIGN 2 UP A", "5 OPEN A 2 UP",
        "6 BOARD aaa A", "6 CLOSE A 2", "6 DEPART A 2 UP",
        "9 OPEN A 5 NONE", "9 ALIGHT aaa A", "9 CLOSE A 5",
        "END 10", "PASSENGER aaa DONE 9 4 5", "CAR A 5 5 4", "CAR B 7 0 0", "QUAKETIME 3",
    ]


def test_open_car_riders_escape_and_the_run_ends_before_the_quake_ends():
    # At 4, A is open at 2 (aaa alighted); the QUAKE gives it NONE and bbb escapes at once (LEAVE). B, moving down
    # with ccc, stops at the next floor, 3, at 5, and ccc escapes. Everyone has terminated and both cars are idle
    # at the end check of 7, before the quake would end at the commands step of 7: no QUAKE_END.
    spec = spec_of(starts=(0, 7, 0), dwell=2, features={"earthquake": {"riders": "LEAVE", "calls": "KEEP"}})
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=2
        CALL at=0 name=bbb from=0 to=5
        CALL at=0 name=ccc from=6 to=0
        QUAKE at=4 ticks=3
    """)
    assert out == [
        "0 CALL aaa 0 UP", "0 CALL bbb 0 UP", "0 CALL ccc 6 DOWN", "0 ASSIGN 0 UP A", "0 ASSIGN 6 DOWN B",
        "0 OPEN A 0 UP", "0 DEPART B 7 DOWN",
        "1 OPEN B 6 DOWN", "1 BOARD aaa A", "1 BOARD bbb A", "1 BOARD ccc B",
        "2 CLOSE A 0", "2 CLOSE B 6", "2 DEPART A 0 UP", "2 DEPART B 6 DOWN",
        "4 OPEN A 2 UP", "4 ALIGHT aaa A", "4 QUAKE 7", "4 ESCAPE bbb A",
        "5 OPEN B 3 NONE", "5 ESCAPE ccc B", "5 CLOSE A 2",
        "6 CLOSE B 3",
        "END 7", "PASSENGER aaa DONE 4 1 3", "PASSENGER bbb LEFT 4 1 3", "PASSENGER ccc LEFT 5 1 4",
        "CAR A 2 2 2", "CAR B 3 4 2", "QUAKETIME 3",
    ]


def _calls_run(calls):
    spec = spec_of(starts=(0, 7, 0), keep=True, features={"earthquake": {"riders": "WAIT", "calls": calls}})
    return run(spec, """
        CALL at=0 name=aaa from=5 to=0
        QUAKE at=1 ticks=2
    """)


def test_calls_keep_or_drop():
    # B takes 5 DOWN and departs. The quake at 1 (until 3) stops B at 5 at 2, with NONE; it closes there and, with
    # keep, its call of 5 stays its call. With KEEP, B still has the call after QUAKE_END and opens for it in the
    # departure step of 3; with DROP, the call lost B at the QUAKE command and is assigned again at 3.
    head = ["0 CALL aaa 5 DOWN", "0 ASSIGN 5 DOWN B", "0 DEPART B 7 DOWN", "1 QUAKE 3", "2 OPEN B 5 NONE",
            "2 CLOSE B 5", "3 QUAKE_END"]
    tail = ["3 OPEN B 5 DOWN", "4 BOARD aaa B", "4 CLOSE B 5", "4 DEPART B 5 DOWN",
            "9 OPEN B 0 NONE", "9 ALIGHT aaa B", "9 CLOSE B 0",
            "END 10", "PASSENGER aaa DONE 9 4 5", "CAR A 0 0 0", "CAR B 0 7 3", "QUAKETIME 2"]
    assert _calls_run("KEEP") == head + tail
    assert _calls_run("DROP") == head + ["3 ASSIGN 5 DOWN B"] + tail


def test_smoke():
    smoke(["earthquake"])
    smoke(["earthquake", "fire", "service", "breakdowns", "doortime", "floorclose", "power"], n_specs=10, seed=1)


def test_changes_have_witnesses():
    found = witnessed_changes("earthquake")
    assert found.get("add", 0) >= 8, found
    for key, n in found.items():
        assert n >= 3, (key, found)
    assert len(found) == 3, found
