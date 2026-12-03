"""Quotas: at most `quota` units of an item per allocation step (HARD), or no more takes once it is used up (SOFT)."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    RECEIVE at=0 item=bolt qty=4
    RECEIVE at=0 item=bolt qty=4
    ORDER at=0 name=aaa prio=2 lines=bolt:2
    ORDER at=0 name=bbb prio=2 lines=bolt:4
    END at=5
"""


def quota_spec(mode, quota=3, exempt="NONE", fill="PARTIAL"):
    return spec_of(pickers=1, fill=fill, features={"quotas": {"quota": quota, "mode": mode, "exempt": exempt}})


def test_hard_quota_under_partial():
    # Quota 3. At 0 aaa takes 2 of L1 (quota left 3, then 1); bbb can take 1 in all: L1 offers min(2, 1) = 1, then
    # the quota left is 0 and L2 offers nothing. At 1 the quota is 3 again: bbb takes 1 from L1 (its free unit) and
    # 2 from L2. The quota was used up at 0 (2 + 1) and at 1 (3): quota field 2.
    out = run(quota_spec("HARD"), WORKLOAD)
    assert out == [
        "0 RECEIVE L1 bolt 4", "0 RECEIVE L2 bolt 4", "0 PLACED aaa 2", "0 PLACED bbb 4",
        "0 ALLOC T1 aaa bolt 2 L1", "0 ALLOC T2 bbb bolt 1 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 ALLOC T3 bbb bolt 1 L1", "1 ALLOC T4 bbb bolt 2 L2", "1 PICK P1 T2", "1 SHIP aaa 2 0",
        "2 PICKED P1 T2", "2 PICK P1 T3",
        "3 PICKED P1 T3", "3 PICK P1 T4",
        "4 PICKED P1 T4", "4 SHIP bbb 4 0",
        "END 5", "ORDER aaa SHIPPED 2 2 1 0", "ORDER bbb SHIPPED 4 4 4 1", "ITEM bolt 2 0 0 2", "PICKER P1 4 4",
    ]


def test_hard_quota_under_line_never_lets_a_large_line_take():
    # LINE: bbb needs 4 but can take at most the quota, 3 (1 at 0, after aaa), so it takes nothing in any step. The
    # quota is never used up (2 at 0, 0 later): quota field 0.
    out = run(quota_spec("HARD", fill="LINE"), WORKLOAD.replace("END at=5", "END at=4"))
    assert out == [
        "0 RECEIVE L1 bolt 4", "0 RECEIVE L2 bolt 4", "0 PLACED aaa 2", "0 PLACED bbb 4",
        "0 ALLOC T1 aaa bolt 2 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 SHIP aaa 2 0",
        "END 4", "ORDER aaa SHIPPED 2 2 1 0", "ORDER bbb OPEN 0 4 - 4", "ITEM bolt 6 0 4 0", "PICKER P1 1 1",
    ]


def test_soft_quota_closes_the_item_for_later_orders():
    # SOFT: aaa begins with 0 allocated and takes 2; bbb begins with 2 < 3 and takes its 4 (2 from L1, 2 from L2), so
    # 6 are allocated at 0; ccc begins with the quota used up and takes nothing. At 1 ccc takes 1 from L2.
    out = run(quota_spec("SOFT"), WORKLOAD.replace("    END at=5", "    ORDER at=0 name=ccc prio=2 lines=bolt:1\n"
                                                   "    END at=5"))
    assert out == [
        "0 RECEIVE L1 bolt 4", "0 RECEIVE L2 bolt 4", "0 PLACED aaa 2", "0 PLACED bbb 4", "0 PLACED ccc 1",
        "0 ALLOC T1 aaa bolt 2 L1", "0 ALLOC T2 bbb bolt 2 L1", "0 ALLOC T3 bbb bolt 2 L2", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 ALLOC T4 ccc bolt 1 L2", "1 PICK P1 T2", "1 SHIP aaa 2 0",
        "2 PICKED P1 T2", "2 PICK P1 T3",
        "3 PICKED P1 T3", "3 PICK P1 T4", "3 SHIP bbb 4 0",
        "4 PICKED P1 T4", "4 SHIP ccc 1 0",
        "END 5", "ORDER aaa SHIPPED 2 2 1 0", "ORDER bbb SHIPPED 4 4 3 0", "ORDER ccc SHIPPED 1 1 4 1",
        "ITEM bolt 1 0 0 1", "PICKER P1 4 4",
    ]


def test_urgent_orders_are_not_limited_but_count():
    # Quota 2, exempt URGENT: aaa (priority 1) takes its 3 units although the quota is 2; they count, so the quota
    # left for bbb is 0. At 1 bbb takes 1.
    out = run(quota_spec("HARD", quota=2, exempt="URGENT"), """
        RECEIVE at=0 item=bolt qty=5
        ORDER at=0 name=aaa prio=1 lines=bolt:3
        ORDER at=0 name=bbb prio=2 lines=bolt:1
        END at=4
    """)
    assert out == [
        "0 RECEIVE L1 bolt 5", "0 PLACED aaa 3", "0 PLACED bbb 1", "0 ALLOC T1 aaa bolt 3 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 ALLOC T2 bbb bolt 1 L1", "1 PICK P1 T2", "1 SHIP aaa 3 0",
        "2 PICKED P1 T2", "2 SHIP bbb 1 0",
        "END 4", "ORDER aaa SHIPPED 3 3 1 0", "ORDER bbb SHIPPED 1 1 2 1", "ITEM bolt 1 0 0 1", "PICKER P1 2 2",
    ]


def test_quotas_smoke_and_witnesses():
    smoke(["quotas", "caps", "reserve", "nomix", "noskip", "safety", "subs"])
    found = witnessed_changes("quotas")
    assert found.get("add", 0) >= 7, found
    assert found.get("A line", 0) + found.get("Once the quota of an item is used up, only the orders allocated after "
                                              "that take nothing of it, and a line may take units beyond the quota",
                                              0) >= 5, found
    assert found.get("The lines of orders of priority 1 are", 0) >= 4, found
