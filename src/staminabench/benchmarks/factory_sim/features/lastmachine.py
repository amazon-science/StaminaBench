"""Last machine (see engine/features/lastmachine.py)."""

from staminabench.benchmarks.factory_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.factory_sim.features.eligibility import preemption_restriction


def last_text(spec) -> str:
    text = ("The last machine of a job at a station is the machine of that station on which the job last started an "
            "operation: the machine of its last `START` event at that station. A job that has not started an "
            "operation at a station yet has no last machine there.")
    if spec.preempts():
        text += " A preempted job keeps the machine it was preempted from as its last machine at its station."
    return text


class LastmachineDef(FeatureDef):
    NAME = "lastmachine"
    TITLE = "Last machine"
    ADDED = "A job that comes back to a station now goes back to the machine it last used there"
    RESTRICTS_MACHINES = True

    def sample_params(self, spec, rnd):
        return {"wait": rnd.random() < 0.5}

    def param_changes(self, spec, p, rnd):
        return [ParamChange("wait", not p["wait"],
                            "A job whose last machine at a station holds another job now can start on another "
                            "machine of the station, instead of waiting for its last machine" if p["wait"] else
                            "A job whose last machine at a station holds another job now waits for it, instead of "
                            "starting on another machine of the station")]

    def section(self, spec, p):
        if p["wait"]:
            rule = ("A job that has a last machine at the station of its operation can start its operation only on "
                    "that machine: while that machine holds another job, the job stays in the queue, also when other "
                    "machines of the station are idle, and jobs after it in rule order can start before it (see "
                    "Ticks).")
        else:
            rule = "A job that has a last machine at the station of its operation starts on that machine when it is idle"
            if spec.has("setupaware"):
                blank = (", or none of them matches it but some of them have no family"
                         if spec.param("setupaware", "blank") == "NEXT" else "")
                rule += (" and the preference of Setup-aware dispatch chooses no machine for it (see Ticks). That "
                         "preference comes first: when some of the idle machines of the station that the job can "
                         f"start on match it{blank}, the job starts on one of those by the rules of the Ticks "
                         "section, also when its last machine is idle.")
            else:
                rule += " (see Ticks)."
            rule += (" This rule does not keep the job off the other machines of the station: while its last machine "
                     "holds another job, the job can start on another one.")
        return "\n\n".join([last_text(spec), rule])

    def machine_rules(self, spec, p):
        """After the machine rules of the features before it in registry order, which take precedence."""
        from staminabench.benchmarks.factory_sim.features import active  # the registry imports this module
        feats = active(spec)
        earlier = any(d.machine_rules(spec, q) for d, q in feats[:[d.NAME for d, _ in feats].index(self.NAME)])
        rule = ("job that has a last machine at the station (see Last machine) starts on that machine when it is one "
                "of the idle machines of the station that the job can start on.")
        return [f"Otherwise, a {rule}" if earlier else f"A {rule}"]

    def order_rules(self, spec, p):
        return [] if spec.has("eligibility") else preemption_restriction(spec)

    def shape_route(self, gen, p, route, focus):
        """An operation at a station that the route already visits, after the operation there or later."""
        if not gen.chance(0.8 if focus else 0.3):
            return route
        ops = gen.op_positions(route)
        i = gen.rnd.choice(ops)
        j = gen.rnd.choice([k for k in ops if k >= i])
        return route[:j + 1] + [gen.operation(route[i][0])] + route[j + 1:]
