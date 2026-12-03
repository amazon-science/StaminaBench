"""Reprio (see engine/features/reprio.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.warehouse_sim.texts import and_list

DOWN = ("FAIL", "KEEP", "DROP")
DOWN_SUMMARIES = {
    "FAIL": "A PRIO command that would make an order less urgent now fails",
    "KEEP": "A PRIO command that makes an order less urgent now takes effect and leaves its tasks as they are",
    "DROP": "A PRIO command that makes an order less urgent now takes effect and drops its waiting tasks",
}


def down_text(p) -> str:
    if p["down"] == "FAIL":
        return "So a PRIO command can only make an order more urgent, and the tasks of the order stay as they are."
    if p["down"] == "KEEP":
        return ("A PRIO command can make an order more urgent or less urgent, and the tasks of the order stay as they "
                "are.")
    return ("A PRIO command can make an order more urgent or less urgent. When it makes it less urgent, that is, when "
            "`prio` is larger than its priority before, the order gives up its waiting tasks: right after the `PRIO` "
            "event, they are dropped, in the order of their numbers: each one leaves the task queue, its units are no "
            "longer reserved units of its lot, and its line needs them again. No event is written for a dropped task, "
            "and a dropped task never comes back. Its tasks that are being picked are picked as usual. When the "
            "command makes the order more urgent, its tasks stay as they are.")


class ReprioDef(FeatureDef):
    NAME = "reprio"
    TITLE = "Priority changes"
    ADDED = "The priority of an order can now be changed with a PRIO command"

    def sample_params(self, spec, rnd):
        return {"down": rnd.choice(DOWN)}

    def param_changes(self, spec, p, rnd):
        return [ParamChange("down", v, DOWN_SUMMARIES[v]) for v in DOWN if v != p["down"]]

    def section(self, spec, p):
        fail = p["down"] == "FAIL"
        valid = ("`prio` is more urgent than its priority, that is, smaller" if fail else
                 "`prio` is not its priority already")
        failures = ["When no order has that name", "when the order has terminated",
                    "when `prio` is its priority already or less urgent" if fail else
                    "when `prio` is its priority already"]
        held = " A `HELD` order changes its priority like an `OPEN` one (see Holds)." if spec.has("holds") else ""
        first = ("A `PRIO` command changes the priority of the order that it names to `prio`. It takes effect when "
                 f"that order has not terminated, whatever its state, and {valid}: "
                 "the simulator writes `PRIO <order> <prio>`, and from then on the priority of the order is `prio`. "
                 f"{and_list(failures, 'or')}, the command does nothing but write `PRIO_FAILED "
                 f"<name>`, with the name of the command.{held} " + down_text(p))
        second = ("From its `PRIO` event on, the new priority is the priority of the order for every rule that reads "
                  "priorities, at the moment the rule reads it: the allocation step of the tick of the command, "
                  "which comes after the commands step, already sees the new priority.")
        readers = (["the orders that a wave releases (see Waves)" if spec.has("waves")
                      and spec.param("waves", "mode") == "PRIORITY" else ""]
                   + ["whether a line is protected (see Safety stock)" if spec.has("safety") else ""]
                   + ["which waiting tasks are urgent and which busy pickers they can preempt (see Preemption)"
                      if spec.has("preempt") else ""])
        readers = [r for r in readers if r]
        if readers:
            second += " This holds for " + and_list(readers) + ", among others."
        if spec.has("aging"):
            second += (" A PRIO command that takes effect sets the aging count of the order to 0 (see Aging), "
                       "whatever the new priority: its aging starts again, and the order can be promoted again "
                       "later, also when it was promoted twice before.")
        return "\n\n".join([first, second])

    def commands(self, spec, p):
        return ["`PRIO at=<tick> name=<order> prio=<prio>`: the priority of the order changes (see Priority changes)."]

    def workload_notes(self, spec, p):
        return ["The name of a PRIO command is a word of lowercase letters, which need not be the name of an order, "
                "and its `prio` is 1, 2 or 3."]

    def events(self, spec, p):
        return [Event("PRIO", "order, prio", "The priority of the order changed to the priority."),
                Event("PRIO_FAILED", "name", "A PRIO command changed no priority.")]

    def order_rules(self, spec, p):
        return ["A PRIO command can change the priority of an order (see Priority changes)."]

    def order_report_fields(self, spec, p):
        return ["`<prios>` is the number of `PRIO` events of the order"]

    def extra_commands(self, gen, p, focus):
        n = gen.rnd.randint(2, 4) if focus else gen.rnd.choice((0, 0, 1))
        commands = []
        for _ in range(n):
            if gen.orders and gen.chance(0.85):
                o = gen.rnd.choice(gen.orders)
                name, tick = o.name, o.tick + gen.rnd.randint(-1, 8)
                prios = [v for v in (1, 2, 3) if v != o.prio] if gen.chance(0.85) else [1, 2, 3]
            else:
                name, tick, prios = gen.new_name(), gen.rnd.randint(0, 20), [1, 2, 3]
            tick = max(0, min(tick, gen.end - 1))
            commands.append((tick, f"PRIO at={tick} name={name} prio={gen.rnd.choice(prios)}"))
        return commands
