"""Express on hand-derived workloads: which calls the express car takes, who may board it, the floors it passes, the
direction it takes from the first passenger who may board, and the call it loses with keep on."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes

HIGH4 = {"car": "A", "serves": "HIGH", "low": 4}  # car A serves 0, 4, 5, 6 and 7 of 8 floors


def test_the_express_car_takes_no_call_without_a_passenger_for_its_floors():
    # aaa goes to 2, which A does not serve, so A cannot take the call 0 UP although it ties with B and comes first
    # in car order: B gets it.
    out = run(spec_of(features={"express": HIGH4}), "CALL at=0 name=aaa from=0 to=2")
    assert out == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP B", "0 OPEN B 0 UP",
        "1 BOARD aaa B", "1 CLOSE B 0", "1 DEPART B 0 UP",
        "3 OPEN B 2 NONE", "3 ALIGHT aaa B", "3 CLOSE B 2",
        "END 4", "PASSENGER aaa DONE 3 1 2", "CAR A 0 0 0", "CAR B 2 2 2",
    ]


LOBBY_TRIPS = """
    CALL at=0 name=aaa from=0 to=2
    CALL at=0 name=bbb from=0 to=5
"""
# bbb goes to 5, so A can take the call 0 UP (tie with B at 0, car order). At 1 only bbb may board A; aaa stays,
# and the call loses A as A closes (with keep off by the core, with keep on by the rule of Express). At 2 the call
# can go only to B, which opens at 0 at once and takes aaa at 3. B reaches 2 at 5, A reaches 5 at 6.
LOBBY_OUT = [
    "0 CALL aaa 0 UP", "0 CALL bbb 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
    "1 BOARD bbb A", "1 CLOSE A 0", "1 DEPART A 0 UP",
    "2 ASSIGN 0 UP B", "2 OPEN B 0 UP",
    "3 BOARD aaa B", "3 CLOSE B 0", "3 DEPART B 0 UP",
    "5 OPEN B 2 NONE", "5 ALIGHT aaa B", "5 CLOSE B 2",
    "6 OPEN A 5 NONE", "6 ALIGHT bbb A", "6 CLOSE A 5",
    "END 7", "PASSENGER aaa DONE 5 3 2", "PASSENGER bbb DONE 6 1 5", "CAR A 5 5 2", "CAR B 2 2 2",
]


def test_only_passengers_for_served_floors_board_the_express_car():
    assert run(spec_of(features={"express": HIGH4}), LOBBY_TRIPS) == LOBBY_OUT


def test_with_keep_the_express_car_loses_a_call_that_nobody_left_may_board():
    assert run(spec_of(keep=True, features={"express": HIGH4}), LOBBY_TRIPS) == LOBBY_OUT


def test_the_direction_none_comes_from_the_first_passenger_who_may_board():
    # A opens at 5 with NONE at 6 to let bbb out. ccc (to 2) and ddd (to 7) arrive at 6: the call 5 DOWN can go only
    # to B, the call 5 UP goes to A (distance 0). In the doors step, A takes the direction of ddd, the first
    # passenger who may board it, as ccc may not. B reaches 5 at 11 and stops for its call in the opposite direction.
    spec = spec_of(features={"express": HIGH4})
    out = run(spec, """
        CALL at=0 name=bbb from=0 to=5
        CALL at=6 name=ccc from=5 to=2
        CALL at=6 name=ddd from=5 to=7
    """)
    assert out == [
        "0 CALL bbb 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD bbb A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "6 OPEN A 5 NONE", "6 ALIGHT bbb A", "6 CALL ccc 5 DOWN", "6 CALL ddd 5 UP", "6 ASSIGN 5 DOWN B",
        "6 ASSIGN 5 UP A", "6 BOARD ddd A", "6 CLOSE A 5", "6 DEPART A 5 UP", "6 DEPART B 0 UP",
        "8 OPEN A 7 NONE", "8 ALIGHT ddd A", "8 CLOSE A 7",
        "11 OPEN B 5 DOWN", "11 BOARD ccc B", "11 CLOSE B 5", "11 DEPART B 5 DOWN",
        "14 OPEN B 2 NONE", "14 ALIGHT ccc B", "14 CLOSE B 2",
        "END 15", "PASSENGER bbb DONE 6 1 5", "PASSENGER ccc DONE 14 5 3", "PASSENGER ddd DONE 8 0 2",
        "CAR A 7 7 3", "CAR B 2 8 2",
    ]


def test_a_car_going_out_of_service_passes_floors_it_does_not_serve():
    # SERVICE (NOW) at 2 while A moves up with bbb (it reached 1 at 2): it would stop at the next floor, but it passes
    # 2 and 3 and stops at 4, the next floor it serves, at 5. bbb alights there, waits again and gets B. A goes out
    # when it closes at 5 and comes back at 8.
    spec = spec_of(features={"service": {"mode": "NOW"}, "express": HIGH4})
    out = run(spec, """
        CALL at=0 name=bbb from=0 to=6
        SERVICE at=2 car=A ticks=3
    """)
    assert out == [
        "0 CALL bbb 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD bbb A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "2 SERVICE A",
        "5 OPEN A 4 NONE", "5 ALIGHT bbb A", "5 CALL bbb 4 UP", "5 ASSIGN 4 UP B", "5 CLOSE A 4", "5 OUT A 4",
        "5 DEPART B 0 UP",
        "8 BACK A",
        "9 OPEN B 4 UP", "9 BOARD bbb B", "9 CLOSE B 4", "9 DEPART B 4 UP",
        "11 OPEN B 6 NONE", "11 ALIGHT bbb B", "11 CLOSE B 6",
        "END 12", "PASSENGER bbb DONE 11 5 6", "CAR A 4 4 2 3", "CAR B 6 6 2 0",
    ]


def test_the_last_car_with_odd_floors():
    # Three cars: the express car is C, at 6, serving 0, 1, 3, 5 and 7. It cannot take the call of floor 6 (A and B
    # tie at distance 6: A), but it takes the call of floor 5 (distance 1) for a passenger to the lobby.
    spec = spec_of(cars=3, starts=(0, 0, 6), features={"express": {"car": "LAST", "serves": "ODD", "low": 2}})
    out = run(spec, """
        CALL at=0 name=aaa from=6 to=0
        CALL at=0 name=bbb from=5 to=0
    """)
    assert out[:4] == ["0 CALL aaa 6 DOWN", "0 CALL bbb 5 DOWN", "0 ASSIGN 6 DOWN A", "0 ASSIGN 5 DOWN C"]


def test_express_smoke_and_witnesses():
    smoke(["express", "patience", "service", "weights"], n_specs=8, n_workloads=10)
    found = witnessed_changes("express", n_specs=6)
    assert found.get("add", 0) >= 5, found
    assert found.get("The express car is", 0) >= 5, found  # the change of the car
    assert found.get("The express car", 0) >= 10, found  # the changes of the floors it serves
