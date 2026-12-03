"""Wait histograms on hand-derived workloads."""

from test_warehouse_sim_fillrate import EVENTS, REPORT, WORKLOAD
from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes

# The workload of the fill-rate tests: aaa (placed at 0) is OPEN at the end with wait 8, bbb (placed at 0) ships at 3
# with wait 0, ccc (placed at 1) is OPEN with wait 7; the run ends at 8.


def hist(**params):
    return run(spec_of(pickers=1, ship="PARTIAL", features={"histogram": params}), WORKLOAD)


def test_report_waits_in_buckets_of_three():
    # Waits 8, 0, 7; the largest, 8, is in bucket 2 (6 to 8). Bucket 0 (0 to 2): bbb, ⌊100 / 3⌋ = 33. Bucket 1 (3 to
    # 5): none. Bucket 2: aaa and ccc, 66.
    assert hist(width=3, wait="REPORT", count="EACH") == EVENTS + REPORT + [
        "HIST 0 2 1 33", "HIST 3 5 0 0", "HIST 6 8 2 66"]


def test_spans_counted_up_to_each_bucket():
    # SPAN: aaa 8 - 0 = 8 (not terminated: the end minus its placing), bbb 3 - 0 = 3, ccc 8 - 1 = 7. Width 2, UPTO:
    # at most 1: none; at most 3: bbb; at most 5: bbb; at most 7: bbb and ccc; at most 9: all three.
    assert hist(width=2, wait="SPAN", count="UPTO") == EVENTS + REPORT + [
        "HIST 0 1 0 0", "HIST 2 3 1 33", "HIST 4 5 1 33", "HIST 6 7 2 66", "HIST 8 9 3 100"]
    # Width 4, EACH: 3 in 0 to 3, 7 in 4 to 7, 8 in 8 to 11.
    assert hist(width=4, wait="SPAN", count="EACH") == EVENTS + REPORT + [
        "HIST 0 3 1 33", "HIST 4 7 1 33", "HIST 8 11 1 33"]


def test_ticks_to_the_first_shipment():
    # SHIP: aaa first ships at 1 (1 - 0 = 1), bbb at 3 (3 - 0 = 3); ccc never ships: the end minus its placing, 8 - 1 =
    # 7. Width 3, EACH: one order in each of the buckets 0 to 2, 3 to 5 and 6 to 8.
    assert hist(width=3, wait="SHIP", count="EACH") == EVENTS + REPORT + [
        "HIST 0 2 1 33", "HIST 3 5 1 33", "HIST 6 8 1 33"]


def test_no_order_no_line():
    spec = spec_of(pickers=1, features={"histogram": {"width": 2, "wait": "REPORT", "count": "EACH"}})
    assert run(spec, """
        RECEIVE at=0 item=bolt qty=1
        END at=3
    """) == ["0 RECEIVE L1 bolt 1", "END 3", "ITEM bolt 1 0 0", "PICKER P1 0 0"]


def test_rejected_orders_are_not_placed():
    # Credit REJECT with limit 6: ddd (7 units) is rejected and has no wait; eee (placed at 0, never gets a bolt) waits
    # 4. Width 2: buckets 0 to 2, eee in bucket 2 (4 to 5), 100 percent of the one placed order.
    spec = spec_of(pickers=1, features={"credit": {"mode": "REJECT", "limit": 6},
                                        "histogram": {"width": 2, "wait": "REPORT", "count": "EACH"}})
    out = run(spec, """
        ORDER at=0 name=ddd prio=1 lines=bolt:7 cust=acme
        ORDER at=0 name=eee prio=1 lines=bolt:1 cust=acme
        END at=4
    """)
    assert out[-3:] == ["HIST 0 1 0 0", "HIST 2 3 0 0", "HIST 4 5 1 100"], out


def test_histogram_smoke_and_witnesses():
    smoke(["histogram", "cancel", "expiry", "breaks", "holds", "credit", "due"])
    found = witnessed_changes("histogram")
    assert found.get("add", 0) >= 7, found
    for key in ("Each bucket of the wait histogram", "The wait histogram", "A line of the wait histogram"):
        assert found.get(key, 0) >= 6, (key, found)
