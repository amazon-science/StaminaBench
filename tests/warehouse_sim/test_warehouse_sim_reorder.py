"""Reorder: items below their reorder point are ordered from the supplier, on hand-derived workloads."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    RECEIVE at=0 item=cog qty=4
    ORDER at=0 name=aaa prio=1 lines=cog:3
    ORDER at=1 name=bbb prio=1 lines=cog:4
    END at=8
"""


def reorder_spec(need, size, **features):
    return spec_of(pickers=1, features={"reorder": {"point": 3, "batch": 5, "lead": 3, "need": need, "size": size},
                                        **features})


def test_fixed_reorders_counting_the_need():
    # At the end of the allocation step of 0: position 1 free + 0 on order - 0 need = 1 < 3: 5 cogs on order, due at
    # 3. At 1, bbb takes the last cog; position 0 + 5 - 3 = 2 < 3: 5 more, due at 4. At 2: 0 + 10 - 3 = 7. The
    # arrivals at 3 and 4 come before the commands, as RECEIVE commands (L2, L3).
    out = run(reorder_spec("COUNT", "FIXED"), WORKLOAD)
    assert out == [
        "0 RECEIVE L1 cog 4", "0 PLACED aaa 3", "0 ALLOC T1 aaa cog 3 L1", "0 REORDER cog 5", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 PLACED bbb 4", "1 ALLOC T2 bbb cog 1 L1", "1 REORDER cog 5", "1 PICK P1 T2",
        "1 SHIP aaa 3 0",
        "2 PICKED P1 T2",
        "3 RECEIVE L2 cog 5", "3 ALLOC T3 bbb cog 3 L2", "3 PICK P1 T3",
        "4 PICKED P1 T3", "4 RECEIVE L3 cog 5", "4 SHIP bbb 4 0",
        "END 8", "ORDER aaa SHIPPED 3 3 1 0", "ORDER bbb SHIPPED 4 4 4 2", "ITEM cog 7 0 0 0", "PICKER P1 3 3",
    ]


def test_reorders_up_to_a_level_ignoring_the_need():
    # UPTO the level 3 + 5 = 8, needs ignored: at 0 the position is 1, so 7 are ordered. At 1 it is 0 + 7 = 7.
    # At 3 the 7 cogs arrive as L2 and bbb takes 3: position 4.
    out = run(reorder_spec("IGNORE", "UPTO"), WORKLOAD)
    assert out == [
        "0 RECEIVE L1 cog 4", "0 PLACED aaa 3", "0 ALLOC T1 aaa cog 3 L1", "0 REORDER cog 7", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 PLACED bbb 4", "1 ALLOC T2 bbb cog 1 L1", "1 PICK P1 T2", "1 SHIP aaa 3 0",
        "2 PICKED P1 T2",
        "3 RECEIVE L2 cog 7", "3 ALLOC T3 bbb cog 3 L2", "3 PICK P1 T3",
        "4 PICKED P1 T3", "4 SHIP bbb 4 0",
        "END 8", "ORDER aaa SHIPPED 3 3 1 0", "ORDER bbb SHIPPED 4 4 4 2", "ITEM cog 4 0 0 0", "PICKER P1 3 3",
    ]


def test_arrivals_meet_quarantine_and_capacity():
    # quarantine ALL (2 ticks), cap 12 FIT, point 2, batch 6, lead 3, needs ignored. L1 (qc=fail) counts while in
    # quarantine; it fails at 2, and at the end of that allocation step cog is reordered. At 5 the 6 cogs find a room
    # of 4 (L2 holds 8 nuts): OVERFLOW 2 and L3 with 4, which is in quarantine until 7 like any RECEIVE.
    spec = spec_of(pickers=1, features={
        "quarantine": {"which": "ALL", "ticks": 2},
        "capacity": {"cap": 12, "mode": "FIT", "count": "ONHAND"},
        "reorder": {"point": 2, "batch": 6, "lead": 3, "need": "IGNORE", "size": "FIXED"}})
    out = run(spec, """
        RECEIVE at=0 item=cog qty=4 qc=fail
        RECEIVE at=0 item=nut qty=8
        ORDER at=0 name=aaa prio=1 lines=cog:2
        END at=9
    """)
    assert out == [
        "0 RECEIVE L1 cog 4", "0 RECEIVE L2 nut 8", "0 PLACED aaa 2",
        "2 FAILED L1 4", "2 CLEARED L2", "2 REORDER cog 6",
        "5 OVERFLOW cog 2", "5 RECEIVE L3 cog 4",
        "7 CLEARED L3", "7 ALLOC T1 aaa cog 2 L3", "7 PICK P1 T1",
        "8 PICKED P1 T1", "8 SHIP aaa 2 0",
        "END 9", "ORDER aaa SHIPPED 2 2 8 7", "ITEM cog 2 0 0 0", "ITEM nut 8 0 0 0", "PICKER P1 1 1",
        "QUARANTINE 2 1 4", "CAPACITY 1 2",
    ]


def test_items_named_only_by_orders_and_arrivals_after_the_end():
    # The picking step comes first. gear is named only by an ORDER at 1: at the end of that allocation step its
    # position is 0 - 2 = -2, so the level 8 needs 10. They are due at 4 but the run ends at 4: still on order.
    out = run(spec_of(pickers=1, pick_first=True, features={
        "reorder": {"point": 3, "batch": 5, "lead": 3, "need": "COUNT", "size": "UPTO"}}), """
        RECEIVE at=0 item=cog qty=9
        ORDER at=1 name=aaa prio=2 lines=gear:2
        END at=4
    """)
    assert out == [
        "0 RECEIVE L1 cog 9",
        "1 PLACED aaa 2", "1 REORDER gear 10",
        "END 4", "ORDER aaa OPEN 0 2 - 3", "ITEM cog 9 0 0 0", "ITEM gear 0 0 2 10", "PICKER P1 0 0",
    ]


def test_reorder_smoke_and_witnesses():
    smoke(["reorder", "cancel", "expiry", "quarantine", "capacity"], n_specs=10, n_workloads=10)
    found = witnessed_changes("reorder")
    for key in ("add", "The position of an item", "A reorder", "The reorder point is", "The reorder batch is",
                "Units ordered from the supplier"):
        assert found.get(key, 0) >= 7, (key, found)
