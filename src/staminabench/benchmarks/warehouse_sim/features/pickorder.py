"""Pickorder (see engine/features/pickorder.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import FeatureDef, ParamChange

TURNS = ("LONGEST", "FEWEST", "MOST")
SUMMARIES = {
    "LONGEST": "In the picking step, the picker that has been idle the longest now takes a task first",
    "FEWEST": "In the picking step, the picker that has finished the fewest tasks now takes a task first",
    "MOST": "In the picking step, the picker that has finished the most tasks now takes a task first",
}


def ties_text(p) -> str:
    return "in picker order" if p["ties"] == "FIRST" else "in reverse picker order, the last picker first"


def turn_text(p) -> str:
    if p["turn"] == "LONGEST":
        return ("The turn order is `LONGEST`: the pickers are ranked by their idle ticks, the most first, and "
                f"pickers with as many idle ticks {ties_text(p)}. The idle ticks of a picker are the number of tally "
                "steps in a row, up to the last one, in which it was `IDLE`: they are 0 at tick 0, and in every "
                "tally step, those of each `IDLE` picker grow by 1 and those of a picker in any other state become "
                "0. For example, at tick t, a picker that has been `IDLE` since tick 0 has t idle ticks, and a "
                "picker that finished its task in the completion step of tick t has 0.")
    most = "fewest" if p["turn"] == "FEWEST" else "most"
    return (f"The turn order is `{p['turn']}`: the pickers are ranked by the number of tasks that they have "
            f"finished so far, which is the number of their `PICKED` events, the {most} first, and pickers that "
            f"have finished as many {ties_text(p)}.")


class PickorderDef(FeatureDef):
    NAME = "pickorder"
    TITLE = "Picking turns"
    ADDED = "The picking step now takes the pickers in a turn order of their own instead of picker order"

    def sample_params(self, spec, rnd):
        # MOST keeps picker order when every task takes 1 tick (the first picker always finishes the most), so the
        # add step, which must be observable, starts with one of the other two.
        return {"turn": rnd.choice(("LONGEST", "FEWEST")), "ties": rnd.choice(("FIRST", "LAST"))}

    def param_changes(self, spec, p, rnd):
        ties = "LAST" if p["ties"] == "FIRST" else "FIRST"
        return [ParamChange("turn", turn, SUMMARIES[turn]) for turn in TURNS if turn != p["turn"]] + [
            ParamChange("ties", ties, "Pickers that tie in the turn order now come in reverse picker order"
                        if ties == "LAST" else "Pickers that tie in the turn order now come in picker order")]

    def section(self, spec, p):
        return "\n\n".join([
            "In the picking step, the simulator takes the pickers in their turn order instead of picker order: "
            "each picker in turn that is `IDLE` takes a task as Picking says. The turn order is set at the start "
            "of the picking step, and the tasks that pickers begin in that step do not change it.",
            turn_text(p),
        ])

    def task_rules(self, spec, p):
        return ["The pickers are taken in their turn order instead of picker order (see Picking turns)."]

    def step_notes(self, spec, p):
        if p["turn"] == "LONGEST":
            return {"TALLY": ["The idle ticks of every picker are counted (see Picking turns)."]}
        return {}
