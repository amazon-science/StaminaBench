"""Fitlot: the lot policy FIT, on hand-derived workloads."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes


def fit_spec(choice="BEST", short="SPLIT", pickers=1, **features):
    return spec_of(pickers=pickers, lots="FIT", features={**features, "fitlot": {"choice": choice, "short": short}})


WORKLOAD = """
    RECEIVE at=0 item=pin qty=6
    RECEIVE at=0 item=pin qty=3
    RECEIVE at=0 item=pin qty=4
    ORDER at=0 name=aaa prio=1 lines=pin:3
    ORDER at=0 name=bbb prio=1 lines=pin:7
    RECEIVE at=2 item=pin qty=8
    END at=4
"""


def test_best_fit_then_most_free_units_first():
    # aaa (need 3): L1 (6), L2 (3) and L3 (4) fit; BEST takes the fewest free units, L2, alone. bbb (need 7): no lot
    # fits (L1 6, L3 4), so SPLIT takes from the most free units first: 6 from L1, then 1 from L3.
    assert run(fit_spec(pickers=2), WORKLOAD) == [
        "0 RECEIVE L1 pin 6", "0 RECEIVE L2 pin 3", "0 RECEIVE L3 pin 4", "0 PLACED aaa 3", "0 PLACED bbb 7",
        "0 ALLOC T1 aaa pin 3 L2", "0 ALLOC T2 bbb pin 6 L1", "0 ALLOC T3 bbb pin 1 L3", "0 PICK P1 T1",
        "0 PICK P2 T2",
        "1 PICKED P1 T1", "1 PICKED P2 T2", "1 PICK P1 T3", "1 SHIP aaa 3 0",
        "2 PICKED P1 T3", "2 RECEIVE L4 pin 8", "2 SHIP bbb 7 0",
        "END 4", "ORDER aaa SHIPPED 3 3 1 0", "ORDER bbb SHIPPED 7 7 2 0", "ITEM pin 11 0 0", "PICKER P1 2 2",
        "PICKER P2 1 1",
    ]


def test_first_fit_by_number_and_ties_of_the_rest():
    # FIRST: aaa takes the fitting lot with the smallest number, L1, which keeps 3 free. bbb (need 7): L3 (4), then
    # L1 and L2 with 3 each, by number: 4 from L3 and 3 from L1.
    assert run(fit_spec(choice="FIRST", pickers=2), WORKLOAD) == [
        "0 RECEIVE L1 pin 6", "0 RECEIVE L2 pin 3", "0 RECEIVE L3 pin 4", "0 PLACED aaa 3", "0 PLACED bbb 7",
        "0 ALLOC T1 aaa pin 3 L1", "0 ALLOC T2 bbb pin 4 L3", "0 ALLOC T3 bbb pin 3 L1", "0 PICK P1 T1",
        "0 PICK P2 T2",
        "1 PICKED P1 T1", "1 PICKED P2 T2", "1 PICK P1 T3", "1 SHIP aaa 3 0",
        "2 PICKED P1 T3", "2 RECEIVE L4 pin 8", "2 SHIP bbb 7 0",
        "END 4", "ORDER aaa SHIPPED 3 3 1 0", "ORDER bbb SHIPPED 7 7 2 0", "ITEM pin 11 0 0", "PICKER P1 2 2",
        "PICKER P2 1 1",
    ]


def test_wait_for_a_lot_that_fits():
    # WAIT: bbb (need 7) finds no lot that fits at ticks 0 and 1 and takes nothing (wait 2). At tick 2, L4 (8) fits
    # and bbb takes its 7 units from it alone. Only P1 works: P2 never finds a task when P1 is idle first.
    assert run(fit_spec(short="WAIT", pickers=2), WORKLOAD) == [
        "0 RECEIVE L1 pin 6", "0 RECEIVE L2 pin 3", "0 RECEIVE L3 pin 4", "0 PLACED aaa 3", "0 PLACED bbb 7",
        "0 ALLOC T1 aaa pin 3 L2", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 SHIP aaa 3 0",
        "2 RECEIVE L4 pin 8", "2 ALLOC T2 bbb pin 7 L4", "2 PICK P1 T2",
        "3 PICKED P1 T2", "3 SHIP bbb 7 0",
        "END 4", "ORDER aaa SHIPPED 3 3 1 0", "ORDER bbb SHIPPED 7 7 3 2", "ITEM pin 11 0 0", "PICKER P1 2 2",
        "PICKER P2 0 0",
    ]


def test_a_lot_of_a_substitute_that_fits_is_taken_alone():
    # AFTER: the line of pin ranks its own lot L1 (2, does not fit 3), then the lots of nut by this rule: L3 (3) and
    # L2 (5) fit, L3 first. The first lot that fits is L3: aaa takes its 3 units from it alone.
    spec = fit_spec(subs={"order": "AFTER", "way": "ONE"})
    out = run(spec, """
        RECEIVE at=0 item=pin qty=2
        RECEIVE at=0 item=nut qty=5
        RECEIVE at=0 item=nut qty=3
        SUB at=0 item=pin with=nut
        ORDER at=0 name=aaa prio=1 lines=pin:3
        END at=3
    """)
    assert out == [
        "0 RECEIVE L1 pin 2", "0 RECEIVE L2 nut 5", "0 RECEIVE L3 nut 3", "0 SUB pin nut", "0 PLACED aaa 3",
        "0 ALLOC T1 aaa nut 3 L3", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 SHIP aaa 3 0",
        "END 3", "ORDER aaa SHIPPED 3 3 1 0", "ITEM nut 5 0 0 3", "ITEM pin 2 0 0 0", "PICKER P1 1 1",
    ]


def test_a_fitting_lot_that_holds_units_for_a_reservation():
    # RESERVE holds 2 units of L1 for zzz (lots in number order). aaa (need 3): L1 (3 free) and L2 (5) fit, and L1
    # comes first, so aaa may take units only from L1, which offers 3 - 2 = 1: T1 takes 1. At ticks 1 and 2, aaa (need
    # 2) still ranks L1 (2 free, all held) first and takes nothing. The hold ends at tick 3 (EXPIRED_RESERVE in the
    # completion step); then L1 offers its 2 units: T2. Wait 3 (tally of ticks 0, 1 and 2).
    spec = fit_spec(reserve={"hold": 3, "short": "PART", "split": "FIRST"})
    out = run(spec, """
        RECEIVE at=0 item=pin qty=3
        RECEIVE at=0 item=pin qty=5
        RESERVE at=0 item=pin qty=2 for=zzz
        ORDER at=0 name=aaa prio=1 lines=pin:3
        END at=6
    """)
    assert out == [
        "0 RECEIVE L1 pin 3", "0 RECEIVE L2 pin 5", "0 RESERVED zzz pin 2", "0 PLACED aaa 3",
        "0 ALLOC T1 aaa pin 1 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1",
        "3 EXPIRED_RESERVE zzz pin 2", "3 ALLOC T2 aaa pin 2 L1", "3 PICK P1 T2",
        "4 PICKED P1 T2", "4 SHIP aaa 3 0",
        "END 6", "ORDER aaa SHIPPED 3 3 4 3", "ITEM pin 5 0 0 0", "PICKER P1 2 2",
    ]


def test_single_lot_chosen_first_then_wait():
    # nomix ONE: aaa (need 4): no lot fits, the first lot in this order is L2 (3, the most free units); it does not
    # fit, so under WAIT aaa takes nothing. bbb (need 2): L1 (2) and L2 (3) fit, L1 first; it fits: T1. Under SPLIT
    # aaa takes the 3 units of its chosen lot L2, and bbb then takes L1.
    workload = """
        RECEIVE at=0 item=pin qty=2
        RECEIVE at=0 item=pin qty=3
        ORDER at=0 name=aaa prio=1 lines=pin:4
        ORDER at=0 name=bbb prio=1 lines=pin:2
        END at=3
    """
    nomix = {"mode": "ONE", "short": "MOST"}
    assert run(fit_spec(short="WAIT", nomix=nomix), workload) == [
        "0 RECEIVE L1 pin 2", "0 RECEIVE L2 pin 3", "0 PLACED aaa 4", "0 PLACED bbb 2", "0 ALLOC T1 bbb pin 2 L1",
        "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 SHIP bbb 2 0",
        "END 3", "ORDER aaa OPEN 0 4 - 3", "ORDER bbb SHIPPED 2 2 1 0", "ITEM pin 3 0 4", "PICKER P1 1 1",
    ]
    assert run(fit_spec(short="SPLIT", nomix=nomix), workload) == [
        "0 RECEIVE L1 pin 2", "0 RECEIVE L2 pin 3", "0 PLACED aaa 4", "0 PLACED bbb 2", "0 ALLOC T1 aaa pin 3 L2",
        "0 ALLOC T2 bbb pin 2 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 PICK P1 T2",
        "2 PICKED P1 T2", "2 SHIP bbb 2 0",
        "END 3", "ORDER aaa OPEN 0 4 - 3", "ORDER bbb SHIPPED 2 2 2 0", "ITEM pin 0 0 1", "PICKER P1 2 2",
    ]


def test_fit_by_whole_need_under_caps():
    # Cap 2: aaa (need 4) has a target of 2, but a lot fits by the whole need: only L2 (4) fits, so T1 takes 2 from
    # L2. At tick 1 (need 2), L1 (2) and L2 (2) fit, tie by number: T2 takes 2 from L1. Capped once (tick 0).
    spec = fit_spec(caps={"cap": 2, "per": "ORDER", "scope": "STEP"})
    out = run(spec, """
        RECEIVE at=0 item=pin qty=2
        RECEIVE at=0 item=pin qty=4
        ORDER at=0 name=aaa prio=1 lines=pin:4
        END at=4
    """)
    assert out == [
        "0 RECEIVE L1 pin 2", "0 RECEIVE L2 pin 4", "0 PLACED aaa 4", "0 ALLOC T1 aaa pin 2 L2", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 ALLOC T2 aaa pin 2 L1", "1 PICK P1 T2",
        "2 PICKED P1 T2", "2 SHIP aaa 4 0",
        "END 4", "ORDER aaa SHIPPED 4 4 2 1 1", "ITEM pin 2 0 0", "PICKER P1 2 2",
    ]


def test_safety_split_ranks_with_the_need_at_the_moment():
    # aaa (priority 3, need 8) is protected, reserve 1. No lot fits 8: the take ranks L1 (5), L2 (4), L3 (2). L1: the
    # split ranks L1 first, which holds the reserve and offers 4: T1. L2: the need is now 4, so the split ranks L2
    # (fits), then L3 (2), L1 (1): L2 holds the reserve and offers 3: T2. L3: the need is 1, every lot fits, BEST
    # ranks L1 (1), L2 (1), L3 (2): L1 holds the reserve, L3 offers 2 and T3 takes 1.
    spec = fit_spec(pickers=3, safety={"keep": 1, "protect": "P3", "split": "FIRST"})
    out = run(spec, """
        RECEIVE at=0 item=pin qty=5
        RECEIVE at=0 item=pin qty=4
        RECEIVE at=0 item=pin qty=2
        ORDER at=0 name=aaa prio=3 lines=pin:8
        END at=3
    """)
    assert out == [
        "0 RECEIVE L1 pin 5", "0 RECEIVE L2 pin 4", "0 RECEIVE L3 pin 2", "0 PLACED aaa 8",
        "0 ALLOC T1 aaa pin 4 L1", "0 ALLOC T2 aaa pin 3 L2", "0 ALLOC T3 aaa pin 1 L3", "0 PICK P1 T1",
        "0 PICK P2 T2", "0 PICK P3 T3",
        "1 PICKED P1 T1", "1 PICKED P2 T2", "1 PICKED P3 T3", "1 SHIP aaa 8 0",
        "END 3", "ORDER aaa SHIPPED 8 8 1 0", "ITEM pin 3 0 0", "PICKER P1 1 1", "PICKER P2 1 1", "PICKER P3 1 1",
    ]


def test_fitlot_smoke_and_witnesses():
    smoke(["fitlot", "subs", "safety", "reserve", "nomix", "caps", "noskip", "splitpick"], n_specs=8, n_workloads=10)
    found = witnessed_changes("fitlot")
    assert found.get("add", 0) >= 8, found
    assert found.get("The lot policy `FIT`", 0) >= 7, found
    assert found.get("Under the lot policy `FIT`, a line that no lot fits", 0) >= 7, found
