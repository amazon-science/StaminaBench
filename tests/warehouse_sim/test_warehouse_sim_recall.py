"""Recall on hand-derived workloads: DROP and KEEP for the waiting tasks, SCRAP and KEEP for the finished tasks,
failures, a cancelled order and the report line."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_recall_drops_and_scraps():
    # At 1 the RECALL of nut recalls L1 and L2: T2 and T3 (bbb) are dropped, then the free units, 1 of L1 and 2 of
    # L2, are scrapped: RECALL nut 2 3. There is no lot of bolt. T1 was being picked: at 2 its 2 units are picked
    # and scrapped (RECALLED), so aaa needs them again and takes them from L3 with bbb. RECALLS: 3 + 2 units.
    spec = spec_of(pickers=1, pick_ticks=2, features={"recall": {"waiting": "DROP", "finished": "SCRAP"}})
    assert run(spec, """
        RECEIVE at=0 item=nut qty=3
        RECEIVE at=0 item=nut qty=2
        ORDER at=0 name=aaa prio=1 lines=nut:2
        ORDER at=0 name=bbb prio=1 lines=nut:2
        RECALL at=1 item=nut
        RECALL at=1 item=bolt
        RECEIVE at=2 item=nut qty=4
        END at=8
    """) == [
        "0 RECEIVE L1 nut 3", "0 RECEIVE L2 nut 2", "0 PLACED aaa 2", "0 PLACED bbb 2", "0 ALLOC T1 aaa nut 2 L1",
        "0 ALLOC T2 bbb nut 1 L1", "0 ALLOC T3 bbb nut 1 L2", "0 PICK P1 T1",
        "1 RECALL nut 2 3", "1 RECALL_FAILED bolt",
        "2 PICKED P1 T1", "2 RECALLED T1 2", "2 RECEIVE L3 nut 4", "2 ALLOC T4 aaa nut 2 L3",
        "2 ALLOC T5 bbb nut 2 L3", "2 PICK P1 T4",
        "4 PICKED P1 T4", "4 PICK P1 T5", "4 SHIP aaa 2 0",
        "6 PICKED P1 T5", "6 SHIP bbb 2 0",
        "END 8", "ORDER aaa SHIPPED 2 2 4 0", "ORDER bbb SHIPPED 2 2 6 1", "ITEM nut 0 0 0", "PICKER P1 3 6",
        "RECALLS 1 2 5",
    ]


def test_recall_keeps_tasks_and_recalls_only_new_lots_again():
    # KEEP and KEEP: at 1 only the 2 free units of L1 are scrapped; T2 stays and is picked and shipped. The second
    # RECALL at 1 finds no lot that is not recalled. ccc then takes from L2, which the RECALL at 3 recalls: its 1
    # free unit is scrapped, and T3 stays and is picked.
    spec = spec_of(pickers=1, pick_ticks=2, features={"recall": {"waiting": "KEEP", "finished": "KEEP"}})
    assert run(spec, """
        RECEIVE at=0 item=cog qty=4
        ORDER at=0 name=aaa prio=1 lines=cog:1
        ORDER at=0 name=bbb prio=1 lines=cog:1
        RECALL at=1 item=cog
        ORDER at=1 name=ccc prio=1 lines=cog:1
        RECALL at=1 item=cog
        RECEIVE at=2 item=cog qty=2
        RECALL at=3 item=cog
        END at=6
    """) == [
        "0 RECEIVE L1 cog 4", "0 PLACED aaa 1", "0 PLACED bbb 1", "0 ALLOC T1 aaa cog 1 L1",
        "0 ALLOC T2 bbb cog 1 L1", "0 PICK P1 T1",
        "1 RECALL cog 1 2", "1 PLACED ccc 1", "1 RECALL_FAILED cog",
        "2 PICKED P1 T1", "2 RECEIVE L2 cog 2", "2 ALLOC T3 ccc cog 1 L2", "2 PICK P1 T2", "2 SHIP aaa 1 0",
        "3 RECALL cog 1 1",
        "4 PICKED P1 T2", "4 PICK P1 T3", "4 SHIP bbb 1 0",
        "END 6", "ORDER aaa SHIPPED 1 1 2 0", "ORDER bbb SHIPPED 1 1 4 0", "ORDER ccc OPEN 0 1 - 1",
        "ITEM cog 1 1 0", "PICKER P1 2 6", "RECALLS 2 2 3",
    ]


def test_recall_of_a_cancelled_order_task():
    # aaa is cancelled at 1 and T1 is picked to the end (FINISH). The recall scraps the free unit of L1. At 2 the
    # line gives the 2 picked units back as L2 (RESTOCK), and the recall scraps nothing.
    spec = spec_of(pickers=1, pick_ticks=2, features={"cancel": {"picking": "FINISH", "restock": "NEW"},
                                                      "recall": {"waiting": "DROP", "finished": "SCRAP"}})
    assert run(spec, """
        RECEIVE at=0 item=nut qty=3
        ORDER at=0 name=aaa prio=1 lines=nut:2
        CANCEL at=1 name=aaa
        RECALL at=1 item=nut
        END at=4
    """) == [
        "0 RECEIVE L1 nut 3", "0 PLACED aaa 2", "0 ALLOC T1 aaa nut 2 L1", "0 PICK P1 T1",
        "1 CANCELLED aaa", "1 RECALL nut 1 1",
        "2 PICKED P1 T1", "2 RESTOCK L2 nut 2",
        "END 4", "ORDER aaa CANCELLED 0 2 1 0", "ITEM nut 2 0 0", "PICKER P1 1 2", "CANCELLED 1 2", "RECALLS 1 1 1",
    ]


def test_recall_smoke_and_witnesses():
    smoke(["recall", "cancel", "expiry", "quarantine", "putaway", "reserve", "reorder", "idlework", "batching",
           "subs", "breaks"], n_specs=12, n_workloads=12)
    found = witnessed_changes("recall")
    assert found.get("add", 0) >= 8, found
    assert len(found) == 3 and min(found.values()) >= 5, found
