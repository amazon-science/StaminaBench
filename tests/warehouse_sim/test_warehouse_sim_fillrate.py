"""Fill rates on hand-derived workloads."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    RECEIVE at=0 item=bolt qty=4
    RECEIVE at=0 item=gear qty=1
    ORDER at=0 name=aaa prio=1 lines=bolt:2,gear:2
    ORDER at=0 name=bbb prio=2 lines=bolt:2
    ORDER at=1 name=ccc prio=2 lines=nut:3
    END at=8
"""
# FIFO, PARTIAL fill and shipping, one picker, 1 pick tick. At 0 aaa takes 2 bolts (T1) and the only gear (T2), bbb 2
# bolts (T3). aaa ships its bolts at 1 and its gear at 2, and keeps a need of 1 gear; bbb ships at 3; ccc never gets a
# nut. Waits: aaa 8 (tally steps 0 to 7), bbb 0, ccc 7 (1 to 7).
EVENTS = ["0 RECEIVE L1 bolt 4", "0 RECEIVE L2 gear 1", "0 PLACED aaa 4", "0 PLACED bbb 2",
          "0 ALLOC T1 aaa bolt 2 L1", "0 ALLOC T2 aaa gear 1 L2", "0 ALLOC T3 bbb bolt 2 L1", "0 PICK P1 T1",
          "1 PICKED P1 T1", "1 PLACED ccc 3", "1 PICK P1 T2", "1 SHIP aaa 2 2",
          "2 PICKED P1 T2", "2 PICK P1 T3", "2 SHIP aaa 1 1",
          "3 PICKED P1 T3", "3 SHIP bbb 2 0"]
ITEMS = ["ITEM bolt 0 0 0", "ITEM gear 0 0 1", "ITEM nut 0 0 3", "PICKER P1 3 3"]
REPORT = ["END 8", "ORDER aaa OPEN 3 4 - 8", "ORDER bbb SHIPPED 2 2 3 0", "ORDER ccc OPEN 0 3 - 7"] + ITEMS


def fill(**params):
    return run(spec_of(pickers=1, ship="PARTIAL", features={"fillrate": params}), WORKLOAD)


def test_units_of_every_placed_order():
    # ALL: 3 + 2 + 0 = 5 shipped of 4 + 2 + 3 = 9 units: ⌊500 / 9⌋ = 55. Priority 1: aaa 3 of 4, 75. Priority 2: bbb
    # and ccc, 2 of 5, 40. No order of priority 3: 0 0 -.
    assert fill(measure="UNITS", scope="PLACED") == EVENTS + REPORT + [
        "FILL ALL 5 9 55", "FILL 1 3 4 75", "FILL 2 2 5 40", "FILL 3 0 0 -"]


def test_lines_and_orders():
    # LINES: aaa bolt 2 of 2 (filled), aaa gear 1 of 2, bbb bolt 2 of 2 (filled), ccc nut 0 of 3. ALL 2 of 4; priority
    # 1: 1 of 2; priority 2: 1 of 2.
    assert fill(measure="LINES", scope="PLACED") == EVENTS + REPORT + [
        "FILL ALL 2 4 50", "FILL 1 1 2 50", "FILL 2 1 2 50", "FILL 3 0 0 -"]
    # ORDERS: only bbb shipped all its units: ALL 1 of 3, ⌊100 / 3⌋ = 33; priority 1: 0 of 1.
    assert fill(measure="ORDERS", scope="PLACED") == EVENTS + REPORT + [
        "FILL ALL 1 3 33", "FILL 1 0 1 0", "FILL 2 1 2 50", "FILL 3 0 0 -"]


def test_only_terminated_orders():
    # ENDED: aaa and ccc have not terminated and do not count; bbb 2 of 2.
    assert fill(measure="UNITS", scope="ENDED") == EVENTS + REPORT + [
        "FILL ALL 2 2 100", "FILL 1 0 0 -", "FILL 2 2 2 100", "FILL 3 0 0 -"]


def test_groups_by_the_priority_at_the_end():
    # Aging every 3 by WAIT: ccc needs units in the tally steps 1, 2 and 3 and is promoted to 1 at 3 (after bbb ships).
    # bbb needs nothing in its tally steps and is never promoted. Priority 1 then holds aaa and ccc: 3 of 7, 42.
    spec = spec_of(pickers=1, ship="PARTIAL", features={"aging": {"every": 3, "clock": "WAIT", "reset": "PROMOTE"},
                                                         "fillrate": {"measure": "UNITS", "scope": "PLACED"}})
    assert run(spec, WORKLOAD) == EVENTS + ["3 PROMOTE ccc 1", "END 8", "ORDER aaa OPEN 3 4 - 8 1",
                                            "ORDER bbb SHIPPED 2 2 3 0 2", "ORDER ccc OPEN 0 3 - 7 1"] + ITEMS + [
        "FILL ALL 5 9 55", "FILL 1 3 7 42", "FILL 2 2 2 100", "FILL 3 0 0 -"]


def test_fillrate_smoke_and_witnesses():
    smoke(["fillrate", "cancel", "expiry", "breaks", "amend", "kits", "returns", "credit", "aging"])
    found = witnessed_changes("fillrate")
    assert found.get("add", 0) >= 7, found
    for key in ("The fill rates", "The orders of the fill rates are"):
        assert found.get(key, 0) >= 6, (key, found)
