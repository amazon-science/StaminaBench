"""Drop statistics: a report line per drop reason that happened, with its packets and their bytes, in the order that
a parameter gives (NAME, COUNT or FIRST); a PORT field with the dropped packets of each in port, counted in packets
or in bytes by a parameter."""

from ..feature import Feature


class Dropstats(Feature):
    NAME = "dropstats"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.reasons = {}  # reason -> [packets, bytes], in the order of the first DROP event of each reason
        self.by_in = {}  # the name of an in port -> its dropped packets or their bytes

    def on_drop(self, packet, was, reason):
        stats = self.reasons.setdefault(reason, [0, 0])
        stats[0] += 1
        stats[1] += packet.size
        amount = 1 if self.params["unit"] == "PACKETS" else packet.size
        self.by_in[packet.port_in] = self.by_in.get(packet.port_in, 0) + amount

    def port_fields(self, port):
        return [self.by_in.get(port.name, 0)]

    def report(self):
        items = list(self.reasons.items())  # FIRST
        if self.params["order"] == "NAME":
            items.sort(key=lambda item: item[0])
        elif self.params["order"] == "COUNT":
            items.sort(key=lambda item: (-item[1][0], item[0]))
        return [f"DROPS {reason} {packets} {size}" for reason, (packets, size) in items]
