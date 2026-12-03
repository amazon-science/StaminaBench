"""Order log: the LIFE lines of the report, derived by hand from the text of the section Order log."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes


def life(out):
    return [line for line in out if line.startswith("LIFE ")]


def test_order_log_ticks_by_number():
    # aaa takes its 2 bolts at 0 (need 0 then: allocated 0), is picked at 1 and ships at 1. bbb, placed at 1, takes
    # the 1 bolt left at 1 and its 2 others from L2 at 4 (need 0 then: allocated 4); P1 picks T3 at 4, so bbb ships
    # at 5. Each order has one SHIP event.
    spec = spec_of(pickers=1, features={"orderlog": {"order": "NUMBER", "times": "TICK"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=3
        ORDER at=0 name=aaa prio=1 lines=bolt:2
        ORDER at=1 name=bbb prio=1 lines=bolt:3
        RECEIVE at=4 item=bolt qty=2
        END at=8
    """)
    assert life(out) == ["LIFE aaa 0 0 0 1 1 1", "LIFE bbb 1 1 4 5 5 1"]


def test_order_log_spans_by_finish_with_rejected_and_closed_orders():
    # aaa (6 units, customer acme, limit 6) takes the 4 gears of L1 at 0 and never gets its last 2: it never has a
    # need of 0 and, under COMPLETE, never ships. bbb would take acme to 6 + 2 = 8 units: rejected at 1, so its
    # finish is 1, a span of 0, and every other field is '-'. ccc takes the only nut at 1, picked at 2; at the tally
    # step of its due tick 3 it is late and closes: it ships its picked unit (a SHIP event, firstship 3) and closes
    # (finish 3). Spans from the ORDER commands: ccc 1 -> firstalloc 0, firstship 2, finish 2. By finish: bbb (1),
    # ccc (3), then aaa, which has not terminated.
    spec = spec_of(pickers=1, ship="COMPLETE",
                   features={"credit": {"mode": "REJECT", "limit": 6}, "due": {"late": "CLOSE"},
                             "orderlog": {"order": "FINISH", "times": "SPAN"}})
    out = run(spec, """
        RECEIVE at=0 item=gear qty=4
        ORDER at=0 name=aaa prio=1 lines=gear:6 cust=acme
        ORDER at=1 name=bbb prio=1 lines=gear:2 cust=acme
        ORDER at=1 name=ccc prio=2 lines=nut:2 due=3
        RECEIVE at=1 item=nut qty=1
        END at=7
    """)
    assert "3 SHIP ccc 1 1" in out and "3 CLOSED ccc" in out and "1 REJECTED bbb" in out
    assert life(out) == ["LIFE bbb - - - - 0 0", "LIFE ccc 1 0 - 2 2 1", "LIFE aaa 0 0 - - - 0"]


def test_allocated_is_the_last_step_that_left_the_need_at_zero():
    # Both orders take their pins at 0 (allocated 0). bbb is put on hold at 1 and its waiting task T2 is dropped, so
    # its need is 2 again; released at 2, it takes 2 pins again in the allocation step of 2: allocated 2. P1 picks T1
    # from 0 to 2 (aaa ships at 2) and T3 from 2 to 4 (bbb ships at 4).
    spec = spec_of(pickers=1, pick_ticks=2,
                   features={"holds": {"tasks": "DROP"}, "orderlog": {"order": "NUMBER", "times": "TICK"}})
    out = run(spec, """
        RECEIVE at=0 item=pin qty=6
        ORDER at=0 name=aaa prio=1 lines=pin:2
        ORDER at=0 name=bbb prio=1 lines=pin:2
        HOLD at=1 name=bbb
        RELEASE at=2 name=bbb
        END at=9
    """)
    assert life(out) == ["LIFE aaa 0 0 0 2 2 1", "LIFE bbb 0 0 2 4 4 1"]


def test_an_amend_neither_sets_allocated_nor_writes_a_ship():
    # ccc takes 2 of its 3 pins at 0 (need 1: no allocated), they are picked at 1 and ship at 1 under PARTIAL (SHIP
    # ccc 2 1). The amend at 2 cuts the line to 2 units: every unit is shipped, so ccc is SHIPPED at 2 without a SHIP
    # event: finish 2, firstship 1, ships 1, and allocated stays '-'.
    spec = spec_of(pickers=1, ship="PARTIAL",
                   features={"amend": {"new": "FAIL", "cut": "REFUSE"},
                             "orderlog": {"order": "NUMBER", "times": "TICK"}})
    out = run(spec, """
        RECEIVE at=0 item=pin qty=2
        ORDER at=0 name=ccc prio=1 lines=pin:3
        AMEND at=2 name=ccc item=pin qty=2
        END at=5
    """)
    assert "1 SHIP ccc 2 1" in out and "2 AMENDED ccc pin 2" in out
    assert life(out) == ["LIFE ccc 0 0 - 1 2 1"]


def test_orderlog_smoke_and_witnesses():
    smoke(["orderlog", "cancel", "expiry", "breaks", "credit", "due", "amend", "holds"])
    found = witnessed_changes("orderlog")
    assert found.get("add", 0) >= 8, found
    for key in ("The `LIFE` lines of the report", "The `LIFE` lines"):
        assert found.get(key, 0) >= 7, (key, found)
