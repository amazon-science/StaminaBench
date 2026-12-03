"""A car under recall stops at the recall floor also where Express or VIP would not stop it: the express car at a
floor that it does not serve, and a car with a VIP rider bound for another floor. Every expected line is derived from
the texts of the sections named in the comments."""

from elevator_sim_helpers import run, spec_of

from staminabench.benchmarks.elevator_sim.describe import describe_spec

FIRE_TOP = {"fire": {"floor": "TOP", "riders": "WAIT"}}


def test_express_car_under_recall_stops_at_a_recall_floor_that_it_does_not_serve():
    # Express says that the express car "never stops" at a floor that it does not serve, "whatever the reasons to stop",
    # and Fire that a car under recall stops at the recall floor. The recall floor comes first, as Express and Fire both
    # say. B, the express car, serves 0, 1, 3 and 5; the recall floor is 6. Both cars depart at FIRE and reach 6 at tick
    # 7, where both open and park.
    spec = spec_of(floors=7, starts=(0, 0), features={"express": {"car": "LAST", "serves": "ODD", "low": 2},
                                                       **FIRE_TOP})
    text = describe_spec(spec)
    assert ("But a car under recall stops and opens its door at the recall floor as Fire says, also when the express "
            "car does not serve that floor.") in text
    assert "This holds also for the express car at a floor that it does not serve (see Express)." in text
    out = run(spec, """
        FIRE at=1
        CLEAR at=12
    """)
    assert out[:7] == ["1 FIRE", "1 DEPART A 0 UP", "1 DEPART B 0 UP", "7 OPEN A 6 NONE", "7 RECALL A 6",
                       "7 OPEN B 6 NONE", "7 RECALL B 6"]


def test_car_with_a_vip_rider_under_recall_stops_at_the_recall_floor():
    # The same case with VIP in mode EXPRESS: the recall floor 6 is not vic's destination, and VIP says that such a
    # car stops only for its riders' destinations, but a car under recall stops at the recall floor as Fire says.
    # vic boards A at tick 1; FIRE at tick 2 sends A past 2 (a car under recall does not look at the reasons to stop)
    # to 6, where vic alights and waits again (riders WAIT).
    spec = spec_of(floors=7, starts=(0, 0), features={"vip": {"mode": "EXPRESS"}, **FIRE_TOP})
    text = describe_spec(spec)
    assert ("But a car under recall stops and opens its door at the recall floor as Fire says, also with VIP "
            "riders.") in text
    assert "This holds also for a car with a VIP rider (see VIP)." in text
    out = run(spec, """
        CALL at=0 name=vic from=0 to=2 vip=1
        FIRE at=2
        CLEAR at=12
    """)
    assert out[:11] == ["0 CALL vic 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP", "1 BOARD vic A", "1 CLOSE A 0",
                        "1 DEPART A 0 UP", "2 FIRE", "2 DEPART B 0 UP", "7 OPEN A 6 NONE", "7 ALIGHT vic A",
                        "7 CALL vic 6 DOWN"]
