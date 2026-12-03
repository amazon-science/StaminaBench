"""VLANs: packets belong to a VLAN (the PACKET key `vlan`), ports are members of VLANs (JOINVLAN and LEAVEVLAN); a
packet that arrives on a port outside its VLAN is dropped, and a packet only goes to ports of its VLAN, by a
parameter `miss`."""

from ..feature import Feature
from .linkdown import DOWN

VLAN = "VLAN"


class Vlan(Feature):
    NAME = "vlan"
    COMMANDS = ("JOINVLAN", "LEAVEVLAN")
    PACKET_KEYS = ("vlan",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        start = {1} if params["start"] == "ONE" else {1, 2, 3}
        self.members = {port: set(start) for port in sim.ports}
        self.vlan = {}  # packet -> its VLAN, for packets whose PACKET command has the key

    def vlan_of(self, packet):
        return self.vlan.get(packet, 1)

    def on_packet(self, packet, fields):
        if "vlan" in fields:
            self.vlan[packet] = int(fields["vlan"])

    def command(self, name, fields):
        sim = self.sim
        port = sim.port(fields["port"])
        vlan = int(fields["vlan"])
        join = name == "JOINVLAN"
        if port is None or (vlan in self.members[port]) == join:
            sim.emit("VLAN_FAILED", fields["port"], vlan)
            return
        if join:
            self.members[port].add(vlan)
            sim.emit("VLAN_JOIN", port.name, vlan)
        else:
            self.members[port].remove(vlan)
            sim.emit("VLAN_LEAVE", port.name, vlan)

    def on_arrive(self, packet):
        port = self.sim.port(packet.port_in)
        if port.state != DOWN and self.vlan_of(packet) not in self.members[port]:
            self.sim.drop(packet, VLAN)

    def usable_route(self, route, packet):
        port = self.sim.port(route.port)  # None for a route to no port (a null route), which is never left out
        return self.params["miss"] == "DROP" or port is None or self.vlan_of(packet) in self.members[port]

    def out_port(self, packet, route, port):
        if self.params["miss"] == "NEXT" or self.vlan_of(packet) in self.members[port]:
            return port
        packet.out = port
        self.sim.drop(packet, VLAN)
        return None

    def port_fields(self, port):
        return [",".join(str(v) for v in sorted(self.members[port])) or "-"]
