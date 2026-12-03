"""Outsourcing: the arriving job or the least urgent one, the check after a move that takes time, the move after an
outsourced operation, a cancel while off-site, preempted jobs and their ticks left, on hand-checked workloads."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_arriving_jobs_are_outsourced_when_the_queue_is_long():
    spec = spec_of(stations=(1, 1), features={"outsourcing": {"limit": 2, "extra": 1, "pick": "ARRIVING"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A3
        RELEASE at=0 name=bbb prio=5 route=A1
        RELEASE at=0 name=ccc prio=5 route=A1
        RELEASE at=0 name=ddd prio=5 route=A2,B1
    """)
    # In the commands step of tick 0, A's queue holds aaa and bbb when ccc and ddd move to A, so both are outsourced.
    # ccc waits until 0 + 1 + 1 = 2; its operation was its last step, so it finishes after its WAKE. ddd waits until
    # 0 + 2 + 1 = 3, then moves to B, whose queue is empty, and enters it.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 OUTSOURCE ccc A",
        "0 WAIT ccc OUTSOURCED", "0 RELEASE ddd", "0 OUTSOURCE ddd A", "0 WAIT ddd OUTSOURCED", "0 START aaa A1",
        "2 WAKE ccc", "2 DONE ccc",
        "3 FINISH aaa A1", "3 DONE aaa", "3 WAKE ddd", "3 QUEUE ddd B", "3 START bbb A1", "3 START ddd B1",
        "4 FINISH bbb A1", "4 DONE bbb", "4 FINISH ddd B1", "4 DONE ddd",
        "END 4", "JOB aaa DONE 3 3 0 0", "JOB bbb DONE 4 1 3 0", "JOB ccc DONE 2 0 0 1", "JOB ddd DONE 4 1 0 1",
        "MACHINE A1 4 2", "MACHINE B1 1 1",
    ]


def test_least_urgent_is_outsourced_after_the_move_and_moves_on_with_a_transfer():
    spec = spec_of(stations=(1, 1), rule="FIFO", urgent="HIGH", transfer=1, features={
        "cancel": {"mode": "NOW"}, "outsourcing": {"limit": 2, "extra": 1, "pick": "LEAST"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=B5
        RELEASE at=0 name=bbb prio=4 route=B3
        RELEASE at=0 name=ccc prio=6 route=A1,B2
        RELEASE at=1 name=ddd prio=3 route=B2,A1
        RELEASE at=3 name=eee prio=1 route=B1
        CANCEL at=4 name=eee
    """)
    # ccc begins its move to B at 1 and is checked when its wait ends at 2: B's queue holds bbb and ddd, and the
    # least urgent of bbb (4), ddd (3) and ccc (6) is ddd, which leaves the queue and is outsourced until
    # 2 + 2 + 1 = 5 before ccc enters. At 3 eee (1) is the least urgent and is outsourced on its release; it is
    # cancelled at 4 while off-site. At 5 ddd's operation at B ends; it then moves to A from B, which takes 1 tick.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa B", "0 RELEASE bbb", "0 QUEUE bbb B", "0 RELEASE ccc", "0 QUEUE ccc A",
        "0 START ccc A1", "0 START aaa B1",
        "1 FINISH ccc A1", "1 WAIT ccc MOVE", "1 RELEASE ddd", "1 QUEUE ddd B",
        "2 WAKE ccc", "2 OUTSOURCE ddd B", "2 WAIT ddd OUTSOURCED", "2 QUEUE ccc B",
        "3 RELEASE eee", "3 OUTSOURCE eee B", "3 WAIT eee OUTSOURCED",
        "4 CANCELLED eee",
        "5 FINISH aaa B1", "5 DONE aaa", "5 WAKE ddd", "5 WAIT ddd MOVE", "5 START bbb B1",
        "6 WAKE ddd", "6 QUEUE ddd A", "6 START ddd A1",
        "7 FINISH ddd A1", "7 DONE ddd",
        "8 FINISH bbb B1", "8 DONE bbb", "8 START ccc B1",
        "10 FINISH ccc B1", "10 DONE ccc",
        "END 10", "JOB aaa DONE 5 5 0 0", "JOB bbb DONE 8 3 5 0", "JOB ccc DONE 10 3 6 0", "JOB ddd DONE 7 1 1 1",
        "JOB eee CANCELLED 4 0 0 1", "MACHINE A1 2 2", "MACHINE B1 10 3",
    ]


def test_preempted_jobs_always_enter_and_keep_their_ticks_left_off_site():
    spec = spec_of(stations=(1,), rule="PRIORITY", preempt=True, urgent="HIGH", preempted_to="TAIL", resume=True,
                   features={"outsourcing": {"limit": 2, "extra": 1, "pick": "LEAST"}})
    out = run(spec, """
        RELEASE at=0 name=low prio=2 route=A4
        RELEASE at=1 name=mmm prio=4 route=A3
        RELEASE at=1 name=nnn prio=3 route=A3
        RELEASE at=2 name=ppp prio=5 route=A1
    """)
    # At 1 mmm preempts low while A's queue holds mmm and nnn: a preempted job enters whatever the length of the
    # queue. At 2 ppp moves to A, whose queue holds nnn and low: low (2) is the least urgent and is outsourced with
    # its 3 ticks left, until 2 + 3 + 1 = 6. ppp then preempts mmm, which enters the queue again. At 6 low's last
    # operation ends off-site and it finishes after its WAKE.
    assert out == [
        "0 RELEASE low", "0 QUEUE low A", "0 START low A1",
        "1 RELEASE mmm", "1 QUEUE mmm A", "1 RELEASE nnn", "1 QUEUE nnn A", "1 PREEMPT low A1", "1 QUEUE low A",
        "1 START mmm A1",
        "2 RELEASE ppp", "2 OUTSOURCE low A", "2 WAIT low OUTSOURCED", "2 QUEUE ppp A", "2 PREEMPT mmm A1",
        "2 QUEUE mmm A", "2 START ppp A1",
        "3 FINISH ppp A1", "3 DONE ppp", "3 START mmm A1",
        "5 FINISH mmm A1", "5 DONE mmm", "5 START nnn A1",
        "6 WAKE low", "6 DONE low",
        "8 FINISH nnn A1", "8 DONE nnn",
        "END 8", "JOB low DONE 6 1 1 1", "JOB mmm DONE 5 3 1 0", "JOB nnn DONE 8 3 4 0", "JOB ppp DONE 3 1 0 0",
        "MACHINE A1 8 5",
    ]


def test_outsourcing_smoke_and_witnesses():
    smoke(["outsourcing", "energy", "reserve", "fixtures", "cancel", "setups"], n_specs=12, n_workloads=12, seed=5)
    found = witnessed_changes("outsourcing", n_specs=10)
    assert found.get("add", 0) >= 8, found
    # The keys are the summaries up to " now ": the changes of the pick, the limit and the extra ticks.
    for key in ("An overloaded station", "A station is", "An outsourced operation"):
        assert found.get(key, 0) >= 7, (key, found)
