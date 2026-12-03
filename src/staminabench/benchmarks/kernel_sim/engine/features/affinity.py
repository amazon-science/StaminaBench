"""CPU affinity: the SPAWN key `cpus` and the command PIN restrict a process to a list of CPUs."""

from ..core_names import RUNNING, TERMINATED
from ..feature import Feature


def parse_cpus(text):
    return tuple(int(c) for c in text.split("+"))


class Affinity(Feature):
    NAME = "affinity"
    COMMANDS = ("PIN",)
    SPAWN_KEYS = ("cpus",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.lists = {}  # proc -> its CPU list; a process without an entry can run on every CPU

    def on_spawn(self, proc, fields):
        if "cpus" in fields:
            self.lists[proc] = parse_cpus(fields["cpus"])

    def on_create(self, proc, parent):
        if parent is not None and parent in self.lists and self.params["child"] == "SAME":
            self.lists[proc] = self.lists[parent]

    def available(self, cpu):
        """Whether the machine has `cpu` and, with hotplug, it is online."""
        hotplug = self.sim.feature("hotplug")
        return cpu < self.sim.ncpus and (hotplug is None or hotplug.online(cpu))

    def can_run(self, proc, cpu):
        cpus = self.lists.get(proc)
        if cpus is None or cpu in cpus:
            return True
        return self.params["fallback"] == "ANY" and not any(self.available(c) for c in cpus)

    def command(self, name, fields):
        proc = self.sim.by_name.get(fields["name"])
        if proc is None or proc.state in TERMINATED:
            self.sim.emit("PIN_FAILED", fields["name"])
            return
        self.lists[proc] = parse_cpus(fields["cpus"])
        if proc.state == RUNNING and self.params["running"] == "MOVE" and not self.can_run(proc, proc.cpu):
            self.sim.emit("MIGRATE", proc.name)
            self.sim.leave_cpu(proc, "MIGRATE")
            self.sim.enter_ready(proc, "MIGRATE")
