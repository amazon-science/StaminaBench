"""Killing: the KILL command, at once or, for a blocked process, when its wait ends."""

from ..core_names import BLOCKED, KILLED, TERMINATED
from ..feature import Feature


class Kill(Feature):
    NAME = "kill"
    COMMANDS = ("KILL",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.pending = []

    def command(self, name, fields):
        proc = self.sim.by_name.get(fields["name"])
        if proc is None or proc.state in TERMINATED:
            self.sim.emit("KILL_FAILED", fields["name"])
            return
        if proc in self.pending:
            return
        if self.params["blocked"] == "ON_WAKE" and proc.state == BLOCKED:
            self.pending.append(proc)
            self.sim.emit("KILL_PENDING", proc.name)
            return
        self.sim.terminate(proc, KILLED)

    def wake_instead(self, proc):
        if proc in self.pending:
            self.sim.terminate(proc, KILLED)
            return True
        return False

    def on_terminate(self, proc):
        if proc in self.pending:
            self.pending.remove(proc)
