"""Blocked and held jobs and Warmup on hand-checked workloads: the order of `BREAK_START` and `LAUNCH` at the start of a
tick, a held job that is unblocked, the idle time of the warmup after a blocked job held the machine and after an `UP`
event, a freed child that never entered a queue, an outsourced operation for the buffer check without a move time, a
cancelled job that is still in a blocked list in its clean-up, the next operation of a job cancelled while blocked, a
held job admitted to an overloaded station and freed there, and the admissions of the WIP limit after a `WARMUP` event.
Each expected output is derived from the texts of the sections named in the comments."""

from factory_sim_helpers import run, spec_of

from staminabench.benchmarks.factory_sim.describe import spec_sections

HOLD = {"queued": "STAY", "busy": "FINISH", "free_to": "TAIL"}
BUFFERS = {"caps": [1, 1], "order": "FIFO"}
WARMUP = {"idle": 3, "ticks": 1, "cold": False, "with_setup": "SKIP"}
OUTSOURCING = {"limit": 2, "extra": 1, "pick": "ARRIVING"}


def section(spec, title):
    return dict(spec_sections(spec))[title]


def test_break_start_comes_before_the_launches_at_the_start_of_a_tick():
    spec = spec_of(stations=(1, 1), features={"shifts": {"period": 8, "brk": 2, "mode": "GO"},
                                              "cadence": {"period": 3, "pick": "FIFO", "point": "START"}})
    out = run(spec, """
        RELEASE at=4 name=aa prio=1 route=A1
    """)
    # aa is deferred to 6, the first tick of the break of ticks 6 and 7 (6 mod 8 is at least 6). Both happen before
    # step 1, and the Ticks section gives the sentence on BREAK_START first, so BREAK_START comes before LAUNCH. No
    # job starts in a break tick, so aa starts at 8, after BREAK_END.
    assert out == [
        "4 RELEASE aa", "4 DEFER aa 6",
        "6 BREAK_START", "6 LAUNCH aa", "6 QUEUE aa A",
        "8 BREAK_END", "8 START aa A1",
        "9 FINISH aa A1", "9 DONE aa",
        "END 9", "JOB aa DONE 9 1 2", "MACHINE A1 1 1", "MACHINE B1 0 0",
    ]


def test_held_job_that_is_unblocked_begins_its_move_and_is_held_when_it_ends():
    spec = spec_of(stations=(1, 1), transfer=1, features={"hold": HOLD, "buffers": BUFFERS})
    out = run(spec, """
        RELEASE at=0 name=aa prio=1 route=A2,B1
        RELEASE at=0 name=bb prio=1 route=B5
        RELEASE at=1 name=cc prio=1 route=B1
        HOLD at=2 name=aa
        FREE at=8 name=aa
    """)
    # aa ends on A1 at 2 and is blocked for B, whose queue holds cc: it holds A1. The HOLD keeps it blocked (a job in
    # any other state keeps its state). cc starts at 5 and ends at 6, and then aa is unblocked: as a held job that is
    # unblocked, it begins its move to B as any other job (WAIT MOVE). Its wait ends at 7 while it is held: no WAKE,
    # it enters the state HELD. FREE puts it in the queue of B, as a job whose wait for a move ended while it was
    # held. Blocked time: run steps 2 to 5.
    assert out == [
        "0 RELEASE aa", "0 QUEUE aa A", "0 RELEASE bb", "0 QUEUE bb B", "0 START aa A1", "0 START bb B1",
        "1 RELEASE cc", "1 QUEUE cc B",
        "2 FINISH aa A1", "2 BLOCKED aa B", "2 HELD aa",
        "5 FINISH bb B1", "5 DONE bb", "5 START cc B1",
        "6 FINISH cc B1", "6 DONE cc", "6 UNBLOCKED aa", "6 WAIT aa MOVE",
        "8 FREED aa", "8 QUEUE aa B", "8 START aa B1",
        "9 FINISH aa B1", "9 DONE aa",
        "END 9", "JOB aa DONE 9 3 0 4", "JOB bb DONE 5 5 0 0", "JOB cc DONE 6 1 4 0",
        "MACHINE A1 2 1", "MACHINE B1 7 3", "BUFFER A 0 0", "BUFFER B 1 0",
    ]


def test_idle_time_of_the_warmup_counts_from_the_finish_of_a_blocked_job_that_held_the_machine():
    spec = spec_of(stations=(1, 1), features={"warmup": WARMUP, "buffers": BUFFERS})
    out = run(spec, """
        RELEASE at=0 name=aa prio=1 route=A2,B1
        RELEASE at=0 name=bb prio=1 route=B5
        RELEASE at=1 name=cc prio=1 route=B1
        RELEASE at=3 name=dd prio=1 route=A1
    """)
    # aa ends on A1 at 2 with its FINISH event and is blocked for B, so it holds A1 until it is unblocked at 6. dd
    # then starts on A1 at 6: s is 2, the tick of the FINISH event of aa, so the idle time is 4 ticks, at least 3,
    # and A1 needs a warmup. On B1, cc left at 6, so aa needs none.
    assert out == [
        "0 RELEASE aa", "0 QUEUE aa A", "0 RELEASE bb", "0 QUEUE bb B", "0 START aa A1", "0 START bb B1",
        "1 RELEASE cc", "1 QUEUE cc B",
        "2 FINISH aa A1", "2 BLOCKED aa B",
        "3 RELEASE dd", "3 QUEUE dd A",
        "5 FINISH bb B1", "5 DONE bb", "5 START cc B1",
        "6 FINISH cc B1", "6 DONE cc", "6 UNBLOCKED aa", "6 QUEUE aa B", "6 START dd A1", "6 WARMUP A1",
        "6 START aa B1",
        "7 FINISH aa B1", "7 DONE aa",
        "8 FINISH dd A1", "8 DONE dd",
        "END 8", "JOB aa DONE 7 3 0 4", "JOB bb DONE 5 5 0 0", "JOB cc DONE 6 1 4 0", "JOB dd DONE 8 1 3 0",
        "MACHINE A1 3 2", "MACHINE B1 7 3", "WARMUPS A1 1", "WARMUPS B1 0", "BUFFER A 0 0", "BUFFER B 1 0",
    ]
    assert "s is the tick of that event also when the job then holds the machine as a blocked job" in section(
        spec, "Warmup")


def test_an_up_event_does_not_change_the_idle_time_of_the_warmup():
    spec = spec_of(stations=(1, 1), machine_pick="IDLE", features={"breakdowns": {"mode": "TAIL"}, "warmup": WARMUP})
    out = run(spec, """
        RELEASE at=0 name=aa prio=1 route=A1
        DOWN at=2 machine=A1
        UP at=4 machine=A1
        RELEASE at=4 name=bb prio=1 route=A1
    """)
    # aa leaves A1 at 1. The UP event at 4 counts as a job leaving A1 only for the machine choice of the dispatch
    # step, so for the warmup s stays 1: bb starts at 4 with an idle time of 3 ticks and needs a warmup.
    assert out == [
        "0 RELEASE aa", "0 QUEUE aa A", "0 START aa A1",
        "1 FINISH aa A1", "1 DONE aa",
        "2 DOWN A1",
        "4 UP A1", "4 RELEASE bb", "4 QUEUE bb A", "4 START bb A1", "4 WARMUP A1",
        "6 FINISH bb A1", "6 DONE bb",
        "END 6", "JOB aa DONE 1 1 0", "JOB bb DONE 6 1 0", "MACHINE A1 2 2", "MACHINE B1 0 0", "DOWNTIME A1 1 2",
        "DOWNTIME B1 0 0", "WARMUPS A1 1", "WARMUPS B1 0",
    ]
    assert ("The rules by which a machine counts as if its last job left it at another tick, for the machine choice "
            "of the dispatch step only (see Ticks), do not change s.") in section(spec, "Warmup")
    lowest = spec_of(stations=(1, 1), features={"breakdowns": {"mode": "TAIL"}, "warmup": WARMUP})
    assert "do not change s" not in section(lowest, "Warmup")


def test_freed_child_that_never_entered_a_queue_goes_to_its_head():
    spec = spec_of(stations=(1, 1), features={"split": {"queue": "HEAD", "prio": "SAME", "first": "CHILDREN"},
                                              "hold": HOLD, "buffers": BUFFERS})
    out = run(spec, """
        RELEASE at=0 name=pp prio=1 route=A2,S2,B3
        RELEASE at=0 name=bb prio=1 route=B5
        RELEASE at=1 name=cc prio=1 route=B1
        HOLD at=2 name=pp.1
        RELEASE at=7 name=dd prio=1 route=B1
        FREE at=7 name=pp.1
    """)
    # At 2 pp splits: its child pp.1 is blocked for B (cc fills it), then pp too, holding A1. pp.1 is held while
    # blocked. At 6 pp.1 is unblocked first and enters the state HELD instead of the queue of B; B still has room, so
    # pp is unblocked and starts on B1. At 7 dd enters the queue of B, and then the freed pp.1 enters a queue for the
    # first time, as a child of an S step: it goes to the head, before dd, and starts first at 9.
    assert out == [
        "0 RELEASE pp", "0 QUEUE pp A", "0 RELEASE bb", "0 QUEUE bb B", "0 START pp A1", "0 START bb B1",
        "1 RELEASE cc", "1 QUEUE cc B",
        "2 FINISH pp A1", "2 SPLIT pp pp.1", "2 BLOCKED pp.1 B", "2 BLOCKED pp B", "2 HELD pp.1",
        "5 FINISH bb B1", "5 DONE bb", "5 START cc B1",
        "6 FINISH cc B1", "6 DONE cc", "6 UNBLOCKED pp.1", "6 UNBLOCKED pp", "6 QUEUE pp B", "6 START pp B1",
        "7 RELEASE dd", "7 QUEUE dd B", "7 FREED pp.1", "7 QUEUE pp.1 B",
        "9 FINISH pp B1", "9 DONE pp", "9 START pp.1 B1",
        "12 FINISH pp.1 B1", "12 DONE pp.1", "12 START dd B1",
        "13 FINISH dd B1", "13 DONE dd",
        "END 13", "JOB pp DONE 9 5 0 4", "JOB bb DONE 5 5 0 0", "JOB cc DONE 6 1 4 0", "JOB pp.1 DONE 12 3 2 4",
        "JOB dd DONE 13 1 5 0", "MACHINE A1 2 1", "MACHINE B1 13 5", "BUFFER A 0 0", "BUFFER B 2 0",
    ]


def test_outsourced_operation_counts_as_started_for_the_buffer_check_without_a_move_time():
    spec = spec_of(stations=(1, 1), features={"buffers": {"caps": [1, 3], "order": "FIFO"},
                                              "outsourcing": OUTSOURCING})
    out = run(spec, """
        RELEASE at=0 name=xx prio=1 route=A2,B1,A1
        RELEASE at=0 name=bo prio=1 route=B9
        RELEASE at=1 name=bp prio=1 route=B1
        RELEASE at=1 name=bq prio=1 route=B1
        RELEASE at=2 name=aa prio=1 route=A5
        RELEASE at=3 name=ab prio=1 route=A1
    """)
    # At 2 xx moves to B: it passes the buffer check (2 jobs of 3), and the queue holds 2 jobs, so B outsources it
    # until 2 + 1 + 1 = 4. At 4 it moves to A. Its outsourced operation at B counts as the operation it started last,
    # so A is checked although xx started its last operation with a START event at A: ab fills A, and xx is blocked.
    # It is unblocked at 8, when ab has left the queue (at 7) and ended.
    assert out == [
        "0 RELEASE xx", "0 QUEUE xx A", "0 RELEASE bo", "0 QUEUE bo B", "0 START xx A1", "0 START bo B1",
        "1 RELEASE bp", "1 QUEUE bp B", "1 RELEASE bq", "1 QUEUE bq B",
        "2 FINISH xx A1", "2 OUTSOURCE xx B", "2 WAIT xx OUTSOURCED", "2 RELEASE aa", "2 QUEUE aa A",
        "2 START aa A1",
        "3 RELEASE ab", "3 QUEUE ab A",
        "4 WAKE xx", "4 BLOCKED xx A",
        "7 FINISH aa A1", "7 DONE aa", "7 START ab A1",
        "8 FINISH ab A1", "8 DONE ab", "8 UNBLOCKED xx", "8 QUEUE xx A", "8 START xx A1",
        "9 FINISH xx A1", "9 DONE xx", "9 FINISH bo B1", "9 DONE bo", "9 START bp B1",
        "10 FINISH bp B1", "10 DONE bp", "10 START bq B1",
        "11 FINISH bq B1", "11 DONE bq",
        "END 11", "JOB xx DONE 9 3 0 4 1", "JOB bo DONE 9 9 0 0 0", "JOB bp DONE 10 1 8 0 0",
        "JOB bq DONE 11 1 9 0 0", "JOB aa DONE 7 5 0 0 0", "JOB ab DONE 8 1 4 0 0",
        "MACHINE A1 9 4", "MACHINE B1 11 3", "BUFFER A 1 0", "BUFFER B 0 0",
    ]


def test_cancelled_blocked_job_is_not_blocked_for_the_station_of_its_replacement():
    spec = spec_of(stations=(1, 1), features={"replace": {"route": "REST", "queue": "TAIL"},
                                              "cancel": {"mode": "NOW"}, "buffers": BUFFERS})
    out = run(spec, """
        RELEASE at=0 name=aa prio=1 route=A1
        RELEASE at=0 name=bb prio=1 route=A1
        CANCEL at=1 name=bb
    """)
    # bb is blocked for A at 0, and it is still blocked at 1, when aa has left the queue of A and ended. The CANCEL
    # cancels it, and its replacement bbr, with the operation bb was blocked for, moves to A in the clean-up, before
    # bb leaves the blocked list. bb has terminated, so no other job is blocked for A, and A has room: bbr passes the
    # check and enters the queue.
    assert out == [
        "0 RELEASE aa", "0 QUEUE aa A", "0 RELEASE bb", "0 BLOCKED bb A", "0 START aa A1",
        "1 FINISH aa A1", "1 DONE aa", "1 CANCELLED bb", "1 REPLACE bb bbr", "1 QUEUE bbr A", "1 START bbr A1",
        "2 FINISH bbr A1", "2 DONE bbr",
        "END 2", "JOB aa DONE 1 1 0 0", "JOB bb CANCELLED 1 0 0 1", "JOB bbr DONE 2 1 0 0",
        "MACHINE A1 2 2", "MACHINE B1 0 0", "BUFFER A 1 0", "BUFFER B 0 0",
    ]
    assert "A job that has terminated is not blocked for any station" in section(spec, "Buffers")
    assert "A job that has terminated" not in section(spec_of(stations=(1, 1), features={"buffers": BUFFERS}),
                                                      "Buffers")


def test_replacement_of_a_job_cancelled_while_blocked_starts_with_the_operation_it_was_blocked_for():
    spec = spec_of(stations=(1, 1), features={"replace": {"route": "REST", "queue": "TAIL"},
                                              "cancel": {"mode": "NOW"}, "buffers": BUFFERS})
    out = run(spec, """
        RELEASE at=0 name=aa prio=1 route=A2,B1
        RELEASE at=0 name=bb prio=1 route=B3
        RELEASE at=1 name=cc prio=1 route=B1
        CANCEL at=2 name=aa
    """)
    # aa ends A2 at 2 and is blocked for B (cc fills it). Cancelled in the state BLOCKED, its next operation is B1,
    # the operation whose station it was blocked for, so aar gets the route B1. It moves to B and is blocked too (cc
    # still fills B); it holds no machine. It is unblocked at 4, when cc has left the queue (at 3) and ended.
    assert out == [
        "0 RELEASE aa", "0 QUEUE aa A", "0 RELEASE bb", "0 QUEUE bb B", "0 START aa A1", "0 START bb B1",
        "1 RELEASE cc", "1 QUEUE cc B",
        "2 FINISH aa A1", "2 BLOCKED aa B", "2 CANCELLED aa", "2 REPLACE aa aar", "2 BLOCKED aar B",
        "3 FINISH bb B1", "3 DONE bb", "3 START cc B1",
        "4 FINISH cc B1", "4 DONE cc", "4 UNBLOCKED aar", "4 QUEUE aar B", "4 START aar B1",
        "5 FINISH aar B1", "5 DONE aar",
        "END 5", "JOB aa CANCELLED 2 2 0 0", "JOB bb DONE 3 3 0 0", "JOB cc DONE 4 1 2 0", "JOB aar DONE 5 1 0 2",
        "MACHINE A1 2 1", "MACHINE B1 5 3", "BUFFER A 0 0", "BUFFER B 2 0",
    ]


def test_held_job_admitted_to_an_overloaded_station_and_freed_there_is_not_outsourced():
    spec = spec_of(stations=(1, 1), features={"hold": HOLD, "conwip": {"limit": 3, "pick": "FIFO", "free": "END"},
                                              "outsourcing": OUTSOURCING})
    out = run(spec, """
        RELEASE at=0 name=aa prio=1 route=A3
        RELEASE at=0 name=bb prio=1 route=A2
        RELEASE at=1 name=cc prio=1 route=A1
        RELEASE at=1 name=dd prio=1 route=A1
        HOLD at=1 name=dd
        FREE at=3 name=dd
    """)
    # dd is waitlisted (3 jobs in the factory) and held there. At 3 aa ends and leaves the factory, and dd is
    # admitted: it moves to A, whose queue holds bb and cc, but a held job that moves is not checked, and it enters
    # the state HELD. The FREE of the same tick puts it in the queue as a freed job, not as a job that moves, so A,
    # still with 2 jobs in its queue, does not outsource it either.
    assert out == [
        "0 RELEASE aa", "0 QUEUE aa A", "0 RELEASE bb", "0 QUEUE bb A", "0 START aa A1",
        "1 RELEASE cc", "1 QUEUE cc A", "1 RELEASE dd", "1 WAITLIST dd", "1 HELD dd",
        "3 FINISH aa A1", "3 DONE aa", "3 ADMIT dd", "3 FREED dd", "3 QUEUE dd A", "3 START bb A1",
        "5 FINISH bb A1", "5 DONE bb", "5 START cc A1",
        "6 FINISH cc A1", "6 DONE cc", "6 START dd A1",
        "7 FINISH dd A1", "7 DONE dd",
        "END 7", "JOB aa DONE 3 3 0 0", "JOB bb DONE 5 2 3 0", "JOB cc DONE 6 1 4 0", "JOB dd DONE 7 1 3 0",
        "MACHINE A1 7 4", "MACHINE B1 0 0",
    ]


def test_waitlisted_jobs_are_admitted_after_the_warmup_event_of_a_last_operation():
    spec = spec_of(stations=(1, 1), features={"warmup": {**WARMUP, "cold": True},
                                              "conwip": {"limit": 2, "pick": "FIFO", "free": "LAST"}})
    out = run(spec, """
        RELEASE at=0 name=aa prio=1 route=A1
        RELEASE at=0 name=bb prio=1 route=A1
        RELEASE at=0 name=cc prio=1 route=A1
    """)
    # cc is waitlisted. aa starts its last operation on A1, which has never held a job and needs a warmup (cold):
    # aa leaves the factory after the WARMUP event of that start, and cc is admitted then.
    assert out == [
        "0 RELEASE aa", "0 QUEUE aa A", "0 RELEASE bb", "0 QUEUE bb A", "0 RELEASE cc", "0 WAITLIST cc",
        "0 START aa A1", "0 WARMUP A1", "0 ADMIT cc", "0 QUEUE cc A",
        "2 FINISH aa A1", "2 DONE aa", "2 START bb A1",
        "3 FINISH bb A1", "3 DONE bb", "3 START cc A1",
        "4 FINISH cc A1", "4 DONE cc",
        "END 4", "JOB aa DONE 2 1 0", "JOB bb DONE 3 1 2", "JOB cc DONE 4 1 3",
        "MACHINE A1 3 3", "MACHINE B1 0 0", "WARMUPS A1 1", "WARMUPS B1 0",
    ]
    assert "after the `WARMUP` event of that start when the machine needs a warmup (see Warmup)" in section(
        spec, "WIP limit")
