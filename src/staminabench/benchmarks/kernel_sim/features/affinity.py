"""CPU affinity (see engine/features/affinity.py)."""

from staminabench.benchmarks.kernel_sim.features.base import Event, FeatureDef, ParamChange

MAX_CPUS = 4  # CPU lists and hotplug commands name CPUs from 0 to 3, the CPUs of the largest machine (changes.MAX_CPUS)

FALLBACKS = ("ANY", "WAIT")
CHILDREN = ("SAME", "ALL")
RUNNING = ("MOVE", "STAY")


def fallback_text(p) -> str:
    return "on every CPU" if p["fallback"] == "ANY" else "on no CPU"


def child_text(p) -> str:
    return "the CPU list of its parent" if p["child"] == "SAME" else "no CPU list"


def running_text(p) -> str:
    return "leaves its CPU at once" if p["running"] == "MOVE" else "stays on its CPU"


def cpu_list(gen) -> str:
    """A CPU list for a workload of `gen`: mostly CPUs the machine has, sometimes with others."""
    n = gen.spec.cpus
    cpus = set(gen.rnd.sample(range(n), gen.rnd.randint(1, max(1, n - 1))))
    if n < MAX_CPUS and gen.chance(0.15):
        cpus.add(gen.rnd.randint(n, MAX_CPUS - 1))
    if n < MAX_CPUS and gen.chance(0.025):  # with the fallback WAIT, such a process may never run
        cpus = {gen.rnd.randint(n, MAX_CPUS - 1)}
    return "+".join(str(c) for c in sorted(cpus))


class AffinityDef(FeatureDef):
    NAME = "affinity"
    TITLE = "CPU affinity"
    ADDED = ("Processes can now be restricted to some CPUs, with the new SPAWN key `cpus` and the new command "
             "PIN")
    RESTRICTS_CPUS = True

    def sample_params(self, spec, rnd):
        return {"fallback": rnd.choice(FALLBACKS), "child": rnd.choice(CHILDREN), "running": rnd.choice(RUNNING)}

    def param_changes(self, spec, p, rnd):
        fallback = "WAIT" if p["fallback"] == "ANY" else "ANY"
        running = "STAY" if p["running"] == "MOVE" else "MOVE"
        changes = [
            ParamChange("fallback", fallback, f"A process whose CPU list has no available CPU can now run "
                                              f"{fallback_text({'fallback': fallback})} instead of {fallback_text(p)}"),
            ParamChange("running", running, f"A running process that a PIN command keeps off its CPU now "
                                            f"{running_text({'running': running})} instead of "
                                            f"{'leaving it at once' if p['running'] == 'MOVE' else 'staying on it'}"),
        ]
        if spec.has("fork"):
            child = "ALL" if p["child"] == "SAME" else "SAME"
            changes.append(ParamChange("child", child, f"A new child process now gets {child_text({'child': child})} "
                                                       f"instead of {child_text(p)}"))
        return changes

    def section(self, spec, p):
        hotplug = spec.has("hotplug")
        available = ("A CPU of a list is available when the machine has it and it is online (see CPU hotplug)."
                     if hotplug else "A CPU of a list is available when the machine has it.")
        if p["fallback"] == "ANY":
            fallback = "When no CPU of its list is available, the process can run on every CPU."
        else:
            fallback = ("When no CPU of its list is available, the process can run on no CPU: it stays in the ready "
                        "queue and is not dispatched while this lasts.")
        preempts = " or preempts another one" if spec.preempts() else ""
        stay = (f"These rules matter only when a process is dispatched{preempts}: a process that is on "
                "a CPU never leaves it because of them, also when the available CPUs change"
                + (", except at a PIN command (see below)." if p["running"] == "MOVE" else "."))
        parts = [
            "A process can have a CPU list, the list of the CPUs on which it may run. The key `cpus` of its SPAWN "
            "command gives a process its list; a process created without that key has no list. A PIN command gives "
            f"a process a new list. A list holds CPU numbers from 0 to {MAX_CPUS - 1}, and the machine need not have "
            f"all of them. {available}",
            f"A process without a list can run on every CPU. A process with a list can run on the available CPUs of "
            f"its list, and on no other CPU. {fallback} {stay}",
        ]
        if spec.has("fork"):
            parts.append("A child that an F instruction creates gets the list that the process that created it has "
                         "at that moment, or no list when that process has none." if p["child"] == "SAME" else
                         "A child that an F instruction creates has no list, whatever the list of the process that "
                         "created it.")
        pin = ("A PIN command gives the process of its name the list of the command. When no process of that name "
               "has been created, or the process has terminated, the simulator writes `PIN_FAILED <name>`, and "
               "nothing else happens. Otherwise, the process gets the new list in place of its old list, if any, "
               "and the simulator writes no event for that.")
        if p["running"] == "MOVE":
            slice_ = " It starts a new time slice when it is next dispatched." if spec.sliced() else ""
            pin += (" When the process is `RUNNING` on a CPU on which it cannot run with its new list, the simulator "
                    "then writes `MIGRATE <process>`, and the process leaves its CPU and enters the ready queue."
                    f"{slice_} In every other state, the process stays where it is.")
        else:
            pin += (" The process stays where it is, in every state: a `RUNNING` process stays on its CPU, also when "
                    "it cannot run there with its new list.")
        pin += (" The new list holds from the command on, so that it already counts in the dispatch step of the same "
                "tick.")
        parts.append(pin)
        return "\n\n".join(parts)

    def spawn_keys(self, spec, p):
        return [("cpus=<list>", "The key `cpus` gives the CPU list of the process (see CPU affinity).")]

    def commands(self, spec, p):
        return ["`PIN at=<tick> name=<name> cpus=<list>` gives a process a new CPU list (see CPU affinity)."]

    def workload_notes(self, spec, p):
        return [f"The value of the key `cpus` of SPAWN and PIN commands is a CPU list: CPU numbers from 0 to "
                f"{MAX_CPUS - 1} in ascending order, without repeats, separated by `+`, such as `0+2`. The name of a "
                "PIN command can be any name, also one that no process has yet."]

    def events(self, spec, p):
        rows = [Event("PIN_FAILED", "name", "A PIN command named no process that can get a CPU list.")]
        if p["running"] == "MOVE":
            rows.append(Event("MIGRATE", "process", "A PIN command moved the process off its CPU."))
        return rows

    def ready_entries(self, spec, p):
        return ["when a PIN command moves it off its CPU"] if p["running"] == "MOVE" else []

    def order_rules(self, spec, p):
        if not spec.preempts():
            return []
        return ["A ready process can preempt only a running process that is on a CPU on which the ready process can "
                "run (see CPU affinity). The rules of preemption leave the other running processes out. When the "
                "first process in policy order can run on none of the CPUs that hold a `RUNNING` process, no process is "
                "preempted, also when another ready process could preempt one."]

    def spawn_fields(self, gen, p, name, focus):
        return [f"cpus={cpu_list(gen)}"] if gen.chance(0.6 if focus else 0.3) else []

    def extra_commands(self, gen, p, focus):
        out = []
        for _ in range(gen.rnd.randint(1, 3) if focus else gen.rnd.randint(0, 1)):
            tick, name, _, _ = gen.rnd.choice(gen.spawns)
            if gen.chance(0.15):
                name = name + ".1"
            at = max(0, tick + gen.rnd.randint(-1, 12))
            out.append((at, f"PIN at={at} name={name} cpus={cpu_list(gen)}"))
        return out
