"""Dropship (see engine/features/dropship.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.warehouse_sim.features.customers import credit_waits
from staminabench.benchmarks.warehouse_sim.texts import ticks_text


def when_text(p) -> str:
    if p["when"] == "NEW":
        return "no lot of its item has been created so far, by any command or rule"
    return ("the free units of all the lots of its item add up to 0, which is also the case when the item has no "
            "lot")


class DropshipDef(FeatureDef):
    NAME = "dropship"
    TITLE = "Drop shipping"
    ADDED = "Lines of items that the warehouse has no stock of are now drop-shipped from the supplier"

    def sample_params(self, spec, rnd):
        return {"lead": rnd.randint(2, 5), "when": rnd.choice(("NEW", "EMPTY"))}

    def param_changes(self, spec, p, rnd):
        when = "EMPTY" if p["when"] == "NEW" else "NEW"
        lead = rnd.choice([v for v in range(2, 6) if v != p["lead"]])
        return [
            ParamChange("when", when, "A line is now drop-shipped whenever its item has no free unit when its order "
                                      "is placed" if when == "EMPTY" else
                                      "A line is now drop-shipped only when no lot of its item was ever created"),
            ParamChange("lead", lead, f"Drop-shipped units now arrive {ticks_text(lead)} after they are ordered, "
                                      f"instead of {ticks_text(p['lead'])}"),
        ]

    def section(self, spec, p):
        lead = p["lead"]
        after = " and its `CREDIT` event, when it has one (see Credit)" if credit_waits(spec) else ""
        kits = (" The lines are those of the order as Kits makes them, so that the parts of a kit line are "
                "drop-shipped line by line (see Kits)." if spec.has("kits") else "")
        subs = (" Only the lots of the line's own item count, not those of its substitutes (see Substitutes)."
                if spec.has("subs") else "")
        place = [
            f"When an order is placed, right after its `PLACED` event{after}, its lines are checked one after "
            f"another in line order, and a line is drop-shipped when {when_text(p)}.{kits}{subs} A drop-shipped line "
            "orders all its units from the supplier: the simulator writes `DROPSHIP <order> <item> <units>`, with "
            "the item and the units of the line, and these units are on the way. Units on the way are allocated "
            "units of the line that no task holds: they are not needed, so the line takes no unit for them in the "
            "allocation step, and they are not reserved units of any lot.",
            f"Units ordered at tick t arrive at tick t + {lead}, in the completion step, at the point that Ticks "
            "gives. When the units on the way of several lines arrive at the same tick, they arrive one line after "
            "another, in the order of their `DROPSHIP` events. When the units of a line arrive, they become picked "
            "units of the line, and the simulator writes `SUPPLIED <order> <item> <units>`, with the units that "
            "arrive. They arrive whatever the state of the order, as long as it has not terminated"
            + (", also when it is `HELD` (see Holds)" if spec.has("holds") else "") + ", and the order ships them "
            "as any picked units. Units that would arrive at the tick of the END command or later never arrive, and "
            "they are still allocated units at the end.",
        ]
        rules = ["When an order terminates before its units on the way arrive, they never arrive: they are no "
                 "longer allocated units of the line, and no event is written. Only an order that is placed has "
                 "lines drop-shipped, and only when it is placed: a later receipt of the item changes nothing for the "
                 "units on the way."]
        if spec.ship == "COMPLETE":
            rules.append("The shipping rule is `COMPLETE`, so an order with units on the way does not ship before "
                         "they arrive, as it has allocated units.")
        if spec.has("amend"):
            added = ("A line that an AMEND command adds, and needed units that an amend adds,"
                     if spec.param("amend", "new") == "ADD" else "Needed units that an AMEND command adds")
            rules.append(f"{added} are never drop-shipped, and an amend never cuts units on the way (see "
                         "Amendments).")
        if spec.has("caps") and spec.param("caps", "scope") == "HELD":
            rules.append("Units on the way count as allocated units of their line for the cap (see Caps).")
        if spec.has("snapshot") and spec.param("snapshot", "show") != "TASKS":
            rules.append("In a snapshot, units on the way count in the allocated units of their order (see "
                         "Snapshots).")
        return "\n\n".join(place + [" ".join(rules)])

    def events(self, spec, p):
        return [Event("DROPSHIP", "order, item, units", "The units of the line of the item were ordered from the "
                                                        "supplier."),
                Event("SUPPLIED", "order, item, units", "Units of the line of the item arrived from the supplier.")]

    def order_rules(self, spec, p):
        return ["Allocated units of a line can also be units on the way from the supplier, which no task holds (see "
                "Drop shipping)."]

    def step_notes(self, spec, p):
        return {"COMPLETION": ["Then the units on the way that arrive at tick t arrive (see Drop shipping)."]}

    def item_report_fields(self, spec, p):
        return ["`<dropship>` is the number of units of the item that `DROPSHIP` events ordered, also those that "
                "never arrived"]

    def shape(self, gen, p, focus):
        """In focus, the lots of one item arrive later, so that the early orders of that item are drop-shipped."""
        if not focus:
            return
        item = gen.item()
        for r in gen.receipts:
            if r.item == item:
                r.tick = min(r.tick + 6, 18)
        gen.receipts.sort(key=lambda r: r.tick)
