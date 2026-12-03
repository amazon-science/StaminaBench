"""Stock alerts (see engine/features/alerts.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.warehouse_sim.texts import units_text

CHECKS = ("ALLOCATION", "COMMANDS")
COUNTS = ("FREE", "ONHAND")
LOT_UNITS = {"FREE": "free units", "ONHAND": "units on hand"}


def check_text(spec, p) -> str:
    if p["check"] == "ALLOCATION":
        reorder = (", after the items whose position is below the reorder point have been ordered from the "
                   "supplier, so that the `REORDER` events of the step come before the events of the check (see "
                   "Reorder)," if spec.has("reorder") else "")
        return ("The simulator checks the stock of the items once per tick, at the end of the allocation step, after "
                f"every order of the step has been allocated{reorder} and before the next step of the tick.")
    return ("The simulator checks the stock of the items once per tick, at the end of the commands step, after the "
            "last command of the tick has taken effect, also at a tick without commands, and before the next step "
            "of the tick.")


def short_text(p) -> str:
    level = p["level"]
    below = "its stock is 0" if level == 1 else f"its stock is smaller than {level}, at most {level - 1}"
    return ("The need of an item is the sum of the needs of the lines of that item in the orders in the state "
            f"`OPEN`, and its stock is the sum of the {LOT_UNITS[p['count']]} of all the lots of the item, 0 for an "
            f"item that has no lot. At a check, an item is short when its need is 1 or more and {below}.")


def meetings_text(spec, p) -> str:
    notes = []
    if spec.has("expiry"):
        notes.append(f"The {LOT_UNITS[p['count']]} of an expired lot count in the stock of its item, although the lot "
                     "offers no unit to any line (see Expiry).")
    if spec.has("cancel"):
        notes.append("A cancelled order is not `OPEN`, so its lines count in no need (see Cancellations).")
    return " ".join(notes)


class AlertsDef(FeatureDef):
    NAME = "alerts"
    TITLE = "Stock alerts"
    ADDED = "Items that run short of stock while lines need them now write alerts"

    def sample_params(self, spec, rnd):
        return {"level": rnd.choice((1, 2, 3)), "check": rnd.choice(CHECKS), "count": rnd.choice(COUNTS)}

    def param_changes(self, spec, p, rnd):
        level = rnd.choice([v for v in (1, 2, 3) if v != p["level"]])
        check = "COMMANDS" if p["check"] == "ALLOCATION" else "ALLOCATION"
        count = "ONHAND" if p["count"] == "FREE" else "FREE"
        return [
            ParamChange("level", level, f"An item with a need is now short when its stock is smaller than "
                                        f"{units_text(level)}, instead of {units_text(p['level'])}"),
            ParamChange("check", check,
                        "The stock of the items is now checked at the end of the commands step, instead of at the "
                        "end of the allocation step" if check == "COMMANDS" else
                        "The stock of the items is now checked at the end of the allocation step, instead of at the "
                        "end of the commands step"),
            ParamChange("count", count, f"The stock of an item for the alerts now counts the {LOT_UNITS[count]} of "
                                        f"its lots, instead of their {LOT_UNITS[p['count']]}"),
        ]

    def section(self, spec, p):
        meetings = meetings_text(spec, p)
        return "\n\n".join([
            check_text(spec, p) + " " + short_text(p) + (" " + meetings if meetings else ""),
            "A stretch of an item is a run of consecutive checks at which the item is short; before the first "
            "check, no item is short. At a check at which an item is short and was not short at the check before, a "
            "stretch of the item begins: the simulator writes `SHORT <item> <stock> <need>`, with the stock and the "
            "need of the item at that check. At a check at which an item is not short and was short at the check "
            "before, its stretch ends: the simulator writes `RECOVERED <item> <checks>`, where checks is the number "
            "of checks of the stretch, the checks at which the item was short from the beginning of the stretch on. "
            "An item that is short at a check and at the check before, or that is short at neither, writes nothing "
            "at that check. The events of one check are written in alphabetical order of their items, at most one "
            "per item.",
        ])

    def events(self, spec, p):
        return [Event("SHORT", "item, stock, need", "The item began to be short of stock (see Stock alerts)."),
                Event("RECOVERED", "item, checks", "The item is no longer short of stock (see Stock alerts).")]

    def step_notes(self, spec, p):
        if p["check"] == "ALLOCATION":
            return {"ALLOCATION": ["Then the stock of the items is checked (see Stock alerts)."]}
        return {"COMMANDS": ["Then, after the last command, the stock of the items is checked (see Stock alerts)."]}

    def report_lines(self, spec, p):
        return ["`ALERTS <alerts> <checks> <short>`, where alerts is the number of `SHORT` events, checks is the "
                "number of pairs of a check and an item that was short at that check, and short is the number of "
                "items whose stretch has not ended at the end (see Stock alerts)."]

    def shape(self, gen, p, focus):
        """In focus, some receipts come later, so that lines need items that have no stock for a while."""
        if not focus:
            return
        for r in gen.receipts:
            if gen.chance(0.4):
                r.tick = min(26, r.tick + gen.rnd.randint(2, 6))
        gen.receipts.sort(key=lambda r: r.tick)
