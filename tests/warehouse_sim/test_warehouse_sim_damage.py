"""Damage: DAMAGE commands lose units of a lot, on hand-derived workloads."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    RECEIVE at=0 item=gear qty=6
    ORDER at=0 name=aaa prio=1 lines=gear:2
    ORDER at=0 name=bbb prio=3 lines=gear:2
    ORDER at=0 name=ccc prio=2 lines=gear:1
    DAMAGE at=1 lot=1 qty=3
    DAMAGE at=1 lot=4 qty=1
    DAMAGE at=4 lot=1 qty=1
    END at=12
"""


def damage_spec(short, drop):
    return spec_of(pickers=1, pick_ticks=3, features={"damage": {"short": short, "drop": drop}})


def test_damage_drops_the_newest_waiting_tasks():
    # At 1, L1 has 6 on hand, 5 reserved (T1 being picked, T2, T3 waiting): 1 free < 3. T3 (largest number) is
    # dropped: 2 free; then T2: 4 free; 3 are lost, 1 stays free. L4 does not exist. bbb takes the free unit at 1.
    # At 4, L1 has 1 on hand, reserved by T4 being picked: no free unit, no waiting task: DAMAGE_FAILED.
    out = run(damage_spec("DROP", "NEWEST"), WORKLOAD)
    assert out == [
        "0 RECEIVE L1 gear 6", "0 PLACED aaa 2", "0 PLACED bbb 2", "0 PLACED ccc 1",
        "0 ALLOC T1 aaa gear 2 L1", "0 ALLOC T2 bbb gear 2 L1", "0 ALLOC T3 ccc gear 1 L1", "0 PICK P1 T1",
        "1 DAMAGED L1 3", "1 DAMAGE_FAILED L4", "1 ALLOC T4 bbb gear 1 L1",
        "3 PICKED P1 T1", "3 PICK P1 T4", "3 SHIP aaa 2 0",
        "4 DAMAGE_FAILED L1",
        "6 PICKED P1 T4",
        "END 12", "ORDER aaa SHIPPED 2 2 3 0", "ORDER bbb OPEN 0 2 - 11", "ORDER ccc OPEN 0 1 - 11",
        "ITEM gear 0 0 2 3", "PICKER P1 2 6",
    ]


def test_damage_drops_the_tasks_of_the_least_urgent_orders_first():
    # LOW: T2 (bbb, priority 3) is dropped first, which makes 3 free units: the 3 are lost and T3 (ccc) stays. bbb
    # finds no free unit. At 4, L1 has 1 on hand reserved by T3 being picked: DAMAGE_FAILED.
    out = run(damage_spec("DROP", "LOW"), WORKLOAD)
    assert out == [
        "0 RECEIVE L1 gear 6", "0 PLACED aaa 2", "0 PLACED bbb 2", "0 PLACED ccc 1",
        "0 ALLOC T1 aaa gear 2 L1", "0 ALLOC T2 bbb gear 2 L1", "0 ALLOC T3 ccc gear 1 L1", "0 PICK P1 T1",
        "1 DAMAGED L1 3", "1 DAMAGE_FAILED L4",
        "3 PICKED P1 T1", "3 PICK P1 T3", "3 SHIP aaa 2 0",
        "4 DAMAGE_FAILED L1",
        "6 PICKED P1 T3", "6 SHIP ccc 1 0",
        "END 12", "ORDER aaa SHIPPED 2 2 3 0", "ORDER bbb OPEN 0 2 - 11", "ORDER ccc SHIPPED 1 1 6 0",
        "ITEM gear 0 0 2 3", "PICKER P1 2 6",
    ]


def test_damage_is_cut_to_the_free_units():
    # CUT: only the 1 free unit of L1 is lost at 1 and every task stays. At 4, L1 has 3 on hand, all reserved (T2
    # being picked, T3 waiting): DAMAGE_FAILED.
    out = run(damage_spec("CUT", "NEWEST"), WORKLOAD)
    assert out == [
        "0 RECEIVE L1 gear 6", "0 PLACED aaa 2", "0 PLACED bbb 2", "0 PLACED ccc 1",
        "0 ALLOC T1 aaa gear 2 L1", "0 ALLOC T2 bbb gear 2 L1", "0 ALLOC T3 ccc gear 1 L1", "0 PICK P1 T1",
        "1 DAMAGED L1 1", "1 DAMAGE_FAILED L4",
        "3 PICKED P1 T1", "3 PICK P1 T2", "3 SHIP aaa 2 0",
        "4 DAMAGE_FAILED L1",
        "6 PICKED P1 T2", "6 PICK P1 T3", "6 SHIP bbb 2 0",
        "9 PICKED P1 T3", "9 SHIP ccc 1 0",
        "END 12", "ORDER aaa SHIPPED 2 2 3 0", "ORDER bbb SHIPPED 2 2 6 0", "ORDER ccc SHIPPED 1 1 9 0",
        "ITEM gear 0 0 0 1", "PICKER P1 3 9",
    ]


def test_damage_on_an_expired_lot_and_a_lot_in_quarantine():
    # L1 expires at 1 with KEEP: T1 is being picked and its 2 units stay reserved, 1 free unit is scrapped. At 2 the
    # damage of L1 finds no free unit and no waiting task. L2 is in quarantine until 3 and loses 2 of its 3 units at
    # 2; it passes at 3 with 1 unit, which bbb takes.
    spec = spec_of(pickers=1, pick_ticks=2, features={"expiry": {"waiting": "KEEP"},
                                                      "quarantine": {"which": "KEYED", "ticks": 2},
                                                      "damage": {"short": "DROP", "drop": "NEWEST"}})
    out = run(spec, """
        RECEIVE at=0 item=gear qty=3 exp=1
        ORDER at=0 name=aaa prio=1 lines=gear:2
        RECEIVE at=1 item=gear qty=3 qc=pass
        DAMAGE at=2 lot=1 qty=1
        DAMAGE at=2 lot=2 qty=2
        ORDER at=2 name=bbb prio=2 lines=gear:2
        END at=6
    """)
    assert out == [
        "0 RECEIVE L1 gear 3", "0 PLACED aaa 2", "0 ALLOC T1 aaa gear 2 L1", "0 PICK P1 T1",
        "1 EXPIRE L1 1", "1 RECEIVE L2 gear 3",
        "2 PICKED P1 T1", "2 DAMAGE_FAILED L1", "2 DAMAGED L2 2", "2 PLACED bbb 2", "2 SHIP aaa 2 0",
        "3 CLEARED L2", "3 ALLOC T2 bbb gear 1 L2", "3 PICK P1 T2",
        "5 PICKED P1 T2",
        "END 6", "ORDER aaa SHIPPED 2 2 2 0", "ORDER bbb OPEN 0 2 - 4",
        "ITEM gear 0 0 1 1 2", "PICKER P1 2 4", "QUARANTINE 1 0 0",
    ]


def test_damage_smoke_and_witnesses():
    smoke(["damage", "cancel", "expiry", "quarantine", "reorder"], n_specs=10, n_workloads=10)
    found = witnessed_changes("damage")
    assert found.get("add", 0) >= 7, found
    short = (found.get("A DAMAGE command that finds too few free units is", 0)
             + found.get("A DAMAGE command that finds too few free units", 0))
    assert short >= 7, found
    assert found.get("A DAMAGE command", 0) >= 3, found
