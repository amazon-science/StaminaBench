"""Subs (see engine/features/subs.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import Event, FeatureDef, ParamChange


def way_text(p) -> str:
    if p["way"] == "ONE":
        return ("A `SUB` command makes the item `with` a substitute for the item `item`; it does not make `item` a "
                "substitute for `with`. When it takes effect, the simulator writes `SUB <item> <with>`. When the two "
                "items are the same, or when `with` is already a substitute for `item`, the command does nothing but "
                "write `SUB_FAILED <item> <with>`.")
    return ("A `SUB` command makes the items `item` and `with` substitutes for each other: `with` becomes a "
            "substitute for `item`, and `item` a substitute for `with`. When it takes effect, the simulator writes "
            "`SUB <item> <with>`. When the two items are the same, or when they are already substitutes for each "
            "other, the command does nothing but write `SUB_FAILED <item> <with>`.")


def order_text(p) -> str:
    if p["order"] == "AFTER":
        return ("A line takes units from the lots of its own item first, in the order of the lot policy, and then "
                "from the lots of the substitutes of its item, one substitute after another in the order in which "
                "they became its substitutes, the lots of each in the order of the lot policy.")
    return ("A line takes units from all these lots together in the order of the lot policy, whatever their items, "
            "as if they were lots of its own item.")


def order_fill_text(spec) -> str:
    if spec.fill != "ORDER":
        return ""
    return (" Under the fill rule `ORDER`, each line of the order is checked on its own, against the lots as they are "
            "before the order takes anything, so two lines of the order can count the same units, as when one of "
            "them can take units from the lots of the other's item. When the order takes units, each of its lines in "
            "turn takes as many units as it can, up to its need: a later line can then take fewer units than its "
            "need, and its other units stay needed.")


class SubsDef(FeatureDef):
    NAME = "subs"
    TITLE = "Substitutes"
    ADDED = "An item can now have substitutes, named by SUB commands, whose lots its lines may take units from"

    def sample_params(self, spec, rnd):
        return {"order": rnd.choice(("AFTER", "MIXED")), "way": rnd.choice(("ONE", "TWO"))}

    def param_changes(self, spec, p, rnd):
        order = "MIXED" if p["order"] == "AFTER" else "AFTER"
        way = "TWO" if p["way"] == "ONE" else "ONE"
        return [
            ParamChange("order", order, "A line now takes units from the lots of its item and of its substitutes "
                                        "together in the order of the lot policy" if order == "MIXED" else
                        "A line now takes units from the lots of its substitutes only after the lots of its item"),
            ParamChange("way", way, "A SUB command now makes the two items substitutes for each other"
                        if way == "TWO" else "A SUB command now makes only `with` a substitute for `item`"),
        ]

    def section(self, spec, p):
        third = [
            "When a line takes units from a lot of a substitute, the task holds units of the substitute, and the item "
            "of its `ALLOC` event is the item of the lot, so that the event names the substitute. When a picker "
            "finishes the task, the units leave the lot of the substitute and become picked units of the line: a "
            "line counts the units that it took from the lots of substitutes as its own allocated, picked and "
            "shipped units. In the report, the units on hand and the reserved units of a lot count for the lot's "
            "item, and the need of a line for the line's item."]
        if spec.has("cancel") and spec.param("cancel", "restock") == "NEW":
            third.append("When a line of a cancelled order gives back picked units, the new lot is a lot of the "
                         "line's item, also for the units that it took from the lots of a substitute.")
        return "\n\n".join([
            way_text(p) + " An item can have several substitutes, in the order in which they became its "
            "substitutes. A substitute of a substitute of an item is not a substitute of the item, unless a SUB "
            "command made it one.",
            "From the moment an item has a substitute, a line of the item can take units from the lots of the "
            "substitute too. The lots that a line can take units from are then the lots of its item and of the "
            "substitutes of its item that have free units and that it may use: every rule on which lots a line may "
            "use and on how many units a lot offers holds for the lots of a substitute as for the lots of the "
            "line's item. " + order_text(p) + " The units that a line can take, which the fill rule compares with "
            "its need, count the units that the lots of its substitutes offer it." + order_fill_text(spec),
            " ".join(third),
        ])

    def commands(self, spec, p):
        return ["`SUB at=<tick> item=<item> with=<item>`: an item becomes a substitute for another (see "
                "Substitutes)."]

    def workload_notes(self, spec, p):
        return ["The `item` and the `with` of a SUB command are words of lowercase letters, which can be the same."]

    def events(self, spec, p):
        meaning = ("The item `with` became a substitute for the item." if p["way"] == "ONE" else
                   "The item and `with` became substitutes for each other.")
        return [Event("SUB", "item, with", meaning),
                Event("SUB_FAILED", "item, with", "A SUB command changed no substitute.")]

    def lot_rules(self, spec, p):
        return ["A line can also take units from the lots of the substitutes of its item, in the order that "
                "Substitutes gives (see Substitutes)."]

    def item_report_fields(self, spec, p):
        return ["`<subbed>` is the number of units of the lots of the item that pickers picked for lines of another "
                "item"]

    def extra_commands(self, gen, p, focus):
        n = gen.rnd.randint(1, 3) if focus else gen.rnd.choice((0, 0, 1))
        commands = []
        for _ in range(n):
            a, b = gen.rnd.sample(gen.items, 2)
            if gen.chance(0.08):
                b = a
            tick = min(gen.rnd.randint(0, 14), gen.end - 1)
            commands.append((tick, f"SUB at={tick} item={a} with={b}"))
        return commands
