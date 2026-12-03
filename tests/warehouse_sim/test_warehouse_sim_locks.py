"""Locks on hand-derived workloads: DROP, KEEP and FREEZE, failures and the report field."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_locks_drop_and_failures():
    # The LOCK at 1 drops bbb's waiting T2; T1 is being picked and is finished. The second LOCK of L1 and the LOCK
    # of L4 fail. bbb takes its 2 units from L2 at 2. At 3 L1 is unlocked, and the second UNLOCK fails.
    spec = spec_of(pickers=1, pick_ticks=2, features={"locks": {"waiting": "DROP"}})
    assert run(spec, """
        RECEIVE at=0 item=gear qty=5
        ORDER at=0 name=aaa prio=1 lines=gear:2
        ORDER at=0 name=bbb prio=1 lines=gear:2
        LOCK at=1 lot=1
        LOCK at=1 lot=1
        LOCK at=1 lot=4
        RECEIVE at=2 item=gear qty=3
        UNLOCK at=3 lot=1
        UNLOCK at=3 lot=1
        END at=5
    """) == [
        "0 RECEIVE L1 gear 5", "0 PLACED aaa 2", "0 PLACED bbb 2", "0 ALLOC T1 aaa gear 2 L1",
        "0 ALLOC T2 bbb gear 2 L1", "0 PICK P1 T1",
        "1 LOCKED L1", "1 LOCK_FAILED L1", "1 LOCK_FAILED L4",
        "2 PICKED P1 T1", "2 RECEIVE L2 gear 3", "2 ALLOC T3 bbb gear 2 L2", "2 PICK P1 T3", "2 SHIP aaa 2 0",
        "3 UNLOCKED L1", "3 UNLOCK_FAILED L1",
        "4 PICKED P1 T3", "4 SHIP bbb 2 0",
        "END 5", "ORDER aaa SHIPPED 2 2 2 0", "ORDER bbb SHIPPED 2 2 4 1", "ITEM gear 4 0 0 0", "PICKER P1 2 4",
    ]


def test_locks_keep_picks_the_waiting_tasks():
    # KEEP: T2 stays and is picked at 2 while L1 is locked, but ccc, placed at 2, takes nothing until L1 is
    # unlocked at 3.
    spec = spec_of(pickers=1, pick_ticks=2, features={"locks": {"waiting": "KEEP"}})
    assert run(spec, """
        RECEIVE at=0 item=gear qty=5
        ORDER at=0 name=aaa prio=1 lines=gear:2
        ORDER at=0 name=bbb prio=1 lines=gear:2
        LOCK at=1 lot=1
        ORDER at=2 name=ccc prio=1 lines=gear:1
        UNLOCK at=3 lot=1
        END at=7
    """) == [
        "0 RECEIVE L1 gear 5", "0 PLACED aaa 2", "0 PLACED bbb 2", "0 ALLOC T1 aaa gear 2 L1",
        "0 ALLOC T2 bbb gear 2 L1", "0 PICK P1 T1",
        "1 LOCKED L1",
        "2 PICKED P1 T1", "2 PLACED ccc 1", "2 PICK P1 T2", "2 SHIP aaa 2 0",
        "3 UNLOCKED L1", "3 ALLOC T3 ccc gear 1 L1",
        "4 PICKED P1 T2", "4 PICK P1 T3", "4 SHIP bbb 2 0",
        "6 PICKED P1 T3", "6 SHIP ccc 1 0",
        "END 7", "ORDER aaa SHIPPED 2 2 2 0", "ORDER bbb SHIPPED 2 2 4 0", "ORDER ccc SHIPPED 1 1 6 1",
        "ITEM gear 0 0 0 0", "PICKER P1 3 6",
    ]


def test_locks_freeze_holds_the_waiting_tasks():
    # FREEZE: T2 waits, but P1 takes it only after the UNLOCK at 3. L1 is locked again at 5 with 1 unit on hand,
    # which the report counts as locked.
    spec = spec_of(pickers=1, pick_ticks=2, features={"locks": {"waiting": "FREEZE"}})
    assert run(spec, """
        RECEIVE at=0 item=gear qty=5
        ORDER at=0 name=aaa prio=1 lines=gear:2
        ORDER at=0 name=bbb prio=1 lines=gear:2
        LOCK at=1 lot=1
        UNLOCK at=3 lot=1
        LOCK at=5 lot=1
        END at=6
    """) == [
        "0 RECEIVE L1 gear 5", "0 PLACED aaa 2", "0 PLACED bbb 2", "0 ALLOC T1 aaa gear 2 L1",
        "0 ALLOC T2 bbb gear 2 L1", "0 PICK P1 T1",
        "1 LOCKED L1",
        "2 PICKED P1 T1", "2 SHIP aaa 2 0",
        "3 UNLOCKED L1", "3 PICK P1 T2",
        "5 PICKED P1 T2", "5 LOCKED L1", "5 SHIP bbb 2 0",
        "END 6", "ORDER aaa SHIPPED 2 2 2 0", "ORDER bbb SHIPPED 2 2 5 0", "ITEM gear 1 0 0 1", "PICKER P1 2 4",
    ]


def test_locks_an_unstored_lot():
    # L1 is locked before it is stored: P1 still puts it away (stored at 1), but aaa takes its units only after the
    # UNLOCK at 2.
    spec = spec_of(pickers=1, features={"putaway": {"order": "FIRST", "ticks": 1}, "locks": {"waiting": "KEEP"}})
    assert run(spec, """
        RECEIVE at=0 item=gear qty=3
        LOCK at=0 lot=1
        ORDER at=0 name=aaa prio=1 lines=gear:2
        UNLOCK at=2 lot=1
        END at=4
    """) == [
        "0 RECEIVE L1 gear 3", "0 LOCKED L1", "0 PLACED aaa 2", "0 PUTAWAY P1 L1",
        "1 STORED P1 L1",
        "2 UNLOCKED L1", "2 ALLOC T1 aaa gear 2 L1", "2 PICK P1 T1",
        "3 PICKED P1 T1", "3 SHIP aaa 2 0",
        "END 4", "ORDER aaa SHIPPED 2 2 3 2", "ITEM gear 1 0 0 0", "PICKER P1 1 1 1",
    ]


def test_locks_smoke_and_witnesses():
    smoke(["locks", "putaway", "cancel", "expiry", "breaks"])
    found = witnessed_changes("locks")
    assert found.get("add", 0) >= 8, found
    assert sum(v for k, v in found.items() if k != "add") >= 15, found
