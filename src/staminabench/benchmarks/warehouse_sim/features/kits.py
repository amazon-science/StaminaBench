"""Kits (see engine/features/kits.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import Event, FeatureDef, ParamChange

KIT_NAMES = ("toolkit", "bundle", "starter", "combo", "repairset")


def place_text(p) -> str:
    if p["place"] == "INLINE":
        return ("The lines of the order are made from the lines of the command, one after another in the order of "
                "the key `lines`.")
    return ("The lines of the order are made from the lines of the command: first from its ordinary lines, in the "
            "order of the key `lines`, and then from its kit lines, in the order of the key `lines`.")


def example_text(p) -> str:
    lines = "nut 3, bolt 4 and gear 3" if p["place"] == "INLINE" else "nut 3, gear 3 and bolt 4"
    return (f"For example, when a kit `box` has the parts `bolt:2,nut:1`, an order with `lines=nut:1,box:2,gear:3` "
            f"gets the lines {lines}, in this line order.")


def ship_text(p) -> str:
    if p["ship"] == "TOGETHER":
        return ("An order that has a part line does not ship in a shipping step in which one of its part lines has "
                "needed or allocated units: it ships only once all the units of its part lines that it has not "
                "shipped are picked, and then it ships as the shipping rule says. An order without a part line "
                "ships as the shipping rule says.")
    return "A part line is a line like any other, and an order with part lines ships as the shipping rule says."


class KitsDef(FeatureDef):
    NAME = "kits"
    TITLE = "Kits"
    ADDED = "Kits can now be defined with a KIT command, and an order of a kit gets the kit's parts"
    RESTRICTS_SHIPPING = True

    def sample_params(self, spec, rnd):
        return {"ship": rnd.choice(("TOGETHER", "APART")), "place": rnd.choice(("INLINE", "LAST"))}

    def param_changes(self, spec, p, rnd):
        place = "LAST" if p["place"] == "INLINE" else "INLINE"
        changes = [ParamChange("place", place, "The lines that kits give to an order now come after its ordinary "
                                               "lines" if place == "LAST" else
                               "The lines of an order are now made in the order of the key `lines`, kit lines "
                               "included")]
        if spec.ship == "PARTIAL":  # under COMPLETE an order ships only when all is picked anyway
            ship = "APART" if p["ship"] == "TOGETHER" else "TOGETHER"
            changes.append(ParamChange("ship", ship, "An order with part lines now ships only once its part lines "
                                                     "are picked in full" if ship == "TOGETHER" else
                                       "An order with part lines now ships as the shipping rule says"))
        return changes

    def section(self, spec, p):
        return "\n\n".join([
            "A `KIT` command defines a kit, an item that is made of parts. Its key `parts` is a list of parts "
            "separated by commas, without spaces, each `<item>:<n>`: one unit of the kit is made of n units of that "
            "item. When the command takes effect, the kit is defined with these parts, and the simulator writes "
            "`KIT <kit> <units>`, where units is the sum of the n of its parts. A KIT command for a kit that is "
            "already defined defines it again: its new parts replace the old ones for the orders placed from then "
            "on, and the orders placed before keep their lines.",
            "When an ORDER command takes effect, each line of its key `lines` whose item is a kit defined at that "
            "moment is a kit line, and its other lines are ordinary lines. A line whose item becomes a kit only "
            "later is an ordinary line, and it stays one. " + place_text(p) + " An ordinary line of k units gives "
            "k units of its item to the order, and a kit line of k units gives k × n units of each part of the kit, "
            "part after part in the order of its `parts`. Units of an item go to the order's line of that item when "
            "the order has one already, which then orders them on top of its units; otherwise they make a new line "
            "of the order, last in its line order. So the order has one line per item, and it can have more than 3 "
            "lines. " + example_text(p) + " The units of the order, and those of its `PLACED` event, are the units "
            "of these lines. A line of the order that got units from a kit line is a part line.",
            ship_text(p) + " For the ITEM lines of the report, an ORDER command names the items of the lines of its "
            "order: the parts of its kit lines, and not the kits.",
        ])

    def commands(self, spec, p):
        return ["`KIT at=<tick> item=<kit> parts=<parts>`: a kit is defined (see Kits)."]

    def workload_notes(self, spec, p):
        return ["The item of a KIT command is a word of lowercase letters that no RECEIVE command names and that is "
                "no part of a KIT command; it can be the item of lines of ORDER commands, before and after the KIT "
                "command. The `parts` of a KIT command has 1 to 3 parts, their items differ, and each n is 1 or "
                "more."]

    def events(self, spec, p):
        return [Event("KIT", "kit, units", "The kit was defined; units is the number of units of parts in one unit "
                                           "of the kit.")]

    def order_rules(self, spec, p):
        return ["The lines of an order whose ORDER command names a kit that is defined when the command takes "
                "effect are made as Kits says, and their line order is then not always the order of the key `lines`."]

    def order_report_fields(self, spec, p):
        return ["`<kits>` is the sum of the units k of the kit lines of the order's ORDER command, the units of "
                "the kits ordered and not the units of their parts, 0 when it had none"]

    def shape(self, gen, p, focus):
        from staminabench.benchmarks.warehouse_sim.sessions import ReceiveCmd  # here, as sessions imports the features
        kits = gen.rnd.sample(KIT_NAMES, gen.rnd.choice((1, 2)))
        for o in gen.orders:
            if not gen.chance(0.5 if focus else 0.15):
                continue
            k = gen.rnd.choice((1, 1, 2))
            line = (gen.rnd.choice(kits), k)
            if len(o.lines) < 3 and gen.chance(0.6):
                o.lines.insert(gen.rnd.randint(0, len(o.lines)), line)
            else:
                o.lines[gen.rnd.randrange(len(o.lines))] = line
            tick = 0 if gen.chance(0.3) else gen.rnd.randint(0, 16)
            gen.receipts.append(ReceiveCmd(tick, gen.item(), gen.rnd.randint(2 * k, 4 * k)))
        gen.receipts.sort(key=lambda r: r.tick)

    def extra_commands(self, gen, p, focus):
        commands = []
        for kit in KIT_NAMES:
            ticks = [o.tick for o in gen.orders if any(item == kit for item, _ in o.lines)]
            if not ticks:
                continue
            first = max(0, min(ticks) + (gen.rnd.randint(1, 4) if gen.chance(0.1) else -gen.rnd.randint(0, 3)))
            again = [first + gen.rnd.randint(1, 6)] if gen.chance(0.3 if focus else 0.1) else []
            for tick in [first] + again:
                tick = min(tick, gen.end - 1)
                parts = gen.rnd.sample(gen.items, min(len(gen.items), gen.rnd.choice((1, 2, 2, 3))))
                text = ",".join(f"{item}:{gen.rnd.choice((1, 1, 2))}" for item in parts)
                commands.append((tick, f"KIT at={tick} item={kit} parts={text}"))
        return commands
