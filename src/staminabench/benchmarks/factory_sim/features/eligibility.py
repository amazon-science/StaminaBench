"""Eligibility (see engine/features/eligibility.py)."""

from staminabench.benchmarks.factory_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.factory_sim.texts import and_list

MISSING = ("ANY", "LAST")
NUMBERS = (1, 2, 3)


def missing_text(missing: str) -> str:
    if missing == "ANY":
        return "can start on every machine of the station"
    return "can start only on the last machine of the station, the one with the highest number"


def preemption_restriction(spec) -> list:
    """The Dispatching rule sentence on preemption by a job that cannot start on every machine: eligibility writes it
    when it is on, else lastmachine when its jobs wait for their last machine, so that it appears once."""
    titles = [title for title, on in (
        ("Eligibility", spec.has("eligibility")),
        ("Last machine", spec.has("lastmachine") and spec.param("lastmachine", "wait"))) if on]
    if not spec.preempts() or not titles:
        return []
    return [f"A queued job can preempt only a job on a machine that it can start on (see {and_list(titles)}): the "
            "rules of preemption leave the jobs on the other machines of the station out. When the first job of the "
            "queue in rule order can start on none of the machines of its station that hold a job, no job is "
            "preempted there, also when another job of the queue could preempt one."]


class EligibilityDef(FeatureDef):
    NAME = "eligibility"
    TITLE = "Eligibility"
    ADDED = "A job can now be restricted to the machines of one number, with the new key `only` of RELEASE commands"
    RESTRICTS_MACHINES = True

    def sample_params(self, spec, rnd):
        return {"missing": rnd.choice(MISSING)}

    def param_changes(self, spec, p, rnd):
        if p["missing"] == "ANY":
            return [ParamChange("missing", "LAST", "At a station without a machine of its number, a restricted job "
                                                   "now can start only on the last machine of the station, instead "
                                                   "of on every machine")]
        return [ParamChange("missing", "ANY", "At a station without a machine of its number, a restricted job now "
                                              "can start on every machine of the station, instead of only on the "
                                              "last one")]

    def section(self, spec, p):
        created = ((["a child of an S step (see Splitting)"] if spec.has("split") else [])
                   + (["a replacement (see Replacement)"] if spec.has("replace") else []))
        others = (f" Only the job that a RELEASE command creates is restricted: {and_list(created, 'and')} "
                  f"{'are' if len(created) > 1 else 'is'} not restricted, whatever the restriction of the job that "
                  f"{'they come' if len(created) > 1 else 'it comes'} from." if created else "")
        return (
            "A RELEASE command with the key `only=<k>` restricts the job that it creates to the machines of number k: "
            "at every station, the job can start its operation only on the machine of that station whose name is the "
            "letter of the station followed by k. This section does not restrict a job whose RELEASE command has no "
            f"key `only`.{others} At a station that has fewer than k machines, so that it has no machine of number k, "
            f"the restricted job {missing_text(p['missing'])}. The restriction holds whenever the job starts an "
            "operation" + (" or preempts a job" if spec.preempts() else "")
            + " (see Ticks); it never makes a job leave a machine.")

    def release_keys(self, spec, p):
        return [("only=<number>", "The value of `only` is a machine number, 1, 2 or 3, which the factory need not "
                                  "have at every station (see Eligibility).")]

    def order_rules(self, spec, p):
        return preemption_restriction(spec)

    def release_fields(self, gen, p, name, focus):
        if gen.chance(0.7 if focus else 0.3):
            return [f"only={gen.rnd.choice(NUMBERS)}"]
        return []
