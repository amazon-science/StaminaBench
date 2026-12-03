"""Cadence (see engine/features/cadence.py)."""

from staminabench.benchmarks.factory_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.factory_sim.texts import ticks_text

PERIODS = (2, 3, 4, 5)
PICKS = ("FIFO", "PRIORITY")
POINTS = ("START", "COMMANDS")  # the deferred jobs go on before the completion step, or after the commands


def pick_text(p) -> str:
    if p["pick"] == "FIFO":
        return "the first job of the release queue"
    return ("the most urgent job of the release queue, by its effective priority at that moment (see Jobs), and among "
            "equally urgent ones the first of them in the release queue")


def pick_summary(pick: str) -> str:
    return {"FIFO": "in creation order", "PRIORITY": "the most urgent first"}[pick]


def point_text(p) -> str:
    if p["point"] == "START":
        return "at the start of the tick, before the completion step (see Ticks)"
    return "in the commands step, right after every command with `at=t` has taken effect (see Ticks)"


def point_summary(point: str) -> str:
    return {"START": "at the start of the tick, before the completion step",
            "COMMANDS": "after the commands of the tick"}[point]


class CadenceDef(FeatureDef):
    NAME = "cadence"
    TITLE = "Cadence"
    ADDED = ("A job that a RELEASE command creates at a tick that is not a multiple of the new release period now "
             "waits in a release queue until the next multiple")

    def sample_params(self, spec, rnd):
        return {"period": rnd.choice(PERIODS), "pick": rnd.choice(PICKS), "point": rnd.choice(POINTS)}

    def param_changes(self, spec, p, rnd):
        period = rnd.choice([v for v in PERIODS if v != p["period"]])
        pick = "PRIORITY" if p["pick"] == "FIFO" else "FIFO"
        point = "COMMANDS" if p["point"] == "START" else "START"
        return [
            ParamChange("period", period, f"The release period is now {ticks_text(period)} instead of "
                                          f"{ticks_text(p['period'])}"),
            ParamChange("pick", pick, f"The deferred jobs now leave the release queue {pick_summary(pick)}, instead "
                                      f"of {pick_summary(p['pick'])}"),
            ParamChange("point", point, f"The release queue now empties {point_summary(point)}, instead of "
                                        f"{point_summary(p['point'])}"),
        ]

    def section(self, spec, p):
        n = p["period"]
        waitlist = (", unless the WIP limit waitlists it (see WIP limit)" if spec.has("conwip") else "")
        admitted = (" A job that the WIP limit admits later moves at once, whatever the tick (see WIP limit)."
                    if spec.has("conwip") else "")
        cancel = (" A CANCEL command cancels a deferred job at once (see Cancelling)." if spec.has("cancel") else "")
        return "\n\n".join([
            f"The release period is {ticks_text(n)}. A job that a RELEASE command creates at a tick t that is a "
            f"multiple of {n}, such as 0, moves to the station of its first operation at once (see Routes). When t is "
            f"not a multiple of {n}, the job is deferred instead: right after its `RELEASE` event, the simulator "
            f"writes `DEFER <job> <tick>`, where tick is ⌈t / {n}⌉ × {n}, the first multiple of {n} after t, and the "
            "job enters the state `DEFERRED`, at the tail of the release queue. The release queue holds the jobs in "
            "the state `DEFERRED`, in the order in which they entered it. It is not the queue of a station: the "
            "queue time of a deferred job does not grow. Only jobs that RELEASE commands create are ever deferred, "
            f"and only right after their `RELEASE` event.{admitted}",
            f"At every tick t that is a multiple of {n}, {point_text(p)}, the jobs of the release queue go on, one at "
            f"a time, until the release queue is empty. The job that goes on next is {pick_text(p)}. It leaves the "
            "release queue, the simulator writes `LAUNCH <job>`, and the job moves to the station of its first "
            f"operation (see Routes){waitlist}. Then the next job goes on. A deferred job that terminates leaves the "
            f"release queue (see Termination) and never goes on.{cancel}",
        ])

    def events(self, spec, p):
        return [Event("DEFER", "job, tick", "The new job was deferred until the tick."),
                Event("LAUNCH", "job", "The deferred job left the release queue.")]

    def states(self, spec, p):
        return [("DEFERRED", "it is in the release queue (see Cadence)")]

    def step_notes(self, spec, p):
        n = p["period"]
        defer = (f"A job that a RELEASE command creates when t is not a multiple of {n} is deferred instead of moving "
                 "to a station (see Cadence).")
        if p["point"] == "START":
            return {"START": [f"Before the first step, when t is a multiple of {n}, the jobs of the release queue go "
                              "on (see Cadence)."],
                    "COMMANDS": [defer]}
        return {"COMMANDS": [defer, f"When t is a multiple of {n}, the jobs of the release queue go on right after "
                                    "the commands (see Cadence)."]}

    def termination(self, spec, p):
        return ["When the job is in the release queue, it leaves it (see Cadence)."]
