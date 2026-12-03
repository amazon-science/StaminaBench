"""Preempt (see engine/features/preempt.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.warehouse_sim.texts import and_list


def victims_text(p) -> str:
    return "of priority 3" if p["victims"] == "LOW" else "of priority 2 or 3"


def choose_text(p) -> str:
    return "most" if p["choose"] == "MOST" else "fewest"



def zones_restrict(spec) -> bool:
    """Whether Zones decides which tasks a picker may take (FIXED zones without help), rather than which comes first."""
    z = spec.params("zones")
    return z["mode"] == "FIXED" and z["help"] == "NO"

class PreemptDef(FeatureDef):
    NAME = "preempt"
    TITLE = "Preemption"
    ADDED = ("Waiting tasks of orders of priority 1 can now preempt busy pickers that pick tasks of less urgent "
             "orders")

    def sample_params(self, spec, rnd):
        return {"victims": rnd.choice(("LOW", "ANY")), "choose": rnd.choice(("MOST", "FEWEST"))}

    def param_changes(self, spec, p, rnd):
        victims = "ANY" if p["victims"] == "LOW" else "LOW"
        choose = "FEWEST" if p["choose"] == "MOST" else "MOST"
        return [
            ParamChange("victims", victims,
                        "An urgent task now preempts only pickers that pick tasks of orders of priority 3"
                        if victims == "LOW" else
                        "An urgent task now also preempts pickers that pick tasks of orders of priority 2"),
            ParamChange("choose", choose,
                        f"An urgent task now preempts the picker with the {choose_text({'choose': choose})} "
                        "remaining ticks"),
        ]

    def section(self, spec, p):
        from staminabench.benchmarks.warehouse_sim.describe import restricts  # describe imports the features
        let = (", and that the rules of other sections on which tasks a picker may take would let take the urgent "
               "task if they were `IDLE`" if restricts(spec, "RESTRICTS_PICKERS") else "")
        firsts = [title for name, title in (("rush", "Rush orders"), ("travel", "Aisles"), ("zones", "Zones"),
                                            ("affinity", "Affinity"), ("taskprio", "Task priorities"),
                                            ("putaway", "Putaway"))
                  if spec.has(name) and not (name == "zones" and zones_restrict(spec))]
        examples = ([("a task of a rushed order")] if spec.has("rush") else []) + (
            ["a putaway task"] if spec.has("putaway") else [])
        such = f", such as {and_list(examples, 'or')}" if examples else ""
        rushed = ", and also when the stopped task belongs to a rushed order" if spec.has("rush") else ""
        firsts_text = ("The rules on which task a picker takes first do not count here (see "
                       f"{and_list(firsts)}): an urgent task can preempt a picker also when that picker, if it "
                       f"were `IDLE`, would take another task first{such}{rushed}." if firsts else "")
        first = (", for a picker that picks a batch the first task of its batch (see Batching),"
                 if spec.has("batching") else "")
        first = " ".join([
            "An urgent task is a waiting task of an order in the state `OPEN` whose priority is 1. Urgent tasks "
            "preempt busy pickers at the end of the picking step, after the pickers that take a task in that step "
            "have taken it. The simulator goes through the urgent tasks in the order of their numbers, the "
            "smallest first, and each one preempts at most one picker. The pickers that an urgent task can preempt "
            f"are the `BUSY` pickers whose task{first} is a task of an order in the state `OPEN` {victims_text(p)}{let}. "
            "When there is no such picker, the urgent task stays in the task queue. Otherwise it preempts the one "
            f"with the {choose_text(p)} remaining ticks, and among those with as many, the first in picker order.",
            firsts_text,
        ]).rstrip()
        second = [
            "The preempted picker stops its task at once: the stopped task waits in the task queue again, with its "
            "number and its units, which stay reserved, and the remaining ticks of the picker are lost. The "
            "simulator writes `PREEMPT <picker> <urgent> <stopped>`, with the urgent task and the stopped task. "
            "Then the picker begins the urgent task as a picker does in the picking step: the simulator writes "
            "`PICK <picker> <urgent>`, the urgent task leaves the task queue and is being picked by the picker, and "
            "the picker is `BUSY` with the remaining ticks of a task that it begins (see Picking). The picker now "
            "picks a task of an order of priority 1, so the next urgent tasks cannot preempt it. The urgent tasks of "
            "a picking step are those that wait when its preemptions begin: a task that a preemption of this step "
            "puts back in the task queue preempts no picker in this step. In a later picking step, a stopped task "
            "that waits is urgent like any other waiting task when its order is then `OPEN` with priority 1, also a "
            "task that a picker handed back for any other reason, and the picker that takes a stopped task begins "
            "it anew."]
        if spec.has("batching"):
            second.append("A preempted picker that picks a batch stops the whole batch: every task of its batch waits "
                          "in the task queue again, with its number and its units, and the stopped task of the "
                          "`PREEMPT` event is the first task of the batch. The urgent task is then the first task of "
                          "a new batch, which other waiting tasks join as Batching says, also tasks of the stopped "
                          "batch and other urgent tasks. An urgent task that joined a batch is no longer waiting, so "
                          "it preempts no picker when its turn comes.")
        if spec.has("breaks") and spec.param("breaks", "mode") == "AFTER":
            second.append("A picker whose break is pending can be preempted: its break stays pending (see Breaks).")
        shifts = spec.params("shifts")
        if shifts is not None and (shifts["busy"] == "FINISH" or spec.has("idlework")):
            second.append("A picker whose going off duty is pending can be preempted: it begins the urgent task as "
                          "said above, and its going off duty stays pending (see Shifts).")
        if spec.has("cancel") and spec.param("cancel", "picking") == "FINISH":
            second.append("A picker that picks a task of a cancelled order to the end is never preempted, since "
                          "that order is not `OPEN`.")
        return "\n\n".join([first, " ".join(second)])

    def events(self, spec, p):
        return [Event("PREEMPT", "picker, urgent, stopped", "The urgent task preempted the picker, which stopped "
                                                            "the other task and then begins the urgent one.")]

    def task_rules(self, spec, p):
        return ["At the end of the picking step, urgent tasks can preempt busy pickers (see Preemption)."]

    def step_notes(self, spec, p):
        return {"PICKING": ["Then urgent tasks preempt busy pickers (see Preemption)."]}

    def picker_report_fields(self, spec, p):
        return ["`<preempted>` is the number of times the picker was preempted"]

    def shape(self, gen, p, focus):
        """In focus: the early orders are less urgent and many later ones urgent, so that urgent tasks find busy
        pickers."""
        if not focus:
            return
        half = len(gen.orders) // 2
        for k, o in enumerate(gen.orders):
            if k < half:
                o.prio = 3 if p["victims"] == "LOW" or gen.chance(0.5) else 2
            elif gen.chance(0.6):
                o.prio = 1
