"""Checks (see engine/features/checks.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.warehouse_sim.texts import and_list, ticks_text

ORDINALS = {2: "2nd", 3: "3rd", 4: "4th"}


def count_text(p) -> str:
    if p["count"] == "PICKER":
        return ("Each picker has its own count of the ends of its pickings, which is 0 at tick 0. Each end of a "
                "picking adds 1 to the count of the picker.")
    return ("The warehouse has one count of the ends of the pickings of all its pickers together, which is 0 at tick "
            "0. Each end of a picking adds 1 to this count, whichever picker it is; within one completion step, the "
            "pickers are taken one after another in picker order, so that their ends of pickings count in that "
            "order.")


def stops_text(spec) -> str:
    """The rules of other sections that stop or drop a task that is being picked."""
    rules = []
    if spec.has("cancel") and spec.param("cancel", "picking") == "STOP":
        rules.append("a cancellation (see Cancellations)")
    if spec.has("due") and spec.param("due", "late") == "CLOSE":
        rules.append("the closing of a late order (see Due ticks)")
    if spec.has("breaks") and spec.param("breaks", "mode") == "NOW":
        rules.append("a break (see Breaks)")
    if spec.has("shifts") and spec.param("shifts", "busy") == "HANDBACK":
        rules.append("the end of a shift (see Shifts)")
    if spec.has("preempt"):
        rules.append("a preemption (see Preemption)")
    if spec.has("outage") and spec.param("outage", "busy") == "HANDBACK":
        rules.append("the start of an outage (see Outage)")
    return f", as {and_list(rules, 'or')} can do" if rules else ""


def ticks_rules(spec) -> list:
    """The sections whose rules change the remaining ticks with which a picker begins a task."""
    names = [("batching", "Batching"), ("sizes", "Sizes"), ("fatigue", "Fatigue"), ("travel", "Aisles")]
    return [title for name, title in names if spec.has(name)]


class ChecksDef(FeatureDef):
    NAME = "checks"
    TITLE = "Checks"
    ADDED = "Pickers now check some of their tasks before they finish them"

    def sample_params(self, spec, rnd):
        return {"every": rnd.randint(2, 4), "ticks": rnd.choice((1, 2)), "count": rnd.choice(("PICKER", "WAREHOUSE"))}

    def param_changes(self, spec, p, rnd):
        every = rnd.choice([v for v in (2, 3, 4) if v != p["every"]])
        ticks = 2 if p["ticks"] == 1 else 1
        count = "WAREHOUSE" if p["count"] == "PICKER" else "PICKER"
        return [
            ParamChange("count", count,
                        "The ends of pickings are now counted for all the pickers together, so that every "
                        f"{ORDINALS[p['every']]} of them in the warehouse is checked" if count == "WAREHOUSE" else
                        "The ends of pickings are now counted for each picker on its own, so that every "
                        f"{ORDINALS[p['every']]} of them of a picker is checked"),
            ParamChange("every", every, f"The checks now come at every {ORDINALS[every]} end of a picking, instead of "
                                        f"every {ORDINALS[p['every']]}"),
            ParamChange("ticks", ticks, f"A check now takes {ticks_text(ticks)}, instead of {ticks_text(p['ticks'])}"),
        ]

    def section(self, spec, p):
        n, ticks = p["every"], p["ticks"]
        ends = [
            "The picking of a task ends in the completion step in which the remaining ticks of the `BUSY` picker "
            "that picks it reach 0, whatever the state of its order, except when they reach 0 at the end of a check "
            "(see below). "
            + count_text(p),
            f"When the count that an end of a picking reaches is a multiple of {n}, the task is checked: instead of "
            "finishing it, the picker begins a check of the task, the simulator writes `CHECK <picker> <task>`, and "
            f"the picker stays `BUSY`, with its task and {ticks_text(ticks)} remaining. So the {ORDINALS[n]} end of a "
            f"picking is checked, then the {ORDINALS[2 * n] if 2 * n in ORDINALS else str(2 * n) + 'th'}, and so on. "
            "The check goes on in the completion steps that follow as a picking does: the remaining ticks of the "
            "picker go down by 1 in each, and in the completion step in which they reach 0, the picker finishes the "
            "task as Picking says: the simulator writes `PICKED <picker> <task>`, the task's units leave its lot and "
            "become picked units of its line, and the picker becomes `IDLE`. This finish is not the end of a "
            f"picking, and it does not count. A check that begins at tick t ends at tick t + {ticks}.",
        ]
        if spec.has("batching"):
            ends.append(
                "When the picking of a batch ends (see Batching), each task of the batch adds 1 to the count, one "
                "after another in the order of their numbers, the smallest first. When the count reaches a multiple "
                f"of {n} at one of them, the whole batch is checked: the simulator writes `CHECK <picker> <task>` "
                f"once, with the first task of the batch at which the count reached a multiple of {n}, and the "
                f"picker stays `BUSY` with all the tasks of the batch and {ticks_text(ticks)} remaining. When these "
                "reach 0, the picker finishes all the tasks of the batch as Batching says. The tasks of the batch "
                "after the one that the `CHECK` event names count too.")
        during = [
            "During a check, the picker is `BUSY` and its task is being picked: its busy ticks grow, its remaining "
            "ticks are those of the check, and the rules of other sections on `BUSY` pickers and on tasks that are "
            "being picked apply to it as usual. When the task is stopped or dropped during its check"
            + stops_text(spec) + ", the check ends with it, and no `PICKED` event is written for it. A stopped task "
            "waits in the task queue again: a picker that begins it again later picks it anew, and the end of that "
            "picking counts again.",
            "A task is finished only at its `PICKED` event, so that what the rules of other sections make happen "
            "when a picker finishes a task happens after the check.",
        ]
        rules = ticks_rules(spec)
        if rules:
            during.append(f"A check always takes {ticks_text(ticks)}: the rules of {and_list(rules)} on the remaining "
                          "ticks with which a picker begins a task do not change the ticks of a check.")
        return "\n\n".join([" ".join(ends), " ".join(during)])

    def events(self, spec, p):
        return [Event("CHECK", "picker, task", "The picking of the task ended, and the picker began to check it "
                                               "(see Checks).")]

    def pick_rules(self, spec, p):
        return ["A picker whose remaining ticks reach 0 can check its task before it finishes it (see Checks)."]

    def picker_report_fields(self, spec, p):
        return ["`<checks>` is the number of its `CHECK` events"]
