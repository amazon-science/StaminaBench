"""Service levels on hand-derived workloads."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    RECEIVE at=0 item=bolt qty=2
    ORDER at=0 name=aaa prio=2 lines=bolt:2
    ORDER at=0 name=bbb prio=1 lines=bolt:3
    ORDER at=1 name=ccc prio=3 lines=gear:1
    RECEIVE at=4 item=bolt qty=3
    END at=10
"""
# FIFO, one picker, 1 pick tick: aaa takes L1 at 0 and ships at 1 (wait 0). bbb needs 3 bolts from 0 to 3 (wait 4),
# takes L2 at 4, is picked at 5 and ships at 5. ccc never gets a gear: OPEN with wait 9 (tally steps 1 to 9).
EVENTS = ["0 RECEIVE L1 bolt 2", "0 PLACED aaa 2", "0 PLACED bbb 3", "0 ALLOC T1 aaa bolt 2 L1", "0 PICK P1 T1",
          "1 PICKED P1 T1", "1 PLACED ccc 1", "1 SHIP aaa 2 0",
          "4 RECEIVE L2 bolt 3", "4 ALLOC T2 bbb bolt 3 L2", "4 PICK P1 T2",
          "5 PICKED P1 T2", "5 SHIP bbb 3 0"]
REPORT = ["END 10", "ORDER aaa SHIPPED 2 2 1 0", "ORDER bbb SHIPPED 3 3 5 4", "ORDER ccc OPEN 0 1 - 9",
          "ITEM bolt 0 0 0", "ITEM gear 0 0 1", "PICKER P1 2 2"]


def sla(**params):
    return run(spec_of(pickers=1, features={"sla": params}), WORKLOAD)


def test_span_with_limits_by_priority():
    # PRIO with limit 8: 4 ticks for priority 1, 8 for 2, 12 for 3. bbb (priority 1) has its deadline at 0 + 4 = 4 and
    # has not terminated at the tally step of 4: MISSED bbb 3 (3 units not shipped), after the PICK of that tick; it
    # stays missed when it ships at 5. aaa ships at 1, before its deadline 8: met. ccc's deadline 1 + 12 = 13 is after
    # the end 10: pending.
    out = sla(limit=8, clock="SPAN", tiers="PRIO", events="YES")
    assert out == EVENTS[:11] + ["4 MISSED bbb 3"] + EVENTS[11:] + REPORT + [
        "SLA 1 4 0 1 0 0", "SLA 2 8 1 0 0 0", "SLA 3 12 0 0 1 0"]


def test_wait_counts_only_the_tally_steps_with_a_need():
    # WAIT, same limits: bbb's wait is 4, not larger than 4, so it meets its SLA when it ships at 5. ccc's wait 9 is not
    # larger than 12: pending. No order misses, so no event.
    out = sla(limit=8, clock="WAIT", tiers="PRIO", events="YES")
    assert out == EVENTS + REPORT + ["SLA 1 4 1 0 0 0", "SLA 2 8 1 0 0 0", "SLA 3 12 0 0 1 0"]
    # FLAT 6: ccc's wait becomes 7 at the tally step of 7, larger than 6: MISSED ccc 1. bbb's wait 4 <= 6: met.
    out = sla(limit=6, clock="WAIT", tiers="FLAT", events="YES")
    assert out == EVENTS + ["7 MISSED ccc 1"] + REPORT + ["SLA 1 6 1 0 0 0", "SLA 2 6 1 0 0 0", "SLA 3 6 0 1 0 0"]


def test_span_without_events():
    # SPAN, FLAT 6: aaa (deadline 6) and bbb (deadline 6, ships at 5) meet; ccc's deadline is 7, and it misses then,
    # with no event.
    out = sla(limit=6, clock="SPAN", tiers="FLAT", events="NO")
    assert out == EVENTS + REPORT + ["SLA 1 6 1 0 0 0", "SLA 2 6 1 0 0 0", "SLA 3 6 0 1 0 0"]


def test_cancelled_and_closed_orders_end():
    # SPAN, FLAT 6. eee is cancelled at 3, before its deadline 7: ended. fff (due 6) is late and closes in the tally
    # step of 6, before the orders are taken: ended, no MISSED. ddd has not terminated at the tally step of its
    # deadline 6: MISSED ddd 1; its cancellation at 8 does not change that. Waits: ddd 8 (tally steps 0 to 7), fff 7
    # (0 to 6), eee 2 (1 and 2).
    spec = spec_of(pickers=1, features={
        "cancel": {"picking": "STOP", "restock": "SCRAP"}, "due": {"late": "CLOSE"},
        "sla": {"limit": 6, "clock": "SPAN", "tiers": "FLAT", "events": "YES"}})
    out = run(spec, """
        ORDER at=0 name=ddd prio=3 lines=gear:1
        ORDER at=0 name=fff prio=2 lines=gear:1 due=6
        ORDER at=1 name=eee prio=3 lines=gear:2
        CANCEL at=3 name=eee
        CANCEL at=8 name=ddd
        END at=10
    """)
    assert out == [
        "0 PLACED ddd 1", "0 PLACED fff 1", "1 PLACED eee 2", "3 CANCELLED eee",
        "6 LATE fff", "6 CLOSED fff", "6 MISSED ddd 1", "8 CANCELLED ddd",
        "END 10", "ORDER ddd CANCELLED 0 1 8 8 0", "ORDER fff CLOSED 0 1 6 7 0", "ORDER eee CANCELLED 0 2 3 2 0",
        "ITEM gear 0 0 0", "PICKER P1 0 0", "CANCELLED 2 0",
        "SLA 1 6 0 0 0 0", "SLA 2 6 0 0 0 1", "SLA 3 6 0 1 0 1",
    ]


def test_sla_smoke_and_witnesses():
    smoke(["sla", "cancel", "expiry", "breaks", "holds", "due", "amend", "aging"])
    found = witnessed_changes("sla")
    assert found.get("add", 0) >= 7, found
    for key in ("The SLA limits are", "An order", "The SLA limit of an order", "Missed SLAs"):
        assert found.get(key, 0) >= 6, (key, found)
