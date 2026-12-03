"""Groups: JOIN and LEAVE commands make ports members of groups (addresses 224.0.0.0 to 239.255.255.255). A packet
to a group with out ports takes no route: it goes to the first of them and a replica to each other; by a parameter, a
group packet with no out port is dropped or takes its route."""

from ..core_names import address_text, packet_name, parse_address
from ..feature import Feature

DOWN = "DOWN"


def is_group(address):
    """Whether the first number of the address is from 224 to 239."""
    return 224 <= address >> 24 <= 239


class Multicast(Feature):
    NAME = "multicast"
    COMMANDS = ("JOIN", "LEAVE")

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.members = {}  # group address -> its member ports
        self.sent = {}  # group address -> its packets that went to out ports
        self.replicas = {}  # group address -> the replicas made for it

    def command(self, name, fields):
        sim = self.sim
        group, port = parse_address(fields["group"]), sim.port(fields["port"])
        members = self.members.get(group, set())
        if name == "JOIN" and is_group(group) and port is not None and port not in members:
            self.members.setdefault(group, set()).add(port)
            sim.emit("JOINED", address_text(group), port.name)
        elif name == "LEAVE" and port in members:
            members.remove(port)
            sim.emit("LEFT", address_text(group), port.name)
        else:
            sim.emit("GROUP_FAILED", address_text(group), fields["port"])

    def avoided(self, port):
        """Whether linkdown leaves the port out: it is DOWN and linkdown's routes are AVOID."""
        linkdown = self.sim.feature("linkdown")
        return linkdown is not None and linkdown.params["routes"] == "AVOID" and port.state == DOWN

    def forward_instead(self, packet):
        if not is_group(packet.dst):
            return False
        sim = self.sim
        members = self.members.get(packet.dst, set())
        outs = [port for port in sim.ports if port in members and not self.avoided(port)
                and (self.params["inport"] == "KEEP" or port.name != packet.port_in)]
        if not outs:
            if self.params["empty"] == "ROUTE":
                return False
            sim.drop(packet, "NOGROUP")
            return True
        replicas = []
        for port in outs[1:]:
            replica = sim.new_packet(packet.port_in, packet.src, packet.dst, packet.size, packet.prio)
            sim.emit("REPLICA", packet_name(replica), packet_name(packet))
            replicas.append((replica, port))
        self.sent[packet.dst] = self.sent.get(packet.dst, 0) + 1
        self.replicas[packet.dst] = self.replicas.get(packet.dst, 0) + len(replicas)
        sim.admit(packet, outs[0])
        for replica, port in replicas:
            sim.admit(replica, port)
        return True

    def report(self):
        lines = []
        for group in sorted(self.members):
            ports = [port.name for port in self.sim.ports if port in self.members[group]]
            lines.append(f"GROUP {address_text(group)} {','.join(ports) or '-'} {self.sent.get(group, 0)} "
                         f"{self.replicas.get(group, 0)}")
        return lines
