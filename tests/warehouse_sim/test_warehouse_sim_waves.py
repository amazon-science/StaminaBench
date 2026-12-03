"""Waves on hand-derived workloads."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_all_mode_releases_every_waiting_order_and_cancel_meets_it():
    # Period 3: waves at 0, 3, 6. aaa (placed at 0) is released at 0 by wave 1. bbb (1) and ddd (3) wait for the
    # wave of tick 3, which happens at the start of its allocation step, after ddd was placed. ccc is cancelled at 2,
    # before any wave, so it is never released (wave field 0). The wave of tick 6 releases nothing: no event, no
    # number. bbb's wait grows at tallies 1 and 2 while it waits for its wave.
    spec = spec_of(pickers=1, features={"cancel": {"picking": "STOP", "restock": "NEW"},
                                        "waves": {"mode": "ALL", "period": 3, "size": 2}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=10
        ORDER at=0 name=aaa prio=1 lines=bolt:2
        ORDER at=1 name=bbb prio=1 lines=bolt:1
        ORDER at=2 name=ccc prio=1 lines=bolt:1
        CANCEL at=2 name=ccc
        ORDER at=3 name=ddd prio=1 lines=bolt:1
        END at=8
    """)
    assert out == [
        "0 RECEIVE L1 bolt 10", "0 PLACED aaa 2", "0 WAVE 1 aaa", "0 ALLOC T1 aaa bolt 2 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 PLACED bbb 1", "1 SHIP aaa 2 0",
        "2 PLACED ccc 1", "2 CANCELLED ccc",
        "3 PLACED ddd 1", "3 WAVE 2 bbb,ddd", "3 ALLOC T2 bbb bolt 1 L1", "3 ALLOC T3 ddd bolt 1 L1", "3 PICK P1 T2",
        "4 PICKED P1 T2", "4 PICK P1 T3", "4 SHIP bbb 1 0",
        "5 PICKED P1 T3", "5 SHIP ddd 1 0",
        "END 8", "ORDER aaa SHIPPED 2 2 1 0 1", "ORDER bbb SHIPPED 1 1 4 2 2", "ORDER ccc CANCELLED 0 1 2 0 0",
        "ORDER ddd SHIPPED 1 1 5 0 2", "ITEM bolt 6 0 0", "PICKER P1 3 3", "CANCELLED 1 0",
    ]


WORKLOAD = """
    RECEIVE at=0 item=nut qty=10
    ORDER at=1 name=aaa prio=3 lines=nut:1
    ORDER at=1 name=bbb prio=2 lines=nut:1
    ORDER at=2 name=ccc prio=1 lines=nut:1
    END at=10
"""


def test_priority_mode_releases_the_most_urgent():
    # Period 4, size 2: the wave of tick 0 finds no order and writes nothing. At 4, aaa (prio 3), bbb (2) and ccc (1)
    # wait: the 2 most urgent are ccc and bbb, listed by number: WAVE 1 bbb,ccc. aaa waits for the wave of tick 8.
    spec = spec_of(features={"waves": {"mode": "PRIORITY", "period": 4, "size": 2}})
    assert run(spec, WORKLOAD) == [
        "0 RECEIVE L1 nut 10", "1 PLACED aaa 1", "1 PLACED bbb 1", "2 PLACED ccc 1",
        "4 WAVE 1 bbb,ccc", "4 ALLOC T1 bbb nut 1 L1", "4 ALLOC T2 ccc nut 1 L1", "4 PICK P1 T1", "4 PICK P2 T2",
        "5 PICKED P1 T1", "5 PICKED P2 T2", "5 SHIP bbb 1 0", "5 SHIP ccc 1 0",
        "8 WAVE 2 aaa", "8 ALLOC T3 aaa nut 1 L1", "8 PICK P1 T3",
        "9 PICKED P1 T3", "9 SHIP aaa 1 0",
        "END 10", "ORDER aaa SHIPPED 1 1 9 7 2", "ORDER bbb SHIPPED 1 1 5 3 1", "ORDER ccc SHIPPED 1 1 5 2 1",
        "ITEM nut 7 0 0", "PICKER P1 2 2", "PICKER P2 1 1",
    ]


def test_size_mode_releases_the_smallest_numbers():
    # The same workload with SIZE: the wave of tick 4 releases aaa and bbb, the 2 smallest numbers; ccc waits for 8.
    spec = spec_of(features={"waves": {"mode": "SIZE", "period": 4, "size": 2}})
    assert run(spec, WORKLOAD) == [
        "0 RECEIVE L1 nut 10", "1 PLACED aaa 1", "1 PLACED bbb 1", "2 PLACED ccc 1",
        "4 WAVE 1 aaa,bbb", "4 ALLOC T1 aaa nut 1 L1", "4 ALLOC T2 bbb nut 1 L1", "4 PICK P1 T1", "4 PICK P2 T2",
        "5 PICKED P1 T1", "5 PICKED P2 T2", "5 SHIP aaa 1 0", "5 SHIP bbb 1 0",
        "8 WAVE 2 ccc", "8 ALLOC T3 ccc nut 1 L1", "8 PICK P1 T3",
        "9 PICKED P1 T3", "9 SHIP ccc 1 0",
        "END 10", "ORDER aaa SHIPPED 1 1 5 3 1", "ORDER bbb SHIPPED 1 1 5 3 1", "ORDER ccc SHIPPED 1 1 9 6 2",
        "ITEM nut 7 0 0", "PICKER P1 2 2", "PICKER P2 1 1",
    ]


def test_waves_smoke_and_witnesses():
    smoke(["waves", "cancel", "aging"])
    found = witnessed_changes("waves")
    assert found.get("add", 0) >= 9, found
    assert found.get("A wave", 0) >= 7 and found.get("Waves", 0) >= 7, found
