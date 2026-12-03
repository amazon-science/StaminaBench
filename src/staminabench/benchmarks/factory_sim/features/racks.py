"""Curing racks (see engine/features/racks.py)."""

from staminabench.benchmarks.factory_sim.features.base import FeatureDef, ParamChange

ORDERS = ("FIFO", "PRIORITY")
FULLS = ("WAIT", "WAIT", "FLOOR")


def next_text(order: str) -> str:
    if order == "FIFO":
        return "its first job, whatever the urgency of the jobs in it"
    return "its most urgent job, and among equally urgent ones the first of them in the queue"


def slots_text(n: int) -> str:
    return "one slot" if n == 1 else f"{n} slots"


def full_summary(new: str) -> str:
    if new == "FLOOR":
        return ("A job that finds no free slot of the curing rack now cures without a slot for twice as long, instead "
                "of waiting for a slot")
    return ("A job that finds no free slot of the curing rack now waits for a slot, instead of curing without one for "
            "twice as long")


class RacksDef(FeatureDef):
    NAME = "racks"
    TITLE = "Curing racks"
    ADDED = "Jobs now cure on the slots of a curing rack, and a W step needs a slot"

    def sample_params(self, spec, rnd):
        return {"slots": rnd.randint(1, 3), "order": rnd.choice(ORDERS), "full": rnd.choice(FULLS)}

    def param_changes(self, spec, p, rnd):
        slots = rnd.choice([v for v in (1, 2, 3) if v != p["slots"]])
        full = "FLOOR" if p["full"] == "WAIT" else "WAIT"
        changes = [
            ParamChange("slots", slots, f"The curing rack now has {slots_text(slots)} instead of "
                                        f"{slots_text(p['slots'])}"),
            ParamChange("full", full, full_summary(full)),
        ]
        if p["full"] == "WAIT":
            order = "PRIORITY" if p["order"] == "FIFO" else "FIFO"
            changes.append(ParamChange("order", order, f"The next job of the rack queue is now {next_text(order)}, "
                                                       f"instead of {next_text(p['order'])}"))
        return changes

    def section(self, spec, p):
        intro = (f"Curing needs a slot of the curing rack, which has {slots_text(p['slots'])}. A slot is free or held "
                 "by a job, and a job holds at most one slot. When a job takes a W step `W<n>` and a slot is free, the "
                 "job takes the slot, holds it while it cures, and cures for n ticks, as the Routes section says.")
        if spec.has("ovens"):
            intro += " The V steps of the Ovens section need no slot."
        if p["full"] == "FLOOR":
            return "\n".join([
                intro,
                "",
                "When no slot is free, the job cures without a slot, which takes twice as long: the simulator writes "
                "`WAIT <job> CURE`, and its wait ends at tick t + 2 × n, where t is the tick of the step in which it "
                "took the W step. It never takes a slot for this cure, even when a slot becomes free before the cure "
                "ends.",
                "",
                "A job that holds a slot gives it back when its cure ends, in the wakeups step, and when it "
                "terminates (see Termination). The slot then becomes free.",
            ])
        urgency = (" The urgency of a job is that of its effective priority at that moment (see Jobs), and the "
                   "tie-break of the dispatching rule plays no part."
                   if p["order"] == "PRIORITY" else "")
        return "\n".join([
            intro,
            "",
            "When no slot is free, the job waits for one: the simulator writes `WAIT <job> RACK`, and the job joins "
            "the tail of the rack queue, which holds the jobs that wait for a slot, in queue order. The next job of "
            f"the rack queue is {next_text(p['order'])}.{urgency}",
            "",
            "A job that holds a slot gives it back when its cure ends and when it terminates (see Termination). When "
            "the rack queue is not empty, the slot passes at once to the next job of the rack queue: that job leaves "
            "the rack queue and takes the slot, and its cure starts: the simulator writes `WAIT <job> CURE` for it, "
            "and its wait now ends at tick t + n, where n is the number of its W step and t is the tick of the step "
            "in which it took the slot. Its wait for a slot does not end with a wakeup: the job keeps waiting, now "
            "for its cure, and for the order of the wakeups step (see Ticks) it began this wait when it took the "
            "slot, not when it began to wait for one. When the rack queue is empty, the slot becomes free.",
            "",
            "When the cure of a job that holds a slot ends, in the wakeups step, the job gives its slot back first, "
            "so that the slot can pass to the next job of the rack queue, and then the job wakes (see Jobs).",
        ])

    def cure_notes(self, spec, p):
        return ["This holds when the job takes a free slot of the curing rack at once; the Curing racks section "
                "says what happens when no slot is free."]

    def wait_reasons(self, spec, p):
        return [("RACK", "a W step when no slot of the curing rack is free")] if p["full"] == "WAIT" else []

    def termination(self, spec, p):
        if p["full"] == "FLOOR":
            return ["When the job holds a slot of the curing rack, it gives it back, and the slot becomes free."]
        return ["When the job waits in the rack queue, it leaves it. When it holds a slot of the curing rack, it gives "
                "it back, and the slot passes to the next job of the rack queue, whose cure starts, or becomes free "
                "(see Curing racks)."]

    def report_lines(self, spec, p):
        return ["`RACKS <free> <shortages>`, where free is the number of free slots of the curing rack at the end, and "
                "shortages is the number of W steps that jobs took while no slot was free."]

    def shape_route(self, gen, p, route, focus):
        for _ in range(2 if focus else 1):
            if gen.chance(0.8 if focus else 0.3):
                route = gen.insert(route, gen.rnd.choice(gen.gaps(route)), gen.cure())
        return route
