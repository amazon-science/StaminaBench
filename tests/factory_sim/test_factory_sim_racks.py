"""Curing racks on hand-checked workloads: the slot that passes to the next job of the rack queue, the order of the
wakeups step for a cure that started late, the urgency order, a cancelled holder, and cures without a slot."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes


def racks(slots, order="FIFO", full="WAIT"):
    return {"slots": slots, "order": order, "full": full}


def test_slot_passes_and_late_cure_wakes_after_an_earlier_wait():
    spec = spec_of(stations=(1, 1), transfer=2, features={"racks": racks(1)})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,W3,B1
        RELEASE at=0 name=bbb prio=5 route=A1,W1,B1
        RELEASE at=0 name=ccc prio=5 route=A1,B1
    """)
    # aaa takes the only slot at 1 (cure until 4). bbb finds no slot at 2 and waits in the rack queue. ccc begins a
    # move of 2 ticks at 3 (until 5). At 4 aaa's cure ends: it gives the slot back first, bbb takes it and cures
    # for 1 tick (until 5), then aaa wakes and begins its move. At 5 ccc's move and bbb's cure end: bbb began its
    # cure when it took the slot, at 4, after ccc began its move, so ccc wakes first.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc A",
        "0 START aaa A1",
        "1 FINISH aaa A1", "1 WAIT aaa CURE", "1 START bbb A1",
        "2 FINISH bbb A1", "2 WAIT bbb RACK", "2 START ccc A1",
        "3 FINISH ccc A1", "3 WAIT ccc MOVE",
        "4 WAIT bbb CURE", "4 WAKE aaa", "4 WAIT aaa MOVE",
        "5 WAKE ccc", "5 QUEUE ccc B", "5 WAKE bbb", "5 WAIT bbb MOVE", "5 START ccc B1",
        "6 FINISH ccc B1", "6 DONE ccc", "6 WAKE aaa", "6 QUEUE aaa B", "6 START aaa B1",
        "7 FINISH aaa B1", "7 DONE aaa", "7 WAKE bbb", "7 QUEUE bbb B", "7 START bbb B1",
        "8 FINISH bbb B1", "8 DONE bbb",
        "END 8", "JOB aaa DONE 7 2 0", "JOB bbb DONE 8 2 1", "JOB ccc DONE 6 2 2", "MACHINE A1 3 3",
        "MACHINE B1 3 3", "RACKS 1 1",
    ]


def test_cancelled_holder_passes_its_slot_to_the_most_urgent():
    spec = spec_of(stations=(1,), urgent="HIGH",
                   features={"racks": racks(1, order="PRIORITY"), "cancel": {"mode": "NOW"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,W4,A1
        RELEASE at=0 name=bbb prio=2 route=A1,W1,A1
        RELEASE at=0 name=ccc prio=8 route=A1,W2,A1
        CANCEL at=4 name=aaa
    """)
    # aaa holds the slot from 1; bbb (2) and ccc (8) join the rack queue at 2 and 3. aaa is cancelled at 4 and gives
    # its slot back in its clean-up: ccc, more urgent, takes it and cures until 6. At 6 ccc gives it back before it
    # wakes, and bbb cures until 7. Two W steps found no free slot.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc A",
        "0 START aaa A1",
        "1 FINISH aaa A1", "1 WAIT aaa CURE", "1 START bbb A1",
        "2 FINISH bbb A1", "2 WAIT bbb RACK", "2 START ccc A1",
        "3 FINISH ccc A1", "3 WAIT ccc RACK",
        "4 CANCELLED aaa", "4 WAIT ccc CURE",
        "6 WAIT bbb CURE", "6 WAKE ccc", "6 QUEUE ccc A", "6 START ccc A1",
        "7 FINISH ccc A1", "7 DONE ccc", "7 WAKE bbb", "7 QUEUE bbb A", "7 START bbb A1",
        "8 FINISH bbb A1", "8 DONE bbb",
        "END 8", "JOB aaa CANCELLED 4 1 0", "JOB bbb DONE 8 2 1", "JOB ccc DONE 7 2 2", "MACHINE A1 5 5",
        "RACKS 1 2",
    ]


def test_cure_without_a_slot_takes_twice_as_long():
    spec = spec_of(stations=(1,), wake_first=False, features={"racks": racks(1, full="FLOOR")})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,W3,A1
        RELEASE at=0 name=bbb prio=5 route=A1,W2,A1
        RELEASE at=0 name=ccc prio=5 route=A2,W1,A1
    """)
    # aaa holds the slot from 1 until its cure ends at 4. bbb finds no slot at 2 and cures for 2 × 2 ticks, until 6.
    # ccc takes its W step at 4 in the completion step, before aaa gives the slot back in the wakeups step, so it
    # cures for 2 × 1 ticks, until 6, without the slot that is free from 4 on. At 6 bbb wakes first (it began its
    # wait first).
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc A",
        "0 START aaa A1",
        "1 FINISH aaa A1", "1 WAIT aaa CURE", "1 START bbb A1",
        "2 FINISH bbb A1", "2 WAIT bbb CURE", "2 START ccc A1",
        "4 FINISH ccc A1", "4 WAIT ccc CURE", "4 WAKE aaa", "4 QUEUE aaa A", "4 START aaa A1",
        "5 FINISH aaa A1", "5 DONE aaa",
        "6 WAKE bbb", "6 QUEUE bbb A", "6 WAKE ccc", "6 QUEUE ccc A", "6 START bbb A1",
        "7 FINISH bbb A1", "7 DONE bbb", "7 START ccc A1",
        "8 FINISH ccc A1", "8 DONE ccc",
        "END 8", "JOB aaa DONE 5 2 0", "JOB bbb DONE 7 2 1", "JOB ccc DONE 8 3 3", "MACHINE A1 7 6",
        "RACKS 1 2",
    ]


def test_racks_smoke_and_witnesses():
    smoke(["racks", "stores", "gather", "ovens", "fixtures", "cancel", "setups"], n_specs=10, n_workloads=10)
    found = witnessed_changes("racks", n_specs=10)
    assert found.get("add", 0) >= 9, found
    assert found.get("A job that finds no free slot of the curing rack", 0) >= 8, found
    assert found.get("The curing rack", 0) >= 6, found
    assert found.get("The next job of the rack queue is", 0) >= 4, found
