"""Hand-checked workloads where Rerouting, Splitting, Status, Maximum flow time, Tooling, Promotion and Outsourcing
meet: a REROUTE command for a blocked job, the move of a child to an alternate, the order of the lines at the end of the
run step, the expiry of a child, the tool block of a queue, and outsourced operations during a promotion and for held or
freed jobs. Each expected output is derived from the texts of the sections named in the comments."""

from factory_sim_helpers import run, spec_of

BUFFERS = {"caps": [1, 1, 1], "order": "FIFO"}
REROUTE = {"mode": "AFTER"}


def test_reroute_of_a_blocked_job_frees_its_machine_and_gives_it_the_ticks_of_the_new_operation():
    spec = spec_of(stations=(1, 1, 1), features={"reroute": REROUTE, "buffers": BUFFERS})
    out = run(spec, """
        RELEASE at=0 name=aa prio=1 route=A1,B5
        RELEASE at=0 name=bb prio=1 route=B3
        RELEASE at=0 name=cc prio=1 route=B1
        REROUTE at=2 name=aa route=C2
        RELEASE at=2 name=dd prio=1 route=A1
    """)
    # At 0 cc is blocked for B, whose queue holds bb. At 1 aa ends A1 and is blocked for B, as cc is blocked for it,
    # and aa holds A1 (Buffers); cc is unblocked and fills the queue of B. At 2 the REROUTE command takes aa out of
    # the blocked list without an UNBLOCKED event, A1 is no longer held, and aa goes on with its route as a queued
    # job does: its next operation B5 is replaced by C2, it moves to C, which has room, with the 2 ticks of C2
    # (Rerouting). dd, released after it, starts on A1, which is no longer held, and aa starts on C1, so aa ends at
    # 4, not 5 ticks after its unblocking. aa was blocked in the run step of tick 1 only.
    assert out == [
        "0 RELEASE aa", "0 QUEUE aa A", "0 RELEASE bb", "0 QUEUE bb B", "0 RELEASE cc", "0 BLOCKED cc B",
        "0 START aa A1", "0 START bb B1",
        "1 FINISH aa A1", "1 BLOCKED aa B", "1 UNBLOCKED cc", "1 QUEUE cc B",
        "2 REROUTE aa", "2 QUEUE aa C", "2 RELEASE dd", "2 QUEUE dd A", "2 START dd A1", "2 START aa C1",
        "3 FINISH dd A1", "3 DONE dd", "3 FINISH bb B1", "3 DONE bb", "3 START cc B1",
        "4 FINISH cc B1", "4 DONE cc", "4 FINISH aa C1", "4 DONE aa",
        "END 4", "JOB aa DONE 4 3 0 1", "JOB bb DONE 3 3 0 0", "JOB cc DONE 4 1 2 1", "JOB dd DONE 3 1 0 0",
        "MACHINE A1 2 2", "MACHINE B1 4 2", "MACHINE C1 2 1", "BUFFER A 0 0", "BUFFER B 2 0", "BUFFER C 0 0",
    ]


def test_reroute_of_a_blocked_job_to_the_same_station_checks_the_buffer_again():
    spec = spec_of(stations=(1, 1), features={"reroute": REROUTE, "buffers": {"caps": [1, 1], "order": "FIFO"}})
    out = run(spec, """
        RELEASE at=0 name=bb prio=1 route=B3
        RELEASE at=0 name=cc prio=1 route=B1
        RELEASE at=0 name=ee prio=1 route=B2
        REROUTE at=1 name=cc route=B4
    """)
    # At 0 cc and then ee are blocked for B, whose queue holds bb until it starts. At 1, before the blocked jobs are
    # unblocked, the REROUTE command takes cc out of the blocked list; its new move to B is checked again: B has room,
    # but ee is blocked for it, so cc is blocked again, at the tail of the list (Rerouting, Buffers). So ee is
    # unblocked first, at 1. cc is unblocked at 4, once ee has started (at 3) and left the queue, and it has the 4
    # ticks of B4: it starts at 5, when ee ends, and ends at 9.
    assert out == [
        "0 RELEASE bb", "0 QUEUE bb B", "0 RELEASE cc", "0 BLOCKED cc B", "0 RELEASE ee", "0 BLOCKED ee B",
        "0 START bb B1",
        "1 REROUTE cc", "1 BLOCKED cc B", "1 UNBLOCKED ee", "1 QUEUE ee B",
        "3 FINISH bb B1", "3 DONE bb", "3 START ee B1",
        "4 UNBLOCKED cc", "4 QUEUE cc B",
        "5 FINISH ee B1", "5 DONE ee", "5 START cc B1",
        "9 FINISH cc B1", "9 DONE cc",
        "END 9", "JOB bb DONE 3 3 0 0", "JOB cc DONE 9 4 1 4", "JOB ee DONE 5 2 2 1",
        "MACHINE A1 0 0", "MACHINE B1 9 3", "BUFFER A 0 0", "BUFFER B 3 0",
    ]


def test_reroute_of_a_held_blocked_job_puts_it_in_the_state_held():
    spec = spec_of(stations=(1, 1), features={
        "reroute": REROUTE, "hold": {"queued": "LEAVE", "busy": "FINISH", "free_to": "TAIL"},
        "buffers": {"caps": [1, 1], "order": "FIFO"}})
    out = run(spec, """
        RELEASE at=0 name=bb prio=1 route=B3
        RELEASE at=0 name=cc prio=1 route=B1
        HOLD at=1 name=cc
        REROUTE at=1 name=cc route=A2
        FREE at=2 name=cc
    """)
    # cc is blocked for B at 0. At 1 it is held and keeps its state (Hold); the REROUTE command takes it out of the
    # blocked list, and as a held job does not go on with its route, it enters the state HELD (Rerouting). At 2 it is
    # freed and goes on with its route: it takes the first step of the new route, A2, and starts on A1 at once.
    assert out == [
        "0 RELEASE bb", "0 QUEUE bb B", "0 RELEASE cc", "0 BLOCKED cc B", "0 START bb B1",
        "1 HELD cc", "1 REROUTE cc",
        "2 FREED cc", "2 QUEUE cc A", "2 START cc A1",
        "3 FINISH bb B1", "3 DONE bb",
        "4 FINISH cc A1", "4 DONE cc",
        "END 4", "JOB bb DONE 3 3 0 0", "JOB cc DONE 4 2 0 1", "MACHINE A1 2 1", "MACHINE B1 3 1",
        "BUFFER A 0 0", "BUFFER B 1 0",
    ]


def test_children_move_to_an_alternate_and_are_blocked_as_any_moving_job():
    spec = spec_of(stations=(1, 1), features={
        "split": {"queue": "TAIL", "prio": "SAME", "first": "JOB"},
        "buffers": {"caps": [1, 1], "order": "FIFO"}, "alternates": {"alt": ["B", "A"], "extra": False}})
    out = run(spec, """
        RELEASE at=0 name=xx prio=1 route=B4
        RELEASE at=0 name=pp prio=1 route=A1,S3,B2
    """)
    # At 1 pp ends A1 and splits; the job goes on first (first JOB): the queues of B and A are both empty, so it
    # moves to B and enters its queue. Then each child moves by every rule of a move (Splitting): for pp.1 the queue
    # of B holds more jobs than that of its alternate A, so it moves to A (ALTERNATE, an A2 operation), which has
    # room; for pp.2 both queues hold 1 job, so it moves to B, which has no room: it is blocked, and holds no machine.
    # pp.1 starts on A1 at once. pp starts on B1 at 4, when xx ends; pp.2 is unblocked at 5, as B has room only once
    # pp has left the queue, and starts at 6.
    assert out == [
        "0 RELEASE xx", "0 QUEUE xx B", "0 RELEASE pp", "0 QUEUE pp A", "0 START pp A1", "0 START xx B1",
        "1 FINISH pp A1", "1 SPLIT pp pp.1", "1 SPLIT pp pp.2", "1 QUEUE pp B", "1 ALTERNATE pp.1 A",
        "1 QUEUE pp.1 A", "1 BLOCKED pp.2 B", "1 START pp.1 A1",
        "3 FINISH pp.1 A1", "3 DONE pp.1",
        "4 FINISH xx B1", "4 DONE xx", "4 START pp B1",
        "5 UNBLOCKED pp.2", "5 QUEUE pp.2 B",
        "6 FINISH pp B1", "6 DONE pp", "6 START pp.2 B1",
        "8 FINISH pp.2 B1", "8 DONE pp.2",
        "END 8", "JOB xx DONE 4 4 0 0", "JOB pp DONE 6 3 3 0", "JOB pp.1 DONE 3 2 0 0", "JOB pp.2 DONE 8 2 1 4",
        "MACHINE A1 3 2", "MACHINE B1 8 3", "BUFFER A 0 0", "BUFFER B 1 0",
    ]


def test_status_lines_come_before_the_wip_line_and_the_trace_lines():
    spec = spec_of(stations=(1,), features={
        "status": {"when": "END"}, "wiplog": {"period": 3, "point": "RUN", "repeat": "ALWAYS"},
        "trace": {"until": "END", "follow": False, "mode": "PROCESSED"}})
    out = run(spec, """
        RELEASE at=0 name=aa prio=1 route=A2
        TRACE at=0 name=aa
        STATUS at=0 name=aa
    """)
    # At the end of the run step of tick 0 the STATUS line comes first, then the WIP line, then the TRACE line
    # (Status, Trace). The STATUS line shows aa on A1 with 1 tick left after the run step, priority 1, work 1.
    assert out == [
        "0 RELEASE aa", "0 QUEUE aa A", "0 TRACED aa QUEUED", "0 START aa A1",
        "0 STATUS aa BUSY A1 1 1 1 0", "0 WIP 0 1 0 0", "0 TRACE aa A1 1",
        "1 TRACE aa A1 0",
        "2 FINISH aa A1", "2 DONE aa",
        "END 2", "JOB aa DONE 2 2 0", "MACHINE A1 2 1",
    ]


def test_a_child_expires_as_every_job():
    spec = spec_of(stations=(1,), features={
        "split": {"queue": "TAIL", "prio": "SAME", "first": "CHILDREN"},
        "maxflow": {"limit": 25, "mode": "NOW", "point": "START"}})
    out = run(spec, """
        RELEASE at=0 name=aa prio=1 route=A1,S2,A30
    """)
    # aa, created at 0, expires at 25 in the queue of A. Its child aa.1, created at 1 by the S step, expires at 26 on
    # A1, after 25 ticks of its A30 (Maximum flow time: every job, also a child).
    assert out == [
        "0 RELEASE aa", "0 QUEUE aa A", "0 START aa A1",
        "1 FINISH aa A1", "1 SPLIT aa aa.1", "1 QUEUE aa.1 A", "1 QUEUE aa A", "1 START aa.1 A1",
        "25 EXPIRED aa", "25 CANCELLED aa",
        "26 EXPIRED aa.1", "26 CANCELLED aa.1",
        "END 26", "JOB aa CANCELLED 25 1 24", "JOB aa.1 CANCELLED 26 25 0", "MACHINE A1 26 2",
    ]


def test_tool_of_the_first_job_blocks_its_queue_also_when_another_rule_keeps_it_from_starting():
    spec = spec_of(stations=(2, 1), features={"tooling": {"blocked": "BLOCK", "clean": 0},
                                              "eligibility": {"missing": "ANY"}})
    out = run(spec, """
        RELEASE at=0 name=zz prio=1 route=A9
        RELEASE at=0 name=hh prio=1 route=B1,T1,B6
        RELEASE at=0 name=ff prio=1 route=B1,T1,A3 only=1
        RELEASE at=3 name=gg prio=1 route=A2
    """)
    # hh takes tool 1 on B1 at 2 and returns it at 8. ff, first in the queue of A from 2, needs tool 1 and can start
    # only on A1, which zz holds until 9. From 3 to 7 the tool of ff is not free, so the queue of A is blocked and gg
    # does not start on the idle A2, although the machine also keeps ff from starting (Tooling). At 8 the tool is
    # free, the queue is no longer blocked, and gg starts on A2; ff starts on A1 at 9.
    assert out == [
        "0 RELEASE zz", "0 QUEUE zz A", "0 RELEASE hh", "0 QUEUE hh B", "0 RELEASE ff", "0 QUEUE ff B",
        "0 START zz A1", "0 START hh B1",
        "1 FINISH hh B1", "1 QUEUE hh B", "1 START ff B1",
        "2 FINISH ff B1", "2 QUEUE ff A", "2 START hh B1",
        "3 RELEASE gg", "3 QUEUE gg A",
        "8 FINISH hh B1", "8 DONE hh", "8 START gg A2",
        "9 FINISH zz A1", "9 DONE zz", "9 START ff A1",
        "10 FINISH gg A2", "10 DONE gg",
        "12 FINISH ff A1", "12 DONE ff",
        "END 12", "JOB zz DONE 9 9 0", "JOB hh DONE 8 7 1", "JOB ff DONE 12 4 8", "JOB gg DONE 10 2 5",
        "MACHINE A1 12 2", "MACHINE A2 2 1", "MACHINE B1 8 3", "TOOL 1 2 9", "TOOL 2 0 0", "TOOL 3 0 0",
    ]


def test_outsourced_operation_does_not_end_a_promotion():
    spec = spec_of(stations=(1, 1), features={
        "promote": {"scope": "END", "mode": "RAISE"}, "outsourcing": {"limit": 2, "extra": 1, "pick": "ARRIVING"},
        "status": {"when": "NOW"}})
    out = run(spec, """
        RELEASE at=0 name=aa prio=1 route=A9
        RELEASE at=0 name=pp prio=1 route=B2,P7,A2,P3,B1,B1
        RELEASE at=1 name=bb prio=1 route=A1
        RELEASE at=1 name=cc prio=1 route=A1
        STATUS at=3 name=pp
        STATUS at=5 name=pp
        STATUS at=6 name=pp
    """)
    # At 2 pp ends B2, is promoted with 7, and is outsourced at A, whose queue holds bb and cc; its wait ends at
    # 2 + 2 + 1 = 5. The outsourced A2 has no FINISH, so pp is still promoted at 5 when it takes P3: the new step
    # promotes it with 3 in place of 7 (Promotion), and the STATUS line at 5 shows 3. Its next FINISH, at 6, ends the
    # promotion, so the STATUS line at 6 shows its priority 1.
    assert out == [
        "0 RELEASE aa", "0 QUEUE aa A", "0 RELEASE pp", "0 QUEUE pp B", "0 START aa A1", "0 START pp B1",
        "1 RELEASE bb", "1 QUEUE bb A", "1 RELEASE cc", "1 QUEUE cc A",
        "2 FINISH pp B1", "2 PROMOTED pp 7", "2 OUTSOURCE pp A", "2 WAIT pp OUTSOURCED",
        "3 STATUS pp WAITING OUTSOURCED - 7 2 0",
        "5 WAKE pp", "5 PROMOTED pp 3", "5 QUEUE pp B", "5 STATUS pp QUEUED B 1 3 2 0", "5 START pp B1",
        "6 FINISH pp B1", "6 QUEUE pp B", "6 STATUS pp QUEUED B 1 1 3 0", "6 START pp B1",
        "7 FINISH pp B1", "7 DONE pp",
        "9 FINISH aa A1", "9 DONE aa", "9 START bb A1",
        "10 FINISH bb A1", "10 DONE bb", "10 START cc A1",
        "11 FINISH cc A1", "11 DONE cc",
        "END 11", "JOB aa DONE 9 9 0 0", "JOB pp DONE 7 4 0 1", "JOB bb DONE 10 1 8 0", "JOB cc DONE 11 1 9 0",
        "MACHINE A1 11 3", "MACHINE B1 4 3",
    ]


HOLD = {"queued": "LEAVE", "busy": "FINISH", "free_to": "TAIL"}
OUTSOURCING = {"limit": 2, "extra": 1, "pick": "ARRIVING"}


def test_outsourced_operation_does_not_end_a_promotion_until_the_next_start():
    spec = spec_of(stations=(1, 1), features={
        "promote": {"scope": "START", "mode": "RAISE"}, "outsourcing": OUTSOURCING, "status": {"when": "NOW"}})
    out = run(spec, """
        RELEASE at=0 name=aa prio=1 route=A9
        RELEASE at=0 name=pp prio=1 route=B2,P7,A2,B3
        RELEASE at=1 name=bb prio=1 route=A1
        RELEASE at=1 name=cc prio=1 route=A1
        STATUS at=3 name=pp
        STATUS at=5 name=pp
        STATUS at=6 name=pp
    """)
    # pp is promoted with 7 at 2 and outsourced at A, whose queue holds bb and cc; its wait ends at 2 + 2 + 1 = 5.
    # The outsourced A2 has no START, so pp is still promoted in the commands step of 5 (STATUS: 7); its next START,
    # on B1 at 5, ends the promotion, so at 6, on the machine before it ends B3, its priority is 1 (Promotion).
    assert out == [
        "0 RELEASE aa", "0 QUEUE aa A", "0 RELEASE pp", "0 QUEUE pp B", "0 START aa A1", "0 START pp B1",
        "1 RELEASE bb", "1 QUEUE bb A", "1 RELEASE cc", "1 QUEUE cc A",
        "2 FINISH pp B1", "2 PROMOTED pp 7", "2 OUTSOURCE pp A", "2 WAIT pp OUTSOURCED",
        "3 STATUS pp WAITING OUTSOURCED - 7 2 0",
        "5 WAKE pp", "5 QUEUE pp B", "5 STATUS pp QUEUED B 3 7 2 0", "5 START pp B1",
        "6 STATUS pp BUSY B1 2 1 3 0",
        "8 FINISH pp B1", "8 DONE pp",
        "9 FINISH aa A1", "9 DONE aa", "9 START bb A1",
        "10 FINISH bb A1", "10 DONE bb", "10 START cc A1",
        "11 FINISH cc A1", "11 DONE cc",
        "END 11", "JOB aa DONE 9 9 0 0", "JOB pp DONE 8 5 0 1", "JOB bb DONE 10 1 8 0", "JOB cc DONE 11 1 9 0",
        "MACHINE A1 11 3", "MACHINE B1 5 2",
    ]


def test_rerouted_move_no_longer_counts_toward_the_station_of_the_old_move():
    spec = spec_of(stations=(1, 1, 1), transfer=2, features={"reroute": REROUTE, "buffers": BUFFERS})
    out = run(spec, """
        RELEASE at=0 name=aa prio=1 route=A1,B1
        RELEASE at=0 name=bb prio=1 route=C2,B1
        REROUTE at=1 name=aa route=C1
    """)
    # At 1 aa ends A1 and passes the check of B (capacity 1): it counts toward B while it moves. The REROUTE command
    # at 1 gives it a new route, so it no longer counts toward B from then on (Buffers), and at 2 bb, which ends C2,
    # finds room at B and begins its move instead of being blocked. aa's wait still ends at 3, as a wait that is not
    # for a move; it then moves to C, from A, for 2 more ticks (Rerouting).
    assert out == [
        "0 RELEASE aa", "0 QUEUE aa A", "0 RELEASE bb", "0 QUEUE bb C", "0 START aa A1", "0 START bb C1",
        "1 FINISH aa A1", "1 WAIT aa MOVE", "1 REROUTE aa",
        "2 FINISH bb C1", "2 WAIT bb MOVE",
        "3 WAKE aa", "3 WAIT aa MOVE",
        "4 WAKE bb", "4 QUEUE bb B", "4 START bb B1",
        "5 FINISH bb B1", "5 DONE bb", "5 WAKE aa", "5 QUEUE aa C", "5 START aa C1",
        "6 FINISH aa C1", "6 DONE aa",
        "END 6", "JOB aa DONE 6 2 0 0", "JOB bb DONE 5 3 0 0",
        "MACHINE A1 1 1", "MACHINE B1 1 1", "MACHINE C1 3 2", "BUFFER A 0 0", "BUFFER B 0 0", "BUFFER C 0 0",
    ]


def test_freed_job_that_enters_the_queue_of_its_move_is_not_checked_for_outsourcing():
    spec = spec_of(stations=(1, 1), transfer=1, features={"hold": HOLD, "outsourcing": OUTSOURCING})
    out = run(spec, """
        RELEASE at=0 name=xx prio=1 route=B9
        RELEASE at=0 name=aa prio=1 route=A1,B1
        RELEASE at=1 name=yy prio=1 route=B1
        RELEASE at=1 name=zz prio=1 route=B1
        HOLD at=1 name=aa
        FREE at=3 name=aa
    """)
    # aa begins its move to B at 1 and is held while it moves; its wait ends at 2 while it is held, so it enters the
    # state HELD (Hold). At 3 it is freed and enters the queue of B, which holds yy and zz, as a freed job: it is not
    # checked, so it is not outsourced (Outsourcing).
    assert out == [
        "0 RELEASE xx", "0 QUEUE xx B", "0 RELEASE aa", "0 QUEUE aa A", "0 START aa A1", "0 START xx B1",
        "1 FINISH aa A1", "1 WAIT aa MOVE", "1 RELEASE yy", "1 QUEUE yy B", "1 RELEASE zz", "1 QUEUE zz B",
        "1 HELD aa",
        "3 FREED aa", "3 QUEUE aa B",
        "9 FINISH xx B1", "9 DONE xx", "9 START yy B1",
        "10 FINISH yy B1", "10 DONE yy", "10 START zz B1",
        "11 FINISH zz B1", "11 DONE zz", "11 START aa B1",
        "12 FINISH aa B1", "12 DONE aa",
        "END 12", "JOB xx DONE 9 9 0 0", "JOB aa DONE 12 2 8 0", "JOB yy DONE 10 1 8 0", "JOB zz DONE 11 1 9 0",
        "MACHINE A1 1 1", "MACHINE B1 12 4",
    ]


def test_held_job_whose_outsourced_last_operation_ends_finishes_its_route_when_it_is_freed():
    spec = spec_of(stations=(1, 1), features={"hold": HOLD, "outsourcing": OUTSOURCING})
    out = run(spec, """
        RELEASE at=0 name=xx prio=1 route=B9
        RELEASE at=0 name=yy prio=1 route=B1
        RELEASE at=0 name=zz prio=1 route=B1
        HOLD at=1 name=zz
        FREE at=4 name=zz
    """)
    # zz finds the queue of B holding xx and yy and is outsourced at 0; its wait ends at 0 + 1 + 1 = 2. It is held at
    # 1 and keeps waiting; when its wait ends it does not wake and enters the state HELD, although B1 was the last
    # operation of its route. When it is freed at 4, it finishes its route: DONE right after FREED (Hold).
    assert out == [
        "0 RELEASE xx", "0 QUEUE xx B", "0 RELEASE yy", "0 QUEUE yy B", "0 RELEASE zz", "0 OUTSOURCE zz B",
        "0 WAIT zz OUTSOURCED", "0 START xx B1",
        "1 HELD zz",
        "4 FREED zz", "4 DONE zz",
        "9 FINISH xx B1", "9 DONE xx", "9 START yy B1",
        "10 FINISH yy B1", "10 DONE yy",
        "END 10", "JOB xx DONE 9 9 0 0", "JOB yy DONE 10 1 9 0", "JOB zz DONE 4 0 0 1",
        "MACHINE A1 0 0", "MACHINE B1 10 2",
    ]
