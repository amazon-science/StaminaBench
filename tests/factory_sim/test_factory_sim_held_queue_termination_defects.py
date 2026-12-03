"""Hand-checked workloads and texts for four rules. By Hold, a held job in a queue counts for every rule but the rule
order, and by Outsourcing it can be outsourced. The general rule of Termination names the sections that change it. In
step 1 of Ticks, the defect sentence comes before the notes that follow the machines. Each expected output is derived
from the texts of the sections named in the comments."""

from factory_sim_helpers import run, spec_of

from staminabench.benchmarks.factory_sim.describe import spec_sections

HOLD = {"queued": "STAY", "busy": "LEAVE", "free_to": "HEAD"}


def section(spec, title):
    return dict(spec_sections(spec))[title]


def test_held_job_in_the_queue_counts_for_the_overload_and_is_outsourced():
    spec = spec_of(stations=(1,), rule="FIFO", preempt=False, urgent="HIGH",
                   features={"hold": HOLD, "outsourcing": {"limit": 2, "extra": 1, "pick": "LEAST"}})
    out = run(spec, """
        RELEASE at=0 name=aa prio=5 route=A4
        RELEASE at=1 name=bb prio=1 route=A2
        HOLD at=1 name=bb
        RELEASE at=2 name=cc prio=5 route=A2
        RELEASE at=3 name=dd prio=5 route=A2
        FREE at=8 name=bb
    """)
    # aa runs on A1 from 0 to 4. bb enters the queue at 1 and is held there, in the state QUEUED (Hold). At 2 the
    # queue holds bb alone, fewer than 2 jobs, so cc enters it. At 3 the queue holds bb and cc: the held job counts
    # for the overload as every other rule but the rule order counts it (Hold), so the station is overloaded. The
    # least urgent of bb, cc and dd (a larger number is more urgent) is bb, and a held job in the queue is one of the
    # jobs of the choice (Outsourcing): bb leaves the queue and is outsourced, its wait ends at 3 + 2 + 1 = 6, and
    # then dd enters the queue. At 6 bb is still held, so it enters the state HELD without a WAKE (Hold); its
    # outsourced operation was its last one, so it finishes its route only when it is freed, with DONE right after
    # FREED, at 8. cc and dd run on A1 from 4 to 6 and from 6 to 8. bb waited in the queue in run steps 1 and 2.
    assert out == [
        "0 RELEASE aa", "0 QUEUE aa A", "0 START aa A1",
        "1 RELEASE bb", "1 QUEUE bb A", "1 HELD bb",
        "2 RELEASE cc", "2 QUEUE cc A",
        "3 RELEASE dd", "3 OUTSOURCE bb A", "3 WAIT bb OUTSOURCED", "3 QUEUE dd A",
        "4 FINISH aa A1", "4 DONE aa", "4 START cc A1",
        "6 FINISH cc A1", "6 DONE cc", "6 START dd A1",
        "8 FINISH dd A1", "8 DONE dd", "8 FREED bb", "8 DONE bb",
        "END 9", "JOB aa DONE 4 4 0 0", "JOB bb DONE 8 0 2 1", "JOB cc DONE 6 2 2 0", "JOB dd DONE 8 2 3 0",
        "MACHINE A1 8 3",
    ]


def test_held_job_in_the_queue_counts_for_the_comparison_of_alternates():
    spec = spec_of(stations=(1, 1), rule="FIFO", preempt=False,
                   features={"hold": HOLD, "alternates": {"alt": ["B", "A"], "extra": False}})
    out = run(spec, """
        RELEASE at=0 name=aa prio=1 route=A3
        RELEASE at=1 name=bb prio=1 route=A2
        HOLD at=1 name=bb
        RELEASE at=2 name=cc prio=1 route=A2
        FREE at=5 name=bb
    """)
    # aa runs on A1 from 0 to 3. At 1 both queues are empty, so bb enters the queue of A, where it is held. At 2 the
    # queue of A holds bb, which counts for the comparison of the queues (Hold), and the queue of B is empty: cc moves
    # to B instead, with an operation of 2 ticks there, and runs on B1 from 2 to 4. A1 is idle from 3, but the rule
    # order of A leaves bb out, so it starts only when it is freed at 5, from its place in the queue, and ends at 7.
    assert out == [
        "0 RELEASE aa", "0 QUEUE aa A", "0 START aa A1",
        "1 RELEASE bb", "1 QUEUE bb A", "1 HELD bb",
        "2 RELEASE cc", "2 ALTERNATE cc B", "2 QUEUE cc B", "2 START cc B1",
        "3 FINISH aa A1", "3 DONE aa",
        "4 FINISH cc B1", "4 DONE cc",
        "5 FREED bb", "5 START bb A1",
        "7 FINISH bb A1", "7 DONE bb",
        "END 7", "JOB aa DONE 3 3 0", "JOB bb DONE 7 2 4", "JOB cc DONE 4 2 0", "MACHINE A1 5 2", "MACHINE B1 2 1",
    ]


def test_held_job_in_the_queue_counts_for_the_kanban_limit():
    spec = spec_of(stations=(1, 1), rule="FIFO", preempt=False,
                   features={"hold": HOLD, "kanban": {"cards": 1, "count": "QUEUE"}})
    out = run(spec, """
        RELEASE at=0 name=xx prio=1 route=B5
        RELEASE at=0 name=hh prio=1 route=B1
        HOLD at=0 name=hh
        RELEASE at=1 name=aa prio=1 route=A1,B1
        FREE at=3 name=hh
    """)
    # xx runs on B1 from 0 to 5; hh is held in the queue of B. From 1, aa waits in the queue of A: its next operation
    # is at B, whose machine holds xx, and whose queue holds hh, which counts for the kanban limit (Hold), so B cannot
    # take aa. Freeing hh at 3 changes nothing, as B1 is busy. At 5 B1 holds no job when A is served, so aa starts on
    # A1, and then hh starts on B1. At 6 aa ends on A1 and enters the queue of B (machine order), hh ends on B1, and aa
    # starts on B1 and ends at 7.
    assert out == [
        "0 RELEASE xx", "0 QUEUE xx B", "0 RELEASE hh", "0 QUEUE hh B", "0 HELD hh", "0 START xx B1",
        "1 RELEASE aa", "1 QUEUE aa A",
        "3 FREED hh",
        "5 FINISH xx B1", "5 DONE xx", "5 START aa A1", "5 START hh B1",
        "6 FINISH aa A1", "6 QUEUE aa B", "6 FINISH hh B1", "6 DONE hh", "6 START aa B1",
        "7 FINISH aa B1", "7 DONE aa",
        "END 7", "JOB xx DONE 5 5 0", "JOB hh DONE 6 1 5", "JOB aa DONE 7 2 4", "MACHINE A1 1 1", "MACHINE B1 7 3",
    ]


def test_held_job_in_the_queue_is_checked_by_the_queue_time_check():
    spec = spec_of(stations=(1, 1), rule="FIFO", preempt=False,
                   features={"qtime": {"limit": 5, "mode": "SCRAP"}, "hold": HOLD})
    out = run(spec, """
        RELEASE at=0 name=aa prio=1 route=A9
        RELEASE at=0 name=hh prio=1 route=A1
        HOLD at=0 name=hh
    """)
    # aa runs on A1 from 0 to 9. hh entered the queue of A at 0 and is held there; the queue-time check takes it as a
    # job of its queue (Hold), so at the end of the completion step of 5 its queue age is 5 and it is overdue and
    # scrapped. It waited in the queue in run steps 0 to 4.
    assert out == [
        "0 RELEASE aa", "0 QUEUE aa A", "0 RELEASE hh", "0 QUEUE hh A", "0 HELD hh", "0 START aa A1",
        "5 QTIME hh A", "5 SCRAPPED hh",
        "9 FINISH aa A1", "9 DONE aa",
        "END 9", "JOB aa DONE 9 9 0 0", "JOB hh SCRAPPED 5 0 5 1", "MACHINE A1 9 1", "MACHINE B1 0 0",
    ]


def test_texts_of_hold_and_outsourcing_decide_the_held_job_in_a_queue():
    features = {"hold": HOLD, "alternates": {"alt": ["B", "A"], "extra": False},
                "outsourcing": {"limit": 2, "extra": 1, "pick": "LEAST"}}
    spec = spec_of(stations=(1, 1), rule="FIFO", preempt=False, features=features)
    assert ("Only the rule order leaves it out: every other rule that counts the jobs of a queue or looks at them "
            "takes it as a job of its queue, such as the comparison of the queues (see Alternates) and the overload "
            "of a station (see Outsourcing).") in section(spec, "Hold")
    assert "A held job in the queue is one of the jobs of the queue for the choice" in section(spec, "Outsourcing")
    # A held job never stays in a queue when a queued job leaves its queue as it is held, and with the pick ARRIVING
    # no job of the queue is outsourced: then neither sentence is written.
    leave = spec_of(stations=(1, 1), rule="FIFO", preempt=False,
                    features=dict(features, hold=dict(HOLD, queued="LEAVE")))
    assert "Only the rule order leaves it out" not in section(leave, "Hold")
    assert "A held job in the queue is one of the jobs" not in section(leave, "Outsourcing")
    arriving = spec_of(stations=(1, 1), rule="FIFO", preempt=False,
                       features=dict(features, outsourcing={"limit": 2, "extra": 1, "pick": "ARRIVING"}))
    assert "A held job in the queue is one of the jobs" not in section(arriving, "Outsourcing")


def test_termination_names_the_sections_that_change_its_general_rule():
    core = spec_of(stations=(1, 1))
    assert "Other sections change this rule" not in section(core, "Termination")
    spec = spec_of(stations=(1, 1), features={
        "cancel": {"mode": "AFTER"}, "hold": HOLD, "maxflow": {"limit": 30, "mode": "AFTER", "point": "COMPLETION"},
        "outsourcing": {"limit": 2, "extra": 1, "pick": "LEAST"},
        "defects": {"every": 3, "count": "MACHINE", "queue": "HEAD"}})
    assert ("in the completion step, after its `FINISH` event, the simulator writes `DONE`, and the job enters the "
            "state `DONE`. Other sections change this rule for a job whose cancel is pending (see Cancelling), a held "
            "job whose outsourced last operation ends (see Hold), a job that expires while it is on a machine (see "
            "Maximum flow time), a job whose last operation is outsourced (see Outsourcing) and a job whose last "
            "operation is defective (see Defects). The tick of the step") in section(spec, "Termination")
    # A cancel or an expiry at once is no exception: the job then does not end its operation.
    now = spec_of(stations=(1, 1), features={"cancel": {"mode": "NOW"},
                                              "maxflow": {"limit": 30, "mode": "NOW", "point": "COMPLETION"}})
    assert "Other sections change this rule" not in section(now, "Termination")


def test_defect_repeats_at_its_machine_before_the_next_machine_and_the_expiries():
    spec = spec_of(stations=(2, 1), rule="FIFO", preempt=False,
                   features={"maxflow": {"limit": 25, "mode": "NOW", "point": "COMPLETION"},
                             "defects": {"every": 3, "count": "MACHINE", "queue": "HEAD"}})
    step = next(line for line in section(spec, "Ticks").splitlines() if line.startswith("1. "))
    assert step.endswith("and it goes on with its route (see Routes). A job whose operation is defective repeats it "
                         "instead of going on with its route (see Defects). After the last machine, the jobs that "
                         "reach the maximum flow time at tick t expire (see Maximum flow time).")
    out = run(spec, """
        RELEASE at=0 name=zz prio=1 route=A1,W30,A1
        RELEASE at=1 name=aa prio=1 route=A10
        RELEASE at=20 name=bb prio=1 route=A5
        RELEASE at=20 name=cc prio=1 route=A5
    """)
    # A1 ends zz's operation at 1 (its count is 1) and aa's at 11 (2); zz cures until 31. At 20 bb starts on A1 and
    # cc on A2. At 25 A1 ends bb's operation, its 3rd, which is defective: by step 1 of Ticks, bb repeats it at A1,
    # with DEFECT and its QUEUE at the head, before A2 ends cc's operation, and only then does zz, created at 0,
    # expire and get cancelled in its wait. bb starts again on A1 at 25 and ends at 30, the 4th operation of A1.
    assert out == [
        "0 RELEASE zz", "0 QUEUE zz A", "0 START zz A1",
        "1 FINISH zz A1", "1 WAIT zz CURE", "1 RELEASE aa", "1 QUEUE aa A", "1 START aa A1",
        "11 FINISH aa A1", "11 DONE aa",
        "20 RELEASE bb", "20 QUEUE bb A", "20 RELEASE cc", "20 QUEUE cc A", "20 START bb A1", "20 START cc A2",
        "25 FINISH bb A1", "25 DEFECT bb A1", "25 QUEUE bb A", "25 FINISH cc A2", "25 DONE cc",
        "25 EXPIRED zz", "25 CANCELLED zz", "25 START bb A1",
        "30 FINISH bb A1", "30 DONE bb",
        "END 30", "JOB zz CANCELLED 25 1 0 0", "JOB aa DONE 11 10 0 0", "JOB bb DONE 30 10 0 1",
        "JOB cc DONE 25 5 0 0", "MACHINE A1 21 4", "MACHINE A2 5 1", "MACHINE B1 0 0",
    ]
