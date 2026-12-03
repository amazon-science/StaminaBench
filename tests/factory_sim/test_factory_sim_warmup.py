"""Warmup on hand-checked workloads: the idle time, a machine that never held a job, the order with a setup, a
warmup lost at a preemption."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes


def warmup(idle=3, ticks=1, cold=False, with_setup="AFTER"):
    return {"idle": idle, "ticks": ticks, "cold": cold, "with_setup": with_setup}


def test_idle_time_since_the_last_job_left():
    spec = spec_of(stations=(1, 1, 1), features={"warmup": warmup(idle=3, ticks=1, cold=False)})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,B1
        RELEASE at=0 name=bbb prio=5 route=A4,B1
        RELEASE at=4 name=ccc prio=5 route=C2
    """)
    # A machine that never held a job counts as left at tick 0: A1 at 0 and B1 at 1 have idle times 0 and 1, so no
    # warmup; C1 starts its first job at 4, idle time 4 >= 3: WARMUP. bbb ends A4 at 5 and starts on B1, which aaa
    # left at 2: idle time 3, WARMUP, so bbb is not processed in the run step of 5 and ends B1 at 7. A1 at 1 was left
    # in the same tick: no warmup.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1",
        "1 FINISH aaa A1", "1 QUEUE aaa B", "1 START bbb A1", "1 START aaa B1",
        "2 FINISH aaa B1", "2 DONE aaa",
        "4 RELEASE ccc", "4 QUEUE ccc C", "4 START ccc C1", "4 WARMUP C1",
        "5 FINISH bbb A1", "5 QUEUE bbb B", "5 START bbb B1", "5 WARMUP B1",
        "7 FINISH bbb B1", "7 DONE bbb", "7 FINISH ccc C1", "7 DONE ccc",
        "END 7", "JOB aaa DONE 2 2 0", "JOB bbb DONE 7 5 1", "JOB ccc DONE 7 2 0",
        "MACHINE A1 5 2", "MACHINE B1 2 2", "MACHINE C1 2 1",
        "WARMUPS A1 0", "WARMUPS B1 1", "WARMUPS C1 1",
    ]


def test_cold_machine_and_a_setup_before_the_warmup():
    spec = spec_of(stations=(1,), features={"setups": {"ticks": 1, "first": False},
                                            "warmup": warmup(idle=3, ticks=2, cold=True, with_setup="AFTER")})
    workload = """
        RELEASE at=0 name=aaa prio=5 route=A1 fam=2
        RELEASE at=6 name=bbb prio=5 route=A2
    """
    # A1 never held a job and warmups are cold: aaa's start at 0 needs a warmup of 2 run steps (0 and 1), and no
    # setup (a machine without a family needs none); aaa is processed at 2 and ends at 3. bbb (family 1) starts at
    # 6 after an idle time of 6 - 3 = 3: SETUP, then WARMUP; the setup takes the run step of 6, the warmup those of
    # 7 and 8, and bbb is processed at 9 and 10 and ends at 11.
    assert run(spec, workload) == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1", "0 WARMUP A1",
        "3 FINISH aaa A1", "3 DONE aaa",
        "6 RELEASE bbb", "6 QUEUE bbb A", "6 START bbb A1", "6 SETUP A1 1", "6 WARMUP A1",
        "11 FINISH bbb A1", "11 DONE bbb",
        "END 11", "JOB aaa DONE 3 1 0", "JOB bbb DONE 11 2 0", "MACHINE A1 3 2", "SETUPS A1 1 1", "WARMUPS A1 2",
    ]
    # With SKIP, the start of bbb needs a setup and so no warmup: bbb is processed at 7 and 8 and ends at 9.
    skip = spec_of(stations=(1,), features={"setups": {"ticks": 1, "first": False},
                                            "warmup": warmup(idle=3, ticks=2, cold=True, with_setup="SKIP")})
    assert run(skip, workload) == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1", "0 WARMUP A1",
        "3 FINISH aaa A1", "3 DONE aaa",
        "6 RELEASE bbb", "6 QUEUE bbb A", "6 START bbb A1", "6 SETUP A1 1",
        "9 FINISH bbb A1", "9 DONE bbb",
        "END 9", "JOB aaa DONE 3 1 0", "JOB bbb DONE 9 2 0", "MACHINE A1 3 2", "SETUPS A1 1 1", "WARMUPS A1 1",
    ]


def test_warmup_lost_at_a_preemption():
    spec = spec_of(stations=(1,), rule="PRIORITY", preempt=True, urgent="HIGH", preempted_to="TAIL", resume=True,
                   features={"warmup": warmup(idle=3, ticks=2, cold=False)})
    out = run(spec, """
        RELEASE at=4 name=low prio=2 route=A2
        RELEASE at=5 name=top prio=8 route=A1
    """)
    # low starts at 4 after an idle time of 4: WARMUP, 2 run steps. top preempts it at 5, after one of them: the rest
    # is lost, and top needs no warmup (A1 was left in the same tick), nor does low when it starts again at 6. low
    # was never processed and keeps its 2 ticks left.
    assert out == [
        "4 RELEASE low", "4 QUEUE low A", "4 START low A1", "4 WARMUP A1",
        "5 RELEASE top", "5 QUEUE top A", "5 PREEMPT low A1", "5 QUEUE low A", "5 START top A1",
        "6 FINISH top A1", "6 DONE top", "6 START low A1",
        "8 FINISH low A1", "8 DONE low",
        "END 8", "JOB low DONE 8 2 1", "JOB top DONE 6 1 0", "MACHINE A1 3 3", "WARMUPS A1 1",
    ]


def test_setup_and_warmup_lost_when_the_job_leaves_during_the_setup():
    spec = spec_of(stations=(1,), rule="PRIORITY", preempt=True, urgent="HIGH", preempted_to="TAIL", resume=True,
                   features={"setups": {"ticks": 2, "first": True},
                             "warmup": warmup(idle=3, ticks=1, cold=False, with_setup="AFTER")})
    out = run(spec, """
        RELEASE at=4 name=low prio=2 route=A2 fam=2
        RELEASE at=5 name=top prio=8 route=A1 fam=2
    """)
    # low starts at 4 on A1, which has no family (it needs a setup) and an idle time of 4: SETUP, then WARMUP. top
    # preempts low at 5, after one setup run step: the rest of the setup and the whole warmup are lost. top needs
    # neither (family 2, idle time 0), nor does low when it starts again at 6; low is processed at 6 and 7.
    assert out == [
        "4 RELEASE low", "4 QUEUE low A", "4 START low A1", "4 SETUP A1 2", "4 WARMUP A1",
        "5 RELEASE top", "5 QUEUE top A", "5 PREEMPT low A1", "5 QUEUE low A", "5 START top A1",
        "6 FINISH top A1", "6 DONE top", "6 START low A1",
        "8 FINISH low A1", "8 DONE low",
        "END 8", "JOB low DONE 8 2 1", "JOB top DONE 6 1 0", "MACHINE A1 3 3", "SETUPS A1 2 1", "WARMUPS A1 1",
    ]


def test_warmup_smoke_and_witnesses():
    smoke(["warmup"], n_specs=8, n_workloads=10)
    smoke(["warmup", "setups", "cancel", "fixtures", "speeds", "eligibility", "lastmachine"], n_specs=8,
          n_workloads=10, seed=1)
    found = witnessed_changes("warmup", n_specs=8)
    assert found.get("add", 0) >= 7, found
    for key in ("A machine that has never held a job", "A machine", "A warmup"):
        assert found.get(key, 0) >= 6, (key, found)
