"""Customers: at most `max` orders of a customer take part in an allocation step."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    RECEIVE at=0 item=bolt qty=10
    ORDER at=0 name=aaa prio=2 lines=bolt:2 cust=ash
    ORDER at=0 name=bbb prio=1 lines=bolt:3 cust=ash
    ORDER at=0 name=ccc prio=3 lines=bolt:1
    END at=4
"""


def customers_spec(rank, credit=None, pickers=2):
    return spec_of(pickers=pickers, features={"credit": credit or {"mode": "WAIT", "limit": 14},
                                              "customers": {"max": 1, "rank": rank}})


def test_oldest_order_of_a_customer_first():
    # Max 1, OLDEST: at 0 ash has aaa and bbb that need units; aaa (number 1) takes part, the max keeps bbb out
    # (maxed 1). ccc has no customer. At 1 aaa needs nothing, so bbb is the only one of ash and takes part. bbb's
    # wait grows at the tally of 0 only.
    out = run(customers_spec("OLDEST"), WORKLOAD)
    assert out == [
        "0 RECEIVE L1 bolt 10", "0 PLACED aaa 2", "0 PLACED bbb 3", "0 PLACED ccc 1",
        "0 ALLOC T1 aaa bolt 2 L1", "0 ALLOC T2 ccc bolt 1 L1", "0 PICK P1 T1", "0 PICK P2 T2",
        "1 PICKED P1 T1", "1 PICKED P2 T2", "1 ALLOC T3 bbb bolt 3 L1", "1 PICK P1 T3",
        "1 SHIP aaa 2 0", "1 SHIP ccc 1 0",
        "2 PICKED P1 T3", "2 SHIP bbb 3 0",
        "END 4", "ORDER aaa SHIPPED 2 2 1 0", "ORDER bbb SHIPPED 3 3 2 1", "ORDER ccc SHIPPED 1 1 1 0",
        "ITEM bolt 4 0 0", "PICKER P1 2 2", "PICKER P2 1 1", "CUSTOMER ash 2 0 5 0", "ACCOUNT ash 2 1",
    ]


def test_most_urgent_order_of_a_customer_first():
    # URGENT: bbb (priority 1) comes before aaa (priority 2), so the max keeps aaa out at 0; aaa takes part at 1.
    out = run(customers_spec("URGENT"), WORKLOAD)
    assert out == [
        "0 RECEIVE L1 bolt 10", "0 PLACED aaa 2", "0 PLACED bbb 3", "0 PLACED ccc 1",
        "0 ALLOC T1 bbb bolt 3 L1", "0 ALLOC T2 ccc bolt 1 L1", "0 PICK P1 T1", "0 PICK P2 T2",
        "1 PICKED P1 T1", "1 PICKED P2 T2", "1 ALLOC T3 aaa bolt 2 L1", "1 PICK P1 T3",
        "1 SHIP bbb 3 0", "1 SHIP ccc 1 0",
        "2 PICKED P1 T3", "2 SHIP aaa 2 0",
        "END 4", "ORDER aaa SHIPPED 2 2 2 1", "ORDER bbb SHIPPED 3 3 1 0", "ORDER ccc SHIPPED 1 1 1 0",
        "ITEM bolt 4 0 0", "PICKER P1 2 2", "PICKER P2 1 1", "CUSTOMER ash 2 0 5 0", "ACCOUNT ash 2 1",
    ]


def test_an_order_kept_out_by_credit_does_not_count():
    # Credit limit 6, WAIT: bbb would make 4 + 4 = 8, so it is kept out (CREDIT). ccc makes 4 + 1 = 5: placed.
    # At 0 the credit check keeps bbb out (5 + 4 = 9), so ash's orders for the max are aaa and ccc: aaa takes part,
    # ccc is kept out by the max (maxed 1). At 1 aaa needs nothing and bbb is still out (9): ccc takes part. At 2 aaa
    # has shipped, so bbb fits (1 + 4 = 5): CREDIT_OK, and it is ash's only order that needs units.
    spec = customers_spec("OLDEST", {"mode": "WAIT", "limit": 6}, pickers=1)
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=10
        ORDER at=0 name=aaa prio=2 lines=bolt:4 cust=ash
        ORDER at=0 name=bbb prio=2 lines=bolt:4 cust=ash
        ORDER at=0 name=ccc prio=2 lines=bolt:1 cust=ash
        END at=5
    """)
    assert out == [
        "0 RECEIVE L1 bolt 10", "0 PLACED aaa 4", "0 PLACED bbb 4", "0 CREDIT bbb", "0 PLACED ccc 1",
        "0 ALLOC T1 aaa bolt 4 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 ALLOC T2 ccc bolt 1 L1", "1 PICK P1 T2", "1 SHIP aaa 4 0",
        "2 PICKED P1 T2", "2 CREDIT_OK bbb", "2 ALLOC T3 bbb bolt 4 L1", "2 PICK P1 T3", "2 SHIP ccc 1 0",
        "3 PICKED P1 T3", "3 SHIP bbb 4 0",
        "END 5", "ORDER aaa SHIPPED 4 4 1 0", "ORDER bbb SHIPPED 4 4 3 2", "ORDER ccc SHIPPED 1 1 2 1",
        "ITEM bolt 1 0 0", "PICKER P1 3 3", "CUSTOMER ash 3 1 9 0", "ACCOUNT ash 3 1",
    ]


def test_customers_smoke_and_witnesses():
    smoke(["customers", "waves", "holds", "rush", "topup", "consolidate"])
    found = witnessed_changes("customers")
    assert found.get("add", 0) >= 7, found
    assert found.get("At most 1 order of each customer", 0) + found.get("At most 2 orders of each customer", 0) >= 5, \
        found
    assert found.get("The orders of a customer that take part in an allocation step are", 0) >= 4, found
