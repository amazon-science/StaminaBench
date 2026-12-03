"""Returns on hand-derived workloads."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_keep_and_fail():
    # KEEP, FAIL. At 1 aaa has shipped nothing yet (it ships later in that tick): RETURN_FAILED. At 3 its bolt line
    # has shipped 2: qty 3 is too many (FAIL), qty 2 makes the new lot L3, and the units count as returned, so the
    # next return of 1 fails. Unknown name and an item without a line fail. bbb then takes L1's last unit and L3's 2.
    spec = spec_of(features={"returns": {"mode": "KEEP", "excess": "FAIL"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=3
        ORDER at=0 name=aaa prio=1 lines=bolt:2,nut:1
        RECEIVE at=0 item=nut qty=1
        RETURN at=1 name=aaa item=bolt qty=1
        RETURN at=3 name=aaa item=bolt qty=3
        RETURN at=3 name=aaa item=bolt qty=2
        RETURN at=3 name=aaa item=bolt qty=1
        RETURN at=4 name=zzz item=bolt qty=1
        RETURN at=4 name=aaa item=gear qty=1
        ORDER at=4 name=bbb prio=1 lines=bolt:3
        END at=7
    """)
    assert out == [
        "0 RECEIVE L1 bolt 3", "0 PLACED aaa 3", "0 RECEIVE L2 nut 1", "0 ALLOC T1 aaa bolt 2 L1",
        "0 ALLOC T2 aaa nut 1 L2", "0 PICK P1 T1", "0 PICK P2 T2",
        "1 PICKED P1 T1", "1 PICKED P2 T2", "1 RETURN_FAILED aaa bolt", "1 SHIP aaa 3 0",
        "3 RETURN_FAILED aaa bolt", "3 RETURN aaa L3 bolt 2", "3 RETURN_FAILED aaa bolt",
        "4 RETURN_FAILED zzz bolt", "4 RETURN_FAILED aaa gear", "4 PLACED bbb 3", "4 ALLOC T3 bbb bolt 1 L1",
        "4 ALLOC T4 bbb bolt 2 L3", "4 PICK P1 T3", "4 PICK P2 T4",
        "5 PICKED P1 T3", "5 PICKED P2 T4", "5 SHIP bbb 3 0",
        "END 7", "ORDER aaa SHIPPED 3 3 1 0 2", "ORDER bbb SHIPPED 3 3 5 0 0", "ITEM bolt 0 0 0", "ITEM nut 0 0 0",
        "PICKER P1 2 2", "PICKER P2 2 2",
    ]


def test_replace_and_cut():
    # REPLACE, CUT, PARTIAL shipping. aaa ships 2 of 3 at 1. At 2 it returns 5, cut to its 2 shipped units: lot L2,
    # and as aaa is OPEN those 2 units are needed again (shipped 0, need 3), so it takes L2's 2 units at once and
    # ships them at 3 (rest 1). Its last unit comes at 4 and it ships at 5. At 6, aaa is SHIPPED: it returns 3 of 4
    # (CUT), which stay shipped and count as returned, so the return of 1 at 7 fails. Returned in all: 2 + 3.
    spec = spec_of(pickers=1, ship="PARTIAL", features={"returns": {"mode": "REPLACE", "excess": "CUT"}})
    out = run(spec, """
        RECEIVE at=0 item=cog qty=2
        ORDER at=0 name=aaa prio=1 lines=cog:3
        RETURN at=2 name=aaa item=cog qty=5
        RECEIVE at=4 item=cog qty=1
        RETURN at=6 name=aaa item=cog qty=4
        RETURN at=7 name=aaa item=cog qty=1
        END at=8
    """)
    assert out == [
        "0 RECEIVE L1 cog 2", "0 PLACED aaa 3", "0 ALLOC T1 aaa cog 2 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 SHIP aaa 2 1",
        "2 RETURN aaa L2 cog 2", "2 ALLOC T2 aaa cog 2 L2", "2 PICK P1 T2",
        "3 PICKED P1 T2", "3 SHIP aaa 2 1",
        "4 RECEIVE L3 cog 1", "4 ALLOC T3 aaa cog 1 L3", "4 PICK P1 T3",
        "5 PICKED P1 T3", "5 SHIP aaa 1 0",
        "6 RETURN aaa L4 cog 3",
        "7 RETURN_FAILED aaa cog",
        "END 8", "ORDER aaa SHIPPED 3 3 5 4 5", "ITEM cog 3 0 0", "PICKER P1 3 3",
    ]


def test_returns_smoke_and_witnesses():
    smoke(["returns", "cancel", "expiry", "kits", "subs"])
    found = witnessed_changes("returns")
    assert found.get("add", 0) >= 9, found
    assert found.get("A return of more units than the line can return", 0) >= 7, found
