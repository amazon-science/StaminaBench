"""Nearfull on hand-derived workloads."""

import pytest

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes


def nearfull(basis="NEED", tie="NUMBER"):
    return {"nearfull": {"basis": basis, "tie": tie}}


NEAR = """
    RECEIVE at=0 item=gear qty=1
    ORDER at=0 name=aaa prio=1 lines=bolt:2
    ORDER at=0 name=bbb prio=1 lines=bolt:4,gear:1
    RECEIVE at=1 item=bolt qty=2
    END at=2
"""


def test_near_by_need():
    # Tick 0: missing parts ⌊2×1000/2⌋ = 1000 and ⌊5×1000/5⌋ = 1000, by number: aaa finds no bolt, bbb takes its
    # gear. Tick 1: bbb ⌊4×1000/5⌋ = 800 < aaa's 1000: bbb takes the 2 new bolts. Pick ticks 3: T1 is still picked.
    out = run(spec_of(pickers=1, pick_ticks=3, policy="NEAR", features=nearfull()), NEAR)
    assert out == [
        "0 RECEIVE L1 gear 1", "0 PLACED aaa 2", "0 PLACED bbb 5", "0 ALLOC T1 bbb gear 1 L1", "0 PICK P1 T1",
        "1 RECEIVE L2 bolt 2", "1 ALLOC T2 bbb bolt 2 L2",
        "END 2", "ORDER aaa OPEN 0 2 - 2", "ORDER bbb OPEN 0 5 - 2", "ITEM bolt 2 2 4", "ITEM gear 1 1 0",
        "PICKER P1 0 2",
    ]


def test_near_counts_allocated_units_with_pick():
    # PICK: at tick 1 bbb has 4 needed and 1 allocated unit (T1 is being picked): ⌊5×1000/5⌋ = 1000, a tie with
    # aaa, so aaa (number 1) takes the bolts.
    out = run(spec_of(pickers=1, pick_ticks=3, policy="NEAR", features=nearfull(basis="PICK")), NEAR)
    assert out[5:7] == ["1 RECEIVE L2 bolt 2", "1 ALLOC T2 aaa bolt 2 L2"]
    assert out[8:10] == ["ORDER aaa OPEN 0 2 - 1", "ORDER bbb OPEN 0 5 - 2"]


@pytest.mark.parametrize("tie, first, other", [("NUMBER", "bbb", "ccc"), ("PRIORITY", "ccc", "bbb")])
def test_fewest_short_lines(tie, first, other):
    # aaa's nut line is short (1 unit for a need of 2): 1 short line. bbb and ccc have none and a need of 3 each:
    # by number bbb first, by priority ccc (priority 1) first. The first takes the 3 bolts; aaa then takes its nut.
    out = run(spec_of(pickers=1, policy="FEWEST", features=nearfull(tie=tie)), """
        RECEIVE at=0 item=bolt qty=3
        RECEIVE at=0 item=nut qty=1
        ORDER at=0 name=aaa prio=2 lines=bolt:2,nut:2
        ORDER at=0 name=bbb prio=3 lines=bolt:3
        ORDER at=0 name=ccc prio=1 lines=bolt:3
        END at=1
    """)
    waits = {"bbb": 0, "ccc": 1} if first == "bbb" else {"bbb": 1, "ccc": 0}
    assert out == [
        "0 RECEIVE L1 bolt 3", "0 RECEIVE L2 nut 1", "0 PLACED aaa 4", "0 PLACED bbb 3", "0 PLACED ccc 3",
        f"0 ALLOC T1 {first} bolt 3 L1", "0 ALLOC T2 aaa nut 1 L2", "0 PICK P1 T1",
        "END 1", "ORDER aaa OPEN 0 4 - 1", f"ORDER bbb OPEN 0 3 - {waits['bbb']}",
        f"ORDER ccc OPEN 0 3 - {waits['ccc']}", "ITEM bolt 3 3 5", "ITEM nut 1 1 1", "PICKER P1 0 1",
    ]


def test_smoke():
    smoke(["nearfull"], n_specs=10, n_workloads=10)
    smoke(["nearfull", "caps", "noskip", "nomix", "safety", "subs", "rush", "topup"], n_specs=10, n_workloads=10,
          seed=3)


def test_witnessed_changes():
    found = witnessed_changes("nearfull")
    assert found.get("add", 0) >= 8, found
    assert all(v >= 3 for v in found.values()), found
