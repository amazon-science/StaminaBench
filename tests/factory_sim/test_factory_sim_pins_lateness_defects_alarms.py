"""Hand-checked workloads and texts for four rules. In Reserve, a pin can still keep a job from preempting. In Late
boost, a job is late at tick d + 1 also before its `LATE` event. In Defects, a held job whose operation was defective
goes where Hold puts it when it is freed. In Queue alarms, the alarm length of a station is not the length of the Queue
histogram. Each expected output is derived from the texts of the sections named in the comments."""

import pytest
from factory_sim_helpers import run, spec_of

from staminabench.benchmarks.factory_sim.describe import spec_sections


def section(spec, title):
    return dict(spec_sections(spec))[title]


def test_pinned_job_whose_pin_machine_is_the_kept_machine_preempts_no_job():
    spec = spec_of(stations=(2, 1), rule="PRIORITY", preempt=True, urgent="HIGH",
                   features={"reserve": {"prio": 5, "kept": "LAST"},
                             "pinning": {"missing": "ANY", "mode": "PREFER"}})
    assert ("A pin can still keep the job from preempting (see Pinning): a job that its pin restricts and whose pin "
            "machine is the kept machine preempts no job.") in section(spec, "Reserve")
    out = run(spec, """
        RELEASE at=0 name=vv prio=1 route=A9
        RELEASE at=0 name=pp prio=4 route=B1,U2,A3
    """)
    # A larger number is more urgent; a job is urgent with a priority from 5 to 9, so vv and pp are not. At 0 both
    # machines of A are idle, so none is kept, and vv starts on A1. pp ends B1 at 1, takes U2 and enters the queue of
    # A. A2 is then the only idle machine of A, so it is kept, and pp, not urgent, cannot start on it. pp is more
    # urgent than vv, but its pin machine A2 counts as idle, so it preempts no job (Pinning, Reserve): it waits until
    # vv ends at 9. Then both machines are idle, none is kept, and pp starts on its pin machine A2. The reserve line
    # counts the ticks 1 to 8, at the end of whose dispatch step A2 was the only idle machine and pp was queued.
    assert out == [
        "0 RELEASE vv", "0 QUEUE vv A", "0 RELEASE pp", "0 QUEUE pp B", "0 START vv A1", "0 START pp B1",
        "1 FINISH pp B1", "1 PIN pp 2", "1 QUEUE pp A",
        "9 FINISH vv A1", "9 DONE vv", "9 START pp A2",
        "12 FINISH pp A2", "12 DONE pp",
        "END 12", "JOB vv DONE 9 9 0", "JOB pp DONE 12 4 8",
        "MACHINE A1 9 1", "MACHINE A2 3 1", "MACHINE B1 1 1", "RESERVE A 8", "RESERVE B 0",
        "PINS A1 0", "PINS A2 1", "PINS B1 0",
    ]


def test_job_is_late_before_its_late_event_in_the_launch_of_the_release_queue():
    spec = spec_of(stations=(1, 1), rule="FIFO", preempt=False, urgent="HIGH", features={
        "duedates": {"preempt": False, "ties": "QUEUE"}, "lateboost": {"levels": 2, "mode": "FLAT"},
        "cadence": {"period": 4, "pick": "FIFO", "point": "START"},
        "outsourcing": {"limit": 2, "extra": 1, "pick": "LEAST"}})
    assert ("A job is late at tick d + 1 also before its `LATE` event, in the rules that act at that tick before the "
            "`LATE` events (see Ticks).") in section(spec, "Late boost")
    assert "Before step 1, the jobs whose due date is t − 1 write `LATE` (see Late boost)." in section(spec, "Ticks")
    out = run(spec, """
        RELEASE at=0 name=aa prio=5 route=A12
        RELEASE at=4 name=bb prio=5 route=A2
        RELEASE at=4 name=cc prio=5 route=A2
        RELEASE at=5 name=dd prio=4 route=A2 due=7
    """)
    # aa runs on A1 from 0 to 12. bb and cc enter the queue of A at 4 (cc finds one job there). dd is deferred to 8.
    # At 8 the release queue goes on before the LATE events (Ticks): dd moves to A, whose queue holds bb and cc, so A
    # is overloaded. dd, due at 7, is late at 8 already, before its LATE event, so its effective priority is 4 + 2 =
    # 6, and the least urgent jobs are bb and cc (5): cc, the last of them, is outsourced, and dd enters the queue.
    # Then dd writes LATE. cc's wait ends at 8 + 2 + 1 = 11, and it finishes its route there. bb starts at 12, dd at
    # 14; dd ends at 16, with a tardiness of 16 − 7 = 9.
    assert out == [
        "0 RELEASE aa", "0 QUEUE aa A", "0 START aa A1",
        "4 RELEASE bb", "4 QUEUE bb A", "4 RELEASE cc", "4 QUEUE cc A",
        "5 RELEASE dd", "5 DEFER dd 8",
        "8 LAUNCH dd", "8 OUTSOURCE cc A", "8 WAIT cc OUTSOURCED", "8 QUEUE dd A", "8 LATE dd",
        "11 WAKE cc", "11 DONE cc",
        "12 FINISH aa A1", "12 DONE aa", "12 START bb A1",
        "14 FINISH bb A1", "14 DONE bb", "14 START dd A1",
        "16 FINISH dd A1", "16 DONE dd",
        "END 16", "JOB aa DONE 12 12 0 0 -", "JOB bb DONE 14 2 8 0 -", "JOB cc DONE 11 0 4 1 -",
        "JOB dd DONE 16 2 6 0 9", "MACHINE A1 16 3", "MACHINE B1 0 0",
    ]


DEFECT_WORKLOAD = """
    RELEASE at=0 name=aa prio=1 route=A1
    RELEASE at=0 name=bb prio=1 route=A1
    RELEASE at=0 name=cc prio=1 route=A2
    RELEASE at=0 name=dd prio=1 route=A1
    RELEASE at=0 name=ee prio=1 route=A1
    RELEASE at=0 name=ff prio=1 route=A1
    HOLD at=3 name=cc
    FREE at=5 name=cc
"""
# aa, bb and cc start on A1 at 0, 1 and 2 in queue order (FIFO). cc is held at 3 while it is on A1 and stays there.
# At 4 its FINISH is the 3rd one of A1, so the operation is defective: DEFECT, and the held job enters the state HELD
# instead of the queue (Defects), without a QUEUE. dd runs from 4 to 5. At 5 cc is freed and goes on as a job that
# was held instead of entering a queue: it enters the queue of A at the place that Hold gives a freed job.
COMMON = [
    "0 RELEASE aa", "0 QUEUE aa A", "0 RELEASE bb", "0 QUEUE bb A", "0 RELEASE cc", "0 QUEUE cc A",
    "0 RELEASE dd", "0 QUEUE dd A", "0 RELEASE ee", "0 QUEUE ee A", "0 RELEASE ff", "0 QUEUE ff A",
    "0 START aa A1", "1 FINISH aa A1", "1 DONE aa", "1 START bb A1", "2 FINISH bb A1", "2 DONE bb", "2 START cc A1",
    "3 HELD cc", "4 FINISH cc A1", "4 DEFECT cc A1", "4 START dd A1",
    "5 FINISH dd A1", "5 DONE dd", "5 FREED cc", "5 QUEUE cc A",
]


@pytest.mark.parametrize("free_to, queue, rest", [
    # Hold puts cc at the head, before ee and ff, and not at the tail, the place of Defects: cc runs from 5 to 7. The
    # 6th FINISH of A1, ee's at 8, is defective: ee enters the queue at its tail, after ff, and runs from 9 to 10.
    ("HEAD", "TAIL", [
        "5 START cc A1", "7 FINISH cc A1", "7 DONE cc", "7 START ee A1",
        "8 FINISH ee A1", "8 DEFECT ee A1", "8 QUEUE ee A", "8 START ff A1",
        "9 FINISH ff A1", "9 DONE ff", "9 START ee A1", "10 FINISH ee A1", "10 DONE ee",
        "END 10", "JOB aa DONE 1 1 0 0", "JOB bb DONE 2 1 1 0", "JOB cc DONE 7 4 2 1", "JOB dd DONE 5 1 4 0",
        "JOB ee DONE 10 2 8 1", "JOB ff DONE 9 1 8 0", "MACHINE A1 10 8", "MACHINE B1 0 0"]),
    # Hold puts cc at the tail, after ee and ff, and not at the head, the place of Defects. The 6th FINISH of A1,
    # ff's at 7, is defective: ff enters the queue at its head, before cc, and runs again from 7 to 8.
    ("TAIL", "HEAD", [
        "5 START ee A1", "6 FINISH ee A1", "6 DONE ee", "6 START ff A1",
        "7 FINISH ff A1", "7 DEFECT ff A1", "7 QUEUE ff A", "7 START ff A1",
        "8 FINISH ff A1", "8 DONE ff", "8 START cc A1", "10 FINISH cc A1", "10 DONE cc",
        "END 10", "JOB aa DONE 1 1 0 0", "JOB bb DONE 2 1 1 0", "JOB cc DONE 10 4 5 1", "JOB dd DONE 5 1 4 0",
        "JOB ee DONE 6 1 5 0", "JOB ff DONE 8 2 6 1", "MACHINE A1 10 8", "MACHINE B1 0 0"]),
])
def test_freed_job_after_a_defective_operation_goes_where_hold_puts_it(free_to, queue, rest):
    spec = spec_of(stations=(1, 1), rule="FIFO", preempt=False, features={
        "hold": {"queued": "STAY", "busy": "FINISH", "free_to": free_to},
        "defects": {"every": 3, "count": "MACHINE", "queue": queue}})
    text = section(spec, "Defects")
    assert (f"When it is freed, it goes on by the rules of Hold as a job that was held instead of entering a queue: it "
            f"enters the queue of the station of the operation at its {free_to.lower()}, the place that Hold gives a "
            f"freed job, and not at its {queue.lower()}, the place that this section gives.") in text
    assert run(spec, DEFECT_WORKLOAD) == COMMON + rest


def test_alarm_length_is_not_the_load_of_the_queue_histogram():
    spec = spec_of(stations=(1, 1), rule="FIFO", preempt=False, features={
        "histogram": {"count": "LOAD", "form": "FULL"}, "alarm": {"level": 3, "clear": "EMPTY", "count": "QUEUE"}})
    assert ("The alarm length of a station at a moment is the number of jobs in its queue at that moment."
            in section(spec, "Queue alarms"))
    assert "length of a station" not in section(spec, "Queue alarms").replace("alarm length of a station", "")
    out = run(spec, """
        RELEASE at=0 name=aa prio=1 route=A2
        RELEASE at=0 name=bb prio=1 route=A2
        RELEASE at=0 name=cc prio=1 route=A2
        RELEASE at=0 name=dd prio=1 route=A2
    """)
    # After the dispatch step of 0, aa is on A1 and bb, cc and dd are queued: the alarm length of A is 3, its queue
    # alone, so the alarm goes on with 3 (with the load of the histogram it would be 4). It stays on with the alarm
    # lengths 2 and 1 and goes off at 6, when dd starts and the queue is empty: on in the run steps 0 to 5. The
    # histogram counts the load: 4 in ticks 0 and 1, 3 in 2 and 3, 2 in 4 and 5, 1 in 6 and 7.
    assert out == [
        "0 RELEASE aa", "0 QUEUE aa A", "0 RELEASE bb", "0 QUEUE bb A", "0 RELEASE cc", "0 QUEUE cc A",
        "0 RELEASE dd", "0 QUEUE dd A", "0 START aa A1", "0 ALARM A 3",
        "2 FINISH aa A1", "2 DONE aa", "2 START bb A1",
        "4 FINISH bb A1", "4 DONE bb", "4 START cc A1",
        "6 FINISH cc A1", "6 DONE cc", "6 START dd A1", "6 CLEAR A 0",
        "8 FINISH dd A1", "8 DONE dd",
        "END 8", "JOB aa DONE 2 2 0", "JOB bb DONE 4 2 2", "JOB cc DONE 6 2 4", "JOB dd DONE 8 2 6",
        "MACHINE A1 8 4", "MACHINE B1 0 0", "HISTOGRAM A 0 2 2 2 2", "HISTOGRAM B 8", "ALARMS A 1 6", "ALARMS B 0 0",
    ]
