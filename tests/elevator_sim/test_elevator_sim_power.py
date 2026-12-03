"""Power on hand-derived workloads."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_outage_freezes_an_open_car_and_drops_its_calls():
    # B opens at 6 for bbb at 1, in the motion step; the POWER command then makes A the emergency car, B's call
    # 6 DOWN loses it (DROP) and B freezes open, so bbb cannot board it. The call goes to A, the only car that can
    # take it. Power comes back at the commands step of 4: B is open again with its open tick, bbb boards it in the
    # doors step, and the call goes off, so A, which carried aaa to 3, has no work left and stays.
    spec = spec_of(starts=(0, 7, 0), features={"power": {"car": "A", "calls": "DROP"}})
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=3
        CALL at=0 name=bbb from=6 to=0
        POWER at=1 ticks=3
    """)
    assert out == [
        "0 CALL aaa 0 UP", "0 CALL bbb 6 DOWN", "0 ASSIGN 0 UP A", "0 ASSIGN 6 DOWN B", "0 OPEN A 0 UP",
        "0 DEPART B 7 DOWN",
        "1 OPEN B 6 DOWN", "1 POWER_OFF A", "1 ASSIGN 6 DOWN A", "1 BOARD aaa A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "4 OPEN A 3 UP", "4 ALIGHT aaa A", "4 POWER_ON", "4 CLOSE A 3", "4 BOARD bbb B", "4 CLOSE B 6",
        "4 DEPART B 6 DOWN",
        "10 OPEN B 0 NONE", "10 ALIGHT bbb B", "10 CLOSE B 0",
        "END 11", "PASSENGER aaa DONE 4 1 3", "PASSENGER bbb DONE 10 4 6", "CAR A 3 3 2 0", "CAR B 0 7 2 3",
    ]


def test_the_car_with_most_riders_runs_and_a_moving_car_loses_its_ticks():
    # At 4, A (1 rider) has just gone on past 3 and would reach 4 at 5; B has 2 riders, so B is the emergency car.
    # A freezes at f = 4 and power comes back at 6, so A reaches 4 at 5 + (6 - 4) = 7. B delivers bbb and ccc.
    spec = spec_of(starts=(0, 0, 0), features={"power": {"car": "MOST", "calls": "KEEP"}})
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=5
        CALL at=2 name=bbb from=0 to=3
        CALL at=2 name=ccc from=0 to=4
        POWER at=4 ticks=2
    """)
    assert out == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "2 CALL bbb 0 UP", "2 CALL ccc 0 UP", "2 ASSIGN 0 UP B", "2 OPEN B 0 UP",
        "3 BOARD bbb B", "3 BOARD ccc B", "3 CLOSE B 0", "3 DEPART B 0 UP",
        "4 POWER_OFF B",
        "6 OPEN B 3 UP", "6 ALIGHT bbb B", "6 POWER_ON", "6 CLOSE B 3", "6 DEPART B 3 UP",
        "7 OPEN B 4 NONE", "7 ALIGHT ccc B", "7 CLOSE B 4",
        "8 OPEN A 5 NONE", "8 ALIGHT aaa A", "8 CLOSE A 5",
        "END 9", "PASSENGER aaa DONE 8 1 7", "PASSENGER bbb DONE 6 1 3", "PASSENGER ccc DONE 7 1 4",
        "CAR A 5 5 2 2", "CAR B 4 4 3 0",
    ]


def test_a_second_power_command_does_nothing():
    spec = spec_of(features={"power": {"car": "A", "calls": "DROP"}})
    out = run(spec, """
        POWER at=0 ticks=2
        POWER at=1 ticks=5
    """)
    # B freezes idle at 0 and the run goes on until power comes back at 2; the second command writes nothing.
    assert out == ["0 POWER_OFF A", "2 POWER_ON", "END 3", "CAR A 0 0 0 0", "CAR B 0 0 0 2"]


def test_smoke():
    smoke(["power"])
    smoke(["power", "service", "breakdowns", "maintenance", "fire", "doortime", "earthquake"], n_specs=10, seed=1)


def test_changes_have_witnesses():
    found = witnessed_changes("power")
    assert found.get("add", 0) >= 8, found
    for key, n in found.items():
        assert n >= 3, (key, found)
    assert len(found) == 3, found
