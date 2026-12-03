"""Shorting: the needed units of a line (or an order) that needs units in `limit` tally steps in a row are cut."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes


def short_spec(limit, urgent, lines, ship="COMPLETE", features=None):
    return spec_of(pickers=1, ship=ship, features={**(features or {}),
                                                   "shortship": {"limit": limit, "urgent": urgent, "lines": lines}})


def test_lines_are_shorted_and_the_order_ships_the_rest():
    # aaa takes the 2 bolts of L1 at 0; its bolt line needs 1 and its nut line 1 from then on. Their counts grow at
    # the tallies of 0 to 3 and reach 4 at 3: both lines are shorted in line order. The wait grew at 3 before. aaa
    # then orders 2 units, all picked: it ships at 4 (COMPLETE).
    out = run(short_spec(4, "CUT", "ALL"), """
        RECEIVE at=0 item=bolt qty=2
        ORDER at=0 name=aaa prio=2 lines=bolt:3,nut:1
        END at=7
    """)
    assert out == [
        "0 RECEIVE L1 bolt 2", "0 PLACED aaa 4", "0 ALLOC T1 aaa bolt 2 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1",
        "3 SHORTED aaa bolt 1", "3 SHORTED aaa nut 1",
        "4 SHIP aaa 2 0",
        "END 7", "ORDER aaa SHIPPED 2 2 4 4 2", "ITEM bolt 0 0 0", "ITEM nut 0 0 0", "PICKER P1 1 1",
    ]


def test_urgent_orders_and_closed_orders():
    # Limit 3, ALL, KEEP. ccc has priority 1: its line is never shorted. aaa and bbb count 1, 2, 3 at the tallies of
    # 0, 1, 2. At 2 aaa took the bolt of L1 but still needs 2, so it is shorted by 2 and ships its bolt at 3. bbb is
    # cut by 2, has no unit left and closes without an event (finish 2, wait 3). ccc waits to the end.
    out = run(short_spec(3, "KEEP", "ALL"), """
        ORDER at=0 name=aaa prio=2 lines=bolt:3
        ORDER at=0 name=bbb prio=2 lines=nut:2
        ORDER at=0 name=ccc prio=1 lines=nut:1
        RECEIVE at=2 item=bolt qty=1
        END at=8
    """)
    assert out == [
        "0 PLACED aaa 3", "0 PLACED bbb 2", "0 PLACED ccc 1",
        "2 RECEIVE L1 bolt 1", "2 ALLOC T1 aaa bolt 1 L1", "2 PICK P1 T1", "2 SHORTED aaa bolt 2",
        "2 SHORTED bbb nut 2",
        "3 PICKED P1 T1", "3 SHIP aaa 1 0",
        "END 8", "ORDER aaa SHIPPED 1 1 3 3 2", "ORDER bbb CLOSED 0 0 2 3 2", "ORDER ccc OPEN 0 1 - 8 0",
        "ITEM bolt 0 0 0", "ITEM nut 0 0 1", "PICKER P1 1 1",
    ]


def test_only_started_lines_are_shorted():
    # STARTED, limit 3: the counts of aaa's line (nothing taken) stay 0 until it takes the bolt of L1 at 2; then it
    # counts 1, 2, 3 at 2, 3, 4 and is cut by 2 at 4. bbb never takes a unit and is never shorted.
    out = run(short_spec(3, "CUT", "STARTED"), """
        ORDER at=0 name=aaa prio=2 lines=bolt:3
        ORDER at=0 name=bbb prio=2 lines=nut:2
        RECEIVE at=2 item=bolt qty=1
        END at=7
    """)
    assert out == [
        "0 PLACED aaa 3", "0 PLACED bbb 2",
        "2 RECEIVE L1 bolt 1", "2 ALLOC T1 aaa bolt 1 L1", "2 PICK P1 T1",
        "3 PICKED P1 T1",
        "4 SHORTED aaa bolt 2",
        "5 SHIP aaa 1 0",
        "END 7", "ORDER aaa SHIPPED 1 1 5 5 2", "ORDER bbb OPEN 0 2 - 7 0",
        "ITEM bolt 0 0 0", "ITEM nut 0 0 2", "PICKER P1 1 1",
    ]


def test_a_cut_that_leaves_every_unit_shipped():
    # PARTIAL shipping: aaa ships 2 of 3 at 1, and its line needs 1 from 0 on: the count reaches 4 at 3, the cut
    # leaves 2 units, all shipped, so aaa enters SHIPPED at 3 without a SHIP event.
    out = run(short_spec(4, "CUT", "ALL", ship="PARTIAL"), """
        RECEIVE at=0 item=bolt qty=2
        ORDER at=0 name=aaa prio=2 lines=bolt:3
        END at=6
    """)
    assert out == [
        "0 RECEIVE L1 bolt 2", "0 PLACED aaa 3", "0 ALLOC T1 aaa bolt 2 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 SHIP aaa 2 1",
        "3 SHORTED aaa bolt 1",
        "END 6", "ORDER aaa SHIPPED 2 2 3 4 1", "ITEM bolt 0 0 0", "PICKER P1 1 1",
    ]


def test_held_orders_keep_their_counts():
    # Limit 3: aaa counts 1 at 0, is HELD at 1 and 2 (its count stays 1), is released at 3 and counts 2, 3 at 3, 4:
    # cut at 4, no unit left: CLOSED. Its wait grows at 0, 3 and 4.
    spec = short_spec(3, "CUT", "ALL", features={"holds": {"tasks": "KEEP"}})
    out = run(spec, """
        ORDER at=0 name=aaa prio=2 lines=nut:2
        HOLD at=1 name=aaa
        RELEASE at=3 name=aaa
        END at=6
    """)
    assert out == [
        "0 PLACED aaa 2", "1 HELD aaa", "3 RELEASED aaa", "4 SHORTED aaa nut 2",
        "END 6", "ORDER aaa CLOSED 0 0 4 3 2 2", "ITEM nut 0 0 0", "PICKER P1 0 0",
    ]


def test_shortship_smoke_and_witnesses():
    smoke(["shortship", "amend", "kits", "subs", "holds", "due", "credit"])
    found = witnessed_changes("shortship")
    assert found.get("add", 0) >= 7, found
    assert found.get("The lines of orders of priority 1 are", 0) >= 4, found
    assert found.get("Only the lines that have taken some of their units are", 0) \
        + found.get("Lines that have taken none of their units are", 0) >= 5, found
