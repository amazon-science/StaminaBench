"""Splitpick (see engine/features/splitpick.py)."""

from staminabench.benchmarks.warehouse_sim.engine.features.splitpick import pieces
from staminabench.benchmarks.warehouse_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.warehouse_sim.texts import and_list

MAXES = (2, 3, 4)


def mode_text(p) -> str:
    top = p["max"]
    k = 2 * top + 1
    example = and_list([str(u) for u in pieces(k, top, p["mode"])])
    if p["mode"] == "FULL":
        return (f"The first n − 1 pieces hold {top} units each, and the last one holds the rest, "
                f"k − (n − 1) × {top} units: for example, a take of {k} units makes pieces of {example} units.")
    return ("The pieces share the k units as evenly as possible, the larger ones first: each piece holds ⌊k / n⌋ "
            f"units, and the first (k mod n) pieces hold 1 unit more. For example, a take of {k} units makes "
            f"pieces of {example} units.")


def ship_text(spec, p) -> str:
    if p["ship"] == "APART":
        return "The pieces ship as tasks do: the picked units of a finished piece ship by the shipping rule."
    text = ("The pieces of one take ship together. In the shipping step, the picked units of a finished piece are "
            "held back while another piece of the same take is waiting or being picked: the order ships its other "
            "picked units by the shipping rule, and when all its picked units are held back, it does not ship in "
            "that step. A piece that was dropped does not hold the other pieces back.")
    if spec.has("recall") and spec.param("recall", "finished") == "SCRAP":
        text += (" A finished piece whose units a recall scrapped (see Recall) has no picked units, so it holds "
                 "nothing back.")
    if spec.ship == "COMPLETE":
        text += (" The shipping rule is `COMPLETE`, so an order ships only when it has no needed or allocated unit; "
                 "then none of its pieces is waiting or being picked, and nothing is held back.")
    return text


class SplitpickDef(FeatureDef):
    NAME = "splitpick"
    TITLE = "Split tasks"
    ADDED = "A take of many units is now split into several smaller tasks"
    RESTRICTS_SHIPPING = True

    def sample_params(self, spec, rnd):
        return {"max": rnd.choice((2, 3, 3, 4)), "mode": rnd.choice(("FULL", "EVEN")),
                "ship": rnd.choice(("APART", "TOGETHER"))}

    def param_changes(self, spec, p, rnd):
        top = rnd.choice([m for m in MAXES if abs(m - p["max"]) == 1])
        ship = "TOGETHER" if p["ship"] == "APART" else "APART"
        changes = [ParamChange("max", top, f"A take is now split when it has more than {top} units, instead of "
                                           f"{p['max']}")]
        if p["max"] > 2:  # with pieces of at most 2 units, both modes make the same pieces
            mode = "EVEN" if p["mode"] == "FULL" else "FULL"
            changes.append(ParamChange("mode", mode,
                                       "A split take now shares its units evenly over its pieces" if mode == "EVEN"
                                       else "A split take now makes full pieces first and puts the rest last"))
        changes.append(ParamChange("ship", ship,
                                   "The pieces of a split take now ship together, once none of them waits or is "
                                   "being picked" if ship == "TOGETHER" else
                                   "The pieces of a split take now ship on their own"))
        return changes

    def section(self, spec, p):
        top = p["max"]
        split = " ".join([
            "Each time a line takes units from a lot, the units that it takes from that lot at that time form one "
            f"take. A take of k units, where k is more than {top}, is split: it creates "
            f"n = ⌈k / {top}⌉ tasks instead of one, its pieces, which together hold the k units. {mode_text(p)} The pieces are created one after another in that order, each with the next task "
            "number, and the simulator writes one `ALLOC <task> <order> <item> <units> <lot>` per piece, with the "
            f"units of the piece, before the next piece is created. A take of {top} units or fewer creates one task, "
            "as usual.",
            "Splitting changes neither the units that a line takes nor the lots it takes them from nor the fill "
            "rule: it changes only the tasks that hold the units. Each piece is a task like any other: it waits in "
            "the task queue, and it is taken by a picker, finished, stopped or dropped on its own, so that several "
            "pickers can pick the pieces of one take at the same time."])
        return "\n\n".join([split, ship_text(spec, p)])

    def lot_rules(self, spec, p):
        return [f"A take of more than {p['max']} units creates several tasks instead of one (see Split tasks)."]

    def ship_rules(self, spec, p):
        if p["ship"] == "TOGETHER":
            return ["Picked units of a split take can be held back (see Split tasks)."]
        return []

    def report_lines(self, spec, p):
        return ["`SPLIT <takes> <pieces>`, where takes is the number of takes that were split and pieces is the "
                "number of tasks that they created."]

    def shape(self, gen, p, focus):
        """In focus: larger lines, with the stock for the extra units, so that takes are split often. Kit lines keep
        their units, since no RECEIVE command names a kit (see the Workload file section)."""
        from staminabench.benchmarks.warehouse_sim.sessions import ReceiveCmd  # sessions imports the features
        if not focus:
            return
        for o in gen.orders:
            for k, (item, qty) in enumerate(o.lines):
                if item in gen.items and gen.chance(0.4):
                    o.lines[k] = (item, qty + p["max"])
                    gen.receipts.append(ReceiveCmd(o.tick, item, p["max"] + gen.rnd.randint(0, 2)))
