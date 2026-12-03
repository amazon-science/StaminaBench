"""Costs (see engine/features/costs.py)."""

from staminabench.benchmarks.factory_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.factory_sim.features.histogram import blocked_text, stop_causes, stops_text
from staminabench.benchmarks.factory_sim.texts import and_list

NUMBERS = (1, 2, 3)  # machine numbers
RATES = (1, 2, 3, 4)
WAITS = (1, 2, 3)
CHARGES = ("PROCESSED", "HELD")
SCOPES = ("QUEUE", "ALL")


def charge_summary(charge: str) -> str:
    return {"PROCESSED": "only for the run steps in which it processes the job",
            "HELD": "for every run step in which the job is on it, whether it processes the job or not"}[charge]


def scope_summary(scope: str) -> str:
    return {"QUEUE": "only for the run steps in which it is in a queue",
            "ALL": "for every run step in which no machine charges it"}[scope]


class CostsDef(FeatureDef):
    NAME = "costs"
    TITLE = "Costs"
    ADDED = "Jobs now have costs, for the ticks on machines and for waiting, which the report gives"

    def sample_params(self, spec, rnd):
        return {"rates": [rnd.choice(RATES) for _ in NUMBERS], "wait": rnd.choice(WAITS),
                "charge": rnd.choice(CHARGES), "scope": rnd.choice(SCOPES)}

    def param_changes(self, spec, p, rnd):
        k = rnd.choice(NUMBERS)
        rates = list(p["rates"])
        rates[k - 1] = rnd.choice([v for v in RATES if v != rates[k - 1]])
        wait = rnd.choice([v for v in WAITS if v != p["wait"]])
        scope = "ALL" if p["scope"] == "QUEUE" else "QUEUE"
        changes = [
            ParamChange("rates", rates, f"A machine of number {k} now charges {rates[k - 1]} per tick instead of "
                                        f"{p['rates'][k - 1]}"),
            ParamChange("wait", wait, f"The waiting cost of a job now grows by {wait} per tick instead of "
                                      f"{p['wait']}"),
            ParamChange("scope", scope, f"A job now pays the waiting cost {scope_summary(scope)}, instead of "
                                        f"{scope_summary(p['scope'])}"),
        ]
        if stop_causes(spec):
            charge = "HELD" if p["charge"] == "PROCESSED" else "PROCESSED"
            changes.append(ParamChange("charge", charge, f"A machine now charges a job {charge_summary(charge)}, "
                                                         f"instead of {charge_summary(p['charge'])}"))
        return changes

    def section(self, spec, p):
        r1, r2, r3 = p["rates"]
        w = p["wait"]
        rates = (f"Every machine charges by its number, at every station: a machine of number 1, such as A1, charges "
                 f"{r1} per tick, a machine of number 2 charges {r2}, and a machine of number 3 charges {r3}.")
        if p["charge"] == "PROCESSED":
            charge = ("In the run step of every tick, every machine that processes a job, so that the work time of the "
                      "job grows by 1 (see Ticks), charges that job: the machine cost of the job grows by the charge "
                      "of the machine.")
            stops = stops_text(spec)
            if stops:
                charge += f" {stops} In such a run step the machine does not charge the job."
        else:
            causes = stop_causes(spec)
            such = f", such as {and_list(causes, 'or')}" if causes else ""
            charge = ("In the run step of every tick, every machine that holds a job charges that job, whether it "
                      f"processes the job in that run step or not{such}: the machine cost of the job grows by the "
                      "charge of the machine.")
        if spec.has("speeds"):
            charge += (" A fast machine charges once per run step, however many ticks of the operation it processes "
                       "in it (see Speeds).")
        blocked = blocked_text(spec, "no machine charges a blocked job")
        if blocked:
            charge += f" {blocked}"
        if p["scope"] == "QUEUE":
            waiting = (f"In the run step of every tick, every job in a queue, so that its queue time grows (see "
                       f"Ticks), pays the waiting cost: its waiting cost grows by {w}. A job pays no waiting cost in "
                       f"any other state, so that its waiting cost is {w} times its queue time.")
        else:
            states = [f"`{s}`" for s, on in (("QUEUED", True), ("WAITING", True), ("HELD", spec.has("hold")),
                                               ("BLOCKED", spec.has("buffers")), ("DEFERRED", spec.has("cadence")),
                                               ("WAITLISTED", spec.has("conwip"))) if on]
            paused = spec.has("pause") and spec.param("pause", "mode") == "STOP"  # a paused job is not processed
            if p["charge"] == "PROCESSED" and (stop_causes(spec) or paused):
                states.append("`BUSY` on a machine that does not charge it in that run step")
            waiting = (f"In the run step of every tick, every job that has been created, has not terminated and that "
                       f"no machine charges in that run step pays the waiting cost: its waiting cost grows by {w}. "
                       f"This holds whatever the state of the job: {and_list(states, 'or')}.")
        rules = [rates, charge, waiting,
                 "The cost of a job is the sum of its machine cost and its waiting cost. Both start at 0 when the job "
                 "is created, and they grow only in run steps, so that a job pays nothing after it terminated."]
        others = []
        if spec.has("split"):
            others.append("A child of an S step is a new job: its costs start at 0, and it takes over nothing of the "
                          "costs of its job (see Splitting).")
        if spec.has("join"):
            others.append("A lot that merges keeps its costs, and the lot that goes on keeps its own costs, without "
                          "those of the merged lots (see Joining).")
        if spec.has("replace"):
            others.append("A replacement is a new job, whose costs start at 0 (see Replacement).")
        if spec.has("outsourcing"):
            others.append("A job whose operation is outsourced waits, and no machine charges it (see Outsourcing).")
        if others:
            rules.append(" ".join(others))
        return "\n\n".join(rules)

    def step_notes(self, spec, p):
        return {"RUN": ["In this step, the jobs pay their costs for tick t (see Costs)."]}

    def job_fields(self, spec, p):
        return ["cost is the cost of the job at the end (see Costs)"]

    def report_lines(self, spec, p):
        return ["`COSTS <total> <machine> <waiting>`, where machine is the sum of the machine costs of all the jobs, "
                "waiting is the sum of their waiting costs, and total is the sum of the two (see Costs)."]
