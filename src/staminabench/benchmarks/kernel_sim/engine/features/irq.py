"""Interrupts: the command IRQ queues an interrupt of some ticks at a CPU, which serves its queue one tick per run
step while it is online. A process on a CPU that serves an interrupt does not run in that tick."""

from ..feature import Feature


class Irq(Feature):
    NAME = "irq"
    COMMANDS = ("IRQ",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.queue = [[] for _ in range(sim.ncpus)]  # cpu -> ticks left of its interrupts, the served one first
        self.served = [0] * sim.ncpus
        self.lost = [0] * sim.ncpus

    def online(self, cpu):
        hotplug = self.sim.feature("hotplug")
        return hotplug is None or hotplug.online(cpu)

    def serves(self, cpu):
        """Whether `cpu` serves an interrupt in the run step of this tick (asked before the end of that step)."""
        return bool(self.queue[cpu]) and self.online(cpu)

    def asleep(self, cpu):
        """Whether `cpu` is asleep by the rules of idle; a CPU that came online in this tick is awake."""
        idle = self.sim.feature("idle")
        hotplug = self.sim.feature("hotplug")
        return (idle is not None and idle.asleep[cpu] and self.online(cpu)
                and not (hotplug is not None and hotplug.came_online(cpu)))

    def command(self, name, fields):
        cpu = int(fields["cpu"])
        if cpu >= self.sim.ncpus or len(self.queue[cpu]) >= self.params["depth"]:
            if cpu < self.sim.ncpus:
                self.lost[cpu] += 1
            self.sim.emit("IRQ_LOST", cpu)
            return
        ticks = int(fields["ticks"])
        self.queue[cpu].append(ticks)
        self.sim.emit("IRQ", cpu, ticks)
        if self.asleep(cpu):
            self.sim.feature("idle").wake_cpu(cpu)

    def cpu_usable(self, cpu):
        return not (self.params["avoid"] and self.queue[cpu])

    def skips_tick(self, proc, cpu):
        return self.serves(cpu)

    def on_step(self, step):
        if step != "RUN":
            return
        for cpu in range(self.sim.ncpus):
            if not self.serves(cpu):
                continue
            self.served[cpu] += 1
            self.queue[cpu][0] -= 1
            if self.queue[cpu][0] == 0:
                self.queue[cpu].pop(0)

    def report(self):
        return [f"INTR {cpu} {self.served[cpu]} {self.lost[cpu]}" for cpu in range(self.sim.ncpus)]
