"""Idle CPUs: a CPU that stays idle goes to sleep; the dispatch step prefers awake CPUs, and a process dispatched
on a sleeping CPU waits for the CPU to wake up before it runs."""

from ..feature import Feature


class Idle(Feature):
    NAME = "idle"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.asleep = [False] * sim.ncpus
        self.idle_for = [0] * sim.ncpus  # idle ticks in a row of an awake CPU
        self.asleep_ticks = [0] * sim.ncpus
        self.wakeups = [0] * sim.ncpus
        self.left = {}  # proc -> wake ticks left

    def online(self, cpu):
        hotplug = self.sim.feature("hotplug")
        return hotplug is None or hotplug.online(cpu)

    def reset(self, cpu):
        self.asleep[cpu] = False
        self.idle_for[cpu] = 0

    def can_run(self, proc, cpu):
        """A process goes to a sleeping CPU only when it can run on no awake idle CPU."""
        if not self.asleep[cpu]:
            return True
        return not any(not self.asleep[c] and self.sim.can_run(proc, c) for c in self.sim.usable_cpus())

    def wake_cpu(self, cpu):
        """The sleeping `cpu` wakes up, for a process dispatched on it or, with irq, for an interrupt."""
        self.reset(cpu)
        self.wakeups[cpu] += 1
        self.sim.emit("CPU_WAKE", cpu)

    def interrupted(self, cpu):
        """With irq: whether `cpu` serves an interrupt in this run step, which counts like holding a process."""
        irq = self.sim.feature("irq")
        return irq is not None and irq.serves(cpu)

    def on_dispatch(self, proc, cpu):
        self.left[proc] = 0
        if self.asleep[cpu]:
            self.wake_cpu(cpu)
            self.left[proc] = self.params["wake"]

    def on_leave_cpu(self, proc, how):
        self.left[proc] = 0

    def skips_tick(self, proc, cpu):
        return self.left.get(proc, 0) > 0

    def on_step(self, step):
        if step == "COMMANDS":
            hotplug = self.sim.feature("hotplug")
            for cpu in range(self.sim.ncpus):
                if not self.online(cpu) or (hotplug is not None and hotplug.came_online(cpu)):
                    self.reset(cpu)
        elif step == "RUN":
            self.run_step()

    def run_step(self):
        for cpu in range(self.sim.ncpus):
            if not self.online(cpu):
                continue
            proc = self.sim.running[cpu]
            if proc is not None:
                self.idle_for[cpu] = 0
                if self.left.get(proc, 0) > 0:
                    self.left[proc] -= 1
            elif self.interrupted(cpu):
                self.idle_for[cpu] = 0
            elif self.asleep[cpu]:
                self.asleep_ticks[cpu] += 1
            else:
                self.idle_for[cpu] += 1
                if self.idle_for[cpu] >= self.params["after"]:
                    self.asleep[cpu] = True
                    self.sim.emit("CPU_SLEEP", cpu)

    def report(self):
        return [f"IDLE {cpu} {self.asleep_ticks[cpu]} {self.wakeups[cpu]}" for cpu in range(self.sim.ncpus)]
