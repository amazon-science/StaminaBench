"""Independent service on hand-derived workloads."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    INDEP at=0 car=A
    CALL at=1 name=aaa from=0 to=3
    CALL at=1 name=bbb from=0 to=5
    INDEP at=9 car=A
"""


def test_all_the_idle_car_waits_open_and_takes_everyone():
    # A enters independent service at 0 and, idle with no riders, opens at 0 with NONE in the departure step. Its open
    # tick runs out in the doors step of tick 0, but with no riders it stays open with 1 open tick. The call (0, UP)
    # goes to B at tick 1 (A cannot take it), but in the doors step A takes the direction of aaa and both board: the
    # call goes off, and A, with riders and 0 open ticks, closes. At 5 its last rider alights and it waits open again
    # until INDEP OFF at 9, when it closes in the doors step.
    spec = spec_of(starts=(0, 7, 0), features={"independent": {"board": "ALL"}})
    assert run(spec, WORKLOAD) == [
        "0 INDEP A ON", "0 OPEN A 0 NONE",
        "1 CALL aaa 0 UP", "1 CALL bbb 0 UP", "1 ASSIGN 0 UP B", "1 BOARD aaa A", "1 BOARD bbb A", "1 CLOSE A 0",
        "1 DEPART A 0 UP",
        "4 OPEN A 3 UP", "4 ALIGHT aaa A", "4 CLOSE A 3", "4 DEPART A 3 UP",
        "6 OPEN A 5 NONE", "6 ALIGHT bbb A",
        "9 INDEP A OFF", "9 CLOSE A 5",
        "END 10", "PASSENGER aaa DONE 4 0 3", "PASSENGER bbb DONE 6 0 5", "CAR A 5 5 3 2", "CAR B 7 0 0 0",
    ]


def test_one_a_single_rider_at_a_time():
    # With ONE only aaa boards A at tick 1 (bbb does not fit once A has a rider), so the call stays on with B, which
    # departs and fetches bbb. A opens at 3 with NONE and waits there until INDEP OFF.
    spec = spec_of(starts=(0, 7, 0), features={"independent": {"board": "ONE"}})
    assert run(spec, WORKLOAD) == [
        "0 INDEP A ON", "0 OPEN A 0 NONE",
        "1 CALL aaa 0 UP", "1 CALL bbb 0 UP", "1 ASSIGN 0 UP B", "1 BOARD aaa A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "1 DEPART B 7 DOWN",
        "4 OPEN A 3 NONE", "4 ALIGHT aaa A",
        "8 OPEN B 0 UP", "8 BOARD bbb B", "8 CLOSE B 0", "8 DEPART B 0 UP",
        "9 INDEP A OFF", "9 CLOSE A 3",
        "13 OPEN B 5 NONE", "13 ALIGHT bbb B", "13 CLOSE B 5",
        "END 14", "PASSENGER aaa DONE 4 0 3", "PASSENGER bbb DONE 13 7 5", "CAR A 3 3 2 1", "CAR B 5 12 2 0",
    ]


def test_independent_car_passes_hall_calls_with_stop_any():
    # With stop_any, a car with room and work beyond stops for bbb's call at 3 in its direction; the independent A
    # does not, as no rider of it goes to 3. B, which got bbb's call, serves it.
    spec = spec_of(starts=(0, 7, 0), stop_any=True, features={"independent": {"board": "ALL"}})
    out = run(spec, """
        INDEP at=0 car=A
        CALL at=0 name=aaa from=0 to=5
        CALL at=2 name=bbb from=3 to=6
        INDEP at=8 car=A
    """)
    assert out == [
        "0 INDEP A ON", "0 CALL aaa 0 UP", "0 ASSIGN 0 UP B", "0 OPEN A 0 NONE", "0 DEPART B 7 DOWN",
        "1 BOARD aaa A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "2 HALT B 5", "2 CALL bbb 3 UP", "2 ASSIGN 3 UP B", "2 DEPART B 5 DOWN",
        "4 OPEN B 3 UP", "4 BOARD bbb B", "4 CLOSE B 3", "4 DEPART B 3 UP",
        "6 OPEN A 5 NONE", "6 ALIGHT aaa A",
        "7 OPEN B 6 NONE", "7 ALIGHT bbb B", "7 CLOSE B 6",
        "8 INDEP A OFF", "8 CLOSE A 5",
        "END 9", "PASSENGER aaa DONE 6 1 5", "PASSENGER bbb DONE 7 2 3", "CAR A 5 5 2 1", "CAR B 6 7 2 0",
    ]


def test_indep_failed():
    spec = spec_of(features={"independent": {"board": "ALL"}})
    assert run(spec, "INDEP at=0 car=C") == ["0 INDEP_FAILED C", "END 1", "CAR A 0 0 0 0", "CAR B 0 0 0 0"]


def test_independent_smoke_and_witnesses():
    smoke(["independent"], n_specs=6, n_workloads=10)
    smoke(["patience", "service", "fire", "independent", "weights"], n_specs=6, n_workloads=10, seed=1)
    found = witnessed_changes("independent", n_specs=5)
    assert found.get("add", 0) >= 4 and sum(v for k, v in found.items() if k != "add") >= 4, found
