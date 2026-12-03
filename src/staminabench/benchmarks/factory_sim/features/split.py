"""Splitting (see engine/features/split.py)."""

from staminabench.benchmarks.factory_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.factory_sim.texts import and_list

QUEUES = ("TAIL", "HEAD")
PRIOS = ("SAME", "LOWER")
FIRSTS = ("CHILDREN", "JOB")
SIZES = (2, 2, 3)


def prio_text(spec, p) -> str:
    if p["prio"] == "SAME":
        return "A child gets as its priority the priority of the job, not its effective priority."
    if spec.urgent == "HIGH":
        return ("A child gets as its priority the priority of the job, not its effective priority, made one level "
                "less urgent: the priority number of the job minus 1, or 1 when that number is 1.")
    return ("A child gets as its priority the priority of the job, not its effective priority, made one level less "
            "urgent: the priority number of the job plus 1, or 9 when that number is 9.")


def prio_summary(prio: str) -> str:
    if prio == "LOWER":
        return ("A child that an S step creates now gets a priority one level less urgent than the priority of its "
                "job, instead of the same priority")
    return ("A child that an S step creates now gets the priority of its job, instead of a priority one level less "
            "urgent")


def first_summary(first: str) -> str:
    if first == "JOB":
        return ("At an S step, the job now goes on first and its children after it, instead of the children first and "
                "the job after them")
    return ("At an S step, the children now go on first and the job after them, instead of the job first and its "
            "children after it")


def first_move_rules(spec) -> str:
    """The sentence on the rules of a move that apply to the first move of a new job, a child or a replacement, which
    takes no time, or ''."""
    rules = (["it can move to the alternate of that station instead (see Alternates)"] if spec.has("alternates")
             else [])
    instead = ((["be blocked (see Buffers)"] if spec.has("buffers") else [])
               + (["be outsourced (see Outsourcing)"] if spec.has("outsourcing") else []))
    if instead:
        rules.append(f"it can {and_list(instead, 'or')} instead of entering the queue")
    if not rules:
        return ""
    return (" Its move follows every rule of a move, as for any job that moves to the station of an operation: "
            f"{', and '.join(rules)}.")


def has_split(route) -> bool:
    return any(token[0] == "S" for token in route)


def split_routes(gen):
    """The names and release ticks of the jobs of the workload whose routes have an S step."""
    return [(tick, name) for tick, name, _, route in gen.releases if has_split(route)]


class SplitDef(FeatureDef):
    NAME = "split"
    TITLE = "Splitting"
    ADDED = "Jobs can now split into lots with the new step S"

    def sample_params(self, spec, rnd):
        return {"queue": rnd.choice(QUEUES), "prio": rnd.choice(PRIOS), "first": rnd.choice(FIRSTS)}

    def param_changes(self, spec, p, rnd):
        queue = "HEAD" if p["queue"] == "TAIL" else "TAIL"
        prio = "LOWER" if p["prio"] == "SAME" else "SAME"
        first = "JOB" if p["first"] == "CHILDREN" else "CHILDREN"
        return [ParamChange("queue", queue, f"A child that an S step creates now enters its first queue at its "
                                            f"{queue.lower()}, instead of its {p['queue'].lower()}"),
                ParamChange("prio", prio, prio_summary(prio)),
                ParamChange("first", first, first_summary(first))]

    def section(self, spec, p):
        carried = []
        if spec.has("setups"):
            carried.append("It belongs to the family of the job (see Setups).")
        if spec.has("fixtures"):
            carried.append("It holds no fixture, whatever fixtures the job holds; the job keeps its fixtures.")
        if spec.has("lotsize"):
            carried.append("Its quantity follows from that of the job (see Lot sizes).")
        if spec.has("eligibility"):
            carried.append("It is not restricted to the machines of a number (see Eligibility), whatever the "
                           "restriction of the job.")
        every = first_move_rules(spec)
        cases = ((["when it is unblocked"] if spec.has("buffers") else [])
                 + (["for a later operation after its first operation was outsourced (see Outsourcing)"]
                    if spec.has("outsourcing") else []))
        later = (f" A child that enters its first queue only later, such as {and_list(cases, 'or')}, also enters it "
                 "at its head (see Queues)." if p["queue"] == "HEAD" and cases else "")
        head = (" So when a step creates two children that enter the same queue at once, the second one ends up "
                "before the first one in that queue." if p["queue"] == "HEAD" else "")
        child_move = ("each child, in the order in which they were created, moves to the station of its first "
                      "operation (see Routes). As a child has not started an operation yet, its move takes no time, so "
                      f"that it enters the queue of the station that it moves to at once, at its {p['queue'].lower()}."
                      f"{head}{every}{later}")
        job_move = "the job goes on with its route: it moves to the station of the operation after the S step."
        if p["first"] == "CHILDREN":
            order = (f"Once all its children are created, the lots go on, one after another. First {child_move} "
                     f"Then {job_move}")
        else:
            order = (f"Once all its children are created, the lots go on, one after another. First {job_move} Then "
                     f"{child_move}")
        return "\n\n".join([
            "A step `S<n>` splits a job into n lots: the job itself and n − 1 new jobs, its children. When a job takes "
            "the step, it creates its children one after another, and for each one the simulator writes `SPLIT <job> "
            "<child>`. The name of a child is the name of the job followed by a dot and the number of children that "
            "the job has created so far, this one included: the children of `kor` are `kor.1`, `kor.2` and so on, "
            "counted over all the S steps of `kor`, and the first child of `kor.1` is `kor.1.1`.",
            prio_text(spec, p) + " Its route is the rest of the route of the job, from the operation after the S "
            "step to the end, so it can hold more S steps. " + " ".join(carried) + (" " if carried else "") +
            "A child is a new job, created at the S step: it comes after every earlier job in the order in which "
            "jobs were created, its work time and queue time start at 0, it has not started an operation yet, and "
            "nothing else of the job carries over to it unless a section says so.",
            order + " All of this happens at once, in the step of the tick in which the job took the S step.",
        ])

    def workload_notes(self, spec, p):
        return ["In the step `S<n>`, n is 2 or 3. The jobs that S steps create have names with dots (see Splitting); "
                "no RELEASE command has such a name, but a command that names a job can name such a job."]

    def events(self, spec, p):
        return [Event("SPLIT", "job, child", "The job created the child at an S step.")]

    def steps(self, spec, p):
        return ["`S<n>`: split, n is 2 or 3. The job creates n − 1 children, which take the rest of its route, and "
                "then the job and its children go on (see Splitting)."]

    def head_entries(self, spec, p):
        if p["queue"] != "HEAD":
            return []
        return ["a child of an S step that enters a queue for the first time (see Splitting)"]

    def shape_route(self, gen, p, route, focus):
        for _ in range(2 if focus and gen.chance(0.4) else 1):
            if gen.chance(0.85 if focus else 0.3):
                route = gen.insert(route, gen.rnd.choice(gen.gaps(route)), f"S{gen.rnd.choice(SIZES)}")
        return route

    def extra_commands(self, gen, p, focus):
        """With cancel on, a CANCEL command now and then names a child or the job of a split."""
        if not gen.spec.has("cancel"):
            return []
        commands = []
        for tick, name in split_routes(gen):
            if gen.chance(0.35 if focus else 0.1):
                target = name if gen.chance(0.3) else f"{name}.{gen.rnd.randint(1, 2)}"
                at = tick + gen.rnd.randint(2, 14)
                commands.append((at, f"CANCEL at={at} name={target}"))
        return commands
