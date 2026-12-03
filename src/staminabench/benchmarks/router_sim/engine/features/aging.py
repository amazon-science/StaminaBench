"""Queue aging: in the tally step, packets whose wait reached a limit are dropped; by a parameter only queued packets
or waiting ones too."""

from ..core_names import QUEUED, WAITING
from ..feature import Feature


class Aging(Feature):
    NAME = "aging"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.aged = {}  # port -> packets dropped for their age whose out port it is

    def on_step(self, step):
        if step != "TALLY":
            return
        states = (QUEUED,) if self.params["scope"] == "QUEUED" else (WAITING, QUEUED)
        for packet in list(self.sim.packets):
            if packet.state in states and packet.wait >= self.params["limit"]:
                self.sim.drop(packet, "AGED")
                if packet.out is not None:
                    self.aged[packet.out] = self.aged.get(packet.out, 0) + 1

    def port_fields(self, port):
        return [self.aged.get(port, 0)]
