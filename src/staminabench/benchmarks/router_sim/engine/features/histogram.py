"""Queue histogram: at the end of every tally step, the load of every port (its queued packets, or their bytes, by a
parameter, with or without the packet that it is sending, by another) falls in one of four bands; a report line per
port with the number of tally steps in each band."""

from ..feature import Feature

BANDS = 4


class Histogram(Feature):
    NAME = "histogram"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.counts = {port: [0] * BANDS for port in sim.ports}

    def band(self, port):
        packets = list(port.queue)
        if self.params["sending"] == "INCLUDE" and port.packet is not None:
            packets.append(port.packet)
        if self.params["unit"] == "PACKETS":
            return min(len(packets), BANDS - 1)
        load = sum(p.size for p in packets)
        width = self.params["width"]
        return min(-(-load // width), BANDS - 1)  # 0; 1 to width; width + 1 to 2 width; more

    def on_step(self, step):
        if step == "TALLY":
            for port in self.sim.ports:
                self.counts[port][self.band(port)] += 1

    def report(self):
        return [" ".join(str(x) for x in ["QHIST", port.name] + self.counts[port]) for port in self.sim.ports]
