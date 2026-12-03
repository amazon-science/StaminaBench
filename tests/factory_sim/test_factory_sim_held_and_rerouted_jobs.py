"""Held and rerouted jobs on hand-checked workloads: a REROUTE of a job in the state HELD or of a held job in a queue,
the rest of the route of a replacement for expired and held jobs, preemption beside a machine that rests after a recall,
a promotion across a new route, the cancel of an expired job by a REROUTE, a second REROUTE of a job whose move became
another wait, the place of a freed job, a REROUTE of a job that waits for a vehicle, the preemption sentence of Expedite
and the order of the notes before step 1 of Ticks. Each expected output is derived from the texts of the sections named
in the comments."""

from factory_sim_helpers import run, spec_of

from staminabench.benchmarks.factory_sim.describe import spec_sections

HOLD = {"queued": "STAY", "busy": "LEAVE", "free_to": "HEAD"}


def section(spec, title):
    return dict(spec_sections(spec))[title]


def test_a_held_job_that_gets_a_new_route_takes_its_first_step_when_freed():
    spec = spec_of(stations=(1, 1, 1), transfer=1, features={"reroute": {"mode": "NOW"}, "hold": HOLD})
    out = run(spec, """
        RELEASE at=0 name=zoj prio=5 route=B2,A2
        HOLD at=2 name=zoj
        REROUTE at=3 name=zoj route=C3
        FREE at=5 name=zoj
    """)
    # zoj ends B2 at 2 and begins its 1-tick move to A; the HOLD that follows keeps it waiting. Its move ends at 3
    # while it is held, so it enters the state HELD, to enter the queue of A when freed. The REROUTE at 3 (wakeups come
    # first) finds it in the state HELD: its next operation is A2, the operation of that queue, and C3 replaces it.
    # When freed at 5, it goes on with its route and takes the first step of the new route: it moves from B, the station
    # of its last operation, to C in 1 tick, and processes C3 from 6 to 9. A2 is never processed.
    assert out == [
        "0 RELEASE zoj", "0 QUEUE zoj B", "0 START zoj B1",
        "2 FINISH zoj B1", "2 WAIT zoj MOVE", "2 HELD zoj",
        "3 REROUTE zoj",
        "5 FREED zoj", "5 WAIT zoj MOVE",
        "6 WAKE zoj", "6 QUEUE zoj C", "6 START zoj C1",
        "9 FINISH zoj C1", "9 DONE zoj",
        "END 9", "JOB zoj DONE 9 5 0", "MACHINE A1 0 0", "MACHINE B1 2 1", "MACHINE C1 3 1",
    ]
    assert ("The next operation of a job in the state `HELD` that would enter the queue of the station of its "
            "operation if it were freed (see Hold) is that operation.") in section(spec, "Rerouting")
    assert "unless it got a new route while it was in the state `HELD`" in section(spec, "Hold")


def test_a_held_job_in_a_queue_that_gets_a_new_route_moves_when_freed():
    spec = spec_of(stations=(1, 1, 1), transfer=1, features={"reroute": {"mode": "NOW"}, "hold": HOLD})
    out = run(spec, """
        RELEASE at=0 name=rew prio=5 route=C1,B2,A1
        RELEASE at=0 name=kug prio=5 route=B4
        HOLD at=2 name=rew
        REROUTE at=3 name=rew route=B1,A1
        FREE at=5 name=rew
    """)
    # rew ends C1 at 1, moves to B and enters its queue at 2, behind nothing but with kug on B1 until 4; the HOLD keeps
    # it in the queue. The REROUTE at 3 makes it leave the queue; as a held job never goes on with its route, it enters
    # the state HELD instead, with no event and no move. When freed at 5, it goes on with its route: B1 is at another
    # station than C, its last operation, so it moves for 1 tick, even though it was in the queue of B before.
    assert out == [
        "0 RELEASE rew", "0 QUEUE rew C", "0 RELEASE kug", "0 QUEUE kug B", "0 START kug B1", "0 START rew C1",
        "1 FINISH rew C1", "1 WAIT rew MOVE",
        "2 WAKE rew", "2 QUEUE rew B", "2 HELD rew",
        "3 REROUTE rew",
        "4 FINISH kug B1", "4 DONE kug",
        "5 FREED rew", "5 WAIT rew MOVE",
        "6 WAKE rew", "6 QUEUE rew B", "6 START rew B1",
        "7 FINISH rew B1", "7 WAIT rew MOVE",
        "8 WAKE rew", "8 QUEUE rew A", "8 START rew A1",
        "9 FINISH rew A1", "9 DONE rew",
        "END 9", "JOB rew DONE 9 3 1", "JOB kug DONE 4 4 0", "MACHINE A1 1 1", "MACHINE B1 5 2", "MACHINE C1 1 1",
    ]
    assert ("A held job in a queue leaves it too, and enters the state `HELD` instead of going on with its route "
            "(see Hold).") in section(spec, "Rerouting")


def test_a_freed_job_that_goes_on_with_its_route_enters_a_queue_at_its_tail():
    spec = spec_of(stations=(1, 1), transfer=1, features={"reroute": {"mode": "NOW"}, "hold": HOLD})
    out = run(spec, """
        RELEASE at=0 name=rew prio=5 route=A1,B2,A1
        RELEASE at=0 name=kug prio=5 route=B5
        RELEASE at=0 name=lon prio=5 route=A6
        HOLD at=2 name=rew
        REROUTE at=3 name=rew route=A2
        RELEASE at=3 name=mop prio=5 route=A1
        FREE at=4 name=rew
    """)
    # rew ends A1 at 1 and enters the queue of B at 2, where the HOLD keeps it. The REROUTE at 3 puts it in the state
    # HELD with the route A1,A2. When freed at 4, it goes on with its route: A is the station of its last operation, so
    # it enters the queue of A at once, as a job that moves to a station does, at its tail behind mop; being freed does
    # not put it at the head (free_to HEAD is for jobs that enter a queue without going on with their route).
    assert out == [
        "0 RELEASE rew", "0 QUEUE rew A", "0 RELEASE kug", "0 QUEUE kug B", "0 RELEASE lon", "0 QUEUE lon A",
        "0 START rew A1", "0 START kug B1",
        "1 FINISH rew A1", "1 WAIT rew MOVE", "1 START lon A1",
        "2 WAKE rew", "2 QUEUE rew B", "2 HELD rew",
        "3 REROUTE rew", "3 RELEASE mop", "3 QUEUE mop A",
        "4 FREED rew", "4 QUEUE rew A",
        "5 FINISH kug B1", "5 DONE kug",
        "7 FINISH lon A1", "7 DONE lon", "7 START mop A1",
        "8 FINISH mop A1", "8 DONE mop", "8 START rew A1",
        "10 FINISH rew A1", "10 DONE rew",
        "END 10", "JOB rew DONE 10 3 5", "JOB kug DONE 5 5 0", "JOB lon DONE 7 6 1", "JOB mop DONE 8 1 4",
        "MACHINE A1 10 4", "MACHINE B1 5 1",
    ]
    assert "being freed does not put it at the head of a queue" in section(spec, "Hold")
    assert "a job that enters it when it is freed, without going on with its route (see Hold)" in section(
        spec, "Queues")


def test_the_replacement_of_an_expired_job_repeats_the_operation_it_ended():
    spec = spec_of(stations=(1, 1), features={"maxflow": {"limit": 3, "mode": "AFTER", "point": "START"},
                                              "replace": {"route": "REST", "queue": "TAIL"}})
    out = run(spec, """
        RELEASE at=0 name=gud prio=5 route=A4,B1
    """)
    # gud expires at the start of tick 0 + 3 on A1 and stays there. It ends A4 at 4 and is cancelled right after its
    # FINISH. It was cancelled as it left its machine because it had expired, so its next operation is A4, which it was
    # on the machine for, although it ended it: the replacement gets A4,B1 and enters the queue of A, not of B. gudr
    # expires at 4 + 3 = 7 on A1 and is cancelled after its FINISH at 8; a replacement is not replaced.
    assert out == [
        "0 RELEASE gud", "0 QUEUE gud A", "0 START gud A1",
        "3 EXPIRED gud",
        "4 FINISH gud A1", "4 CANCELLED gud", "4 REPLACE gud gudr", "4 QUEUE gudr A", "4 START gudr A1",
        "7 EXPIRED gudr",
        "8 FINISH gudr A1", "8 CANCELLED gudr",
        "END 8", "JOB gud CANCELLED 4 4 0", "JOB gudr CANCELLED 8 4 0", "MACHINE A1 8 2", "MACHINE B1 0 0",
    ]
    assert ("because it had expired (see Maximum flow time), is the operation that it was on the machine for, also "
            "when it had ended that operation") in section(spec, "Replacement")


def test_the_replacement_of_a_held_recalled_job_starts_with_its_operation():
    spec = spec_of(stations=(1, 1), features={
        "replace": {"route": "REST", "queue": "TAIL"}, "cancel": {"mode": "NOW"},
        "hold": {"queued": "STAY", "busy": "FINISH", "free_to": "TAIL"}, "recall": {"to": "HEAD", "rest": False}})
    out = run(spec, """
        RELEASE at=0 name=bet prio=5 route=A5,B3,A2
        HOLD at=1 name=bet
        RECALL at=2 machine=A1
        CANCEL at=3 name=bet
    """)
    # bet stays on A1 when held at 1. The recall at 2 takes it off; being held, it enters the state HELD instead of the
    # queue of A, which it would enter when freed. Its next operation is then A5, the operation of that queue, so the
    # replacement of the cancel at 3 gets A5,B3,A2 and starts at A, not at B.
    assert out == [
        "0 RELEASE bet", "0 QUEUE bet A", "0 START bet A1",
        "1 HELD bet",
        "2 RECALLED bet A1",
        "3 CANCELLED bet", "3 REPLACE bet betr", "3 QUEUE betr A", "3 START betr A1",
        "8 FINISH betr A1", "8 QUEUE betr B", "8 START betr B1",
        "11 FINISH betr B1", "11 QUEUE betr A", "11 START betr A1",
        "13 FINISH betr A1", "13 DONE betr",
        "END 13", "JOB bet CANCELLED 3 2 0", "JOB betr DONE 13 10 0", "MACHINE A1 9 3", "MACHINE B1 3 1",
    ]


def test_a_freed_recalled_job_goes_to_the_place_of_a_freed_job():
    spec = spec_of(stations=(1, 1), resume=True, features={
        "hold": {"queued": "STAY", "busy": "FINISH", "free_to": "TAIL"}, "recall": {"to": "HEAD", "rest": False}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A4
        RELEASE at=0 name=bbb prio=5 route=A2
        RELEASE at=0 name=ccc prio=5 route=A2
        HOLD at=1 name=aaa
        RECALL at=1 machine=A1
        FREE at=2 name=aaa
    """)
    # aaa is recalled while held at 1 and enters the state HELD instead of the head of the queue of A; bbb takes A1.
    # Freed at 2, it enters the queue of A at its tail, the place of a freed job, behind ccc, not at the head where a
    # recalled job goes. It keeps its progress (3 ticks left).
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc A",
        "0 START aaa A1",
        "1 HELD aaa", "1 RECALLED aaa A1", "1 START bbb A1",
        "2 FREED aaa", "2 QUEUE aaa A",
        "3 FINISH bbb A1", "3 DONE bbb", "3 START ccc A1",
        "5 FINISH ccc A1", "5 DONE ccc", "5 START aaa A1",
        "8 FINISH aaa A1", "8 DONE aaa",
        "END 8", "JOB aaa DONE 8 4 3", "JOB bbb DONE 3 2 1", "JOB ccc DONE 5 2 3", "MACHINE A1 8 4",
        "MACHINE B1 0 0",
    ]
    assert ("goes to its tail also when it was held instead of entering a queue after a recall, which would have put "
            "it at the head (see Queues)") in section(spec, "Hold")


def test_a_machine_that_rests_after_a_recall_is_not_idle_so_a_job_preempts():
    spec = spec_of(stations=(2, 1), rule="PRIORITY", preempt=True, urgent="HIGH", preempted_to="TAIL", resume=True,
                   features={"recall": {"to": "TAIL", "rest": True}})
    out = run(spec, """
        RELEASE at=0 name=low prio=2 route=A5
        RELEASE at=0 name=mid prio=5 route=A5
        RELEASE at=1 name=hig prio=8 route=A5
        RECALL at=1 machine=A1
    """)
    # At 1, A1 rests after the recall of mid and does not count as idle, and A2 holds low: no machine of A is idle, so
    # the first job in rule order, hig, preempts the least urgent job on a machine, low on A2. mid is not more urgent
    # than hig and preempts no one. mid starts on A1 at 2 with its 4 ticks left.
    assert out == [
        "0 RELEASE low", "0 QUEUE low A", "0 RELEASE mid", "0 QUEUE mid A", "0 START mid A1", "0 START low A2",
        "1 RELEASE hig", "1 QUEUE hig A", "1 RECALLED mid A1", "1 QUEUE mid A", "1 PREEMPT low A2", "1 QUEUE low A",
        "1 START hig A2",
        "2 START mid A1",
        "6 FINISH mid A1", "6 DONE mid", "6 FINISH hig A2", "6 DONE hig", "6 START low A1",
        "10 FINISH low A1", "10 DONE low",
        "END 10", "JOB low DONE 10 5 5", "JOB mid DONE 6 5 1", "JOB hig DONE 6 5 0", "MACHINE A1 9 3",
        "MACHINE A2 6 2", "MACHINE B1 0 0",
    ]
    assert "does not count as idle in this step" in section(spec, "Ticks")
    assert ("So when no other machine of the station is idle, the first job of the queue of the station in rule order "
            "can preempt a job on another machine of the station in that step (see Ticks).") in section(spec, "Recall")


def test_a_promotion_lasts_until_the_first_operation_of_a_new_route():
    spec = spec_of(stations=(1, 1), rule="PRIORITY", preempt=False, urgent="HIGH", features={
        "reroute": {"mode": "NOW"}, "promote": {"mode": "RAISE", "scope": "START"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=B3
        RELEASE at=0 name=heh prio=2 route=A1,P8,A2
        RELEASE at=1 name=wek prio=6 route=B1
        REROUTE at=1 name=heh route=B1
    """)
    # heh takes P8 at 1 and is promoted until it starts its next operation. The REROUTE at 1 replaces A2 by B1, which
    # takes its place: heh stays promoted (8) in the queue of B and starts before wek (6) when B1 is free at 3.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa B", "0 RELEASE heh", "0 QUEUE heh A", "0 START heh A1", "0 START aaa B1",
        "1 FINISH heh A1", "1 PROMOTED heh 8", "1 QUEUE heh A", "1 RELEASE wek", "1 QUEUE wek B", "1 REROUTE heh",
        "1 QUEUE heh B",
        "3 FINISH aaa B1", "3 DONE aaa", "3 START heh B1",
        "4 FINISH heh B1", "4 DONE heh", "4 START wek B1",
        "5 FINISH wek B1", "5 DONE wek",
        "END 5", "JOB aaa DONE 3 3 0", "JOB heh DONE 4 2 2", "JOB wek DONE 5 1 3", "MACHINE A1 1 1",
        "MACHINE B1 5 3",
    ]


def test_an_expired_job_on_a_machine_is_cancelled_by_a_reroute():
    spec = spec_of(stations=(1, 1), features={"reroute": {"mode": "NOW"},
                                              "maxflow": {"limit": 2, "mode": "AFTER", "point": "START"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A5,B1
        REROUTE at=3 name=aaa route=B2
    """)
    # aaa expires at 2 on A1. The REROUTE at 3 makes it leave the machine, and as it has expired, it is cancelled right
    # after the REROUTE event, before its route changes.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1",
        "2 EXPIRED aaa",
        "3 REROUTE aaa", "3 CANCELLED aaa",
        "END 4", "JOB aaa CANCELLED 3 3 0", "MACHINE A1 3 1", "MACHINE B1 0 0",
    ]
    assert ("When it has expired (see Maximum flow time), the job is cancelled as it leaves the machine, right after "
            "the `REROUTE` event") in section(spec, "Rerouting")


def test_a_second_reroute_replaces_the_first_new_route_from_its_first_operation():
    spec = spec_of(stations=(1, 1, 1), transfer=2, features={"reroute": {"mode": "NOW"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,B1
        REROUTE at=1 name=aaa route=C1
        REROUTE at=2 name=aaa route=A2
    """)
    # aaa begins its move to B at 1; the first REROUTE turns it into a wait that is not for a move, with the route
    # A1,C1. aaa has taken no step of that new route, so the second REROUTE replaces it from C1 on: A1,A2. When its
    # wait ends at 3, aaa goes on with A2 at A, the station of its last operation, and enters its queue at once.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1",
        "1 FINISH aaa A1", "1 WAIT aaa MOVE", "1 REROUTE aaa",
        "2 REROUTE aaa",
        "3 WAKE aaa", "3 QUEUE aaa A", "3 START aaa A1",
        "5 FINISH aaa A1", "5 DONE aaa",
        "END 5", "JOB aaa DONE 5 3 0", "MACHINE A1 3 2", "MACHINE B1 0 0", "MACHINE C1 0 0",
    ]


def test_a_job_that_waits_for_a_vehicle_rides_and_then_goes_on_with_its_new_route():
    spec = spec_of(stations=(1, 1), transfer=0, features={
        "reroute": {"mode": "NOW"}, "transport": {"vehicles": 1, "ticks": 2, "back": False}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,B1
        RELEASE at=0 name=bob prio=5 route=A1,B3
        REROUTE at=2 name=bob route=A2
    """)
    # aaa takes vehicle 1 at 1 for its move to B, which ends at 3. bob ends A1 at 2 and waits for a vehicle; the
    # REROUTE replaces B3, its next operation, by A2. bob stays in the vehicle queue, takes vehicle 1 at 3 and rides
    # until 5, but that wait is no longer for a move: when it wakes at 5, it goes on with its route, and A2 is at A,
    # the station of its last operation, so it enters the queue of A at once.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bob", "0 QUEUE bob A", "0 START aaa A1",
        "1 FINISH aaa A1", "1 LOAD aaa 1", "1 WAIT aaa MOVE", "1 START bob A1",
        "2 FINISH bob A1", "2 WAIT bob VEHICLE", "2 REROUTE bob",
        "3 WAKE aaa", "3 QUEUE aaa B", "3 LOAD bob 1", "3 WAIT bob MOVE", "3 START aaa B1",
        "4 FINISH aaa B1", "4 DONE aaa",
        "5 WAKE bob", "5 QUEUE bob A", "5 START bob A1",
        "7 FINISH bob A1", "7 DONE bob",
        "END 7", "JOB aaa DONE 4 2 0", "JOB bob DONE 7 3 1", "MACHINE A1 4 3", "MACHINE B1 1 1", "VEHICLE 1 2",
    ]
    text = section(spec, "Rerouting")
    assert "that of a job that waits for a move (`WAIT <job> MOVE`) or for a vehicle (`WAIT <job> VEHICLE`)" in text
    assert "A job that waits for a vehicle no longer moves to the station it was moving to either" in text
    assert "and otherwise its move needs a vehicle (see Transport)" in text


def test_expedite_names_urgency_preemption_only_under_the_preempting_priority_rule():
    expedite = {"expedite": {"head": False, "allow": "ANY"}}
    urgent = "So a queued job that becomes more urgent than a job on a machine of its station can preempt it"
    assert urgent in section(spec_of(rule="PRIORITY", preempt=True, features=expedite), "Expedite")
    assert urgent not in section(spec_of(rule="PRIORITY", preempt=False, features=expedite), "Expedite")
    srpt = spec_of(rule="SRPT", features={**expedite, "srpt": {"margin": 1, "ties": "QUEUE"}})
    assert srpt.preempts() and urgent not in section(srpt, "Expedite")
    hot = spec_of(rule="FIFO", features={**expedite, "hotlots": {"preempt": True, "victim": "URGENCY"}})
    assert hot.preempts() and urgent not in section(hot, "Expedite")
    edd = spec_of(rule="EDD", preempt=True, features={**expedite, "duedates": {"preempt": True, "ties": "URGENT"}})
    assert edd.preempts() and urgent not in section(edd, "Expedite")


def test_the_notes_before_step_1_happen_in_their_order():
    spec = spec_of(stations=(1, 1), features={"maxflow": {"limit": 3, "mode": "NOW", "point": "START"},
                                              "shifts": {"period": 4, "brk": 1, "mode": "STOP"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A9
    """)
    # Tick 3 is the first tick of a break and the tick at which aaa expires. The expiry note comes first in the Ticks
    # section, so EXPIRED and CANCELLED come before BREAK_START.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1",
        "3 EXPIRED aaa", "3 CANCELLED aaa", "3 BREAK_START",
        "END 3", "JOB aaa CANCELLED 3 3 0", "MACHINE A1 3 1", "MACHINE B1 0 0",
    ]
    assert ("When several of the things that these sentences describe happen at tick t, they happen one after "
            "another, in the order of the sentences.") in section(spec, "Ticks")
