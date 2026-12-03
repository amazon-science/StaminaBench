"""Reopen on hand-derived workloads: RESET, ADD and the allowance of ADD."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes

TWO = """
    CALL at=0 name=aaa from=0 to=3
    CALL at=1 name=bbb from=0 to=4
"""


def test_add_grows_by_one_per_passenger():
    # Dwell 2. A opens at 0 with 2 open ticks. At 1, aaa and bbb board (k = 2): the ticks go down to 1, then grow
    # by 2 (allowance 5 - 2 - 0 = 3): 3. They reach 0 at tick 4: CLOSE and DEPART. Added: 2.
    out = run(spec_of(dwell=2, features={"reopen": {"mode": "ADD", "max": 5}}), TWO)
    assert out == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 CALL bbb 0 UP", "1 BOARD aaa A", "1 BOARD bbb A",
        "4 CLOSE A 0", "4 DEPART A 0 UP",
        "7 OPEN A 3 UP", "7 ALIGHT aaa A",
        "8 CLOSE A 3", "8 DEPART A 3 UP",
        "9 OPEN A 4 NONE", "9 ALIGHT bbb A",
        "10 CLOSE A 4",
        "END 11", "PASSENGER aaa DONE 7 1 6", "PASSENGER bbb DONE 9 0 8", "CAR A 4 4 3 2", "CAR B 0 0 0 0",
    ]


def test_reset_goes_back_to_the_ticks_of_the_opening():
    # RESET: at 1 the ticks go down to 1 and go back to 2 (added 1); at 2 nobody boards: 1; at 3: 0, CLOSE.
    out = run(spec_of(dwell=2, features={"reopen": {"mode": "RESET", "max": 5}}), TWO)
    assert out[6:8] == ["3 CLOSE A 0", "3 DEPART A 0 UP"]
    assert out[-5:] == ["END 10", "PASSENGER aaa DONE 6 1 5", "PASSENGER bbb DONE 8 0 7", "CAR A 4 4 3 1",
                        "CAR B 0 0 0 0"]


def test_the_allowance_of_add_runs_out():
    # Max 4, dwell 2: at 1 three board, the ticks go 2 -> 1 and grow by min(3, 4 - 2) = 2: 3. At 2 ddd begins to
    # wait (the call is on again and goes to A, both cars at 0) and boards: 3 -> 2, nothing left of the allowance.
    # 2 -> 1 at 3, 0 at 4: CLOSE.
    spec = spec_of(dwell=2, features={"reopen": {"mode": "ADD", "max": 4}})
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=3
        CALL at=1 name=bbb from=0 to=3
        CALL at=1 name=ccc from=0 to=3
        CALL at=2 name=ddd from=0 to=3
    """)
    assert out[:13] == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 CALL bbb 0 UP", "1 CALL ccc 0 UP", "1 BOARD aaa A", "1 BOARD bbb A", "1 BOARD ccc A",
        "2 CALL ddd 0 UP", "2 ASSIGN 0 UP A", "2 BOARD ddd A",
        "4 CLOSE A 0", "4 DEPART A 0 UP",
    ]
    assert out[-2:] == ["CAR A 3 3 2 2", "CAR B 0 0 0 0"]


def test_reopen_smoke_and_witnesses():
    smoke(["reopen"], n_specs=10, n_workloads=10)
    smoke(["weights", "doortime", "reopen", "holddoor", "boardtime"], n_specs=10, n_workloads=10, seed=3)
    found = witnessed_changes("reopen", n_specs=6)
    assert found.get("add", 0) >= 5 and found.get("When passengers board a car, its open ticks", 0) >= 4, found
