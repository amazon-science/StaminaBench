"""Deadlines: a PACKET key `due`; the scheduling policy EDF sends the packets with a due tick first, the earliest
first, ties by queue order or by priority. By a parameter, queued packets whose due tick has passed are dropped at the
start of the sending step (DROP), whatever the policy, or stay (KEEP)."""

from ..core_names import QUEUED
from ..feature import Feature


class Deadline(Feature):
    NAME = "deadline"
    PACKET_KEYS = ("due",)
    POLICIES = ("EDF",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.due = {}  # packet -> its due tick, for packets that have one
        self.met = 0
        self.missed = 0

    def on_packet(self, packet, fields):
        if "due" in fields:
            self.due[packet] = int(fields["due"])

    def rank(self, packets, port):
        def tie(p):
            return (p.prio, p.seq) if self.params["tie"] == "PRIORITY" else (p.seq,)
        return sorted(packets, key=lambda p: ((0, self.due[p]) if p in self.due else (1, 0)) + tie(p))

    def before_step(self, step):
        if step != "SENDING" or self.params["late"] != "DROP":
            return
        late = [p for p in self.sim.packets if p.state == QUEUED and p in self.due and self.due[p] < self.sim.t]
        for packet in sorted(late, key=lambda p: p.seq):
            self.sim.drop(packet, "LATE")

    def on_sent(self, port, packet):
        if packet in self.due:
            if packet.finish <= self.due[packet]:
                self.met += 1
            else:
                self.missed += 1

    def packet_fields(self, packet):
        return [self.due.get(packet, "-")]

    def report(self):
        return [f"DUE {self.met} {self.missed}"]
