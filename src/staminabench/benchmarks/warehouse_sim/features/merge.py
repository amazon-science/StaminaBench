"""Merge (see engine/features/merge.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.warehouse_sim.texts import and_list

# The rules of other features that keep a lot from being merged, in registry order.
HELD_BACK = (
    ("expiry", "that are not expired (see Expiry)"),
    ("quarantine", "that are not in quarantine and did not fail it (see Quarantine)"),
    ("putaway", "that are stored (see Putaway)"),
    ("locks", "that are not locked (see Locks)"),
    ("reserve", "that hold no unit for a reservation (see Reservations)"),
    ("recall", "that are not recalled (see Recall)"),
    ("inbound", "that are not expected (see Inbound)"),
)


def which_text(spec, p) -> str:
    tasks = ("that have no task, neither a waiting task nor a task being picked, so that all their units on hand "
             "are free" if p["tasks"] == "SKIP" else "that have no task being picked")
    clauses = ["that have units on hand", tasks] + [text for name, text in HELD_BACK if spec.has(name)]
    return "The lots that it can merge are the lots of the item " + and_list(clauses) + "."


def into_text(p) -> str:
    """The merge itself; after the drops of DROP, it begins with "Then"."""
    head = "Then the units" if p["tasks"] == "DROP" else "The units"
    if p["into"] == "NEW":
        return (f"{head} on hand of these lots are merged into a new lot of the item: it is created with the "
                "next lot number and the sum of their units on hand as its units on hand, and the units on hand of "
                "each of these lots become 0.")
    return (f"{head} on hand of these lots are merged into the one of them with the smallest number: it gets "
            "the units on hand of the others on top of its own, and the units on hand of each of the others become "
            "0.")


def expiry_text(p) -> str:
    emptied = (" A lot that the merge empties keeps its own expiry tick, when it has one: it still expires at that "
               "tick as Expiry says, and its `EXPIRE` event then has 0 units.")
    if p["into"] == "NEW":
        return ("Unlike the other lots that no RECEIVE command creates, the new lot expires when one of the merged "
                "lots has an expiry tick: it expires at the earliest expiry tick of the merged lots (see Expiry). When "
                "none of them has one, it never expires." + emptied)
    return ("From the merge on, the lot that gets the units expires at the earliest expiry tick of the merged lots, "
            "its own included, when one of them has one, whether it had an expiry tick before or not (see Expiry). "
            "When none of them has one, it never expires." + emptied)


def meetings(spec, p) -> str:
    new = p["into"] == "NEW"
    texts = []
    if spec.has("expiry"):
        texts.append(expiry_text(p))
    if spec.has("fefo"):
        texts.append("Under the lot policy `FEFO`, the lot is ranked by that expiry tick (see Short-dated lots).")
    if new and spec.has("quarantine"):
        texts.append("The new lot is never in quarantine (see Quarantine).")
    if new and spec.has("putaway"):
        texts.append("The new lot needs no putaway (see Putaway).")
    if new and spec.has("locks"):
        texts.append("The new lot is not locked when it is created (see Locks).")
    if new and spec.has("travel"):
        texts.append("The new lot is stored in the aisle of its number, like any lot (see Aisles).")
    if spec.has("damage"):
        texts.append("A DAMAGE command acts on the lots of a merge as on any lot (see Damage).")
    if spec.has("counts"):
        texts.append("A count of the item does not keep its lots from being merged (see Counts).")
    if spec.has("capacity"):
        texts.append("A merge is not limited by the room of the warehouse: the units on hand of the warehouse stay "
                     "the same (see Capacity).")
    if spec.has("lotreport"):
        texts.append("In the lot report, the new lot was created at the tick of the command, with the merged units "
                     "as its units when it was created (see Lot report)." if new else
                     "In the lot report, the lot that gets the units keeps the tick at which it was created and its "
                     "units when it was created (see Lot report).")
    return " ".join(texts)


class MergeDef(FeatureDef):
    NAME = "merge"
    TITLE = "Merges"
    ADDED = "The lots of an item can now be merged into one lot with a MERGE command"

    def sample_params(self, spec, rnd):
        return {"tasks": rnd.choice(("SKIP", "DROP")), "into": rnd.choice(("NEW", "OLDEST"))}

    def param_changes(self, spec, p, rnd):
        tasks = "DROP" if p["tasks"] == "SKIP" else "SKIP"
        into = "OLDEST" if p["into"] == "NEW" else "NEW"
        return [
            ParamChange("tasks", tasks, "A MERGE command now drops the waiting tasks of the lots that it merges"
                        if tasks == "DROP" else "A MERGE command now merges only lots without tasks"),
            ParamChange("into", into, "A MERGE command now merges the lots into the oldest of them"
                        if into == "OLDEST" else "A MERGE command now merges the lots into a new lot"),
        ]

    def section(self, spec, p):
        drop = ("First, the waiting tasks of these lots are dropped, in the order of their numbers: each one leaves "
                "the task queue, its units are no longer reserved units of its lot, and its line needs them again. No "
                "event is written for a dropped task, and a dropped task never comes back. " if p["tasks"] == "DROP"
                else "")
        holder = "the new lot" if p["into"] == "NEW" else "the lot that gets the units"
        own = "" if p["into"] == "NEW" else ", its own units included"
        first = ("A `MERGE` command merges lots of its item into one lot. " + which_text(spec, p) + " When fewer than "
                 "2 lots of the item can be merged, the command does nothing but write `MERGE_FAILED <item>`, with the "
                 "item of the command. Otherwise all the lots of the item that it can merge are merged. " + drop
                 + into_text(p) + f" The simulator writes `MERGED <lot> <item> <units> <count>`, with {holder}, "
                 f"the sum of the units on hand of all the merged lots before the merge{own} and the number of lots "
                 "merged.")
        if p["into"] == "NEW":
            second = ("A lot whose units on hand become 0 in a merge stays a lot of its item, with no units. The new "
                      "lot is a lot like any other: it offers its free units from its creation, and it takes its place "
                      "in the order of the lot policy like any lot.")
        else:
            second = ("A lot whose units on hand become 0 in a merge stays a lot of its item, with no units. The lot "
                      "that gets the units keeps its number.")
        if meetings(spec, p):
            second += " " + meetings(spec, p)
        return "\n\n".join([first, second])

    def commands(self, spec, p):
        return ["`MERGE at=<tick> item=<item>`: lots of the item are merged into one (see Merges)."]

    def workload_notes(self, spec, p):
        return ["The `item` of a MERGE command is a word of lowercase letters, which need not be an item that has a "
                "lot."]

    def events(self, spec, p):
        return [Event("MERGED", "lot, item, units, count", "The count lots of the item were merged, and the lot holds "
                                                           "their units."),
                Event("MERGE_FAILED", "item", "A MERGE command found fewer than 2 lots of the item to merge.")]

    def stock_rules(self, spec, p):
        if p["into"] == "NEW":
            return ["A lot is also created when lots of an item are merged (see Merges)."]
        return ["The units on hand of lots of an item can move into one of them in a merge (see Merges)."]

    def report_lines(self, spec, p):
        return ["`MERGES <merges> <lots> <units>`, where merges is the number of `MERGED` events, lots the number of "
                "lots that they merged and units the sum of the units of these events."]

    def extra_commands(self, gen, p, focus):
        n = gen.rnd.randint(2, 4) if focus else gen.rnd.choice((0, 0, 1))
        commands = []
        for _ in range(n):
            item = gen.item() if gen.chance(0.9) else gen.new_name()
            tick = gen.rnd.randint(1, min(gen.end - 1, 22))
            commands.append((tick, f"MERGE at={tick} item={item}"))
        return commands
