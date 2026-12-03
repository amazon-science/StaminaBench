"""Pause frames: a PAUSE command pauses a port for some ticks, in which it begins no packet (ALL) or no packet of
priority 2 or 3 (LOW); a PAUSE for a paused port extends the pause (EXTEND) or restarts it (RESET)."""

from ..feature import Feature
from .linkdown import DOWN


class Pause(Feature):
    NAME = "pause"
    COMMANDS = ("PAUSE",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.until = {}  # port -> the first tick at which it is no longer paused
        self.ticks = {port: 0 for port in sim.ports}  # tally steps at whose tick it was paused

    def paused(self, port):
        return self.sim.t < self.until.get(port, 0)

    def command(self, name, fields):
        sim = self.sim
        port = sim.port(fields["port"])
        if port is None or port.state == DOWN:
            sim.emit("PAUSE_FAILED", fields["port"])
            return
        until = sim.t + int(fields["ticks"])
        if self.params["again"] == "EXTEND" and self.paused(port):
            until = max(until, self.until[port])
        self.until[port] = until
        sim.emit("PAUSED", port.name, until)

    def before_command(self, name, fields):
        # A DOWN command ends the pause of its port. A port that is DOWN already has no pause, so a DOWN command
        # that fails changes nothing.
        if name == "DOWN" and self.sim.port(fields["port"]) is not None:
            self.until.pop(self.sim.port(fields["port"]), None)

    def sends(self, port):
        return self.params["prios"] == "LOW" or not self.paused(port)

    def can_send(self, port, packet):
        return self.params["prios"] == "ALL" or packet.prio == 1 or not self.paused(port)

    def on_step(self, step):
        if step == "TALLY":
            for port in self.sim.ports:
                if self.paused(port):
                    self.ticks[port] += 1

    def port_fields(self, port):
        return [self.ticks[port]]
