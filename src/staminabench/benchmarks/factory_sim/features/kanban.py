"""Kanban (see engine/features/kanban.py)."""

from staminabench.benchmarks.factory_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.factory_sim.texts import and_list

CARDS = (1, 2, 3)
COUNTS = ("QUEUE", "ALL")  # the kanban limit counts the jobs in the queue, or in the queue and on the machines


def jobs_text(n: int) -> str:
    return "no job" if n == 1 else f"fewer than {n} jobs"


def count_summary(count: str) -> str:
    if count == "QUEUE":
        return ("The kanban limit now counts only the jobs in the queue of the station of the next operation, not "
                "those on its machines")
    return "The kanban limit now also counts the jobs on the machines of the station of the next operation"


class KanbanDef(FeatureDef):
    NAME = "kanban"
    TITLE = "Kanban"
    ADDED = ("A job can now start an operation only when the station of its next operation can take it, by the new "
             "kanban limit")
    RESTRICTS_MACHINES = True  # a job that the kanban limit stops can start on no machine

    def sample_params(self, spec, rnd):
        return {"cards": rnd.choice(CARDS), "count": rnd.choice(COUNTS)}

    def param_changes(self, spec, p, rnd):
        cards = rnd.choice([v for v in CARDS if v != p["cards"]])
        count = "ALL" if p["count"] == "QUEUE" else "QUEUE"
        return [ParamChange("cards", cards, f"The kanban limit is now {cards} instead of {p['cards']}"),
                ParamChange("count", count, count_summary(count))]

    def section(self, spec, p):
        n = p["cards"]
        if p["count"] == "QUEUE":
            room = f"when the queue of that station holds {jobs_text(n)}"
        else:
            room = f"when the queue and the machines of that station together hold {jobs_text(n)}"
        from staminabench.benchmarks.factory_sim.describe import moves_take_time  # describe imports the features
        moving = (" A job that moves to that station and has not entered the queue of that station yet is not counted."
                  if moves_take_time(spec) else "")
        preempt = (" When the first job of the queue in rule order is kept from starting by this rule, it preempts "
                   "no job, and no other job of the queue preempts instead. When the first job preempts, the rule is "
                   "checked before the preemption, while the job it preempts is still on its machine."
                   if spec.preempts() else "")
        takes_none = [text for text, on in (
            ("down (see Breakdowns)", spec.has("breakdowns")),
            ("in maintenance (see Maintenance)", spec.has("maintenance")),
            ("idle after a recall at that tick (see Recall)", spec.has("recall")),
            ("held by a blocked job (see Buffers)", spec.has("buffers")),
            ("kept from counting as idle by the power limit (see Energy)", spec.has("energy"))) if on]
        alternate = (" The station of the next operation is the station that the route gives for it, also when the "
                     "job may move to the alternate of that station later (see Alternates)." if spec.has("alternates")
                     else "")
        empty = (" Only whether a machine holds a job counts, not whether it could take one: a machine that holds no "
                 f"job lets the job start also when it is {and_list(takes_none, 'or')}." if takes_none else "")
        return "\n\n".join([
            f"The kanban limit is {n}. A job can start its operation only when the station of its next operation can "
            f"take it: when one of the machines of that station holds no job, or {room}.{empty} The next operation "
            "of a job is the first operation that comes after its operation in its route, whatever steps come between "
            f"them.{alternate} "
            "A job whose operation is the last step of its route has no next operation, and this rule never keeps "
            "it from starting. When the next operation is at the station of the job's operation, the job itself, "
            "which is in the queue of that station, is not counted.",
            "The rule is checked each time the dispatch step considers a job, with the machines and queues as they "
            "are at that moment: a job that started earlier in the step has left its queue and holds its machine."
            f"{moving} A job that this rule keeps from starting can start on no machine, and the dispatch step goes "
            f"on with the next job in rule order (see Ticks).{preempt}",
        ])

    def step_notes(self, spec, p):
        return {"DISPATCH": ["The kanban limit can keep a job from starting on any machine (see Kanban)."]}
