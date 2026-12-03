"""Pallets (see engine/features/pallets.py)."""

from staminabench.benchmarks.factory_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.factory_sim.features.precedence import release_moment
from staminabench.benchmarks.factory_sim.texts import and_list, ticks_text

COUNTS = (2, 3, 4)
PICKS = ("LOWEST", "LONGEST")
ORDERS = ("FIFO", "PRIORITY")
RETS = (0, 1, 2)


def pick_text(p) -> str:
    if p["pick"] == "LOWEST":
        return "the free pallet with the lowest number."
    return ("the free pallet that has been free the longest: the one that became free at the earliest tick, where a "
            "pallet that has never been held counts as free since tick 0, and among pallets free since the same tick, "
            "the one with the lowest number.")


def pick_summary(pick: str) -> str:
    return {"LOWEST": "the free pallet with the lowest number",
            "LONGEST": "the pallet that has been free the longest"}[pick]


def taker_text(p) -> str:
    if p["order"] == "FIFO":
        return "the first job of the pallet queue"
    return ("the most urgent job of the pallet queue, by its effective priority at that moment (see Jobs), and among "
            "equally urgent ones the first of them in the pallet queue")


def order_summary(order: str) -> str:
    return {"FIFO": "the first job of the pallet queue", "PRIORITY": "the most urgent job of the pallet queue"}[order]


def ret_summary(ret: int) -> str:
    return "at once when its job terminates" if ret == 0 else f"{ticks_text(ret)} after its job terminates"


def pallet_count(n: int) -> str:
    return f"{n} pallets"


class PalletsDef(FeatureDef):
    NAME = "pallets"
    TITLE = "Pallets"
    ADDED = ("Every job that a RELEASE command creates now rides on one of a few pallets, from its move to its first "
             "station until it terminates, and waits when no pallet is free")
    CROWDS = True

    def sample_params(self, spec, rnd):
        return {"count": rnd.choice(COUNTS), "pick": rnd.choice(PICKS), "order": rnd.choice(ORDERS),
                "ret": rnd.choice(RETS)}

    def param_changes(self, spec, p, rnd):
        count = rnd.choice([v for v in (p["count"] - 1, p["count"] + 1) if v in COUNTS])
        pick = "LONGEST" if p["pick"] == "LOWEST" else "LOWEST"
        order = "PRIORITY" if p["order"] == "FIFO" else "FIFO"
        ret = rnd.choice([v for v in RETS if v != p["ret"]])
        return [
            ParamChange("count", count, f"The factory now has {pallet_count(count)} instead of "
                                        f"{pallet_count(p['count'])}"),
            ParamChange("pick", pick, f"A job now takes {pick_summary(pick)}, instead of {pick_summary(p['pick'])}"),
            ParamChange("order", order, f"A returned pallet now passes to {order_summary(order)}, instead of "
                                        f"{order_summary(p['order'])}"),
            ParamChange("ret", ret, f"A pallet is now returned {ret_summary(ret)}, instead of "
                                    f"{ret_summary(p['ret'])}"),
        ]

    def moment(self, spec) -> str:
        """When a job that a RELEASE command creates reaches the pallets."""
        cases = []
        if spec.has("precedence"):
            freed = (", or, when it was held as that wait ended, right after the `FREED` event that freed it (see "
                     "Hold)" if spec.has("hold") else "")
            cases.append("when it waited for its predecessor (see Precedence), right after the `WAKE` event that "
                         f"ended that wait{freed}")
        return release_moment(spec, cases)

    def section(self, spec, p):
        n = p["count"]
        others = ((["a child of an S step (see Splitting)"] if spec.has("split") else [])
                  + (["a replacement (see Replacement)"] if spec.has("replace") else []))
        none = (f" Only jobs that RELEASE commands create need pallets: {and_list(others, 'or')} never takes one "
                "and never waits for one." if others else "")
        leaves = (" A job keeps its pallet also after it has left the factory in the sense of the WIP limit (see WIP "
                  "limit)." if spec.has("conwip") and spec.param("conwip", "free") == "LAST" else "")
        intro = (f"The factory has {n} pallets, numbered from 1 to {n}. A pallet is free, held by a job, or in "
                 "return. Every job that a RELEASE command creates needs a pallet: it takes one before it moves to "
                 "the station of its first operation, and it holds it until it terminates, in whatever states it is "
                 f"in between. A job takes at most one pallet.{none}{leaves}")
        holders = [name for name, on in (("Cadence", spec.has("cadence")), ("the WIP limit", spec.has("conwip")),
                                         ("Precedence", spec.has("precedence"))) if on]
        before = (f" The rules of {and_list(holders)} come first: a job that they hold back takes no pallet and does "
                  "not wait for one until they let it move, and a job that terminates before that never takes one."
                  if holders else "")
        held = (" Being held does not change these rules: a held job takes a pallet or waits for one as any other job "
                "(see Hold)." if spec.has("hold") else "")
        take = (f"A job that a RELEASE command creates reaches the pallets when it is about to move to the station of "
                f"its first operation for the first time: {self.moment(spec)}.{before} When a pallet is free, the job "
                f"takes {pick_text(p)} The simulator writes `PALLET <job> <pallet>`, and the job moves to the station "
                "of its first operation (see Routes). When no pallet is free, the job waits for a pallet: the "
                "simulator writes `WAIT <job> PALLET`, and the job joins the tail of the pallet queue. The pallet "
                f"queue holds the jobs that wait for a pallet, in the order in which they joined it.{held}")
        if p["ret"] == 0:
            back = ("When a job that holds a pallet terminates, the pallet is returned at once, in the clean-up of "
                    "the job (see Termination).")
        else:
            back = (f"When a job that holds a pallet terminates, at its finish tick f, the pallet is in return until "
                    f"tick f + {p['ret']}: it is returned at the start of that tick, before step 1 (see Ticks). The "
                    "pallets whose return ends at one tick are returned one after another, in ascending order of "
                    "number. A pallet in return is neither free nor held, and pallets in return do not keep the "
                    "simulation from ending (see Ticks).")
        returned = (f"{back} When a pallet is returned, the simulator writes `RETURNED <pallet>`. When the pallet queue "
                    f"is not empty, {taker_text(p)} takes the pallet at once: it leaves the pallet queue and holds "
                    "the pallet, the simulator writes `PALLET <job> <pallet>`, and its wait ends, so that it wakes "
                    "(see Jobs) and goes on with its route: it moves to the station of its first operation (see "
                    "Routes). Otherwise the pallet becomes free at that tick.")
        report = ("Every pallet has a held time, 0 at the start: the number of run steps in which a job held it (see "
                  "Ticks).")
        return "\n\n".join([intro, take, returned, report])

    def events(self, spec, p):
        return [Event("PALLET", "job, pallet", "The job took the pallet."),
                Event("RETURNED", "pallet", "The pallet was returned.")]

    def wait_reasons(self, spec, p):
        return [("PALLET", "a wait for a pallet (see Pallets)")]

    def step_notes(self, spec, p):
        notes = {"COMMANDS": ["Before a job that a RELEASE command creates moves to the station of its first "
                              "operation, it takes a pallet or waits for one (see Pallets)."],
                 "RUN": ["Every pallet that a job holds in this step counts tick t: its held time grows by 1 (see "
                         "Pallets)."]}
        if p["ret"]:
            notes["START"] = ["Before step 1, the pallets whose return ends at tick t are returned (see Pallets)."]
        return notes

    def termination(self, spec, p):
        back = ("the pallet is returned (see Pallets)" if p["ret"] == 0 else
                f"the pallet is in return from then on, until it is returned {ticks_text(p['ret'])} later (see "
                "Pallets)")
        return [f"When the job waits for a pallet, it leaves the pallet queue. When it holds a pallet, {back}."]

    def job_fields(self, spec, p):
        return ["pallet is the number of the pallet that the job took, or `-` when it took none (see Pallets)"]

    def report_lines(self, spec, p):
        return ["A line per pallet, in ascending order of number: `PALLET <pallet> <uses> <held>`, where uses is the "
                "number of `PALLET` events with the pallet and held is its held time (see Pallets)."]
