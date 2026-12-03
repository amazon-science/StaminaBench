"""Reserve: the last idle machine and the machine of the highest number kept for urgent jobs, both directions of
urgency, three machines at a station, and preemption, on hand-checked workloads."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_last_idle_machine_is_kept_for_urgent_jobs():
    spec = spec_of(stations=(2,), rule="FIFO", urgent="HIGH", features={"reserve": {"prio": 5, "kept": "LAST"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=3 route=A2
        RELEASE at=0 name=bbb prio=2 route=A2
        RELEASE at=0 name=ccc prio=7 route=A1
    """)
    # Urgent is 5 to 9. At 0 both machines are idle, so aaa (not urgent) starts on A1; then A2 is the last idle
    # machine: bbb (not urgent) cannot start on it and the urgent ccc, the next in rule order, starts. At 1 ccc left
    # A2, which is again the last idle machine: bbb waits, and the tick counts for the RESERVE line. At 2 both
    # machines are idle and bbb starts on A1.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc A",
        "0 START aaa A1", "0 START ccc A2",
        "1 FINISH ccc A2", "1 DONE ccc",
        "2 FINISH aaa A1", "2 DONE aaa", "2 START bbb A1",
        "4 FINISH bbb A1", "4 DONE bbb",
        "END 4", "JOB aaa DONE 2 2 0", "JOB bbb DONE 4 2 2", "JOB ccc DONE 1 1 0",
        "MACHINE A1 4 2", "MACHINE A2 1 1", "RESERVE A 1",
    ]


def test_top_machine_is_kept_also_from_preemption_with_small_numbers_urgent():
    spec = spec_of(stations=(3, 1), rule="PRIORITY", preempt=True, urgent="LOW", preempted_to="TAIL", resume=True,
                   features={"reserve": {"prio": 4, "kept": "TOP"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=6 route=A4
        RELEASE at=0 name=bbb prio=7 route=A4
        RELEASE at=0 name=ccc prio=8 route=A2
        RELEASE at=1 name=ddd prio=5 route=A2
        RELEASE at=1 name=eee prio=2 route=A1
    """)
    # Urgent is 1 to 4, and A3 is kept. At 0 aaa and bbb take A1 and A2; ccc (8) cannot take A3 and is less urgent
    # than both. At 1 the urgent eee takes A3; ddd (5) cannot start, and may preempt only on A1 or A2: it preempts
    # bbb (7), the less urgent of aaa and bbb, and bbb (7) then preempts no one, as eee on A3 is out of its reach and
    # aaa (6) and ddd (5) are more urgent. At 2 A3 is idle again but bbb and ccc are not urgent. At 3 bbb takes A2,
    # and at 4 ccc takes A1. The kept machine A3 is idle with a job that is not urgent queued at the end of the
    # dispatch steps of ticks 0, 2 and 3.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc A",
        "0 START aaa A1", "0 START bbb A2",
        "1 RELEASE ddd", "1 QUEUE ddd A", "1 RELEASE eee", "1 QUEUE eee A", "1 START eee A3",
        "1 PREEMPT bbb A2", "1 QUEUE bbb A", "1 START ddd A2",
        "2 FINISH eee A3", "2 DONE eee",
        "3 FINISH ddd A2", "3 DONE ddd", "3 START bbb A2",
        "4 FINISH aaa A1", "4 DONE aaa", "4 START ccc A1",
        "6 FINISH ccc A1", "6 DONE ccc", "6 FINISH bbb A2", "6 DONE bbb",
        "END 6", "JOB aaa DONE 4 4 0", "JOB bbb DONE 6 4 2", "JOB ccc DONE 6 2 4", "JOB ddd DONE 3 2 0",
        "JOB eee DONE 2 1 0", "MACHINE A1 6 2", "MACHINE A2 6 3", "MACHINE A3 1 1", "MACHINE B1 0 0",
        "RESERVE A 3", "RESERVE B 0",
    ]


def test_job_that_is_not_urgent_preempts_while_the_last_idle_machine_stays_idle():
    spec = spec_of(stations=(2,), rule="PRIORITY", preempt=True, urgent="HIGH", preempted_to="TAIL", resume=True,
                   features={"reserve": {"prio": 6, "kept": "LAST"}})
    out = run(spec, """
        RELEASE at=0 name=low prio=1 route=A4
        RELEASE at=1 name=mid prio=3 route=A3
    """)
    # At 1 A2 is the last idle machine and mid (3) is not urgent: it cannot start, so it preempts low (1) on A1,
    # which the reserve allows. low cannot take A2 either and cannot preempt mid. It waits with A2 idle at the end
    # of the dispatch steps of ticks 1, 2 and 3, and starts on A1 at 4 with its 3 ticks left.
    assert out == [
        "0 RELEASE low", "0 QUEUE low A", "0 START low A1",
        "1 RELEASE mid", "1 QUEUE mid A", "1 PREEMPT low A1", "1 QUEUE low A", "1 START mid A1",
        "4 FINISH mid A1", "4 DONE mid", "4 START low A1",
        "7 FINISH low A1", "7 DONE low",
        "END 7", "JOB low DONE 7 4 3", "JOB mid DONE 4 3 0", "MACHINE A1 7 3", "MACHINE A2 0 0", "RESERVE A 3",
    ]


def test_machine_kept_from_counting_as_idle_by_the_power_limit_does_not_count_for_the_reserve():
    spec = spec_of(stations=(2, 1), rule="FIFO", urgent="HIGH", features={
        "energy": {"limit": 2, "release": "TICK", "setup_draws": True},
        "reserve": {"prio": 5, "kept": "LAST"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1
        RELEASE at=0 name=bbb prio=5 route=B3
        RELEASE at=1 name=ccc prio=2 route=A2
    """)
    # At 1 aaa left A1, which draws power until the end of the tick, with B1: A2 does not count as idle, so A1 is
    # the last idle machine of A, and ccc (2, not urgent) cannot take it. At 2 only B1 draws, both machines of A
    # count as idle, and ccc starts on A1.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb B", "0 START aaa A1", "0 START bbb B1",
        "1 FINISH aaa A1", "1 DONE aaa", "1 RELEASE ccc", "1 QUEUE ccc A",
        "2 START ccc A1",
        "3 FINISH bbb B1", "3 DONE bbb",
        "4 FINISH ccc A1", "4 DONE ccc",
        "END 4", "JOB aaa DONE 1 1 0", "JOB bbb DONE 3 3 0", "JOB ccc DONE 4 2 1",
        "MACHINE A1 3 2", "MACHINE A2 0 0", "MACHINE B1 3 1", "ENERGY 2 4", "RESERVE A 1", "RESERVE B 0",
    ]


def test_reserve_smoke_and_witnesses():
    smoke(["reserve", "energy", "outsourcing", "fixtures", "cancel", "setups"], n_specs=12, n_workloads=12, seed=4)
    found = witnessed_changes("reserve", n_specs=10)
    assert found.get("add", 0) >= 8, found
    # The keys are the summaries up to " now ": the change of the kept machine, then the change of the threshold.
    for key in ("The machine kept for urgent jobs at a station is", "A job is"):
        assert found.get(key, 0) >= 7, (key, found)
