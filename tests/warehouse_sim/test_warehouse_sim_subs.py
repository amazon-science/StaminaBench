"""Substitutes on hand-derived workloads."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_after_one_way_with_line_fill():
    # AFTER, ONE. screw becomes a substitute for bolt; the same SUB again and a SUB of an item with itself fail.
    # LINE: aaa's bolt line can take 1 (L1) + 3 (screw L2) >= 3, so it takes L1's unit, then 2 from L2; the ALLOC
    # names screw. bbb's screw line can take only L2's last unit (bolt is no substitute for screw), so it takes
    # nothing until L3 arrives at 1. The ITEM line of screw counts the 2 units picked for bolt.
    spec = spec_of(fill="LINE", features={"subs": {"order": "AFTER", "way": "ONE"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=1
        RECEIVE at=0 item=screw qty=3
        SUB at=0 item=bolt with=screw
        SUB at=0 item=bolt with=screw
        SUB at=0 item=nut with=nut
        ORDER at=0 name=aaa prio=1 lines=bolt:3
        ORDER at=0 name=bbb prio=1 lines=screw:2
        RECEIVE at=1 item=screw qty=1
        END at=5
    """)
    assert out == [
        "0 RECEIVE L1 bolt 1", "0 RECEIVE L2 screw 3", "0 SUB bolt screw", "0 SUB_FAILED bolt screw",
        "0 SUB_FAILED nut nut", "0 PLACED aaa 3", "0 PLACED bbb 2", "0 ALLOC T1 aaa bolt 1 L1",
        "0 ALLOC T2 aaa screw 2 L2", "0 PICK P1 T1", "0 PICK P2 T2",
        "1 PICKED P1 T1", "1 PICKED P2 T2", "1 RECEIVE L3 screw 1", "1 ALLOC T3 bbb screw 1 L2",
        "1 ALLOC T4 bbb screw 1 L3", "1 PICK P1 T3", "1 PICK P2 T4", "1 SHIP aaa 3 0",
        "2 PICKED P1 T3", "2 PICKED P2 T4", "2 SHIP bbb 2 0",
        "END 5", "ORDER aaa SHIPPED 3 3 1 0", "ORDER bbb SHIPPED 2 2 2 1",
        "ITEM bolt 0 0 0 0", "ITEM screw 0 0 0 2", "PICKER P1 2 2", "PICKER P2 2 2",
    ]


def test_mixed_two_way():
    # MIXED, TWO: bolt and screw are substitutes for each other, and the SUB of tick 1 fails. FIFO over both items:
    # aaa's bolt line takes L1 (screw, 2) then 1 from L2 (bolt); bbb's screw line finds L1 empty and takes L2's last
    # unit. PARTIAL shipping ships each picked task at once.
    spec = spec_of(pickers=1, ship="PARTIAL", features={"subs": {"order": "MIXED", "way": "TWO"}})
    out = run(spec, """
        RECEIVE at=0 item=screw qty=2
        RECEIVE at=0 item=bolt qty=2
        SUB at=0 item=bolt with=screw
        ORDER at=0 name=aaa prio=1 lines=bolt:3
        ORDER at=0 name=bbb prio=1 lines=screw:2
        SUB at=1 item=screw with=bolt
        END at=4
    """)
    assert out == [
        "0 RECEIVE L1 screw 2", "0 RECEIVE L2 bolt 2", "0 SUB bolt screw", "0 PLACED aaa 3", "0 PLACED bbb 2",
        "0 ALLOC T1 aaa screw 2 L1", "0 ALLOC T2 aaa bolt 1 L2", "0 ALLOC T3 bbb bolt 1 L2", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 SUB_FAILED screw bolt", "1 PICK P1 T2", "1 SHIP aaa 2 1",
        "2 PICKED P1 T2", "2 PICK P1 T3", "2 SHIP aaa 1 0",
        "3 PICKED P1 T3", "3 SHIP bbb 1 1",
        "END 4", "ORDER aaa SHIPPED 3 3 2 0", "ORDER bbb OPEN 1 2 - 4",
        "ITEM bolt 0 0 0 1", "ITEM screw 0 0 1 2", "PICKER P1 3 3",
    ]


def test_cancel_restocks_substitute_units_as_the_line_item():
    # A cancelled order's bolt line picked a screw unit: it goes back to stock as a bolt lot (cancel restock NEW).
    spec = spec_of(pickers=1, features={"cancel": {"picking": "FINISH", "restock": "NEW"},
                                        "subs": {"order": "AFTER", "way": "ONE"}})
    out = run(spec, """
        RECEIVE at=0 item=screw qty=1
        SUB at=0 item=bolt with=screw
        ORDER at=0 name=aaa prio=1 lines=bolt:1,nut:1
        CANCEL at=2 name=aaa
        END at=3
    """)
    assert out == [
        "0 RECEIVE L1 screw 1", "0 SUB bolt screw", "0 PLACED aaa 2", "0 ALLOC T1 aaa screw 1 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1",
        "2 CANCELLED aaa", "2 RESTOCK L2 bolt 1",
        "END 3", "ORDER aaa CANCELLED 0 2 2 2", "ITEM bolt 1 0 0 0", "ITEM nut 0 0 0 0", "ITEM screw 0 0 0 1",
        "PICKER P1 1 1", "CANCELLED 1 1",
    ]


def test_order_fill_checks_each_line_on_its_own():
    # ORDER: the bolt line can take 3 (screw L1) >= 2 and the screw line 3 >= 2, each checked against the lots before
    # the order takes anything. Then bolt takes 2 of L1, and screw takes as many as it can: L1's last unit. At 1 the
    # screw line can take nothing more (L1 has no free unit), so its last unit stays needed.
    spec = spec_of(pickers=1, fill="ORDER", features={"subs": {"order": "AFTER", "way": "ONE"}})
    out = run(spec, """
        RECEIVE at=0 item=screw qty=3
        SUB at=0 item=bolt with=screw
        ORDER at=0 name=aaa prio=1 lines=bolt:2,screw:2
        END at=2
    """)
    assert out == [
        "0 RECEIVE L1 screw 3", "0 SUB bolt screw", "0 PLACED aaa 4", "0 ALLOC T1 aaa screw 2 L1",
        "0 ALLOC T2 aaa screw 1 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 PICK P1 T2",
        "END 2", "ORDER aaa OPEN 0 4 - 2", "ITEM bolt 0 0 0 0", "ITEM screw 1 1 1 2", "PICKER P1 1 2",
    ]


def test_subs_smoke_and_witnesses():
    smoke(["subs", "cancel", "expiry", "returns"])
    found = witnessed_changes("subs")
    assert found.get("add", 0) >= 9, found
    assert found.get("A line", 0) >= 7 and found.get("A SUB command", 0) >= 7, found
