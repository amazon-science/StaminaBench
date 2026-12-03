"""Capacity: the warehouse holds at most `cap` units; RECEIVE commands that do not fit, on hand-derived workloads."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes

ROOM = """
    RECEIVE at=0 item=bolt qty=8
    ORDER at=0 name=aaa prio=1 lines=bolt:3
    ORDER at=0 name=bbb prio=2 lines=bolt:2
    RECEIVE at=1 item=nut qty=7
    RECEIVE at=1 item=nut qty=3
    END at=6
"""


def capacity_spec(mode, count, cap=12, **features):
    return spec_of(pickers=1, pick_ticks=2, features={"capacity": {"cap": cap, "mode": mode, "count": count},
                                                      **features})


def test_overflow_keeps_the_units_that_fit():
    # FIT, cap 12: L1 takes 8 of the room; the first nut receipt finds a room of 4: OVERFLOW 2, then L2 with 4. The
    # second finds a room of 0: OVERFLOW 1 and no lot, but pin still has its ITEM line.
    spec = spec_of(pickers=1, features={"capacity": {"cap": 12, "mode": "FIT", "count": "ONHAND"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=8
        ORDER at=0 name=aaa prio=1 lines=bolt:3
        RECEIVE at=0 item=nut qty=6
        RECEIVE at=0 item=pin qty=1
        END at=4
    """)
    assert out == [
        "0 RECEIVE L1 bolt 8", "0 PLACED aaa 3", "0 OVERFLOW nut 2", "0 RECEIVE L2 nut 4", "0 OVERFLOW pin 1",
        "0 ALLOC T1 aaa bolt 3 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 SHIP aaa 3 0",
        "END 4", "ORDER aaa SHIPPED 3 3 1 0", "ITEM bolt 5 0 0", "ITEM nut 4 0 0", "ITEM pin 0 0 0",
        "PICKER P1 1 1", "CAPACITY 2 3",
    ]


def test_refused_receipts_counting_units_on_hand():
    # REFUSE, ONHAND: at 1 the 8 bolts are all on hand (5 of them reserved), so the room is 4: 7 nuts are refused and
    # the 3 nuts fit as L2.
    out = run(capacity_spec("REFUSE", "ONHAND"), ROOM)
    assert out == [
        "0 RECEIVE L1 bolt 8", "0 PLACED aaa 3", "0 PLACED bbb 2", "0 ALLOC T1 aaa bolt 3 L1",
        "0 ALLOC T2 bbb bolt 2 L1", "0 PICK P1 T1",
        "1 REFUSED nut 7", "1 RECEIVE L2 nut 3",
        "2 PICKED P1 T1", "2 PICK P1 T2", "2 SHIP aaa 3 0",
        "4 PICKED P1 T2", "4 SHIP bbb 2 0",
        "END 6", "ORDER aaa SHIPPED 3 3 2 0", "ORDER bbb SHIPPED 2 2 4 0", "ITEM bolt 3 0 0", "ITEM nut 3 0 0",
        "PICKER P1 2 4", "CAPACITY 1 7",
    ]


def test_refused_receipts_counting_free_units():
    # REFUSE, FREE: at 1 L1 has 3 free units, so the room is 9 and the 7 nuts fit as L2; then the room is 2 and the
    # 3 nuts are refused.
    out = run(capacity_spec("REFUSE", "FREE"), ROOM)
    assert out == [
        "0 RECEIVE L1 bolt 8", "0 PLACED aaa 3", "0 PLACED bbb 2", "0 ALLOC T1 aaa bolt 3 L1",
        "0 ALLOC T2 bbb bolt 2 L1", "0 PICK P1 T1",
        "1 RECEIVE L2 nut 7", "1 REFUSED nut 3",
        "2 PICKED P1 T1", "2 PICK P1 T2", "2 SHIP aaa 3 0",
        "4 PICKED P1 T2", "4 SHIP bbb 2 0",
        "END 6", "ORDER aaa SHIPPED 3 3 2 0", "ORDER bbb SHIPPED 2 2 4 0", "ITEM bolt 3 0 0", "ITEM nut 7 0 0",
        "PICKER P1 2 4", "CAPACITY 1 3",
    ]


def test_a_restocked_lot_ignores_the_room():
    # cap 12, FIT: aaa's 4 picked bolts leave L1 at 2 (on hand 8 of 12). When aaa is cancelled at 3, they go back as
    # L2 although the room is only 4: 12 on hand. The receipt at 3 then finds no room: OVERFLOW 2, no lot.
    out = run(capacity_spec("FIT", "ONHAND", cancel={"picking": "FINISH", "restock": "NEW"}), """
        RECEIVE at=0 item=bolt qty=12
        ORDER at=0 name=aaa prio=1 lines=bolt:4,cog:1
        CANCEL at=3 name=aaa
        RECEIVE at=3 item=cog qty=2
        END at=5
    """)
    assert out == [
        "0 RECEIVE L1 bolt 12", "0 PLACED aaa 5", "0 ALLOC T1 aaa bolt 4 L1", "0 PICK P1 T1",
        "2 PICKED P1 T1",
        "3 CANCELLED aaa", "3 RESTOCK L2 bolt 4", "3 OVERFLOW cog 2",
        "END 5", "ORDER aaa CANCELLED 0 5 3 3", "ITEM bolt 12 0 0", "ITEM cog 0 0 0", "PICKER P1 1 2",
        "CANCELLED 1 4", "CAPACITY 1 2",
    ]


def test_capacity_smoke_and_witnesses():
    smoke(["capacity", "cancel", "quarantine", "reorder", "damage"], n_specs=10, n_workloads=10)
    found = witnessed_changes("capacity")
    assert found.get("add", 0) >= 7, found
    mode = (found.get("A RECEIVE command that does not fit in the warehouse is", 0)
            + found.get("A RECEIVE command that does not fit in the warehouse", 0))
    assert mode >= 7, found
    assert found.get("The room of the warehouse", 0) >= 7, found
    assert found.get("The capacity of the warehouse is", 0) >= 7, found
