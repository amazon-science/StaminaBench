"""Outage (see engine/features/outage.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import Event, FeatureDef, ParamChange

AGAIN = ("LATER", "ADD", "FAIL")
AGAIN_SUMMARIES = {
    "LATER": "An OUTAGE command during an outage now extends it to the later of the two ends",
    "ADD": "An OUTAGE command during an outage now extends it by its ticks",
    "FAIL": "An OUTAGE command during an outage now fails",
}


def again_text(p) -> str:
    if p["again"] == "LATER":
        return ("When the warehouse is down already, the command extends the outage that is going on: its end "
                "becomes the later of its end and t + ticks, so that it stays as it was when t + ticks is not later, "
                "and the simulator writes `DOWN <tick>`, with the end of the outage after the command.")
    if p["again"] == "ADD":
        return ("When the warehouse is down already, the command extends the outage that is going on by `ticks` "
                "ticks: its end moves `ticks` ticks later, and the simulator writes `DOWN <tick>`, with its new end.")
    return ("When the warehouse is down already, the command does nothing but write `OUTAGE_FAILED <tick>`, with the "
            "end of the outage that is going on.")


def busy_text(spec, p) -> str:
    if p["busy"] == "HOLD":
        text = ("A picker that is `BUSY` while the warehouse is down keeps its task and stays `BUSY`: in the "
                "completion step of every tick at which the warehouse is down, its remaining ticks do not go down, "
                "and its busy ticks grow in the tally step as usual. For example, a picker that is `BUSY` with 2 "
                "remaining ticks after the completion step of tick 5, at which an OUTAGE command with `ticks=3` takes "
                "effect, still has 2 remaining ticks after the completion steps of ticks 6 and 7; the outage ends at "
                "tick 8, and the picker finishes its task in the completion step of tick 9 instead of tick 7.")
        if spec.has("batching"):
            text += " A picker that picks a batch keeps every task of its batch (see Batching)."
        return text
    text = ("When an outage begins, right after its `DOWN` event, every picker that is `BUSY` hands its task back, one "
            "after another in picker order: the task waits in the task queue again, with its number and its units, "
            "which stay reserved, the remaining ticks of the picker are lost, and the picker becomes `IDLE`. No event "
            "is written for it.")
    if spec.has("batching"):
        text += (" Every other task of the batch of such a picker waits in the task queue again in the same way "
                 "(see Batching).")
    if spec.has("breaks") and spec.param("breaks", "mode") == "AFTER":
        text += (" A picker that has a pending break begins it right after it hands its task back: the simulator "
                 "writes `BREAK <picker> <ticks>`, and the picker becomes `AWAY` (see Breaks).")
    if spec.has("cancel") and spec.param("cancel", "picking") == "FINISH":
        text += (" A task that a picker hands back waits in the task queue again even when its order is cancelled: "
                 "it is taken and picked like any other waiting task, and when a picker finishes it, its line gives "
                 "the picked units back as Cancellations says.")
    if spec.has("shifts"):
        text += (" A picker whose going off duty is pending (see Shifts) and that does not begin a break then is "
                 "`IDLE` after it hands its task back, and it goes off duty at the point of the shifts in the next "
                 "completion step, as Shifts says for an `IDLE` picker whose going off duty is pending.")
    text += " As no picker takes a task while the warehouse is down, no picker is `BUSY` then"
    return text + (", and a command that extends an outage hands back no task." if p["again"] != "FAIL" else ".")


def going_on(spec) -> str:
    """The rules of other features on pickers and shipments that go on while the warehouse is down."""
    texts = []
    if spec.has("breaks"):
        texts.append("While the warehouse is down, breaks begin and end as Breaks says: a picker that comes back from "
                     "a break is `IDLE`, but it takes no task before the outage ends.")
    if spec.has("shifts"):
        texts.append("Pickers go off duty and come back on duty during an outage as Shifts says.")
    if spec.has("fatigue"):
        texts.append("Pickers become tired and are rested during an outage as Fatigue says.")
    if spec.has("packing"):
        texts.append("Orders start and finish packing in the shipping step during an outage as Packing says.")
    if spec.has("carriers"):
        texts.append("An outage does not change the pickup ticks of Carriers.")
    return " ".join(texts)


def meetings(spec, p) -> str:
    texts = [going_on(spec)] if going_on(spec) else []
    if spec.has("waves"):
        texts.append("No wave happens while the warehouse is down, as a wave happens at the start of the allocation "
                     "step: the orders that wait for a wave are released at the next wave tick at which the warehouse "
                     "is not down (see Waves).")
    if spec.has("credit") and spec.param("credit", "mode") == "WAIT":
        texts.append("The orders that Credit keeps out are checked only at the start of an allocation step that takes "
                     "place (see Credit).")
    if spec.has("customers"):
        texts.append("The orders that the maximum of Customers keeps out are counted only at the start of an "
                     "allocation step that takes place (see Customers).")
    if spec.has("reorder"):
        texts.append("The positions of the items are checked only at the end of an allocation step that takes place, "
                     "so that no item is ordered from the supplier while the warehouse is down; units ordered before "
                     "arrive at their tick as usual (see Reorder).")
    if spec.has("alerts") and spec.param("alerts", "check") == "ALLOCATION":
        texts.append("The stock of the items is checked only at the end of an allocation step that takes place, so "
                     "that no check is made while the warehouse is down (see Stock alerts).")
    if spec.has("putaway"):
        texts.append("No picker takes a putaway task while the warehouse is down, as pickers take them in the picking "
                     "step; a `STORING` picker goes on with its putaway, and its remaining ticks go down in the "
                     "completion step as usual (see Putaway).")
    if spec.has("preempt"):
        texts.append("No urgent task preempts a picker while the warehouse is down (see Preemption).")
    if spec.has("idlework"):
        texts.append("As the picking step does not take place, the idle counts of the pickers stay as they are while "
                     "the warehouse is down, no sweep begins and no sweep ends early; a sweep that is going on ends at "
                     "its end tick as usual (see Sweeps).")
    return " ".join(texts)


class OutageDef(FeatureDef):
    NAME = "outage"
    TITLE = "Outage"
    ADDED = "The warehouse can now be stopped for some ticks with an OUTAGE command"

    def sample_params(self, spec, rnd):
        return {"again": rnd.choice(AGAIN), "busy": rnd.choice(("HOLD", "HANDBACK"))}

    def param_changes(self, spec, p, rnd):
        busy = "HANDBACK" if p["busy"] == "HOLD" else "HOLD"
        return [ParamChange("again", v, AGAIN_SUMMARIES[v]) for v in AGAIN if v != p["again"]] + [
            ParamChange("busy", busy, "A busy picker now hands its task back when an outage begins"
                        if busy == "HANDBACK" else "A busy picker now keeps its task during an outage")]

    def section(self, spec, p):
        first = ("An `OUTAGE` command stops the warehouse for `ticks` ticks. When it takes effect at tick t and the "
                 "warehouse is not down, an outage begins: the warehouse is down from then on, the end of the outage "
                 "is tick t + ticks, and the simulator writes `DOWN <tick>`, with the end of the outage. "
                 + again_text(p))
        second = ("An outage ends at its end tick, at the start of the completion step, before the busy pickers: the "
                  "simulator writes `UP`, and the warehouse is no longer down, so that every step of that tick takes "
                  "place as usual. When the end of an outage is at or after the `at` of the END command, the "
                  "warehouse is down until the simulation ends, and no `UP` is written. As an outage ends before the "
                  "commands of its end tick take effect, an OUTAGE command at that tick begins a new outage.")
        third = ("While the warehouse is down, the allocation step and the picking step do not take place: no order "
                 "is allocated, no picker takes a task, and nothing that the other sections say happens in these "
                 "steps, or at their start or end, happens. So an outage that begins at tick t takes away the "
                 "allocation and picking steps of the ticks from t to its end minus 1, whatever the order of these "
                 "two steps. The completion, commands, shipping and tally steps take place as usual, with everything "
                 "that the other sections say happens in them, except that the remaining ticks of the `BUSY` pickers "
                 "do not go down in the completion step. " + busy_text(spec, p))
        sections = [first, second, third]
        if meetings(spec, p):
            sections.append(meetings(spec, p))
        return "\n\n".join(sections)

    def commands(self, spec, p):
        return ["`OUTAGE at=<tick> ticks=<ticks>`: the warehouse stops for some ticks (see Outage)."]

    def workload_notes(self, spec, p):
        return ["The `ticks` of an OUTAGE command is 1 or more."]

    def events(self, spec, p):
        events = [Event("DOWN", "tick", "The warehouse is down until the tick, the end of the outage."),
                  Event("UP", "none", "The outage ended.")]
        if p["again"] == "FAIL":
            events.append(Event("OUTAGE_FAILED", "tick", "An OUTAGE command found the warehouse down until the tick."))
        return events

    def alloc_rules(self, spec, p):
        return ["No allocation step takes place while the warehouse is down (see Outage)."]

    def task_rules(self, spec, p):
        return ["No picker takes a task while the warehouse is down, as the picking step does not take place (see "
                "Outage)."]

    def pick_rules(self, spec, p):
        if p["busy"] == "HOLD":
            return ["While the warehouse is down, the remaining ticks of the busy pickers do not go down (see Outage)."]
        return ["When an outage begins, the busy pickers hand their tasks back (see Outage)."]

    def step_notes(self, spec, p):
        skipped = ["This step does not take place while the warehouse is down (see Outage)."]
        return {"COMPLETION": ["First, before the busy pickers, the outage whose end is tick t ends (see Outage). "
                               "While the warehouse is down, the remaining ticks of the busy pickers do not go "
                               "down."],
                "ALLOCATION": skipped, "PICKING": skipped,
                "TALLY": ["The down ticks grow by 1 when the warehouse is down (see Outage)."]}

    def report_lines(self, spec, p):
        return ["`OUTAGES <outages> <down> <stood> <handed>`, where outages is the number of outages that began, down "
                "the number of tally steps at which the warehouse was down, also those of an outage that has not "
                "ended at the end, stood the number of times that the remaining ticks of a `BUSY` picker did not go "
                "down in a completion step because the warehouse was down, and handed the number of times that a "
                "`BUSY` picker handed its task back when an outage began."]

    def extra_commands(self, gen, p, focus):
        n = gen.rnd.randint(2, 3) if focus else gen.rnd.choice((0, 0, 1))
        commands = []
        last = None
        for _ in range(n):
            if last is not None and gen.chance(0.5):
                tick = last[0] + gen.rnd.randint(0, last[1])  # during the outage before, or at its end
            else:
                tick = gen.rnd.randint(0, min(gen.end - 1, 20))
            tick = min(tick, gen.end - 1)
            ticks = gen.rnd.choice((1, 2, 2, 3, 4))
            last = (tick, ticks)
            commands.append((tick, f"OUTAGE at={tick} ticks={ticks}"))
        return commands
