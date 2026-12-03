"""Snapshots (see engine/features/snapshot.py)."""

from staminabench.benchmarks.factory_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.factory_sim.texts import and_list

ORDERS = ("RULE", "QUEUE")
IDLES = ("WRITE", "SKIP")  # a machine with no job on it gets a line with `-`, or no line


def moment_text(spec) -> str:
    """When a command of the commands step sees the factory, for the order of the wakeups and commands steps."""
    wakeups = ("after the wakeups step of the tick" if spec.wake_first else
               "before the wakeups step of the tick, so that the waits that end at that tick have not ended yet")
    text = f"after the commands before it in file order, {wakeups}, and before the dispatch step of the tick"
    if spec.has("cadence") and spec.param("cadence", "point") == "COMMANDS":
        text += (". At a tick at which the jobs of the release queue go on, they go on only after every command of "
                 "the tick (see Cadence), so that they are still deferred at that moment")
    return text


class SnapshotDef(FeatureDef):
    NAME = "snapshot"
    TITLE = "Snapshots"
    ADDED = "The new command SNAPSHOT writes the queue and the machines of every station"
    CROWDS = True

    def sample_params(self, spec, rnd):
        return {"order": rnd.choice(ORDERS), "idle": rnd.choice(IDLES)}

    def param_changes(self, spec, p, rnd):
        order = ParamChange("order", "QUEUE", "A snapshot now lists the jobs of a queue in queue order, instead of "
                                              "rule order") if p["order"] == "RULE" else (
            ParamChange("order", "RULE", "A snapshot now lists the jobs of a queue in rule order, instead of queue "
                                         "order"))
        idle = ParamChange("idle", "SKIP", "A snapshot now writes no line for a machine that has no job on it, "
                                           "instead of a line with `-`") if p["idle"] == "WRITE" else (
            ParamChange("idle", "WRITE", "A snapshot now writes a line with `-` for a machine that has no job on it, "
                                         "instead of no line"))
        return [order, idle]

    def section(self, spec, p):
        when = ("A SNAPSHOT command writes a snapshot of the queues and the machines of the stations, and changes "
                "nothing. It takes effect in the commands step, at its place in file order (see Ticks), and it shows "
                f"the factory as it is at that moment: {moment_text(spec)}.")
        when += (" Like every command, a SNAPSHOT command keeps the simulation going until it has taken effect "
                 "(see Ticks).")
        machines = ("for each machine of the station in machine order" if p["idle"] == "WRITE" else
                    "for each machine of the station in machine order that has a job on it")
        lines = (f"For each station, in the order of the station letters, the simulator writes `SNAP_QUEUE <station> "
                 f"<jobs>` and then, {machines}, `SNAP_MACHINE <machine> <job>`. In these lines, a job is written as "
                 "its name, a colon and its ticks left of its operation (see Routes), such as `kor:3`, with the ticks "
                 "left of that moment: the run step of the tick has not happened yet. In `SNAP_QUEUE`, jobs is the "
                 "list of the jobs of the queue of the station, separated by commas without spaces, such as "
                 "`kor:3,bab:12`, or `-` when the queue is empty. In `SNAP_MACHINE`, job is the job on the machine"
                 + (", or `-` when no job is on it." if p["idle"] == "WRITE" else
                    "; a machine that has no job on it gets no line."))
        if p["order"] == "RULE":
            order = ("The jobs of a queue are listed in rule order: the order that the Dispatching rule section "
                     "gives to the queue at that moment, with the effective priorities and the ticks left of that "
                     "moment. The rule order does not depend on whether a job can start: a job that cannot start "
                     "keeps its place in it.")
            if spec.has("hold") and spec.param("hold", "queued") == "STAY":
                order += (" The held jobs of the queue (see Hold), which the rule order leaves out, come after all "
                          "the other jobs of the queue, in queue order among themselves.")
        else:
            order = ("The jobs of a queue are listed in queue order (see Queues), whatever the dispatching rule.")
        stays = spec.has("breakdowns") and spec.param("breakdowns", "mode") == "STAY"
        on = [s for s, name in (("set up for it (see Setups)", "setups"), ("down (see Breakdowns)", "breakdowns"),
                                ("in a break (see Shifts)", "shifts"), ("warming up (see Warmup)", "warmup"))
              if spec.has(name) and (name != "breakdowns" or stays)]
        notes = []
        if on:
            notes.append("A job is on its machine from its `START` event until it leaves the machine, also while the "
                         f"machine is {and_list(on, 'or')}.")
        if spec.has("maintenance"):
            notes.append("A machine in maintenance has no job on it (see Maintenance).")
        if spec.has("buffers"):
            notes.append("A blocked job is in no queue and on no machine (see Buffers): a machine that a blocked job "
                         "holds has no job on it, and the snapshot does not show the blocked job.")
        if spec.has("hold"):
            notes.append("A job in the state `HELD` is in no queue and on no machine (see Hold), and the snapshot "
                         "does not show it.")
        return "\n\n".join([when, lines, order] + ([" ".join(notes)] if notes else []))

    def commands(self, spec, p):
        return ["`SNAPSHOT at=<tick>` writes a snapshot of the stations (see Snapshots)."]

    def events(self, spec, p):
        return [Event("SNAP_QUEUE", "station, jobs", "A snapshot of the queue of the station (see Snapshots)."),
                Event("SNAP_MACHINE", "machine, job", "A snapshot of the machine (see Snapshots).")]

    def extra_commands(self, gen, p, focus):
        last = max(tick for tick, _, _, _ in gen.releases)
        n = gen.rnd.randint(2, 4) if focus else (1 if gen.chance(0.4) else 0)
        ticks = [gen.rnd.randint(0, last + 12) for _ in range(n)]
        return [(t, f"SNAPSHOT at={t}") for t in ticks]
