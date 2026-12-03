"""Inspection (see engine/features/inspection.py)."""

from staminabench.benchmarks.factory_sim.features.base import Event, FeatureDef, ParamChange

COUNTERS = ("FACTORY", "STATION")
REWORKS = ("HEAD", "TAIL")
EVERY = (2, 3, 4)
ORDINALS = {2: "second", 3: "third", 4: "fourth"}


def times_text(n: int) -> str:
    return {1: "once", 2: "twice"}[n]


def counter_text(counter: str) -> str:
    return "for the whole factory" if counter == "FACTORY" else "per station"


class InspectionDef(FeatureDef):
    NAME = "inspection"
    TITLE = "Inspection"
    ADDED = ("Jobs are now inspected with the new step Q, and a job that fails its inspection goes back to the "
             "operation before it, or is scrapped")

    def sample_params(self, spec, rnd):
        return {"every": rnd.choice(EVERY), "retries": rnd.choice((1, 2)), "counter": rnd.choice(COUNTERS),
                "rework": rnd.choice(REWORKS)}

    def param_changes(self, spec, p, rnd):
        counter = "STATION" if p["counter"] == "FACTORY" else "FACTORY"
        rework = "TAIL" if p["rework"] == "HEAD" else "HEAD"
        every = rnd.choice([k for k in EVERY if k != p["every"]])
        retries = 3 - p["retries"]
        return [
            ParamChange("counter", counter, f"Inspections are now counted {counter_text(counter)}, instead of "
                                            f"{counter_text(p['counter'])}"),
            ParamChange("rework", rework, f"A job that failed an inspection now enters the queue at its "
                                          f"{rework.lower()}, instead of its {p['rework'].lower()}"),
            ParamChange("every", every, f"Every {ORDINALS[every]} inspection now fails, instead of every "
                                        f"{ORDINALS[p['every']]} one"),
            ParamChange("retries", retries, f"A job is now scrapped when it fails more than {times_text(retries)}, "
                                            f"instead of more than {times_text(p['retries'])}"),
        ]

    def section(self, spec, p):
        k, r = p["every"], p["retries"]
        order = "in the order in which they happen, which is the order of their `PASS` and `FAIL` events"
        if p["counter"] == "FACTORY":
            count = (f"The factory counts the inspections of all jobs together: they are numbered 1, 2, 3 and so on, "
                     f"{order}. An inspection fails when its number is a multiple of {k}, so that every "
                     f"{ORDINALS[k]} inspection of the factory fails, and it passes otherwise.")
        else:
            count = ("Each station counts its own inspections. An inspection belongs to the station of the "
                     "operation that comes right before the Q step in the route of the job, and the inspections of "
                     f"each station are numbered 1, 2, 3 and so on, {order}. An inspection fails when its number is "
                     f"a multiple of {k}, so that every {ORDINALS[k]} inspection of each station fails, and it passes "
                     "otherwise.")
        alternate, again = self.alternate_texts(spec)
        head = (" A job that goes back to the operation goes to the head of the first queue that it enters after its "
                "`FAIL` event (see Queues), also when its move back to the operation is outsourced (see Outsourcing): "
                "it then enters no queue for that operation, and it goes to the head of the first queue that it "
                "enters later, for a later operation." if p["rework"] == "HEAD" and spec.has("outsourcing") else "")
        return "\n\n".join([
            "A job that takes a Q step is inspected at once. " + alternate + count,
            "When the inspection passes, the simulator writes `PASS <job>`, and the job goes on with its route. When "
            "it fails, the simulator writes `FAIL <job>`. A job that has now failed more than "
            f"{times_text(r)}, counting every `FAIL` of the job, is scrapped: the simulator writes `SCRAPPED <job>`, "
            "and the job terminates in the state `SCRAPPED`. Otherwise the job goes back to the operation that comes "
            "right before the Q step in its route: it takes that operation step again, so that it moves to the "
            "station of the operation, which is the station of the operation it started last, with all the ticks of the "
            "operation left (see Routes)." + again + " When it ends that operation again, its next step is the same "
            "Q step, which is a new inspection." + head,
        ])

    def alternate_texts(self, spec):
        """The sentences on an operation at an alternate station (see Alternates): the station of the operation
        before Q, and the move of a job that goes back to it."""
        if not spec.has("alternates"):
            return "", ""
        alternate = ("The operation that comes right before the Q step in the route of the job is an operation at "
                     "the station that the job moved to for it the last time, which is an alternate when that move "
                     "went to an alternate (see Alternates). ")
        again = (" When the job moved to an alternate for that operation, it moves back to that alternate, not to the "
                 "station that the step of the operation names. This move is a move to the station of an operation "
                 "like every other: the simulator first compares the queue of the station that the job moves back to "
                 "with the queue of the alternate of that station, and the job can move to that alternate instead "
                 "(see Alternates).")
        if spec.param("alternates", "extra"):
            again += (" All the ticks of the operation are as many as its step gives, also at an alternate: the "
                      "operation has 1 more tick only when this move takes the job to an alternate, and not because "
                      "of an earlier move to an alternate.")
        return alternate, again

    def steps(self, spec, p):
        return ["`Q`: an inspection. The job is inspected, and it passes or fails (see Inspection)."]

    def workload_notes(self, spec, p):
        return ["The step `Q` has no number."]

    def events(self, spec, p):
        return [Event("PASS", "job", "The job passed an inspection."),
                Event("FAIL", "job", "The job failed an inspection."),
                Event("SCRAPPED", "job", "The job was scrapped.")]

    def states(self, spec, p):
        return [("SCRAPPED", "it was scrapped")]

    def head_entries(self, spec, p):
        if p["rework"] != "HEAD":
            return []
        return ["a job that enters a queue for the first time after it failed an inspection (see Inspection)"]

    def job_fields(self, spec, p):
        return ["fails is the number of `FAIL` events of the job"]

    def shape_route(self, gen, p, route, focus):
        for _ in range(2 if focus else 1):
            if gen.chance(0.8 if focus else 0.4):
                route = gen.insert(route, gen.rnd.choice(gen.gaps(route)), "Q")
        return route
