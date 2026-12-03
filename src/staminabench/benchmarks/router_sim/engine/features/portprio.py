"""Port order: the sending step, and by a parameter the transmission step too, take the ports in an order of their own:
the port whose queue holds the most bytes first (BUSIEST), or the port order turned by one every tick (ROTATE)."""

from ..feature import Feature


class Portprio(Feature):
    NAME = "portprio"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.firsts = {port: 0 for port in sim.ports}  # sending steps whose order put the port first

    def order(self, ports):
        sim = self.sim
        if self.params["order"] == "BUSIEST":
            return sorted(ports, key=lambda p: (-sim.queue_bytes(p), p.index))
        n = len(sim.ports)
        return sorted(ports, key=lambda p: (p.index - sim.t) % n)  # ROTATE

    def port_order(self, ports):
        ports = self.order(ports)
        self.firsts[ports[0]] += 1
        return ports

    def transmit_order(self, ports):
        return self.order(ports) if self.params["steps"] == "BOTH" else ports

    def port_fields(self, port):
        return [self.firsts[port]]
