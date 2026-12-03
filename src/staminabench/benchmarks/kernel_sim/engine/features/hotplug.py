"""CPU hotplug: the commands CPUOFF and CPUON take CPUs offline and bring them back online."""

from ..feature import Feature


class Hotplug(Feature):
    NAME = "hotplug"
    COMMANDS = ("CPUOFF", "CPUON")

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.offline = set()
        self.online_at = {}  # cpu -> the last tick at which it came online
        self.offline_ticks = [0] * sim.ncpus

    def online(self, cpu):
        return cpu not in self.offline

    def came_online(self, cpu):
        """Whether `cpu` came online at the current tick."""
        return self.online_at.get(cpu) == self.sim.t

    def command(self, name, fields):
        cpu = int(fields["cpu"])
        if name == "CPUOFF":
            self.take_offline(cpu)
        else:
            self.bring_online(cpu)

    def take_offline(self, cpu):
        if cpu >= self.sim.ncpus or cpu in self.offline or len(self.offline) == self.sim.ncpus - 1:
            self.sim.emit("HOTPLUG_FAILED", cpu)
            return
        self.offline.add(cpu)
        self.sim.emit("CPU_OFF", cpu)
        proc = self.sim.running[cpu]
        if proc is not None:
            self.sim.leave_cpu(proc, "OFFLINE")
            proc.keep = self.params["keep"]
            self.sim.enter_ready(proc, "OFFLINE", head=self.params["evicted"] == "HEAD")

    def bring_online(self, cpu):
        if cpu >= self.sim.ncpus or cpu not in self.offline:
            self.sim.emit("HOTPLUG_FAILED", cpu)
            return
        self.offline.remove(cpu)
        self.online_at[cpu] = self.sim.t
        self.sim.emit("CPU_ON", cpu)

    def cpu_usable(self, cpu):
        return self.online(cpu)

    def on_step(self, step):
        if step == "RUN":
            for cpu in self.offline:
                self.offline_ticks[cpu] += 1

    def report(self):
        return [f"HOTPLUG {cpu} {'ONLINE' if self.online(cpu) else 'OFFLINE'} {self.offline_ticks[cpu]}"
                for cpu in range(self.sim.ncpus)]
