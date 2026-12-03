"""Drop shipping: lines of items without stock are ordered from the supplier and arrive as picked units."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes


def drop_spec(when, lead, features=None):
    return spec_of(pickers=1, features={**(features or {}), "dropship": {"lead": lead, "when": when}})


def test_lines_of_new_items_are_drop_shipped():
    # NEW, lead 2. aaa's nut line has no lot of nut: DROPSHIP at 0, arrives at 2 (end of the completion step); aaa
    # then has no allocated unit and ships all 5 at 2 (COMPLETE). bbb at 3: still no lot of nut, so drop-shipped,
    # arriving at 5. ccc at 5: L2 of nut exists, so it is allocated as usual.
    out = run(drop_spec("NEW", 2), """
        RECEIVE at=0 item=bolt qty=5
        ORDER at=0 name=aaa prio=2 lines=bolt:2,nut:3
        ORDER at=3 name=bbb prio=2 lines=nut:1
        RECEIVE at=4 item=nut qty=2
        ORDER at=5 name=ccc prio=2 lines=nut:1
        END at=8
    """)
    assert out == [
        "0 RECEIVE L1 bolt 5", "0 PLACED aaa 5", "0 DROPSHIP aaa nut 3", "0 ALLOC T1 aaa bolt 2 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1",
        "2 SUPPLIED aaa nut 3", "2 SHIP aaa 5 0",
        "3 PLACED bbb 1", "3 DROPSHIP bbb nut 1",
        "4 RECEIVE L2 nut 2",
        "5 SUPPLIED bbb nut 1", "5 PLACED ccc 1", "5 ALLOC T2 ccc nut 1 L2", "5 PICK P1 T2", "5 SHIP bbb 1 0",
        "6 PICKED P1 T2", "6 SHIP ccc 1 0",
        "END 8", "ORDER aaa SHIPPED 5 5 2 0", "ORDER bbb SHIPPED 1 1 5 0", "ORDER ccc SHIPPED 1 1 6 0",
        "ITEM bolt 3 0 0 0", "ITEM nut 1 0 0 4", "PICKER P1 2 2",
    ]


def test_lines_of_items_without_free_units_are_drop_shipped():
    # EMPTY, lead 2: at 1 the only lot of bolt has no free unit (T1 was just picked), so bbb is drop-shipped; its
    # unit arrives at 3 and ships at once.
    out = run(drop_spec("EMPTY", 2), """
        RECEIVE at=0 item=bolt qty=2
        ORDER at=0 name=aaa prio=2 lines=bolt:2
        ORDER at=1 name=bbb prio=2 lines=bolt:1
        END at=5
    """)
    assert out == [
        "0 RECEIVE L1 bolt 2", "0 PLACED aaa 2", "0 ALLOC T1 aaa bolt 2 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 PLACED bbb 1", "1 DROPSHIP bbb bolt 1", "1 SHIP aaa 2 0",
        "3 SUPPLIED bbb bolt 1", "3 SHIP bbb 1 0",
        "END 5", "ORDER aaa SHIPPED 2 2 1 0", "ORDER bbb SHIPPED 1 1 3 0", "ITEM bolt 0 0 0 1", "PICKER P1 1 1",
    ]


def test_units_on_the_way_of_a_cancelled_order_never_arrive():
    # aaa is cancelled at 1, before its nuts arrive at 2: nothing arrives, and no event is written.
    spec = drop_spec("NEW", 2, {"cancel": {"picking": "STOP", "restock": "SCRAP"}})
    out = run(spec, """
        ORDER at=0 name=aaa prio=2 lines=nut:2
        CANCEL at=1 name=aaa
        END at=4
    """)
    assert out == [
        "0 PLACED aaa 2", "0 DROPSHIP aaa nut 2", "1 CANCELLED aaa",
        "END 4", "ORDER aaa CANCELLED 0 2 1 0", "ITEM nut 0 0 0 2", "PICKER P1 0 0", "CANCELLED 1 0",
    ]


def test_an_amend_never_cuts_units_on_the_way():
    # DROP: aaa's 4 nuts are on the way (arriving at 3). Units on the way are never cut (Amendments): AMEND to 1 at 1
    # is below them, so it fails; the 4 units arrive at 3 and ship.
    spec = drop_spec("NEW", 3, {"amend": {"new": "ADD", "cut": "DROP"}})
    out = run(spec, """
        ORDER at=0 name=aaa prio=2 lines=nut:4
        AMEND at=1 name=aaa item=nut qty=1
        END at=5
    """)
    assert out == [
        "0 PLACED aaa 4", "0 DROPSHIP aaa nut 4", "1 AMEND_FAILED aaa", "3 SUPPLIED aaa nut 4", "3 SHIP aaa 4 0",
        "END 5", "ORDER aaa SHIPPED 4 4 3 0", "ITEM nut 0 0 0 4", "PICKER P1 0 0", "AMENDS 0 1 0",
    ]


def test_dropship_smoke_and_witnesses():
    smoke(["dropship", "cancel", "amend", "kits", "subs", "holds", "caps", "due", "credit"])
    found = witnessed_changes("dropship")
    assert found.get("add", 0) >= 7, found
    assert found.get("A line is", 0) >= 5, found
    assert found.get("Drop-shipped units", 0) >= 5, found
