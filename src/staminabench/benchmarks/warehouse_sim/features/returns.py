"""Returns (see engine/features/returns.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import Event, FeatureDef, ParamChange


def excess_text(p) -> str:
    if p["excess"] == "FAIL":
        return ("The command fails in the same way when its `qty` is larger than the units that the line can "
                "return. Otherwise it returns `qty` units.")
    return ("When its `qty` is larger than the units that the line can return, the command returns only the units "
            "that the line can return. Otherwise it returns `qty` units.")


def mode_text(p) -> str:
    keep = ("the returned units stay shipped units of the line and count as returned, so that the line can never "
            "return them again. Nothing else about the order changes")
    if p["mode"] == "KEEP":
        return f"Whatever the state of the order, {keep}."
    return ("When the order is `OPEN`, the line gets replacements: the returned units are no longer shipped units "
            "and become needed units of the line again, so that the order takes part in allocation steps again and "
            "ships them again. They do not count as returned, so the line can return them again once they are "
            f"shipped again. When the order is in any other state, {keep}.")


class ReturnsDef(FeatureDef):
    NAME = "returns"
    TITLE = "Returns"
    ADDED = "Shipped units can now come back to stock with a RETURN command"

    def sample_params(self, spec, rnd):
        return {"mode": rnd.choice(("KEEP", "REPLACE")), "excess": rnd.choice(("FAIL", "CUT"))}

    def param_changes(self, spec, p, rnd):
        excess = "CUT" if p["excess"] == "FAIL" else "FAIL"
        changes = [ParamChange("excess", excess, "A return of more units than the line can return now fails"
                               if excess == "FAIL" else "A return of more units than the line can return now returns "
                                                        "the units that the line can return")]
        if spec.ship == "PARTIAL":  # under COMPLETE an open order has no shipped unit, so the mode does not show
            mode = "REPLACE" if p["mode"] == "KEEP" else "KEEP"
            changes.append(ParamChange("mode", mode, "Units that an open order returns are now needed again and "
                                                     "shipped again" if mode == "REPLACE" else
                                       "Units that an open order returns now stay shipped units"))
        return changes

    def section(self, spec, p):
        first = [
            "A `RETURN` command brings back shipped units of the line of the command's item in the order that it "
            "names. The order can be in any state. The units that a line can return are its shipped units minus "
            "its returned units, the units that count as returned as said below; at the start of the run, no unit "
            "counts as returned. When no order has the name of the command, when the order has no line of that "
            "item, or when the line can return no unit, the command does nothing but write `RETURN_FAILED <name> "
            "<item>`, with the name and the item of the command. " + excess_text(p),
        ]
        if spec.has("kits"):
            first.append("The lines of an order whose ORDER command had a kit line are the lines of the kit's parts "
                         "(see Kits), so a RETURN command can name a part of the kit, and a RETURN command that "
                         "names the kit fails unless the order has a line of that item.")
        if spec.has("cancel"):
            first.append("A cancelled order can return the units that it shipped before it was cancelled; the "
                         "picked units that its lines gave back at the cancellation are not shipped units.")
        second = [
            "The returned units go back to stock as a new lot of the line's item, with those units on hand and the "
            "next lot number, and the simulator writes `RETURN <order> <lot> <item> <units>`. " + mode_text(p)]
        if spec.has("subs"):
            second.append("The new lot is a lot of the line's item also when the line took some of its units from "
                          "the lots of a substitute (see Substitutes).")
        if spec.has("expiry"):
            second.append("A lot created by a return never expires.")
        return "\n\n".join([" ".join(first), " ".join(second)])

    def commands(self, spec, p):
        return ["`RETURN at=<tick> name=<order> item=<item> qty=<units>`: shipped units of the order come back "
                "(see Returns)."]

    def workload_notes(self, spec, p):
        return ["The name of a RETURN command is a word of lowercase letters, which need not be the name of an "
                "order, its item is a word of lowercase letters, and its `qty` is 1 or more."]

    def events(self, spec, p):
        return [Event("RETURN", "order, lot, item, units", "Shipped units of the item came back from the order as "
                                                           "the new lot."),
                Event("RETURN_FAILED", "name, item", "A RETURN command could not bring back units.")]

    def order_rules(self, spec, p):
        if p["mode"] == "REPLACE":
            return ["A return can turn shipped units of a line of an `OPEN` order into needed units again (see "
                    "Returns)."]
        return []

    def stock_rules(self, spec, p):
        return ["A lot is also created when shipped units come back (see Returns)."]

    def order_report_fields(self, spec, p):
        return ["`<returned>` is the number of units that RETURN commands brought back from the order, over all its "
                "lines"]

    def extra_commands(self, gen, p, focus):
        n = gen.rnd.randint(3, 5) if focus else gen.rnd.choice((0, 0, 1))
        commands = []
        for _ in range(n):
            if gen.orders and gen.chance(0.9):
                o = gen.rnd.choice(gen.orders)
                name, tick = o.name, o.tick + gen.rnd.randint(2, 12)
                item = gen.rnd.choice(o.lines)[0] if gen.chance(0.85) else gen.item()
            else:
                name, tick, item = gen.new_name(), gen.rnd.randint(0, 20), gen.item()
            tick = min(tick, gen.end - 1)
            commands.append((tick, f"RETURN at={tick} name={name} item={item} qty={gen.rnd.randint(1, 3)}"))
        return commands
