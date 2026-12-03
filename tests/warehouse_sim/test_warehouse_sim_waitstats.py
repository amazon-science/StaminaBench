"""Wait statistics on hand-derived workloads."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    RECEIVE at=0 item=bolt qty=2
    ORDER at=0 name=aaa prio=2 lines=bolt:2
    ORDER at=0 name=bbb prio=1 lines=bolt:1
    ORDER at=1 name=ccc prio=2 lines=gear:1
    RECEIVE at=2 item=bolt qty=1
    END at=5
"""
# aaa ships at 1 with wait 0; bbb gets its bolt from L2 at 2 and ships at 3, wait 2 (tally steps 0 and 1); ccc never
# gets a gear: it is OPEN at the end with wait 4 (tally steps 1 to 4).
CORE = ["0 RECEIVE L1 bolt 2", "0 PLACED aaa 2", "0 PLACED bbb 1", "0 ALLOC T1 aaa bolt 2 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 PLACED ccc 1", "1 SHIP aaa 2 0",
        "2 RECEIVE L2 bolt 1", "2 ALLOC T2 bbb bolt 1 L2", "2 PICK P1 T2",
        "3 PICKED P1 T2", "3 SHIP bbb 1 0",
        "END 5", "ORDER aaa SHIPPED 2 2 1 0", "ORDER bbb SHIPPED 1 1 3 2", "ORDER ccc OPEN 0 1 - 4",
        "ITEM bolt 0 0 0", "ITEM gear 0 0 1", "PICKER P1 2 2"]


def stats(**params):
    return run(spec_of(pickers=1, features={"waitstats": params}), WORKLOAD)


def test_waits_of_shipped_orders_by_priority():
    # Shipped: bbb (priority 1, wait 2) and aaa (priority 2, wait 0); group 3 is empty; ALL: 2 orders, total 2,
    # mean 1, largest 2 (bbb).
    assert stats(wait="REPORT", orders="SHIPPED", group="PRIO") == CORE + [
        "WAITS 1 1 2 2 2 bbb", "WAITS 2 1 0 0 0 aaa", "WAITS 3 0 0 0 0 -", "WAITS ALL 2 2 1 2 bbb"]


def test_waits_of_all_placed_orders():
    # REPORT, PLACED: ccc counts with its wait 4 in group 2: total 4, mean 2. ALL: 0 + 2 + 4 = 6, mean 2.
    assert stats(wait="REPORT", orders="PLACED", group="PRIO") == CORE + [
        "WAITS 1 1 2 2 2 bbb", "WAITS 2 2 4 2 4 ccc", "WAITS 3 0 0 0 0 -", "WAITS ALL 3 6 2 4 ccc"]
    # SPAN, PLACED, ALL: aaa 1 - 0 = 1, bbb 3 - 0 = 3, ccc has not terminated: 5 - 1 = 4. Total 8, mean ⌊8/3⌋ = 2.
    assert stats(wait="SPAN", orders="PLACED", group="ALL") == CORE + ["WAITS ALL 3 8 2 4 ccc"]


CANCEL_WORKLOAD = """
    RECEIVE at=0 item=pin qty=3
    ORDER at=0 name=ddd prio=3 lines=pin:1
    ORDER at=0 name=eee prio=1 lines=pin:2
    ORDER at=0 name=ggg prio=1 lines=gear:1
    ORDER at=1 name=fff prio=1 lines=pin:1
    RECEIVE at=2 item=pin qty=1
    CANCEL at=3 name=ggg
    END at=5
"""
CANCEL_CORE = [
    "0 RECEIVE L1 pin 3", "0 PLACED ddd 1", "0 PLACED eee 2", "0 PLACED ggg 1", "0 ALLOC T1 ddd pin 1 L1",
    "0 ALLOC T2 eee pin 2 L1", "0 PICK P1 T1", "0 PICK P2 T2",
    "1 PICKED P1 T1", "1 PICKED P2 T2", "1 PLACED fff 1", "1 SHIP ddd 1 0", "1 SHIP eee 2 0",
    "2 RECEIVE L2 pin 1", "2 ALLOC T3 fff pin 1 L2", "2 PICK P1 T3",
    "3 PICKED P1 T3", "3 CANCELLED ggg", "3 SHIP fff 1 0",
    "END 5", "ORDER ddd SHIPPED 1 1 1 0", "ORDER eee SHIPPED 2 2 1 0", "ORDER ggg CANCELLED 0 1 3 3",
    "ORDER fff SHIPPED 1 1 3 1", "ITEM gear 0 0 0", "ITEM pin 0 0 0", "PICKER P1 2 2", "PICKER P2 1 1",
    "CANCELLED 1 0",
]


def test_spans_with_a_cancelled_order():
    # SPAN: ddd and eee ship at 1 (span 1), fff is placed at 1 and ships at 3 (span 2). SHIPPED leaves out the
    # cancelled ggg: total 4, mean ⌊4/3⌋ = 1, largest 2 (fff).
    cancel = {"picking": "STOP", "restock": "SCRAP"}
    spec = spec_of(features={"cancel": cancel, "waitstats": {"wait": "SPAN", "orders": "SHIPPED", "group": "ALL"}})
    assert run(spec, CANCEL_WORKLOAD) == CANCEL_CORE + ["WAITS ALL 3 4 1 2 fff"]
    # PLACED: ggg counts with 3 - 0 = 3, its finish tick minus its placing: total 7, mean 1, largest 3 (ggg).
    spec = spec_of(features={"cancel": cancel, "waitstats": {"wait": "SPAN", "orders": "PLACED", "group": "ALL"}})
    assert run(spec, CANCEL_WORKLOAD) == CANCEL_CORE + ["WAITS ALL 4 7 1 3 ggg"]


def test_ties_go_to_the_smallest_order_number():
    # kkk and jjj never get a nut and both wait 4; kkk has the smaller number. lll ships at 2 with wait 0. Group 3:
    # total 8, mean 4; ALL: total 8, mean ⌊8/3⌋ = 2.
    spec = spec_of(pickers=1, features={"waitstats": {"wait": "REPORT", "orders": "PLACED", "group": "PRIO"}})
    out = run(spec, """
        ORDER at=0 name=kkk prio=3 lines=nut:1
        ORDER at=0 name=jjj prio=3 lines=nut:2
        RECEIVE at=0 item=bolt qty=1
        ORDER at=1 name=lll prio=1 lines=bolt:1
        END at=4
    """)
    assert out == [
        "0 PLACED kkk 1", "0 PLACED jjj 2", "0 RECEIVE L1 bolt 1",
        "1 PLACED lll 1", "1 ALLOC T1 lll bolt 1 L1", "1 PICK P1 T1",
        "2 PICKED P1 T1", "2 SHIP lll 1 0",
        "END 4", "ORDER kkk OPEN 0 1 - 4", "ORDER jjj OPEN 0 2 - 4", "ORDER lll SHIPPED 1 1 2 0",
        "ITEM bolt 0 0 0", "ITEM nut 0 0 3", "PICKER P1 1 1",
        "WAITS 1 1 0 0 0 lll", "WAITS 2 0 0 0 0 -", "WAITS 3 2 8 4 4 kkk", "WAITS ALL 3 8 2 4 kkk",
    ]


def test_waitstats_smoke_and_witnesses():
    smoke(["waitstats", "cancel", "expiry", "breaks"])
    found = witnessed_changes("waitstats")
    assert found.get("add", 0) >= 7, found
    for key in ("The wait statistics", "The orders of the wait statistics are", "The `WAITS` lines of the report"):
        assert found.get(key, 0) >= 6, (key, found)
