"""Coalescing: a port that begins to send a small packet, its lead, also takes other small queued packets of the same
destination (DST), the same flow (FLOW) or any (ANY), in queue order, up to `max` packets in all: the train is sent as
one transmission of the bytes of all its packets. A train whose lead does not reach its SENT event gives its
followers back to the queue."""

from ..core_names import QUEUED, SENDING, SENT, packet_name
from ..feature import Feature


class Coalesce(Feature):
    NAME = "coalesce"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.train = {}  # busy port -> the followers of its lead, in train order
        self.forming = None  # (lead, bytes of the train) while its port begins to send the lead
        self.taken = {port: 0 for port in sim.ports}  # followers that the port began to send

    def kept_ticks(self, packet):
        """Whether a preemption left the packet remaining ticks of its own (preempt RESUME): it is sent alone."""
        preempt = self.sim.feature("preempt")
        return preempt is not None and packet in preempt.left

    def fits_budget(self, port, size):
        budget = self.sim.feature("budget")
        return budget is None or budget.within(port, size)

    def filtered(self, port, packet):
        """Whether the egress filters of `port` drop `packet`: a filtered lead begins no train (egress drops it), and
        a filtered packet joins no train."""
        egress = self.sim.feature("egress")
        return egress is not None and not egress.lets(port, packet)

    def joins(self, lead, packet):
        match = self.params["match"]
        if match == "ANY":
            return True
        return packet.dst == lead.dst and (match == "DST" or packet.src == lead.src)

    def followers(self, port, lead):
        sim = self.sim
        shaper = sim.feature("shaper")
        chosen, total = [], lead.size
        for packet in sorted(port.queue, key=lambda p: p.seq):
            if len(chosen) == self.params["max"] - 1:
                break
            if (packet is lead or packet.size > self.params["small"] or not self.joins(lead, packet)
                    or self.kept_ticks(packet) or not all(f.can_send(port, packet) for f in sim.features)
                    or (shaper is not None and total + packet.size > shaper.credit[port])
                    or not self.fits_budget(port, total + packet.size) or self.filtered(port, packet)):
                continue
            chosen.append(packet)
            total += packet.size
        return chosen

    def send_instead(self, port, packet):
        sim = self.sim
        if (packet is None or packet.size > self.params["small"] or self.kept_ticks(packet)
                or not self.fits_budget(port, packet.size) or self.filtered(port, packet)):
            return False
        followers = self.followers(port, packet)
        if not followers:
            return False
        egress = sim.feature("egress")
        if egress is not None:
            egress.passes(port, packet)  # the port checks the lead against its filters, with its hit, as egress does
        self.forming = (packet, packet.size + sum(p.size for p in followers))
        sim.start_send(port, packet)
        self.forming = None
        for follower in followers:
            port.queue.remove(follower)
            follower.state = SENDING
            self.taken[port] += 1
            sim.emit("SEND", port.name, packet_name(follower))
            for f in sim.features:
                f.on_send(port, follower)
        self.train[port] = followers
        return True

    def send_ticks(self, port, packet, ticks):
        if self.forming is None or packet is not self.forming[0]:
            return ticks
        rates = self.sim.feature("rates")
        rate = rates.rate_of(port) if rates else self.sim.spec["rate"]
        return max(1, -(-self.forming[1] // rate))

    def transmit_instead(self, port):
        if port not in self.train or port.left > 1:
            return False
        sim = self.sim
        followers = self.train.pop(port)
        sim.finish_send(port)
        for follower in followers:
            follower.state = SENT
            follower.finish = sim.t
            port.sent += 1
            port.bytes += follower.size
            sim.emit("SENT", port.name, packet_name(follower))
            for f in sim.features:
                f.on_sent(port, follower)
        return True

    def give_back(self, port):
        followers = self.train.pop(port, [])
        for follower in followers:
            follower.state = QUEUED
            port.queue.append(follower)
        port.queue.sort(key=lambda p: p.seq)
        for follower in followers:  # the port stopped sending them too: they are queued again, as sim.requeue says
            for f in self.sim.features:
                f.on_requeue(port, follower)

    def on_requeue(self, port, packet):
        self.give_back(port)

    def on_drop(self, packet, was, reason):
        if was == SENDING and packet.out in self.train and packet not in self.train[packet.out]:
            self.give_back(packet.out)

    def port_fields(self, port):
        return [self.taken[port]]
