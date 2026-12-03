"""The simulator: packets, the ingress queue and the forwarding step, routes and their lookup, the queues of the ports
with their buffers and drop rules, the sending step with its scheduling policies, the steps of a tick and the
report, with hooks that call the optional features."""

import json
import sys

from .core_names import (BUSY, DROPPED, FULL, IDLE, NOPORT, NOROUTE, PORT_NAMES, PUSHED, QUEUED,  # noqa: F401
                         SENDING, SENT, TERMINATED, WAITING, address_text, matches, net_text, packet_name,
                         parse_address, parse_net)
from .features import FEATURES


class Packet:
    def __init__(self, number, port_in, src, dst, size, prio, created):
        self.number = number  # creation order, from 1
        self.port_in = port_in  # the name of the port it arrived on (which the router may lack)
        self.src = src  # addresses as 32-bit numbers
        self.dst = dst
        self.size = size  # bytes
        self.prio = prio  # 1 is the most urgent
        self.created = created
        self.state = WAITING
        self.out = None  # the port that its route gave, once the forwarding step found one
        self.seq = None  # its place in queue order, once queued
        self.finish = None  # tick at which it was sent or dropped
        self.wait = 0  # tally steps in which it was waiting or queued


class Port:
    def __init__(self, name, index):
        self.name = name
        self.index = index  # position in port order
        self.state = IDLE
        self.packet = None  # the packet being sent
        self.left = 0  # while busy: ticks until the packet is sent
        self.queue = []  # queued packets in queue order
        self.received = 0  # packets that arrived on it
        self.sent = 0  # packets sent
        self.bytes = 0  # bytes of the packets sent
        self.dropped = 0  # dropped packets whose out port it is
        self.busy = 0  # tally steps in which it was busy


class Route:
    def __init__(self, number, net, length, port):
        self.number = number  # creation order, from 1
        self.net = net
        self.length = length
        self.port = port  # the name of a port of the router, or "null" for a null route (sim.port gives None)
        self.hits = 0  # packets that it was found for

    def text(self):
        return net_text(self.net, self.length)


def parse_line(line):
    name, *pairs = line.split()
    fields = dict(pair.split("=", 1) for pair in pairs)
    return name, fields


def transmit_ticks(size, rate):
    return max(1, -(-size // rate))


class CorePolicy:
    """FIFO, PRIORITY or SHORTEST: the order in which a port sends the packets of its queue."""

    def __init__(self, name):
        assert name in ("FIFO", "PRIORITY", "SHORTEST"), f"no feature of the spec has the rule {name}"
        self.name = name

    def rank(self, packets, port):
        if self.name == "FIFO":
            return sorted(packets, key=lambda p: p.seq)
        if self.name == "PRIORITY":
            return sorted(packets, key=lambda p: (p.prio, p.seq))
        return sorted(packets, key=lambda p: (p.size, p.seq))  # SHORTEST


class CoreDropRule:
    """TAIL, HEAD or LOWEST: what a full queue does with a packet that does not fit."""

    def __init__(self, name):
        assert name in ("TAIL", "HEAD", "LOWEST"), f"no feature of the spec has the rule {name}"
        self.name = name

    def victims(self, port, packet):
        """The queued packets that may be dropped to make room for `packet`, in the order in which they are
        dropped."""
        if self.name == "TAIL":
            return []
        if self.name == "HEAD":
            return sorted(port.queue, key=lambda p: p.seq)
        return sorted((p for p in port.queue if p.prio > packet.prio), key=lambda p: (-p.prio, -p.seq))  # LOWEST


class CoreLookup:
    """LONGEST, FIRST or LAST: which of the routes that match a packet the packet takes."""

    def __init__(self, name):
        assert name in ("LONGEST", "FIRST", "LAST"), f"no feature of the spec has the rule {name}"
        self.name = name

    def choose(self, routes, packet):
        if self.name == "LONGEST":
            return max(routes, key=lambda r: (r.length, -r.number))
        if self.name == "FIRST":
            return min(routes, key=lambda r: r.number)
        return max(routes, key=lambda r: r.number)  # LAST


class Simulator:
    def __init__(self, spec, lenient=False):
        self.spec = spec
        # Lenient: commands and keys of features that the spec lacks do nothing, as in a simulator that ignores
        # them. Only the generation of witnesses uses it.
        self.lenient = lenient
        self.t = 0
        self.end = None  # the tick of the END command
        self.ports = [Port(PORT_NAMES[k], k) for k in range(spec["ports"])]
        self.port_by_name = {p.name: p for p in self.ports}
        self.packets = []  # creation order
        self.routes = []  # creation order
        self.route_by_net = {}
        self.queued = 0  # packets queued so far: the next one gets this place in queue order
        self.last_in = None  # the in port of the packet that the forwarding step took last (ROUND)
        self.slots = 0  # during the forwarding step: the packets that it may still take (a feature may give one back)
        self.events = []
        self.commands = []
        self.next_command = 0
        self.features = [FEATURES[name](self, params) for name, params in spec["features"].items()]
        self.by_feature = {f.NAME: f for f in self.features}
        self.command_owner = {name: f for f in self.features for name in f.COMMANDS}
        owners = [f for f in self.features if spec["policy"] in f.POLICIES]
        self.policy = owners[0] if owners else CorePolicy(spec["policy"])
        owners = [f for f in self.features if spec["drop"] in f.DROPS]
        self.drop_rule = owners[0] if owners else CoreDropRule(spec["drop"])
        owners = [f for f in self.features if spec["lookup"] in f.LOOKUPS]
        self.lookup_rule = owners[0] if owners else CoreLookup(spec["lookup"])

    # ------------------------------------------------------------------
    # Helpers for the features
    # ------------------------------------------------------------------

    def emit(self, *parts):
        self.events.append(" ".join(str(p) for p in (self.t,) + parts))

    def feature(self, name):
        return self.by_feature.get(name)

    def port(self, name):
        """The port of that name, or None when the router lacks it."""
        return self.port_by_name.get(name)

    def waiting_packets(self):
        return [p for p in self.packets if p.state == WAITING]

    def queue_bytes(self, port):
        return sum(p.size for p in port.queue)

    def room(self, port, packet):
        """The bytes that the queue of `port` has room for when `packet` asks to enter it."""
        room = self.spec["buffer"] - self.queue_bytes(port)
        for f in self.features:
            room = f.room(port, packet, room)
        return room

    def fits(self, port, packet, room, victims):
        """Whether `packet` fits the queue of `port`, whose room for it is `room`, once the queued packets `victims`
        have left it: its size is at most the room with their bytes added, and every feature's fits holds."""
        return (packet.size <= room + sum(v.size for v in victims)
                and all(f.fits(port, packet, victims) for f in self.features))

    def matching_routes(self, packet):
        """The routes that match the destination of `packet` and that it may take, in route order."""
        return [r for r in self.routes if matches(packet.dst, r.net, r.length)
                and all(f.usable_route(r, packet) for f in self.features)]

    def lookup(self, packet):
        routes = self.matching_routes(packet)
        return self.lookup_rule.choose(routes, packet) if routes else None

    def send_ticks(self, port, packet):
        ticks = transmit_ticks(packet.size, self.spec["rate"])
        for f in self.features:
            ticks = f.send_ticks(port, packet, ticks)
        return ticks

    # ------------------------------------------------------------------
    # Transitions
    # ------------------------------------------------------------------

    def new_packet(self, port_in, src, dst, size, prio):
        """A new packet, waiting in the ingress queue, with the next number; no event is written."""
        packet = Packet(len(self.packets) + 1, port_in, src, dst, size, prio, self.t)
        self.packets.append(packet)
        for f in self.features:
            f.on_new_packet(packet)
        return packet

    def new_route(self, net, length, port):
        """A new route with the next number; no event is written."""
        route = Route(len(self.routes) + 1, net, length, port)
        self.routes.append(route)
        self.route_by_net[(net, length)] = route
        return route

    def drop(self, packet, reason):
        """A waiting, queued or sending packet is dropped. A port that was sending it becomes idle."""
        was = packet.state
        assert was in (WAITING, QUEUED, SENDING), f"{packet_name(packet)} is dropped in the state {was}"
        if was == QUEUED:
            packet.out.queue.remove(packet)
        elif was == SENDING:
            port = packet.out
            port.packet = None
            port.state = IDLE
            port.left = 0
        packet.state = DROPPED
        packet.finish = self.t
        if packet.out is not None:
            packet.out.dropped += 1
        self.emit("DROP", packet_name(packet), reason)
        for f in self.features:
            f.on_drop(packet, was, reason)

    def enqueue(self, packet, port):
        """`packet` enters the queue of `port`, last in queue order."""
        for f in self.features:
            f.before_queue(packet, port)
        packet.state = QUEUED
        packet.out = port
        packet.seq = self.queued
        self.queued += 1
        port.queue.append(packet)
        self.emit("FORWARD", packet_name(packet), port.name)
        for f in self.features:
            f.on_queue(packet)

    def admit(self, packet, port):
        """`packet` asks to enter the queue of `port`: the features may refuse it, then the drop rule makes room or
        drops it. Returns whether it was queued. `port` becomes the out port of the packet."""
        packet.out = port
        if any(f.admit_instead(packet, port) for f in self.features):
            return packet.state != DROPPED
        for f in self.features:
            reason = f.refuse(port, packet)
            if reason is not None:
                self.drop(packet, reason)
                return False
        room = self.room(port, packet)
        if not self.fits(port, packet, room, []):
            victims = []
            for victim in self.drop_rule.victims(port, packet):
                if self.fits(port, packet, room, victims):
                    break
                victims.append(victim)
            if not self.fits(port, packet, room, victims):
                self.drop(packet, FULL)
                return False
            for victim in victims:
                self.drop(victim, PUSHED)
        self.enqueue(packet, port)
        return True

    def start_send(self, port, packet):
        packet.out.queue.remove(packet)  # the queue of another port when a feature let `port` take the packet
        packet.out = port
        packet.state = SENDING
        port.state = BUSY
        port.packet = packet
        port.left = self.send_ticks(port, packet)
        self.emit("SEND", port.name, packet_name(packet))
        for f in self.features:
            f.on_send(port, packet)

    def finish_send(self, port):
        packet = port.packet
        port.packet = None
        port.state = IDLE
        port.left = 0
        packet.state = SENT
        packet.finish = self.t
        port.sent += 1
        port.bytes += packet.size
        self.emit("SENT", port.name, packet_name(packet))
        for f in self.features:
            f.on_sent(port, packet)

    def requeue(self, port):
        """`port` stops sending its packet, which goes back to its queue with its place in queue order; the port
        becomes idle (a feature may then put it in another state)."""
        packet = port.packet
        packet.state = QUEUED
        port.queue.append(packet)
        port.queue.sort(key=lambda p: p.seq)
        port.packet = None
        port.state = IDLE
        port.left = 0
        for f in self.features:
            f.on_requeue(port, packet)

    # ------------------------------------------------------------------
    # Steps
    # ------------------------------------------------------------------

    def transmission_step(self):
        ports = list(self.ports)
        for f in self.features:
            ports = f.transmit_order(ports)
        for port in ports:
            if (port.state != BUSY or any(f.stands_still(port) for f in self.features)
                    or any(f.transmit_instead(port) for f in self.features)):
                continue
            port.left -= 1
            if port.left <= 0:
                self.finish_send(port)

    def command_step(self):
        while self.next_command < len(self.commands):
            name, fields = self.commands[self.next_command]
            if int(fields["at"]) != self.t:
                break
            self.next_command += 1
            if name == "PACKET":
                self.packet_command(fields)
            elif name == "ROUTE":
                self.route_command(fields)
            elif name == "END":
                pass
            elif not (self.lenient and name not in self.command_owner):
                for f in self.features:
                    f.before_command(name, fields)
                self.command_owner[name].command(name, fields)

    def packet_command(self, fields):
        packet = self.new_packet(fields["in"], parse_address(fields["src"]), parse_address(fields["dst"]),
                                 int(fields["size"]), int(fields["prio"]))
        for f in self.features:
            f.on_packet(packet, fields)
        if any(f.arrive_instead(packet) for f in self.features):
            return
        self.arrive(packet)

    def arrive(self, packet):
        """The waiting `packet` arrives on its in port: its ARRIVE event, then the drop NOPORT or the features'
        on_arrive. A feature that delayed its arrival (arrive_instead) calls it later."""
        self.emit("ARRIVE", packet_name(packet), packet.port_in, address_text(packet.dst), packet.size)
        port = self.port(packet.port_in)
        if port is None:
            self.drop(packet, NOPORT)
            return
        port.received += 1
        for f in self.features:
            if packet.state != WAITING:
                break
            f.on_arrive(packet)

    def route_command(self, fields):
        net, length = parse_net(fields["net"])
        if self.port(fields["port"]) is None:
            self.emit("ROUTE_FAILED", net_text(net, length))
            return
        route = self.route_by_net.get((net, length))
        if route is None:
            route = self.new_route(net, length, fields["port"])
        else:
            route.port = fields["port"]
        self.emit("ROUTE_SET", route.text(), route.port)
        for f in self.features:
            f.on_route(route, fields)

    def ingress_rank(self, packets):
        """The waiting packets that may be forwarded, in the ingress order."""
        rule = self.spec["ingress"]
        if rule == "FIFO":
            return sorted(packets, key=lambda p: p.number)
        if rule == "PRIORITY":
            return sorted(packets, key=lambda p: (p.prio, p.number))
        by_port = {port.name: sorted((p for p in packets if p.port_in == port.name), key=lambda p: p.number)
                   for port in self.ports}  # ROUND
        start = 0 if self.last_in is None else self.port(self.last_in).index + 1
        names = [port.name for port in self.ports]
        result = []
        k = start
        while any(by_port.values()):
            name = names[k % len(names)]
            if by_port[name]:
                result.append(by_port[name].pop(0))
            k += 1
        return result

    def forwarding_step(self):
        packets = self.ingress_rank([p for p in self.waiting_packets() if all(f.forwardable(p) for f in self.features)])
        for f in self.features:
            packets = f.ingress_order(packets)
        packets = sorted(packets, key=lambda p: [f.ingress_first(p) for f in self.features])
        self.slots = self.spec["fwd"]
        for f in self.features:
            self.slots = f.fwd_slots(self.slots)
        for packet in packets:
            if self.slots <= 0:
                break
            if packet.state != WAITING:
                continue
            self.slots -= 1
            self.last_in = packet.port_in
            self.forward(packet)

    def forward(self, packet):
        """The forwarding step takes `packet`: its route gives its out port, and it asks to enter that port's
        queue."""
        if any(f.forward_instead(packet) for f in self.features):
            return
        route = self.lookup(packet)
        for f in self.features:
            route = f.take_route(packet, route)
        if route is None:
            self.drop(packet, NOROUTE)
            return
        route.hits += 1
        if any(f.route_instead(packet, route) for f in self.features):
            return
        port = self.port(route.port)
        for f in self.features:
            port = f.out_port(packet, route, port)
            if port is None:  # the feature took care of the packet
                return
        self.admit(packet, port)

    def sending_step(self):
        ports = list(self.ports)
        for f in self.features:
            ports = f.port_order(ports)
        for port in ports:
            if port.state != IDLE or not all(f.sends(port) for f in self.features):
                continue
            packet = self.next_packet(port)
            if any(f.send_instead(port, packet) for f in self.features):
                continue
            if packet is not None:
                self.start_send(port, packet)

    def next_packet(self, port):
        packets = list(port.queue)
        for f in self.features:
            packets = f.send_candidates(port, packets)
        packets = self.policy.rank([p for p in packets if all(f.can_send(port, p) for f in self.features)], port)
        for f in self.features:
            packets = f.send_order(packets, port)
        packets = sorted(packets, key=lambda p: [f.send_first(p) for f in self.features])
        return packets[0] if packets else None

    def tally_step(self):
        for packet in self.packets:
            if packet.state in (WAITING, QUEUED):
                packet.wait += 1
        for port in self.ports:
            if port.state == BUSY:
                port.busy += 1

    def steps(self, name):
        for f in self.features:
            f.on_step(name)

    def step(self, name, fn):
        if any(f.skips_step(name) for f in self.features):
            return
        for f in self.features:
            f.before_step(name)
        fn()
        self.steps(name)

    def run(self, lines):
        self.commands = [parse_line(line) for line in lines if line.strip()]
        self.end = max(int(fields["at"]) for name, fields in self.commands if name == "END")
        while True:
            self.steps("START")
            if self.t >= self.end:
                break
            self.step("TRANSMISSION", self.transmission_step)
            self.step("COMMANDS", self.command_step)
            middle = [("FORWARDING", self.forwarding_step), ("SENDING", self.sending_step)]
            for name, fn in (middle[::-1] if self.spec["send_first"] else middle):
                self.step(name, fn)
            self.step("TALLY", self.tally_step)
            self.t += 1
        return self.events + self.report()

    def port_values(self, port):
        """The values of the PORT line of `port` after its name: the core's counts and the port_fields of every
        feature, before any feature's port_line."""
        values = [port.received, port.sent, port.bytes, port.dropped, port.busy]
        for f in self.features:
            values += list(f.port_fields(port))
        return values

    def report(self):
        lines = [f"END {self.t}"]
        for p in self.packets:
            fields = [packet_name(p), p.state, p.port_in, "-" if p.out is None else p.out.name,
                      "-" if p.finish is None else p.finish, p.wait]
            for f in self.features:
                fields += list(f.packet_fields(p))
            lines.append(" ".join(str(x) for x in ["PACKET"] + fields))
        for port in self.ports:
            values = self.port_values(port)
            for f in self.features:
                values = f.port_line(port, values)
            lines.append(" ".join(str(x) for x in ["PORT", port.name] + values))
        for route in self.routes:
            fields = [route.text(), route.port, route.hits]
            for f in self.features:
                fields += list(f.route_fields(route))
            lines.append(" ".join(str(x) for x in ["ROUTE"] + fields))
        for f in self.features:
            lines += list(f.report())
        return lines


def run_workload(spec, lines, lenient=False):
    """The output lines of the simulator on a workload, for a spec in its plain-dict form."""
    return Simulator(spec, lenient).run(lines)


def main():
    spec = json.loads(open(sys.argv[1]).read())
    lines = open(sys.argv[2]).read().splitlines()
    sys.stdout.write("\n".join(run_workload(spec, lines)) + "\n")
