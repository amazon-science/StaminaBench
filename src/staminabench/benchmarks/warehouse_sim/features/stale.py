"""Stale (see engine/features/stale.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.warehouse_sim.texts import and_list, untakable_tasks


def retake_text(p) -> str:
    if p["retake"] == "ANY":
        return ("The line takes units again by the usual rules, from any lot that offers them, the lot of the stale "
                "task too.")
    return ("The line never takes units again from the lot of the stale task: a line may not take units from a lot "
            "from which one of its tasks went stale, for the rest of the run, whatever the units of that lot. It "
            "takes units from the other lots that it may use by the usual rules.")


def kept_text(spec) -> str:
    """The waiting tasks that no picker may take, which age all the same."""
    kept = untakable_tasks(spec)
    if not kept:
        return ""
    return f", such as {and_list(kept, 'or')}"


class StaleDef(FeatureDef):
    NAME = "stale"
    TITLE = "Stale tasks"
    ADDED = "A task that waits too long in the task queue is now dropped, and its line takes its units again"
    RESTRICTS_LOTS = True

    def sample_params(self, spec, rnd):
        return {"limit": rnd.randint(3, 6), "retake": rnd.choice(("ANY", "OTHER"))}

    def param_changes(self, spec, p, rnd):
        limit = rnd.choice([v for v in range(3, 7) if v != p["limit"]])
        retake = "OTHER" if p["retake"] == "ANY" else "ANY"
        return [
            ParamChange("limit", limit, f"A task now goes stale when its age reaches {limit}, instead of "
                                        f"{p['limit']}"),
            ParamChange("retake", retake,
                        "A line now never takes units again from the lot of one of its stale tasks"
                        if retake == "OTHER" else
                        "A line now may take units again from the lot of one of its stale tasks"),
        ]

    def section(self, spec, p):
        limit = p["limit"]
        age = [
            "Every task has an age, the number of tally steps in which it was waiting since it was created or, when "
            "a picker has begun it, since its last `PICK` event. A task that is being picked does not age, and a "
            "task that waits in the task queue again after a picker stopped it ages again from 0.",
            "In the tally step, at the point that Ticks gives, the simulator goes through the waiting tasks in the "
            "order of their numbers, the smallest first. The age of each grows by 1, and a task whose age reaches "
            f"{limit} goes stale: the simulator writes `STALE <task> <order> <units>`, with the order and the units "
            "of the task, and the task is dropped: it leaves the task queue, its units are no longer reserved units "
            "of its lot, so that they are free units of the lot again, and its line needs them again. A dropped task "
            "never comes back.",
            "Every waiting task ages, whatever the state of its order, also when no picker may take it"
            + kept_text(spec) + ".",
        ]
        if spec.has("outage"):
            age.append("Waiting tasks age and go stale while the warehouse is down too, as the tally step takes place "
                       "then (see Outage).")
        if spec.has("backlog"):
            age.append("Tasks go stale after the task queue is measured (see Backlog), so that a task that goes stale "
                       "at a tally step is in the queue that Backlog measures at that step.")
        retake = [
            "A line that needs units again because its task went stale takes them in a later allocation step, when "
            "its order takes part in it; the order of a stale task can be in any state, and an order that has "
            "terminated never takes units again. " + retake_text(p)]
        if p["retake"] == "OTHER" and spec.has("subs"):
            retake.append("This holds for the lots of a substitute item too (see Substitutes).")
        if p["retake"] == "OTHER" and spec.has("merge"):
            if spec.param("merge", "into") == "NEW":
                retake.append("A merge does not change which lots a line avoids: the new lot of a merge is a lot "
                              "from which no task went stale, so a line may take units from it, also when they "
                              "came from a lot that the line avoids (see Merges).")
            else:
                retake.append("A merge does not change which lots a line avoids: a line that avoids the lot into "
                              "which a merge moves the units of the other merged lots still avoids it, with all "
                              "its units (see Merges).")
        return "\n\n".join([" ".join(age), " ".join(retake)])

    def events(self, spec, p):
        return [Event("STALE", "task, order, units", "The task went stale and was dropped (see Stale tasks).")]

    def lot_rules(self, spec, p):
        if p["retake"] == "OTHER":
            return ["A line may not take units from a lot from which one of its tasks went stale (see Stale tasks)."]
        return []

    def step_notes(self, spec, p):
        return {"TALLY": ["Then the waiting tasks age, and the tasks whose age reaches "
                          f"{p['limit']} go stale (see Stale tasks)."]}

    def report_lines(self, spec, p):
        return ["`STALES <tasks> <units>`, where tasks is the number of `STALE` events and units is the sum of the "
                "units of their tasks."]

    def shape(self, gen, p, focus):
        """In focus, some orders come early, so that the task queue grows and tasks wait long."""
        if not focus:
            return
        for o in gen.orders:
            if gen.chance(0.5):
                o.tick = min(o.tick, gen.rnd.randint(0, 3))
        gen.orders.sort(key=lambda o: o.tick)
