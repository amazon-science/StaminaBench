"""Shifts on hand-checked workloads: the break ticks of every period and break length, jobs that start or end at the
edges of a break, the two modes, a setup and a preemption in a break."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes


def shifts(period, brk, mode):
    return {"period": period, "brk": brk, "mode": mode}


def test_break_ticks_of_every_period():
    # By the text, tick t is a break tick when t mod period >= period - brk. aaa takes A1 at 0, cures from 1 to 31,
    # and takes A1 again at s, the first tick from 31 on that is not a break tick, so it ends at s + 1 in both modes.
    # BREAK_START comes at the first tick of each break and BREAK_END at the first tick after it, before the other
    # events of the tick, up to the last tick. With period 11 and break 1, s = 31 and 32 begins a break: its
    # BREAK_START is written before END 32.
    workload = "RELEASE at=0 name=aaa prio=5 route=A1,W30,A1"
    for period in (8, 9, 10, 11, 12):
        for brk in (1, 2, 3):
            def in_break(t):
                return t % period >= period - brk
            s = next(t for t in range(31, 100) if not in_break(t))
            expected = []
            for t in range(s + 2):
                if t > 0 and in_break(t) and not in_break(t - 1):
                    expected.append(f"{t} BREAK_START")
                if t > 0 and in_break(t - 1) and not in_break(t):
                    expected.append(f"{t} BREAK_END")
                expected += {0: ["0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1"],
                             1: ["1 FINISH aaa A1", "1 WAIT aaa CURE"],
                             31: ["31 WAKE aaa", "31 QUEUE aaa A"]}.get(t, [])
                if t == s:
                    expected.append(f"{s} START aaa A1")
            expected += [f"{s + 1} FINISH aaa A1", f"{s + 1} DONE aaa", f"END {s + 1}",
                         f"JOB aaa DONE {s + 1} 2 {s - 31}", "MACHINE A1 2 2"]
            for mode in ("STOP", "GO"):
                spec = spec_of(stations=(1,), features={"shifts": shifts(period, brk, mode)})
                assert run(spec, workload) == expected, (period, brk, mode)
    spec = spec_of(stations=(1,), features={"shifts": shifts(11, 1, "GO")})
    assert run(spec, workload)[-6:] == ["32 BREAK_START", "32 FINISH aaa A1", "32 DONE aaa", "END 32",
                                        "JOB aaa DONE 32 2 0", "MACHINE A1 2 2"]


EDGES = """
    RELEASE at=0 name=aaa prio=5 route=A7
    RELEASE at=5 name=bbb prio=5 route=B1,A1
    RELEASE at=5 name=ccc prio=5 route=B2
"""


def test_jobs_at_the_edges_of_a_break():
    # Period 8, break 2: ticks 6 and 7 are break ticks. aaa is processed in the run steps of 0 to 5 and has 1 tick
    # left at 6. bbb starts on B1 at 5, the last tick before the break, and ends at 6, the first break tick: it
    # enters the queue of A but cannot start before 8. ccc waits from 5 in the queue of B.
    head = ["0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1",
            "5 RELEASE bbb", "5 QUEUE bbb B", "5 RELEASE ccc", "5 QUEUE ccc B", "5 START bbb B1",
            "6 BREAK_START", "6 FINISH bbb B1", "6 QUEUE bbb A"]
    # STOP: aaa is not processed at 6 and 7, so it ends at 9; at 8 only ccc can start, on B1; bbb takes A1 at 9.
    stop = spec_of(stations=(1, 1), features={"shifts": shifts(8, 2, "STOP")})
    assert run(stop, EDGES) == head + [
        "8 BREAK_END", "8 START ccc B1",
        "9 FINISH aaa A1", "9 DONE aaa", "9 START bbb A1",
        "10 FINISH bbb A1", "10 DONE bbb", "10 FINISH ccc B1", "10 DONE ccc",
        "END 10", "JOB aaa DONE 9 7 0", "JOB bbb DONE 10 2 3", "JOB ccc DONE 10 2 3",
        "MACHINE A1 8 2", "MACHINE B1 3 2",
    ]
    # GO: aaa is processed at 6 and ends at 7, in the break, but bbb cannot take A1 before 8.
    go = spec_of(stations=(1, 1), features={"shifts": shifts(8, 2, "GO")})
    assert run(go, EDGES) == head + [
        "7 FINISH aaa A1", "7 DONE aaa",
        "8 BREAK_END", "8 START bbb A1", "8 START ccc B1",
        "9 FINISH bbb A1", "9 DONE bbb",
        "10 FINISH ccc B1", "10 DONE ccc",
        "END 10", "JOB aaa DONE 7 7 0", "JOB bbb DONE 9 2 2", "JOB ccc DONE 10 2 3",
        "MACHINE A1 8 2", "MACHINE B1 3 2",
    ]


def test_no_preemption_in_a_break_and_the_setup_goes_on():
    spec = spec_of(stations=(1,), rule="PRIORITY", preempt=True, urgent="HIGH", preempted_to="TAIL", resume=True,
                   features={"setups": {"ticks": 2, "first": True}, "shifts": shifts(8, 2, "STOP")})
    out = run(spec, """
        RELEASE at=5 name=low prio=2 route=A2
        RELEASE at=6 name=top prio=8 route=A1
    """)
    # low starts at 5 with a setup of 2 run steps (first is on): 5 and 6, since a break does not stop a setup. top
    # comes at 6, in the break, and cannot preempt low before 8. low is not processed at 7 (break) and keeps its 2
    # ticks left; it starts again at 9 without a setup (A1 keeps family 1) and ends at 11.
    assert out == [
        "5 RELEASE low", "5 QUEUE low A", "5 START low A1", "5 SETUP A1 1",
        "6 BREAK_START", "6 RELEASE top", "6 QUEUE top A",
        "8 BREAK_END", "8 PREEMPT low A1", "8 QUEUE low A", "8 START top A1",
        "9 FINISH top A1", "9 DONE top", "9 START low A1",
        "11 FINISH low A1", "11 DONE low",
        "END 11", "JOB low DONE 11 2 1", "JOB top DONE 9 1 2", "MACHINE A1 3 3", "SETUPS A1 1 1",
    ]


def test_shifts_smoke_and_witnesses():
    smoke(["shifts"], n_specs=8, n_workloads=10)
    smoke(["shifts", "setups", "cancel", "fixtures", "setupaware", "breakdowns", "maintenance"], n_specs=8,
          n_workloads=10, seed=1)
    found = witnessed_changes("shifts", n_specs=8)
    assert found.get("add", 0) >= 7, found
    for key in ("A period of the shifts", "A break", "The jobs on machines are"):
        assert found.get(key, 0) >= 6, (key, found)
