"""Replacement, Joining and Cancelling on hand-checked workloads and texts: the quantity of a replacement, the moment at
which a joining split leaves the lists of its lots, the leave events that the text of a pending cancel names, and the
head entry of a replacement."""

from factory_sim_helpers import run, spec_of

from staminabench.benchmarks.factory_sim.describe import spec_sections

LOTSIZE = {"mode": "ADD"}


def section(spec, title):
    return dict(spec_sections(spec))[title]


def test_replacement_starts_with_the_quantity_at_termination():
    spec = spec_of(stations=(1, 1), features={
        "lotsize": LOTSIZE, "split": {"queue": "TAIL", "prio": "SAME", "first": "JOB"},
        "replace": {"route": "WHOLE", "queue": "TAIL"}, "cancel": {"mode": "NOW"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,S2,B4 qty=3
        CANCEL at=4 name=aaa
    """)
    # aaa (quantity 3) takes 1 + 3 − 1 = 3 ticks of A1, from 0 to 3. At its S2 at 3, aaa.1 gets ⌊3 / 2⌋ = 1 and aaa
    # keeps 3 − 1 = 2; the job goes on first, so aaa (4 + 2 − 1 = 5 ticks) and then aaa.1 (4 ticks) enter B's queue,
    # and aaa starts B1. The CANCEL at 4 cancels aaa on its machine. Its replacement starts with the quantity that aaa
    # has when it terminates, 2, not the 3 it was created with, and takes the whole route A1,S2,B4: its A1 takes
    # 1 + 2 − 1 = 2 ticks, from 4 to 6. At its S2, aaar.1 gets 1 and aaar keeps 1, so both take 4 ticks of B4, after
    # aaa.1, which started B1 at 4 and ends at 8.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1",
        "3 FINISH aaa A1", "3 SPLIT aaa aaa.1", "3 QUEUE aaa B", "3 QUEUE aaa.1 B", "3 START aaa B1",
        "4 CANCELLED aaa", "4 REPLACE aaa aaar", "4 QUEUE aaar A", "4 START aaar A1", "4 START aaa.1 B1",
        "6 FINISH aaar A1", "6 SPLIT aaar aaar.1", "6 QUEUE aaar B", "6 QUEUE aaar.1 B",
        "8 FINISH aaa.1 B1", "8 DONE aaa.1", "8 START aaar B1",
        "12 FINISH aaar B1", "12 DONE aaar", "12 START aaar.1 B1",
        "16 FINISH aaar.1 B1", "16 DONE aaar.1",
        "END 16", "JOB aaa CANCELLED 4 4 0 2", "JOB aaa.1 DONE 8 4 1 1", "JOB aaar DONE 12 6 2 1",
        "JOB aaar.1 DONE 16 4 6 1", "MACHINE A1 5 2", "MACHINE B1 13 4",
    ]
    assert "It starts with the quantity that the job has when it terminates (see Lot sizes)" in section(
        spec, "Replacement")


def test_a_joining_split_leaves_the_lists_before_the_first_lot_merges():
    spec = spec_of(stations=(1, 1), rule="PRIORITY", preempt=False, urgent="HIGH", ties="QUEUE", features={
        "lotsize": LOTSIZE, "split": {"queue": "HEAD", "prio": "LOWER", "first": "JOB"}, "join": {"late": "NONE"}})
    out = run(spec, """
        RELEASE at=0 name=jav prio=5 route=A1,S3,A1,J,B1 qty=3
    """)
    # jav (quantity 3) takes 3 ticks of A1, from 0 to 3. At its S3, each child gets ⌊3 / 3⌋ = 1 and jav keeps
    # 3 − 2 × 1 = 1. The job goes on first and enters A's queue at its tail; the children (priority 5 − 1 = 4) enter
    # at its head, one after another, so the queue order is jav.2, jav.1, jav. PRIORITY starts jav first, then the
    # children, which rank equal, in queue order: jav.2 at 4 and jav.1 at 5, 1 tick each. jav waits at J at 4 and
    # jav.2 at 5. At 6 jav.1 takes J while every other lot waits there, so the split joins at once: it leaves the lists
    # of all its lots, jav goes on with quantity 1 + 1 + 1 = 3, and jav.1, then jav.2, merge. The clean-up of jav.1
    # finds its list empty, so the split does not join a second time (that would give jav min(4, 3 + 1) = 4 and a
    # second wakeup). jav wakes once and takes 1 + 3 − 1 = 3 ticks of B1.
    assert out == [
        "0 RELEASE jav", "0 QUEUE jav A", "0 START jav A1",
        "3 FINISH jav A1", "3 SPLIT jav jav.1", "3 SPLIT jav jav.2", "3 QUEUE jav A", "3 QUEUE jav.1 A",
        "3 QUEUE jav.2 A", "3 START jav A1",
        "4 FINISH jav A1", "4 WAIT jav JOIN", "4 START jav.2 A1",
        "5 FINISH jav.2 A1", "5 WAIT jav.2 JOIN", "5 START jav.1 A1",
        "6 FINISH jav.1 A1", "6 MERGED jav.1", "6 MERGED jav.2", "6 WAKE jav", "6 QUEUE jav B", "6 START jav B1",
        "9 FINISH jav B1", "9 DONE jav",
        "END 9", "JOB jav DONE 9 7 0 3", "JOB jav.1 MERGED 6 1 2 1", "JOB jav.2 MERGED 6 1 1 1",
        "MACHINE A1 6 4", "MACHINE B1 3 1",
    ]
    assert "it leaves the lists of all its lots at once, before any lot merges" in section(spec, "Joining")


def test_pending_cancel_names_preempt_only_when_jobs_are_preempted():
    cancel = {"cancel": {"mode": "AFTER"}}
    calm = section(spec_of(rule="FIFO", features=cancel), "Cancelling")
    assert "such as `FINISH`, the simulator writes" in calm and "PREEMPT" not in calm
    preempting = section(spec_of(rule="PRIORITY", preempt=True, features=cancel), "Cancelling")
    assert "such as `FINISH` or `PREEMPT`, the simulator writes" in preempting


def test_replacement_section_states_the_head_entry():
    head = "When it enters a queue for the first time, it goes to the head of that queue (see Queues)."
    for queue, shown in (("HEAD", True), ("TAIL", False)):
        spec = spec_of(features={"replace": {"route": "REST", "queue": queue}, "cancel": {"mode": "NOW"}})
        assert (head in section(spec, "Replacement")) == shown
        assert ("a replacement that enters a queue for the first time" in section(spec, "Queues")) == shown
