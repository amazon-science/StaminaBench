"""Lines (see engine/features/lines.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.warehouse_sim.features.largest import ranking_text


def count_text(spec, p) -> str:
    if p["count"] == "NEEDED":
        return ("The line count of an order, at the start of an allocation step, is the number of its lines whose "
                "need is 1 or more at that moment, whatever stock their items have. A line whose need is 0 does not "
                "count, also when it has allocated or picked units.")
    return ("The line count of an order is the number of its lines, whatever the state of their units: a line "
            "counts also when its need is 0.")


def meeting_texts(spec) -> list:
    texts = []
    if spec.has("amend") and spec.param("amend", "new") == "ADD":
        texts.append("A line that an AMEND command added to the order counts as any other line of the order (see "
                     "Amendments).")
    if spec.has("kits"):
        texts.append("The lines of an order whose ORDER command had kit lines are the lines that Kits makes, one "
                     "per item: a kit line of the command is not a line of the order, and a part line counts once, "
                     "also when it got units from several lines of the command (see Kits).")
    if spec.has("subs"):
        texts.append("A line is one line of its own item, also when it takes units from the lots of a substitute "
                     "(see Substitutes).")
    return texts


class LinesDef(FeatureDef):
    NAME = "lines"
    TITLE = "Line counts"
    POLICIES = ("LINES",)
    ADDED = ("The new allocation policy `LINES`, which ranks the orders by their line counts, is added and is now "
             "the allocation policy")

    def sample_params(self, spec, rnd):
        return {"count": rnd.choice(("NEEDED", "ALL")), "first": rnd.choice(("FEWEST", "MOST"))}

    def param_changes(self, spec, p, rnd):
        count = "ALL" if p["count"] == "NEEDED" else "NEEDED"
        first = "MOST" if p["first"] == "FEWEST" else "FEWEST"
        return [
            ParamChange("count", count, "The line count of an order now counts all its lines" if count == "ALL" else
                        "The line count of an order now counts only its lines that need units"),
            ParamChange("first", first, "The policy `LINES` now ranks the orders with the most lines first"
                        if first == "MOST" else "The policy `LINES` now ranks the orders with the fewest lines first"),
        ]

    def section(self, spec, p):
        return "\n\n".join([
            " ".join([count_text(spec, p)] + meeting_texts(spec)),
            f"With this section, the allocation policy can also be {self.policy_summary(spec, p, 'LINES')}; the "
            "Allocation section gives the policy in force.",
        ])

    def policy_summary(self, spec, p, policy):
        return "`LINES`, which ranks the orders by their line counts"

    def policy_text(self, spec, p):
        first = "the fewest first" if p["first"] == "FEWEST" else "the largest first"
        return ranking_text("LINES", [
            ("line count", f"their line counts at the start of the step (see Line counts), {first}"),
            ("need", "their need at the start of the step, the smallest first"),
        ])
