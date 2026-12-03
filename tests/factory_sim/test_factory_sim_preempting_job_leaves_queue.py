"""Step 5 of Ticks on hand-checked workloads: a preempting job that terminates or leaves the queue as the job on the
machine leaves it does not start. The preempting job is a child cancelled with its parent, or a job outsourced when the
replacement of its victim enters the queue."""

from factory_sim_helpers import run, spec_of

from staminabench.benchmarks.factory_sim.describe import spec_sections

DISPATCH_RULE = ("As the job on the machine leaves it, the rules of other sections can make the preempting job "
                 "terminate or leave the queue before it starts: then it does not start, the machine is idle, and the "
                 "simulator goes on with the dispatch of the station.")


def test_a_preempting_child_cancelled_with_its_parent_does_not_start():
    spec = spec_of(rule="PRIORITY", preempt=True, features={
        "split": {"queue": "TAIL", "prio": "SAME", "first": "JOB"},
        "orphans": {"mode": "CANCEL"},
        "cancel": {"mode": "AFTER"},
        "expedite": {"head": False, "allow": "ANY"},
    })
    out = run(spec, """
        RELEASE at=0 name=kor prio=5 route=A1,S2,A5
        CANCEL at=2 name=kor
        EXPEDITE at=2 name=kor.1 prio=9
    """)
    # kor ends A1 at 1 and takes S2: SPLIT, then kor moves to A first, then kor.1 (Splitting, JOB first). Equal
    # priorities keep queue order, so kor starts A5 on A1. At 2 the CANCEL finds kor on its machine: CANCEL_PENDING.
    # The EXPEDITE makes kor.1 more urgent than kor (9, a larger number is more urgent), so in the dispatch step
    # kor.1 preempts kor: PREEMPT, and right after it kor is cancelled (Cancelling). Its clean-up cancels its child
    # kor.1 (Orphans), the queued job that preempted it, which therefore does not start (step 5 of Ticks: a preempting
    # job that terminates as the job on the machine leaves it does not start).
    assert out == [
        "0 RELEASE kor", "0 QUEUE kor A", "0 START kor A1",
        "1 FINISH kor A1", "1 SPLIT kor kor.1", "1 QUEUE kor A", "1 QUEUE kor.1 A", "1 START kor A1",
        "2 CANCEL_PENDING kor", "2 EXPEDITED kor.1 9", "2 PREEMPT kor A1", "2 CANCELLED kor", "2 CANCELLED kor.1",
        "END 3", "JOB kor CANCELLED 2 2 0 -", "JOB kor.1 CANCELLED 2 0 1 kor",
        "MACHINE A1 2 2", "MACHINE B1 0 0", "MACHINE C1 0 0",
    ]
    assert DISPATCH_RULE in dict(spec_sections(spec))["Ticks"]


def test_a_preempting_job_outsourced_as_the_replacement_of_its_victim_enters_the_queue_does_not_start():
    spec = spec_of(rule="SRPT", features={
        "replace": {"route": "WHOLE", "queue": "TAIL"},
        "cancel": {"mode": "AFTER"},
        "outsourcing": {"limit": 2, "extra": 1, "pick": "LEAST"},
        "srpt": {"margin": 1, "ties": "QUEUE"},
    })
    out = run(spec, """
        RELEASE at=0 name=vic prio=5 route=A9
        RELEASE at=1 name=pob prio=1 route=A2
        RELEASE at=1 name=sic prio=9 route=A6
        CANCEL at=1 name=vic
    """)
    # vic starts A9 at 0 and has 8 ticks left at 1. At 1 pob and sic enter the queue of A (it holds 0, then 1 job),
    # and the CANCEL finds vic on its machine: CANCEL_PENDING. In the dispatch step pob, with the fewest ticks left
    # (2), is first and preempts vic (8 >= 2 + 1). vic is cancelled right after PREEMPT and replaced; vicr moves to A
    # as a released job, and the queue holds 2 jobs, so the station is overloaded: the least urgent of pob (1), sic
    # (9) and vicr (5) is pob, which leaves the queue and is outsourced before vicr enters. So pob does not start
    # (step 5 of Ticks), the machine is idle, and the dispatch goes on: sic (6 ticks) comes before vicr (9) and starts.
    # pob waits off-site until 1 + 2 + 1 = 4, when its last operation ends: WAKE and DONE.
    assert out == [
        "0 RELEASE vic", "0 QUEUE vic A", "0 START vic A1",
        "1 RELEASE pob", "1 QUEUE pob A", "1 RELEASE sic", "1 QUEUE sic A", "1 CANCEL_PENDING vic",
        "1 PREEMPT vic A1", "1 CANCELLED vic", "1 REPLACE vic vicr", "1 OUTSOURCE pob A", "1 WAIT pob OUTSOURCED",
        "1 QUEUE vicr A", "1 START sic A1",
        "4 WAKE pob", "4 DONE pob",
        "7 FINISH sic A1", "7 DONE sic", "7 START vicr A1",
        "16 FINISH vicr A1", "16 DONE vicr",
        "END 16", "JOB vic CANCELLED 1 1 0 0", "JOB pob DONE 4 0 0 1", "JOB sic DONE 7 6 0 0",
        "JOB vicr DONE 16 9 6 0", "MACHINE A1 16 3", "MACHINE B1 0 0", "MACHINE C1 0 0",
    ]
    assert DISPATCH_RULE in dict(spec_sections(spec))["Ticks"]
