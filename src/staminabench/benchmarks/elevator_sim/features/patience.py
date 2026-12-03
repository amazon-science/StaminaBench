"""Patience (see engine/features/patience.py)."""

from staminabench.benchmarks.elevator_sim.features.base import LEFT_STATE, Event, FeatureDef, ParamChange

COUNTS = ("ALL", "UNASSIGNED")


def count_text(p) -> str:
    if p["counts"] == "ALL":
        return "the patience count of every waiting passenger grows by 1"
    return ("the patience count of every waiting passenger whose hall call, the call of its floor in its direction, "
            "is assigned to no car grows by 1; the count of a passenger whose hall call is assigned to a car stays")


class PatienceDef(FeatureDef):
    NAME = "patience"
    TITLE = "Patience"
    ADDED = "Waiting passengers now give up when they have waited too long"

    def sample_params(self, spec, rnd):
        return {"limit": rnd.randint(4, 9), "counts": rnd.choice(COUNTS)}

    def param_changes(self, spec, p, rnd):
        new = "UNASSIGNED" if p["counts"] == "ALL" else "ALL"
        summary = ("The patience count of a waiting passenger now grows only in the ticks in which its hall call is "
                   "assigned to no car" if new == "UNASSIGNED" else
                   "The patience count of a waiting passenger now grows in every tick in which it waits")
        limit = rnd.choice([v for v in range(max(4, p["limit"] - 3), p["limit"] + 4) if v != p["limit"]])
        return [ParamChange("counts", new, summary),
                ParamChange("limit", limit, f"The patience of a passenger whose CALL command has no key `patience` "
                                            f"is now {limit} ticks instead of {p['limit']}")]

    def section(self, spec, p):
        return (f"Every passenger has a patience, a number of ticks: the value of the key `patience` of its CALL "
                f"command, or {p['limit']} when the command has no such key. A waiting passenger also has a patience "
                "count, which is 0 each time it begins to wait at a floor.\n\n"
                f"In the tally step, after the wait times grow, {count_text(p)}. Then every waiting passenger whose "
                "patience count has reached its patience gives up, one after another in the order of their waiting "
                "numbers, the smallest first: the simulator writes `GIVEUP <passenger> <floor>`, with the floor where "
                "it waits, and the passenger terminates in the state `LEFT`. It leaves the waiting line, so that its "
                "hall call goes off when it was the last passenger of the call (see Hall calls).")

    def call_keys(self, spec, p):
        return [("patience=<ticks>", "The key `patience`, when present, is a number of ticks, 1 or more, and gives "
                                     "the patience of the passenger (see Patience).")]

    def events(self, spec, p):
        return [Event("GIVEUP", "passenger, floor", "The passenger gave up waiting at the floor.")]

    def states(self, spec, p):
        return [LEFT_STATE]

    def step_notes(self, spec, p):
        return {"TALLY": ["Then waiting passengers whose patience has run out give up (see Patience)."]}

    def report_lines(self, spec, p):
        return ["`GAVEUP <n>`, where n is the number of `GIVEUP` events."]

    def call_fields(self, gen, p, name, focus):
        if gen.chance(0.7 if focus else 0.15):
            return [f"patience={gen.rnd.randint(2, 8)}"]
        return []
