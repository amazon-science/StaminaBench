"""Roundrobin on hand-derived workloads."""

import pytest

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes


def rounds(quantum=2, per="ORDER", order="SAME", **more):
    return {"roundrobin": {"quantum": quantum, "per": per, "order": order}, **more}


@pytest.mark.parametrize("order, fourth", [("SAME", "aaa"), ("SNAKE", "ccc")])
def test_rounds_same_and_snake(order, fourth):
    # Quantum 2 per order, 7 units. Round 1: aaa 2, bbb 1 (its need), ccc 2; 2 left. Round 2, SAME: aaa takes the
    # last 2, ccc nothing; SNAKE goes backwards: ccc takes 2, bbb (need 0) takes no turn, aaa nothing. Round 3 takes
    # nothing: 2 rounds took units. SAME leaves aaa and ccc needs of 1 and 2; SNAKE leaves aaa 3 and ccc none.
    out = run(spec_of(pickers=1, policy="ROUND", features=rounds(order=order)), """
        RECEIVE at=0 item=bolt qty=7
        ORDER at=0 name=aaa prio=1 lines=bolt:5
        ORDER at=0 name=bbb prio=1 lines=bolt:1
        ORDER at=0 name=ccc prio=1 lines=bolt:4
        END at=1
    """)
    waits = {"aaa": (1, 1), "ccc": (1, 0)}[fourth]
    assert out == [
        "0 RECEIVE L1 bolt 7", "0 PLACED aaa 5", "0 PLACED bbb 1", "0 PLACED ccc 4", "0 ALLOC T1 aaa bolt 2 L1",
        "0 ALLOC T2 bbb bolt 1 L1", "0 ALLOC T3 ccc bolt 2 L1", f"0 ALLOC T4 {fourth} bolt 2 L1", "0 PICK P1 T1",
        "END 1", f"ORDER aaa OPEN 0 5 - {waits[0]}", "ORDER bbb OPEN 0 1 - 0", f"ORDER ccc OPEN 0 4 - {waits[1]}",
        "ITEM bolt 7 7 3", "PICKER P1 0 1", "ROUNDS 2 2",
    ]


@pytest.mark.parametrize("per, allocs, n", [
    # Per line, quantum 2: round 1 aaa bolt 2 and nut 2, bbb bolt 2 (1 bolt left); round 2 aaa bolt 1, nut 1, bbb
    # finds no bolt; round 3: aaa needs nothing, bbb takes nothing.
    ("LINE", ["T1 aaa bolt 2 L1", "T2 aaa nut 2 L2", "T3 bbb bolt 2 L1", "T4 aaa bolt 1 L1", "T5 aaa nut 1 L2"], 2),
    # Per order: round 1 aaa bolt 2 uses the quantum, nut's target is 0; bbb bolt 2. Round 2 aaa bolt 1 and nut 1.
    # Round 3 aaa nut 2. Round 4: nothing.
    ("ORDER", ["T1 aaa bolt 2 L1", "T2 bbb bolt 2 L1", "T3 aaa bolt 1 L1", "T4 aaa nut 1 L2", "T5 aaa nut 2 L2"], 3),
])
def test_quantum_per_line_or_order(per, allocs, n):
    out = run(spec_of(pickers=1, policy="ROUND", features=rounds(per=per)), """
        RECEIVE at=0 item=bolt qty=5
        RECEIVE at=0 item=nut qty=5
        ORDER at=0 name=aaa prio=1 lines=bolt:3,nut:3
        ORDER at=0 name=bbb prio=1 lines=bolt:3
        END at=1
    """)
    assert out[4:9] == ["0 ALLOC " + a for a in allocs]
    assert out[-1] == f"ROUNDS {n} {n}"


def test_line_fill_on_targets():
    # Quantum 3 per order, LINE. Round 1: bolt target 2, it can take 2; nut target min(4, 1) = 1, it can take 1.
    # Round 2: nut target 3 but only 1 unit is free: nothing, and the round is the last.
    out = run(spec_of(pickers=1, policy="ROUND", fill="LINE", features=rounds(quantum=3)), """
        RECEIVE at=0 item=bolt qty=2
        RECEIVE at=0 item=nut qty=2
        ORDER at=0 name=aaa prio=1 lines=bolt:2,nut:4
        END at=1
    """)
    assert out == [
        "0 RECEIVE L1 bolt 2", "0 RECEIVE L2 nut 2", "0 PLACED aaa 6", "0 ALLOC T1 aaa bolt 2 L1",
        "0 ALLOC T2 aaa nut 1 L2", "0 PICK P1 T1",
        "END 1", "ORDER aaa OPEN 0 6 - 1", "ITEM bolt 2 2 0", "ITEM nut 2 1 3", "PICKER P1 0 1", "ROUNDS 1 1",
    ]


def test_order_fill_targets_one_after_another():
    # Quantum 2 per order, ORDER. Round 1: aaa's targets bolt 2, nut min(1, 2 − 2) = 0; bolt can take 2 and the nut
    # target of 0 keeps nothing back: aaa takes 2 bolts. bbb nut 2. Round 2: aaa nut 1. Round 3: no turn at all.
    out = run(spec_of(pickers=1, policy="ROUND", fill="ORDER", features=rounds()), """
        RECEIVE at=0 item=bolt qty=2
        RECEIVE at=0 item=nut qty=3
        ORDER at=0 name=aaa prio=1 lines=bolt:2,nut:1
        ORDER at=0 name=bbb prio=1 lines=nut:2
        END at=1
    """)
    assert out == [
        "0 RECEIVE L1 bolt 2", "0 RECEIVE L2 nut 3", "0 PLACED aaa 3", "0 PLACED bbb 2", "0 ALLOC T1 aaa bolt 2 L1",
        "0 ALLOC T2 bbb nut 2 L2", "0 ALLOC T3 aaa nut 1 L2", "0 PICK P1 T1",
        "END 1", "ORDER aaa OPEN 0 3 - 0", "ORDER bbb OPEN 0 2 - 0", "ITEM bolt 2 2 0", "ITEM nut 3 3 0",
        "PICKER P1 0 1", "ROUNDS 2 2",
    ]


def test_caps_over_the_turns_of_a_step():
    # Cap 3 per order and step, quantum 2. Tick 0: round 1 target min(5, 2, 3) = 2; round 2 min(3, 2, 1) = 1 < 2:
    # capped; round 3 target 0. Tick 1: a new step, the cap starts anew: round 1 takes the last 2. 3 rounds in all,
    # at most 2 in a step; capped in 1 step.
    spec = spec_of(pickers=1, policy="ROUND", features=rounds(caps={"cap": 3, "per": "ORDER", "scope": "STEP"}))
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=10
        ORDER at=0 name=aaa prio=1 lines=bolt:5
        END at=3
    """)
    assert out == [
        "0 RECEIVE L1 bolt 10", "0 PLACED aaa 5", "0 ALLOC T1 aaa bolt 2 L1", "0 ALLOC T2 aaa bolt 1 L1",
        "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 ALLOC T3 aaa bolt 2 L1", "1 PICK P1 T2",
        "2 PICKED P1 T2", "2 PICK P1 T3",
        "END 3", "ORDER aaa OPEN 0 5 - 1 1", "ITEM bolt 7 2 0", "PICKER P1 2 3", "ROUNDS 3 2",
    ]


def test_noskip_blocks_later_turns():
    # Quantum 2. Round 1: aaa takes 2 and can take 1 < 2: it blocks bolt; bbb, blocked, takes nothing. Round 2: aaa
    # is blocked too (ALL), so nothing: 1 round.
    out = run(spec_of(pickers=1, policy="ROUND", features=rounds(noskip={"who": "ALL"})), """
        RECEIVE at=0 item=bolt qty=3
        ORDER at=0 name=aaa prio=1 lines=bolt:4
        ORDER at=0 name=bbb prio=1 lines=bolt:2
        END at=1
    """)
    assert out == [
        "0 RECEIVE L1 bolt 3", "0 PLACED aaa 4", "0 PLACED bbb 2", "0 ALLOC T1 aaa bolt 2 L1", "0 BLOCK bolt aaa",
        "0 PICK P1 T1",
        "END 1", "ORDER aaa OPEN 0 4 - 1", "ORDER bbb OPEN 0 2 - 1", "ITEM bolt 3 2 4 1", "PICKER P1 0 1",
        "ROUNDS 1 1",
    ]


def test_smoke():
    smoke(["roundrobin"], n_specs=10, n_workloads=10)
    smoke(["roundrobin", "caps", "noskip", "reserve", "safety", "nomix", "subs", "rush", "topup", "lineorder",
           "waves", "holds", "credit", "kits"], n_specs=10, n_workloads=10, seed=3)


def test_witnessed_changes():
    found = witnessed_changes("roundrobin")
    assert found.get("add", 0) >= 8, found
    assert all(v >= 3 for v in found.values()), found
