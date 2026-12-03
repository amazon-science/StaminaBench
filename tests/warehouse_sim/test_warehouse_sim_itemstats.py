"""Item statistics: the FLOW lines of the report, derived by hand from the text of the section Item statistics."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes


def flows(out):
    return [line for line in out if line.startswith("FLOW ")]


WORKLOAD = """
    RECEIVE at=0 item=bolt qty=3
    RECEIVE at=0 item=nut qty=2
    ORDER at=0 name=aaa prio=1 lines=bolt:3,nut:1
    ORDER at=1 name=bbb prio=1 lines=nut:2
    END at=6
"""


def test_item_statistics_by_name_with_all_lots():
    # aaa takes 3 bolts (T1) and 1 nut (T2) at 0; bbb takes the last nut (T3) at 1 and needs one more. P1 picks T1,
    # T2, T3 at 1, 2, 3; aaa ships its 4 units at 2, bbb never ships under COMPLETE. bolt: received 3, allocated 3,
    # picked 3, shipped 3; nut: received 2, allocated 2, picked 2, shipped 1. Nothing is added or scrapped; each item
    # has 1 lot (ALL counts the emptied lots too).
    spec = spec_of(pickers=1, features={"itemstats": {"lots": "ALL", "order": "NAME"}})
    out = run(spec, WORKLOAD)
    assert flows(out) == ["FLOW bolt 3 0 3 3 3 0 1", "FLOW nut 2 0 2 2 1 0 1"]


def test_item_statistics_only_lots_with_units_on_hand():
    # The same run: both lots are empty at the end, so ONHAND counts no lot.
    spec = spec_of(pickers=1, features={"itemstats": {"lots": "ONHAND", "order": "NAME"}})
    assert flows(run(spec, WORKLOAD)) == ["FLOW bolt 3 0 3 3 3 0 0", "FLOW nut 2 0 2 2 1 0 0"]


def test_scrapped_units_by_every_cause_ordered_by_shipped_units():
    # aaa takes 3 nuts (T1, picked at 1; ships at 1), bbb 2 bolts (T2, picked at 2). DAMAGE at 1 loses 1 of the 2
    # free nuts of L2. bbb is cancelled at 2 after T2 was picked: its line scraps the 2 picked bolts. L1 expires at
    # 3 with its 2 free bolts. bolt: received 4, allocated 2, picked 2, shipped 0, scrapped 2 + 2 = 4, and L1 is
    # empty. nut: received 5, allocated 3, picked 3, shipped 3, scrapped 1, and L2 keeps 1 unit. By shipped units:
    # nut (3) before bolt (0).
    spec = spec_of(pickers=1, features={"cancel": {"picking": "FINISH", "restock": "SCRAP"},
                                        "expiry": {"waiting": "KEEP"},
                                        "damage": {"short": "CUT", "drop": "NEWEST"},
                                        "itemstats": {"lots": "ONHAND", "order": "SHIPPED"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=4 exp=3
        RECEIVE at=0 item=nut qty=5
        ORDER at=0 name=aaa prio=1 lines=nut:3
        ORDER at=0 name=bbb prio=1 lines=bolt:2
        DAMAGE at=1 lot=2 qty=1
        CANCEL at=2 name=bbb
        END at=6
    """)
    assert "1 DAMAGED L2 1" in out and "3 EXPIRE L1 2" in out
    assert flows(out) == ["FLOW nut 5 0 3 3 3 1 1", "FLOW bolt 4 0 2 2 0 4 0"]


def test_added_units_of_restocked_and_returned_lots():
    # aaa takes 2 gears (T1, picked at 1, ships at 1 under PARTIAL); bbb takes 2 gears (T2, picked at 2) and needs a
    # pin that no lot holds. bbb is cancelled at 2, after T2 was picked: its 2 picked gears become L2 (RESTOCK). At 4
    # aaa returns 1 gear: L3. gear: received 5, added 2 + 1 = 3, allocated 4, picked 4, shipped 2 (aaa's returned
    # unit stays shipped with KEEP), 3 lots. pin: a line per item of the ITEM lines, all 0.
    spec = spec_of(pickers=1, ship="PARTIAL",
                   features={"cancel": {"picking": "FINISH", "restock": "NEW"},
                             "returns": {"mode": "KEEP", "excess": "FAIL"},
                             "itemstats": {"lots": "ALL", "order": "NAME"}})
    out = run(spec, """
        RECEIVE at=0 item=gear qty=5
        ORDER at=0 name=aaa prio=1 lines=gear:2
        ORDER at=0 name=bbb prio=1 lines=gear:2,pin:1
        CANCEL at=2 name=bbb
        RETURN at=4 name=aaa item=gear qty=1
        END at=7
    """)
    assert "2 RESTOCK L2 gear 2" in out and "4 RETURN aaa L3 gear 1" in out
    assert flows(out) == ["FLOW gear 5 3 4 4 2 0 3", "FLOW pin 0 0 0 0 0 0 0"]


def test_found_units_are_added():
    # P1 picks T1 (2 bolts) at 0-1 and then stays idle: at the end of the picking steps of 1 and 2 its idle count
    # is 1, then 2, so it begins a sweep at 2, which ends at 4 (2 ticks): it finds a bolt for L1, the bolt lot with
    # the most units on hand. bolt: received 3, added 1, allocated 2, picked 2, shipped 2, and L1 has 2 units.
    spec = spec_of(pickers=1, features={"idlework": {"after": 2, "ticks": 2, "find": "MOST", "stop": "FINISH"},
                                        "itemstats": {"lots": "ONHAND", "order": "NAME"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=3
        ORDER at=0 name=aaa prio=1 lines=bolt:2
        END at=6
    """)
    assert "2 SWEEP P1" in out and "4 FOUND P1 L1" in out
    assert flows(out) == ["FLOW bolt 3 1 2 2 2 0 1"]


def test_itemstats_smoke_and_witnesses():
    smoke(["itemstats", "cancel", "expiry", "breaks", "returns", "damage", "quarantine", "idlework", "capacity",
           "reorder", "subs"])
    found = witnessed_changes("itemstats")
    assert found.get("add", 0) >= 8, found
    for key in ("The lots field of the `FLOW` lines", "The `FLOW` lines of the report"):
        assert found.get(key, 0) >= 7, (key, found)
