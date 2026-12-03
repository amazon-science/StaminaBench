"""Clearing counts: a CLEAR command sets the counts of the PORT line of a port back to 0, at once (NOW) or at the end
of the tally step (TALLY), by a parameter: the core's counts only (CORE) or also the counts that other features add
to the line (ALL), by another. The counts keep growing as before, so the report shows what came after the last
clear: the simulator keeps the values of the PORT line at the clear and subtracts them in the report."""

from ..feature import Feature

CORE_COUNTS = 5  # received, sent, bytes, dropped, busy
# The places of the counts among the PORT fields of the features that a clear sets back to 0 under ALL. The other
# PORT fields of these features, and those of the features in KEPT, are states, settings or statistics that keep
# their values (features/clear.py names each field in the texts).
COUNTS = {"rpf": (0,), "ingresscap": (0,), "arp": (0,), "linkdown": (0,), "spill": (0,), "shaper": (1,),
          "pause": (0,), "preempt": (0,), "sleep": (0,), "noise": (0,), "gap": (0,), "drain": (0,), "llq": (0,),
          "aging": (0,), "classes": (0,), "red": (0,), "ecn": (0,), "mirror": (0,), "fragment": (1,),
          "cutthrough": (0,), "dropstats": (0,), "sla": (0, 1), "nat": (0,), "dedup": (0,), "coalesce": (0,),
          "halfduplex": (0, 1), "slots": (0,), "warmup": (0,), "budget": (1,), "hogdrop": (0,), "lifo": (0,),
          "starve": (0,), "lag": (1,), "portprio": (0,), "egress": (0,)}
KEPT = ("police", "vlan", "rates", "roundrobin", "wrr", "drr", "fairsrc", "latency", "watermark", "clear", "qlimit",
        "wfq", "hybrid")


class Clear(Feature):
    NAME = "clear"
    COMMANDS = ("CLEAR",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.base = {}  # port -> the values of its PORT line at its last clear
        self.tick = {}  # port -> the tick of its last clear
        self.pending = set()  # TALLY: the ports that the CLEAR commands of this tick named

    def command(self, name, fields):
        sim = self.sim
        port = sim.port(fields["port"])
        if port is None:
            sim.emit("CLEAR_FAILED", fields["port"])
        elif self.params["when"] == "NOW":
            self.clear(port)
        else:
            self.pending.add(port)

    def clear(self, port):
        self.base[port] = self.sim.port_values(port)
        self.tick[port] = self.sim.t
        self.sim.emit("CLEARED", port.name)

    def on_step(self, step):
        if step == "TALLY":
            for port in sorted(self.pending, key=lambda p: p.index):
                self.clear(port)
            self.pending = set()

    def counted(self, port):
        """The places, in the values of the PORT line of `port`, of the counts that a clear sets back to 0."""
        places = list(range(CORE_COUNTS))
        start = CORE_COUNTS
        for f in self.sim.features:
            if self.params["fields"] == "ALL":
                places += [start + k for k in COUNTS.get(f.NAME, ())]
            start += len(f.port_fields(port))
        return places

    def port_fields(self, port):
        return [self.tick.get(port, "-")]

    def port_line(self, port, values):
        if port not in self.base:
            return values
        values = list(values)
        for k in self.counted(port):
            values[k] -= self.base[port][k]
        return values
