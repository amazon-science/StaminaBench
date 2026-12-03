"""Due: due ticks, late orders and the policy DUE, on hand-derived workloads."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_due_policy_and_late_orders_that_go_on():
    # DUE ranks bbb (2), ccc (3), aaa (4), ddd (8). bbb ships at 1 and ccc at 3, in the shipping step before the
    # tally of its due tick, so neither is late. aaa is late at the tally of 4 and ships at 7: lateness 3. ddd never
    # gets stock: late at 8 and not terminated at the end, 9: lateness 1.
    spec = spec_of(pickers=1, policy="DUE", features={"due": {"late": "KEEP"}})
    out = run(spec, """
        RECEIVE at=0 item=cog qty=1
        ORDER at=0 name=aaa prio=1 lines=cog:1 due=4
        ORDER at=0 name=bbb prio=1 lines=cog:1 due=2
        ORDER at=0 name=ccc prio=1 lines=cog:1 due=3
        ORDER at=0 name=ddd prio=1 lines=cog:1 due=8
        RECEIVE at=2 item=cog qty=1
        RECEIVE at=6 item=cog qty=1
        END at=9
    """)
    assert out == [
        "0 RECEIVE L1 cog 1", "0 PLACED aaa 1", "0 PLACED bbb 1", "0 PLACED ccc 1", "0 PLACED ddd 1",
        "0 ALLOC T1 bbb cog 1 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 SHIP bbb 1 0",
        "2 RECEIVE L2 cog 1", "2 ALLOC T2 ccc cog 1 L2", "2 PICK P1 T2",
        "3 PICKED P1 T2", "3 SHIP ccc 1 0",
        "4 LATE aaa",
        "6 RECEIVE L3 cog 1", "6 ALLOC T3 aaa cog 1 L3", "6 PICK P1 T3",
        "7 PICKED P1 T3", "7 SHIP aaa 1 0",
        "8 LATE ddd",
        "END 9", "ORDER aaa SHIPPED 1 1 7 6 3", "ORDER bbb SHIPPED 1 1 1 0 0", "ORDER ccc SHIPPED 1 1 3 2 0",
        "ORDER ddd OPEN 0 1 - 9 1", "ITEM cog 0 0 1", "PICKER P1 3 3",
    ]


def test_close_ships_the_picked_units_and_drops_the_tasks():
    # aaa needs 1 more and is late at the tally of 3: it ships its 1 picked unit whatever COMPLETE says (rest 3),
    # closes, and its tasks are dropped: T2, which P1 is picking (its break is pending, so it begins at once and P1
    # is AWAY in the tally of 3), then T3. bbb takes the freed units of L2 and L3 at 4. P1 is busy at 0 to 3 and
    # 5 to 8, and away at 3 and 4.
    spec = spec_of(pickers=1, pick_ticks=2, features={"due": {"late": "CLOSE"}, "breaks": {"mode": "AFTER"}})
    out = run(spec, """
        RECEIVE at=0 item=pin qty=1
        RECEIVE at=0 item=pin qty=1
        RECEIVE at=0 item=pin qty=1
        ORDER at=0 name=aaa prio=1 lines=pin:4 due=3
        BREAK at=3 picker=P1 ticks=2
        ORDER at=4 name=bbb prio=1 lines=pin:2
        END at=10
    """)
    assert out == [
        "0 RECEIVE L1 pin 1", "0 RECEIVE L2 pin 1", "0 RECEIVE L3 pin 1", "0 PLACED aaa 4",
        "0 ALLOC T1 aaa pin 1 L1", "0 ALLOC T2 aaa pin 1 L2", "0 ALLOC T3 aaa pin 1 L3", "0 PICK P1 T1",
        "2 PICKED P1 T1", "2 PICK P1 T2",
        "3 LATE aaa", "3 SHIP aaa 1 3", "3 CLOSED aaa", "3 BREAK P1 2",
        "4 PLACED bbb 2", "4 ALLOC T4 bbb pin 1 L2", "4 ALLOC T5 bbb pin 1 L3",
        "5 BACK P1", "5 PICK P1 T4",
        "7 PICKED P1 T4", "7 PICK P1 T5",
        "9 PICKED P1 T5", "9 SHIP bbb 2 0",
        "END 10", "ORDER aaa CLOSED 1 4 3 4 0", "ORDER bbb SHIPPED 2 2 9 0 0", "ITEM pin 0 0 0", "PICKER P1 3 8 2",
    ]


def test_close_of_a_held_order_with_everything_picked():
    # aaa's 2 units are picked at 1, but it is HELD from 1 and does not ship. Late at the tally of 3 (held 3 ticks by
    # then): it ships its 2 units with rest 0, so it is SHIPPED and not CLOSED, and its lateness is 0.
    spec = spec_of(pickers=1, features={"due": {"late": "CLOSE"}, "holds": {"tasks": "KEEP"}})
    out = run(spec, """
        RECEIVE at=0 item=pin qty=3
        ORDER at=0 name=aaa prio=1 lines=pin:2 due=3
        HOLD at=1 name=aaa
        END at=5
    """)
    assert out == [
        "0 RECEIVE L1 pin 3", "0 PLACED aaa 2", "0 ALLOC T1 aaa pin 2 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 HELD aaa",
        "3 LATE aaa", "3 SHIP aaa 2 0",
        "END 5", "ORDER aaa SHIPPED 2 2 3 0 3 0", "ITEM pin 1 0 0", "PICKER P1 1 1",
    ]


def test_due_smoke_and_witnesses():
    smoke(["due", "holds", "credit", "rush", "cancel", "breaks", "expiry"])
    found = witnessed_changes("due")
    assert found.get("add", 0) >= 7, found
    assert sum(v for k, v in found.items() if k.startswith("A late order")) >= 6, found
