"""Inspection with Alternates: an inspection whose operation before Q ran at an alternate station. The operation is at
the station that the job moved to for it the last time: the inspection belongs to that station, and a job that fails
goes back to that station, compares its queue with the queue of its own alternate, and gets the ticks of its step, with
the extra tick only when this move goes to an alternate."""

from factory_sim_helpers import run, spec_of

from staminabench.benchmarks.factory_sim.describe import spec_sections

ALT = ["B", "C", "A"]  # the alternate of A is B, of B is C, of C is A


def section(spec, title):
    return dict(spec_sections(spec))[title]


def rework_spec(extra=True, counter="FACTORY"):
    return spec_of(stations=(1, 1, 1), rule="FIFO", preempt=False, features={
        "lotsize": {"mode": "MUL"},
        "inspection": {"every": 2, "retries": 1, "counter": counter, "rework": "TAIL"},
        "alternates": {"alt": ALT, "extra": extra}})


def test_rework_goes_back_to_the_alternate_with_the_ticks_of_the_step():
    out = run(rework_spec(), """
        RELEASE at=0 name=pat prio=5 route=A4,Q,C1
        RELEASE at=0 name=xen prio=5 route=A2,Q,C1 qty=2
    """)
    # At 0 the queue of A holds pat and the queue of B is empty, so xen moves to B instead, with 2 × 2 + 1 = 5 ticks,
    # and ends B2's operation at 5. pat ends A4 at 4: the factory's inspection 1 passes, and pat takes C1. xen's
    # inspection is the factory's second one and fails. Its operation before Q is an operation at B, the station it
    # moved to for it: it goes back to B, whose queue (empty) holds no more jobs than the queue of C (pat is on C1, not
    # in the queue), so it stays at B, without an ALTERNATE event, with the 2 × 2 = 4 ticks that its step gives and no
    # extra tick. It ends at 9, passes inspection 3 and takes C1, 1 × 2 = 2 ticks.
    assert out == [
        "0 RELEASE pat", "0 QUEUE pat A", "0 RELEASE xen", "0 ALTERNATE xen B", "0 QUEUE xen B",
        "0 START pat A1", "0 START xen B1",
        "4 FINISH pat A1", "4 PASS pat", "4 QUEUE pat C", "4 START pat C1",
        "5 FINISH xen B1", "5 FAIL xen", "5 QUEUE xen B", "5 FINISH pat C1", "5 DONE pat", "5 START xen B1",
        "9 FINISH xen B1", "9 PASS xen", "9 QUEUE xen C", "9 START xen C1",
        "11 FINISH xen C1", "11 DONE xen",
        "END 11", "JOB pat DONE 5 5 0 1 0", "JOB xen DONE 11 11 0 2 1",
        "MACHINE A1 4 1", "MACHINE B1 9 2", "MACHINE C1 3 2",
    ]


def test_rework_compares_the_queue_of_the_alternate_with_its_own_alternate():
    out = run(rework_spec(), """
        RELEASE at=0 name=pat prio=5 route=A4,Q,C1
        RELEASE at=0 name=xen prio=5 route=A2,Q,C1 qty=2
        RELEASE at=1 name=bob prio=5 route=B3
    """)
    # As above, xen takes its A2 at B, 5 ticks from 0 to 5. bob enters the queue of B at 1, as the queue of B is empty
    # (xen is on B1) and so is the queue of C. At 5 xen fails the factory's second inspection and goes back to B:
    # this move compares the queue of B, which holds bob, with the queue of B's alternate C, which is empty (pat is on
    # C1), so xen moves to C instead, with an ALTERNATE event and 1 more tick, 2 × 2 + 1 = 5, from 5 to 10. bob starts
    # B1 at 5. At 10 xen passes inspection 3 and takes C1 for 2 ticks.
    assert out == [
        "0 RELEASE pat", "0 QUEUE pat A", "0 RELEASE xen", "0 ALTERNATE xen B", "0 QUEUE xen B",
        "0 START pat A1", "0 START xen B1",
        "1 RELEASE bob", "1 QUEUE bob B",
        "4 FINISH pat A1", "4 PASS pat", "4 QUEUE pat C", "4 START pat C1",
        "5 FINISH xen B1", "5 FAIL xen", "5 ALTERNATE xen C", "5 QUEUE xen C", "5 FINISH pat C1", "5 DONE pat",
        "5 START bob B1", "5 START xen C1",
        "8 FINISH bob B1", "8 DONE bob",
        "10 FINISH xen C1", "10 PASS xen", "10 QUEUE xen C", "10 START xen C1",
        "12 FINISH xen C1", "12 DONE xen",
        "END 12", "JOB pat DONE 5 5 0 1 0", "JOB xen DONE 12 12 0 2 1", "JOB bob DONE 8 3 4 1 0",
        "MACHINE A1 4 1", "MACHINE B1 8 2", "MACHINE C1 8 3",
    ]


def test_inspection_belongs_to_the_station_the_job_moved_to_last():
    spec = spec_of(stations=(1, 1, 1), rule="FIFO", preempt=False, features={
        "inspection": {"every": 2, "retries": 1, "counter": "STATION", "rework": "TAIL"},
        "alternates": {"alt": ALT, "extra": False}})
    out = run(spec, """
        RELEASE at=0 name=pat prio=5 route=A9
        RELEASE at=0 name=bob prio=5 route=B1,Q,A1
        RELEASE at=0 name=cid prio=5 route=C1,Q,A1
        RELEASE at=2 name=xen prio=5 route=A2,Q,B1
        RELEASE at=3 name=dan prio=5 route=B3
    """)
    # At 0 pat takes A1 until 9; bob enters B and cid enters C (the queue of A holds pat, so cid does not move to A).
    # At 1 bob passes the first inspection of B and enters the queue of A (empty, as is B's); cid passes the first
    # inspection of C and moves to B instead of A, since the queue of A holds bob; it ends its A1 at B at 2. At 2 the
    # queue of A holds bob, so xen moves to B; its A2 ends at 4. At 3 dan enters B, whose queue is as empty as C's.
    # At 4 xen's inspection belongs to B, where it took its operation: the second inspection of B fails. xen goes back
    # to B, whose queue holds dan while C's is empty, so it moves to C instead. At 6 its inspection belongs to C, the
    # station it moved to for that operation the last time: the second inspection of C fails, and as xen has now
    # failed twice, it is scrapped. With the station of the step, A, xen would have passed both inspections.
    assert out == [
        "0 RELEASE pat", "0 QUEUE pat A", "0 RELEASE bob", "0 QUEUE bob B", "0 RELEASE cid", "0 QUEUE cid C",
        "0 START pat A1", "0 START bob B1", "0 START cid C1",
        "1 FINISH bob B1", "1 PASS bob", "1 QUEUE bob A", "1 FINISH cid C1", "1 PASS cid", "1 ALTERNATE cid B",
        "1 QUEUE cid B", "1 START cid B1",
        "2 FINISH cid B1", "2 DONE cid", "2 RELEASE xen", "2 ALTERNATE xen B", "2 QUEUE xen B", "2 START xen B1",
        "3 RELEASE dan", "3 QUEUE dan B",
        "4 FINISH xen B1", "4 FAIL xen", "4 ALTERNATE xen C", "4 QUEUE xen C", "4 START dan B1", "4 START xen C1",
        "6 FINISH xen C1", "6 FAIL xen", "6 SCRAPPED xen",
        "7 FINISH dan B1", "7 DONE dan",
        "9 FINISH pat A1", "9 DONE pat", "9 START bob A1",
        "10 FINISH bob A1", "10 DONE bob",
        "END 10", "JOB pat DONE 9 9 0 0", "JOB bob DONE 10 2 8 0", "JOB cid DONE 2 2 0 0",
        "JOB xen SCRAPPED 6 4 0 2", "JOB dan DONE 7 3 1 0",
        "MACHINE A1 10 2", "MACHINE B1 7 4", "MACHINE C1 3 2",
    ]


def test_replacement_takes_the_next_operation_at_the_alternate_with_the_ticks_of_the_step():
    # The same rule holds in Replacement when the rest of the route of a job starts with an operation at an
    # alternate.
    spec = spec_of(stations=(1, 1, 1), rule="FIFO", preempt=False, features={
        "replace": {"route": "REST", "queue": "TAIL"}, "cancel": {"mode": "NOW"},
        "alternates": {"alt": ALT, "extra": True}})
    out = run(spec, """
        RELEASE at=0 name=pat prio=5 route=A3
        RELEASE at=0 name=xen prio=5 route=A2,C1
        CANCEL at=1 name=xen
    """)
    # At 0 the queue of A holds pat, so xen moves to B instead, with 2 + 1 = 3 ticks. The CANCEL at 1 ends it on B1.
    # Its next operation is its operation, an operation at B, the station it moved to for it: xenr's route is that
    # operation and then C1. xenr moves to B (its queue holds as many jobs as C's, none), with the 2 ticks that the
    # step gives and no extra tick, as its own move does not go to an alternate: it starts B1 at 1 and ends at 3.
    assert out == [
        "0 RELEASE pat", "0 QUEUE pat A", "0 RELEASE xen", "0 ALTERNATE xen B", "0 QUEUE xen B",
        "0 START pat A1", "0 START xen B1",
        "1 CANCELLED xen", "1 REPLACE xen xenr", "1 QUEUE xenr B", "1 START xenr B1",
        "3 FINISH pat A1", "3 DONE pat", "3 FINISH xenr B1", "3 QUEUE xenr C", "3 START xenr C1",
        "4 FINISH xenr C1", "4 DONE xenr",
        "END 4", "JOB pat DONE 3 3 0", "JOB xen CANCELLED 1 1 0", "JOB xenr DONE 4 3 0",
        "MACHINE A1 3 1", "MACHINE B1 3 2", "MACHINE C1 1 1",
    ]
    assert "in the route of the replacement it has as many ticks as its step gives" in section(spec, "Replacement")


def test_inspection_section_states_the_alternate_rules_only_with_alternates():
    station = "is an operation at the station that the job moved to for it the last time"
    compare = ("compares the queue of the station that the job moves back to with the queue of the alternate of that "
               "station")
    extra = "the operation has 1 more tick only when this move takes the job to an alternate"
    for extra_on in (True, False):
        text = section(rework_spec(extra=extra_on, counter="STATION"), "Inspection")
        assert station in text and compare in text
        assert (extra in text) == extra_on
    plain = section(spec_of(features={"inspection": {"every": 2, "retries": 1, "counter": "STATION",
                                                     "rework": "TAIL"}}), "Inspection")
    assert station not in plain and compare not in plain and "alternate" not in plain
