"""Prorata on hand-derived workloads."""

import pytest

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes


def prorata(rest="NUMBER", tiers="ALL", **more):
    return {"prorata": {"rest": rest, "tiers": tiers}, **more}


THREE = """
    RECEIVE at=0 item=bolt qty=6
    ORDER at=0 name=aaa prio=1 lines=bolt:2
    ORDER at=0 name=bbb prio=2 lines=bolt:5
    ORDER at=0 name=ccc prio=3 lines=bolt:3
    END at=3
"""


@pytest.mark.parametrize("rest, shares", [("NUMBER", (2, 3, 1)), ("NEED", (1, 4, 1)), ("REMAINDER", (1, 3, 2))])
def test_shares_and_the_units_left(rest, shares):
    # Pool 6 (L1), demand 2 + 5 + 3 = 10: SHARE bolt 6 10. First shares ⌊6×2/10⌋ = 1, ⌊6×5/10⌋ = 3, ⌊6×3/10⌋ = 1,
    # 1 unit left: NUMBER gives it to aaa (the smallest number), NEED to bbb (largest need), REMAINDER to ccc (cut
    # parts 12 − 10 = 2, 30 − 30 = 0, 18 − 10 = 8). The orders take their shares in number order.
    out = run(spec_of(pickers=1, policy="PRORATA", features=prorata(rest)), THREE)
    a, b, c = shares
    assert out[4:8] == ["0 SHARE bolt 6 10", f"0 ALLOC T1 aaa bolt {a} L1", f"0 ALLOC T2 bbb bolt {b} L1",
                        f"0 ALLOC T3 ccc bolt {c} L1"]


def test_partial_run_and_report():
    # NUMBER shares 2, 3, 1 at tick 0. At 1, L1 has 4 on hand and 4 reserved: the pool of bolt is 0 for the claims
    # of bbb and ccc, so their shares are 0 and no SHARE is written. aaa ships at 1 (COMPLETE). The ITEM line ends
    # with the 1 SHARE event of bolt.
    out = run(spec_of(pickers=1, policy="PRORATA", features=prorata()), THREE)
    assert out == [
        "0 RECEIVE L1 bolt 6", "0 PLACED aaa 2", "0 PLACED bbb 5", "0 PLACED ccc 3", "0 SHARE bolt 6 10",
        "0 ALLOC T1 aaa bolt 2 L1", "0 ALLOC T2 bbb bolt 3 L1", "0 ALLOC T3 ccc bolt 1 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 PICK P1 T2", "1 SHIP aaa 2 0",
        "2 PICKED P1 T2", "2 PICK P1 T3",
        "END 3", "ORDER aaa SHIPPED 2 2 1 0", "ORDER bbb OPEN 0 5 - 3", "ORDER ccc OPEN 0 3 - 3",
        "ITEM bolt 1 1 4 1", "PICKER P1 2 3",
    ]


def test_tiers_by_priority():
    # Tier 1: aaa needs 2 of the pool of 6, gets 2, 4 left. Tier 2: bbb needs 5 > 4: 4 shared among bbb alone,
    # ⌊4×5/5⌋ = 4. Tier 3: nothing left, ccc gets 0.
    out = run(spec_of(pickers=1, policy="PRORATA", features=prorata(tiers="PRIORITY")), THREE)
    assert out[4:8] == ["0 SHARE bolt 6 10", "0 ALLOC T1 aaa bolt 2 L1", "0 ALLOC T2 bbb bolt 4 L1", "0 PICK P1 T1"]


def test_line_fill_takes_only_whole_shares():
    # LINE. Tick 0: shares 2, 3, 1: only aaa's share is its whole need. Tick 1: pool 4 (L1 after T1), demand 8:
    # SHARE bolt 4 8, shares ⌊20/8⌋ = 2 + 1 left (bbb) = 3 and ⌊12/8⌋ = 1, both short of their needs: nothing.
    # Tick 2: L2 arrives, pool 8 = demand, no SHARE: bbb takes 5 (4 from L1, 1 from L2), ccc 3 from L2.
    out = run(spec_of(pickers=1, policy="PRORATA", fill="LINE", features=prorata()), """
        RECEIVE at=0 item=bolt qty=6
        ORDER at=0 name=aaa prio=1 lines=bolt:2
        ORDER at=0 name=bbb prio=2 lines=bolt:5
        ORDER at=0 name=ccc prio=3 lines=bolt:3
        RECEIVE at=2 item=bolt qty=4
        END at=4
    """)
    assert out == [
        "0 RECEIVE L1 bolt 6", "0 PLACED aaa 2", "0 PLACED bbb 5", "0 PLACED ccc 3", "0 SHARE bolt 6 10",
        "0 ALLOC T1 aaa bolt 2 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 SHARE bolt 4 8", "1 SHIP aaa 2 0",
        "2 RECEIVE L2 bolt 4", "2 ALLOC T2 bbb bolt 4 L1", "2 ALLOC T3 bbb bolt 1 L2", "2 ALLOC T4 ccc bolt 3 L2",
        "2 PICK P1 T2",
        "3 PICKED P1 T2", "3 PICK P1 T3",
        "END 4", "ORDER aaa SHIPPED 2 2 1 0", "ORDER bbb OPEN 0 5 - 2", "ORDER ccc OPEN 0 3 - 2",
        "ITEM bolt 4 4 0 2", "PICKER P1 2 3",
    ]


def test_order_fill_needs_every_share_whole():
    # ORDER, rest NEED. Tick 0: bolt pool 3, demand 5: SHARE bolt 3 5, first shares 1 and 1, the unit left goes to
    # bbb (need 3): aaa 1 < 2, so aaa takes nothing, not even its nut (whose pool suffices); bbb 2 < 3, nothing.
    # Tick 1: L3 makes the pool 5 = demand: every share is the need; aaa takes nut then bolt, bbb its 3 bolts.
    out = run(spec_of(pickers=1, policy="PRORATA", fill="ORDER", features=prorata("NEED")), """
        RECEIVE at=0 item=bolt qty=3
        RECEIVE at=0 item=nut qty=5
        ORDER at=0 name=aaa prio=1 lines=nut:2,bolt:2
        ORDER at=0 name=bbb prio=1 lines=bolt:3
        RECEIVE at=1 item=bolt qty=2
        END at=3
    """)
    assert out == [
        "0 RECEIVE L1 bolt 3", "0 RECEIVE L2 nut 5", "0 PLACED aaa 4", "0 PLACED bbb 3", "0 SHARE bolt 3 5",
        "1 RECEIVE L3 bolt 2", "1 ALLOC T1 aaa nut 2 L2", "1 ALLOC T2 aaa bolt 2 L1", "1 ALLOC T3 bbb bolt 1 L1",
        "1 ALLOC T4 bbb bolt 2 L3", "1 PICK P1 T1",
        "2 PICKED P1 T1", "2 PICK P1 T2",
        "END 3", "ORDER aaa OPEN 0 4 - 1", "ORDER bbb OPEN 0 3 - 1", "ITEM bolt 5 5 0 1", "ITEM nut 3 0 0 0",
        "PICKER P1 1 2",
    ]


def test_caps_cut_the_shares():
    # Cap 2 per order and step. Tick 0: bolt shares 2 and 2 (pool 4, demand 8), nut share 3. aaa: bolt target
    # min(2, 2) = 2, not capped (its share is 2 too); nut target min(3, 0) = 0 < 3: capped. bbb: 2. Tick 1: bolt
    # pool 0 (L1's 2 units on hand are reserved by T2), shares 0; aaa's nut target min(3, 2) = 2 < 3: capped again.
    out = run(spec_of(pickers=1, policy="PRORATA",
                      features=prorata(caps={"cap": 2, "per": "ORDER", "scope": "STEP"})), """
        RECEIVE at=0 item=bolt qty=4
        RECEIVE at=0 item=nut qty=9
        ORDER at=0 name=aaa prio=1 lines=bolt:4,nut:3
        ORDER at=0 name=bbb prio=1 lines=bolt:4
        END at=2
    """)
    assert out == [
        "0 RECEIVE L1 bolt 4", "0 RECEIVE L2 nut 9", "0 PLACED aaa 7", "0 PLACED bbb 4", "0 SHARE bolt 4 8",
        "0 ALLOC T1 aaa bolt 2 L1", "0 ALLOC T2 bbb bolt 2 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 ALLOC T3 aaa nut 2 L2", "1 PICK P1 T2",
        "END 2", "ORDER aaa OPEN 0 7 - 2 2", "ORDER bbb OPEN 0 4 - 2 0", "ITEM bolt 2 2 4 1", "ITEM nut 9 2 1 0",
        "PICKER P1 1 2",
    ]


def test_noskip_blocks_later_shares():
    # Shares ⌊5×4/10⌋ = 2, 2 and ⌊5×2/10⌋ = 1. aaa takes 2 and can still take 3 ≥ its need 2: not short. bbb takes 2
    # and can take 1 < 2: it blocks bolt, so ccc takes nothing of its share. ITEM: blocks 1, then shared 1.
    out = run(spec_of(pickers=1, policy="PRORATA", features=prorata(noskip={"who": "ALL"})), """
        RECEIVE at=0 item=bolt qty=5
        ORDER at=0 name=aaa prio=1 lines=bolt:4
        ORDER at=0 name=bbb prio=1 lines=bolt:4
        ORDER at=0 name=ccc prio=1 lines=bolt:2
        END at=1
    """)
    assert out == [
        "0 RECEIVE L1 bolt 5", "0 PLACED aaa 4", "0 PLACED bbb 4", "0 PLACED ccc 2", "0 SHARE bolt 5 10",
        "0 ALLOC T1 aaa bolt 2 L1", "0 ALLOC T2 bbb bolt 2 L1", "0 BLOCK bolt bbb", "0 PICK P1 T1",
        "END 1", "ORDER aaa OPEN 0 4 - 1", "ORDER bbb OPEN 0 4 - 1", "ORDER ccc OPEN 0 2 - 1", "ITEM bolt 5 4 6 1 1",
        "PICKER P1 0 1",
    ]


def test_pool_counts_substitute_lots():
    # nut is a substitute for bolt: the pool of bolt is L1 (2) + L2 (4) = 6 = its demand, so bolt is not short and
    # aaa and bbb get their needs; they take them from L1 then L2. nut's pool is 4 ≥ 2, but ccc, last, finds L2 empty.
    spec = spec_of(pickers=1, policy="PRORATA", features=prorata(subs={"order": "AFTER", "way": "ONE"}))
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=2
        RECEIVE at=0 item=nut qty=4
        SUB at=0 item=bolt with=nut
        ORDER at=0 name=aaa prio=1 lines=bolt:3
        ORDER at=0 name=bbb prio=1 lines=bolt:3
        ORDER at=0 name=ccc prio=1 lines=nut:2
        END at=1
    """)
    assert out == [
        "0 RECEIVE L1 bolt 2", "0 RECEIVE L2 nut 4", "0 SUB bolt nut", "0 PLACED aaa 3", "0 PLACED bbb 3",
        "0 PLACED ccc 2", "0 ALLOC T1 aaa bolt 2 L1", "0 ALLOC T2 aaa nut 1 L2", "0 ALLOC T3 bbb nut 3 L2",
        "0 PICK P1 T1",
        "END 1", "ORDER aaa OPEN 0 3 - 0", "ORDER bbb OPEN 0 3 - 0", "ORDER ccc OPEN 0 2 - 1", "ITEM bolt 2 2 0 0 0",
        "ITEM nut 4 4 2 0 0", "PICKER P1 0 1",
    ]


def test_safety_stock_in_the_pool():
    # Keep 2 from priority 3. L1 offers bbb (priority 1) 6 units and aaa 4: the pool is the most, 6, demand 8:
    # shares 3 and 3. bbb takes 3; then L1 offers aaa 3 − 2 = 1, less than its share.
    spec = spec_of(pickers=1, policy="PRORATA",
                   features=prorata(safety={"keep": 2, "protect": "P3", "split": "LAST"}))
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=6
        ORDER at=0 name=bbb prio=1 lines=bolt:4
        ORDER at=0 name=aaa prio=3 lines=bolt:4
        END at=1
    """)
    assert out == [
        "0 RECEIVE L1 bolt 6", "0 PLACED bbb 4", "0 PLACED aaa 4", "0 SHARE bolt 6 8", "0 ALLOC T1 bbb bolt 3 L1",
        "0 ALLOC T2 aaa bolt 1 L1", "0 PICK P1 T1",
        "END 1", "ORDER bbb OPEN 0 4 - 1", "ORDER aaa OPEN 0 4 - 1", "ITEM bolt 6 4 4 1", "PICKER P1 0 1",
    ]


def test_smoke():
    smoke(["prorata"], n_specs=10, n_workloads=10)
    smoke(["prorata", "caps", "noskip", "reserve", "safety", "nomix", "subs", "rush", "topup", "lineorder", "waves",
           "holds", "credit", "kits", "amend"], n_specs=10, n_workloads=10, seed=3)


def test_witnessed_changes():
    found = witnessed_changes("prorata")
    assert found.get("add", 0) >= 8, found
    assert all(v >= 3 for v in found.values()), found
