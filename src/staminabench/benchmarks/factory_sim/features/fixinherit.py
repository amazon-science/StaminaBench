"""Fixture inheritance (see engine/features/fixinherit.py)."""

from staminabench.benchmarks.factory_sim.features.base import FeatureDef, ParamChange

REACHES = ("DIRECT", "CHAIN")
MODES = ("MOST", "LEVELS")


def reach_text(reach: str) -> str:
    if reach == "DIRECT":
        return "only from the jobs in the wait queues of the fixture types it holds"
    return "also through chains of holders"


def mode_text(mode: str) -> str:
    if mode == "MOST":
        return "the most urgent of its priority and the priorities of the jobs that wait for it"
    return "its priority raised by one level for each job that waits for it"


class FixinheritDef(FeatureDef):
    NAME = "fixinherit"
    TITLE = "Fixture inheritance"
    REQUIRES = ("fixtures",)
    ADDED = "A job that holds a fixture now inherits urgency from the jobs that wait for a fixture of its type"

    def sample_params(self, spec, rnd):
        return {"reach": rnd.choice(REACHES), "mode": rnd.choice(MODES)}

    def param_changes(self, spec, p, rnd):
        reach = "CHAIN" if p["reach"] == "DIRECT" else "DIRECT"
        mode = "LEVELS" if p["mode"] == "MOST" else "MOST"
        return [ParamChange("reach", reach, f"A job that holds a fixture now inherits urgency {reach_text(reach)}, "
                                            f"instead of {reach_text(p['reach'])}"),
                ParamChange("mode", mode, f"A job for which other jobs wait now gets {mode_text(mode)}, instead of "
                                          f"{mode_text(p['mode'])}")]

    def section(self, spec, p):
        if p["reach"] == "DIRECT":
            waiting = ("The jobs that wait for a job are the jobs in the wait queues of the fixture types of which it "
                       "holds a fixture (see Fixtures). A job in the wait queue of a type waits for every job that "
                       "holds a fixture of that type. Only these jobs count: a job that waits for one of them does "
                       "not wait for the job.")
        else:
            waiting = ("The jobs that wait for a job are the jobs in the wait queues of the fixture types of which it "
                       "holds a fixture (see Fixtures), and, in turn, the jobs that wait for each of these jobs, and "
                       "so on, along chains of holders of any length. A job in the wait queue of a type waits for "
                       "every job that holds a fixture of that type. For example, when kor holds a fixture of type 1, "
                       "lam is in the wait queue of type 1 and holds a fixture of type 2, and nim is in the wait queue "
                       "of type 2, then lam and nim wait for kor, and nim waits for lam. Every job counts once, even "
                       "when several chains reach it, and the job itself never counts, even when a chain leads back "
                       "to it.")
        if p["mode"] == "MOST":
            rule = ("By the inheritance rule of the effective priority (see Jobs), a job for which other jobs wait "
                    "gets the most urgent of its priority and the priorities of the jobs that wait for it. These are "
                    "the priorities of those jobs, not their effective priorities.")
        else:
            rule = ("By the inheritance rule of the effective priority (see Jobs), a job for which other jobs wait "
                    "gets its priority raised by k levels, where k is the number of jobs that wait for it. The "
                    "priorities of the jobs that wait do not matter.")
        base, got = (3, 7) if spec.urgent == "HIGH" else (7, 3)
        return (f"{waiting}\n\n{rule} A job for which no job waits keeps its priority by this rule.\n\n"
                "The effective priority follows the fixtures at every moment: whenever the simulator compares jobs "
                "by urgency or puts them in rule order, it uses the holders and the wait queues of the fixtures of "
                "that moment. When a returned fixture passes to a job of its wait queue (see Fixtures), the urgency "
                "of the jobs of that wait queue is the one they have after the return and before any of them takes "
                "the fixture. A job inherits in whatever state it is, as long as it holds a fixture of a type "
                "whose wait queue is not empty.\n\n"
                "Every job has an inherited count, 0 when it is created. At the end of the run step of every tick "
                "(see Ticks), the inherited count of every job that has been created and has not terminated grows by the number of levels that the job inherits at that "
                "moment: the number of levels by which the inheritance rule makes its effective priority more urgent "
                f"than its priority, 0 when no job waits for it. For example, a job of priority {base} that gets "
                f"priority {got} by the inheritance rule inherits 4 levels.")

    def step_notes(self, spec, p):
        return {"RUN": ["At the end of this step, the inherited count of every job grows (see Fixture "
                        "inheritance)."]}

    def priority_rule(self, spec, p):
        return f"Inheritance: a job for which other jobs wait gets {mode_text(p['mode'])} (see Fixture inheritance)."

    def job_fields(self, spec, p):
        return ["inherited is the inherited count of the job at the end (see Fixture inheritance)"]

    def shape_route(self, gen, p, route, focus):
        """In focus, a route without fixtures mostly takes a fixture of the outer type and, inside that hold, one of
        the inner type, or else takes one fixture alone, so that chains of holders form. The outer type is the one
        with more fixtures, type 1 when both have as many; it always comes first in a nested hold, so that nested
        holds do not deadlock."""
        if not focus or not gen.chance(0.9) or any(s[0] == "F" for s in route):
            return route
        counts = gen.spec.param("fixtures", "counts")
        outer = 2 if counts[1] > counts[0] else 1
        inner = 3 - outer
        if gen.chance(0.7):
            i = gen.gaps(route)[0]
            route = gen.insert(route, i, f"F{outer}")
            return hold(gen, route, i + 2, inner, then_return=outer)
        return hold(gen, route, 0, gen.rnd.choice((outer, inner, inner)))


def hold(gen, route, lo, k, then_return=None):
    """`route` with F<k> after an operation at index lo or later, and mostly R<k> later, then R<then_return> after
    that when given."""
    i = gen.rnd.choice([g for g in gen.gaps(route) if g >= lo][:2])
    route = gen.insert(route, i, f"F{k}")
    last = i + 2
    if gen.chance(0.85):
        j = gen.rnd.choice([g for g in gen.gaps(route) if g >= i + 2])
        route = gen.insert(route, j, f"R{k}")
        last = j + 2
    if then_return is not None and gen.chance(0.85):
        route = gen.insert(route, gen.rnd.choice([g for g in gen.gaps(route) if g >= last]), f"R{then_return}")
    return route
