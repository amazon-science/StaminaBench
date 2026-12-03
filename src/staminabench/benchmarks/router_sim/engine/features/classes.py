"""Class limits: in a queue, the packets of priority 2 and those of priority 3 may hold at most a cap of bytes each. A
packet whose class would go over its cap is dropped, or older packets of its class are dropped for it, by a
parameter."""

from ..feature import Feature

CLASS = "CLASS"


class Classes(Feature):
    NAME = "classes"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.caps = {2: params["cap2"], 3: params["cap3"]}
        self.dropped = {}  # port -> packets dropped with the reason CLASS whose out port it is

    def refuse(self, port, packet):
        cap = self.caps.get(packet.prio)
        if cap is None:
            return None
        same = sorted((p for p in port.queue if p.prio == packet.prio), key=lambda p: p.seq)
        held = sum(p.size for p in same)
        if held + packet.size <= cap:
            return None
        if self.params["over"] == "NEW" or packet.size > cap:
            return CLASS
        victims = []
        for victim in same:
            victims.append(victim)
            held -= victim.size
            if held + packet.size <= cap:
                break
        for victim in victims:
            self.sim.drop(victim, CLASS)
        return None

    def on_drop(self, packet, was, reason):
        if reason == CLASS:
            self.dropped[packet.out] = self.dropped.get(packet.out, 0) + 1

    def port_fields(self, port):
        return [self.dropped.get(port, 0)]
