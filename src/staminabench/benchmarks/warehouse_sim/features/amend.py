"""Amend (see engine/features/amend.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import Event, FeatureDef, ParamChange


def new_text(p) -> str:
    if p["new"] == "FAIL":
        return "When the order has no line of the item, the amend fails."
    return ("When the order has no line of the item, the amend adds a new line of the item to the order, with `qty` "
            "units ordered, which are all needed. The new line comes last in the line order, after every line that "
            "the order had, so that an order can have more than 3 lines. For the ITEM lines of the report, the item "
            "of a line that an amend added counts as an item that an ORDER command named.")


def cut_text(p) -> str:
    if p["cut"] == "REFUSE":
        return "When the need of the line is smaller than the cut, the amend fails."
    return ("When the need of the line is smaller than the cut, the waiting tasks of the line are dropped one by "
            "one, the task with the largest number first, until the need of the line is at least the cut. Each "
            "dropped task leaves the task queue, its units are no longer reserved units of its lot, so that they are "
            "free units of the lot again, and they are needed units of the line again. No event is written for a "
            "dropped task, and a dropped task never comes back. Then the units ordered of the line become `qty`, and "
            "its need goes down by the cut; the units of the dropped tasks that the cut did not need stay needed. "
            "For example, a line of 6 units with 1 needed unit and the waiting tasks T3 of 2 units and T5 of 3 "
            "units, amended to 2 units, has a cut of 4: T5 is dropped, and the need of 4 covers the cut, so the line "
            "orders 2 units, with a need of 0 and T3 waiting.")


def uncut_text(spec) -> str:
    """The units of a line that a cut never takes."""
    if spec.has("dropship"):
        return ("Units of the line that are picked or shipped, the units of its tasks that are being picked, and its "
                "units on the way from the supplier, which no task holds (see Drop shipping),")
    return "Units of the line that are picked or shipped, and the units of its tasks that are being picked,"


class AmendDef(FeatureDef):
    NAME = "amend"
    TITLE = "Amendments"
    ADDED = "The units of the lines of an open order can now be changed with an AMEND command"

    def sample_params(self, spec, rnd):
        return {"new": rnd.choice(("FAIL", "ADD")), "cut": rnd.choice(("DROP", "REFUSE"))}

    def param_changes(self, spec, p, rnd):
        new = "ADD" if p["new"] == "FAIL" else "FAIL"
        cut = "REFUSE" if p["cut"] == "DROP" else "DROP"
        return [
            ParamChange("new", new, "An AMEND command of an item that the order has no line of now adds a line"
                        if new == "ADD" else "An AMEND command of an item that the order has no line of now fails"),
            ParamChange("cut", cut, "An AMEND command that cuts more units than its line needs now drops waiting "
                        "tasks of the line" if cut == "DROP" else
                        "An AMEND command that cuts more units than its line needs now fails"),
        ]

    def section(self, spec, p):
        other = ", such as `HELD`," if spec.has("holds") else ""
        if spec.ship == "COMPLETE":
            ship = ("Under the shipping rule `COMPLETE`, when an amend leaves an order with a need of 0, no allocated "
                    "unit and picked units, the shipping rule lets the order ship in the shipping step of that tick. "
                    "The rules of other sections that can keep an order from shipping still apply to it.")
        else:
            ship = ("Under the shipping rule `PARTIAL`, an order ships its picked units in the shipping step as "
                    "usual, whatever amends it had.")
        return "\n\n".join([
            "An `AMEND` command amends the order that it names, when that order is in the state `OPEN`: it sets the "
            "units ordered of the order's line of the command's item to `qty`. When the amend takes effect, the "
            "simulator writes `AMENDED <order> <item> <qty>`, with the item and the `qty` of the command. When no "
            f"order has that name, or the order is in any other state{other} or a rule below says that the amend "
            "fails, the command changes nothing and the simulator writes `AMEND_FAILED <name>`, with the name of "
            "the command. The units of an amended order are the sum of the units ordered of its lines as they are "
            "after the amend.",
            new_text(p) + " When the order has a line of the item and `qty` is at least its units ordered, the units "
            "ordered of the line become `qty`, and the units that this adds are needed units of the line. When `qty` "
            "equals the units ordered of the line, the amend takes effect too, although nothing changes: the "
            "simulator writes `AMENDED` as for any amend that takes effect.",
            "When `qty` is smaller than the units ordered of the line, the amend cuts the line by the difference, "
            "the cut. " + uncut_text(spec) + " are never cut: when `qty` is smaller than the sum of these units, "
            "the amend fails. Otherwise "
            "the cut takes needed units of the line first: when the need of the line is at least the cut, the units "
            "ordered of the line become `qty`, and its need goes down by the cut. " + cut_text(p),
            "An amend takes effect in the commands step, and the steps after it see the order as the amend left it. "
            + ship + " When an amend leaves the order with every unit shipped, the order enters the state `SHIPPED` "
            "right after the `AMENDED` event, with no `SHIP` event, and the commands step goes on.",
        ])

    def commands(self, spec, p):
        return ["`AMEND at=<tick> name=<order> item=<item> qty=<units>`: a line of the order is amended (see "
                "Amendments)."]

    def workload_notes(self, spec, p):
        return ["The name of an AMEND command is a word of lowercase letters, which need not be the name of an "
                "order, its item is an item name, which need not be an item of the order, and its `qty` is 1 or "
                "more."]

    def events(self, spec, p):
        return [Event("AMENDED", "order, item, units", "A line of the order of the item now orders the units."),
                Event("AMEND_FAILED", "name", "An AMEND command failed, and it changed nothing.")]

    def order_rules(self, spec, p):
        return ["An AMEND command can change the units ordered of a line of an order, or add a line to it (see "
                "Amendments)." if p["new"] == "ADD" else
                "An AMEND command can change the units ordered of a line of an order (see Amendments)."]

    def report_lines(self, spec, p):
        return ["`AMENDS <amended> <failed> <dropped>`, where amended is the number of `AMENDED` events, failed the "
                "number of `AMEND_FAILED` events and dropped the number of tasks that amends dropped."]

    def extra_commands(self, gen, p, focus):
        n = gen.rnd.randint(2, 5) if focus else gen.rnd.choice((0, 0, 1))
        commands = []
        for _ in range(n):
            if gen.orders and gen.chance(0.9):
                o = gen.rnd.choice(gen.orders)
                name, tick = o.name, o.tick + gen.rnd.choice((-1, 0, 1, 1, 2, 3, 4, 6, 8))
                if gen.chance(0.75):
                    item, qty = gen.rnd.choice(o.lines)
                    qty = max(1, qty + gen.rnd.choice((-4, -3, -2, -2, -1, -1, 0, 1, 2, 3)))
                    if item not in gen.items:  # a kit line (kits): amend a part instead
                        item = gen.item()
                else:
                    item, qty = gen.item(), gen.rnd.randint(1, 5)
            else:
                name, tick, item, qty = gen.new_name(), gen.rnd.randint(0, 20), gen.item(), gen.rnd.randint(1, 5)
            tick = max(0, min(tick, gen.end - 1))
            commands.append((tick, f"AMEND at={tick} name={name} item={item} qty={qty}"))
        return commands
