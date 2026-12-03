"""Job ranking (see engine/features/ranking.py)."""

from staminabench.benchmarks.factory_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.factory_sim.features.histogram import stop_causes
from staminabench.benchmarks.factory_sim.texts import and_list

KS = (3, 4, 5)
MEASURES = ("FLOW", "QUEUE", "IDLE")
TIES = ("CREATION", "NAME")

MEASURE_SUMMARIES = {"FLOW": "their flow times", "QUEUE": "their queue times",
                     "IDLE": "their idle times, the ticks in which they were neither processed nor in a queue"}
TIE_SUMMARIES = {"CREATION": "in the order in which they were created", "NAME": "in alphabetical order of their names"}


def created_notes(spec):
    """The sentences on the creation tick of the jobs that features create or keep from moving at once."""
    notes = []
    if spec.has("split"):
        notes.append("A child of an S step is created at the tick of its `SPLIT` event (see Splitting).")
    if spec.has("replace"):
        notes.append("A replacement is created at the tick of its `REPLACE` event (see Replacement).")
    if spec.has("cadence"):
        notes.append("A deferred job is created at the tick of its `RELEASE` event, not at that of its `LAUNCH` "
                     "event (see Cadence).")
    if spec.has("conwip"):
        notes.append("A waitlisted job is created at the tick of its `RELEASE` event, not at that of its `ADMIT` "
                     "event (see WIP limit).")
    return notes


def idle_examples(spec):
    """Examples of the ticks that the idle time counts, for the features that are on."""
    examples = ["the ticks in which it waited"]
    if stop_causes(spec):
        examples.append("those in which it was on a machine that did not process it")
    for name, state in (("hold", "HELD"), ("buffers", "BLOCKED"), ("cadence", "DEFERRED"),
                        ("conwip", "WAITLISTED")):
        if spec.has(name):
            examples.append(f"those in which it was in the state `{state}`")
    return and_list(examples, "or")


class RankingDef(FeatureDef):
    NAME = "ranking"
    TITLE = "Job ranking"
    ADDED = "The report now ranks the jobs that finished their routes, with a line for each of the first jobs"
    CROWDS = True

    def sample_params(self, spec, rnd):
        return {"k": rnd.choice(KS), "measure": rnd.choice(MEASURES), "ties": rnd.choice(TIES)}

    def param_changes(self, spec, p, rnd):
        k = rnd.choice([v for v in KS if v != p["k"]])
        ties = "NAME" if p["ties"] == "CREATION" else "CREATION"
        return [ParamChange("k", k, f"The job ranking now has a `RANK` line for each of its first {k} jobs instead "
                                    f"of its first {p['k']}")] + [
            ParamChange("measure", measure, f"The job ranking now ranks the jobs by {MEASURE_SUMMARIES[measure]}, "
                                            f"instead of by {MEASURE_SUMMARIES[p['measure']]}")
            for measure in MEASURES if measure != p["measure"]] + [
            ParamChange("ties", ties, f"Jobs with the same value in the job ranking now come {TIE_SUMMARIES[ties]}, "
                                      f"instead of {TIE_SUMMARIES[p['ties']]}")]

    def section(self, spec, p):
        k = p["k"]
        jobs = ("The job ranking orders the jobs that are in the state `DONE` at the end, the jobs that finished "
                "their routes. A job in any other state at the end, terminated or not, is not ranked.")
        if p["measure"] == "FLOW":
            value = " ".join(["The value of a job is its flow time: its finish tick (see Termination) minus the tick "
                              "at which it was created."] + created_notes(spec))
        elif p["measure"] == "QUEUE":
            value = ("The value of a job is its queue time, the number of ticks in which it waited in queues, which "
                     "its JOB line gives (see Report).")
        else:
            value = " ".join([
                "The value of a job is its idle time, f − c − w − q, where f is its finish tick (see Termination), c "
                "is the tick at which it was created, and w and q are its work time and its queue time, which its "
                "JOB line gives (see Report). So the idle time is the number of ticks from c to f − 1 in which no "
                f"machine processed the job and it was in no queue, such as {idle_examples(spec)}."]
                + created_notes(spec))
        if p["ties"] == "CREATION":
            ties = "Jobs with the same value come in the order in which they were created, the earliest first."
        else:
            dot = (" In the name of a child of an S step (see Splitting), the dot `.` comes before every digit and "
                   "every letter, and the digits come before every letter, in the order 0 to 9, so that `kor` comes "
                   "before `kor.1`, which comes before `kora`, and `kor.10` comes before `kor.2`."
                   if spec.has("split") else "")
            ties = ("Jobs with the same value come in alphabetical order of their names: two names are compared "
                    "character by character from their first characters on, by the codes of the characters in "
                    "ASCII, and a name that is the beginning of a longer name comes before it. For example, `kab` "
                    f"comes before `kor`, and `kor` before `kora`.{dot}")
        order = f"The ranking puts the jobs with the largest value first. {ties}"
        lines = (f"The report has a line `RANK <n> <job> <value>` for each of the first {k} jobs of the ranking, in "
                 f"the order of the ranking, where n is the place of the job in the ranking, from 1 to {k}, and value "
                 f"is its value. When fewer than {k} jobs are in the state `DONE` at the end, each of them has a "
                 "line, and when no job is, the report has no `RANK` line.")
        return "\n\n".join([" ".join([jobs, value]), order, lines])

    def report_lines(self, spec, p):
        return [f"A line for each of the first {p['k']} jobs of the job ranking, in its order: `RANK <n> <job> "
                "<value>` (see Job ranking)."]
