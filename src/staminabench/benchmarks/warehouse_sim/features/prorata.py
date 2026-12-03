"""Prorata (see engine/features/prorata.py). The module also holds the texts that the policies of batch Q2 share: the
orders that take part, the rules that move orders ahead, and the scarce workloads of a feature in focus."""

from staminabench.benchmarks.warehouse_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.warehouse_sim.texts import and_list

RESTS = ("NUMBER", "NEED", "REMAINDER")
REST_SUMMARIES = {
    "NUMBER": "Under `PRORATA`, the units that the rounding down of the shares leaves now go to the claims in the "
              "order of the numbers of their orders",
    "NEED": "Under `PRORATA`, the units that the rounding down of the shares leaves now go first to the claims with "
            "the largest needs",
    "REMAINDER": "Under `PRORATA`, the units that the rounding down of the shares leaves now go first to the claims "
                 "whose rounding cut off the most",
}


def kept_out(spec) -> list:
    """The sentences on the orders that the rules of other sections keep out of the allocation step."""
    kinds = []
    if spec.has("holds"):
        kinds.append("an order in the state `HELD` (see Holds)")
    if spec.has("credit") and spec.param("credit", "mode") == "WAIT":
        kinds.append("an order that is kept out by the credit of its customer when the step begins, after the "
                     "check of Credit (see Credit)")
    if spec.has("waves"):
        kinds.append("an order that no wave has released, after the wave of the step if there is one (see Waves)")
    return kinds


def movers(spec) -> list:
    return [title for name, title in (("rush", "Rush orders"), ("topup", "Top-ups")) if spec.has(name)]


def rest_text(p) -> str:
    if p["rest"] == "NUMBER":
        return "in the order of the numbers of their orders, the smallest first"
    if p["rest"] == "NEED":
        return ("in the order of their needs, the largest first, and claims of equal need in the order of the numbers "
                "of their orders, the smallest first")
    return ("in the order of the parts that the rounding down cut off, the largest first, and claims of equal cut "
            "parts in the order of the numbers of their orders, the smallest first. The cut part of a claim is p × "
            "need − d × ⌊p × need / d⌋, the remainder of p × need divided by d")


def example_text(p) -> str:
    shares = {"NUMBER": ("order 2", "2, 3 and 1"), "NEED": ("order 4, whose need is the largest", "1, 4 and 1"),
              "REMAINDER": ("order 5, whose cut part, 18 − 10 = 8, is the largest; the cut parts of orders 2 and 4 "
                            "are 2 and 0", "1, 3 and 2")}[p["rest"]]
    return ("For example, 6 units shared among the claims of orders 2, 4 and 5, whose needs are 2, 5 and 3, so that "
            "d is 10: they first get ⌊6 × 2 / 10⌋ = 1, ⌊6 × 5 / 10⌋ = 3 and ⌊6 × 3 / 10⌋ = 1 units, which leaves "
            f"1 unit; it goes to {shares[0]}, and the shares are {shares[1]}.")


def shared_by_text(p) -> str:
    """How the pool of a short item is shared, in short."""
    if p["tiers"] == "ALL":
        return "in proportion to their needs"
    return ("by the priorities of their orders and, in the first priority that cannot get all that it needs, in "
            "proportion to their needs")


def tiers_text(p) -> str:
    if p["tiers"] == "ALL":
        return "The pool is shared among all the claims of the item as said below, with p the pool and d the demand."
    return ("The pool of a short item goes to the claims in tiers by priority: first the claims of the orders of "
            "priority 1, then those of priority 2, then those of priority 3, with the priorities of the orders at "
            "the start of the step. For each priority in turn, when what is left of the pool is at least the sum of "
            "the needs of the claims of that priority, each of these claims gets its need as its share, and what is "
            "left of the pool goes down by that sum. Otherwise what is left of the pool is shared among the claims "
            "of that priority as said below, with p the units left and d the sum of their needs, and the claims of "
            "the less urgent priorities get a share of 0.")


def target_text(spec) -> str:
    if not spec.has("caps"):
        return "When an order is allocated, the target of each of its lines whose need is 1 or more is its share."
    if spec.param("caps", "per") == "ORDER":
        cap = "what its order has left of its cap at that moment"
    else:
        cap = "what the line has left of its cap"
    return (f"When an order is allocated, each of its lines whose need is 1 or more gets a target, the smaller of its "
            f"share and {cap} (see Caps): the rules of Caps hold with the share in place of the need.")


def fill_text(spec) -> str:
    shared = spec.has("caps") and spec.param("caps", "per") == "ORDER"
    goes_down = " What the order has left of its cap goes down by the units that each line takes." if shared else ""
    if spec.fill == "PARTIAL":
        return ("The fill rule is `PARTIAL`: each of these lines in turn takes as many units as it can, up to its "
                f"target; its other units stay needed.{goes_down}")
    if spec.fill == "LINE":
        return ("The fill rule is `LINE`: a line whose share is smaller than its need takes nothing in this step"
                + (" and gets no target" if spec.has("caps") else "") + ". Each other line in turn takes its target "
                "when it can take its whole target, and otherwise it takes nothing in this step." + goes_down)
    if shared:
        targets = ("first every one of these lines gets its target, one line after another: the smaller of its share "
                   "and what the order has left of its cap after the targets of the lines before it.")
    else:
        targets = "every one of these lines has its target."
    zero = (" A line whose target is 0 takes nothing, and it does not keep the other lines from taking their targets."
            if spec.has("caps") else "")
    return ("The fill rule is `ORDER`: when the share of one of these lines is smaller than its need, the order takes "
            "nothing in this step" + (" and its lines get no targets" if spec.has("caps") else "") + ". Otherwise "
            f"{targets} The order takes units only when every one of these lines can take its whole target; then each "
            "of them in turn takes its target; otherwise no line of the order takes anything in this step." + zero)


def meetings_text(spec) -> str:
    out = []
    if spec.has("caps"):
        out.append("Under `PRORATA`, the field `<capped>` of an order (see Caps) counts the allocation steps in which a "
                   "line of the order got a target smaller than its share.")
    if spec.has("lineorder"):
        out.append("The lines of an order take their targets in the order of the line rule (see Line ranking).")
    moved = movers(spec)
    if moved:
        out.append(f"The rules that move orders ahead in the ranking (see {and_list(moved)}) change the order in "
                   "which the orders take their shares, not the shares.")
    if spec.has("noskip"):
        out.append("No overtaking holds under `PRORATA` too: right after the allocation of an order, a line of it "
                   "that is short of its item blocks the item (see No overtaking), and a line for which the item is "
                   "then blocked takes none of its units, whatever its share. No item is blocked when the pools are "
                   "computed, at the start of the step.")
    if spec.has("reserve"):
        out.append("A lot offers the units that it holds for a reservation only to the lines of the order of the "
                   "reservation (see Reservations), so these units count in the pool only when that order has a "
                   "claim of the item, and a claim of another order may then be unable to take its whole share.")
    if spec.has("safety"):
        out.append("A lot offers a protected line fewer units than its free units (see Safety stock), so the safety "
                   "stock counts in the pool only when a claim that is not protected can take it, and a protected "
                   "claim may then be unable to take its whole share.")
    if spec.has("nomix"):
        out.append("Every lot that a claim can take units from counts in the pool, but a line takes units from a "
                   "single lot (see Single lot), so it may take fewer units than its share.")
    if spec.has("fitlot"):
        out.append("Under the lot policy `FIT`, every lot that a claim can take units from counts in the pool too, "
                   "also a lot that does not fit the claim, but a line takes units only from the lots that the rules "
                   "of `FIT` let it take units from (see Fitting lots), so it may take fewer units than its share, "
                   "or none.")
    if spec.has("quotas"):
        if spec.param("quotas", "mode") == "HARD":
            out.append("When the pools are computed, at the start of the step, the quota left of every item is its "
                       "whole quota (see Quotas): each lot offers a claim that the quota limits at most the whole "
                       "quota of the lot's item, so that the pool of an item can be more than its quota. The lines "
                       "then take their targets under the quota left at the moment of each take, so a line may take "
                       "fewer units than its share, or none.")
        else:
            out.append("When the pools are computed, at the start of the step, no quota is used up (see Quotas), so "
                       "that the pool counts the lots of an item whatever its quota. Once the quota of an item is "
                       "used up, a line that the quota limits takes nothing of the item in the allocation of an "
                       "order that begins after that, whatever its share.")
    if spec.has("subs"):
        out.append("A line takes its units from the lots of its item and of its substitutes, as usual, so that the "
                   "claims of an item can take units that the pool of a substitute counted too.")
    return " ".join(out)


class ProrataDef(FeatureDef):
    NAME = "prorata"
    TITLE = "Pro-rata"
    POLICIES = ("PRORATA",)
    ADDED = ("The new allocation policy `PRORATA`, which shares the units of an item that is short among the lines "
             "that need it, is added, and the allocation policy is now `PRORATA`")

    def sample_params(self, spec, rnd):
        return {"rest": rnd.choice(RESTS), "tiers": rnd.choice(("ALL", "PRIORITY"))}

    def param_changes(self, spec, p, rnd):
        tiers = "PRIORITY" if p["tiers"] == "ALL" else "ALL"
        return [ParamChange("rest", rest, REST_SUMMARIES[rest]) for rest in RESTS if rest != p["rest"]] + [
            ParamChange("tiers", tiers, "Under `PRORATA`, the pool of a short item now goes to the claims tier by "
                                        "tier, by priority" if tiers == "PRIORITY" else
                        "Under `PRORATA`, the pool of a short item is now shared among all its claims at once")]

    def section(self, spec, p):
        claims = ("The claims of an item are the lines of that item whose need is 1 or more in the orders that take "
                  "part in the step; an order has at most one line of an item, so an item has at most one claim per "
                  "order. The demand of an item is the sum of the needs of its claims.")
        kinds = kept_out(spec)
        if kinds:
            claims += f" An order that takes no part has no claim, such as {and_list(kinds, 'or')}."
        pool = ("The pool of an item is the number of units that its lots can give its claims when the step begins: "
                "for each lot that at least one of the claims can take units from, as the Allocation section says, "
                "the most units that the lot offers one of the claims, and the sum of these over the lots.")
        if spec.has("subs"):
            pool += (" The lots that a claim can take units from are those of its item and of the substitutes of its "
                     "item (see Substitutes), so that a lot can count in the pools of several items.")
        if spec.has("nomix"):
            pool += " All these lots count, before each line chooses the one lot that it takes units from."
        return "\n\n".join([
            "With this section, the allocation policy can also be `PRORATA`, which shares the units of an item that "
            f"is short among the lines that need it, {shared_by_text(p)}. The Allocation section gives the "
            "policy in force, and the rules below hold when it is `PRORATA`.",
            "At the start of every allocation step, once the orders that take part are ranked and before the first "
            "order is allocated, every line of these orders whose need is 1 or more gets a share, the most units "
            "that it may take in the step. " + claims + " " + pool,
            "When the pool of an item is at least its demand, the share of each of its claims is its need. "
            "Otherwise the item is short. When its pool is 0, the share of each of its claims is 0. When its pool "
            "is 1 or more, the simulator writes `SHARE <item> <pool> <demand>`, and the pool is shared as follows; "
            "these events come in alphabetical order of their items, before the first `ALLOC` of the step. "
            + tiers_text(p)
            + " To share p units among claims whose needs add up to d, more than p, each claim first gets ⌊p × need "
            "/ d⌋ units, with its need at the start of the step. The units that this leaves, p minus the sum of "
            "these, are fewer than the claims, and they go one by one, 1 unit per claim, to the claims "
            + rest_text(p) + ". So no claim gets more than its need. " + example_text(p),
            "Then the orders are allocated one by one in the ranking of the step, and a line takes at most its "
            "share: the fill rule works on targets instead of needs. " + target_text(spec) + " " + fill_text(spec)
            + " The units of a share that a line does not take go to no other line in the step: they stay free "
            "units of their lots. The shares are made once, at the start of the step, and end with it. "
            + meetings_text(spec),
        ]).rstrip()

    def policy_summary(self, spec, p, policy):
        return "`PRORATA`, which shares the units of a short item among the lines that need it"

    def policy_text(self, spec, p):
        return ("The allocation policy is `PRORATA`: the orders are ranked by their numbers, the smallest first. "
                "Before the first order is allocated, the units of every item whose lines need more units than its "
                f"lots can give are shared among these lines {shared_by_text(p)}, as Pro-rata says, and when an "
                "order is allocated, each of its lines takes at most its share, by the fill rule on shares that "
                "Pro-rata gives in place of the fill rule below.")

    def events(self, spec, p):
        return [Event("SHARE", "item, pool, demand", "Under `PRORATA`, the item was short at the start of the "
                                                     "allocation step, and its pool was shared among its claims.")]

    def item_report_fields(self, spec, p):
        return ["`<shared>` is the number of `SHARE` events of the item"]

    def shape(self, gen, p, focus):
        scarce(gen, focus)


def scarce(gen, focus) -> None:
    """In focus, some receipts bring fewer units, so that the items are short more often."""
    if not focus:
        return
    for r in gen.receipts:
        if gen.chance(0.4):
            r.qty = max(1, r.qty // 2)
