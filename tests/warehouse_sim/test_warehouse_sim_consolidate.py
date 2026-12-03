"""Consolidation: an order of a group ships only when every order of its group is ready."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes

CREDIT = {"mode": "REJECT", "limit": 14}


def consolidate_spec(group="CUSTOMER", urgent="WAIT", window=4, ship="COMPLETE", credit=None):
    return spec_of(pickers=1, ship=ship, features={
        "credit": credit or CREDIT, "consolidate": {"group": group, "window": window, "urgent": urgent}})


def test_an_order_waits_for_the_other_orders_of_its_customer():
    # aaa is all picked at 1, so it is ready, but bbb of the same customer needs its nut until L2 comes at 3, and its
    # task is allocated (not picked) at 3: aaa's group keeps it from shipping at 1, 2 and 3 (grouped 3). At 4 both
    # are ready and ship together, in number order.
    out = run(consolidate_spec(), """
        RECEIVE at=0 item=bolt qty=2
        ORDER at=0 name=aaa prio=2 lines=bolt:2 cust=ash
        ORDER at=0 name=bbb prio=2 lines=nut:1 cust=ash
        RECEIVE at=3 item=nut qty=1
        END at=7
    """)
    assert out == [
        "0 RECEIVE L1 bolt 2", "0 PLACED aaa 2", "0 PLACED bbb 1", "0 ALLOC T1 aaa bolt 2 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1",
        "3 RECEIVE L2 nut 1", "3 ALLOC T2 bbb nut 1 L2", "3 PICK P1 T2",
        "4 PICKED P1 T2", "4 SHIP aaa 2 0", "4 SHIP bbb 1 0",
        "END 7", "ORDER aaa SHIPPED 2 2 4 0 3", "ORDER bbb SHIPPED 1 1 4 3 0",
        "ITEM bolt 0 0 0", "ITEM nut 0 0 0", "PICKER P1 2 2", "CUSTOMER ash 2 0 3 0",
    ]


WINDOWED = """
    RECEIVE at=0 item=bolt qty=2
    ORDER at=0 name=aaa prio=2 lines=bolt:2 cust=ash
    ORDER at=0 name=ccc prio=1 lines=nut:1 cust=ash
    ORDER at=5 name=bbb prio=3 lines=gear:1 cust=ash
    END at=6
"""


def test_windows_and_urgent_orders_alone():
    # Windows of 4 ticks: aaa (placed at 0, window 0) and bbb (placed at 5, window 1) are in different groups, and
    # with ALONE ccc (priority 1) is in no group: aaa's group is aaa alone, so it ships at 1 as usual.
    out = run(consolidate_spec("WINDOW", "ALONE"), WINDOWED)
    assert out == [
        "0 RECEIVE L1 bolt 2", "0 PLACED aaa 2", "0 PLACED ccc 1", "0 ALLOC T1 aaa bolt 2 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 SHIP aaa 2 0",
        "5 PLACED bbb 1",
        "END 6", "ORDER aaa SHIPPED 2 2 1 0 0", "ORDER ccc OPEN 0 1 - 6 0", "ORDER bbb OPEN 0 1 - 1 0",
        "ITEM bolt 0 0 0", "ITEM gear 0 0 1", "ITEM nut 0 0 1", "PICKER P1 1 1", "CUSTOMER ash 3 0 2 2",
    ]


def test_an_urgent_order_keeps_its_group_waiting():
    # The same workload with one group per customer and WAIT: ccc never gets its nut, so aaa is ready but kept from
    # shipping in the shipping steps of 1 to 5 (grouped 5); bbb joins the group at 5.
    out = run(consolidate_spec("CUSTOMER", "WAIT"), WINDOWED)
    assert out == [
        "0 RECEIVE L1 bolt 2", "0 PLACED aaa 2", "0 PLACED ccc 1", "0 ALLOC T1 aaa bolt 2 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1",
        "5 PLACED bbb 1",
        "END 6", "ORDER aaa OPEN 0 2 - 0 5", "ORDER ccc OPEN 0 1 - 6 0", "ORDER bbb OPEN 0 1 - 1 0",
        "ITEM bolt 0 0 0", "ITEM gear 0 0 1", "ITEM nut 0 0 1", "PICKER P1 1 1", "CUSTOMER ash 3 0 0 4",
    ]


def test_partial_shipping_and_orders_kept_out_by_credit():
    # PARTIAL: ready means picked units. Limit 5, WAIT: bbb (2 + 4 = 6) is kept out, so it is in no group; ccc
    # (2 + 1 = 3) is placed. aaa and ccc are ash's group. At 1 aaa has picked 2 units but ccc none (T2 is being
    # picked): aaa is kept (grouped 1). At 2 both have picked units and ship together. At 2 the credit check comes
    # before the shipping step, so bbb is let in only at 3 (0 + 4); at 4 it is alone in its group and ships.
    spec = consolidate_spec(ship="PARTIAL", credit={"mode": "WAIT", "limit": 5})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=8
        ORDER at=0 name=aaa prio=2 lines=bolt:2 cust=ash
        ORDER at=0 name=bbb prio=2 lines=bolt:4 cust=ash
        ORDER at=0 name=ccc prio=2 lines=bolt:1 cust=ash
        END at=6
    """)
    assert out == [
        "0 RECEIVE L1 bolt 8", "0 PLACED aaa 2", "0 PLACED bbb 4", "0 CREDIT bbb", "0 PLACED ccc 1",
        "0 ALLOC T1 aaa bolt 2 L1", "0 ALLOC T2 ccc bolt 1 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 PICK P1 T2",
        "2 PICKED P1 T2", "2 SHIP aaa 2 0", "2 SHIP ccc 1 0",
        "3 CREDIT_OK bbb", "3 ALLOC T3 bbb bolt 4 L1", "3 PICK P1 T3",
        "4 PICKED P1 T3", "4 SHIP bbb 4 0",
        "END 6", "ORDER aaa SHIPPED 2 2 2 0 1", "ORDER bbb SHIPPED 4 4 4 3 0", "ORDER ccc SHIPPED 1 1 2 0 0",
        "ITEM bolt 1 0 0", "PICKER P1 3 3", "CUSTOMER ash 3 1 7 0",
    ]


def test_consolidate_smoke_and_witnesses():
    smoke(["consolidate", "carriers", "packing", "docks", "minship", "maxship", "due", "holds"])
    found = witnessed_changes("consolidate")
    assert found.get("add", 0) >= 7, found
    assert found.get("Only the orders of a customer placed in the same window of ticks", 0) \
        + found.get("All the open orders of a customer", 0) >= 4, found
    assert found.get("An order of priority 1", 0) >= 4, found
