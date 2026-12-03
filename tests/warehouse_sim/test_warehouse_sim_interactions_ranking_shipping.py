"""Hand-derived tests of rules where two features meet: which rule comes first when both rank orders or tasks, in
the steps of a tick and among the shipping checks, and how two features share lots, units, tasks and pickers. Each
expected output follows from the rendered texts, as the comments derive it."""

from staminabench.benchmarks.warehouse_sim.describe import describe_spec
from warehouse_sim_helpers import run, spec_of


def events(out):
    return out[:next(k for k, line in enumerate(out) if line.startswith("END "))]


def section(spec, title):
    text = describe_spec(spec)
    return text.split(f"\n## {title}\n")[1].split("\n## ")[0]


# Rush comes on top of top-ups for orders, and on top of the aisles and zones for tasks.

def test_rushed_order_goes_before_started_order():
    # Top-ups come before Rush orders: y has started (1 unit picked at tick 1) and z is rushed. At tick 1 the
    # ranking is FIFO y, z; the top-ups keep y first, then the rushed z moves ahead of all: z takes both units of L2
    # and y takes nothing. COMPLETE: y never ships; z ships at tick 2 when its task is picked.
    spec = spec_of(pickers=1, features={"rush": {"among": "POLICY"}, "topup": {"among": "ALL", "started": "ANY"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=1
        ORDER at=0 name=y prio=2 lines=bolt:3
        ORDER at=1 name=z prio=2 lines=bolt:2
        RUSH at=1 name=z
        RECEIVE at=1 item=bolt qty=2
        END at=3
    """)
    assert events(out) == [
        "0 RECEIVE L1 bolt 1", "0 PLACED y 3", "0 ALLOC T1 y bolt 1 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 PLACED z 2", "1 RUSHED z", "1 RECEIVE L2 bolt 2", "1 ALLOC T2 z bolt 2 L2",
        "1 PICK P1 T2",
        "2 PICKED P1 T2", "2 SHIP z 2 0",
    ]
    # <topups>: y took part and had started at tick 1 and 2.
    assert "ORDER y OPEN 0 3 - 3 0 2" in out


def test_rushed_task_goes_before_nearest_task():
    # 2 aisles: L1 in aisle 1, L2 in aisle 2. The rushed b is allocated first (T1 from L2), then a (T2 from L1). The
    # picker in aisle 1 takes from the first group of Rush orders, b's T1, although T2 is nearer: 1 travel tick, so
    # 2 ticks, finished at tick 2. Then T2 in aisle 1 from aisle 2: 2 ticks again, finished at tick 4.
    spec = spec_of(pickers=1, features={"rush": {"among": "COMMAND"},
                                        "travel": {"aisles": 2, "cost": "CHANGE", "prefer": "NEAREST"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=1
        RECEIVE at=0 item=gear qty=1
        ORDER at=0 name=a prio=2 lines=bolt:1
        ORDER at=0 name=b prio=2 lines=gear:1
        RUSH at=0 name=b
        END at=5
    """)
    assert events(out) == [
        "0 RECEIVE L1 bolt 1", "0 RECEIVE L2 gear 1", "0 PLACED a 1", "0 PLACED b 1", "0 RUSHED b",
        "0 ALLOC T1 b gear 1 L2", "0 ALLOC T2 a bolt 1 L1", "0 PICK P1 T1",
        "2 PICKED P1 T1", "2 PICK P1 T2", "2 SHIP b 1 0",
        "4 PICKED P1 T2", "4 SHIP a 1 0",
    ]


def test_nearest_task_goes_before_preferred_zone():
    # PREFER: after T1 (bolt, zone 1) the picker prefers zone 1, and it is in aisle 1. The waiting tasks are T2
    # (axle, zone 1, L2 in aisle 2) and T3 (zinc, zone 2, L3 in aisle 1 of 2 aisles). Aisles comes before Zones: the
    # nearest, T3, is taken although its zone differs.
    spec = spec_of(pickers=1, features={"zones": {"mode": "PREFER", "help": "YES"},
                                        "travel": {"aisles": 2, "cost": "CHANGE", "prefer": "NEAREST"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=1
        RECEIVE at=0 item=axle qty=1
        RECEIVE at=0 item=zinc qty=1
        ORDER at=0 name=a prio=2 lines=bolt:1,axle:1,zinc:1
        END at=3
    """)
    assert [e for e in events(out) if " PICK " in e] == ["0 PICK P1 T1", "1 PICK P1 T3", "2 PICK P1 T2"]


# The wave comes right after the credit check.

def test_wave_after_credit_check():
    # Limit 3. b is kept out at tick 0 (2 owed by a + 2 > 3) but released by wave 1 with a. a ships at tick 1, so at
    # tick 2 the check lets b in first, and then wave 2 releases d: CREDIT_OK b before WAVE 2 d.
    spec = spec_of(pickers=1, features={"credit": {"mode": "WAIT", "limit": 3},
                                        "waves": {"mode": "ALL", "period": 2, "size": 2}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=5
        ORDER at=0 name=a prio=2 lines=bolt:2 cust=c
        ORDER at=0 name=b prio=2 lines=bolt:2 cust=c
        ORDER at=2 name=d prio=2 lines=bolt:1
        END at=5
    """)
    assert events(out) == [
        "0 RECEIVE L1 bolt 5", "0 PLACED a 2", "0 PLACED b 2", "0 CREDIT b", "0 WAVE 1 a,b",
        "0 ALLOC T1 a bolt 2 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 SHIP a 2 0",
        "2 PLACED d 1", "2 CREDIT_OK b", "2 WAVE 2 d", "2 ALLOC T2 b bolt 2 L1", "2 ALLOC T3 d bolt 1 L1",
        "2 PICK P1 T2",
        "3 PICKED P1 T2", "3 PICK P1 T3", "3 SHIP b 2 0",
        "4 PICKED P1 T3", "4 SHIP d 1 0",
    ]


# The field <cut> of Maximum shipments, and the shipment of a late order, which no shipping rule applies to.

def test_maxship_field_is_cut():
    spec = spec_of(features={"caps": {"cap": 3, "per": "ORDER", "scope": "STEP"},
                             "maxship": {"max": 3, "per": "ORDER"}})
    report = section(spec, "Report")
    assert "<wait> <cut> <capped>`" in report and "The field `<cut>` is the number of its shipments" in report


def test_late_shipment_is_not_cut():
    # PARTIAL, 1 dock by number, at most 2 units per order. At tick 1, a ships 1 unit and takes the dock; b (3
    # picked) does not ship: `WAIT b`. In the tally step b is late and closes: it ships all 3 picked units, which is
    # not a shipment of the shipping step, so the maximum does not cut it and <cut> stays 0; rest 0, so SHIPPED.
    spec = spec_of(ship="PARTIAL", features={"due": {"late": "CLOSE"}, "docks": {"docks": 1, "order": "NUMBER"},
                                             "maxship": {"max": 2, "per": "ORDER"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=4
        ORDER at=0 name=a prio=2 lines=bolt:1
        ORDER at=0 name=b prio=2 lines=bolt:3 due=1
        END at=3
    """)
    assert events(out)[-5:] == ["1 PICKED P2 T2", "1 SHIP a 1 0", "1 WAIT b", "1 LATE b", "1 SHIP b 3 0"]
    assert "ORDER b SHIPPED 3 3 1 0 0 0" in out and "DOCKS 1 1" in out


def test_packing_place_freed_by_late_order():
    # 1 slot, 3 ticks. a starts packing at tick 1 (b waits). At tick 2 a is late and ships its picked unit in the
    # tally step, so it terminates and its place is free: b starts packing at tick 3, not at tick 4.
    spec = spec_of(ship="PARTIAL", features={"due": {"late": "CLOSE"},
                                             "packing": {"slots": 1, "ticks": 3, "order": "NUMBER"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=4
        ORDER at=0 name=a prio=2 lines=bolt:1 due=2
        ORDER at=0 name=b prio=2 lines=bolt:1
        END at=7
    """)
    assert events(out)[-6:] == ["1 PACK a", "2 LATE a", "2 SHIP a 1 0", "3 PACK b", "6 PACKED b", "6 SHIP b 1 0"]


def test_kits_check_comes_before_minimum():
    # TOGETHER: the part line nut is never picked, so the part lines keep o from shipping, and the minimum, which
    # applies only to orders that its part lines let ship, never counts a short step: <kits> 2, <short> 0.
    spec = spec_of(pickers=1, ship="PARTIAL", features={"kits": {"ship": "TOGETHER", "place": "INLINE"},
                                                        "minship": {"min": 3, "rest": "ALL"}})
    out = run(spec, """
        KIT at=0 item=box parts=bolt:1,nut:1
        RECEIVE at=0 item=bolt qty=2
        ORDER at=0 name=o prio=2 lines=box:2
        END at=3
    """)
    assert "ORDER o OPEN 0 4 - 3 2 0" in out
    text = section(spec, "Minimum shipments")
    assert "reaches an order that the shipping rule lets ship and that its part lines let ship (see Kits)" in text


def test_shipping_checks_texts():
    feats = {"kits": {"ship": "TOGETHER", "place": "INLINE"}, "splitpick": {"max": 3, "mode": "FULL",
                                                                           "ship": "TOGETHER"},
             "packing": {"slots": 1, "ticks": 2, "order": "NUMBER"}, "minship": {"min": 3, "rest": "ALL"},
             "due": {"late": "CLOSE"}, "maxship": {"max": 3, "per": "ORDER"}}
    spec = spec_of(ship="PARTIAL", features=feats)
    assert ("that its part lines let ship (see Kits), that the minimum of Minimum shipments lets ship, that has "
            "picked units that are not held back (see Split tasks) and that is not packed") in section(spec, "Packing")
    assert ("whatever the rules of Kits, Split tasks, Packing, Minimum shipments and Maximum shipments: this shipment "
            "is not made in the shipping step") in section(spec, "Due ticks")
    # Under COMPLETE, the part lines and the pieces never keep an order that the shipping rule lets ship.
    spec = spec_of(ship="COMPLETE", features=feats)
    assert ("reaches an order that the shipping rule lets ship, that the minimum of Minimum shipments lets ship and "
            "that is not packed") in section(spec, "Packing")


# Single lot WHOLE chooses its lot by the need, and caps cut the target.

def test_whole_lot_chosen_by_need_not_target():
    # Need 4, cap 3, so the target is 3. L1 offers 3, its whole target but not its whole need; L2 offers 5, at least
    # the need 4. The line chooses by its need: L2, and it takes its target, 3, from it.
    spec = spec_of(features={"nomix": {"mode": "WHOLE", "short": "FIRST"},
                             "caps": {"cap": 3, "per": "ORDER", "scope": "STEP"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=3
        RECEIVE at=0 item=bolt qty=5
        ORDER at=0 name=o prio=2 lines=bolt:4
        END at=1
    """)
    assert "0 ALLOC T1 o bolt 3 L2" in out


# Reservations hold units of lots that offer nothing, and lots can lose held units.

def test_reservation_holds_units_of_lot_in_quarantine():
    # L1 is in quarantine until tick 2, but it gives the reservation 2 of its 3 unheld units. From tick 2 it offers
    # p its free units minus the 2 held for o: 1 unit.
    spec = spec_of(features={"quarantine": {"which": "ALL", "ticks": 2},
                             "reserve": {"hold": 8, "short": "PART", "split": "FIRST"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=3
        RESERVE at=0 item=bolt qty=2 for=o
        ORDER at=0 name=p prio=2 lines=bolt:3
        END at=3
    """)
    assert events(out)[:6] == ["0 RECEIVE L1 bolt 3", "0 RESERVED o bolt 2", "0 PLACED p 3", "2 CLEARED L1",
                               "2 ALLOC T1 p bolt 1 L1", "2 PICK P1 T1"]


def test_damage_of_held_units():
    # o holds all 3 units of L1. DAMAGE at tick 1 loses 2 of them: L1 has 1 free unit and holds 3 until the end of
    # the completion step of tick 2, so it has no unheld unit and the RESERVE for q at tick 1 fails. At the end of
    # the completion step of tick 2, L1 holds 1, and the hold of o ends at tick 3 with 1 unit.
    spec = spec_of(features={"damage": {"short": "CUT", "drop": "NEWEST"},
                             "reserve": {"hold": 3, "short": "PART", "split": "FIRST"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=3
        RESERVE at=0 item=bolt qty=3 for=o
        DAMAGE at=1 lot=1 qty=2
        RESERVE at=1 item=bolt qty=1 for=q
        END at=4
    """)
    assert events(out) == ["0 RECEIVE L1 bolt 3", "0 RESERVED o bolt 3", "1 DAMAGED L1 2", "1 RESERVE_FAILED q bolt",
                           "3 EXPIRED_RESERVE o bolt 1"]


# Reorder takes the items of the ITEM lines: the parts of kits, not kits, and no item only a COUNT named.

def test_reorder_items():
    spec = spec_of(features={"kits": {"ship": "APART", "place": "INLINE"}, "reorder": {
        "batch": 5, "lead": 3, "need": "COUNT", "point": 2, "size": "FIXED"}, "counts": {"again": "FAIL",
                                                                                         "mode": "FULL"}})
    out = run(spec, """
        KIT at=0 item=box parts=bolt:1
        COUNT at=0 item=zinc ticks=1
        ORDER at=0 name=o prio=2 lines=box:1
        END at=2
    """)
    # Position of bolt at tick 0: 0 free + 0 on order - 1 needed < 2. At tick 1: 5 on order - 1 = 4.
    assert events(out) == ["0 KIT box 1", "0 COUNTING zinc 1", "0 PLACED o 1", "0 REORDER bolt 5",
                           "1 COUNTED zinc 0"]


# Putaway tasks are not in the task queue; a picker with a batch shows the first task of its batch.

def test_putaway_not_in_queue_nor_backlog():
    # P1 puts L1 away from tick 0 to tick 2: at the snapshot of tick 1 it is STORING with task - and 0 ticks, and no
    # putaway task gets a QUEUE line. The task queue never holds a task: largest size 0, first reached at tick 0.
    spec = spec_of(pickers=1, features={"putaway": {"order": "FIRST", "ticks": 2},
                                        "snapshot": {"lots": "FREE", "show": "TASKS", "when": "COMMAND"},
                                        "backlog": {"count": "TASKS", "end": "EMPTY", "limit": 3}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=1
        RECEIVE at=0 item=gear qty=1
        RECEIVE at=0 item=nut qty=1
        RECEIVE at=0 item=zinc qty=1
        SNAPSHOT at=1
        END at=3
    """)
    assert [e for e in events(out) if e.startswith("1 ")] == [
        "1 SNAPSHOT 1", "1 STOCK L1 bolt 1 0", "1 STOCK L2 gear 1 0", "1 STOCK L3 nut 1 0", "1 STOCK L4 zinc 1 0",
        "1 WORKER P1 STORING - 0"]
    assert "BACKLOGS 0 0 0 0" in out


def test_snapshot_of_batch():
    # T1 (a) and T2 (b) are from L1: P1 begins T1 and T2 joins; 2 pick ticks + 1 for the extra task = 3. At the
    # snapshot of tick 1 it has 2 left, and its task is T1, the first task of the batch.
    spec = spec_of(pickers=1, pick_ticks=2, features={"batching": {"by": "LOT", "extra": "TICK", "max": 6},
                                                      "snapshot": {"lots": "FREE", "show": "TASKS",
                                                                   "when": "COMMAND"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=3
        ORDER at=0 name=a prio=2 lines=bolt:1
        ORDER at=0 name=b prio=2 lines=bolt:1
        SNAPSHOT at=1
        END at=4
    """)
    assert [e for e in events(out) if e.startswith("1 ")] == ["1 SNAPSHOT 1", "1 STOCK L1 bolt 3 2",
                                                               "1 WORKER P1 BUSY T1 2"]


# The stock alerts come after the reorders at the end of the allocation step.

def test_alert_after_reorder():
    spec = spec_of(features={"reorder": {"batch": 5, "lead": 3, "need": "COUNT", "point": 2, "size": "FIXED"},
                             "alerts": {"check": "ALLOCATION", "count": "FREE", "level": 2}})
    out = run(spec, """
        ORDER at=0 name=o prio=2 lines=bolt:3
        END at=1
    """)
    assert events(out) == ["0 PLACED o 3", "0 REORDER bolt 5", "0 SHORT bolt 0 3"]


# A preempting picker begins a batch; the tasks that join a batch add no travel.

def test_preempting_picker_forms_batch_with_stopped_task():
    # T1 (a, priority 3) is picked from tick 0, 3 ticks. At tick 1 the urgent T2 of u preempts P1: T1 waits again,
    # and T2 begins a new batch, which T1 joins (same lot, 1 + 2 = 3 units). No extra tick: 3 ticks, so both are
    # finished at tick 4, in the order of their numbers.
    spec = spec_of(pickers=1, pick_ticks=3, ship="PARTIAL", features={
        "batching": {"by": "LOT", "extra": "NONE", "max": 6}, "preempt": {"choose": "MOST", "victims": "LOW"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=5
        ORDER at=0 name=a prio=3 lines=bolt:2
        ORDER at=1 name=u prio=1 lines=bolt:1
        END at=5
    """)
    assert events(out) == [
        "0 RECEIVE L1 bolt 5", "0 PLACED a 2", "0 ALLOC T1 a bolt 2 L1", "0 PICK P1 T1",
        "1 PLACED u 1", "1 ALLOC T2 u bolt 1 L1", "1 PREEMPT P1 T2 T1", "1 PICK P1 T2", "1 PICK P1 T1",
        "4 PICKED P1 T1", "4 PICKED P1 T2", "4 SHIP a 2 0", "4 SHIP u 1 0",
    ]


def test_joined_task_adds_no_travel():
    # Batches by order: T1 (L1, aisle 1) is the first task, T2 (L2, aisle 2) joins. The picker travels only to aisle
    # 1, 0 ticks: the batch is finished at tick 1, and the travel field is 0.
    spec = spec_of(pickers=1, features={"batching": {"by": "ORDER", "extra": "NONE", "max": 6},
                                        "travel": {"aisles": 2, "cost": "DISTANCE", "prefer": "ORDER"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=1
        RECEIVE at=0 item=gear qty=1
        ORDER at=0 name=a prio=2 lines=bolt:1,gear:1
        END at=2
    """)
    assert "1 PICKED P1 T1" in out and "1 PICKED P1 T2" in out
    assert "PICKER P1 2 1 1 0" in out


# Sweeps end at the point of the completion step that Ticks gives.

def test_sweep_end_point():
    spec = spec_of(features={"idlework": {"after": 2, "ticks": 2, "find": "NONE", "stop": "FINISH"},
                             "putaway": {"order": "FIRST", "ticks": 1}})
    assert "after the busy pickers and at the point of the step that Ticks gives, the pickers whose sweep ends" in \
        section(spec, "Sweeps")


# No overtaking blocks the lots of the item, also for substitutes.

def test_block_with_substitutes():
    # LINE. a needs 4 bolt; bolt and its substitute gear offer 1 + 2 = 3: a takes nothing, is short and blocks bolt.
    # b's bolt line may not take from L1 (bolt is blocked), but it takes 1 unit of its substitute gear from L2; c's
    # gear line is not blocked and takes the last gear unit.
    spec = spec_of(fill="LINE", features={"subs": {"order": "MIXED", "way": "ONE"}, "noskip": {"who": "ALL"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=1
        RECEIVE at=0 item=gear qty=2
        SUB at=0 item=bolt with=gear
        ORDER at=0 name=a prio=2 lines=bolt:4
        ORDER at=0 name=b prio=2 lines=bolt:1
        ORDER at=0 name=c prio=2 lines=gear:1
        END at=1
    """)
    assert [e for e in events(out) if " BLOCK " in e or " ALLOC " in e] == [
        "0 BLOCK bolt a", "0 ALLOC T1 b gear 1 L2", "0 ALLOC T2 c gear 1 L2"]
