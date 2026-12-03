"""Utilization on hand-checked workloads: busy and idle in ticks and in percent, and the order of the states of
setups, breakdowns, maintenance, breaks, warmups and blocked jobs."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes

TWO = """
    RELEASE at=0 name=aaa prio=5 route=A3
    RELEASE at=1 name=bbb prio=5 route=A1
"""
# aaa runs on A1 in the run steps of 0 to 2; bbb on A2 in that of 1. The run has 3 run steps (END 3).
TWO_EVENTS = [
    "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1", "1 RELEASE bbb", "1 QUEUE bbb A", "1 START bbb A2",
    "2 FINISH bbb A2", "2 DONE bbb", "3 FINISH aaa A1", "3 DONE aaa",
    "END 3", "JOB aaa DONE 3 3 0", "JOB bbb DONE 2 1 0", "MACHINE A1 3 1", "MACHINE A2 1 1",
]


def test_busy_and_idle_ticks():
    spec = spec_of(stations=(2,), features={"utilization": {"unit": "TICKS"}})
    assert run(spec, TWO) == TWO_EVENTS + ["UTIL A1 3 0", "UTIL A2 1 2"]


def test_busy_and_idle_percent():
    # 100 * 1 / 3 rounds down to 33 and 100 * 2 / 3 to 66.
    spec = spec_of(stations=(2,), features={"utilization": {"unit": "PERCENT"}})
    assert run(spec, TWO) == TWO_EVENTS + ["UTIL A1 100 0", "UTIL A2 33 66"]


def test_a_setup_goes_before_a_breakdown():
    spec = spec_of(stations=(1,), features={"setups": {"ticks": 2, "first": True}, "breakdowns": {"mode": "STAY"},
                                            "utilization": {"unit": "TICKS"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A2
        DOWN at=1 machine=A1
        UP at=4 machine=A1
    """)
    # The setup takes the run steps of 0 and 1, also while A1 is down at 1 (setup first); A1 is down at 2 and 3 and
    # processes aaa at 4 and 5. Fields: busy, setup, down, idle.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1", "0 SETUP A1 1", "1 DOWN A1", "4 UP A1",
        "6 FINISH aaa A1", "6 DONE aaa",
        "END 6", "JOB aaa DONE 6 2 0", "MACHINE A1 2 1", "SETUPS A1 1 1", "DOWNTIME A1 1 3", "UTIL A1 2 2 2 0",
    ]


def test_maintenance():
    spec = spec_of(stations=(1,), features={"maintenance": {"every": 3, "ticks": 2, "clear": False},
                                            "utilization": {"unit": "TICKS"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1
        RELEASE at=0 name=bbb prio=5 route=A1
        RELEASE at=0 name=ccc prio=5 route=A1
        RELEASE at=0 name=ddd prio=5 route=A1
    """)
    # After its third start A1 is maintained in the dispatch steps of 3 and 4, so its run steps of 3 and 4 are
    # maintenance; ddd runs at 5.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc A",
        "0 RELEASE ddd", "0 QUEUE ddd A", "0 START aaa A1",
        "1 FINISH aaa A1", "1 DONE aaa", "1 START bbb A1",
        "2 FINISH bbb A1", "2 DONE bbb", "2 START ccc A1",
        "3 FINISH ccc A1", "3 DONE ccc", "3 MAINT_START A1",
        "5 MAINT_END A1", "5 START ddd A1",
        "6 FINISH ddd A1", "6 DONE ddd",
        "END 6", "JOB aaa DONE 1 1 0", "JOB bbb DONE 2 1 1", "JOB ccc DONE 3 1 2", "JOB ddd DONE 6 1 5",
        "MACHINE A1 4 4", "MAINTENANCE A1 1 1", "UTIL A1 4 2 0",
    ]


def test_a_break_goes_before_a_warmup():
    spec = spec_of(stations=(1,), features={"shifts": {"period": 8, "brk": 2, "mode": "STOP"},
                                            "warmup": {"idle": 3, "ticks": 2, "cold": False, "with_setup": "AFTER"},
                                            "utilization": {"unit": "TICKS"}})
    out = run(spec, """
        RELEASE at=5 name=aaa prio=5 route=A3
    """)
    # A1 never held a job and starts aaa at 5: idle time 5 >= 3, a warmup of 2 run steps. The run step of 5 is a
    # warmup; 6 and 7 are break ticks, so they are breaks and the warmup waits; 8 is the second warmup run step, and
    # aaa is processed at 9, 10 and 11. Fields: busy, break, warmup, idle (0 to 4).
    assert out == [
        "5 RELEASE aaa", "5 QUEUE aaa A", "5 START aaa A1", "5 WARMUP A1", "6 BREAK_START", "8 BREAK_END",
        "12 FINISH aaa A1", "12 DONE aaa",
        "END 12", "JOB aaa DONE 12 3 0", "MACHINE A1 3 1", "WARMUPS A1 1", "UTIL A1 3 2 2 5",
    ]


def test_a_machine_that_a_blocked_job_holds():
    spec = spec_of(stations=(1, 1), features={"buffers": {"caps": [3, 1], "order": "FIFO"},
                                              "utilization": {"unit": "TICKS"}})
    out = run(spec, """
        RELEASE at=0 name=bbb prio=5 route=B4
        RELEASE at=0 name=ccc prio=5 route=B1
        RELEASE at=0 name=aaa prio=5 route=A1,B1
    """)
    # aaa ends A1 at 1 and is blocked for B, holding A1, until it is unblocked at 5: A1 is busy at 0, blocked from 1
    # to 4 and idle at 5. B1 processes bbb, ccc and aaa in all 6 run steps. Fields: busy, blocked, idle.
    assert out[-4:] == ["BUFFER A 0 0", "BUFFER B 2 0", "UTIL A1 1 4 1", "UTIL B1 6 0 0"]


def test_smoke_and_witnesses():
    smoke(["utilization"], n_specs=8, n_workloads=10)
    smoke(["utilization", "setups", "breakdowns", "maintenance", "shifts", "warmup", "buffers"], n_specs=10,
          n_workloads=15, seed=1)
    found = witnessed_changes("utilization")
    assert found.get("add", 0) >= 8, found
    assert found.get("The UTIL lines", 0) >= 8, found
