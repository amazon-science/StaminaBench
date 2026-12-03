"""Kits on hand-derived workloads."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_inline_together_and_a_kit_defined_late():
    # box = bolt:2,nut:1 (KIT box 3). INLINE: nut:1 makes the line nut 1, box:2 adds bolt 4 (new line) and nut 2
    # (nut 3), gear:3 makes the line gear 3: 10 units. Its part lines are nut and bolt. bbb's crate:1 is an ordinary
    # line, as crate is not a kit yet; ccc's crate:2 becomes gear 2. TOGETHER under PARTIAL: aaa ships nothing at 1
    # while its nut line still needs 1 unit; at 4 its part lines are picked in full and it ships the 7 picked units.
    # The ITEM lines: bolt, crate (named by bbb), gear and nut; box is not named.
    spec = spec_of(ship="PARTIAL", features={"kits": {"ship": "TOGETHER", "place": "INLINE"}})
    out = run(spec, """
        KIT at=0 item=box parts=bolt:2,nut:1
        RECEIVE at=0 item=bolt qty=4
        RECEIVE at=0 item=nut qty=2
        ORDER at=0 name=aaa prio=1 lines=nut:1,box:2,gear:3
        ORDER at=1 name=bbb prio=1 lines=crate:1
        KIT at=2 item=crate parts=gear:1
        ORDER at=2 name=ccc prio=1 lines=crate:2
        RECEIVE at=3 item=nut qty=1
        END at=8
    """)
    assert out == [
        "0 KIT box 3", "0 RECEIVE L1 bolt 4", "0 RECEIVE L2 nut 2", "0 PLACED aaa 10", "0 ALLOC T1 aaa nut 2 L2",
        "0 ALLOC T2 aaa bolt 4 L1", "0 PICK P1 T1", "0 PICK P2 T2",
        "1 PICKED P1 T1", "1 PICKED P2 T2", "1 PLACED bbb 1",
        "2 KIT crate 1", "2 PLACED ccc 2",
        "3 RECEIVE L3 nut 1", "3 ALLOC T3 aaa nut 1 L3", "3 PICK P1 T3",
        "4 PICKED P1 T3", "4 SHIP aaa 7 3",
        "END 8", "ORDER aaa OPEN 7 10 - 8 2", "ORDER bbb OPEN 0 1 - 7 0", "ORDER ccc OPEN 0 2 - 6 2",
        "ITEM bolt 0 0 0", "ITEM crate 0 0 1", "ITEM gear 0 0 5", "ITEM nut 0 0 0", "PICKER P1 2 2", "PICKER P2 1 1",
    ]


def test_last_and_redefinition():
    # LAST: aaa's ordinary lines first (nut 1, gear 3), then box:2 adds nut 2 (nut 3) and bolt 4 (new, last).
    # box is defined again at 1 as gear:1 (KIT box 1): bbb's box:1 comes after its bolt:1, so its lines are bolt 1,
    # gear 1. aaa keeps its lines.
    spec = spec_of(pickers=3, features={"kits": {"ship": "APART", "place": "LAST"}})
    out = run(spec, """
        KIT at=0 item=box parts=bolt:2,nut:1
        RECEIVE at=0 item=bolt qty=9
        RECEIVE at=0 item=nut qty=9
        RECEIVE at=0 item=gear qty=9
        ORDER at=0 name=aaa prio=1 lines=nut:1,box:2,gear:3
        KIT at=1 item=box parts=gear:1
        ORDER at=1 name=bbb prio=1 lines=box:1,bolt:1
        END at=5
    """)
    assert out == [
        "0 KIT box 3", "0 RECEIVE L1 bolt 9", "0 RECEIVE L2 nut 9", "0 RECEIVE L3 gear 9", "0 PLACED aaa 10",
        "0 ALLOC T1 aaa nut 3 L2", "0 ALLOC T2 aaa gear 3 L3", "0 ALLOC T3 aaa bolt 4 L1",
        "0 PICK P1 T1", "0 PICK P2 T2", "0 PICK P3 T3",
        "1 PICKED P1 T1", "1 PICKED P2 T2", "1 PICKED P3 T3", "1 KIT box 1", "1 PLACED bbb 2",
        "1 ALLOC T4 bbb bolt 1 L1", "1 ALLOC T5 bbb gear 1 L3", "1 PICK P1 T4", "1 PICK P2 T5", "1 SHIP aaa 10 0",
        "2 PICKED P1 T4", "2 PICKED P2 T5", "2 SHIP bbb 2 0",
        "END 5", "ORDER aaa SHIPPED 10 10 1 0 2", "ORDER bbb SHIPPED 2 2 2 0 1",
        "ITEM bolt 4 0 0", "ITEM gear 5 0 0", "ITEM nut 6 0 0",
        "PICKER P1 2 2", "PICKER P2 2 2", "PICKER P3 1 1",
    ]


def test_kits_smoke_and_witnesses():
    smoke(["kits", "returns", "subs", "cancel"])
    found = witnessed_changes("kits")
    assert found.get("add", 0) >= 9, found
