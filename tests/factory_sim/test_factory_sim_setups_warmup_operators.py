"""Warmup, Operators and the state `BUSY` of the Jobs section on hand-checked workloads: the first start that needs a
setup, a machine that counts as idle for the reserve while no operator is free, and a job in a setup. Each expected
output is derived from the texts of the sections named in the comments."""

from factory_sim_helpers import run, spec_of


def test_first_start_that_needs_a_setup_needs_no_warmup():
    spec = spec_of(stations=(1,), rule="FIFO",
                   features={"setups": {"ticks": 1, "first": True},
                             "warmup": {"idle": 3, "ticks": 1, "cold": True, "with_setup": "SKIP"}})
    out = run(spec, """
        RELEASE at=0 name=aa prio=1 route=A2 fam=2
        RELEASE at=8 name=bb prio=1 route=A1 fam=2
    """)
    # A1 has never held a job, so it needs a setup at the first start (Setups: a machine without a family needs
    # one), and so no warmup for that start (Warmup). The setup takes run step 0, and aa is processed in run steps 1
    # and 2 and ends at 3. At 8, bb starts on A1, whose last job left it at 3: the idle time is 5, at least 3, and
    # the family is already 2, so A1 needs a warmup and no setup. The warmup takes run step 8, and bb is processed
    # in run step 9 and ends at 10.
    assert out == [
        "0 RELEASE aa", "0 QUEUE aa A", "0 START aa A1", "0 SETUP A1 2",
        "3 FINISH aa A1", "3 DONE aa",
        "8 RELEASE bb", "8 QUEUE bb A", "8 START bb A1", "8 WARMUP A1",
        "10 FINISH bb A1", "10 DONE bb",
        "END 10", "JOB aa DONE 3 2 0", "JOB bb DONE 10 1 0", "MACHINE A1 3 2", "SETUPS A1 2 1", "WARMUPS A1 1",
    ]


def test_machine_counts_as_idle_for_the_reserve_while_no_operator_is_free():
    spec = spec_of(stations=(2,), rule="FIFO", urgent="HIGH",
                   features={"operators": {"count": 1, "load": 2, "mode": "LOAD", "pick": "LOWEST"},
                             "reserve": {"prio": 4, "kept": "LAST"}})
    out = run(spec, """
        RELEASE at=0 name=aa prio=5 route=A5
        RELEASE at=0 name=bb prio=1 route=A1
    """)
    # aa is urgent and bb is not. At 0 both machines are idle, so aa starts on A1 and takes the only operator,
    # which stays with it for run steps 0 and 1 and is free again at the end of run step 1. At the end of the
    # dispatch steps of ticks 0 and 1 no operator is free, but that plays no part in whether A2 counts as idle
    # (Operators): A2 is the only machine that counts as idle and bb is queued, so both ticks count. From 2 the
    # operator is free, but A2 is the only idle machine and is kept, so bb cannot start: ticks 2 to 4 count too.
    # aa ends at 5; both machines are idle, so bb starts on A1, takes the operator, and ends at 6. The queue is
    # empty at the end of the dispatch step of 5. So the RESERVE line counts the 5 ticks 0 to 4. The operator was
    # with a job in run steps 0, 1 and 5.
    assert out == [
        "0 RELEASE aa", "0 QUEUE aa A", "0 RELEASE bb", "0 QUEUE bb A", "0 START aa A1",
        "5 FINISH aa A1", "5 DONE aa", "5 START bb A1",
        "6 FINISH bb A1", "6 DONE bb",
        "END 6", "JOB aa DONE 5 5 0", "JOB bb DONE 6 1 5", "MACHINE A1 6 2", "MACHINE A2 0 0", "OPERATOR 1 2 3",
        "RESERVE A 5",
    ]


def test_job_in_a_setup_is_busy():
    spec = spec_of(stations=(1,), rule="FIFO",
                   features={"setups": {"ticks": 2, "first": True},
                             "trace": {"until": "END", "follow": False, "mode": "PROCESSED"}})
    out = run(spec, """
        RELEASE at=0 name=aa prio=1 route=A2 fam=1
        TRACE at=1 name=aa
    """)
    # aa starts on A1 at 0, and A1, which has no family, is set up for it in run steps 0 and 1. At 1 aa is on the
    # machine for its operation, so it is BUSY although A1 does not process it in that run step (Jobs). Its TRACE
    # lines come only for the run steps 2 and 3, in which A1 processes it (Trace), and it ends at 4.
    assert out == [
        "0 RELEASE aa", "0 QUEUE aa A", "0 START aa A1", "0 SETUP A1 1",
        "1 TRACED aa BUSY",
        "2 TRACE aa A1 1", "3 TRACE aa A1 0",
        "4 FINISH aa A1", "4 DONE aa",
        "END 4", "JOB aa DONE 4 2 0", "MACHINE A1 2 1", "SETUPS A1 1 1",
    ]
