"""CPU hotplug (see engine/features/hotplug.py)."""

from staminabench.benchmarks.kernel_sim.features.affinity import MAX_CPUS
from staminabench.benchmarks.kernel_sim.features.base import Event, FeatureDef, ParamChange

PLACES = ("HEAD", "TAIL")


def keep_text(keep: bool) -> str:
    return "keeps its time slice" if keep else "starts a new time slice when it is next dispatched"


class HotplugDef(FeatureDef):
    NAME = "hotplug"
    TITLE = "CPU hotplug"
    ADDED = "CPUs can now be taken offline and brought back online with the new commands CPUOFF and CPUON"

    def slice_keepers(self, spec, p):
        return ["a process whose CPU went offline while it ran on it (see CPU hotplug)"] if p["keep"] else []

    def sample_params(self, spec, rnd):
        return {"evicted": rnd.choice(PLACES), "keep": rnd.random() < 0.5}

    def param_changes(self, spec, p, rnd):
        place = "TAIL" if p["evicted"] == "HEAD" else "HEAD"
        changes = [ParamChange("evicted", place, f"A process whose CPU goes offline now enters the ready queue at its "
                                                 f"{place.lower()} instead of its {p['evicted'].lower()}")]
        if spec.sliced():
            changes.append(ParamChange("keep", not p["keep"], f"A process whose CPU goes offline now "
                                                              f"{keep_text(not p['keep'])}"))
        return changes

    def section(self, spec, p):
        keep = ""
        if spec.sliced():
            keep = (" It keeps its time slice: when it is next dispatched, it goes on with the time slice it had, with "
                    "the ticks it had already run in it." if p["keep"] else
                    " It starts a new time slice when it is next dispatched.")
        return "\n\n".join([
            "Every CPU of the machine is online or offline, and at tick 0 every CPU is online. An offline CPU runs "
            "no process, and in the dispatch step it does not count as idle, so that no process is dispatched on "
            "it.",
            "A CPUOFF command takes a CPU offline. When the machine has no CPU of that number, when the CPU is "
            "already offline, or when it is the only online CPU, the simulator writes `HOTPLUG_FAILED <cpu>`, and "
            "nothing else happens. Otherwise, the simulator writes `CPU_OFF <cpu>`, and the CPU is offline from then "
            "on. When a process is on the CPU, that process then leaves the CPU and enters the ready queue at its "
            f"{p['evicted'].lower()}, and the simulator writes no event for that.{keep} A process that is not on the "
            "CPU is not affected.",
            "A CPUON command brings a CPU back online. When the machine has no CPU of that number, or when the CPU "
            "is online, the simulator writes `HOTPLUG_FAILED <cpu>`, and nothing else happens. Otherwise, the "
            "simulator writes `CPU_ON <cpu>`, and the CPU is online from then on: a process can be dispatched on it "
            "in the dispatch step of the same tick.",
        ])

    def commands(self, spec, p):
        return ["`CPUOFF at=<tick> cpu=<cpu>` takes a CPU offline (see CPU hotplug).",
                "`CPUON at=<tick> cpu=<cpu>` brings a CPU back online (see CPU hotplug)."]

    def workload_notes(self, spec, p):
        return [f"The cpu of a CPUOFF or CPUON command is a CPU number from 0 to {MAX_CPUS - 1}, and the machine need "
                "not have that CPU."]

    def events(self, spec, p):
        return [Event("CPU_OFF", "CPU", "The CPU went offline."),
                Event("CPU_ON", "CPU", "The CPU came back online."),
                Event("HOTPLUG_FAILED", "CPU", "A CPUOFF or CPUON command could not change the CPU.")]

    def ready_entries(self, spec, p):
        return ["when its CPU goes offline"]

    def head_entries(self, spec, p):
        return ["a process whose CPU goes offline"] if p["evicted"] == "HEAD" else []

    def step_notes(self, spec, p):
        return {"DISPATCH": ["Offline CPUs do not count as idle in this step: no process is dispatched on them (see "
                             "CPU hotplug)."]}

    def report_lines(self, spec, p):
        return ["A line per CPU, in ascending order: `HOTPLUG <cpu> <state> <offline>`, where state is `ONLINE` or "
                "`OFFLINE`, the state of the CPU at the end, and offline is the number of ticks in whose run step the "
                "CPU was offline."]

    def extra_commands(self, gen, p, focus):
        n = gen.spec.cpus
        out = []
        for _ in range(gen.rnd.randint(1, 3) if focus else gen.rnd.randint(0, 1)):
            cpu = gen.rnd.randint(0, n - 1) if n == MAX_CPUS or gen.chance(0.9) else gen.rnd.randint(n, MAX_CPUS - 1)
            at = gen.rnd.randint(1, 20)
            out.append((at, f"CPUOFF at={at} cpu={cpu}"))
            if gen.chance(0.85):
                on = at + gen.rnd.randint(1, 10)
                out.append((on, f"CPUON at={on} cpu={cpu}"))
        return out
