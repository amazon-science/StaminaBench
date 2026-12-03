"""Roundrobin (see engine/features/roundrobin.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.warehouse_sim.features.prorata import kept_out, movers, scarce
from staminabench.benchmarks.warehouse_sim.texts import and_list, units_text

QUANTA = (1, 2, 3)


def quantum_text(p) -> str:
    q = units_text(p["quantum"])
    if p["per"] == "ORDER":
        return (f"In a turn, an order takes at most {q} in all, over all its lines: the quantum of the turn. What the "
                f"order has left of the quantum is {q} when its turn begins.")
    return f"In a turn, each line of an order takes at most {q}, whatever the other lines of the order take."


def least(items) -> str:
    """"the smaller of a and b", or "the smallest of a, b and c"."""
    return f"the {'smaller' if len(items) == 2 else 'smallest'} of {and_list(items)}"


def shared_bounds(spec, p) -> list:
    """The bounds that the lines of an order share in a turn."""
    shared = []
    if p["per"] == "ORDER":
        shared.append("what the order has left of the quantum")
    if spec.has("caps") and spec.param("caps", "per") == "ORDER":
        shared.append("what the order has left of its cap")
    return shared


def target_text(spec, p) -> str:
    bounds = ["its need"] + ([units_text(p["quantum"])] if p["per"] == "LINE" else [])
    bounds += [b + " at that moment" for b in shared_bounds(spec, p)]
    if spec.has("caps") and spec.param("caps", "per") == "LINE":
        bounds.append("what the line has left of its cap")
    return least(bounds)


def gets_text(spec, p) -> str:
    """How the lines of an order get their targets in a turn: one after another, from what the lines before them took,
    when they share a bound and the fill rule is not `ORDER` (which says it itself)."""
    if shared_bounds(spec, p) and spec.fill != "ORDER":
        return (f"each of these lines in turn gets a target when the simulator comes to it, {target_text(spec, p)}, "
                "after the units that the lines before it took in this turn")
    return f"each of these lines gets a target, {target_text(spec, p)}"


def fill_text(spec, p) -> str:
    shared = shared_bounds(spec, p)
    goes_down = (f" {and_list(shared)[0].upper()}{and_list(shared)[1:]} {'goes' if len(shared) == 1 else 'go'} down "
                 "by the units that each line takes." if shared else "")
    if spec.fill == "PARTIAL":
        return ("The fill rule is `PARTIAL`: each of these lines in turn takes as many units as it can, up to its "
                f"target; its other units stay needed.{goes_down}")
    if spec.fill == "LINE":
        return ("The fill rule is `LINE`: each of these lines in turn takes its target when it can take its whole "
                f"target, and otherwise it takes nothing in this turn.{goes_down}")
    if shared:
        bounds = ["its need"] + ([units_text(p["quantum"])] if p["per"] == "LINE" else [])
        bounds += [b + " after the targets of the lines before it" for b in shared]
        if spec.has("caps") and spec.param("caps", "per") == "LINE":
            bounds.append("what the line has left of its cap")
        targets = (f"first every one of these lines gets its target, one line after another: {least(bounds)}, as if "
                   "each line before it took its whole target.")
    else:
        targets = "first every one of these lines gets its target."
    return (f"The fill rule is `ORDER`: {targets} The order takes units in this turn only when every one of these "
            "lines can take its whole target; then each of them in turn takes its target; otherwise no line of the "
            "order takes anything in this turn.")


def order_text(p) -> str:
    if p["order"] == "SAME":
        return "in the order of the ranking"
    return ("the first round in the order of the ranking, the second one in the reverse of that order, the third one "
            "again in the order of the ranking, and so on, so that every round goes back the way the round before "
            "it came")


def caps_text(spec) -> str:
    if not spec.has("caps"):
        return ""
    c = spec.params("caps")
    who = "the order" if c["per"] == "ORDER" else "the line"
    if c["scope"] == "STEP":
        left = (f"what {who} has left of its cap when a turn begins is the cap minus the units that {who} took in "
                "its turns before, in the same step, or 0 when that is less than 0")
    else:
        left = (f"what {who} has left of its cap when a turn begins is the cap minus its allocated units at that "
                "moment, or 0 when that is less than 0")
    return (f"Under `ROUND`, an order is allocated in several turns of one step, and the rules of Caps hold for each "
            f"turn as for the allocation of an order, with the target above: {left}. The field `<capped>` of an "
            "order (see Caps) counts the allocation steps in which, in at least one turn, a line of the order got a "
            "target smaller than the smaller of its need and what the quantum leaves it.")


def meetings_text(spec, p) -> str:
    out = []
    caps = caps_text(spec)
    if caps:
        out.append(caps)
    moved = movers(spec)
    if moved:
        back = (" The rounds that go back take the orders in the reverse of this whole ranking, the orders that these "
                "rules moved ahead included." if p["order"] == "SNAKE" else "")
        out.append(f"The rules that move orders ahead in the ranking (see {and_list(moved)}) act once, on the "
                   "ranking at the start of the step, and the ranking does not change during the step." + back)
    each = []
    if spec.has("lineorder"):
        each.append("the line rule ranks the lines of the order anew at the start of each of its turns, with their "
                    "needs and the units that they can take at that moment (see Line ranking)")
    if spec.has("noskip"):
        if spec.param("noskip", "who") == "ALL":
            whom = "for all the turns after that in the step, the later turns of the order that blocked it included"
        else:
            whom = ("for the turns after that in the step of the orders of a less urgent priority than its block "
                    "level, as No overtaking says")
        each.append("No overtaking checks the lines of the order right after each of its turns, also after a turn in "
                    f"which it took nothing, and an item that a line blocks is blocked {whom}")
    if spec.has("nomix"):
        each.append("in each turn, a line chooses anew the one lot that it takes units from (see Single lot), so that "
                    "it can take units from different lots in different turns of one step")
    if each:
        out.append("For the rules of other sections, each turn of an order is an allocation of the order: "
                   + "; ".join(each) + ".")
    return " ".join(out)


class RoundrobinDef(FeatureDef):
    NAME = "roundrobin"
    TITLE = "Round robin"
    POLICIES = ("ROUND",)
    ADDED = ("The new allocation policy `ROUND`, under which the orders take units in rounds, a few units in each "
             "turn, is added, and the allocation policy is now `ROUND`")

    def sample_params(self, spec, rnd):
        return {"quantum": rnd.choice(QUANTA), "per": rnd.choice(("ORDER", "LINE")),
                "order": rnd.choice(("SAME", "SNAKE"))}

    def param_changes(self, spec, p, rnd):
        quantum = rnd.choice([q for q in QUANTA if q != p["quantum"]])
        per = "LINE" if p["per"] == "ORDER" else "ORDER"
        order = "SNAKE" if p["order"] == "SAME" else "SAME"
        return [
            ParamChange("quantum", quantum, f"Under `ROUND`, the quantum of a turn is now {units_text(quantum)}, "
                                            f"instead of {units_text(p['quantum'])}"),
            ParamChange("per", per, "Under `ROUND`, each line of an order now has a quantum of its own in a turn"
                        if per == "LINE" else "Under `ROUND`, the lines of an order now share one quantum in a turn"),
            ParamChange("order", order, "Under `ROUND`, every second round now takes the orders in the reverse order"
                        if order == "SNAKE" else "Under `ROUND`, every round now takes the orders in the same order"),
        ]

    def section(self, spec, p):
        kinds = kept_out(spec)
        part = (f" An order that takes no part in the step takes no turn, such as {and_list(kinds, 'or')}."
                if kinds else "")
        return "\n\n".join([
            "With this section, the allocation policy can also be `ROUND`, under which the orders take units in "
            "rounds, a few units in each turn. The Allocation section gives the policy in force, and the rules "
            "below hold when it is `ROUND`.",
            "Under `ROUND`, the orders that take part are ranked at the start of the step, and this ranking holds "
            "for the whole step. The orders are not allocated once each: they take units in rounds. In each round, "
            "every order that takes part takes one turn, " + order_text(p) + ". An order whose need is 0 when its "
            "turn would come takes no turn; it takes part in no more rounds of the step." + part + " The rounds go "
            "on while orders take units: after a round in which at least one order took a unit, a new round "
            "begins, and a round in which no order took a unit is the last round of the step.",
            quantum_text(p) + " In its turn, the simulator takes the lines of the order whose need is 1 or more at "
            "the start of the turn, in the order that the Allocation section gives, and " + gets_text(spec, p)
            + ". The fill rule works on these targets instead of needs. "
            + fill_text(spec, p)
            + " A line whose target is 0 takes nothing, and it does not keep the other lines from taking their "
            "targets. An order takes a turn in every round of the step while its need is 1 or more, whatever it took "
            "in the turns before, and so its lines that took nothing in a turn are taken again in its next turn. "
            "In every turn, the lots offer units by the rules of the Allocation section, as the turns "
            "before left them.",
            "As an example, which need not use the quantum and the fill rule of this warehouse: with a quantum of 2 "
            "units over all the lines of an order, the fill rule `PARTIAL` and the orders a and b in this ranking, "
            "each with one line of an item whose lots have 5 free units, a with a need of 4 and b with a need of 2: "
            "in the first round a takes 2 units and b 2 units; in the second round a takes 1 unit, the last free "
            "one, and b, whose need is 0, takes no turn; in the third round a takes nothing, and it is the last "
            "round. So the step has 2 rounds in which an order took a unit, and a still needs 1 unit.",
            meetings_text(spec, p),
        ]).rstrip()

    def policy_summary(self, spec, p, policy):
        return "`ROUND`, under which the orders take units in rounds"

    def policy_text(self, spec, p):
        return ("The allocation policy is `ROUND`: the orders are ranked by their numbers, the smallest first, but "
                "they are not allocated once each: they take units in rounds, a few units in each turn, as Round "
                "robin says, which also says how the fill rule works on the targets of a turn in place of the fill "
                "rule below.")

    def report_lines(self, spec, p):
        return ["`ROUNDS <rounds> <most>`, where rounds is the number of rounds, over all the allocation steps of "
                "the run under `ROUND`, in which at least one order took a unit, and most is the largest number of "
                "such rounds in one allocation step, 0 when there was none, so that the line is `ROUNDS 0 0` when the "
                "allocation policy is not `ROUND`."]

    def shape(self, gen, p, focus):
        scarce(gen, focus)
