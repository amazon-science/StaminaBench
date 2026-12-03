"""Swap (see engine/features/swap.py)."""

from staminabench.benchmarks.factory_sim.features.base import Event, FeatureDef, ParamChange


def held_stays(spec) -> bool:
    """Whether a held job can stay in its queue (see Hold)."""
    return spec.has("hold") and spec.param("hold", "queued") == "STAY"


class SwapDef(FeatureDef):
    NAME = "swap"
    TITLE = "Swap"
    ADDED = "Workload files can now make two jobs of a queue trade places with the new command SWAP"
    CROWDS = True  # swaps need two jobs in one queue

    def sample_params(self, spec, rnd):
        return {"prio": rnd.random() < 0.5}

    def param_changes(self, spec, p, rnd):
        if p["prio"]:
            return [ParamChange("prio", False, "Two jobs that a SWAP command swaps now keep their priorities, instead "
                                               "of trading them too")]
        return [ParamChange("prio", True, "Two jobs that a SWAP command swaps now also trade their priorities")]

    def section(self, spec, p):
        if p["prio"]:
            prio = (" Then the two jobs also trade their priorities: a gets the priority that b had, and b the "
                    "priority that a had. These are the priorities from which the effective priorities start (see "
                    "Jobs), not the effective priorities. The new priorities count at once, for every rule that reads "
                    "the priority or the urgency of the jobs from then on.")
        else:
            prio = " The two jobs keep their priorities."
        held = (" A held job that stays in its queue (see Hold) is in the state `QUEUED`, so that it can be swapped as "
                "any other job of the queue: it takes the place of the other job, it stays held, and the rule order "
                "still leaves it out." if held_stays(spec) else "")
        return "\n\n".join([
            "A SWAP command makes two jobs of a queue trade places. Its keys `a` and `b` name the two jobs, a and b. "
            "It takes effect in the commands step, at its place in file order (see Ticks), with the jobs as they are "
            "at that moment.",
            "When a and b are the names of two different jobs that have been created, and both jobs are in the state "
            "`QUEUED` in the queue of the same station, the swap succeeds: a takes the place of b in the queue order "
            "of that queue, b takes the place of a, and every other job of the queue keeps its place." + prio
            + " The simulator writes `SWAPPED <a> <b>`, with the two names in the order of the command. Neither job "
            "leaves its queue or enters a queue: the simulator writes no `QUEUE`, and every rule that reads when a "
            "job entered its queue, by its last `QUEUE` event, reads the same as before the swap. Nothing else of "
            "the two jobs changes, such as their ticks left or their queue times." + held,
            "In every other case, the swap fails: the simulator writes `SWAP_FAILED <a> <b>`, with the two names as "
            "the command gives them, and nothing else happens. So a swap fails when a or b is not the name of a job "
            "that has been created, when a and b are the same name, when either job is in a state other than "
            "`QUEUED`, such as `BUSY`, `WAITING` or a state in which it has terminated, and when the two jobs are in "
            "the queues of two different stations.",
        ])

    def commands(self, spec, p):
        return ["`SWAP at=<tick> a=<job> b=<job>` makes two jobs of a queue trade places (see Swap)."]

    def workload_notes(self, spec, p):
        return ["The names `a` and `b` of a SWAP command can be names that no RELEASE command has, and they can be "
                "the same name."]

    def events(self, spec, p):
        what = "their places in their queue and their priorities" if p["prio"] else "their places in their queue"
        return [Event("SWAPPED", "job a, job b", f"The two jobs traded {what}."),
                Event("SWAP_FAILED", "job a, job b", "A SWAP command could not swap the two jobs.")]

    def job_fields(self, spec, p):
        return ["swaps is the number of `SWAPPED` events that name the job"]

    def extra_commands(self, gen, p, focus):
        """SWAP commands, most of them at a tick at which the two jobs are in one queue in a run of the RELEASE
        commands alone, so that many swaps succeed; the others for two random jobs, a few with a name of no job or a
        name twice."""
        commands = []
        together = queued_together(gen)
        for _ in range(gen.rnd.randint(2, 5) if focus else (1 if gen.chance(0.5) else 0)):
            if together and gen.chance(0.8):
                at, a, b = gen.rnd.choice(together)
            else:
                (at, a, _, _), (_, b, _, _) = gen.rnd.choice(gen.releases), gen.rnd.choice(gen.releases)
                at += gen.rnd.randint(0, 12)
            if gen.chance(0.5):
                a, b = b, a
            if gen.chance(0.08):
                a = gen.new_name()
            elif gen.chance(0.05):
                b = a
            commands.append((at, f"SWAP at={at} a={a} b={b}"))
        return commands


def queued_together(gen) -> list:
    """(tick, a, b) for the pairs of jobs that are both in the queue of one station at the commands step of a tick, in
    a run of the RELEASE commands of the workload alone (without their optional keys): each job is taken as queued
    from its QUEUE event until its next event. Other commands change the run, so this is only a good guess."""
    from staminabench.benchmarks.factory_sim.engine import run_workload  # the engine imports the registries
    lines = [f"RELEASE at={t} name={n} prio={prio} route={','.join(route)}" for t, n, prio, route in gen.releases]
    stays = []  # (station, job, tick of its QUEUE event, tick of its next event)
    entered = {}  # job -> (station, tick) of its QUEUE event while it is taken as queued
    for line in run_workload(gen.spec.to_dict(), lines):
        tick, event, *fields = line.split()
        if not tick.isdigit() or not fields:
            continue  # the report
        job = fields[0]
        if job in entered:
            station, since = entered.pop(job)
            stays.append((station, job, since, int(tick)))
        if event == "QUEUE":
            entered[job] = (fields[1], int(tick))
    together = []
    for k, (station, a, since_a, until_a) in enumerate(stays):
        for station_b, b, since_b, until_b in stays[k + 1:]:
            ticks = range(max(since_a, since_b) + 1, min(until_a, until_b))
            if station_b == station and a != b and ticks:
                together.append((gen.rnd.choice(ticks), a, b))
    return together
