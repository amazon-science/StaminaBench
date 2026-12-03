"""Hand-derived tests of rules where two features meet: the pools of Pro-rata and the turns of ROUND under Quotas and
`FIT`, the reports of a run with recalls, merges, expected lots, stale tasks and outages, and a few more pairs, such as
amends with drop shipping and consolidation with docks. Each expected output follows from the rendered texts, as the
comments derive it."""

from warehouse_sim_helpers import run, spec_of

PRORATA = {"rest": "NUMBER", "tiers": "ALL"}
ITEMSTATS = {"lots": "ALL", "order": "NAME"}
TASKLOG = {"order": "NUMBER", "times": "TICK"}


def events(out):
    return out[:next(k for k, line in enumerate(out) if line.startswith("END "))]


def lines_of(out, head):
    return [line for line in out if line.startswith(head + " ")]


# The pool of Pro-rata counts every lot that a claim can take units from; a share that a line cannot take stays
# free.

def test_prorata_pool_counts_lots_that_fit_no_line():
    # FIT, WAIT. L1 6 and L2 1: the pool of bolt is 7, the demand 1 + 7 = 8, so SHARE bolt 7 8. Shares: ⌊7 × 1 / 8⌋ =
    # 0 and ⌊7 × 7 / 8⌋ = 6, 1 unit left for the first by number: a 1, b 6. a (need 1) fits L2 (fewest free) and
    # takes 1. b fits by its whole need, 7, not by its share: no lot has 7 free units, so it takes nothing, and its
    # share stays free in L1.
    spec = spec_of(pickers=1, policy="PRORATA", lots="FIT",
                   features={"prorata": PRORATA, "fitlot": {"choice": "BEST", "short": "WAIT"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=6
        RECEIVE at=0 item=bolt qty=1
        ORDER at=0 name=a prio=2 lines=bolt:1
        ORDER at=0 name=b prio=2 lines=bolt:7
        END at=1
    """)
    assert events(out) == [
        "0 RECEIVE L1 bolt 6", "0 RECEIVE L2 bolt 1", "0 PLACED a 1", "0 PLACED b 7", "0 SHARE bolt 7 8",
        "0 ALLOC T1 a bolt 1 L2", "0 PICK P1 T1",
    ]


def test_prorata_pool_under_a_hard_quota():
    # Quota 2, HARD. At the start of the step the quota left of bolt is 2, so L1 and L2 (3 free each) offer 2 each:
    # pool 4, more than the quota; demand 8: SHARE bolt 4 8, shares 2 and 2. a takes 2 from L1, which uses up the
    # quota; b's share of 2 is then offered by no lot (quota left 0), so b takes nothing.
    spec = spec_of(pickers=1, policy="PRORATA",
                   features={"prorata": PRORATA, "quotas": {"quota": 2, "mode": "HARD", "exempt": "NONE"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=3
        RECEIVE at=0 item=bolt qty=3
        ORDER at=0 name=a prio=2 lines=bolt:4
        ORDER at=0 name=b prio=2 lines=bolt:4
        END at=1
    """)
    assert events(out) == [
        "0 RECEIVE L1 bolt 3", "0 RECEIVE L2 bolt 3", "0 PLACED a 4", "0 PLACED b 4", "0 SHARE bolt 4 8",
        "0 ALLOC T1 a bolt 2 L1", "0 PICK P1 T1",
    ]


def test_prorata_pool_under_a_soft_quota():
    # Quota 2, SOFT: no quota is used up when the pools are computed: pool 5, demand 8, SHARE bolt 5 8, shares
    # ⌊5 × 4 / 8⌋ = 2 each and 1 left for a: a 3, b 2. a's allocation begins before the quota is used up: it takes
    # its 3 units, beyond the quota. b's allocation begins after: it takes nothing, whatever its share.
    spec = spec_of(pickers=1, policy="PRORATA",
                   features={"prorata": PRORATA, "quotas": {"quota": 2, "mode": "SOFT", "exempt": "NONE"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=5
        ORDER at=0 name=a prio=2 lines=bolt:4
        ORDER at=0 name=b prio=2 lines=bolt:4
        END at=1
    """)
    assert events(out) == [
        "0 RECEIVE L1 bolt 5", "0 PLACED a 4", "0 PLACED b 4", "0 SHARE bolt 5 8", "0 ALLOC T1 a bolt 3 L1",
        "0 PICK P1 T1",
    ]


# Quotas under ROUND: whether the quota is used up is checked when each turn begins.

def test_soft_quota_is_checked_at_each_turn_of_round():
    # ROUND, quantum 1 per order, quota 2 SOFT. Round 1: a takes 1 (T1), b takes 1 (T2): 2 units, the quota is used
    # up. Round 2: the turns of a and b begin after that, so they take nothing, and it is the last round.
    spec = spec_of(pickers=1, policy="ROUND",
                   features={"roundrobin": {"quantum": 1, "per": "ORDER", "order": "SAME"},
                             "quotas": {"quota": 2, "mode": "SOFT", "exempt": "NONE"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=6
        ORDER at=0 name=a prio=2 lines=bolt:3
        ORDER at=0 name=b prio=2 lines=bolt:3
        END at=1
    """)
    assert events(out) == [
        "0 RECEIVE L1 bolt 6", "0 PLACED a 3", "0 PLACED b 3", "0 ALLOC T1 a bolt 1 L1", "0 ALLOC T2 b bolt 1 L1",
        "0 PICK P1 T1",
    ]


def test_fit_under_round_fits_by_the_whole_need():
    # ROUND, quantum 1; FIT, BEST. A lot fits by a's whole need, not by the quantum. Turn 1: need 3, only L2 (4)
    # fits: T1 from L2. Turn 2: need 2, L1 (2) and L2 (3) fit, the fewest free first: T2 from L1. Turn 3: need 1, L1
    # (1) and L2 (3) fit: T3 from L1. Round 4: a needs nothing and takes no turn: the last round.
    spec = spec_of(pickers=1, policy="ROUND", lots="FIT",
                   features={"roundrobin": {"quantum": 1, "per": "ORDER", "order": "SAME"},
                             "fitlot": {"choice": "BEST", "short": "WAIT"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=2
        RECEIVE at=0 item=bolt qty=4
        ORDER at=0 name=a prio=2 lines=bolt:3
        END at=1
    """)
    assert events(out) == [
        "0 RECEIVE L1 bolt 2", "0 RECEIVE L2 bolt 4", "0 PLACED a 3", "0 ALLOC T1 a bolt 1 L2",
        "0 ALLOC T2 a bolt 1 L1", "0 ALLOC T3 a bolt 1 L1", "0 PICK P1 T1",
    ]


# Item statistics: recalls scrap units; merges, expected lots and drop shipping.

def test_item_statistics_count_the_units_that_a_recall_scraps():
    # T1 (2 units of L1) is being picked at the recall: the 3 free units of L1 are scrapped (RECALL bolt 1 3), and
    # T1's 2 units are scrapped when it is finished at 2 (RECALLED T1 2). FLOW: received 5, added 0, allocated 2,
    # picked 2, shipped 0, scrapped 3 + 2 = 5, 1 lot.
    spec = spec_of(pickers=1, pick_ticks=2, features={"recall": {"waiting": "DROP", "finished": "SCRAP"},
                                                      "itemstats": ITEMSTATS})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=5
        ORDER at=0 name=a prio=2 lines=bolt:2
        RECALL at=1 item=bolt
        END at=3
    """)
    assert events(out) == [
        "0 RECEIVE L1 bolt 5", "0 PLACED a 2", "0 ALLOC T1 a bolt 2 L1", "0 PICK P1 T1", "1 RECALL bolt 1 3",
        "2 PICKED P1 T1", "2 RECALLED T1 2",
    ]
    assert lines_of(out, "FLOW") == ["FLOW bolt 5 0 2 2 0 5 1"]


def test_item_statistics_with_merges_expected_lots_and_drop_shipping():
    # bolt: L1 2 and L2 3 received; the merge creates L4 with 5 units, which count in added; L1, L2 and L4 are 3
    # lots. gear: the expected L3 counts its 4 units in added from its EXPECT event; it does not arrive by the end.
    # nut: a's 2 units arrive from the supplier at 2 (lead 2) with no task and ship at 2: only shipped counts them.
    spec = spec_of(pickers=1, features={"merge": {"tasks": "SKIP", "into": "NEW"},
                                        "inbound": {"use": "ORDER", "who": "ALL"},
                                        "dropship": {"lead": 2, "when": "NEW"}, "itemstats": ITEMSTATS})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=2
        RECEIVE at=0 item=bolt qty=3
        EXPECT at=0 item=gear qty=4 eta=9
        ORDER at=0 name=a prio=2 lines=nut:2
        MERGE at=1 item=bolt
        END at=3
    """)
    assert events(out) == [
        "0 RECEIVE L1 bolt 2", "0 RECEIVE L2 bolt 3", "0 EXPECT L3 gear 4 9", "0 PLACED a 2", "0 DROPSHIP a nut 2",
        "1 MERGED L4 bolt 5 2", "2 SUPPLIED a nut 2", "2 SHIP a 2 0",
    ]
    assert lines_of(out, "FLOW") == ["FLOW bolt 5 5 0 0 0 0 3", "FLOW gear 0 4 0 0 0 0 1", "FLOW nut 0 0 0 0 2 0 0"]


# Task log with stale tasks and outages; Timeline during an outage.

def test_task_log_of_a_stale_task():
    # One picker, 3 ticks per pick: T1 is picked from 0 to 3, T2 waits and ages 1, 2, 3 in the tally steps of 0, 1
    # and 2: STALE at 2, dropped at 2. b takes its unit again at 3 (T3, any lot), begun at 3.
    spec = spec_of(pickers=1, pick_ticks=3, features={"stale": {"limit": 3, "retake": "ANY"}, "tasklog": TASKLOG})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=2
        ORDER at=0 name=a prio=2 lines=bolt:1
        ORDER at=0 name=b prio=2 lines=bolt:1
        END at=5
    """)
    assert events(out) == [
        "0 RECEIVE L1 bolt 2", "0 PLACED a 1", "0 PLACED b 1", "0 ALLOC T1 a bolt 1 L1", "0 ALLOC T2 b bolt 1 L1",
        "0 PICK P1 T1", "2 STALE T2 b 1", "3 PICKED P1 T1", "3 ALLOC T3 b bolt 1 L1", "3 PICK P1 T3", "3 SHIP a 1 0",
    ]
    assert lines_of(out, "TASK") == ["TASK T1 a L1 1 PICKED 0 0 3 P1 1", "TASK T2 b L1 1 DROPPED 0 - 2 - 0",
                                     "TASK T3 b L1 1 PICKING 3 3 - P1 1"]


def test_an_outage_hands_back_a_task_in_its_check():
    # Every 2nd end of a picking of a picker is checked, for 2 ticks. T1 ends at 1 (count 1); P1 takes T2 at 1; its
    # picking ends at 2 (count 2): CHECK P1 T2. The outage at 2 hands T2 back, and the check ends with it. At 3 the
    # outage ends, P1 begins T2 anew, and its end at 4 is count 3: no check. Task log: T2 has 2 PICK events.
    spec = spec_of(pickers=1, features={"outage": {"again": "LATER", "busy": "HANDBACK"},
                                        "checks": {"every": 2, "ticks": 2, "count": "PICKER"}, "tasklog": TASKLOG})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=2
        ORDER at=0 name=a prio=2 lines=bolt:1
        ORDER at=0 name=b prio=2 lines=bolt:1
        OUTAGE at=2 ticks=1
        END at=5
    """)
    assert events(out) == [
        "0 RECEIVE L1 bolt 2", "0 PLACED a 1", "0 PLACED b 1", "0 ALLOC T1 a bolt 1 L1", "0 ALLOC T2 b bolt 1 L1",
        "0 PICK P1 T1", "1 PICKED P1 T1", "1 PICK P1 T2", "1 SHIP a 1 0", "2 CHECK P1 T2", "2 DOWN 3", "3 UP",
        "3 PICK P1 T2", "4 PICKED P1 T2", "4 SHIP b 1 0",
    ]
    assert "TASK T2 b L1 1 PICKED 0 1 4 P1 2" in out


def test_timeline_during_an_outage():
    # The outage from 0 to 4 takes away the allocation steps of 0 to 3; the tally steps take place, so the status
    # ticks 0 and 3 write their status: 1 open order with a need of 1, no task, no busy picker, 3 free units.
    spec = spec_of(pickers=1, features={"outage": {"again": "LATER", "busy": "HOLD"},
                                        "timeline": {"every": 3, "stock": "FREE", "repeat": "ALL"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=3
        ORDER at=0 name=a prio=2 lines=bolt:1
        OUTAGE at=0 ticks=4
        END at=5
    """)
    assert events(out) == [
        "0 RECEIVE L1 bolt 3", "0 PLACED a 1", "0 DOWN 4", "0 STATUS 1 1 0 0 3", "3 STATUS 1 1 0 0 3", "4 UP",
        "4 ALLOC T1 a bolt 1 L1", "4 PICK P1 T1",
    ]


def test_a_putaway_goes_on_during_an_outage():
    # P1 begins the putaway of L1 at 0 (2 ticks). The outage from 1 to 4 does not stop a STORING picker: its
    # remaining ticks go down in the completion steps of 1 and 2, and it stores L1 at 2.
    spec = spec_of(pickers=1, features={"putaway": {"order": "FIRST", "ticks": 2},
                                        "outage": {"again": "LATER", "busy": "HOLD"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=1
        OUTAGE at=1 ticks=3
        END at=6
    """)
    assert events(out) == ["0 RECEIVE L1 bolt 1", "0 PUTAWAY P1 L1", "1 DOWN 4", "2 STORED P1 L1", "4 UP"]


# A recalled lot gives a reservation no unit.

def test_a_recalled_lot_gives_a_reservation_no_unit():
    # P1 picks w's gear task for 5 ticks, so z's T2 (2 bolts of L2) waits. The recall at 1 keeps T2 and scraps the
    # 1 free unit; the cancellation drops T2, so L2 has 2 free units again, but a recalled lot gives a reservation
    # no unit: the RESERVE fails.
    spec = spec_of(pickers=1, pick_ticks=5, features={"cancel": {"picking": "STOP", "restock": "NEW"},
                                                      "reserve": {"hold": 7, "short": "FAIL", "split": "FIRST"},
                                                      "recall": {"waiting": "KEEP", "finished": "KEEP"}})
    out = run(spec, """
        RECEIVE at=0 item=gear qty=1
        RECEIVE at=0 item=bolt qty=3
        ORDER at=0 name=w prio=2 lines=gear:1
        ORDER at=0 name=z prio=2 lines=bolt:2
        RECALL at=1 item=bolt
        CANCEL at=1 name=z
        RESERVE at=1 item=bolt qty=1 for=y
        END at=2
    """)
    assert events(out) == [
        "0 RECEIVE L1 gear 1", "0 RECEIVE L2 bolt 3", "0 PLACED w 1", "0 PLACED z 2", "0 ALLOC T1 w gear 1 L1",
        "0 ALLOC T2 z bolt 2 L2", "0 PICK P1 T1", "1 RECALL bolt 1 1", "1 CANCELLED z", "1 RESERVE_FAILED y bolt",
    ]


# Stale tasks age during an outage. Tasks of expected lots go stale; merged lots and the avoided lots.

def test_tasks_age_and_go_stale_during_an_outage():
    # pick_first: at 0 the picking step comes before T1 is created. The outage from 1 to 5 takes away the picking
    # steps, and T1 ages in the tally steps of 0, 1 and 2: STALE at 2. At 5 a takes its unit again (any lot).
    spec = spec_of(pickers=1, pick_first=True, features={"outage": {"again": "LATER", "busy": "HOLD"},
                                                         "stale": {"limit": 3, "retake": "ANY"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=1
        ORDER at=0 name=a prio=2 lines=bolt:1
        OUTAGE at=1 ticks=4
        END at=6
    """)
    assert events(out) == [
        "0 RECEIVE L1 bolt 1", "0 PLACED a 1", "0 ALLOC T1 a bolt 1 L1", "1 DOWN 5", "2 STALE T1 a 1", "5 UP",
        "5 ALLOC T2 a bolt 1 L1",
    ]


def test_a_task_of_an_expected_lot_goes_stale():
    # No picker takes T1 of the expected L1: it goes stale at 2, and a never takes units from L1 again (OTHER). At 3
    # it takes its unit from the new L2, which P1 picks at once.
    spec = spec_of(pickers=1, features={"inbound": {"use": "ORDER", "who": "ALL"},
                                        "stale": {"limit": 3, "retake": "OTHER"}})
    out = run(spec, """
        EXPECT at=0 item=bolt qty=2 eta=5
        ORDER at=0 name=a prio=2 lines=bolt:1
        RECEIVE at=3 item=bolt qty=1
        END at=5
    """)
    assert events(out) == [
        "0 EXPECT L1 bolt 2 5", "0 PLACED a 1", "0 ALLOC T1 a bolt 1 L1", "2 STALE T1 a 1", "3 RECEIVE L2 bolt 1",
        "3 ALLOC T2 a bolt 1 L2", "3 PICK P1 T2", "4 PICKED P1 T2", "4 SHIP a 1 0",
    ]


MERGE_STALE = """
    RECEIVE at=0 item=gear qty=1
    RECEIVE at=0 item=bolt qty=2
    ORDER at=0 name=z prio=2 lines=gear:1
    ORDER at=0 name=a prio=2 lines=bolt:1
    RECEIVE at=3 item=bolt qty=1
    MERGE at=3 item=bolt
    END at=6
"""


def test_a_new_lot_of_a_merge_is_avoided_by_no_line():
    # P1 picks z's T1 for 5 ticks; a's T2 (L2) goes stale at 2, and a avoids L2. At 3 the merge moves L2 and L3 into
    # the new L4, which a does not avoid: it takes its unit there, and P1 begins it at 5.
    spec = spec_of(pickers=1, pick_ticks=5, features={"merge": {"tasks": "SKIP", "into": "NEW"},
                                                      "stale": {"limit": 3, "retake": "OTHER"}})
    assert events(run(spec, MERGE_STALE)) == [
        "0 RECEIVE L1 gear 1", "0 RECEIVE L2 bolt 2", "0 PLACED z 1", "0 PLACED a 1", "0 ALLOC T1 z gear 1 L1",
        "0 ALLOC T2 a bolt 1 L2", "0 PICK P1 T1", "2 STALE T2 a 1", "3 RECEIVE L3 bolt 1", "3 MERGED L4 bolt 3 2",
        "3 ALLOC T3 a bolt 1 L4", "5 PICKED P1 T1", "5 PICK P1 T3", "5 SHIP z 1 0",
    ]


def test_a_line_still_avoids_the_oldest_lot_of_a_merge():
    # As above, but the merge moves L3 into L2, the oldest: a still avoids L2, with all its units, and takes nothing.
    spec = spec_of(pickers=1, pick_ticks=5, features={"merge": {"tasks": "SKIP", "into": "OLDEST"},
                                                      "stale": {"limit": 3, "retake": "OTHER"}})
    assert events(run(spec, MERGE_STALE)) == [
        "0 RECEIVE L1 gear 1", "0 RECEIVE L2 bolt 2", "0 PLACED z 1", "0 PLACED a 1", "0 ALLOC T1 z gear 1 L1",
        "0 ALLOC T2 a bolt 1 L2", "0 PICK P1 T1", "2 STALE T2 a 1", "3 RECEIVE L3 bolt 1", "3 MERGED L2 bolt 3 2",
        "5 PICKED P1 T1", "5 SHIP z 1 0",
    ]


# Service levels with shorting; Fill rates with priority changes; Stock age with merges and expected lots.

def test_an_order_that_cuts_ship_in_full_at_its_deadline_meets_its_sla():
    # PARTIAL: a ships its 1 unit at 1 and needs 2. Its line's short count grows in the tally steps of 0 to 6 and
    # reaches 7 at 6: SHORTED a bolt 2, and a, with every unit shipped, is SHIPPED at 6. Its deadline is 0 + 6 = 6,
    # but lines are shorted before the orders are taken for the SLA: a meets its SLA.
    spec = spec_of(pickers=1, ship="PARTIAL",
                   features={"shortship": {"limit": 7, "urgent": "CUT", "lines": "STARTED"},
                             "sla": {"limit": 6, "clock": "SPAN", "tiers": "FLAT", "events": "YES"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=1
        ORDER at=0 name=a prio=2 lines=bolt:3
        END at=8
    """)
    assert events(out) == [
        "0 RECEIVE L1 bolt 1", "0 PLACED a 3", "0 ALLOC T1 a bolt 1 L1", "0 PICK P1 T1", "1 PICKED P1 T1",
        "1 SHIP a 1 2", "6 SHORTED a bolt 2",
    ]
    assert lines_of(out, "SLA") == ["SLA 1 6 0 0 0 0", "SLA 2 6 1 0 0 0", "SLA 3 6 0 0 0 0"]


def test_fill_rate_groups_by_the_priority_after_prio_commands():
    # a is placed with priority 2 and PRIO makes it 3: it counts in group 3, and it ships in full.
    spec = spec_of(pickers=1, features={"reprio": {"down": "KEEP"},
                                        "fillrate": {"measure": "ORDERS", "scope": "PLACED"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=1
        ORDER at=0 name=a prio=2 lines=bolt:1
        PRIO at=0 name=a prio=3
        END at=3
    """)
    assert lines_of(out, "FILL") == ["FILL ALL 1 1 100", "FILL 1 0 0 -", "FILL 2 0 0 -", "FILL 3 1 1 100"]


def test_stock_age_of_merged_and_expected_lots():
    # L1 (0) and L2 (1) are merged at 2 into L4, created by its MERGED event at 2: age 4 - 2 = 2. The expected L3 is
    # created by its EXPECT event at 1: age 3.
    spec = spec_of(pickers=1, features={"merge": {"tasks": "SKIP", "into": "NEW"},
                                        "inbound": {"use": "ORDER", "who": "ALL"},
                                        "stockage": {"old": 15, "clock": "CREATED", "items": "STOCKED"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=2
        RECEIVE at=1 item=bolt qty=3
        EXPECT at=1 item=gear qty=2 eta=9
        MERGE at=2 item=bolt
        END at=4
    """)
    assert lines_of(out, "AGE") == ["AGE bolt 5 1 L4 2 0", "AGE gear 2 1 L3 3 0"]


# An amend never cuts units on the way.

def test_an_amend_cuts_needed_units_but_not_units_on_the_way():
    # a's 4 nuts are on the way until 5. AMEND to 6 adds 2 needed units (nut has no lot, so they stay needed); AMEND
    # to 5 cuts 1 needed unit. AMEND to 3 is below the 4 units on the way, which are never cut: it fails. The 4 units
    # arrive at 5; a still needs 1 unit, so it does not ship (COMPLETE).
    spec = spec_of(pickers=1, features={"amend": {"new": "ADD", "cut": "DROP"},
                                        "dropship": {"lead": 5, "when": "NEW"}})
    out = run(spec, """
        ORDER at=0 name=a prio=2 lines=nut:4
        AMEND at=1 name=a item=nut qty=6
        AMEND at=2 name=a item=nut qty=5
        AMEND at=3 name=a item=nut qty=3
        END at=6
    """)
    assert events(out) == [
        "0 PLACED a 4", "0 DROPSHIP a nut 4", "1 AMENDED a nut 6", "2 AMENDED a nut 5", "3 AMEND_FAILED a",
        "5 SUPPLIED a nut 4",
    ]
    assert "AMENDS 2 1 0" in out


# Consolidation: a rule that keeps one order of a ready group back does not keep the others.

def test_a_dock_keeps_one_order_of_a_ready_group_back():
    # a and b of acme are both ready at 1. One dock: a ships, and b, which its group lets ship, finds the dock taken:
    # WAIT b. At 2 a has shipped (SHIPPED), so b's group holds b alone, and b ships.
    spec = spec_of(pickers=2, features={"credit": {"limit": 14, "mode": "WAIT"},
                                        "docks": {"docks": 1, "order": "NUMBER"},
                                        "consolidate": {"group": "CUSTOMER", "window": 3, "urgent": "WAIT"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=2
        ORDER at=0 name=a prio=2 lines=bolt:1 cust=acme
        ORDER at=0 name=b prio=2 lines=bolt:1 cust=acme
        END at=3
    """)
    assert events(out) == [
        "0 RECEIVE L1 bolt 2", "0 PLACED a 1", "0 PLACED b 1", "0 ALLOC T1 a bolt 1 L1", "0 ALLOC T2 b bolt 1 L1",
        "0 PICK P1 T1", "0 PICK P2 T2", "1 PICKED P1 T1", "1 PICKED P2 T2", "1 SHIP a 1 0", "1 WAIT b",
        "2 SHIP b 1 0",
    ]


# Inbound LAST under the lot policy FIT.

def test_fit_chooses_an_expected_lot_under_inbound_last():
    # FIT, BEST: L1 (5 on hand) and the expected L2 (3) both fit a's need of 3; the fewest free units first gives
    # L2, and LAST does not change the lot that fits, so a takes its 3 units from L2 alone.
    spec = spec_of(pickers=1, lots="FIT", features={"fitlot": {"choice": "BEST", "short": "SPLIT"},
                                                    "inbound": {"use": "LAST", "who": "ALL"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=5
        EXPECT at=0 item=bolt qty=3 eta=9
        ORDER at=0 name=a prio=2 lines=bolt:3
        END at=1
    """)
    assert events(out) == ["0 RECEIVE L1 bolt 5", "0 EXPECT L2 bolt 3 9", "0 PLACED a 3", "0 ALLOC T1 a bolt 3 L2"]
