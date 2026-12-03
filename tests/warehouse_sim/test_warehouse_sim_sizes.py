"""Sizes on hand-derived workloads."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    RECEIVE at=0 item=bolt qty=9
    ORDER at=0 name=aaa prio=1 lines=bolt:5
    ORDER at=0 name=bbb prio=1 lines=bolt:2
    END at=8
"""
HEAD = ["0 RECEIVE L1 bolt 9", "0 PLACED aaa 5", "0 PLACED bbb 2", "0 ALLOC T1 aaa bolt 5 L1",
        "0 ALLOC T2 bbb bolt 2 L1", "0 PICK P1 T1"]


def test_step():
    # 5 units: 1 + (5 - 1) // 2 = 3 ticks, done at 3 (2 sized ticks); 2 units: 1 + 0 = 1 tick.
    out = run(spec_of(pickers=1, features={"sizes": {"mode": "STEP", "per": 2}}), WORKLOAD)
    assert out == HEAD + [
        "3 PICKED P1 T1", "3 PICK P1 T2", "3 SHIP aaa 5 0", "4 PICKED P1 T2", "4 SHIP bbb 2 0",
        "END 8", "ORDER aaa SHIPPED 5 5 3 0", "ORDER bbb SHIPPED 2 2 4 0", "ITEM bolt 2 0 0", "PICKER P1 2 4 2",
    ]


def test_double():
    # 5 units > 3: twice 2 = 4 ticks; 2 units: 2 ticks.
    out = run(spec_of(pickers=1, pick_ticks=2, features={"sizes": {"mode": "DOUBLE", "per": 3}}), WORKLOAD)
    assert out == HEAD + [
        "4 PICKED P1 T1", "4 PICK P1 T2", "4 SHIP aaa 5 0", "6 PICKED P1 T2", "6 SHIP bbb 2 0",
        "END 8", "ORDER aaa SHIPPED 5 5 4 0", "ORDER bbb SHIPPED 2 2 6 0", "ITEM bolt 2 0 0", "PICKER P1 2 6 2",
    ]


def test_sizes_of_a_batch():
    # The batch T1 + T2 has 7 units: 1 + 6 // 2 = 4 ticks (3 sized), plus 1 for T2: done at 5.
    spec = spec_of(pickers=1, features={"batching": {"by": "LOT", "max": 8, "extra": "TICK"},
                                        "sizes": {"mode": "STEP", "per": 2}})
    out = run(spec, WORKLOAD)
    assert out == HEAD + [
        "0 PICK P1 T2", "5 PICKED P1 T1", "5 PICKED P1 T2", "5 SHIP aaa 5 0", "5 SHIP bbb 2 0",
        "END 8", "ORDER aaa SHIPPED 5 5 5 0", "ORDER bbb SHIPPED 2 2 5 0", "ITEM bolt 2 0 0", "PICKER P1 2 5 1 3",
    ]


def test_sizes_smoke_and_witnesses():
    smoke(["sizes", "batching", "fatigue"], n_specs=10, n_workloads=10)
    found = witnessed_changes("sizes")
    assert found.get("add", 0) >= 7, found
    assert found.get("A large task", 0) >= 6, found
