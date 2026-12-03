"""The lot report on hand-derived workloads."""

from staminabench.benchmarks.warehouse_sim.describe import describe_spec
from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_lot_report_by_item_with_a_cancellation():
    # aaa takes T1 (2 bolts of L2) and T2 (2 nuts of L1), bbb T3 (1 bolt of L2). aaa is cancelled at 1, after T1 was
    # picked: T2 is dropped and the 2 picked bolts become L3. ITEM order: bolt (L2, L3), then nut (L1). L2: tasks T1
    # and T3 of 2 orders, 3 units picked, 1 left. L3 was created at 1 with 2 units and has no task. L1 keeps its 3
    # units: its only task was dropped, so it counts in tasks and orders but nothing was picked.
    spec = spec_of(pickers=1, features={"cancel": {"picking": "STOP", "restock": "NEW"},
                                        "lotreport": {"which": "ALL", "order": "ITEM"}})
    out = run(spec, """
        RECEIVE at=0 item=nut qty=3
        RECEIVE at=0 item=bolt qty=4
        ORDER at=0 name=aaa prio=1 lines=bolt:2,nut:2
        ORDER at=0 name=bbb prio=1 lines=bolt:1
        CANCEL at=1 name=aaa
        END at=5
    """)
    assert out == [
        "0 RECEIVE L1 nut 3", "0 RECEIVE L2 bolt 4", "0 PLACED aaa 4", "0 PLACED bbb 1",
        "0 ALLOC T1 aaa bolt 2 L2", "0 ALLOC T2 aaa nut 2 L1", "0 ALLOC T3 bbb bolt 1 L2", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 CANCELLED aaa", "1 RESTOCK L3 bolt 2", "1 PICK P1 T3",
        "2 PICKED P1 T3", "2 SHIP bbb 1 0",
        "END 5", "ORDER aaa CANCELLED 0 4 1 0", "ORDER bbb SHIPPED 1 1 2 0", "ITEM bolt 3 0 0", "ITEM nut 3 0 0",
        "PICKER P1 2 2", "CANCELLED 1 2",
        "LOT L2 bolt 0 4 1 0 2 2 3", "LOT L3 bolt 1 2 2 0 0 0 0", "LOT L1 nut 0 3 3 0 1 1 0",
    ]


def test_lot_report_lists_only_lots_with_units_on_hand():
    # ONHAND, NUMBER: L1 (pin) is empty at the end and gets no line. L2 (cog) gave T2 to aaa and T3 to bbb, 3 units
    # picked, 2 left; L3 (pin, created at 1) was never used.
    spec = spec_of(pickers=2, features={"lotreport": {"which": "ONHAND", "order": "NUMBER"}})
    out = run(spec, """
        RECEIVE at=0 item=pin qty=2
        RECEIVE at=0 item=cog qty=5
        ORDER at=0 name=aaa prio=1 lines=pin:2,cog:1
        ORDER at=1 name=bbb prio=1 lines=cog:2
        RECEIVE at=1 item=pin qty=1
        END at=4
    """)
    assert out == [
        "0 RECEIVE L1 pin 2", "0 RECEIVE L2 cog 5", "0 PLACED aaa 3", "0 ALLOC T1 aaa pin 2 L1",
        "0 ALLOC T2 aaa cog 1 L2", "0 PICK P1 T1", "0 PICK P2 T2",
        "1 PICKED P1 T1", "1 PICKED P2 T2", "1 PLACED bbb 2", "1 RECEIVE L3 pin 1", "1 ALLOC T3 bbb cog 2 L2",
        "1 PICK P1 T3", "1 SHIP aaa 3 0",
        "2 PICKED P1 T3", "2 SHIP bbb 2 0",
        "END 4", "ORDER aaa SHIPPED 3 3 1 0", "ORDER bbb SHIPPED 2 2 2 0", "ITEM cog 2 0 0", "ITEM pin 1 0 0",
        "PICKER P1 2 2", "PICKER P2 1 1",
        "LOT L2 cog 0 5 2 0 2 2 3", "LOT L3 pin 1 1 1 0 0 0 0",
    ]


def test_lot_report_with_expiry():
    # L1 expires at 2 after P1 finished T1 (1 unit): T2 is dropped and the 3 free units are scrapped. L1 had 2
    # tasks of 2 orders, 1 unit picked, and has nothing left; with ALL it is listed.
    spec = spec_of(pickers=1, pick_ticks=2, features={"expiry": {"waiting": "DROP"},
                                                      "lotreport": {"which": "ALL", "order": "NUMBER"}})
    out = run(spec, """
        RECEIVE at=0 item=gear qty=4 exp=2
        ORDER at=0 name=aaa prio=1 lines=gear:1
        ORDER at=0 name=bbb prio=1 lines=gear:2
        END at=4
    """)
    assert out == [
        "0 RECEIVE L1 gear 4", "0 PLACED aaa 1", "0 PLACED bbb 2", "0 ALLOC T1 aaa gear 1 L1",
        "0 ALLOC T2 bbb gear 2 L1", "0 PICK P1 T1",
        "2 PICKED P1 T1", "2 EXPIRE L1 3", "2 SHIP aaa 1 0",
        "END 4", "ORDER aaa SHIPPED 1 1 2 0", "ORDER bbb OPEN 0 2 - 2", "ITEM gear 0 0 2 3", "PICKER P1 1 2",
        "LOT L1 gear 0 4 0 0 2 2 1",
    ]


def test_lot_report_counts_a_task_that_a_recall_scrapped_in_picked():
    # The RECALL at 1 recalls L1 and scraps its free unit. T1 was being picked: at 2 it has its PICKED event and its
    # 2 units are scrapped. It is still a task with a PICKED event, so L1's picked is 2.
    spec = spec_of(pickers=1, pick_ticks=2, features={"recall": {"waiting": "KEEP", "finished": "SCRAP"},
                                                      "lotreport": {"which": "ALL", "order": "NUMBER"}})
    assert run(spec, """
        RECEIVE at=0 item=gear qty=3
        ORDER at=0 name=aaa prio=1 lines=gear:2
        RECALL at=1 item=gear
        END at=4
    """) == [
        "0 RECEIVE L1 gear 3", "0 PLACED aaa 2", "0 ALLOC T1 aaa gear 2 L1", "0 PICK P1 T1",
        "1 RECALL gear 1 1", "2 PICKED P1 T1", "2 RECALLED T1 2",
        "END 4", "ORDER aaa OPEN 0 2 - 2", "ITEM gear 0 0 2", "PICKER P1 1 2", "LOT L1 gear 0 3 0 0 1 1 2",
        "RECALLS 1 1 3",
    ]
    assert "a recall scrapped has a `PICKED` event, so its units count in picked" in describe_spec(spec)


def test_lotreport_smoke_and_witnesses():
    smoke(["lotreport", "cancel", "expiry", "breaks"])
    found = witnessed_changes("lotreport")
    assert found.get("add", 0) >= 7, found
    for key in ("The lot report", "The `LOT` lines of the report"):
        assert found.get(key, 0) >= 6, (key, found)
