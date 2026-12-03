"""Damage (see engine/features/damage.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.warehouse_sim.texts import and_list


def drop_order_text(p) -> str:
    if p["drop"] == "NEWEST":
        return "the task with the largest number first"
    return ("the tasks of the orders of priority 3 first, then those of priority 2, then those of priority 1, and the "
            "tasks of orders of equal priority by their task numbers, the largest task number first")


def short_text(p) -> str:
    if p["short"] == "DROP":
        return ("When the lot has fewer free units than `qty`, its waiting tasks are dropped one by one, "
                f"{drop_order_text(p)}, until the lot has `qty` free units or more, or it has no waiting task left: "
                "each dropped task leaves the task queue, its units are no longer reserved units of the lot, so that "
                "they are free units of the lot again, and its line needs them again. Then `qty` units are lost, or "
                "all the free units of the lot when it still has fewer.")
    return ("When the lot has fewer free units than `qty`, the damage is cut to its free units: all of them are lost, "
            "and its tasks stay as they are.")


def every_lot_text(spec) -> str:
    kinds = []
    if spec.has("expiry"):
        kinds.append("an expired lot (see Expiry)")
    if spec.has("quarantine"):
        kinds.append("a lot in quarantine or one that failed its quarantine (see Quarantine)")
    if spec.has("cancel") and spec.param("cancel", "restock") == "NEW":
        kinds.append("a lot that a cancelled order put back in stock")
    if spec.has("reorder"):
        kinds.append("a lot that arrived from the supplier")
    if not kinds:
        return ""
    return (" A DAMAGE command acts in the same way on every lot, whatever its item, its units and its tasks, "
            f"including {and_list(kinds)}.")


class DamageDef(FeatureDef):
    NAME = "damage"
    TITLE = "Damage"
    ADDED = "Units of a lot can now be lost with a DAMAGE command"

    def sample_params(self, spec, rnd):
        return {"short": rnd.choice(("DROP", "CUT")), "drop": rnd.choice(("NEWEST", "LOW"))}

    def param_changes(self, spec, p, rnd):
        short = "CUT" if p["short"] == "DROP" else "DROP"
        changes = [ParamChange("short", short, "A DAMAGE command that finds too few free units now drops waiting tasks "
                               "of the lot" if short == "DROP" else
                               "A DAMAGE command that finds too few free units is now cut to the free units")]
        if p["short"] == "DROP":
            drop = "LOW" if p["drop"] == "NEWEST" else "NEWEST"
            changes.append(ParamChange("drop", drop, "A DAMAGE command now drops the waiting tasks of the least urgent "
                                       "orders first" if drop == "LOW" else
                                       "A DAMAGE command now drops the waiting task with the largest number first"))
        return changes

    def section(self, spec, p):
        dropped = ", and these tasks are never dropped" if p["short"] == "DROP" else ""
        none = " and no waiting task" if p["short"] == "DROP" else ""
        return "\n\n".join([
            "A `DAMAGE` command says that `qty` units of the lot whose number is `lot` are lost. When no lot has that "
            "number when the command takes effect, the command does nothing but write `DAMAGE_FAILED <lot>`, with "
            "`L` followed by the number of the command, such as `L7`. Otherwise, the units lost come off the free "
            "units of the lot: when the lot has `qty` free units or more, `qty` units are lost, and its tasks stay "
            "as they are. " + short_text(p),
            f"The units of tasks that are being picked are never lost{dropped}. The units lost are taken off the "
            "units on hand of the lot, and the simulator writes `DAMAGED <lot> <units>`, with the number of units "
            f"lost. When no unit is lost, because the lot has no free unit{none}, the command does nothing but "
            "write `DAMAGE_FAILED <lot>`." + every_lot_text(spec),
        ])

    def commands(self, spec, p):
        return ["`DAMAGE at=<tick> lot=<number> qty=<units>`: units of a lot are lost (see Damage)."]

    def workload_notes(self, spec, p):
        return ["The `lot` of a DAMAGE command is a number 1 or more, which need not be the number of a lot, and its "
                "`qty` is 1 or more."]

    def events(self, spec, p):
        return [Event("DAMAGED", "lot, units", "Units of the lot were lost."),
                Event("DAMAGE_FAILED", "lot", "A DAMAGE command lost no unit of the lot.")]

    def stock_rules(self, spec, p):
        return ["Units on hand of a lot can also be lost by a DAMAGE command (see Damage)."]

    def item_report_fields(self, spec, p):
        return ["`<damaged>` is the number of units of the item that DAMAGE commands lost"]

    def extra_commands(self, gen, p, focus):
        n = gen.rnd.randint(2, 5) if focus else gen.rnd.choice((0, 0, 1))
        commands = []
        for _ in range(n):
            if gen.receipts and gen.chance(0.85):
                k = gen.rnd.randrange(len(gen.receipts))
                number, tick = k + 1, gen.receipts[k].tick + gen.rnd.randint(0, 6)
            else:
                number, tick = gen.rnd.randint(1, len(gen.receipts) + 3), gen.rnd.randint(0, 20)
            tick = max(0, min(tick, gen.end - 1))
            commands.append((tick, f"DAMAGE at={tick} lot={number} qty={gen.rnd.randint(1, 6)}"))
        return commands
