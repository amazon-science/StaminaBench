"""Timeline (see engine/features/timeline.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.warehouse_sim.texts import and_list

STOCKS = ("FREE", "ONHAND")
REPEATS = ("ALL", "CHANGED")
EVERY = (3, 4, 5, 6)
STOCK_UNITS = {"FREE": "free units", "ONHAND": "units on hand"}


def ticks_text(p) -> str:
    n = p["every"]
    return f"the ticks 0, {n}, {2 * n} and so on, the ticks that are multiples of {n}"


def repeat_text(p) -> str:
    if p["repeat"] == "ALL":
        return ("At every status tick, the simulator writes `STATUS <open> <need> <waiting> <busy> <stock>`, with "
                "the status at that moment, also when it is the same as at the status tick before.")
    return ("At a status tick, the simulator writes `STATUS <open> <need> <waiting> <busy> <stock>`, with the status "
            "at that moment, only when the status differs from the one of the last `STATUS` event in at least one "
            "of its five numbers, or when no `STATUS` event was written before. Otherwise it writes nothing, and "
            "the status tick is skipped.")


def meetings_text(spec, p) -> str:
    notes = []
    if spec.has("holds"):
        notes.append("An order in the state `HELD` is not `OPEN`, so it counts in neither open nor need, but its "
                     "waiting tasks are in the task queue and count in waiting (see Holds).")
    others = [f"`{state}`" for name, state in (("putaway", "STORING"), ("breaks", "AWAY"), ("shifts", "OFF"),
                                                ("idlework", "SWEEP")) if spec.has(name)]
    if others:
        notes.append(f"A picker that is {and_list(others, 'or')} is not `BUSY`, so it does not count in busy.")
    if spec.has("putaway"):
        notes.append("A putaway task is not in the task queue, so it does not count in waiting (see Putaway).")
    if spec.has("batching"):
        notes.append("The tasks of a batch are being picked, not waiting, and the picker of a batch counts once in "
                     "busy (see Batching).")
    if spec.has("reserve") and p["stock"] == "FREE":
        notes.append("Units that lots hold for reservations are free units of their lots, and they count in stock "
                     "like the other units (see Reservations).")
    if spec.has("outage"):
        notes.append("The tally step takes place while the warehouse is down, so the status is taken at a status "
                     "tick during an outage as at any other status tick (see Outage).")
    return " ".join(notes)


class TimelineDef(FeatureDef):
    NAME = "timeline"
    TITLE = "Timeline"
    ADDED = "The simulator now writes the status of the warehouse at regular ticks"

    def sample_params(self, spec, rnd):
        return {"every": rnd.choice(EVERY), "stock": rnd.choice(STOCKS), "repeat": rnd.choice(REPEATS)}

    def param_changes(self, spec, p, rnd):
        every = rnd.choice([v for v in EVERY if v != p["every"]])
        stock = "ONHAND" if p["stock"] == "FREE" else "FREE"
        repeat = "CHANGED" if p["repeat"] == "ALL" else "ALL"
        return [
            ParamChange("every", every, f"The status of the warehouse is now taken every {every} ticks, instead of "
                                        f"every {p['every']} ticks"),
            ParamChange("stock", stock, f"The stock of a `STATUS` event is now the {STOCK_UNITS[stock]} of all lots, "
                                        f"instead of their {STOCK_UNITS[p['stock']]}"),
            ParamChange("repeat", repeat,
                        "A `STATUS` event is now written only when the status differs from the one of the last "
                        "`STATUS` event" if repeat == "CHANGED" else
                        "A `STATUS` event is now written at every status tick, also when the status did not change"),
        ]

    def section(self, spec, p):
        meetings = meetings_text(spec, p)
        return "\n\n".join([
            f"The status ticks are {ticks_text(p)}. In the tally step of every status tick, at the point that Ticks "
            "gives, after the waits and the busy ticks have grown and after the rules of the tally step that Ticks "
            "gives before it, the simulator takes the status of the warehouse: "
            "five numbers, open, need, waiting, busy and stock. The field open is the number of orders in the state "
            "`OPEN`, need the sum of the needs of these orders, waiting the number of waiting tasks, the tasks in "
            "the task queue, busy the number of pickers in the state `BUSY`, and stock the sum of the "
            f"{STOCK_UNITS[p['stock']]} of all lots, whatever their items and whether or not they offer units to "
            "lines. " + repeat_text(p),
        ] + ([meetings] if meetings else []))

    def events(self, spec, p):
        return [Event("STATUS", "open, need, waiting, busy, stock", "The status of the warehouse at a status tick "
                                                                    "(see Timeline).")]

    def step_notes(self, spec, p):
        return {"TALLY": [f"After the rules above, when t is a multiple of {p['every']}, the status of the "
                          "warehouse is taken (see Timeline)."]}

    def report_lines(self, spec, p):
        skipped = ", which is 0 as no status tick is skipped" if p["repeat"] == "ALL" else ""
        return ["`TIMELINE <written> <skipped>`, where written is the number of `STATUS` events and skipped the "
                f"number of status ticks that were skipped{skipped} (see Timeline)."]
