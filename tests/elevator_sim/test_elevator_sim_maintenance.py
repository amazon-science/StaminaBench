"""Maintenance on hand-derived workloads."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes


def maint(first, ticks, where, pick, period=25):
    return {"maintenance": {"first": first, "period": period, "ticks": ticks, "where": where, "pick": pick}}


def test_here_the_due_car_delivers_its_rider_first():
    # At tick 3, the first due tick (k = 0), car A becomes due while it carries aaa. It delivers aaa at 5 and, idle
    # with no riders, goes into maintenance there in the departure step of tick 6; it ends at 6 + 2 = 8.
    spec = spec_of(starts=(0, 7, 0), features=maint(3, 2, "HERE", "TURN"))
    out = run(spec, "CALL at=0 name=aaa from=0 to=5")
    assert out == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "3 DUE A",
        "6 OPEN A 5 NONE", "6 ALIGHT aaa A", "6 CLOSE A 5", "6 MAINT A 5",
        "8 MAINT_END A",
        "END 9", "PASSENGER aaa DONE 6 1 5", "CAR A 5 5 2 2", "CAR B 7 0 0 0",
    ]


def test_lobby_the_due_car_drops_its_call_and_goes_down():
    # A stops at 6 at tick 2 for the call (6, DOWN) and opens with DOWN; then A becomes due: the call loses it and goes
    # to B, and aaa may not board A. A closes, and as the lobby is now its stop it departs down; it halts at 0 at tick 8
    # and goes into maintenance, which ends at 8 + 3 = 11. B fetches aaa.
    spec = spec_of(starts=(4, 0, 0), features=maint(2, 3, "LOBBY", "TURN"))
    out = run(spec, "CALL at=0 name=aaa from=6 to=1")
    assert out == [
        "0 CALL aaa 6 DOWN", "0 ASSIGN 6 DOWN A", "0 DEPART A 4 UP",
        "2 OPEN A 6 DOWN", "2 DUE A", "2 ASSIGN 6 DOWN B", "2 CLOSE A 6", "2 DEPART A 6 DOWN", "2 DEPART B 0 UP",
        "8 HALT A 0", "8 OPEN B 6 DOWN", "8 BOARD aaa B", "8 CLOSE B 6", "8 MAINT A 0", "8 DEPART B 6 DOWN",
        "11 MAINT_END A",
        "13 OPEN B 1 NONE", "13 ALIGHT aaa B", "13 CLOSE B 1",
        "END 14", "PASSENGER aaa DONE 13 8 5", "CAR A 0 8 1 3", "CAR B 1 11 2 0",
    ]


def _worn_run(pick):
    spec = spec_of(policy="LEAST", features=maint(4, 2, "HERE", pick))
    return run(spec, """
        CALL at=0 name=aaa from=0 to=2
        CALL at=0 name=bbb from=5 to=6
    """)


def test_worn_picks_the_car_that_travelled_most():
    # LEAST gives (0, UP) to A and (5, UP) to B. At tick 4, A has reached 2 floors and B 4, so B becomes due: its call
    # goes to A. B halts at 5 at tick 5 (no work) and goes into maintenance there, although bbb waits at 5.
    assert _worn_run("WORN") == [
        "0 CALL aaa 0 UP", "0 CALL bbb 5 UP", "0 ASSIGN 0 UP A", "0 ASSIGN 5 UP B", "0 OPEN A 0 UP",
        "0 DEPART B 0 UP",
        "1 BOARD aaa A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "3 OPEN A 2 NONE", "3 ALIGHT aaa A", "3 CLOSE A 2",
        "4 DUE B", "4 ASSIGN 5 UP A", "4 DEPART A 2 UP",
        "5 HALT B 5", "5 MAINT B 5",
        "7 OPEN A 5 UP", "7 MAINT_END B", "7 BOARD bbb A", "7 CLOSE A 5", "7 DEPART A 5 UP",
        "8 OPEN A 6 NONE", "8 ALIGHT bbb A", "8 CLOSE A 6",
        "END 9", "PASSENGER aaa DONE 3 1 2", "PASSENGER bbb DONE 8 7 1", "CAR A 6 6 4 0", "CAR B 5 5 0 2",
    ]


def test_turn_picks_car_a_first():
    # With TURN the first due tick picks car A, which is idle at 2 with no riders and goes into maintenance at once.
    out = _worn_run("TURN")
    assert "4 DUE A" in out and "4 MAINT A 2" in out


def test_maintenance_smoke_and_witnesses():
    smoke(["maintenance"], n_specs=6, n_workloads=10)
    smoke(["patience", "service", "breakdowns", "fire", "independent", "maintenance", "weights"], n_specs=6,
          n_workloads=10, seed=1)
    found = witnessed_changes("maintenance", n_specs=5)
    assert found.get("add", 0) >= 4 and sum(v for k, v in found.items() if k != "add") >= 12, found
