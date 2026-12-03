"""Holds (see engine/features/holds.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import Event, FeatureDef, ParamChange


def tasks_text(p) -> str:
    if p["tasks"] == "DROP":
        return ("When an order is put on hold, right after its `HELD` event, its waiting tasks are dropped, in the "
                "order of their numbers: each one leaves the task queue, its units are no longer reserved units of "
                "its lot, so that they are free units of the lot again, and its line needs them again. No event is "
                "written for a dropped task, and a dropped task never comes back.")
    return ("When an order is put on hold, its waiting tasks stay in the task queue, and their units stay reserved "
            "units of their lots.")


class HoldsDef(FeatureDef):
    NAME = "holds"
    TITLE = "Holds"
    ADDED = "Orders can now be put on hold with a HOLD command and released with a RELEASE command"
    RESTRICTS_PICKERS = True

    def sample_params(self, spec, rnd):
        return {"tasks": rnd.choice(("KEEP", "DROP"))}

    def param_changes(self, spec, p, rnd):
        new = "DROP" if p["tasks"] == "KEEP" else "KEEP"
        return [ParamChange("tasks", new, "The waiting tasks of an order that is put on hold are now dropped"
                            if new == "DROP" else
                            "The waiting tasks of an order that is put on hold now stay in the task queue")]

    def section(self, spec, p):
        cancel = " and cancelled (see Cancellations)" if spec.has("cancel") else ""
        later = ""
        if spec.has("breaks") and spec.param("breaks", "mode") == "NOW":
            later = (" This holds too for a task of the order that waits in the task queue again after the hold, "
                     "such as the task of a picker that stopped it to go on a break (see Breaks): it is not "
                     "dropped, and it waits until the order is released.")
        return "\n\n".join([
            "A `HOLD` command puts the order that it names on hold when that order is in the state `OPEN`: the "
            "simulator writes `HELD <order>`, and the order enters the state `HELD`. A `RELEASE` command releases "
            "the order that it names when that order is in the state `HELD`: the simulator writes `RELEASED "
            "<order>`, and the order is in the state `OPEN` again. When no order has the name of the command, or "
            "the order is not in that state, either command does nothing but write `HOLD_FAILED <name>`, with the "
            f"name of the command. `HELD` is not a terminal state: a held order can be released{cancel}, and it can "
            "be put on hold again after its release.",
            "An order in the state `HELD` takes no part in the allocation step and does not ship, as both steps take "
            "only orders in the state `OPEN`. Its wait does not grow, and its held ticks grow instead (see Ticks). "
            + tasks_text(p) + " No picker takes a waiting task of an "
            "order in the state `HELD`: in the picking step, a picker passes over such tasks and takes the first "
            f"task in the task order that it can take.{later} The tasks of the order that are being picked are "
            "picked to the end as usual, and their units become picked units of their lines, which the order ships "
            "only after it is released.",
            "A released order takes part in the steps that follow its `RELEASED` event as any `OPEN` order: in the "
            "same tick, it can be allocated in the allocation step and ship in the shipping step, and pickers can "
            "take its waiting tasks in the picking step."
            + (" A `RELEASE` command only ends a hold: an order that no wave has released yet still waits for a wave "
               "before it takes part in an allocation step (see Waves)." if spec.has("waves") else ""),
        ])

    def commands(self, spec, p):
        return ["`HOLD at=<tick> name=<order>`: the order is put on hold (see Holds).",
                "`RELEASE at=<tick> name=<order>`: the order is released from its hold (see Holds)."]

    def workload_notes(self, spec, p):
        return ["The name of a HOLD or RELEASE command is a word of lowercase letters, which need not be the name "
                "of an order."]

    def events(self, spec, p):
        return [Event("HELD", "order", "The order was put on hold."),
                Event("RELEASED", "order", "The order was released from its hold."),
                Event("HOLD_FAILED", "name", "A HOLD or RELEASE command found no order of that name in the state "
                                             "that it needs.")]

    def states(self, spec, p):
        return [("HELD", "it is on hold (see Holds); it has not terminated")]

    def task_rules(self, spec, p):
        return ["No picker takes a waiting task of an order in the state `HELD` (see Holds)."]

    def step_notes(self, spec, p):
        return {"TALLY": ["The held ticks of every `HELD` order grow by 1."]}

    def order_report_fields(self, spec, p):
        return ["`<held>` is the number of tally steps in which the order was `HELD`"]

    def extra_commands(self, gen, p, focus):
        n = gen.rnd.randint(2, 4) if focus else gen.rnd.choice((0, 0, 1))
        commands = []
        for _ in range(n):
            if gen.orders and gen.chance(0.85):
                o = gen.rnd.choice(gen.orders)
                name, tick = o.name, o.tick + gen.rnd.choice((-1, 0, 0, 1, 1, 2, 3, 5))
            else:
                name, tick = gen.new_name(), gen.rnd.randint(0, 20)
            tick = max(0, min(tick, gen.end - 1))
            commands.append((tick, f"HOLD at={tick} name={name}"))
            if gen.chance(0.8):
                back = min(tick + gen.rnd.randint(1, 7), gen.end - 1)
                commands.append((back, f"RELEASE at={back} name={name}"))
        if gen.orders and gen.chance(0.3):
            o = gen.rnd.choice(gen.orders)
            tick = max(0, min(o.tick + gen.rnd.randint(0, 4), gen.end - 1))
            commands.append((tick, f"RELEASE at={tick} name={o.name}"))
        return commands
