"""No overtaking on hand-derived workloads."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_all_blocks_every_later_order():
    # LINE: aaa needs 4 bolts and can take 3, so it takes nothing and is short: BLOCK bolt aaa. bbb is blocked and
    # takes nothing (it is short too, but bolt is blocked already: no event). Every step begins anew.
    spec = spec_of(pickers=1, fill="LINE", features={"noskip": {"who": "ALL"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=3
        ORDER at=0 name=aaa prio=2 lines=bolt:4
        ORDER at=0 name=bbb prio=1 lines=bolt:2
        END at=3
    """)
    assert out == [
        "0 RECEIVE L1 bolt 3", "0 PLACED aaa 4", "0 PLACED bbb 2", "0 BLOCK bolt aaa", "1 BLOCK bolt aaa",
        "2 BLOCK bolt aaa",
        "END 3", "ORDER aaa OPEN 0 4 - 3", "ORDER bbb OPEN 0 2 - 3", "ITEM bolt 3 0 6 3", "PICKER P1 0 0",
    ]


def test_lower_lets_equal_and_more_urgent_orders_take():
    # LOWER: aaa (priority 2) blocks bolt at level 2; bbb (2) and ccc (1) may take it. At 1 aaa can take 0 < 4:
    # BLOCK again; ccc has need 0 and takes no part.
    spec = spec_of(pickers=1, fill="LINE", features={"noskip": {"who": "LOWER"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=3
        ORDER at=0 name=aaa prio=2 lines=bolt:4
        ORDER at=0 name=bbb prio=2 lines=bolt:1
        ORDER at=0 name=ccc prio=1 lines=bolt:2
        END at=2
    """)
    assert out == [
        "0 RECEIVE L1 bolt 3", "0 PLACED aaa 4", "0 PLACED bbb 1", "0 PLACED ccc 2", "0 BLOCK bolt aaa",
        "0 ALLOC T1 bbb bolt 1 L1", "0 ALLOC T2 ccc bolt 2 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 BLOCK bolt aaa", "1 PICK P1 T2", "1 SHIP bbb 1 0",
        "END 2", "ORDER aaa OPEN 0 4 - 2", "ORDER bbb SHIPPED 1 1 1 0", "ORDER ccc OPEN 0 2 - 0",
        "ITEM bolt 2 2 4 2", "PICKER P1 1 2",
    ]


def test_lower_block_level_is_the_most_urgent_short_order():
    # aaa (3) blocks bolt at level 3; bbb (1) blocks nut at level 1. ccc (2): nut is blocked for it (2 > 1), bolt
    # is not (2 <= 3), so it takes 1 bolt. Its nut line is then short, with no event.
    spec = spec_of(pickers=1, fill="LINE", features={"noskip": {"who": "LOWER"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=3
        RECEIVE at=0 item=nut qty=1
        ORDER at=0 name=aaa prio=3 lines=bolt:5
        ORDER at=0 name=bbb prio=1 lines=nut:2
        ORDER at=0 name=ccc prio=2 lines=nut:1,bolt:1
        END at=1
    """)
    assert out == [
        "0 RECEIVE L1 bolt 3", "0 RECEIVE L2 nut 1", "0 PLACED aaa 5", "0 PLACED bbb 2", "0 PLACED ccc 2",
        "0 BLOCK bolt aaa", "0 BLOCK nut bbb", "0 ALLOC T1 ccc bolt 1 L1", "0 PICK P1 T1",
        "END 1", "ORDER aaa OPEN 0 5 - 1", "ORDER bbb OPEN 0 2 - 1", "ORDER ccc OPEN 0 2 - 1",
        "ITEM bolt 3 1 5 1", "ITEM nut 1 0 3 1", "PICKER P1 0 1",
    ]


def test_a_capped_line_is_short_only_when_the_stock_is():
    # Cap 2: aaa takes 2 of its 4 bolts. With 5 bolts it can still take 3 >= 2, so it is not short and bbb takes 1.
    # With 3 bolts it can take 1 < 2: BLOCK, and bbb takes nothing.
    spec = spec_of(pickers=1, features={"caps": {"cap": 2, "per": "ORDER", "scope": "STEP"},
                                        "noskip": {"who": "ALL"}})
    workload = """
        RECEIVE at=0 item=bolt qty={qty}
        ORDER at=0 name=aaa prio=1 lines=bolt:4
        ORDER at=0 name=bbb prio=1 lines=bolt:1
        END at=1
    """
    assert run(spec, workload.format(qty=5)) == [
        "0 RECEIVE L1 bolt 5", "0 PLACED aaa 4", "0 PLACED bbb 1", "0 ALLOC T1 aaa bolt 2 L1",
        "0 ALLOC T2 bbb bolt 1 L1", "0 PICK P1 T1",
        "END 1", "ORDER aaa OPEN 0 4 - 1 1", "ORDER bbb OPEN 0 1 - 0 0", "ITEM bolt 5 3 2 0", "PICKER P1 0 1",
    ]
    assert run(spec, workload.format(qty=3)) == [
        "0 RECEIVE L1 bolt 3", "0 PLACED aaa 4", "0 PLACED bbb 1", "0 ALLOC T1 aaa bolt 2 L1", "0 BLOCK bolt aaa",
        "0 PICK P1 T1",
        "END 1", "ORDER aaa OPEN 0 4 - 1 1", "ORDER bbb OPEN 0 1 - 1 0", "ITEM bolt 3 2 3 1", "PICKER P1 0 1",
    ]


def test_noskip_smoke_and_witnesses():
    smoke(["noskip", "cancel", "expiry", "breaks", "caps", "reserve", "topup"], n_specs=12, n_workloads=10)
    found = witnessed_changes("noskip")
    assert found.get("add", 0) >= 8, found
    assert all(v >= 3 for v in found.values()), found
