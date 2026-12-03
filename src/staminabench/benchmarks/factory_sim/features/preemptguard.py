"""Preemption guard (see engine/features/preemptguard.py)."""

from staminabench.benchmarks.factory_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.factory_sim.features.operators import unprocessed_run_steps
from staminabench.benchmarks.factory_sim.texts import and_list

GUARDS = (1, 2, 3)
MODES = ("LONG", "SHORT")  # guarded from the guard-th processed run step on, or until it


def run_steps(n: int) -> str:
    return "1 run step" if n == 1 else f"{n} run steps"


def guarded_text(mode: str, n: int) -> str:
    """When a job on a machine is guarded, as a phrase after `guarded`."""
    if mode == "LONG":
        return f"once it has been processed for {run_steps(n)}"
    return f"until it has been processed for {run_steps(n)}"


class PreemptguardDef(FeatureDef):
    NAME = "preemptguard"
    TITLE = "Preemption guard"
    ADDED = "A job on a machine can now be guarded from preemption"

    def available(self, spec):
        return super().available(spec) and spec.preempts()

    def sample_params(self, spec, rnd):
        return {"guard": rnd.choice(GUARDS), "mode": rnd.choice(MODES)}

    def param_changes(self, spec, p, rnd):
        g, mode = p["guard"], p["mode"]
        new = rnd.choice([v for v in GUARDS if v != g])
        other = "SHORT" if mode == "LONG" else "LONG"
        instead = "from then on" if mode == "LONG" else "until then"
        return [ParamChange("guard", new, f"A job on a machine is now guarded {guarded_text(mode, new)} since it "
                                          f"started, instead of {run_steps(g)}"),
                ParamChange("mode", other, f"A job on a machine is now guarded {guarded_text(other, g)} since it "
                                           f"started, instead of {instead}")]

    def section(self, spec, p):
        g = p["guard"]
        skipped = unprocessed_run_steps(spec)
        such = f", such as {and_list(skipped, 'or')}," if skipped else ""
        count = ("The run count of a job on a machine is the number of run steps since its last `START` event in which "
                 "it was processed, so that its work time grew: it is 0 at its `START` event, and it grows by 1 in "
                 "every run step in which the job is processed. A run step in which the job is on its machine but "
                 f"its work time does not grow{such} does not count. A job that leaves its machine and starts its "
                 "operation again has a new `START` event, so that its run count starts again from 0.")
        if p["mode"] == "LONG":
            guard = (f"A job on a machine whose run count is {g} or more is guarded: a job is guarded once it has "
                     f"been processed for {run_steps(g)} since its `START` event, until it leaves the machine.")
        else:
            guard = (f"A job on a machine whose run count is less than {g} is guarded: a job is guarded from its "
                     f"`START` event until it has been processed for {run_steps(g)} on the machine.")
        if spec.preempts():
            effect = ("A guarded job cannot be preempted (see Dispatching rule). The guard concerns only preemption in "
                      "the dispatch step: it never keeps a job on its machine when the job leaves it in any other way.")
        else:
            effect = "No rule of this specification preempts a job at present, so being guarded has no effect."
        return f"{count}\n\n{guard} {effect}"

    def order_rules(self, spec, p):
        if not spec.preempts():
            return []
        hot = ""
        if spec.has("hotlots") and spec.param("hotlots", "preempt"):
            hot = " This holds for the preemption by hot jobs too (see Hot lots)."
            if spec.rule_preempts():
                hot += (" A hot first job could preempt the jobs that are not hot and, by the dispatching rule, the hot "
                        "jobs: so when every job that is not hot on a machine of the station is guarded, it can still "
                        "preempt a hot job that is not guarded, by the dispatching rule.")
        return ["A guarded job (see Preemption guard) cannot be preempted: every rule that picks the job to preempt "
                "leaves out the guarded jobs on machines. When every job on a machine of the station that the first "
                f"job of the queue in rule order could preempt is guarded, no job is preempted there.{hot}"]
