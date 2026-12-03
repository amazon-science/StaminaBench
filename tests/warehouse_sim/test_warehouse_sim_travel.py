"""Aisles on hand-derived workloads: travel ticks between aisles and the nearest task first."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes

# 3 aisles: L1 (bolt) in aisle 1, L2 (nut) in aisle 2, L3 (gear) in aisle 3. The order's lines make T1 (gear, L3),
# T2 (bolt, L1) and T3 (nut, L2).
WORKLOAD = """
    RECEIVE at=0 item=bolt qty=1
    RECEIVE at=0 item=nut qty=1
    RECEIVE at=0 item=gear qty=1
    ORDER at=0 name=aaa prio=1 lines=gear:1,bolt:1,nut:1
    END at=12
"""
HEAD = ["0 RECEIVE L1 bolt 1", "0 RECEIVE L2 nut 1", "0 RECEIVE L3 gear 1", "0 PLACED aaa 3",
        "0 ALLOC T1 aaa gear 1 L3", "0 ALLOC T2 aaa bolt 1 L1", "0 ALLOC T3 aaa nut 1 L2"]
TAIL = ["ITEM bolt 0 0 0", "ITEM gear 0 0 0", "ITEM nut 0 0 0"]


def test_distance_in_task_order():
    # From aisle 1, T1 is 2 aisles away: 1 + 2 = 3 ticks (finished at 3). From aisle 3, T2 is 2 away: 3 ticks (6).
    # From aisle 1, T3 is 1 away: 2 ticks (8). Travel 2 + 2 + 1 = 5, busy in the tally steps 0 to 7.
    spec = spec_of(pickers=1, features={"travel": {"aisles": 3, "cost": "DISTANCE", "prefer": "ORDER"}})
    assert run(spec, WORKLOAD) == HEAD + [
        "0 PICK P1 T1", "3 PICKED P1 T1", "3 PICK P1 T2", "6 PICKED P1 T2", "6 PICK P1 T3", "8 PICKED P1 T3",
        "8 SHIP aaa 3 0", "END 12", "ORDER aaa SHIPPED 3 3 8 0"] + TAIL + ["PICKER P1 3 8 5"]


def test_nearest_task_first():
    # From aisle 1: T2 (distance 0) first, 1 tick. Then from aisle 1, T3 (distance 1) before T1 (distance 2): 2
    # ticks. Then from aisle 2, T1 is 1 away: 2 ticks. Travel 0 + 1 + 1 = 2.
    spec = spec_of(pickers=1, features={"travel": {"aisles": 3, "cost": "DISTANCE", "prefer": "NEAREST"}})
    assert run(spec, WORKLOAD) == HEAD + [
        "0 PICK P1 T2", "1 PICKED P1 T2", "1 PICK P1 T3", "3 PICKED P1 T3", "3 PICK P1 T1", "5 PICKED P1 T1",
        "5 SHIP aaa 3 0", "END 12", "ORDER aaa SHIPPED 3 3 5 0"] + TAIL + ["PICKER P1 3 5 2"]


def test_one_tick_when_the_aisle_changes():
    # CHANGE: each of the three tasks is in another aisle than the picker, so each takes 1 + 1 = 2 ticks.
    spec = spec_of(pickers=1, features={"travel": {"aisles": 3, "cost": "CHANGE", "prefer": "ORDER"}})
    assert run(spec, WORKLOAD) == HEAD + [
        "0 PICK P1 T1", "2 PICKED P1 T1", "2 PICK P1 T2", "4 PICKED P1 T2", "4 PICK P1 T3", "6 PICKED P1 T3",
        "6 SHIP aaa 3 0", "END 12", "ORDER aaa SHIPPED 3 3 6 0"] + TAIL + ["PICKER P1 3 6 3"]


def test_a_preempted_picker_travels_from_the_stopped_task():
    # T1 (L3, aisle 3) takes 1 + 2 = 3 ticks from aisle 1. At 1, top's T2 (L1, aisle 1) preempts P1, which is in
    # aisle 3: 1 + 2 = 3 ticks, finished at 4. Then T1 again from aisle 1: 3 ticks, finished at 7. Travel 6.
    spec = spec_of(pickers=1, features={"preempt": {"victims": "LOW", "choose": "MOST"},
                                        "travel": {"aisles": 3, "cost": "DISTANCE", "prefer": "ORDER"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=1
        RECEIVE at=0 item=nut qty=1
        RECEIVE at=0 item=gear qty=2
        ORDER at=0 name=low prio=3 lines=gear:1
        ORDER at=1 name=top prio=1 lines=bolt:1
        END at=10
    """)
    assert out == [
        "0 RECEIVE L1 bolt 1", "0 RECEIVE L2 nut 1", "0 RECEIVE L3 gear 2", "0 PLACED low 1",
        "0 ALLOC T1 low gear 1 L3", "0 PICK P1 T1",
        "1 PLACED top 1", "1 ALLOC T2 top bolt 1 L1", "1 PREEMPT P1 T2 T1", "1 PICK P1 T2",
        "4 PICKED P1 T2", "4 PICK P1 T1", "4 SHIP top 1 0",
        "7 PICKED P1 T1", "7 SHIP low 1 0",
        "END 10", "ORDER low SHIPPED 1 1 7 0", "ORDER top SHIPPED 1 1 4 0", "ITEM bolt 0 0 0", "ITEM gear 1 0 0",
        "ITEM nut 1 0 0", "PICKER P1 2 7 1 6",
    ]


def test_travel_smoke_and_witnesses():
    smoke(["travel"])
    smoke(["travel", "cancel", "breaks", "preempt", "pickorder", "splitpick", "idlework"], n_specs=10)
    found = witnessed_changes("travel", n_specs=6)
    assert found.get("add", 0) >= 5, found
    assert sum(found.values()) - found["add"] >= 14, found
