"""The three model features (patience, service, weights) on hand-derived workloads."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_patience_gives_up_and_the_call_goes_off():
    # Both cars are at 7, so A gets the call and departs down at 0 (2 ticks a floor). aaa's patience count reaches 3
    # in the tally step of tick 2: it gives up, the call goes off and A loses it; A reaches 5 at tick 4 with no work
    # and halts.
    spec = spec_of(travel=2, starts=(7, 7, 7), features={"patience": {"limit": 3, "counts": "ALL"}})
    out = run(spec, "CALL at=0 name=aaa from=0 to=1")
    assert out == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 DEPART A 7 DOWN",
        "2 GIVEUP aaa 0",
        "4 HALT A 5",
        "END 5", "PASSENGER aaa LEFT 2 3 0", "CAR A 5 2 0", "CAR B 7 0 0", "GAVEUP 1",
    ]


def test_patience_key_and_unassigned_count():
    # Both cars go out of service at tick 0 (idle, no riders), so aaa's call has no car: with UNASSIGNED its count
    # grows in the tally steps of ticks 0 and 1 and reaches its own patience, 2, at tick 1. The run goes on until
    # the cars come back at tick 10 (the end check wants every car idle).
    spec = spec_of(features={"patience": {"limit": 9, "counts": "UNASSIGNED"}, "service": {"mode": "EMPTY"}})
    out = run(spec, """
        SERVICE at=0 car=A ticks=10
        SERVICE at=0 car=B ticks=10
        CALL at=0 name=aaa from=3 to=5 patience=2
    """)
    assert out == [
        "0 SERVICE A", "0 OUT A 0", "0 SERVICE B", "0 OUT B 0", "0 CALL aaa 3 UP",
        "1 GIVEUP aaa 3",
        "10 BACK A", "10 BACK B",
        "END 11", "PASSENGER aaa LEFT 1 2 0", "CAR A 0 0 0 10", "CAR B 0 0 0 10", "GAVEUP 1",
    ]


def test_service_now_on_a_moving_car():
    # A is moving up with aaa when SERVICE comes at tick 2; it stops at the next floor, 2, at tick 3, opens with NONE
    # and lets aaa out, who begins to wait at 2 and gets B. A goes out when it closes, at 3, and comes back at the
    # start of the commands step of tick 6. B stops at 2 at tick 8 for its call in the opposite direction.
    spec = spec_of(starts=(0, 7, 0), features={"service": {"mode": "NOW"}})
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=5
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
        "END 12", "PASSENGER aaa DONE 11 6 5", "CAR A 2 2 2 3", "CAR B 5 8 2 0",
    ]


def test_service_failed_for_a_missing_car():
    spec = spec_of(features={"service": {"mode": "EMPTY"}})
    out = run(spec, "SERVICE at=0 car=C ticks=3")
    assert out == ["0 SERVICE_FAILED C", "END 1", "CAR A 0 0 0 0", "CAR B 0 0 0 0"]


def _weights_run(mode):
    spec = spec_of(starts=(0, 7, 0), features={"weights": {"limit": 200, "default": 70, "mode": mode}})
    return run(spec, """
        CALL at=0 name=aaa from=0 to=3 kg=150
        CALL at=0 name=bbb from=0 to=3 kg=90
        CALL at=0 name=ccc from=0 to=3 kg=40
    """)


def test_weights_skip_lets_a_lighter_passenger_board():
    # aaa (150) boards; bbb would make 240 and stays; ccc makes 190 and boards. bbb's call loses A at the close and
    # gets A again at tick 2; A comes back for it at 7 and opens with UP, the direction of that call.
    assert _weights_run("SKIP") == [
        "0 CALL aaa 0 UP", "0 CALL bbb 0 UP", "0 CALL ccc 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "1 BOARD ccc A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "2 ASSIGN 0 UP A",
        "4 OPEN A 3 DOWN", "4 ALIGHT aaa A", "4 ALIGHT ccc A", "4 CLOSE A 3", "4 DEPART A 3 DOWN",
        "7 OPEN A 0 UP", "7 BOARD bbb A", "7 CLOSE A 0", "7 DEPART A 0 UP",
        "10 OPEN A 3 NONE", "10 ALIGHT bbb A", "10 CLOSE A 3",
        "END 11", "PASSENGER aaa DONE 4 1 3", "PASSENGER bbb DONE 10 7 3", "PASSENGER ccc DONE 4 1 3",
        "CAR A 3 9 4 0 190", "CAR B 7 0 0 0 0",
    ]


def test_weights_stop_ends_the_boarding():
    # bbb does not fit, so ccc does not try in that doors step; both board at 7 (90 + 40 = 130).
    out = _weights_run("STOP")
    assert "1 BOARD ccc A" not in out
    assert out[out.index("7 OPEN A 0 UP") + 1:out.index("7 OPEN A 0 UP") + 3] == ["7 BOARD bbb A", "7 BOARD ccc A"]
    assert out[-2:] == ["CAR A 3 9 4 0 150", "CAR B 7 0 0 0 0"]


def test_models_smoke_and_witnesses():
    smoke(["patience", "service", "weights"], n_specs=8, n_workloads=10)
    for name in ("patience", "service", "weights"):
        found = witnessed_changes(name, n_specs=5)
        assert found.get("add", 0) >= 4, (name, found)
