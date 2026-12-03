"""Gridlock (see engine/features/gridlock.py)."""

from staminabench.benchmarks.factory_sim.features.base import Event, FeatureDef, ParamChange

VICTIMS = ("NEWEST", "LEAST")


def gridlock_jobs(spec, a: str, b: str) -> int:
    """About the fewest jobs that a gridlock of the stations a and b needs: blocked jobs on all their machines and full
    queues. With alternates, a job is blocked for a station only when the queue of the alternate of that station holds
    as many jobs as the queue of that station, so that the queue of the alternate must be full too."""
    letters = spec.station_names()
    machines = dict(zip(letters, spec.stations))
    caps = dict(zip(letters, spec.param("buffers", "caps")))
    queues = {a: caps[a], b: caps[b]}
    extra = 0
    if spec.has("alternates"):
        alt = dict(zip(letters, spec.param("alternates", "alt")))
        for station, other in ((a, b), (b, a)):  # the jobs on the machines of `other` are blocked for `station`
            if alt[station] == other:
                queues[other] = max(queues[other], caps[station])
            else:
                extra += caps[station]
    return machines[a] + machines[b] + queues[a] + queues[b] + extra


def victim_text(p) -> str:
    if p["victim"] == "NEWEST":
        return "the one that was created last"
    return ("the least urgent of them, by its effective priority at that moment (see Jobs), and among equally urgent "
            "ones the one that was created last")


def victim_summary(victim: str) -> str:
    return {"NEWEST": "the one created last", "LEAST": "the least urgent one"}[victim]


class GridlockDef(FeatureDef):
    NAME = "gridlock"
    TITLE = "Gridlock"
    REQUIRES = ("buffers",)
    CROWDS = True  # a gridlock needs the queues and machines of two stations full
    ADDED = ("A gridlock of blocked jobs that hold machines and wait for each other is now broken by scrapping one "
             "of them")

    def sample_params(self, spec, rnd):
        return {"victim": rnd.choice(VICTIMS)}

    def param_changes(self, spec, p, rnd):
        new = "LEAST" if p["victim"] == "NEWEST" else "NEWEST"
        return [ParamChange("victim", new, f"To break a gridlock, the simulator now scraps {victim_summary(new)} of "
                                           f"its blocked jobs, instead of {victim_summary(p['victim'])}")]

    def section(self, spec, p):
        return "\n\n".join([
            "Blocked jobs that hold machines (see Buffers) can wait for each other so that none of them is ever "
            "unblocked: a gridlock. Right before the dispatch step serves the first station, after the blocked jobs "
            "were unblocked, the simulator breaks the gridlocks, in these steps:",
            "1. It finds the stations in gridlock. It starts with the list of the stations all of whose machines are "
            "held by blocked jobs. Then, as long as the list holds a station one of whose machines is held by a job "
            "blocked for a station that is not in the list or that has room, it removes that station from the list. "
            "The stations left in the list are in gridlock; the order of the removals does not change them. For "
            "example, when neither station A nor station B has room, the only machine of A is held by a job blocked "
            "for B, and the only machine of B is held by a job blocked for A, both stations are in gridlock.\n"
            "2. When no station is in gridlock, the simulator stops. Otherwise it scraps one of the blocked jobs "
            f"that hold the machines of the stations in gridlock, {victim_text(p)}: it writes `GRIDLOCK <job>` and "
            "then `SCRAPPED <job>`, and the job terminates in the state `SCRAPPED` (see Termination), so that its "
            "machine is no longer held. Then the simulator starts again at step 1.",
        ])

    def events(self, spec, p):
        return [Event("GRIDLOCK", "job", "The blocked job is scrapped to break a gridlock."),
                Event("SCRAPPED", "job", "The job was scrapped.")]

    def states(self, spec, p):
        return [("SCRAPPED", "it was scrapped")]

    def step_notes(self, spec, p):
        return {"DISPATCH": ["Before it serves the first station, and after the blocked jobs are unblocked, the "
                             "gridlocks are broken (see Gridlock)."]}

    def shape_route(self, gen, p, route, focus):
        """In focus, most routes go back and forth between the two stations whose gridlock needs the fewest jobs, the
        same two in every route, so that blocked jobs wait for each other."""
        if not focus or not gen.chance(0.95):
            return route
        letters = gen.spec.station_names()
        pairs = [(a, b) for i, a in enumerate(letters) for b in letters[i + 1:]]
        pair = list(min(pairs, key=lambda ab: gridlock_jobs(gen.spec, *ab)))
        gen.rnd.shuffle(pair)
        while len(gen.op_positions(route)) < 8:
            route = route + [gen.operation()]
        shaped = []
        for token in route:
            shaped.append(pair[len(gen.op_positions(shaped)) % 2] + token[1:] if gen.is_operation(token) else token)
        return shaped
