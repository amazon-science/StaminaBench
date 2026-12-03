"""Zones on hand-derived workloads: the zones of 2 and 3 cars in both orders, STRICT and PREFER, and the floors of the
zone of the express car that it cannot take."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes


def zones_spec(mode, order="UP", **core):
    return spec_of(features={"zones": {"mode": mode, "order": order}}, **core)


def test_strict_gives_the_call_to_the_car_of_its_zone():
    # 8 floors, 2 cars, UP: A has 0 and 1 to 3, B has 0 and 4 to 7. Both cars are at 0, but floor 5 is only in the
    # zone of B. B reaches 5 at 5 and stops for its call in the opposite direction.
    out = run(zones_spec("STRICT"), "CALL at=0 name=aaa from=5 to=0")
    assert out == [
        "0 CALL aaa 5 DOWN", "0 ASSIGN 5 DOWN B", "0 DEPART B 0 UP",
        "5 OPEN B 5 DOWN", "5 BOARD aaa B", "5 CLOSE B 5", "5 DEPART B 5 DOWN",
        "10 OPEN B 0 NONE", "10 ALIGHT aaa B", "10 CLOSE B 0",
        "END 11", "PASSENGER aaa DONE 10 5 5", "CAR A 0 0 0", "CAR B 0 10 2",
    ]


def test_three_cars_from_the_top_down():
    # 8 floors, 3 cars, DOWN: parts of 2 floors from the bottom, [1, 2], [3, 4], [5, 6], and the highest part gets
    # floor 7 too; A gets the highest part, B the next one down, C the lowest. The lobby call goes to A, nearest by
    # car order among all cars.
    spec = zones_spec("STRICT", "DOWN", cars=3)
    out = run(spec, """
        CALL at=0 name=aaa from=2 to=0
        CALL at=0 name=bbb from=7 to=0
        CALL at=0 name=ccc from=4 to=0
        CALL at=0 name=ddd from=0 to=3
    """)
    assert out[4:8] == ["0 ASSIGN 2 DOWN C", "0 ASSIGN 7 DOWN A", "0 ASSIGN 4 DOWN B", "0 ASSIGN 0 UP A"]


PREFER_TRIPS = """
    CALL at=0 name=aaa from=7 to=0
    CALL at=1 name=bbb from=5 to=0
"""


def test_prefer_takes_any_car_when_no_car_of_the_zone_is_idle():
    # A starts at 6, B at 0. The call 7 DOWN goes to B, the only car of its zone, which is idle. At 1, B, the only
    # car whose zone holds 5, is moving, so the policy picks among all cars: A at 6 is nearer (1) than B at 1 (4).
    spec = zones_spec("PREFER", starts=(6, 0, 0))
    out = run(spec, PREFER_TRIPS)
    assert out == [
        "0 CALL aaa 7 DOWN", "0 ASSIGN 7 DOWN B", "0 DEPART B 0 UP",
        "1 CALL bbb 5 DOWN", "1 ASSIGN 5 DOWN A", "1 DEPART A 6 DOWN",
        "2 OPEN A 5 DOWN", "2 BOARD bbb A", "2 CLOSE A 5", "2 DEPART A 5 DOWN",
        "7 OPEN A 0 NONE", "7 ALIGHT bbb A", "7 OPEN B 7 DOWN", "7 CLOSE A 0", "7 BOARD aaa B", "7 CLOSE B 7",
        "7 DEPART B 7 DOWN",
        "14 OPEN B 0 NONE", "14 ALIGHT aaa B", "14 CLOSE B 0",
        "END 15", "PASSENGER aaa DONE 14 7 7", "PASSENGER bbb DONE 7 1 5", "CAR A 0 6 2", "CAR B 0 14 2",
    ]
    # STRICT gives the call 5 DOWN to B, moving or not.
    assert "1 ASSIGN 5 DOWN B" in run(zones_spec("STRICT", starts=(6, 0, 0)), PREFER_TRIPS)


def test_the_express_car_leaves_the_calls_it_cannot_take_to_every_zone():
    # The express car is B, the last car, serving 0 and 5 to 7; zones UP: A has 1 to 3, B has 4 to 7. The call 6
    # DOWN of aaa (to 2) is in the zone of B, which cannot take it by the rules of Express, so it counts as in every
    # zone and goes to A. The call 6 UP of bbb (to 7) can go to B, and only to B. The call 4 DOWN of ccc is in the
    # zone of B, which does not serve 4: A.
    spec = spec_of(features={"express": {"car": "LAST", "serves": "HIGH", "low": 5},
                             "zones": {"mode": "STRICT", "order": "UP"}})
    out = run(spec, """
        CALL at=0 name=aaa from=6 to=2
        CALL at=0 name=bbb from=6 to=7
        CALL at=0 name=ccc from=4 to=0
    """)
    assert out[3:6] == ["0 ASSIGN 6 DOWN A", "0 ASSIGN 6 UP B", "0 ASSIGN 4 DOWN A"]


def test_zones_smoke_and_witnesses():
    smoke(["zones", "express", "patience", "service", "weights"], n_specs=8, n_workloads=10)
    found = witnessed_changes("zones", n_specs=6)
    assert found.get("add", 0) >= 5, found
    assert found.get("Car A", 0) >= 5, found  # the order
    assert found.get("A car can", 0) + found.get("A hall call", 0) >= 5, found  # the mode
