"""Rush (see engine/features/rush.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import Event, FeatureDef, ParamChange


def among_text(spec, p) -> str:
    ranking = ("the order that the allocation policy and then the top-ups give them (see Top-ups)"
               if spec.has("topup") else "the order of the allocation policy")
    if p["among"] == "COMMAND":
        whatever = "whatever the allocation policy and the top-ups" if spec.has("topup") else \
            "whatever the allocation policy"
        return ("Among themselves, the rushed orders come in the order in which they were rushed, the order rushed "
                f"first first, {whatever}. The other orders keep {ranking}.")
    return f"Among themselves, the rushed orders keep {ranking}, and so do the other orders."


def last_text(spec) -> str:
    if not spec.has("topup"):
        return ""
    return (" This rule comes after the rule of Top-ups: once the top-ups have moved the started orders ahead, the "
            "rushed orders move ahead of all the others, so that an order that has started never goes before a "
            "rushed order.")


def preferences(spec) -> list:
    """The sections of the features on whose rules also decide which waiting task a picker takes first."""
    names = []
    if spec.has("zones"):
        names.append("Zones")
    if spec.has("travel") and spec.param("travel", "prefer") == "NEAREST":
        names.append("Aisles")
    return names


def tasks_text(spec, p) -> str:
    others = preferences(spec)
    if not others:
        if p["among"] == "COMMAND":
            return ("the tasks of rushed orders come first, ranked by the order in which their orders were rushed, "
                    "the order rushed first first, and the tasks of one order in the order of their numbers, the "
                    "smallest first. The other tasks come after them, in the task order.")
        return ("the tasks of rushed orders come first, in the task order, and the other tasks come after them, in "
                "the task order.")
    rules = " and ".join(others)
    if p["among"] == "COMMAND":
        groups = ("the tasks of rushed orders come first, ranked by the order in which their orders were rushed, the "
                  "order rushed first first, and the other tasks come after them. So the waiting tasks that the "
                  "picker can take form groups: one group per rushed order, in the order in which the orders were "
                  "rushed, and last the group of the other tasks.")
    else:
        groups = ("the tasks of rushed orders come first, and the other tasks come after them. So the waiting tasks "
                  "that the picker can take form two groups: first the tasks of rushed orders, then the other "
                  "tasks.")
    return (groups + f" This rule comes before the rules of {rules} on which task a picker takes first: the picker "
            "takes a task of the first group that holds a task that it can take, and within that group, the rules "
            f"of {rules}, and then the task order, decide which task it takes.")


class RushDef(FeatureDef):
    NAME = "rush"
    TITLE = "Rush orders"
    ADDED = "Orders can now be rushed with a RUSH command, so that they are allocated and picked first"

    def sample_params(self, spec, rnd):
        return {"among": rnd.choice(("POLICY", "COMMAND"))}

    def param_changes(self, spec, p, rnd):
        new = "COMMAND" if p["among"] == "POLICY" else "POLICY"
        return [ParamChange("among", new, "Rushed orders are now ranked among themselves in the order in which "
                            "they were rushed" if new == "COMMAND" else
                            "Rushed orders are now ranked among themselves by the allocation policy")]

    def section(self, spec, p):
        held = (" It stays rushed while it is `HELD`, and it comes first again once it is released (see Holds)."
                if spec.has("holds") else "")
        other = ", such as `HELD`," if spec.has("holds") else ""
        return "\n\n".join([
            "A `RUSH` command rushes the order that it names when that order is in the state `OPEN` and is not "
            "rushed yet: the simulator writes `RUSHED <order>`, and the order is rushed from then on, until the "
            "end of the run." + held + " When no order has that name, or the order is in any other state" + other
            + " or it is rushed already, the command does nothing but write `RUSH_FAILED <name>`, with the name of "
            "the command.",
            "In every allocation step, the rushed orders that take part come before all the other orders that take "
            "part, whatever the allocation policy." + last_text(spec) + " " + among_text(spec, p) + " A rushed "
            "order takes part in the allocation step under the same rules as any other order.",
            "In the picking step, a picker takes the waiting tasks of rushed orders before the others: among the "
            "waiting tasks that it can take, " + tasks_text(spec, p),
        ])

    def commands(self, spec, p):
        return ["`RUSH at=<tick> name=<order>`: the order is rushed (see Rush orders)."]

    def workload_notes(self, spec, p):
        return ["The name of a RUSH command is a word of lowercase letters, which need not be the name of an "
                "order."]

    def events(self, spec, p):
        return [Event("RUSHED", "order", "The order was rushed."),
                Event("RUSH_FAILED", "name", "A RUSH command could not rush an order of that name.")]

    def alloc_rules(self, spec, p):
        return ["Rushed orders are allocated before the other orders, whatever the allocation policy (see Rush "
                "orders)."]

    def task_rules(self, spec, p):
        return ["A picker takes the tasks of rushed orders before the other tasks (see Rush orders)."]

    def order_report_fields(self, spec, p):
        return ["`<rushed>` is 1 when the order was rushed, and 0 otherwise"]

    def extra_commands(self, gen, p, focus):
        n = gen.rnd.randint(2, 5) if focus else gen.rnd.choice((0, 0, 1))
        commands = []
        for _ in range(n):
            if gen.orders and gen.chance(0.88):
                o = gen.rnd.choice(gen.orders)
                name, tick = o.name, o.tick + gen.rnd.choice((-1, 0, 0, 1, 1, 2, 3, 5))
            else:
                name, tick = gen.new_name(), gen.rnd.randint(0, 20)
            tick = max(0, min(tick, gen.end - 1))
            commands.append((tick, f"RUSH at={tick} name={name}"))
        return commands
