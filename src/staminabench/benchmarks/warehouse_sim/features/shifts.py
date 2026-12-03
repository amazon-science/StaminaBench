"""Shifts (see engine/features/shifts.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.warehouse_sim.texts import after_picked, and_list, picking_droppers, ticks_text


def first_shifts(spec, p) -> str:
    if spec.pickers == 1:
        return f"The first shift of P1 ends at tick {p['length']}."
    if p["stagger"] == 0:
        return f"The first shift of every picker ends at tick {p['length']}."
    ends = [f"that of {name} at tick {p['length'] + k * p['stagger']}" for k, name in enumerate(spec.picker_names())]
    return ("The first shift of " + and_list(ends)[len("that of "):].replace(" at tick", " ends at tick", 1)
            + f": the first shift of each picker after P1 lasts {ticks_text(p['stagger'])} longer than that of the "
            "picker before it.")


def pending_breaks(spec) -> bool:
    """Whether a busy picker can have a pending break."""
    return spec.has("breaks") and spec.param("breaks", "mode") == "AFTER"


def busy_text(spec, p) -> str:
    if p["busy"] == "FINISH":
        back = after_picked(spec)
        text = ("A `BUSY` picker goes on with its task, and its going off duty is pending: right after the `PICKED` "
                f"event of its task{back}, the simulator writes `OFF <picker>`, and the picker becomes `OFF` instead of "
                "`IDLE`.")
        if pending_breaks(spec):
            text += (" When it also has a pending break, the break begins first, as Breaks says, and its going off "
                     "duty stays pending.")
        return text
    text = ("A `BUSY` picker hands its task back at once: the task waits in the task queue again, with its number and "
            "its units, which stay reserved, and the remaining ticks of the picker are lost. Then the simulator writes "
            "`OFF <picker>`, and the picker becomes `OFF`.")
    if pending_breaks(spec):
        text += (" When it has a pending break (see Breaks), it hands its task back in the same way, but instead of "
                 "going off duty it begins its break at once: the simulator writes `BREAK <picker> <ticks>`, the "
                 "picker becomes `AWAY`, and its going off duty is pending.")
    if spec.has("cancel") and spec.param("cancel", "picking") == "FINISH":
        text += (" A task of a cancelled order that a picker hands back waits in the task queue like any other task: "
                 "it is not dropped, a picker takes it again by the usual rules, and when the picker finishes it, its "
                 "line gives back its picked units as Cancellations says.")
    return text


class ShiftsDef(FeatureDef):
    NAME = "shifts"
    TITLE = "Shifts"
    ADDED = "The pickers now work in shifts, with ticks off duty after each shift"

    def sample_params(self, spec, rnd):
        return {"length": rnd.randint(6, 10), "gap": rnd.randint(2, 4), "stagger": rnd.randint(0, 3),
                "busy": rnd.choice(("FINISH", "HANDBACK"))}

    def param_changes(self, spec, p, rnd):
        busy = "HANDBACK" if p["busy"] == "FINISH" else "FINISH"
        length = rnd.choice([v for v in range(6, 11) if v != p["length"]])
        gap = rnd.choice([v for v in range(2, 5) if v != p["gap"]])
        stagger = rnd.choice([v for v in range(0, 4) if v != p["stagger"]])
        return [
            ParamChange("busy", busy, "A busy picker whose shift ends now hands its task back at once"
                        if busy == "HANDBACK" else "A busy picker whose shift ends now finishes its task first"),
            ParamChange("length", length, f"Each shift of a picker now lasts {ticks_text(length)}, instead of "
                                          f"{ticks_text(p['length'])}"),
            ParamChange("gap", gap, f"A picker is now off duty for {ticks_text(gap)} after each shift, instead of "
                                    f"{ticks_text(p['gap'])}"),
            ParamChange("stagger", stagger, "The first shift of each picker after the first now lasts "
                                            f"{ticks_text(stagger)} longer than that of the picker before it, instead "
                                            f"of {ticks_text(p['stagger'])}"),
        ]

    def section(self, spec, p):
        length, gap = p["length"], p["gap"]
        other = (" A picker that is `AWAY` stays on its break, and its going off duty is pending." if spec.has("breaks")
                 else "")
        point = [
            "A picker that is `OFF` and comes back on duty at tick t does so: the simulator writes `ON <picker>`, and "
            "the picker becomes `IDLE`, so that it can take a task in the picking step of that tick. Its new shift "
            "begins at tick t.",
            "A picker whose going off duty is pending and that is `IDLE` goes off duty: the simulator writes `OFF "
            "<picker>`, and the picker becomes `OFF`.",
            "A picker that is on duty and whose shift ends at tick t goes off duty by its state at that point. An "
            "`IDLE` picker goes off duty at once: the simulator writes `OFF <picker>`, and the picker becomes `OFF`. "
            + busy_text(spec, p) + other + " A picker in any other state stays in it, and its going off duty is "
            "pending.",
        ]
        rules = ["A picker whose going off duty is pending is on duty until it goes off duty, and its off-duty "
                 "stretch begins at the tick at which it goes off duty."]
        if spec.has("breaks"):
            rules.append("A picker whose going off duty is pending and that is on a break goes off duty when it "
                         "comes back: its `BACK` event comes before the point of the shifts in the completion step, "
                         "so it is `IDLE` there and goes off duty as said above. For the same reason, a picker that "
                         "comes back from a break at the tick at which its shift ends is `IDLE` when its shift ends.")
        unless = (", unless it begins a pending break then (see Breaks), and then its going off duty stays pending."
                  if pending_breaks(spec) else ".")
        if spec.has("idlework"):
            putaway = (" A putaway task that it takes (see Putaway) ends in a completion step before the point of "
                       "the shifts, so that it is `IDLE` there and goes off duty as said above." if spec.has("putaway")
                       else "")
            rules.append("A picker whose going off duty is pending and that becomes `IDLE` after the point of the "
                         "shifts, such as a picker whose sweep ends after that point (see Sweeps), stays on duty and "
                         "takes tasks in the picking step like any `IDLE` picker. As its shift has ended already, "
                         "it does not hand such a task back for its shift, and it goes off duty as soon as it "
                         "finishes it, without waiting for the point of the shifts: right after the `PICKED` event "
                         f"of its task{after_picked(spec)}, the simulator writes `OFF <picker>`, and the picker "
                         "becomes `OFF` instead of `IDLE`" + unless + putaway)
        droppers = picking_droppers(spec)
        if droppers and (p["busy"] == "FINISH" or spec.has("idlework")):
            rules.append("When the task of a `BUSY` picker whose going off duty is pending is dropped (see "
                         f"{and_list(droppers)}), the picker goes off duty at once, whatever the step: right after the "
                         "task is dropped, the simulator writes `OFF <picker>`, and the picker becomes `OFF` instead "
                         "of `IDLE`" + unless)
        if spec.has("breaks"):
            rules.append("A `BREAK` command that names an `OFF` picker sends it on the break as Breaks says for an "
                         "`IDLE` picker: the simulator writes `BREAK <picker> <ticks>`, and the picker becomes `AWAY`. "
                         "Its off-duty stretch ends at once, without an `ON` event, and its new shift begins at the "
                         "tick of the command." + (" A picker that is `OFF` never has a pending break."
                                                   if pending_breaks(spec) else ""))
        return "\n\n".join([
            "The pickers work in shifts. At every moment a picker is on duty or off duty, and it is off duty exactly "
            "when it is `OFF`. At tick 0 every picker is on duty, and its first shift begins. " + first_shifts(spec, p)
            + f" Every later shift lasts {ticks_text(length)}: a shift that begins at tick t ends at tick t + {length}. "
            f"After each shift, a picker is off duty for {ticks_text(gap)}: a picker that goes off duty at tick t comes "
            f"back on duty at tick t + {gap}.",
            "In the completion step, at the point that Ticks gives, the simulator takes the pickers one after another "
            "in picker order, and does for each the first of these things that applies:",
            "\n".join(f"- {s}" for s in point),
            " ".join(rules),
        ])

    def events(self, spec, p):
        return [Event("OFF", "picker", "The picker went off duty."),
                Event("ON", "picker", "The picker came back on duty.")]

    def picker_states(self, spec, p):
        return [("OFF", "it is off duty")]

    def task_rules(self, spec, p):
        return ["A picker that is `OFF` is not `IDLE`, so it takes no task (see Shifts)."]

    def step_notes(self, spec, p):
        return {"COMPLETION": ["Then pickers come on duty and go off duty (see Shifts)."],
                "TALLY": ["The off ticks of every `OFF` picker grow by 1."]}

    def picker_report_fields(self, spec, p):
        return ["`<off>` is the number of tally steps in which the picker was `OFF` when the off ticks grew, at the "
                "point of the tally step that Ticks gives, also when it went off duty earlier in that step"]
