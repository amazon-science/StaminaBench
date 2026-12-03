"""Cancel (see engine/features/cancel.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.warehouse_sim.texts import dropped_picker_pointer


def picking_text(spec, p) -> str:
    if p["picking"] == "STOP":
        return ("Then its tasks that are being picked are dropped too, in the order of their numbers: each picker "
                "that was picking one of them stops at once and becomes `IDLE`, and the task's units are no longer "
                "reserved." + dropped_picker_pointer(spec))
    return ("Its tasks that are being picked are picked to the end as if the order were still open: when the picker "
            "finishes such a task, the simulator writes `PICKED <picker> <task>`, the units leave the lot as usual "
            "and become picked units of the line, and then the line gives its picked units back as said below.")


def restock_text(p) -> str:
    if p["restock"] == "NEW":
        return ("A line that gives back picked units puts them back in stock as a new lot of its item, with those "
                "units on hand and the next lot number: the simulator writes `RESTOCK <lot> <item> <units>`.")
    return "A line that gives back picked units scraps them: they leave the warehouse, and no event is written."


class CancelDef(FeatureDef):
    NAME = "cancel"
    TITLE = "Cancellations"
    ADDED = "Orders can now be cancelled with a CANCEL command"

    def sample_params(self, spec, rnd):
        return {"picking": rnd.choice(("STOP", "FINISH")), "restock": rnd.choice(("NEW", "SCRAP"))}

    def param_changes(self, spec, p, rnd):
        picking = "FINISH" if p["picking"] == "STOP" else "STOP"
        restock = "SCRAP" if p["restock"] == "NEW" else "NEW"
        return [
            ParamChange("picking", picking,
                        "A task of a cancelled order that is being picked is now dropped at once" if picking == "STOP"
                        else "A task of a cancelled order that is being picked is now picked to the end"),
            ParamChange("restock", restock,
                        "The picked units of a cancelled order are now put back in stock as a new lot"
                        if restock == "NEW" else "The picked units of a cancelled order are now scrapped"),
        ]

    def section(self, spec, p):
        if spec.has("holds"):
            states = ("in the state `OPEN` or `HELD`", "is neither `OPEN` nor `HELD`",
                      " A `HELD` order is cancelled like an `OPEN` one.")
        else:
            states = ("in the state `OPEN`", "is not `OPEN`", "")
        return "\n\n".join([
            f"A `CANCEL` command cancels the order that it names when that order is {states[0]}: the "
            "simulator writes `CANCELLED <order>`, and the order terminates in the state `CANCELLED`. When no order "
            f"has that name, or the order {states[1]}, the command does nothing but write `CANCEL_FAILED <name>`, "
            f"with the name of the command.{states[2]}",
            "When an order is cancelled, its waiting tasks are dropped, in the order of their numbers: each one "
            "leaves the task queue, and its units are no longer reserved units of its lot, so that they are free "
            f"units of the lot again. {picking_text(spec, p)} At the cancellation, right after its tasks are dropped, each line of the order that has picked units gives "
            "them back, in line order. " + restock_text(p) + " The units given back are no longer picked units "
            "of the line. The units of a dropped task become needed units of its line again, but the order has "
            "terminated, so they are never allocated. The shipped units of the lines stay as they are, and a "
            "dropped task never comes back.",
        ])

    def commands(self, spec, p):
        return ["`CANCEL at=<tick> name=<order>`: the order is cancelled (see Cancellations)."]

    def workload_notes(self, spec, p):
        return ["The name of a CANCEL command is a word of lowercase letters, which need not be the name of an "
                "order."]

    def events(self, spec, p):
        events = [Event("CANCELLED", "order", "The order was cancelled."),
                  Event("CANCEL_FAILED", "name", "A CANCEL command found no open or held order of that name."
                        if spec.has("holds") else "A CANCEL command found no open order of that name.")]
        if p["restock"] == "NEW":
            events.append(Event("RESTOCK", "lot, item, units", "Picked units of a cancelled order went back to "
                                                                "stock as the new lot."))
        return events

    def states(self, spec, p):
        return [("CANCELLED", "it was cancelled")]

    def termination(self, spec, p):
        return ["When it terminates in the state `CANCELLED`, its tasks and picked units are taken care of as "
                "Cancellations says."]

    def stock_rules(self, spec, p):
        if p["restock"] == "NEW":
            return ["A lot is also created when picked units of a cancelled order go back to stock (see "
                    "Cancellations)."]
        return []

    def report_lines(self, spec, p):
        what = "put back in stock" if p["restock"] == "NEW" else "scrapped"
        return [f"`CANCELLED <n> <units>`, where n is the number of `CANCELLED` events and units is the number of "
                f"picked units of cancelled orders that were {what}."]

    def extra_commands(self, gen, p, focus):
        n = gen.rnd.randint(2, 4) if focus else gen.rnd.choice((0, 0, 1))
        commands = []
        for _ in range(n):
            if gen.orders and gen.chance(0.85):
                o = gen.rnd.choice(gen.orders)
                name, tick = o.name, o.tick + gen.rnd.randint(-1, 8)
            else:
                name, tick = gen.new_name(), gen.rnd.randint(0, 20)
            commands.append((max(0, min(tick, gen.end - 1)), f"CANCEL at={max(0, min(tick, gen.end - 1))} "
                                                             f"name={name}"))
        return commands
