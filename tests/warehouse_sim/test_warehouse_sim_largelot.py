"""Largelot: the lot policy LARGE, on hand-derived workloads."""

from staminabench.benchmarks.warehouse_sim.describe import describe_spec
from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes


def large_spec(when="TAKE", ties="OLDEST", pickers=2, **features):
    return spec_of(pickers=pickers, lots="LARGE", features={**features, "largelot": {"when": when, "ties": ties}})


WORKLOAD = """
    RECEIVE at=0 item=pin qty=4
    RECEIVE at=0 item=pin qty=6
    RECEIVE at=0 item=pin qty=5
    ORDER at=0 name=aaa prio=1 lines=pin:3
    ORDER at=0 name=bbb prio=1 lines=pin:4
    END at=3
"""


def test_most_free_units_when_the_line_takes():
    # TAKE: aaa (need 3) ranks L2 (6), L3 (5), L1 (4) and takes 3 from L2, which keeps 3 free. bbb (need 4) ranks the
    # lots when it begins: L3 (5), L1 (4), L2 (3), and takes 4 from L3. Two pickers pick T1 and T2 at tick 0.
    assert run(large_spec(), WORKLOAD) == [
        "0 RECEIVE L1 pin 4", "0 RECEIVE L2 pin 6", "0 RECEIVE L3 pin 5", "0 PLACED aaa 3", "0 PLACED bbb 4",
        "0 ALLOC T1 aaa pin 3 L2", "0 ALLOC T2 bbb pin 4 L3", "0 PICK P1 T1", "0 PICK P2 T2",
        "1 PICKED P1 T1", "1 PICKED P2 T2", "1 SHIP aaa 3 0", "1 SHIP bbb 4 0",
        "END 3", "ORDER aaa SHIPPED 3 3 1 0", "ORDER bbb SHIPPED 4 4 1 0", "ITEM pin 8 0 0", "PICKER P1 1 1",
        "PICKER P2 1 1",
    ]


def test_most_free_units_at_the_start_of_the_step():
    # STEP: the order of the whole step is L2 (6), L3 (5), L1 (4), the free units before the first order. aaa takes 3
    # from L2; bbb takes the 3 units left in L2, then 1 from L3. T3 waits until P1 is idle again at tick 1, and bbb
    # ships once it is picked, at tick 2.
    assert run(large_spec(when="STEP"), WORKLOAD) == [
        "0 RECEIVE L1 pin 4", "0 RECEIVE L2 pin 6", "0 RECEIVE L3 pin 5", "0 PLACED aaa 3", "0 PLACED bbb 4",
        "0 ALLOC T1 aaa pin 3 L2", "0 ALLOC T2 bbb pin 3 L2", "0 ALLOC T3 bbb pin 1 L3", "0 PICK P1 T1",
        "0 PICK P2 T2",
        "1 PICKED P1 T1", "1 PICKED P2 T2", "1 PICK P1 T3", "1 SHIP aaa 3 0",
        "2 PICKED P1 T3", "2 SHIP bbb 4 0",
        "END 3", "ORDER aaa SHIPPED 3 3 1 0", "ORDER bbb SHIPPED 4 4 2 0", "ITEM pin 8 0 0", "PICKER P1 2 2",
        "PICKER P2 1 1",
    ]


def test_ties_by_number():
    # L1 and L2 have 4 free units each: OLDEST takes L1, NEWEST takes L2.
    workload = """
        RECEIVE at=0 item=pin qty=4
        RECEIVE at=0 item=pin qty=4
        ORDER at=0 name=aaa prio=1 lines=pin:2
        END at=2
    """
    for ties, lot in (("OLDEST", "L1"), ("NEWEST", "L2")):
        assert run(large_spec(when="STEP", ties=ties), workload) == [
            "0 RECEIVE L1 pin 4", "0 RECEIVE L2 pin 4", "0 PLACED aaa 2", f"0 ALLOC T1 aaa pin 2 {lot}",
            "0 PICK P1 T1", "1 PICKED P1 T1", "1 SHIP aaa 2 0",
            "END 2", "ORDER aaa SHIPPED 2 2 1 0", "ITEM pin 6 0 0", "PICKER P1 1 1", "PICKER P2 0 0",
        ]


SAFETY_WORKLOAD = """
    RECEIVE at=0 item=pin qty=5
    RECEIVE at=0 item=pin qty=4
    ORDER at=0 name=aaa prio=3 lines=pin:6
    END at=3
"""
SAFETY = {"keep": 2, "protect": "P3", "split": "FIRST"}


def test_safety_split_ranks_the_lots_anew_under_take():
    # aaa is protected (priority 3), with a reserve of 2. Tick 0: the take ranks L1 (5), L2 (4). L1 offers 5 - 2 = 3
    # (it is first and holds the reserve): T1 takes 3, and L1 keeps 2 free. For L2 the split is made anew, ranked by
    # the free units now: L2 (4), L1 (2): L2 holds the reserve and offers 2: T2 takes 2, and 1 unit stays needed
    # (wait 1). Tick 1: after T1 and T2 are picked, L1 and L2 have 2 free each; the tie goes to L1, which holds the
    # reserve, and L2 offers 2: T3 takes 1 from L2. aaa ships once T3 is picked, at tick 2.
    assert run(large_spec(safety=SAFETY), SAFETY_WORKLOAD) == [
        "0 RECEIVE L1 pin 5", "0 RECEIVE L2 pin 4", "0 PLACED aaa 6", "0 ALLOC T1 aaa pin 3 L1",
        "0 ALLOC T2 aaa pin 2 L2", "0 PICK P1 T1", "0 PICK P2 T2",
        "1 PICKED P1 T1", "1 PICKED P2 T2", "1 ALLOC T3 aaa pin 1 L2", "1 PICK P1 T3",
        "2 PICKED P1 T3", "2 SHIP aaa 6 0",
        "END 3", "ORDER aaa SHIPPED 6 6 2 1", "ITEM pin 3 0 0", "PICKER P1 2 2", "PICKER P2 1 1",
    ]


def test_safety_split_keeps_the_order_of_the_step_under_step():
    # STEP: the order is L1 (5), L2 (4) for the whole step, also for the split. L1 offers 3: T1 takes 3. Then L1, with
    # 2 free units left, still comes first and holds the reserve, so L2 offers its 4 free units: T2 takes 3.
    assert run(large_spec(when="STEP", safety=SAFETY), SAFETY_WORKLOAD) == [
        "0 RECEIVE L1 pin 5", "0 RECEIVE L2 pin 4", "0 PLACED aaa 6", "0 ALLOC T1 aaa pin 3 L1",
        "0 ALLOC T2 aaa pin 3 L2", "0 PICK P1 T1", "0 PICK P2 T2",
        "1 PICKED P1 T1", "1 PICKED P2 T2", "1 SHIP aaa 6 0",
        "END 3", "ORDER aaa SHIPPED 6 6 1 0", "ITEM pin 3 0 0", "PICKER P1 1 1", "PICKER P2 1 1",
    ]


def test_safety_split_anew_can_give_more_than_the_offers_at_the_start():
    # aaa is protected, with a reserve of 3 held by the last lots (LAST); 2 units of L1 are held for bbb. The take
    # ranks L1 (3) before L2 (3) by number. L2 holds the whole reserve and offers 0; L1 offers 3 - 2 = 1, held for
    # bbb. So the offers add up to 1 when the line begins. T1 takes 1 from L1. For L2 the split is made anew: L2 (3)
    # now comes before L1 (2), so L1 holds 2 of the reserve and L2 1, and L2 offers 2: T2 takes 2, and aaa has its
    # need of 3, more than the 1 offered at the start.
    spec = large_spec(pickers=1, safety={"keep": 3, "protect": "P3", "split": "LAST"},
                      reserve={"hold": 8, "short": "PART", "split": "FIRST"})
    assert run(spec, """
        RECEIVE at=0 item=pin qty=3
        RECEIVE at=0 item=pin qty=3
        RESERVE at=0 item=pin qty=2 for=bbb
        ORDER at=0 name=aaa prio=3 lines=pin:3
        END at=4
    """) == [
        "0 RECEIVE L1 pin 3", "0 RECEIVE L2 pin 3", "0 RESERVED bbb pin 2", "0 PLACED aaa 3",
        "0 ALLOC T1 aaa pin 1 L1", "0 ALLOC T2 aaa pin 2 L2", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 PICK P1 T2", "2 PICKED P1 T2", "2 SHIP aaa 3 0",
        "END 4", "ORDER aaa SHIPPED 3 3 2 0", "ITEM pin 3 0 0 2", "PICKER P1 2 2",
    ]
    assert "it can take more units than the sum of the offers when it began, or fewer" in describe_spec(spec)


def test_safety_split_anew_can_leave_a_line_short_under_line():
    # LINE: the take ranks L2 (5) before L1 (3), and L2 holds the reserve of 3 (FIRST): L2 offers 2 and L1 3, so aaa
    # can take its whole need of 5. T1 takes 2 from L2. For L1 the split is made anew: L1 (3) and L2 (3) tie, and L1
    # comes first by number, so it holds the reserve and offers 0. aaa ends tick 0 with 2 units, and 3 stay needed.
    # At 1, L2 offers 3, and T2 takes them.
    spec = spec_of(pickers=1, lots="LARGE", fill="LINE", features={
        "safety": {"keep": 3, "protect": "P3", "split": "FIRST"}, "largelot": {"when": "TAKE", "ties": "OLDEST"}})
    assert run(spec, """
        RECEIVE at=0 item=pin qty=3
        RECEIVE at=0 item=pin qty=5
        ORDER at=0 name=aaa prio=3 lines=pin:5
        END at=4
    """) == [
        "0 RECEIVE L1 pin 3", "0 RECEIVE L2 pin 5", "0 PLACED aaa 5", "0 ALLOC T1 aaa pin 2 L2", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 ALLOC T2 aaa pin 3 L2", "1 PICK P1 T2", "2 PICKED P1 T2", "2 SHIP aaa 5 0",
        "END 4", "ORDER aaa SHIPPED 5 5 2 1", "ITEM pin 3 0 0", "PICKER P1 2 2",
    ]
    assert "so that it can end with fewer units than it was to take" in describe_spec(spec)


def test_largelot_smoke_and_witnesses():
    smoke(["largelot", "subs", "safety", "reserve", "nomix", "caps", "splitpick"], n_specs=8, n_workloads=10)
    found = witnessed_changes("largelot")
    assert found.get("add", 0) >= 8, found
    assert found.get("The lot policy `LARGE`", 0) >= 7, found
    assert found.get("Under the lot policy `LARGE`, lots with equally many units are", 0) >= 6, found
