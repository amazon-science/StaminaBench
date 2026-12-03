"""Waitpolicy (see engine/features/waitpolicy.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.warehouse_sim.features.largest import BY_PRIORITY, ranking_text


def measure_text(p) -> str:
    if p["measure"] == "TOTAL":
        return ("The waiting time of an order is its wait, as the report counts it: the number of tally steps in "
                "which the order was `OPEN` with a need of 1 or more. In an allocation step, the waiting time of an "
                "order counts the tally steps of the ticks before.")
    return ("The waiting time of an order is its waiting streak: the number of tally steps in which its wait grew "
            "since the last allocation step in which a line of the order took units, or since the order was placed "
            "when no line of it has taken units yet. The wait of an order grows in every tally step in which the "
            "order is `OPEN` with a need of 1 or more. When a line of the order takes units, in the allocation "
            "step, the streak goes back to 0: this does not move the order in the ranking of that step, which is "
            "made at its start, but the next allocation steps see the new streak. For example, an order that takes "
            "units in the allocation step of tick 5 and is `OPEN` with a need of 1 or more in the tally steps of "
            "ticks 5, 6 and 7 has a waiting streak of 3 at the start of the allocation step of tick 8.")


def meeting_texts(spec, p) -> list:
    texts = []
    if spec.has("holds"):
        what = "its wait" if p["measure"] == "TOTAL" else "its wait, and so its streak,"
        texts.append(f"The tally steps in which an order is `HELD` do not count: {what} does not grow in them (see "
                     "Holds).")
    if spec.has("aging"):
        texts.append("The priority of an order in these policies is its priority at the start of the step, after "
                     "the promotions of the tally steps before (see Aging).")
    return texts


class WaitpolicyDef(FeatureDef):
    NAME = "waitpolicy"
    TITLE = "Waiting time"
    POLICIES = ("STARVED", "WAIT")
    ADDED = ("The new allocation policies `STARVED`, which puts the orders that have waited long first, and `WAIT`, "
             "which ranks the orders by how long they have waited, are added, and the allocation policy is now "
             "`STARVED`")

    def sample_params(self, spec, rnd):
        return {"limit": rnd.randint(3, 6), "measure": rnd.choice(("TOTAL", "STREAK"))}

    def param_changes(self, spec, p, rnd):
        limit = rnd.choice([n for n in range(3, 7) if n != p["limit"]])
        measure = "STREAK" if p["measure"] == "TOTAL" else "TOTAL"
        return [
            ParamChange("measure", measure, "The waiting time of an order now counts only the tally steps since it "
                                            "last took units" if measure == "STREAK" else
                        "The waiting time of an order is now its whole wait"),
            ParamChange("limit", limit, f"An order is now starved when its waiting time is {limit} or more, instead "
                                        f"of {p['limit']} or more"),
        ]

    def section(self, spec, p):
        return "\n\n".join([
            " ".join([measure_text(p)] + meeting_texts(spec, p)),
            "With this section, the allocation policy can also be `STARVED`, which puts the orders that have waited "
            "long first, or `WAIT`, which ranks the orders by their waiting time; the Allocation section gives the "
            "policy in force.",
        ])

    def policy_summary(self, spec, p, policy):
        if policy == "STARVED":
            return "`STARVED`, the orders that have waited long first"
        return "`WAIT`, the orders by their waiting time, the largest first"

    def policy_text(self, spec, p):
        if spec.policy == "WAIT":
            return ranking_text("WAIT", [
                ("waiting time", "their waiting time at the start of the step (see Waiting time), the largest "
                                 "first"),
                ("priority", BY_PRIORITY),
            ])
        return (f"The allocation policy is `STARVED`: an order is starved when its waiting time at the start of the "
                f"step (see Waiting time) is {p['limit']} or more. The starved orders come first, ranked by their "
                f"numbers, the smallest first, whatever their priorities. The other orders come after them, ranked "
                f"by {BY_PRIORITY}, and orders of equal priority by their numbers, the smallest first.")
