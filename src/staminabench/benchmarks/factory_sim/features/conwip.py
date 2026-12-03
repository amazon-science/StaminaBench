"""WIP limit (see engine/features/conwip.py)."""

from staminabench.benchmarks.factory_sim.features.base import Event, FeatureDef, ParamChange

LIMITS = (2, 3, 4)
MIN_LIMIT, MAX_LIMIT = 2, 5
PICKS = ("FIFO", "PRIORITY")
FREES = ("END", "LAST")  # a job leaves the factory when it terminates, or when it starts its last operation


def pick_text(p) -> str:
    if p["pick"] == "FIFO":
        return "the first job of the waitlist"
    return ("the most urgent job of the waitlist, by its effective priority at that moment (see Jobs), and among "
            "equally urgent ones the first of them in the waitlist")


def pick_summary(pick: str) -> str:
    return {"FIFO": "the first job of the waitlist", "PRIORITY": "the most urgent job of the waitlist"}[pick]


def free_summary(free: str) -> str:
    return {"END": "when it terminates", "LAST": "when it starts its last operation"}[free]


def start_events_text(spec) -> str:
    """The events of a start that come before a job leaves the factory at that start, after its `START` event."""
    events = [(event, need, section) for event, need, section, on in (
        ("`SETUP`", "a setup", "Setups", spec.has("setups")),
        ("`WARMUP`", "a warmup", "Warmup", spec.has("warmup"))) if on]
    if not events:
        return ""
    names = " and ".join(e for e, _, _ in events)
    word = "events" if len(events) > 1 else "event"
    needs = " or ".join(n for _, n, _ in events)
    sections = " and ".join(s for _, _, s in events)
    return f", and after the {names} {word} of that start when the machine needs {needs} (see {sections})"


class ConwipDef(FeatureDef):
    NAME = "conwip"
    TITLE = "WIP limit"
    ADDED = ("The number of jobs in the factory is now limited, and a new job beyond the limit waits in a waitlist "
             "until another job leaves the factory")

    def sample_params(self, spec, rnd):
        return {"limit": rnd.choice(LIMITS), "pick": rnd.choice(PICKS), "free": rnd.choice(FREES)}

    def param_changes(self, spec, p, rnd):
        limit = rnd.choice([v for v in (p["limit"] - 1, p["limit"] + 1) if MIN_LIMIT <= v <= MAX_LIMIT])
        pick = "PRIORITY" if p["pick"] == "FIFO" else "FIFO"
        free = "LAST" if p["free"] == "END" else "END"
        return [
            ParamChange("limit", limit, f"The WIP limit is now {limit} jobs instead of {p['limit']}"),
            ParamChange("pick", pick, f"When a job leaves the factory, {pick_summary(pick)} is now admitted, instead "
                                      f"of {pick_summary(p['pick'])}"),
            ParamChange("free", free, f"A job now leaves the factory {free_summary(free)}, instead of "
                                      f"{free_summary(p['free'])}"),
        ]

    def section(self, spec, p):
        n = p["limit"]
        clean_up = "in its clean-up (see Termination)"
        if p["free"] == "END":
            leaves = f"It leaves the factory when it terminates, {clean_up}."
        else:
            leaves = ("It leaves the factory when it starts its last operation, the operation at the end of its "
                      f"route: right after its `START` event{start_events_text(spec)}. A job that terminates before it started its last "
                      f"operation leaves the factory when it terminates, {clean_up}. A job leaves the factory at most "
                      "once: a job that is preempted and starts its last operation again does not leave it again.")
        reach = ("right after its `RELEASE` event when it is not deferred, or right after its `LAUNCH` event when it "
                 "was deferred (see Cadence)" if spec.has("cadence") else "right after its `RELEASE` event")
        dispatch = ("\n\nJobs can also be admitted in the dispatch step. A job admitted there that enters the queue of "
                    "its first station can start in the same dispatch step when that station is the station being "
                    "served or one that comes after it in the order of the station letters; a station that was "
                    "served before is not served again in that step.")
        cancel = (" A CANCEL command cancels a waitlisted job at once (see Cancelling)." if spec.has("cancel")
                  else "")
        return (
            f"The WIP limit is {n}: at most {n} jobs are in the factory at once. Only jobs that RELEASE commands "
            "create count. Such a job enters the factory when it passes the WIP limit (see below), and it never "
            f"enters it again. {leaves} The jobs in the factory are those that entered it and have not left it.\n\n"
            f"A job that a RELEASE command creates reaches the WIP limit {reach}, before it moves to the station of "
            f"its first operation. When fewer than {n} jobs are in the factory and the waitlist is empty, the job "
            "enters the factory and moves to the station of its first operation (see Routes). Otherwise it is "
            "waitlisted: the simulator writes `WAITLIST <job>`, and the job enters the state `WAITLISTED`, at the "
            "tail of the waitlist. The waitlist holds the jobs in the state `WAITLISTED`, in the order in which they "
            "entered it. The waitlist is not the queue of a station: the queue time of a waitlisted job does not "
            "grow. A waitlisted job that terminates leaves the waitlist (see Termination) and never enters the "
            f"factory.{cancel}\n\n"
            "Whenever a job leaves the factory, the waitlisted jobs are admitted at once, in that step, one at a "
            f"time, while fewer than {n} jobs are in the factory and the waitlist is not empty. The job admitted next "
            f"is {pick_text(p)}. It leaves the waitlist and enters the factory, the simulator writes `ADMIT <job>`, "
            "and the job moves to the station of its first operation (see Routes). Then the next job is admitted, "
            f"if the limit allows it.{dispatch}")

    def events(self, spec, p):
        return [Event("WAITLIST", "job", "The new job was waitlisted by the WIP limit."),
                Event("ADMIT", "job", "The waitlisted job entered the factory.")]

    def states(self, spec, p):
        return [("WAITLISTED", "it is on the waitlist of the WIP limit (see WIP limit)")]

    def step_notes(self, spec, p):
        notes = {"COMMANDS": ["Before a job that a RELEASE command creates moves to the station of its first "
                              "operation, the WIP limit can waitlist it (see WIP limit)."]}
        if p["free"] == "LAST":
            notes["DISPATCH"] = ["A job that starts its last operation can leave the factory, and waitlisted jobs "
                                 "are then admitted (see WIP limit)."]
        return notes

    def termination(self, spec, p):
        return ["When the job is in the waitlist, it leaves the waitlist. When it is in the factory, it leaves the "
                "factory, and the waitlisted jobs are admitted (see WIP limit)."]
