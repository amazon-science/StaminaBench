"""Quarantine: received lots offer nothing until they are cleared, or they fail, on hand-derived workloads."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    RECEIVE at=0 item=nut qty=3 qc=pass
    RECEIVE at=0 item=nut qty=2
    ORDER at=0 name=aaa prio=1 lines=nut:4
    RECEIVE at=1 item=nut qty=4 qc=fail
    END at=6
"""


def test_only_keyed_lots_are_quarantined():
    # KEYED: L2 has no key qc, so aaa takes its 2 units at 0. L1 (received at 0) is cleared at 2, after the busy
    # pickers, and aaa takes 2 from it in the allocation step of that tick. L3 (received at 1) fails at 3 and its 4
    # units are scrapped. aaa's wait grows at 0 and 1 (need 2).
    spec = spec_of(pickers=1, features={"quarantine": {"which": "KEYED", "ticks": 2}})
    out = run(spec, WORKLOAD)
    assert out == [
        "0 RECEIVE L1 nut 3", "0 RECEIVE L2 nut 2", "0 PLACED aaa 4", "0 ALLOC T1 aaa nut 2 L2", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 RECEIVE L3 nut 4",
        "2 CLEARED L1", "2 ALLOC T2 aaa nut 2 L1", "2 PICK P1 T2",
        "3 PICKED P1 T2", "3 FAILED L3 4", "3 SHIP aaa 4 0",
        "END 6", "ORDER aaa SHIPPED 4 4 3 2", "ITEM nut 1 0 0", "PICKER P1 2 2", "QUARANTINE 1 1 4",
    ]


def test_every_lot_is_quarantined():
    # ALL: L1 and L2 are both cleared at 2, in number order; aaa then takes 3 from L1 and 1 from L2 (FIFO). L3
    # fails at 3, after PICKED, before P1 begins T2 in the picking step.
    spec = spec_of(pickers=1, features={"quarantine": {"which": "ALL", "ticks": 2}})
    out = run(spec, WORKLOAD)
    assert out == [
        "0 RECEIVE L1 nut 3", "0 RECEIVE L2 nut 2", "0 PLACED aaa 4",
        "1 RECEIVE L3 nut 4",
        "2 CLEARED L1", "2 CLEARED L2", "2 ALLOC T1 aaa nut 3 L1", "2 ALLOC T2 aaa nut 1 L2", "2 PICK P1 T1",
        "3 PICKED P1 T1", "3 FAILED L3 4", "3 PICK P1 T2",
        "4 PICKED P1 T2", "4 SHIP aaa 4 0",
        "END 6", "ORDER aaa SHIPPED 4 4 4 2", "ITEM nut 1 0 0", "PICKER P1 2 2", "QUARANTINE 2 1 4",
    ]


def test_a_lot_expires_in_quarantine_and_a_restocked_lot_is_free():
    # L1 (exp 2) expires at 2 while in quarantine (until 3): its 5 units are scrapped; at 3 it passes, but it is
    # expired and offers nothing. L2 is cleared at 3 too. aaa takes 2 of L2 at 3 and is cancelled at 5 after its
    # task was picked at 4: its 2 picked units go back as L3, which is not quarantined, so bbb takes them at 5.
    spec = spec_of(pickers=1, features={"cancel": {"picking": "FINISH", "restock": "NEW"},
                                        "expiry": {"waiting": "KEEP"},
                                        "quarantine": {"which": "ALL", "ticks": 3}})
    out = run(spec, """
        RECEIVE at=0 item=nut qty=5 exp=2
        RECEIVE at=0 item=nut qty=2
        ORDER at=0 name=aaa prio=1 lines=nut:2,cog:1
        CANCEL at=5 name=aaa
        ORDER at=5 name=bbb prio=1 lines=nut:2
        END at=8
    """)
    assert out == [
        "0 RECEIVE L1 nut 5", "0 RECEIVE L2 nut 2", "0 PLACED aaa 3",
        "2 EXPIRE L1 5",
        "3 CLEARED L1", "3 CLEARED L2", "3 ALLOC T1 aaa nut 2 L2", "3 PICK P1 T1",
        "4 PICKED P1 T1",
        "5 CANCELLED aaa", "5 RESTOCK L3 nut 2", "5 PLACED bbb 2", "5 ALLOC T2 bbb nut 2 L3", "5 PICK P1 T2",
        "6 PICKED P1 T2", "6 SHIP bbb 2 0",
        "END 8", "ORDER aaa CANCELLED 0 3 5 5", "ORDER bbb SHIPPED 2 2 6 0",
        "ITEM cog 0 0 0 0", "ITEM nut 0 0 0 5", "PICKER P1 2 2", "CANCELLED 1 2", "QUARANTINE 2 0 0",
    ]


def test_quarantine_smoke_and_witnesses():
    smoke(["quarantine", "cancel", "expiry", "reorder", "damage"], n_specs=10, n_workloads=10)
    found = witnessed_changes("quarantine")
    assert found.get("add", 0) >= 7, found
    which = found.get("Every received lot is", 0) + found.get("Only the lots of RECEIVE commands with the key `qc` are",
                                                              0)
    assert which >= 7, found
    assert found.get("A quarantine", 0) >= 7, found
