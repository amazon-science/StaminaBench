"""Sleeping ports: a port that is idle with an empty queue in the tally steps of `idle` ticks in a row falls asleep;
a packet that enters its queue (QUEUE) or whose route to it is found (ROUTE) wakes it, and it is idle again `wake`
ticks later, at the start of a sending step."""

from ..core_names import IDLE
from ..feature import Feature

ASLEEP, WAKING = "ASLEEP", "WAKING"


class Sleep(Feature):
    NAME = "sleep"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.idle = {port: 0 for port in sim.ports}  # idle tally steps in a row
        self.ready = {}  # waking port -> the tick of the sending step at which it becomes idle
        self.sleeps = {port: 0 for port in sim.ports}

    def wake(self, port):
        port.state = WAKING
        self.ready[port] = self.sim.t + self.params["wake"]
        self.sim.emit("WAKE", port.name)

    def out_port(self, packet, route, port):
        if self.params["wake_on"] == "ROUTE" and port.state == ASLEEP:
            self.wake(port)
        return port

    def on_queue(self, packet):
        if self.params["wake_on"] == "QUEUE" and packet.out.state == ASLEEP:
            self.wake(packet.out)

    def before_step(self, step):
        if step == "SENDING":
            for port in self.sim.ports:
                if port.state == WAKING and self.ready[port] <= self.sim.t:
                    port.state = IDLE

    def on_step(self, step):
        if step != "TALLY":
            return
        for port in self.sim.ports:
            if port.state != IDLE or port.queue:
                self.idle[port] = 0
                continue
            self.idle[port] += 1
            if self.idle[port] == self.params["idle"]:
                self.idle[port] = 0
                port.state = ASLEEP
                self.sleeps[port] += 1
                self.sim.emit("SLEEP", port.name)

    def port_fields(self, port):
        return [self.sleeps[port]]
