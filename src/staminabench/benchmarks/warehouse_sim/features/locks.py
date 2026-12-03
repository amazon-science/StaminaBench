"""Locks (see engine/features/locks.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import Event, FeatureDef, ParamChange

SUMMARIES = {
    "DROP": "The waiting tasks of a lot that is locked are now dropped",
    "KEEP": "The waiting tasks of a locked lot are now picked as usual",
    "FREEZE": "The waiting tasks of a locked lot now stay in the task queue, and no picker takes them",
}


def waiting_text(p) -> str:
    if p["waiting"] == "DROP":
        return ("When a lot is locked, right after its `LOCKED` event, its waiting tasks are dropped, in the order of "
                "their numbers: each one leaves the task queue, its units are no longer reserved units of the lot, "
                "and its line needs them again. Its tasks that are being picked are picked to the end as usual. A "
                "dropped task never comes back, also when the lot is unlocked.")
    if p["waiting"] == "KEEP":
        return ("The tasks of a locked lot stay as they are: its waiting tasks stay in the task queue and are taken "
                "and picked as usual, and so are its tasks that are being picked.")
    return ("The waiting tasks of a locked lot stay in the task queue, and no picker takes them while the lot is "
            "locked; once the lot is unlocked, pickers take them as usual. Such a task is still a waiting task, so "
            "that every rule on waiting tasks applies to it. The tasks of the lot that are being picked are picked "
            "to the end as usual.")


class LocksDef(FeatureDef):
    NAME = "locks"
    TITLE = "Locks"
    ADDED = "Lots can now be locked and unlocked with LOCK and UNLOCK commands"
    RESTRICTS_LOTS = True
    RESTRICTS_PICKERS = True

    def sample_params(self, spec, rnd):
        return {"waiting": rnd.choice(("DROP", "KEEP", "FREEZE"))}

    def param_changes(self, spec, p, rnd):
        return [ParamChange("waiting", v, SUMMARIES[v]) for v in ("DROP", "KEEP", "FREEZE") if v != p["waiting"]]

    def section(self, spec, p):
        first = " ".join([
            "A `LOCK` command locks the lot whose number is the `lot` of the command, and an `UNLOCK` command unlocks "
            "it. In the events of this section, the lot is written as `L` followed by the `lot` of the command. When "
            "a lot of that number exists and is not locked, `LOCK` locks it, and the simulator writes `LOCKED "
            "<lot>`; any lot that exists can be locked, whatever its units. When no lot has that number yet, or the "
            "lot is locked already, the command does nothing but write `LOCK_FAILED <lot>`. When the lot is locked, "
            "`UNLOCK` unlocks it, and the simulator writes `UNLOCKED <lot>`; otherwise the command does nothing but "
            "write `UNLOCK_FAILED <lot>`.",
        ])
        second = " ".join([
            "A locked lot offers no unit to any line, whatever its free units, and its units on hand and reserved "
            "units stay as they are.", waiting_text(p),
            "Unlocking a lot ends only its lock: a lot that another rule keeps from offering units still offers "
            "none.",
        ] + (["A lot that is not yet stored can be locked: its putaway goes on as usual (see Putaway), and once "
              "stored, the lot offers nothing while it is locked."] if spec.has("putaway") else []))
        return "\n\n".join([first, second])

    def commands(self, spec, p):
        return ["`LOCK at=<tick> lot=<number>`: the lot of that number is locked (see Locks).",
                "`UNLOCK at=<tick> lot=<number>`: the lot of that number is unlocked (see Locks)."]

    def workload_notes(self, spec, p):
        return ["The `lot` of a LOCK or UNLOCK command is a number of 1 or more, which need not be the number of a "
                "lot that exists."]

    def events(self, spec, p):
        return [Event("LOCKED", "lot", "The lot was locked."),
                Event("UNLOCKED", "lot", "The lot was unlocked."),
                Event("LOCK_FAILED", "lot", "A LOCK command found no lot of that number that is not locked."),
                Event("UNLOCK_FAILED", "lot", "An UNLOCK command found no locked lot of that number.")]

    def lot_rules(self, spec, p):
        return ["A line may not take units from a locked lot (see Locks)."]

    def task_rules(self, spec, p):
        if p["waiting"] == "FREEZE":
            return ["A picker takes no waiting task of a locked lot (see Locks)."]
        return []

    def item_report_fields(self, spec, p):
        return ["`<locked>` is the number of units on hand in the lots of the item that are locked at the end"]

    def extra_commands(self, gen, p, focus):
        n = gen.rnd.randint(2, 5) if focus else gen.rnd.choice((0, 0, 1, 2))
        lots = len(gen.receipts)
        commands = []
        for _ in range(n):
            number = gen.rnd.randint(1, max(1, lots)) if gen.chance(0.9) else lots + gen.rnd.randint(1, 3)
            near = gen.receipts[min(number, lots) - 1].tick if lots else 0
            tick = max(0, min(gen.end - 1, near + gen.rnd.randint(-1, 6)))
            commands.append((tick, f"LOCK at={tick} lot={number}"))
            if gen.chance(0.7):
                later = min(gen.end - 1, tick + gen.rnd.randint(0, 6))
                commands.append((later, f"UNLOCK at={later} lot={number}"))
            elif gen.chance(0.2):
                commands.append((tick, f"UNLOCK at={tick} lot={gen.rnd.randint(1, lots + 2)}"))
        return commands
