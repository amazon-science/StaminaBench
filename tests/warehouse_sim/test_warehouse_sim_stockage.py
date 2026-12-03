"""Stock age on hand-derived workloads."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    RECEIVE at=0 item=bolt qty=4
    RECEIVE at=2 item=bolt qty=3
    ORDER at=2 name=aaa prio=1 lines=bolt:2
    RECEIVE at=3 item=gear qty=2
    ORDER at=6 name=bbb prio=2 lines=nut:1
    ORDER at=7 name=ccc prio=1 lines=gear:1,nut:1
    CANCEL at=9 name=ccc
    END at=24
"""
# FIFO lots, one picker, 1 pick tick, COMPLETE. aaa takes 2 bolts of L1 at 2 and ships at 3. ccc takes 1 gear of L3 at
# 7 (T2), picked at 8, but cannot ship without its nut; its cancellation at 9 puts the picked gear back as L4. At the
# end: L1 2 bolts (created 0, last ALLOC 2), L2 3 bolts (created 2, no ALLOC), L3 1 gear (created 3, last ALLOC 7), L4
# 1 gear (created 9, no ALLOC).
OUT = [
    "0 RECEIVE L1 bolt 4", "2 RECEIVE L2 bolt 3", "2 PLACED aaa 2", "2 ALLOC T1 aaa bolt 2 L1", "2 PICK P1 T1",
    "3 PICKED P1 T1", "3 RECEIVE L3 gear 2", "3 SHIP aaa 2 0", "6 PLACED bbb 1",
    "7 PLACED ccc 2", "7 ALLOC T2 ccc gear 1 L3", "7 PICK P1 T2", "8 PICKED P1 T2",
    "9 CANCELLED ccc", "9 RESTOCK L4 gear 1",
    "END 24", "ORDER aaa SHIPPED 2 2 3 0", "ORDER bbb OPEN 0 1 - 18", "ORDER ccc CANCELLED 0 2 9 2",
    "ITEM bolt 5 0 0", "ITEM gear 2 0 0", "ITEM nut 0 0 1", "PICKER P1 2 2", "CANCELLED 1 1",
]


def ages(**params):
    spec = spec_of(pickers=1, features={"cancel": {"picking": "FINISH", "restock": "NEW"}, "stockage": params})
    return run(spec, WORKLOAD)


def test_ages_from_creation():
    # Ages at 24: L1 24, L2 22, L3 21, L4 15. bolt: the oldest is L1 (24); older than 21: L1 and L2, 5 units. gear:
    # the oldest is L3 (21), and 21 is not larger than 21. nut has no unit on hand: no line.
    assert ages(old=21, clock="CREATED", items="STOCKED") == OUT + ["AGE bolt 5 2 L1 24 5", "AGE gear 2 2 L3 21 0"]
    # ALL, older than 22: only L1. nut gets the line of an item without units on hand.
    assert ages(old=22, clock="CREATED", items="ALL") == OUT + [
        "AGE bolt 5 2 L1 24 2", "AGE gear 2 2 L3 21 0", "AGE nut 0 0 - - 0"]


def test_ages_from_the_last_alloc():
    # TOUCHED: L1 24 - 2 = 22 and L2 24 - 2 = 22 tie, and L1 has the smaller number. L3 24 - 7 = 17, L4 24 - 9 = 15.
    # Older than 16: both bolt lots (5 units) and L3 (1 unit).
    assert ages(old=16, clock="TOUCHED", items="ALL") == OUT + [
        "AGE bolt 5 2 L1 22 5", "AGE gear 2 2 L3 17 1", "AGE nut 0 0 - - 0"]


def test_stockage_smoke_and_witnesses():
    smoke(["stockage", "cancel", "expiry", "breaks", "returns", "reorder", "damage", "capacity", "putaway",
           "idlework", "splitpick"])
    found = witnessed_changes("stockage")
    assert found.get("add", 0) >= 7, found
    for key in ("The old units of an item are", "The age of a lot", "The `AGE` lines of the report"):
        assert found.get(key, 0) >= 6, (key, found)
