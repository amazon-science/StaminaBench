"""Safety stock on hand-derived workloads: the split of the reserve over the lots and the protected priorities."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    RECEIVE at=0 item=pin qty=3
    RECEIVE at=0 item=pin qty=1
    ORDER at=0 name=aaa prio=3 lines=pin:4
    ORDER at=1 name=bbb prio=1 lines=pin:3
    END at=6
"""


def test_safety_reserve_in_the_last_lots():
    # keep 2, LAST: L2 (1 free) holds 1 and L1 (3 free) holds 1, so aaa (priority 3) is offered 2 by L1 and none by
    # L2. At 1 the two lots have 1 free unit each, 2 in all, which the reserve holds: aaa takes nothing, while bbb
    # (priority 1) takes both.
    spec = spec_of(pickers=1, features={"safety": {"keep": 2, "protect": "P3", "split": "LAST"}})
    assert run(spec, WORKLOAD) == [
        "0 RECEIVE L1 pin 3", "0 RECEIVE L2 pin 1", "0 PLACED aaa 4", "0 ALLOC T1 aaa pin 2 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 PLACED bbb 3", "1 ALLOC T2 bbb pin 1 L1", "1 ALLOC T3 bbb pin 1 L2", "1 PICK P1 T2",
        "2 PICKED P1 T2", "2 PICK P1 T3",
        "3 PICKED P1 T3",
        "END 6", "ORDER aaa OPEN 0 4 - 6", "ORDER bbb OPEN 0 3 - 5", "ITEM pin 0 0 3", "PICKER P1 3 3",
    ]


def test_safety_reserve_in_the_first_lots():
    # FIRST: L1 holds the whole reserve of 2, so it offers aaa 1 and L2 offers 1; after T1 the split is made anew
    # and L1 (2 free) still holds 2. At 1, L1 has 2 free units, all of the reserve, and L2 none: aaa takes nothing
    # and bbb takes the 2 of L1.
    spec = spec_of(pickers=1, features={"safety": {"keep": 2, "protect": "P3", "split": "FIRST"}})
    assert run(spec, WORKLOAD) == [
        "0 RECEIVE L1 pin 3", "0 RECEIVE L2 pin 1", "0 PLACED aaa 4", "0 ALLOC T1 aaa pin 1 L1",
        "0 ALLOC T2 aaa pin 1 L2", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 PLACED bbb 3", "1 ALLOC T3 bbb pin 2 L1", "1 PICK P1 T2",
        "2 PICKED P1 T2", "2 PICK P1 T3",
        "3 PICKED P1 T3",
        "END 6", "ORDER aaa OPEN 0 4 - 6", "ORDER bbb OPEN 0 3 - 5", "ITEM pin 0 0 3", "PICKER P1 3 3",
    ]


def test_safety_protects_from_priority_two_under_line():
    # P2: aaa and bbb (priority 2) can take 4 - 1 = 3 units. Under LINE aaa (need 4) takes nothing and bbb (need 3)
    # takes 3. At 1, aaa can take 1 - 1 = 0, while ccc (priority 1) takes the last unit.
    spec = spec_of(fill="LINE", features={"safety": {"keep": 1, "protect": "P2", "split": "FIRST"}})
    assert run(spec, """
        RECEIVE at=0 item=cog qty=4
        ORDER at=0 name=aaa prio=2 lines=cog:4
        ORDER at=0 name=bbb prio=2 lines=cog:3
        ORDER at=1 name=ccc prio=1 lines=cog:1
        END at=4
    """) == [
        "0 RECEIVE L1 cog 4", "0 PLACED aaa 4", "0 PLACED bbb 3", "0 ALLOC T1 bbb cog 3 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 PLACED ccc 1", "1 ALLOC T2 ccc cog 1 L1", "1 PICK P1 T2", "1 SHIP bbb 3 0",
        "2 PICKED P1 T2", "2 SHIP ccc 1 0",
        "END 4", "ORDER aaa OPEN 0 4 - 4", "ORDER bbb SHIPPED 3 3 1 0", "ORDER ccc SHIPPED 1 1 2 0",
        "ITEM cog 0 0 4", "PICKER P1 2 2", "PICKER P2 0 0",
    ]


def test_safety_smoke_and_witnesses():
    smoke(["safety", "nomix", "cancel", "expiry"])
    found = witnessed_changes("safety")
    assert found.get("add", 0) >= 8 and found.get("The safety stock is", 0) >= 12, found
