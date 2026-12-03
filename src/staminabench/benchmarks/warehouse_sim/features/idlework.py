"""Idlework (see engine/features/idlework.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.warehouse_sim.texts import ticks_text

AFTERS = (2, 3, 4)
TICKS = (2, 3)


def after_text(n: int) -> str:
    return "1 picking step" if n == 1 else f"{n} picking steps"


def completion_place(spec) -> str:
    """Where sweeps end in the completion step: after the busy pickers and after everything that the other features
    do there before them, in the order of the notes of Ticks."""
    return "after the busy pickers and at the point of the step that Ticks gives"


def find_text(spec, p) -> str:
    if p["find"] == "NONE":
        return "A sweep finds nothing and changes no stock."
    sub = (", which can be a substitute of the item of the task's line (see Substitutes)" if spec.has("subs")
           else "")
    text = ("When a picker ends its sweep and has finished a task before, it then finds a lost unit of the item of "
            f"the lot of the last task that it finished{sub}: of the lots of that item, also lots with no unit on "
            "hand, the one with the most units on hand, and "
            "among those with as many the one with the smallest number, gets 1 more unit on hand, and the "
            "simulator writes `FOUND <picker> <lot>`, right after `SWEPT <picker>`. A picker that has not finished "
            "a task yet finds nothing.")
    if spec.has("expiry"):
        text += (" The lot that gets the unit can be an expired lot: the unit then stays on hand in it and is never "
                 "allocated (see Expiry).")
    return text


class IdleworkDef(FeatureDef):
    NAME = "idlework"
    TITLE = "Sweeps"
    ADDED = "A picker that stays idle for some picking steps now does a sweep, during which it takes no task"

    def sample_params(self, spec, rnd):
        return {"after": rnd.choice(AFTERS), "ticks": rnd.choice(TICKS), "find": rnd.choice(("MOST", "NONE")),
                "stop": rnd.choice(("FINISH", "STOP"))}

    def param_changes(self, spec, p, rnd):
        after = rnd.choice([n for n in AFTERS if n != p["after"]])
        ticks = next(n for n in TICKS if n != p["ticks"])
        find = "NONE" if p["find"] == "MOST" else "MOST"
        stop = "STOP" if p["stop"] == "FINISH" else "FINISH"
        return [
            ParamChange("after", after, f"A picker now begins a sweep after {after_text(after)} in a row at whose "
                                        f"end it is idle, instead of {p['after']}"),
            ParamChange("ticks", ticks, f"A sweep now lasts {ticks_text(ticks)} instead of {p['ticks']}"),
            ParamChange("find", find, "A sweep now finds a lost unit of the item of the picker's last finished task"
                        if find == "MOST" else "A sweep now finds nothing"),
            ParamChange("stop", stop, "A sweep now ends early when the task queue holds a task" if stop == "STOP"
                        else "A sweep now always lasts its full ticks, even when tasks wait"),
        ]

    def section(self, spec, p):
        after = p["after"]
        preempted = ", and after the preemptions (see Preemption)" if spec.has("preempt") else ""
        begin = [
            "A picker that stays `IDLE` does sweeps. Every picker has an idle count, which is 0 at tick 0. At the "
            f"end of the picking step, after the pickers that take a task in that step have taken it{preempted}, "
            "the idle count of each picker that is `IDLE` at that moment grows by 1, and the idle count of every "
            f"picker in any other state becomes 0. Then each `IDLE` picker whose idle count is {after}, one after "
            "another in picker order, begins a sweep: the simulator writes `SWEEP <picker>`, the picker becomes "
            "`SWEEP`, and its idle count becomes 0. A picker that is `SWEEP` takes no task, and it is not `BUSY`, "
            "so its busy ticks do not grow."]
        ticks = p["ticks"]
        stop = ("A sweep can also end earlier: at the start of the picking step, before any picker takes a task, "
                "when the task queue holds at least one task, every picker that is `SWEEP` ends its sweep, one "
                "after another in picker order, and it can then take a task in that picking step like any `IDLE` "
                "picker." if p["stop"] == "STOP" else
                f"A sweep always lasts its {ticks_text(ticks)}, whatever the task queue holds.")
        end = [
            f"A sweep that begins at tick t ends at tick t + {ticks}: in the completion step of that tick, "
            f"{completion_place(spec)}, the pickers whose sweep ends at that tick end it, one after another in "
            f"picker order. {stop} When a picker ends its sweep, the simulator writes `SWEPT <picker>`, and the "
            "picker becomes `IDLE`, so that it can take a task in the picking step of that tick.",
            find_text(spec, p)]
        if spec.has("breaks"):
            found = (", with its `SWEPT` event and, when it finds a lost unit as above, its `FOUND` event"
                     if p["find"] != "NONE" else ", with its `SWEPT` event")
            end.append("A `BREAK` command for a picker that is `SWEEP` first ends its sweep at once, as above"
                       f"{found}, and then the picker, now `IDLE`, begins its break (see Breaks).")
        return "\n\n".join([" ".join(begin), " ".join(end)])

    def events(self, spec, p):
        events = [Event("SWEEP", "picker", "The picker began a sweep."),
                  Event("SWEPT", "picker", "The picker ended its sweep.")]
        if p["find"] == "MOST":
            events.append(Event("FOUND", "picker, lot", "The sweep of the picker found a lost unit, which went to "
                                                        "the lot."))
        return events

    def picker_states(self, spec, p):
        return [("SWEEP", "it does a sweep (see Sweeps)")]

    def stock_rules(self, spec, p):
        if p["find"] == "MOST":
            return ["A sweep can add 1 unit to the units on hand of a lot (see Sweeps)."]
        return []

    def task_rules(self, spec, p):
        return ["A picker that is `SWEEP` is not `IDLE`, so it takes no task (see Sweeps)."]

    def step_notes(self, spec, p):
        preempted = " and after the preemptions" if spec.has("preempt") else ""
        picking = [f"After the pickers have taken their tasks{preempted}, the idle counts of the pickers are "
                   "updated, and idle pickers can begin sweeps (see Sweeps)."]
        if p["stop"] == "STOP":
            picking.insert(0, "Before any of this, at the very start of the step, when the task queue holds a "
                              "task, the sweeps end (see Sweeps).")
        return {"COMPLETION": ["Then the sweeps that end at tick t end (see Sweeps)."], "PICKING": picking}

    def picker_report_fields(self, spec, p):
        return ["`<sweeps>` is the number of sweeps that the picker began"]
