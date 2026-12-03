"""Fixtures (see engine/features/fixtures.py)."""

from staminabench.benchmarks.factory_sim.engine.features.fixtures import TYPES
from staminabench.benchmarks.factory_sim.features.base import Event, FeatureDef, ParamChange

HANDOFFS = ("FIFO", "PRIORITY")


def next_taker_text(p) -> str:
    if p["handoff"] == "FIFO":
        return "the first job of its wait queue, whatever the urgency of the jobs in it"
    return "the most urgent job of its wait queue, and among equally urgent ones the first of them in the wait queue"


def count_text(n: int) -> str:
    return "one fixture" if n == 1 else f"{n} fixtures"


class FixturesDef(FeatureDef):
    NAME = "fixtures"
    TITLE = "Fixtures"
    ADDED = "The factory now has fixtures of two types, which jobs take and return with the new steps F and R"

    def sample_params(self, spec, rnd):
        return {"counts": [rnd.choice((1, 1, 2)) for _ in TYPES], "handoff": rnd.choice(HANDOFFS)}

    def param_changes(self, spec, p, rnd):
        new = "PRIORITY" if p["handoff"] == "FIFO" else "FIFO"
        changes = [ParamChange("handoff", new, f"A returned fixture now passes to "
                                               f"{next_taker_text({'handoff': new})}, instead of {next_taker_text(p)}")]
        k = rnd.choice(TYPES)
        old = p["counts"][k - 1]
        counts = list(p["counts"])
        counts[k - 1] = 2 if old == 1 else 1
        changes.append(ParamChange("counts", counts, f"The factory now has {count_text(counts[k - 1])} of type {k} "
                                                     f"instead of {count_text(old)}"))
        return changes

    def section(self, spec, p):
        c1, c2 = p["counts"]
        return (f"The factory has fixtures of two types, 1 and 2: {count_text(c1)} of type 1 and {count_text(c2)} of "
                "type 2. A fixture is free or held by a job. Each type has a wait queue of jobs, in queue order. A job "
                "that joins the wait queue of a type goes to its tail, unless a section says otherwise, and the first "
                "job of a wait queue is the one at its head. A job can hold fixtures of both types at once, but never "
                "two fixtures of one type.\n\n"
                f"When a job returns a fixture of a type whose wait queue is not empty, {next_taker_text(p)}, takes "
                "it at once: that job leaves the wait queue and holds the fixture, the simulator writes `TAKE <job> "
                "<type>` for it, and its wait ends, so that it wakes (see Jobs)."
                + (" The urgency of a job is that of its effective priority at that moment (see Jobs)."
                   if p["handoff"] == "PRIORITY" else "") +
                " When the wait queue of the type is empty, the returned fixture becomes free.")

    def workload_notes(self, spec, p):
        return ["In the steps `F<k>` and `R<k>`, k is a fixture type, 1 or 2. A job never reaches `F<k>` while it "
                "holds a fixture of type k."]

    def events(self, spec, p):
        return [Event("TAKE", "job, type", "The job took a fixture of the type."),
                Event("RETURN", "job, type", "The job returned a fixture of the type.")]

    def wait_reasons(self, spec, p):
        return [("FIXTURE", "an F step")]

    def steps(self, spec, p):
        return [
            "`F<k>`: take a fixture of type k. When a fixture of type k is free, the job takes it: the simulator "
            "writes `TAKE <job> <k>`, and the job goes on with its route. Otherwise the job waits: the simulator "
            "writes `WAIT <job> FIXTURE`, and the job joins the tail of the wait queue of type k. Its wait ends when "
            "it takes a fixture of type k (see Fixtures).",
            "`R<k>`: return the fixture of type k. When the job holds one, the simulator writes `RETURN <job> <k>`, "
            "the fixture is returned (see Fixtures), and the job goes on with its route. When the job holds no "
            "fixture of type k, the step does nothing.",
        ]

    def termination(self, spec, p):
        return ["The job leaves the wait queue of a fixture type, if it is in one. Then it returns each fixture that "
                "it holds, in ascending order of type: for each one, the simulator writes `RETURN <job> <type>`, and "
                "the fixture passes to a waiting job or becomes free (see Fixtures)."]

    def report_lines(self, spec, p):
        return ["A line per fixture type, in ascending order: `FIXTURE <type> <free> <waiting>`, where free is the "
                "number of free fixtures of the type at the end and waiting is the number of jobs in its wait queue "
                "at the end."]

    def shape_route(self, gen, p, route, focus):
        for _ in range(2 if focus else 1):
            if not gen.chance(0.85 if focus else 0.45):
                continue
            held = {int(s[1:]) for s in route if s.startswith("F")}
            free = [k for k in TYPES if k not in held]
            if not free:
                break
            k = gen.rnd.choice(free)
            i = gen.rnd.choice(gen.gaps(route))
            route = gen.insert(route, i, f"F{k}")
            if gen.chance(0.9):
                later = [j for j in gen.gaps(route) if j >= i + 2]
                if later:
                    route = gen.insert(route, gen.rnd.choice(later), f"R{k}")
        return route
