"""Snapshots: the command SNAPSHOT writes the ready queue and what each CPU runs, as event lines."""

from ..feature import Feature


class Snapshot(Feature):
    NAME = "snapshot"
    COMMANDS = ("SNAPSHOT",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.due = 0  # snapshots to write after the dispatch step of this tick

    def command(self, name, fields):
        if self.params["when"] == "COMMAND":
            self.write()
        else:
            self.due += 1

    def on_step(self, step):
        if step == "DISPATCH":
            for _ in range(self.due):
                self.write()
            self.due = 0

    def write(self):
        procs = self.sim.policy_order() if self.params["order"] == "POLICY" else self.sim.ready
        self.sim.emit("SNAP_READY", *([p.name for p in procs] or ["-"]))
        for cpu, proc in enumerate(self.sim.running):
            self.sim.emit("SNAP_CPU", cpu, "-" if proc is None else proc.name)
