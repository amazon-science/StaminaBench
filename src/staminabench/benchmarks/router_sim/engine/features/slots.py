"""Time slots: the ticks are cut into slots of `width` ticks, and a port may begin to send a packet only at the ticks
of the slots that belong to it: by `cycle`, in turn (ROUND), every port in the even slots and P1 alone in the odd ones
(EVEN), or the odd ports in the even slots and the even ports in the odd ones (SPLIT)."""

from ..feature import Feature


class Slots(Feature):
    NAME = "slots"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.began = set()  # ports that began a packet in this sending step
        self.unused = {port: 0 for port in sim.ports}

    def owns(self, port):
        slot = self.sim.t // self.params["width"]
        cycle = self.params["cycle"]
        if cycle == "ROUND":
            return slot % len(self.sim.ports) == port.index
        if cycle == "EVEN":
            return slot % 2 == 0 or port.index == 0
        return slot % 2 == port.index % 2  # SPLIT: P1 and P3 have index 0 and 2

    def sends(self, port):
        return self.owns(port)

    def before_step(self, step):
        if step == "SENDING":
            self.began = set()

    def on_send(self, port, packet):
        self.began.add(port)

    def on_step(self, step):
        if step != "SENDING":
            return
        for port in self.sim.ports:
            if self.owns(port) and port not in self.began and port.queue:
                self.unused[port] += 1

    def port_fields(self, port):
        return [self.unused[port]]
