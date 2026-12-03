"""Congestion marks (see engine/features/ecn.py)."""

from staminabench.benchmarks.router_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.features.classes import congest

MARKS = (200, 300, 400)


class EcnDef(FeatureDef):
    NAME = "ecn"
    TITLE = "Congestion marks"
    ADDED = "Packets can now be ECN-capable, the key `ecn` of PACKET commands, and congested queues mark them"

    def sample_params(self, spec, rnd):
        return {"when": rnd.choice(("ENTER", "SEND")), "mark": rnd.choice(MARKS), "full": rnd.choice(("DROP", "MARK"))}

    def param_changes(self, spec, p, rnd):
        when = "SEND" if p["when"] == "ENTER" else "ENTER"
        mark = rnd.choice([v for v in MARKS if v != p["mark"]])
        changes = [
            ParamChange("when", when, "An ECN-capable packet is now marked when a port begins to send it" if
                        when == "SEND" else "An ECN-capable packet is now marked when it enters a queue"),
            ParamChange("mark", mark, f"A queue now marks ECN-capable packets when it holds {mark} bytes or more, "
                                      f"instead of {p['mark']}"),
        ]
        if spec.has("red"):
            full = "MARK" if p["full"] == "DROP" else "DROP"
            changes.append(ParamChange("full", full, "An ECN-capable packet that would be dropped early is now "
                                                     "marked instead" if full == "MARK" else
                                       "An ECN-capable packet is now dropped early like any other packet"))
        return changes

    def when_text(self, spec, p) -> str:
        if p["when"] == "ENTER":
            stop = (" When the packet makes the port stop sending a packet (see Preemption), the `PREEMPT` event comes "
                    "first and the `MARKED` event right after it, and the stopped packet, which was not in the queue "
                    "right before the packet entered, does not count in the bytes." if spec.has("preempt") else "")
            return (f"When an ECN-capable packet enters the queue of a port and the bytes of the queue were "
                    f"{p['mark']} or more right before it entered, after the packets that the drop rule pushed out "
                    "for it had left, the packet is marked right after its `FORWARD` event." + stop)
        return (f"When a port begins to send an ECN-capable packet and the bytes of its queue are {p['mark']} or "
                "more right after the packet left the queue, the packet is marked right after the `SEND` event. A "
                "packet that a port begins to send more than once is checked each time.")

    def red_text(self, spec, p) -> str:
        if not spec.has("red"):
            return ""
        if p["full"] == "DROP":
            return " An ECN-capable packet is dropped early like any other packet (see Early drops)."
        return (" An ECN-capable packet that would be dropped with the reason `EARLY` (see Early drops) is not "
                "dropped: at that moment it is marked, and the congestion count of the port goes back to 0 all the "
                "same. The packet then goes on as a packet that is not dropped early.")

    def section(self, spec, p):
        return "\n\n".join([
            "A packet that a PACKET command with the key `ecn` of 1 or more creates is ECN-capable. A packet that a "
            "PACKET command with `ecn=0` or without the key creates is not, and neither is any other packet. An "
            "ECN-capable packet is unmarked when it is created. When it is marked, the simulator writes `MARKED "
            "<packet>`, and the packet stays marked until the end. A packet that is marked already is not marked "
            "again, and no event is written then.",
            self.when_text(spec, p) + self.red_text(spec, p),
        ])

    def packet_keys(self, spec, p):
        return [("ecn=<number>", "A PACKET command with the key `ecn` of 1 or more creates an ECN-capable packet "
                                 "(see Congestion marks).")]

    def events(self, spec, p):
        return [Event("MARKED", "packet", "The router marked the ECN-capable packet (see Congestion marks).")]

    def queue_rules(self, spec, p):
        if p["when"] == "ENTER":
            return ["An ECN-capable packet may be marked when it enters a queue (see Congestion marks)."]
        return []

    def transmit_rules(self, spec, p):
        if p["when"] == "SEND":
            return ["A port may mark an ECN-capable packet when it begins to send it (see Congestion marks)."]
        return []

    def packet_report_fields(self, spec, p):
        return ["`<ecn>` is `1` when the packet is ECN-capable and marked, `0` when it is ECN-capable and not "
                "marked, and `-` when it is not ECN-capable"]

    def port_report_fields(self, spec, p):
        return ["`<marked>` is the number of `MARKED` events of packets whose out port was the port at that moment "
                "(see Congestion marks)"]

    def packet_tokens(self, gen, p, packet, focus):
        if gen.chance(0.7 if focus else 0.3):
            return ["ecn=1" if gen.chance(0.9) else "ecn=0"]
        return []

    def shape(self, gen, p, focus):
        if focus:
            congest(gen, 0.5)
