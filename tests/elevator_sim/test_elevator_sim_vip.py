"""VIP on hand-derived workloads."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes


def vip(mode, **more):
    return dict({"vip": {"mode": mode}}, **more)


def test_first_vip_boards_first():
    # Capacity 1: the VIP bbb boards before aaa although aaa waits before it. aaa is left behind, the call loses A at
    # the close (keep off) and A gets it again at tick 2; A opens at 3 with DOWN (work below) and comes back for aaa.
    spec = spec_of(capacity=1, starts=(0, 7, 0), features=vip("FIRST"))
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=3
        CALL at=0 name=bbb from=0 to=3 vip=1
    """)
    assert out == [
        "0 CALL aaa 0 UP", "0 CALL bbb 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD bbb A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "2 ASSIGN 0 UP A",
        "4 OPEN A 3 DOWN", "4 ALIGHT bbb A", "4 CLOSE A 3", "4 DEPART A 3 DOWN",
        "7 OPEN A 0 UP", "7 BOARD aaa A", "7 CLOSE A 0", "7 DEPART A 0 UP",
        "10 OPEN A 3 NONE", "10 ALIGHT aaa A", "10 CLOSE A 3",
        "END 11", "PASSENGER aaa DONE 10 7 3", "PASSENGER bbb DONE 4 1 3", "CAR A 3 9 4", "CAR B 7 0 0",
        "VIP 1 1 3",
    ]


def test_first_calls_with_a_vip_are_assigned_first():
    # ROUND: the first call assigned in the run goes to A, the next to B. (4, UP) holds the VIP bbb, so it is assigned
    # before (2, UP), whose first passenger has the smaller waiting number.
    spec = spec_of(policy="ROUND", features=vip("FIRST"))
    out = run(spec, """
        CALL at=0 name=aaa from=2 to=5
        CALL at=0 name=bbb from=4 to=6 vip=1
    """)
    assert out[:4] == ["0 CALL aaa 2 UP", "0 CALL bbb 4 UP", "0 ASSIGN 4 UP A", "0 ASSIGN 2 UP B"]


def test_first_with_weights_stop():
    # Load limit 200, STOP: bbb (VIP, 120) tries first and boards; aaa (150) does not fit, so the boarding ends and
    # ccc (40), after aaa in the VIP-first order, does not try.
    spec = spec_of(starts=(0, 7, 0), features=vip("FIRST", weights={"limit": 200, "default": 70, "mode": "STOP"}))
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=3 kg=150
        CALL at=0 name=bbb from=0 to=3 kg=120 vip=1
        CALL at=0 name=ccc from=0 to=3 kg=40
    """)
    assert out[4:7] == ["0 OPEN A 0 UP", "1 BOARD bbb A", "1 CLOSE A 0"]


def test_express_passes_its_call():
    # A takes the VIP vvv from 0 to 5. aaa's call (3, UP) goes to A at tick 1 (nearer than B), but A, with a VIP rider,
    # passes 3 at tick 4 and 4 at tick 5 and stops only at 5, where it opens with DOWN (its call is below). After vvv
    # alighted, A comes back down and stops at 3 at tick 8 for its call in the opposite direction.
    spec = spec_of(starts=(0, 7, 0), features=vip("EXPRESS"))
    out = run(spec, """
        CALL at=0 name=vvv from=0 to=5 vip=1
        CALL at=1 name=aaa from=3 to=4
    """)
    assert out == [
        "0 CALL vvv 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 CALL aaa 3 UP", "1 ASSIGN 3 UP A", "1 BOARD vvv A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "6 OPEN A 5 DOWN", "6 ALIGHT vvv A", "6 CLOSE A 5", "6 DEPART A 5 DOWN",
        "8 OPEN A 3 UP", "8 BOARD aaa A", "8 CLOSE A 3", "8 DEPART A 3 UP",
        "9 OPEN A 4 NONE", "9 ALIGHT aaa A", "9 CLOSE A 4",
        "END 10", "PASSENGER vvv DONE 6 1 5", "PASSENGER aaa DONE 9 7 1", "CAR A 4 8 4", "CAR B 7 0 0",
        "VIP 1 1 5",
    ]


def test_express_and_a_car_going_out_of_service():
    # The VIP aaa rides A when SERVICE (NOW) comes at tick 2: A still stops at the next floor, 2, and all riders
    # alight; then the run is the one of the service model test, and aaa (VIP) rides B from 2 to 5 without stops.
    spec = spec_of(starts=(0, 7, 0), features=vip("EXPRESS", service={"mode": "NOW"}))
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=5 vip=1
        SERVICE at=2 car=A ticks=3
    """)
    assert out == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "2 SERVICE A",
        "3 OPEN A 2 NONE", "3 ALIGHT aaa A", "3 CALL aaa 2 UP", "3 ASSIGN 2 UP B", "3 CLOSE A 2", "3 OUT A 2",
        "3 DEPART B 7 DOWN",
        "6 BACK A",
        "8 OPEN B 2 UP", "8 BOARD aaa B", "8 CLOSE B 2", "8 DEPART B 2 UP",
        "11 OPEN B 5 NONE", "11 ALIGHT aaa B", "11 CLOSE B 5",
        "END 12", "PASSENGER aaa DONE 11 6 5", "CAR A 2 2 2 3", "CAR B 5 8 2 0", "VIP 1 6 5",
    ]


def test_vip_smoke_and_witnesses():
    smoke(["vip", "redirect", "cancel", "errands", "stairs", "patience", "service", "weights"], n_specs=8,
          n_workloads=10)
    found = witnessed_changes("vip", n_specs=6)
    assert found.get("add", 0) >= 5, found
    assert found.get("VIP passengers", 0) >= 4, found
