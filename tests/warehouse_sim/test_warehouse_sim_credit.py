"""Credit: customers with a credit limit, on hand-derived workloads."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_reject_over_the_limit():
    # Limit 6. ash: aaa owes 4; bbb would make 4 + 3 = 7: REJECTED (finish 0, no PLACED); ccc makes 4 + 2 = 6: placed.
    # At 1, aaa and ccc have not shipped yet when eee comes (commands step before the shipping step): 6 + 1 = 7,
    # REJECTED. At 2 ash owes nothing, so fff is placed. ddd belongs to ashton, which sorts after ash.
    spec = spec_of(features={"credit": {"mode": "REJECT", "limit": 6}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=10
        ORDER at=0 name=aaa prio=1 lines=bolt:4 cust=ash
        ORDER at=0 name=bbb prio=1 lines=bolt:3 cust=ash
        ORDER at=0 name=ccc prio=1 lines=bolt:2 cust=ash
        ORDER at=0 name=ddd prio=1 lines=bolt:2 cust=ashton
        ORDER at=1 name=eee prio=1 lines=bolt:1 cust=ash
        ORDER at=2 name=fff prio=1 lines=bolt:2 cust=ash
        END at=5
    """)
    assert out == [
        "0 RECEIVE L1 bolt 10", "0 PLACED aaa 4", "0 REJECTED bbb", "0 PLACED ccc 2", "0 PLACED ddd 2",
        "0 ALLOC T1 aaa bolt 4 L1", "0 ALLOC T2 ccc bolt 2 L1", "0 ALLOC T3 ddd bolt 2 L1",
        "0 PICK P1 T1", "0 PICK P2 T2",
        "1 PICKED P1 T1", "1 PICKED P2 T2", "1 REJECTED eee", "1 PICK P1 T3", "1 SHIP aaa 4 0", "1 SHIP ccc 2 0",
        "2 PICKED P1 T3", "2 PLACED fff 2", "2 ALLOC T4 fff bolt 2 L1", "2 PICK P1 T4", "2 SHIP ddd 2 0",
        "3 PICKED P1 T4", "3 SHIP fff 2 0",
        "END 5", "ORDER aaa SHIPPED 4 4 1 0", "ORDER bbb REJECTED 0 3 0 0", "ORDER ccc SHIPPED 2 2 1 0",
        "ORDER ddd SHIPPED 2 2 2 0", "ORDER eee REJECTED 0 1 1 0", "ORDER fff SHIPPED 2 2 3 0",
        "ITEM bolt 0 0 0", "PICKER P1 3 3", "PICKER P2 1 1",
        "CUSTOMER ash 5 2 8 0", "CUSTOMER ashton 1 0 2 0",
    ]


def test_wait_until_the_order_fits():
    # Limit 6. elm: aaa owes 4; bbb (4 + 3 = 7) is kept out and does not count; ccc fits (4 + 2); eee (6 + 2) is kept
    # out. ddd has no customer. At 2 aaa has shipped: bbb fits (ccc 2 + 3 = 5) and is let in, and then eee does not
    # (ccc 2 + bbb 3 + 2 = 7). At 3 ccc has shipped too: eee fits (bbb 3 + 2 = 5). bbb waits at 0 and 1, eee at 0 to 2.
    spec = spec_of(pickers=1, features={"credit": {"mode": "WAIT", "limit": 6}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=12
        ORDER at=0 name=aaa prio=1 lines=bolt:4 cust=elm
        ORDER at=0 name=bbb prio=1 lines=bolt:3 cust=elm
        ORDER at=0 name=ccc prio=1 lines=bolt:2 cust=elm
        ORDER at=0 name=ddd prio=1 lines=bolt:1
        ORDER at=0 name=eee prio=1 lines=bolt:2 cust=elm
        END at=7
    """)
    assert out == [
        "0 RECEIVE L1 bolt 12", "0 PLACED aaa 4", "0 PLACED bbb 3", "0 CREDIT bbb", "0 PLACED ccc 2",
        "0 PLACED ddd 1", "0 PLACED eee 2", "0 CREDIT eee", "0 ALLOC T1 aaa bolt 4 L1", "0 ALLOC T2 ccc bolt 2 L1",
        "0 ALLOC T3 ddd bolt 1 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 PICK P1 T2", "1 SHIP aaa 4 0",
        "2 PICKED P1 T2", "2 CREDIT_OK bbb", "2 ALLOC T4 bbb bolt 3 L1", "2 PICK P1 T3", "2 SHIP ccc 2 0",
        "3 PICKED P1 T3", "3 CREDIT_OK eee", "3 ALLOC T5 eee bolt 2 L1", "3 PICK P1 T4", "3 SHIP ddd 1 0",
        "4 PICKED P1 T4", "4 PICK P1 T5", "4 SHIP bbb 3 0",
        "5 PICKED P1 T5", "5 SHIP eee 2 0",
        "END 7", "ORDER aaa SHIPPED 4 4 1 0", "ORDER bbb SHIPPED 3 3 4 2", "ORDER ccc SHIPPED 2 2 2 0",
        "ORDER ddd SHIPPED 1 1 3 0", "ORDER eee SHIPPED 2 2 5 3", "ITEM bolt 0 0 0", "PICKER P1 5 5",
        "CUSTOMER elm 4 2 11 0",
    ]


def test_credit_smoke_and_witnesses():
    smoke(["credit", "amend", "holds", "due", "cancel"])
    found = witnessed_changes("credit")
    assert found.get("add", 0) >= 7, found
    assert found.get("An order that would take its customer over the credit limit is", 0) >= 6, found
    assert found.get("The credit limit of a customer is", 0) >= 5, found
