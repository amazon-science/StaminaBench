"""Fair on hand-derived workloads."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes


def fair(count="START", alone="OWN"):
    return {"credit": {"mode": "WAIT", "limit": 14}, "fair": {"count": count, "alone": alone}}


TWO_TICKS = """
    RECEIVE at=0 item=bolt qty=3
    ORDER at=0 name=aaa prio=1 lines=bolt:2 cust=x
    ORDER at=0 name=bbb prio=1 lines=bolt:2 cust=y
    RECEIVE at=1 item=bolt qty=2
    ORDER at=1 name=ccc prio=1 lines=bolt:2 cust=x
    ORDER at=1 name=ddd prio=1 lines=bolt:2
    END at=3
"""


def test_counts_at_the_start_own():
    # Tick 0: x and y count 0, ties by number: aaa takes 2, bbb 1. Tick 1: counts x 2, y 1, ddd (its own customer)
    # 0: ddd takes L2's 2 units, bbb and ccc find nothing (L1's last unit is reserved by T2). FAIR x 2, y 1.
    out = run(spec_of(pickers=1, policy="FAIR", features=fair()), TWO_TICKS)
    assert out == [
        "0 RECEIVE L1 bolt 3", "0 PLACED aaa 2", "0 PLACED bbb 2", "0 ALLOC T1 aaa bolt 2 L1",
        "0 ALLOC T2 bbb bolt 1 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 RECEIVE L2 bolt 2", "1 PLACED ccc 2", "1 PLACED ddd 2", "1 ALLOC T3 ddd bolt 2 L2",
        "1 PICK P1 T2", "1 SHIP aaa 2 0",
        "2 PICKED P1 T2", "2 PICK P1 T3",
        "END 3", "ORDER aaa SHIPPED 2 2 1 0", "ORDER bbb OPEN 0 2 - 3", "ORDER ccc OPEN 0 2 - 2",
        "ORDER ddd OPEN 0 2 - 0", "ITEM bolt 2 2 3", "PICKER P1 2 3", "CUSTOMER x 2 0 2 2", "CUSTOMER y 1 0 0 2",
        "FAIR x 2", "FAIR y 1",
    ]


def test_orders_without_customer_last():
    # LAST: at tick 1 bbb (y, 1) and ccc (x, 2) come before ddd, which has no customer: bbb takes 1 and ccc 1 of L2.
    out = run(spec_of(pickers=1, policy="FAIR", features=fair(alone="LAST")), TWO_TICKS)
    assert out[10:12] == ["1 ALLOC T3 bbb bolt 1 L2", "1 ALLOC T4 ccc bolt 1 L2"]
    assert out[-7:] == ["ORDER ddd OPEN 0 2 - 2", "ITEM bolt 2 2 3", "PICKER P1 2 3", "CUSTOMER x 2 0 2 2",
                        "CUSTOMER y 1 0 0 2", "FAIR x 3", "FAIR y 2"]


def test_need_mode_ranks_one_at_a_time():
    # All counts 0. START: by number, aaa, bbb (both x), ccc (y): aaa and bbb take the 4 units. NEED: aaa first, x's
    # count becomes 0 + 2 = 2 > y's 0, so ccc comes next, then bbb.
    workload = """
        RECEIVE at=0 item=bolt qty=4
        ORDER at=0 name=aaa prio=1 lines=bolt:2 cust=x
        ORDER at=0 name=bbb prio=1 lines=bolt:2 cust=x
        ORDER at=0 name=ccc prio=1 lines=bolt:2 cust=y
        END at=1
    """
    start = run(spec_of(pickers=1, policy="FAIR", features=fair()), workload)
    need = run(spec_of(pickers=1, policy="FAIR", features=fair(count="NEED")), workload)
    assert start[4:6] == ["0 ALLOC T1 aaa bolt 2 L1", "0 ALLOC T2 bbb bolt 2 L1"]
    assert start[-2:] == ["FAIR x 4", "FAIR y 0"]
    assert need[4:6] == ["0 ALLOC T1 aaa bolt 2 L1", "0 ALLOC T2 ccc bolt 2 L1"]
    assert need[-2:] == ["FAIR x 2", "FAIR y 2"]


def test_smoke():
    smoke(["fair"], n_specs=10, n_workloads=10)
    smoke(["fair", "rush", "topup", "holds", "waves", "cancel", "splitpick", "caps"], n_specs=10, n_workloads=10,
          seed=3)


def test_witnessed_changes():
    found = witnessed_changes("fair")
    assert found.get("add", 0) >= 8, found
    assert all(v >= 2 for v in found.values()), found
