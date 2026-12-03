"""Preemption by hot jobs where Hot lots meets Preemption guard, SRPT and EDD, on hand-checked workloads. Each expected
output is derived from the texts of the sections named in the comments."""

from factory_sim_helpers import run, spec_of


def test_hot_job_preempts_under_srpt_without_the_margin():
    spec = spec_of(stations=(1,), rule="SRPT",
                   features={"hotlots": {"preempt": True, "victim": "TICKS"}, "srpt": {"margin": 2, "ties": "QUEUE"}})
    out = run(spec, """
        RELEASE at=0 name=aa prio=3 route=A5
        RELEASE at=1 name=hh prio=5 route=A6 hot=1
    """)
    # At 1, aa has 4 ticks left on A1 and the hot hh, with 6, is first in rule order. The condition of SRPT, at
    # least 2 more ticks left than the first job, is not among the rules that apply to the hot preemption, so hh
    # preempts aa although aa has fewer ticks left. aa enters the queue at its tail with its 4 ticks left. hh is
    # processed in ticks 1 to 6 and ends at 7, when aa starts again; aa is processed in ticks 7 to 10.
    assert out == [
        "0 RELEASE aa", "0 QUEUE aa A", "0 START aa A1",
        "1 RELEASE hh", "1 QUEUE hh A", "1 PREEMPT aa A1", "1 QUEUE aa A", "1 START hh A1",
        "7 FINISH hh A1", "7 DONE hh", "7 START aa A1",
        "11 FINISH aa A1", "11 DONE aa",
        "END 11", "JOB aa DONE 11 5 6", "JOB hh DONE 7 6 0", "MACHINE A1 11 3",
    ]


def test_hot_job_without_due_date_preempts_under_edd():
    spec = spec_of(stations=(1,), rule="EDD",
                   features={"duedates": {"preempt": True, "ties": "QUEUE"},
                             "hotlots": {"preempt": True, "victim": "TICKS"}})
    out = run(spec, """
        RELEASE at=0 name=aa prio=3 route=A5 due=3
        RELEASE at=1 name=hh prio=5 route=A2 hot=1
    """)
    # Under EDD alone, a job without a due date never preempts. That condition does not apply to the hot
    # preemption: at 1 the hot hh, with no due date, preempts aa, the only job that is not hot on a machine. hh
    # ends at 3, and aa, with 4 ticks left, is processed in ticks 3 to 6: its tardiness is 7 - 3 = 4.
    assert out == [
        "0 RELEASE aa", "0 QUEUE aa A", "0 START aa A1",
        "1 RELEASE hh", "1 QUEUE hh A", "1 PREEMPT aa A1", "1 QUEUE aa A", "1 START hh A1",
        "3 FINISH hh A1", "3 DONE hh", "3 START aa A1",
        "7 FINISH aa A1", "7 DONE aa",
        "END 7", "JOB aa DONE 7 5 2 4", "JOB hh DONE 3 2 0 -", "MACHINE A1 7 3",
    ]


def test_hot_job_preempts_a_more_urgent_job_that_is_not_hot_and_picks_the_least_urgent_one():
    spec = spec_of(stations=(2,), rule="PRIORITY", preempt=True, urgent="HIGH",
                   features={"hotlots": {"preempt": True, "victim": "URGENCY"}})
    out = run(spec, """
        RELEASE at=0 name=aa prio=8 route=A6
        RELEASE at=0 name=bb prio=9 route=A6
        RELEASE at=1 name=hh prio=1 route=A2 hot=1
    """)
    # At 0, bb, the more urgent, starts on A1 and aa on A2. At 1 the hot hh (priority 1) is first in rule order
    # and preempts a job that is not hot even when it is more urgent than hh: among aa (8) and bb (9), the least
    # urgent one, aa. The condition of PRIORITY, that the first job is more urgent, does not apply. At 2 aa is
    # first in the queue but is not hot, so it cannot preempt hh, and bb is more urgent than aa. hh ends at 3 and
    # aa starts again on A2 with 5 ticks left; bb ends at 6 and aa at 8.
    assert out == [
        "0 RELEASE aa", "0 QUEUE aa A", "0 RELEASE bb", "0 QUEUE bb A", "0 START bb A1", "0 START aa A2",
        "1 RELEASE hh", "1 QUEUE hh A", "1 PREEMPT aa A2", "1 QUEUE aa A", "1 START hh A2",
        "3 FINISH hh A2", "3 DONE hh", "3 START aa A2",
        "6 FINISH bb A1", "6 DONE bb",
        "8 FINISH aa A2", "8 DONE aa",
        "END 8", "JOB aa DONE 8 6 2", "JOB bb DONE 6 6 0", "JOB hh DONE 3 2 0", "MACHINE A1 6 1", "MACHINE A2 8 3",
    ]


SRPT_GUARD = {"hotlots": {"preempt": True, "victim": "TICKS"}, "preemptguard": {"guard": 2, "mode": "LONG"},
              "srpt": {"margin": 2, "ties": "QUEUE"}}


def test_guarded_job_that_is_not_hot_lets_the_hot_job_preempt_a_hot_job_by_srpt():
    spec = spec_of(stations=(2,), rule="SRPT", features=SRPT_GUARD)
    out = run(spec, """
        RELEASE at=0 name=cc prio=3 route=A9
        RELEASE at=1 name=ha prio=3 route=A8 hot=1
        RELEASE at=2 name=hb prio=3 route=A3 hot=1
    """)
    # At 2, cc (not hot) has run count 2 and is guarded; ha (hot) has run count 1, is not guarded and has 7 ticks
    # left. The hot hb (3 ticks) is first in rule order. No job that is not hot is left after the guard, so hb
    # preempts by SRPT among the hot jobs: ha has 7 - 3 = 4 more ticks left, at least 2, so hb preempts ha. hb
    # ends at 5 and ha starts again on A2 with 7 ticks left, ending at 12; cc ends at 9.
    assert out == [
        "0 RELEASE cc", "0 QUEUE cc A", "0 START cc A1",
        "1 RELEASE ha", "1 QUEUE ha A", "1 START ha A2",
        "2 RELEASE hb", "2 QUEUE hb A", "2 PREEMPT ha A2", "2 QUEUE ha A", "2 START hb A2",
        "5 FINISH hb A2", "5 DONE hb", "5 START ha A2",
        "9 FINISH cc A1", "9 DONE cc",
        "12 FINISH ha A2", "12 DONE ha",
        "END 12", "JOB cc DONE 9 9 0", "JOB ha DONE 12 8 3", "JOB hb DONE 5 3 0", "MACHINE A1 9 1",
        "MACHINE A2 11 3",
    ]


def test_hot_job_preempting_a_hot_job_by_srpt_needs_the_margin():
    spec = spec_of(stations=(2,), rule="SRPT", features=SRPT_GUARD)
    out = run(spec, """
        RELEASE at=0 name=cc prio=3 route=A9
        RELEASE at=1 name=ha prio=3 route=A8 hot=1
        RELEASE at=2 name=hb prio=3 route=A6 hot=1
    """)
    # As above, but hb has 6 ticks: the dispatching rule applies with all its conditions, and ha has only
    # 7 - 6 = 1 more tick left, less than 2, so no job is preempted. cc and ha both end at 9; hb starts on A1, the
    # first idle machine in machine order, and ends at 15.
    assert out == [
        "0 RELEASE cc", "0 QUEUE cc A", "0 START cc A1",
        "1 RELEASE ha", "1 QUEUE ha A", "1 START ha A2",
        "2 RELEASE hb", "2 QUEUE hb A",
        "9 FINISH cc A1", "9 DONE cc", "9 FINISH ha A2", "9 DONE ha", "9 START hb A1",
        "15 FINISH hb A1", "15 DONE hb",
        "END 15", "JOB cc DONE 9 9 0", "JOB ha DONE 9 8 0", "JOB hb DONE 15 6 7", "MACHINE A1 15 2",
        "MACHINE A2 8 1",
    ]


def test_guarded_job_that_is_not_hot_lets_the_hot_job_preempt_a_hot_job_by_edd():
    spec = spec_of(stations=(2,), rule="EDD",
                   features={"duedates": {"preempt": True, "ties": "QUEUE"},
                             "hotlots": {"preempt": True, "victim": "TICKS"},
                             "preemptguard": {"guard": 2, "mode": "LONG"}})
    out = run(spec, """
        RELEASE at=0 name=cc prio=3 route=A9
        RELEASE at=1 name=ha prio=3 route=A8 hot=1
        RELEASE at=2 name=hb prio=3 route=A3 due=10 hot=1
    """)
    # At 2, cc (not hot) is guarded with run count 2 and ha (hot, no due date) is not guarded with run count 1. No
    # job that is not hot is left, so the hot hb preempts by EDD among the hot jobs: ha has no due date, so it
    # counts as due later than hb, and hb preempts it. The run is the one of the SRPT case; hb ends at 5, before
    # its due date 10, so its tardiness is 0.
    assert out == [
        "0 RELEASE cc", "0 QUEUE cc A", "0 START cc A1",
        "1 RELEASE ha", "1 QUEUE ha A", "1 START ha A2",
        "2 RELEASE hb", "2 QUEUE hb A", "2 PREEMPT ha A2", "2 QUEUE ha A", "2 START hb A2",
        "5 FINISH hb A2", "5 DONE hb", "5 START ha A2",
        "9 FINISH cc A1", "9 DONE cc",
        "12 FINISH ha A2", "12 DONE ha",
        "END 12", "JOB cc DONE 9 9 0 -", "JOB ha DONE 12 8 3 -", "JOB hb DONE 5 3 0 0", "MACHINE A1 9 1",
        "MACHINE A2 11 3",
    ]
