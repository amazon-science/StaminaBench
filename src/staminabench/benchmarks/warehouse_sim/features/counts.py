"""Counts (see engine/features/counts.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import Event, FeatureDef, ParamChange

OTHER_ITEMS = ("rope", "cable", "flange")  # items that no workload receives or orders
SUMMARIES = {
    "FULL": "While an item is counted, its lots now offer nothing and no picker takes its waiting tasks",
    "LOTS": "While an item is counted, its lots now offer nothing, and its waiting tasks are picked as usual",
    "TASKS": "While an item is counted, its lots now offer units as usual, and no picker takes its waiting tasks",
}


def mode_text(p) -> str:
    lots = "its lots offer no unit to any line, whatever their free units"
    tasks = ("no picker takes a waiting task whose lot is a lot of the item: such tasks stay in the task queue, and "
             "pickers take them as usual once the count has ended")
    if p["mode"] == "FULL":
        return f"While an item is being counted, {lots}, and {tasks}."
    if p["mode"] == "LOTS":
        return (f"While an item is being counted, {lots}. Its waiting tasks are taken and picked as usual.")
    return f"While an item is being counted, its lots offer units as usual, but {tasks}."


def again_text(p) -> str:
    if p["again"] == "FAIL":
        return ("When the item is being counted already, the command does nothing but write `COUNT_FAILED "
                "<item>`.")
    return ("When the item is being counted already, the count is extended: the tick at which it ends moves `ticks` "
            "ticks later, and the simulator writes `COUNTING <item> <tick>` with the new tick at which it ends.")


class CountsDef(FeatureDef):
    NAME = "counts"
    TITLE = "Counts"
    ADDED = "Items can now be counted with a COUNT command"
    RESTRICTS_LOTS = True
    RESTRICTS_PICKERS = True

    def sample_params(self, spec, rnd):
        return {"mode": rnd.choice(("FULL", "LOTS", "TASKS")), "again": rnd.choice(("FAIL", "EXTEND"))}

    def param_changes(self, spec, p, rnd):
        again = "EXTEND" if p["again"] == "FAIL" else "FAIL"
        return [ParamChange("mode", v, SUMMARIES[v]) for v in ("FULL", "LOTS", "TASKS") if v != p["mode"]] + [
            ParamChange("again", again, "A COUNT command for an item that is being counted now extends the count"
                        if again == "EXTEND" else "A COUNT command for an item that is being counted now fails")]

    def section(self, spec, p):
        first = " ".join([
            "A `COUNT` command counts its item for `ticks` ticks. When the item is not being counted, the count "
            "begins: the simulator writes `COUNTING <item> <tick>`, where the tick is t + `ticks`, t being the tick "
            "of the command; the count ends at that tick.", again_text(p),
            "The item of a COUNT command need not be an item that a RECEIVE or ORDER command named: an item that has "
            "no lot is counted as any other.",
        ])
        second = " ".join([
            mode_text(p), "A task of the item that is being picked is picked to the end as usual."]
            + (["A count does not stop putaways: a lot of the item is put away as usual (see Putaway)."]
               if spec.has("putaway") else []))
        third = ("A count ends in the completion step of the tick at which it ends, after the busy pickers and at the "
                 "point of the step that Ticks gives: the simulator writes `COUNTED <item> <onhand>`, with the units "
                 "on hand of all the lots of the item, and the item is no longer counted, so that the allocation and "
                 "picking steps of that tick treat it as usual. When several counts end at the same tick, they end "
                 "in alphabetical order of their items. A count that ends at tick t has ended before the commands "
                 "of tick t take effect, so that a COUNT command of the item at tick t begins a new count.")
        return "\n\n".join([first, second, third])

    def commands(self, spec, p):
        return ["`COUNT at=<tick> item=<item> ticks=<ticks>`: the item is counted (see Counts)."]

    def workload_notes(self, spec, p):
        return ["The `item` of a COUNT command is a word of lowercase letters, which need not be an item that a "
                "RECEIVE or ORDER command names, and its `ticks` is 1 or more."]

    def events(self, spec, p):
        events = [Event("COUNTING", "item, tick", "The count of the item began" +
                        (" or was extended" if p["again"] == "EXTEND" else "") + ", and it ends at the tick."),
                  Event("COUNTED", "item, onhand", "The count of the item ended with the units on hand of its lots.")]
        if p["again"] == "FAIL":
            events.append(Event("COUNT_FAILED", "item", "A COUNT command named an item that is being counted."))
        return events

    def lot_rules(self, spec, p):
        if p["mode"] == "TASKS":
            return []
        return ["A line may not take units from a lot of an item that is being counted (see Counts)."]

    def task_rules(self, spec, p):
        if p["mode"] == "LOTS":
            return []
        return ["A picker takes no waiting task of an item that is being counted (see Counts)."]

    def step_notes(self, spec, p):
        return {"COMPLETION": ["Then the counts that end at tick t end (see Counts)."]}

    def item_report_fields(self, spec, p):
        return ["`<counted>` is the number of `COUNTED` events of the item"]

    def extra_commands(self, gen, p, focus):
        n = gen.rnd.randint(2, 4) if focus else gen.rnd.choice((0, 0, 1))
        commands = []
        for _ in range(n):
            if gen.chance(0.9):
                item = gen.item()
            else:
                item = gen.rnd.choice(OTHER_ITEMS)
            tick = gen.rnd.randint(0, min(gen.end - 1, 20))
            ticks = gen.rnd.randint(1, 5)
            commands.append((tick, f"COUNT at={tick} item={item} ticks={ticks}"))
            if gen.chance(0.35 if focus else 0.15):
                again = min(gen.end - 1, tick + gen.rnd.randint(0, ticks))
                commands.append((again, f"COUNT at={again} item={item} ticks={gen.rnd.randint(1, 4)}"))
        return commands
