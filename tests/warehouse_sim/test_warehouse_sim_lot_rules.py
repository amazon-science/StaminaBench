"""Tests of the two kinds of rules that decide which lots a line takes units from, and of how they meet Quotas, `FIT`
and Substitutes. A lot that a rule says a line may not take units from is not one of the line's lots at all, while
a lot that a rule says offers a line fewer units is still one of them. Each expected output follows from the texts,
as the comments derive it, and each test checks that the sentence it relies on is in the rendered text."""

import random

from staminabench.benchmarks.warehouse_sim.describe import describe_spec, spec_sections
from staminabench.benchmarks.warehouse_sim.engine.features import FEATURES
from staminabench.benchmarks.warehouse_sim.engine.feature import Feature
from staminabench.benchmarks.warehouse_sim.features import DEFS
from staminabench.benchmarks.warehouse_sim.texts import lots_kept_out, lots_offer_fewer
from warehouse_sim_helpers import run, spec_of, with_features

SUBS = {"order": "AFTER", "way": "ONE"}
KEPT_OUT = ("A lot that a rule below says that a line may not take units from, or a lot of an item that a rule below "
            "says that a line may not take units of, is not one of the lots that the line can take units from, "
            "whatever its free units: it offers the line no unit, and the lot policy does not rank it for the line.")
STILL_IN = ("A lot that a rule below says offers a line fewer units than its free units, or none, is still one of "
            "the lots that the line can take units from: the lot policy ranks it like the other lots, and the line "
            "takes from it only the units that it offers.")
FITS = ("A lot fits a line when it is one of the lots that the line can take units from and its free units are at "
        "least the line's need.")


def quota_fit_spec(mode, short="WAIT"):
    return spec_of(pickers=1, lots="FIT", features={"subs": SUBS, "fitlot": {"choice": "BEST", "short": short},
                                                    "quotas": {"quota": 2, "mode": mode, "exempt": "NONE"}})


def allocation(spec):
    return dict(spec_sections(spec))["Allocation"]


def test_a_used_up_soft_quota_keeps_the_lots_of_its_item_out_of_fit():
    # Quota 2, SOFT, FIT (BEST, WAIT), gear a substitute of bolt after bolt's lots. At 1, aa is allocated first
    # (FIFO): L1 (bolt, 4 free) fits its need 2, so it takes 2 from L1 alone, and bolt's units allocated in the step
    # are 2, its quota is used up. When bb's allocation begins, bb may not take units of bolt (Quotas): L1 is not one
    # of the lots that bb's line can take units from, whatever its 2 free units (Allocation), so it cannot fit it.
    # Its lots are then L2 (gear, quota not used up), which fits (3 >= 1): bb takes 1 from L2, an ALLOC that names
    # gear. P1 picks T1 at 1 and T2 at 2. aa ships at 2 and bb at 3. Report: bolt 2 on hand, subbed 0, quota 1 (2
    # allocated at 1); gear 2 on hand, subbed 1 (T2 for a bolt line), quota 0 (1 allocated).
    workload = """
        RECEIVE at=0 item=bolt qty=4
        RECEIVE at=0 item=gear qty=3
        SUB at=0 item=bolt with=gear
        ORDER at=1 name=aa prio=2 lines=bolt:2
        ORDER at=1 name=bb prio=2 lines=bolt:1
        END at=5
    """
    spec = quota_fit_spec("SOFT")
    assert run(spec, workload) == [
        "0 RECEIVE L1 bolt 4", "0 RECEIVE L2 gear 3", "0 SUB bolt gear",
        "1 PLACED aa 2", "1 PLACED bb 1", "1 ALLOC T1 aa bolt 2 L1", "1 ALLOC T2 bb gear 1 L2", "1 PICK P1 T1",
        "2 PICKED P1 T1", "2 PICK P1 T2", "2 SHIP aa 2 0",
        "3 PICKED P1 T2", "3 SHIP bb 1 0",
        "END 5", "ORDER aa SHIPPED 2 2 2 0", "ORDER bb SHIPPED 1 1 3 0", "ITEM bolt 2 0 0 0 1",
        "ITEM gear 2 0 0 1 0", "PICKER P1 2 2",
    ]
    # HARD keeps the quota an offer rule: L1 stays the lot that fits bb (2 free >= 1) and offers it the quota left,
    # 0, so bb takes nothing at 1 (Fitting lots: "the line still takes units only from that lot"); at 2 the quota left
    # is 2 again and L1 (2 free) fits.
    hard = [line for line in run(quota_fit_spec("HARD"), workload) if " ALLOC " in line]
    assert hard == ["1 ALLOC T1 aa bolt 2 L1", "2 ALLOC T2 bb bolt 1 L1"]
    text = describe_spec(spec)
    assert KEPT_OUT in text and FITS in text
    assert ("A line of an order may not take units of an item whose quota is used up when the allocation of the order "
            "begins (see Quotas).") in text
    assert ("when the quota of an item is used up at that moment, the lines of the order may not take units of the "
            "item. The lots of the item are then not among the lots that these lines can take units from, whatever "
            "their free units, and they offer them no unit. This holds also when the item is a substitute of the "
            "line's item, and a line whose own item has its quota used up can still take units from the lots of its "
            "substitutes whose quotas are not used up (see Substitutes).") in text
    assert ("so that the line takes units from a lot of a substitute alone when none of the lots of its own item that "
            "it can take units from fits it and a lot of a substitute does") in text
    assert "no lot of the item offers any unit to the lines of the order" not in text
    hard_text = describe_spec(quota_fit_spec("HARD"))
    assert STILL_IN in hard_text and KEPT_OUT not in hard_text
    assert ("A lot offers a line at most the quota left of the lot's item, and a line takes at most the quota left of "
            "each item in an allocation step (see Quotas).") in hard_text


def test_a_used_up_soft_quota_of_a_substitute_does_not_stop_split():
    # Quota 2, SOFT, FIT (BEST, SPLIT). At 1, aa takes 2 of gear from L2 (5 free, fits): gear's quota is used up. bb
    # needs 2 of bolt: its own lots L1 and L3 have 1 free unit each and do not fit; L2 has 3 free units, but bb may
    # not take units of gear, so L2 is not one of its lots and does not fit it. No lot that bb can take units from
    # fits, so SPLIT takes from all of them, the most free units first and ties by number: 1 from L1, 1 from L3.
    workload = """
        RECEIVE at=0 item=bolt qty=1
        RECEIVE at=0 item=gear qty=5
        RECEIVE at=0 item=bolt qty=1
        SUB at=0 item=bolt with=gear
        ORDER at=1 name=aa prio=2 lines=gear:2
        ORDER at=1 name=bb prio=2 lines=bolt:2
        END at=6
    """
    out = run(quota_fit_spec("SOFT", short="SPLIT"), workload)
    assert [line for line in out if " ALLOC " in line] == [
        "1 ALLOC T1 aa gear 2 L2", "1 ALLOC T2 bb bolt 1 L1", "1 ALLOC T3 bb bolt 1 L3"]
    assert FITS in describe_spec(quota_fit_spec("SOFT", short="SPLIT"))


def test_a_lot_that_a_line_may_not_use_never_fits_but_a_lot_that_offers_none_does():
    # FIT (BEST, WAIT). Locks: L1 (2 free) would fit aa's need 2 with the fewest free units, but a line may not take
    # units from a locked lot, so L1 is not one of aa's lots: L2 (5 free) is the lot that fits, and aa takes 2 from it.
    locked = """
        RECEIVE at=0 item=bolt qty=2
        RECEIVE at=0 item=bolt qty=5
        LOCK at=0 lot=1
        ORDER at=1 name=aa prio=2 lines=bolt:2
        END at=5
    """
    spec = spec_of(pickers=1, lots="FIT", features={"locks": {"waiting": "DROP"},
                                                    "fitlot": {"choice": "BEST", "short": "WAIT"}})
    assert [line for line in run(spec, locked) if " ALLOC " in line] == ["1 ALLOC T1 aa bolt 2 L2"]
    text = allocation(spec)
    assert KEPT_OUT in text and STILL_IN not in text
    # Reservations: L1 holds its 2 free units for zz, so it offers aa none of them, but it is still one of aa's lots,
    # and with its free units, held ones included, it fits aa (2 >= 2) with the fewest free units. aa takes units only
    # from L1, which offers it 0, so it takes nothing at 1 to 3 (its wait grows to 3). The hold of 4 ticks ends at
    # tick 4 in the completion step (EXPIRED_RESERVE), and at 4 L1 offers 2: aa takes 2 from L1.
    reserved = """
        RECEIVE at=0 item=bolt qty=2
        RECEIVE at=0 item=bolt qty=5
        RESERVE at=0 item=bolt qty=2 for=zz
        ORDER at=1 name=aa prio=2 lines=bolt:2
        END at=8
    """
    spec = spec_of(pickers=1, lots="FIT", features={"reserve": {"hold": 4, "short": "PART", "split": "FIRST"},
                                                    "fitlot": {"choice": "BEST", "short": "WAIT"}})
    out = run(spec, reserved)
    assert [line for line in out if " ALLOC " in line or "RESERVE" in line] == [
        "0 RESERVED zz bolt 2", "4 EXPIRED_RESERVE zz bolt 2", "4 ALLOC T1 aa bolt 2 L1"]
    assert "ORDER aa SHIPPED 2 2 5 3" in out
    text = allocation(spec)
    assert STILL_IN in text and KEPT_OUT not in text


def test_scarce_counts_only_the_lot_that_fits_under_fit():
    # SCARCE under FIT (BEST, WAIT): a line counts the units that it can take, which under FIT are the units of the
    # lot that fits it. gear (need 4): L3 (5) fits, so it can take 5. bolt (need 2): L1 and L2 (3 each) fit, the first
    # by number is L1, so it can take 3, although its lots offer 6 in all. bolt (3) comes before gear (5): T1 is
    # bolt's 2 from L1, T2 gear's 4 from L3. P1 picks T1 at 1 and T2 at 2; aa ships its 6 units at 3.
    workload = """
        RECEIVE at=0 item=bolt qty=3
        RECEIVE at=0 item=bolt qty=3
        RECEIVE at=0 item=gear qty=5
        ORDER at=1 name=aa prio=2 lines=gear:4,bolt:2
        END at=6
    """
    spec = spec_of(pickers=1, lots="FIT", features={"fitlot": {"choice": "BEST", "short": "WAIT"},
                                                    "lineorder": {"rule": "SCARCE"}})
    assert run(spec, workload) == [
        "0 RECEIVE L1 bolt 3", "0 RECEIVE L2 bolt 3", "0 RECEIVE L3 gear 5",
        "1 PLACED aa 6", "1 ALLOC T1 aa bolt 2 L1", "1 ALLOC T2 aa gear 4 L3", "1 PICK P1 T1",
        "2 PICKED P1 T1", "2 PICK P1 T2",
        "3 PICKED P1 T2", "3 SHIP aa 6 0",
        "END 6", "ORDER aa SHIPPED 6 6 3 0", "ITEM bolt 4 0 0", "ITEM gear 1 0 0", "PICKER P1 2 2",
    ]
    text = describe_spec(spec)
    assert ("a line that needs 2 units can take 6 units when the lot that fits it offers it 6 units (see Fitting "
            "lots), and it comes after a line that can take 4") in text
    assert "6 units in all" not in text
    # Without FIT the example sums the lots, of the substitutes too with Substitutes.
    fifo = describe_spec(spec.set(lots="FIFO"))
    assert "can take 6 units when the lots of its item offer it 6 units in all" in fifo
    subs = describe_spec(spec.set(lots="FIFO").with_feature("subs", SUBS))
    assert "when the lots of its item and of its substitutes offer it 6 units in all" in subs


def test_inbound_urgent_says_which_lines_may_not_use_an_expected_lot():
    spec = spec_of(features={"inbound": {"use": "ORDER", "who": "URGENT"}})
    text = allocation(spec)
    assert "A line of an order of priority 2 or 3 may not take units from an expected lot (see Inbound)." in text
    assert KEPT_OUT in text
    assert KEPT_OUT not in allocation(spec.with_param("inbound", "who", "ALL"))


def test_the_two_kinds_of_lot_rules_match_the_engine_hooks():
    # The features whose Allocation sentence says "may not take units" are those whose engine overrides `usable` in
    # that mode, and those whose sentence says that a lot offers a line fewer units are those that override `offer`;
    # the general sentences of Allocation appear exactly when such a rule is in force.
    def overrides(name, hook):
        return getattr(FEATURES[name], hook) is not getattr(Feature, hook)

    modes = {"quotas": ("mode", ("HARD", "SOFT")), "counts": ("mode", ("FULL", "LOTS", "TASKS")),
             "inbound": ("who", ("ALL", "URGENT")), "stale": ("retake", ("ANY", "OTHER"))}
    rnd = random.Random(17)
    specs = []
    for d in DEFS:
        if d.RESTRICTS_LOTS:
            spec = with_features(spec_of(), [d.NAME], rnd)
            key, values = modes.get(d.NAME, (None, ()))
            specs += [spec.with_param(d.NAME, key, v) for v in values] or [spec]
    specs.append(with_features(spec_of(), [d.NAME for d in DEFS], rnd))
    assert len(specs) == 20
    for spec in specs:
        rules = {d.NAME: d.lot_rules(spec, spec.params(d.NAME)) for d in DEFS if spec.has(d.NAME)}
        out = [name for name, own in rules.items() if any("may not take units" in s for s in own)]
        fewer = [name for name, own in rules.items()
                 if any(s.startswith(("A lot offers a line", "A lot may offer a line")) for s in own)]
        assert bool(out) == lots_kept_out(spec), (spec.features, out)
        assert bool(fewer) == lots_offer_fewer(spec), (spec.features, fewer)
        assert all(overrides(name, "usable") for name in out), out
        assert all(overrides(name, "offer") for name in fewer), fewer
        text = allocation(spec)
        assert (KEPT_OUT in text) == bool(out) and (STILL_IN in text) == bool(fewer)
