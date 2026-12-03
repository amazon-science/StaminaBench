"""The order of the notes of Ticks on hand-checked workloads: the notes before step 1, where Late boost meets Pause and
Pallets, and the notes at the end of the completion step, where Gather points meets Queue time and Maximum flow time.
One more test covers a held job whose wait for a move a REROUTE command turned into another wait, by Hold. Each expected
output is derived from the texts of the sections named in the comments."""

from factory_sim_helpers import run, spec_of
from staminabench.benchmarks.factory_sim.describe import describe_spec


def section(spec, title):
    return describe_spec(spec).split(f"## {title}\n\n")[1].split("\n## ")[0]


def completion_step(spec):
    return next(line for line in section(spec, "Ticks").splitlines() if line.startswith("1. "))


def test_late_comes_before_the_end_of_a_pause_and_a_pallet_return():
    spec = spec_of(stations=(1, 1), rule="FIFO", features={
        "duedates": {"preempt": False, "ties": "QUEUE"}, "lateboost": {"levels": 2, "mode": "FLAT"},
        "pause": {"mode": "GO", "ticks": 4, "repeat": "FAIL"},
        "pallets": {"count": 2, "pick": "LOWEST", "order": "FIFO", "ret": 1}})
    head = section(spec, "Ticks").splitlines()[0]
    assert ("Before step 1, the jobs whose due date is t − 1 write `LATE` (see Late boost). Before step 1, the pauses "
            "that end by themselves at tick t end (see Pause). Before step 1, the pallets whose return ends at tick t "
            "are returned (see Pallets). When several of the things that these sentences describe happen at tick t, "
            "they happen one after another, in the order of the sentences.") in head
    out = run(spec, """
        RELEASE at=0 name=bb prio=1 route=B3
        RELEASE at=0 name=aa prio=1 route=A5 due=3
        PAUSE at=0 station=A
        RELEASE at=1 name=cc prio=1 route=B1
    """)
    # At 0 bb takes pallet 1 and aa pallet 2 (the lowest free one), and A is paused from 0 to the start of tick 4, so
    # aa waits in the queue of A. bb runs on B1 in run steps 0 to 2. At 1 no pallet is free: cc waits for one. At 3
    # bb ends, and pallet 1 is in return until tick 3 + 1 = 4. At the start of tick 4, three things happen before
    # step 1, in the order of the sentences of Ticks: aa, due at 3 = t − 1, becomes late (`LATE`), the pause of A ends
    # by itself (`RESUMED`), and pallet 1 is returned: cc, the first job of the pallet queue, takes it, wakes and
    # enters the queue of B. Then aa starts on A1 and cc on B1. Pallet 1 is returned again at 6, after cc ended at 5.
    assert out == [
        "0 RELEASE bb", "0 PALLET bb 1", "0 QUEUE bb B", "0 RELEASE aa", "0 PALLET aa 2", "0 QUEUE aa A",
        "0 PAUSED A", "0 START bb B1",
        "1 RELEASE cc", "1 WAIT cc PALLET",
        "3 FINISH bb B1", "3 DONE bb",
        "4 LATE aa", "4 RESUMED A", "4 RETURNED 1", "4 PALLET cc 1", "4 WAKE cc", "4 QUEUE cc B",
        "4 START aa A1", "4 START cc B1",
        "5 FINISH cc B1", "5 DONE cc",
        "6 RETURNED 1",
        "9 FINISH aa A1", "9 DONE aa",
        "END 9", "JOB bb DONE 3 3 0 - 1", "JOB aa DONE 9 5 4 6 2", "JOB cc DONE 5 1 0 - 1",
        "MACHINE A1 5 1", "MACHINE B1 4 2", "PAUSES A 1 4", "PAUSES B 0 0", "PALLET 1 2 4", "PALLET 2 1 9",
    ]


def test_disband_check_comes_before_the_queue_time_check():
    spec = spec_of(stations=(1, 1), rule="FIFO", features={
        "gather": {"sizes": [2, 2], "order": "ARRIVAL", "leftover": "GO"}, "qtime": {"limit": 5, "mode": "SCRAP"}})
    assert completion_step(spec).endswith(
        "After the last machine, the simulator makes the disband check of the gather points (see Gather points). "
        "After the last machine, and after the disband check of the gather points, the simulator makes the "
        "queue-time check (see Queue time).")
    out = run(spec, """
        RELEASE at=0 name=cc prio=1 route=A5
        RELEASE at=0 name=bb prio=1 route=A1
        RELEASE at=0 name=aa prio=1 route=B1,G1,B1
    """)
    # cc runs on A1 from 0 to 5, and bb waits in the queue of A from 0. aa ends its first operation at 1 and waits
    # at gather point 1 alone. At 5, after the last machine (cc is done), the disband check comes first: bb is
    # queued, so not every job waits at a gather point, and no group is disbanded. Then the queue-time check finds
    # bb, whose queue age is 5 − 0 = 5, overdue: it is scrapped. The check is not made again in that tick. At 6 only
    # aa is left, and it waits at gather point 1, so the disband check disbands its group: aa wakes and enters the
    # queue of B, starts at 6 and ends at 7.
    assert out == [
        "0 RELEASE cc", "0 QUEUE cc A", "0 RELEASE bb", "0 QUEUE bb A", "0 RELEASE aa", "0 QUEUE aa B",
        "0 START cc A1", "0 START aa B1",
        "1 FINISH aa B1", "1 WAIT aa GATHER",
        "5 FINISH cc A1", "5 DONE cc", "5 QTIME bb A", "5 SCRAPPED bb",
        "6 DISBANDED 1", "6 WAKE aa", "6 QUEUE aa B", "6 START aa B1",
        "7 FINISH aa B1", "7 DONE aa",
        "END 7", "JOB cc DONE 5 5 0 0", "JOB bb SCRAPPED 5 0 5 1", "JOB aa DONE 7 2 0 0",
        "MACHINE A1 5 1", "MACHINE B1 2 2", "GATHER 1 0 0", "GATHER 2 0 0",
    ]


def test_disband_check_comes_before_the_expiries_after_the_completion_step():
    spec = spec_of(stations=(1, 1), rule="FIFO", features={
        "gather": {"sizes": [2, 2], "order": "ARRIVAL", "leftover": "GO"},
        "qtime": {"limit": 5, "mode": "EXPEDITE"},
        "maxflow": {"limit": 25, "mode": "NOW", "point": "COMPLETION"}})
    assert completion_step(spec).endswith(
        "After the last machine, and after the disband check of the gather points and the queue-time check, the jobs "
        "that reach the maximum flow time at tick t expire (see Maximum flow time).")
    out = run(spec, """
        RELEASE at=0 name=bb prio=1 route=A30
        RELEASE at=1 name=aa prio=1 route=B1,G1,B1
    """)
    # bb runs on A1 from 0; aa ends its first operation at 2 and waits at gather point 1 alone. No job is ever queued
    # at the end of a completion step, so the queue-time check finds nothing. At 25, after the last machine, the
    # disband check finds bb on its machine and disbands nothing; then bb, created at 0, expires and is cancelled at
    # once. At 26 the disband check disbands the group of aa, which wakes and enters the queue of B, and only then
    # does aa, created at 1, expire: it is cancelled in its queue, and the simulation ends.
    assert out == [
        "0 RELEASE bb", "0 QUEUE bb A", "0 START bb A1",
        "1 RELEASE aa", "1 QUEUE aa B", "1 START aa B1",
        "2 FINISH aa B1", "2 WAIT aa GATHER",
        "25 EXPIRED bb", "25 CANCELLED bb",
        "26 DISBANDED 1", "26 WAKE aa", "26 QUEUE aa B", "26 EXPIRED aa", "26 CANCELLED aa",
        "END 26", "JOB bb CANCELLED 25 25 0 0", "JOB aa CANCELLED 26 1 0 0",
        "MACHINE A1 25 1", "MACHINE B1 1 1", "GATHER 1 0 0", "GATHER 2 0 0",
    ]


def test_freed_job_whose_move_a_reroute_turned_goes_on_with_its_route():
    spec = spec_of(stations=(1, 1, 1), rule="FIFO", transfer=1, features={
        "reroute": {"mode": "NOW"}, "hold": {"queued": "LEAVE", "busy": "FINISH", "free_to": "TAIL"}})
    assert ("A wait for a move that a REROUTE command turned into a wait that is not for a move (see Rerouting) "
            "counts here as a wait for a reason other than a move, although its `WAIT` event has the reason "
            "`MOVE`.") in section(spec, "Hold")
    out = run(spec, """
        RELEASE at=0 name=aa prio=1 route=A1,B2
        HOLD at=1 name=aa
        REROUTE at=1 name=aa route=C3
        FREE at=4 name=aa
    """)
    # aa ends A1 at 1 and begins its move to B (`WAIT aa MOVE`, until 2). The HOLD of 1 leaves it waiting, and the
    # REROUTE of 1 replaces B2 by C3 and turns its wait into one that is not for a move. At 2 its wait ends while it
    # is held: no `WAKE`, it enters the state `HELD`. At 4 it is freed; by Hold, its wait counts as a wait for a reason
    # other than a move, so it goes on with its route: it moves from A, the station of its last operation, to C, which
    # takes 1 tick. It wakes at 5, enters the queue of C, and runs on C1 in run steps 5 to 7.
    assert out == [
        "0 RELEASE aa", "0 QUEUE aa A", "0 START aa A1",
        "1 FINISH aa A1", "1 WAIT aa MOVE", "1 HELD aa", "1 REROUTE aa",
        "4 FREED aa", "4 WAIT aa MOVE",
        "5 WAKE aa", "5 QUEUE aa C", "5 START aa C1",
        "8 FINISH aa C1", "8 DONE aa",
        "END 8", "JOB aa DONE 8 4 0", "MACHINE A1 1 1", "MACHINE B1 0 0", "MACHINE C1 3 1",
    ]
