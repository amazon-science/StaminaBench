"""Stock alerts on hand-derived workloads."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_alerts_after_allocation_with_free_units():
    # LINE fill: aaa cannot take its 2 bolts from L1 (1 unit), so at the check of tick 0 bolt has stock 1 < 2 and
    # need 2, and nut stock 0 and need 1: two SHORT events, in alphabetical order. At 2 aaa takes its bolts: bolt
    # has need 0 and recovers after 2 checks (ticks 0 and 1). At 3 bbb takes its nut, and nut recovers after 3
    # checks. Checks with a short item: 2 + 2 + 1 = 5.
    spec = spec_of(pickers=1, fill="LINE", features={"alerts": {"level": 2, "check": "ALLOCATION", "count": "FREE"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=1
        ORDER at=0 name=aaa prio=1 lines=bolt:2
        ORDER at=0 name=bbb prio=1 lines=nut:1
        RECEIVE at=2 item=bolt qty=3
        RECEIVE at=3 item=nut qty=1
        END at=5
    """)
    assert out == [
        "0 RECEIVE L1 bolt 1", "0 PLACED aaa 2", "0 PLACED bbb 1", "0 SHORT bolt 1 2", "0 SHORT nut 0 1",
        "2 RECEIVE L2 bolt 3", "2 ALLOC T1 aaa bolt 1 L1", "2 ALLOC T2 aaa bolt 1 L2", "2 RECOVERED bolt 2",
        "2 PICK P1 T1",
        "3 PICKED P1 T1", "3 RECEIVE L3 nut 1", "3 ALLOC T3 bbb nut 1 L3", "3 RECOVERED nut 3", "3 PICK P1 T2",
        "4 PICKED P1 T2", "4 PICK P1 T3", "4 SHIP aaa 2 0",
        "END 5", "ORDER aaa SHIPPED 2 2 4 2", "ORDER bbb OPEN 0 1 - 3", "ITEM bolt 2 0 0", "ITEM nut 1 1 0",
        "PICKER P1 2 3", "ALERTS 2 5 0",
    ]


def test_alerts_after_commands_with_units_on_hand():
    # COMMANDS, ONHAND, level 1, picking first. At 1 pin has need 1 and 2 units on hand (reserved by T1): not short.
    # At 2 T1 was picked, L1 is empty: SHORT pin 0 1. At 3 the check after the RECEIVE of L2 finds 1 unit on hand:
    # RECOVERED pin 1, before the allocation step takes it.
    spec = spec_of(pickers=1, pick_first=True,
                   features={"alerts": {"level": 1, "check": "COMMANDS", "count": "ONHAND"}})
    out = run(spec, """
        RECEIVE at=0 item=pin qty=2
        ORDER at=0 name=aaa prio=1 lines=pin:3
        RECEIVE at=3 item=pin qty=1
        END at=6
    """)
    assert out == [
        "0 RECEIVE L1 pin 2", "0 PLACED aaa 3", "0 ALLOC T1 aaa pin 2 L1",
        "1 PICK P1 T1",
        "2 PICKED P1 T1", "2 SHORT pin 0 1",
        "3 RECEIVE L2 pin 1", "3 RECOVERED pin 1", "3 ALLOC T2 aaa pin 1 L2",
        "4 PICK P1 T2",
        "5 PICKED P1 T2", "5 SHIP aaa 3 0",
        "END 6", "ORDER aaa SHIPPED 3 3 5 3", "ITEM pin 0 0 0", "PICKER P1 2 2", "ALERTS 1 1 0",
    ]


def test_alerts_count_the_free_units_of_an_expired_lot():
    # ccc needs 1 gear from 1 on, when L1 has no free unit: SHORT gear 0 1. L1 expires at 2 with no free unit. At 3
    # bbb is cancelled and T2 is dropped: L1, expired, has 2 free units again, which count in the stock although no
    # line may take them: 2 is not smaller than 2, so gear recovers after 2 checks (ticks 1 and 2).
    spec = spec_of(pickers=1, pick_ticks=3,
                   features={"cancel": {"picking": "STOP", "restock": "SCRAP"}, "expiry": {"waiting": "KEEP"},
                             "alerts": {"level": 2, "check": "ALLOCATION", "count": "FREE"}})
    out = run(spec, """
        RECEIVE at=0 item=gear qty=3 exp=2
        ORDER at=0 name=aaa prio=1 lines=gear:1
        ORDER at=0 name=bbb prio=1 lines=gear:2
        ORDER at=1 name=ccc prio=1 lines=gear:1
        CANCEL at=3 name=bbb
        END at=5
    """)
    assert out == [
        "0 RECEIVE L1 gear 3", "0 PLACED aaa 1", "0 PLACED bbb 2", "0 ALLOC T1 aaa gear 1 L1",
        "0 ALLOC T2 bbb gear 2 L1", "0 PICK P1 T1",
        "1 PLACED ccc 1", "1 SHORT gear 0 1",
        "2 EXPIRE L1 0",
        "3 PICKED P1 T1", "3 CANCELLED bbb", "3 RECOVERED gear 2", "3 SHIP aaa 1 0",
        "END 5", "ORDER aaa SHIPPED 1 1 3 0", "ORDER bbb CANCELLED 0 2 3 0", "ORDER ccc OPEN 0 1 - 4",
        "ITEM gear 2 0 1 0", "PICKER P1 1 3", "CANCELLED 1 0", "ALERTS 1 2 0",
    ]


def test_alerts_smoke_and_witnesses():
    smoke(["alerts", "cancel", "expiry", "breaks"])
    found = witnessed_changes("alerts")
    assert found.get("add", 0) >= 7, found
    for key in ("The stock of the items is", "The stock of an item for the alerts"):
        assert found.get(key, 0) >= 6, (key, found)
    assert found.get("An item with a need is", 0) >= 5, found
