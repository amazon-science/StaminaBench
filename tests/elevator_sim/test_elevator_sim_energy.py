"""Energy on hand-derived workloads: the recent energy of the group and of a car, the cars before in car order, and
the cars with riders under EMPTY."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes


def energy_spec(scope, hold, start=3, budget=2, window=4, **core):
    return spec_of(features={"energy": {"start": start, "budget": budget, "window": window, "scope": scope,
                                        "hold": hold}}, **core)


TWO_TRIPS = """
    CALL at=0 name=aaa from=0 to=2
    CALL at=0 name=bbb from=7 to=5
"""


def test_the_group_budget_keeps_the_second_car_waiting():
    # A at 0 and B at 7 open at once for their calls at 0 (opening is not departing). At 1 A departs first in car
    # order (recent energy 0) and uses 3; B would depart, and the recent energy of the group, 3, is more than 2: ECO.
    # The used energy: 3 at tick 1, 1 at 2 and 1 at 3 (A reaches 1 and 2). With a window of 4 ticks, at 2 the
    # recent energy is 4, at 3 and 4 it is 5, and at 5 (ticks 2 to 5) it is 2: B departs at 5.
    out = run(energy_spec("GROUP", "ALL", starts=(0, 7, 0)), TWO_TRIPS)
    assert out == [
        "0 CALL aaa 0 UP", "0 CALL bbb 7 DOWN", "0 ASSIGN 0 UP A", "0 ASSIGN 7 DOWN B", "0 OPEN A 0 UP",
        "0 OPEN B 7 DOWN",
        "1 BOARD aaa A", "1 CLOSE A 0", "1 BOARD bbb B", "1 CLOSE B 7", "1 DEPART A 0 UP", "1 ECO B 7",
        "2 ECO B 7",
        "3 OPEN A 2 NONE", "3 ALIGHT aaa A", "3 CLOSE A 2", "3 ECO B 7",
        "4 ECO B 7",
        "5 DEPART B 7 DOWN",
        "7 OPEN B 5 NONE", "7 ALIGHT bbb B", "7 CLOSE B 5",
        "END 8", "PASSENGER aaa DONE 3 1 2", "PASSENGER bbb DONE 7 1 6", "CAR A 2 2 2 5", "CAR B 5 2 2 5",
        "ENERGY 10 4",
    ]


def test_the_car_budget_counts_only_the_car_itself():
    # With scope CAR, the recent energy of B is its own, 0, so both depart at 1 and arrive at 3.
    out = run(energy_spec("CAR", "ALL", starts=(0, 7, 0)), TWO_TRIPS)
    assert out[6:] == [
        "1 BOARD aaa A", "1 CLOSE A 0", "1 BOARD bbb B", "1 CLOSE B 7", "1 DEPART A 0 UP", "1 DEPART B 7 DOWN",
        "3 OPEN A 2 NONE", "3 ALIGHT aaa A", "3 OPEN B 5 NONE", "3 ALIGHT bbb B", "3 CLOSE A 2", "3 CLOSE B 5",
        "END 4", "PASSENGER aaa DONE 3 1 2", "PASSENGER bbb DONE 3 1 2", "CAR A 2 2 2 5", "CAR B 5 2 2 5",
        "ENERGY 10 0",
    ]


EMPTY_TRIPS = """
    CALL at=0 name=aaa from=0 to=3
    CALL at=1 name=bbb from=5 to=0
"""


def test_empty_holds_only_cars_without_riders():
    # Window 3 (ticks t - 2 to t). A departs at 1 with aaa (3 units); B at 4 got the call 5 DOWN at 1 (distance 1)
    # and has no riders: held at 1 (3), 2 (3 + 1), 3 (3 + 1 + 1) and 4 (1 + 1 + 1), and departs at 5 (ticks 3 to 5:
    # 1 + 1). At 6 it has bbb on board, so EMPTY lets it depart although its recent energy is 1 + 3 + 1 = 5.
    out = run(energy_spec("GROUP", "EMPTY", window=3, starts=(0, 4, 0)), EMPTY_TRIPS)
    assert out == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 CALL bbb 5 DOWN", "1 ASSIGN 5 DOWN B", "1 BOARD aaa A", "1 CLOSE A 0", "1 DEPART A 0 UP", "1 ECO B 4",
        "2 ECO B 4",
        "3 ECO B 4",
        "4 OPEN A 3 NONE", "4 ALIGHT aaa A", "4 CLOSE A 3", "4 ECO B 4",
        "5 DEPART B 4 UP",
        "6 OPEN B 5 DOWN", "6 BOARD bbb B", "6 CLOSE B 5", "6 DEPART B 5 DOWN",
        "11 OPEN B 0 NONE", "11 ALIGHT bbb B", "11 CLOSE B 0",
        "END 12", "PASSENGER aaa DONE 4 1 3", "PASSENGER bbb DONE 11 5 5", "CAR A 3 3 2 6", "CAR B 0 6 2 12",
        "ENERGY 18 4",
    ]
    # With ALL, B is held at 6 with bbb (5 units) and at 7 (ticks 5 to 7: 3 + 1), and departs at 8 (1).
    out = run(energy_spec("GROUP", "ALL", window=3, starts=(0, 4, 0)), EMPTY_TRIPS)
    assert [line for line in out if line.startswith(("6 ", "7 ", "8 "))] == [
        "6 OPEN B 5 DOWN", "6 BOARD bbb B", "6 CLOSE B 5", "6 ECO B 5", "7 ECO B 5", "8 DEPART B 5 DOWN"]


def test_energy_smoke_and_witnesses():
    smoke(["energy", "patience", "service", "weights"], n_specs=8, n_workloads=10)
    found = witnessed_changes("energy", n_specs=8)
    assert found.get("add", 0) >= 7, found
    assert found.get("The budget of recent energy", 0) >= 8, found  # the scope, one per spec
    assert found.get("A car with riders can", 0) + found.get("A car with riders is", 0) >= 4, found  # the hold
