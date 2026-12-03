"""Zones (see engine/features/zones.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import FeatureDef, ParamChange


def homes_text(spec) -> str:
    if spec.pickers == 1:
        return "The only picker, P1, has no zone."
    if spec.pickers == 2:
        return "Picker P1 has zone 1, and picker P2 has zone 2."
    return "Picker P1 has zone 1, picker P2 has zone 2, and picker P3 has no zone."


def prefer_text(whose: str) -> str:
    return (f"it takes the first task of {whose} in the task order that it can take, and only when the task queue "
            "holds no such task, the first task of the other zone in the task order that it can take")


def before_text(spec) -> str:
    """The rules of other sections on which task a picker takes first, which come before the zones."""
    rush = spec.has("rush")
    near = spec.has("travel") and spec.param("travel", "prefer") == "NEAREST"
    if not rush and not near:
        return ""
    rules = " and ".join(name for name, on in (("Rush orders", rush), ("Aisles", near)) if on)
    if rush and near:
        only = ("the picker considers only the tasks of the first group of Rush orders that holds a task that it "
                "can take (see Rush orders), and of these only the nearest (see Aisles)")
    elif rush:
        only = ("the picker considers only the tasks of the first group of Rush orders that holds a task that it "
                "can take (see Rush orders)")
    else:
        only = "the picker considers only the nearest of the tasks that it can take (see Aisles)"
    return (f"The rules of {rules} on which task a picker takes first come before the zones: {only}. Among them, "
            "the tasks of the zone that the picker prefers, when it prefers one, come first, and then the task order "
            "decides.")


class ZonesDef(FeatureDef):
    NAME = "zones"
    TITLE = "Zones"
    ADDED = "Items now belong to zones, and the zones decide which tasks the pickers take"
    RESTRICTS_PICKERS = True

    def sample_params(self, spec, rnd):
        return {"mode": rnd.choice(("FIXED", "PREFER")), "help": rnd.choice(("YES", "NO"))}

    def param_changes(self, spec, p, rnd):
        changes = [ParamChange("mode", "PREFER", "The pickers now have no zones of their own and prefer the zone of "
                                                 "their last task") if p["mode"] == "FIXED" else
                   ParamChange("mode", "FIXED", "The pickers now have zones of their own")]
        if p["mode"] == "FIXED" and spec.pickers > 1:  # with one picker, no picker has a zone
            changes.append(ParamChange("help", "NO", "A picker that has a zone now takes only tasks of its zone")
                           if p["help"] == "YES" else
                           ParamChange("help", "YES", "A picker that has a zone now also takes tasks of the other "
                                                      "zone when the task queue holds none of its zone"))
        return changes

    def section(self, spec, p):
        head = ("Every item is in a zone: an item whose name begins with one of the letters a to m is in zone 1, and "
                "every other item is in zone 2. The zone of a task is the zone of the item of its line."
                + (" A task whose line takes units from a lot of a substitute is in the zone of the item of its line, "
                   "also when the item of that lot is in the other zone (see Substitutes)." if spec.has("subs") else ""))
        if p["mode"] == "FIXED":
            rule = "Pickers have zones of their own. " + homes_text(spec)
            if p["help"] == "NO":
                rule += (" A picker that has a zone can take only the tasks of its zone, so it takes the first task of "
                         "its zone in the task order that it can take. A picker without a zone can take the tasks of "
                         "both zones, in the task order.")
            else:
                rule += (" A picker that has a zone can take the tasks of both zones, but it prefers its own zone: in "
                         "the picking step, " + prefer_text("its zone") + ". A picker without a zone takes tasks in "
                         "the task order.")
        else:
            rule = ("Pickers have no zones of their own, but a picker prefers the zone of the task of its last `PICK` "
                    "event, whatever became of that task: in the picking step, " + prefer_text("that zone") + ". A picker "
                    "that has not begun a task yet takes tasks in the task order.")
        switches = ("A picker's zone switches are its `PICK` events whose task is in another zone than the task of "
                    "its `PICK` event before.")
        if spec.has("batching"):
            switches += (" The `PICK` events of the tasks that join a batch count too, in the order in which they are "
                         "written (see Batching), for the zone switches"
                         + (" and for the zone that a picker prefers." if p["mode"] == "PREFER" else "."))
        before = before_text(spec)
        if before:
            rule += " " + before
        return "\n\n".join([head, rule, switches])

    def task_rules(self, spec, p):
        return ["Which tasks a picker can take, and which of them it takes first, also depend on the zones of the "
                "tasks (see Zones)."]

    def picker_report_fields(self, spec, p):
        return ["`<switches>` is the number of its zone switches (see Zones)"]
