"""Port mirroring (see engine/features/mirror.py)."""

from staminabench.benchmarks.router_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.texts import and_list

WHENS = ("ARRIVE", "SEND", "SENT")
WHAT = {"ARRIVE": "the packets that arrive on them", "SEND": "the packets that they begin to send",
        "SENT": "the packets that they send"}
COPIED = {"ARRIVE": "packets that arrived on the port", "SEND": "packets that the port began to send",
          "SENT": "packets that the port sent"}


class MirrorDef(FeatureDef):
    NAME = "mirror"
    TITLE = "Port mirroring"
    ADDED = "A port can now have a mirror port that gets copies of its packets, with MIRROR commands"

    def sample_params(self, spec, rnd):
        return {"when": rnd.choice(WHENS), "prio": rnd.choice(("LOW", "SAME"))}

    def param_changes(self, spec, p, rnd):
        when = rnd.choice([w for w in WHENS if w != p["when"]])
        prio = "SAME" if p["prio"] == "LOW" else "LOW"
        return [
            ParamChange("when", when, f"Mirror ports now get copies of {WHAT[when]} instead of {WHAT[p['when']]}"),
            ParamChange("prio", prio, "Copies now have the priority of the packet that they copy" if prio == "SAME"
                        else "Copies now have priority 3, whatever the priority of the packet that they copy"),
        ]

    def when_text(self, spec, p) -> str:
        if p["when"] == "ARRIVE":
            down = (" A packet that arrives on a port that is `DOWN` is dropped right after its `ARRIVE` event, so it "
                    "is not copied." if spec.has("linkdown") else "")
            return ("When a packet arrives on a port that has a mirror port, the router copies it in the commands "
                    "step, after its `ARRIVE` event and after the rules of the sections above this one that act right "
                    "after an `ARRIVE` event. A packet that is dropped right after its `ARRIVE` event is not "
                    f"copied.{down} The copy enters the queue of the mirror port, or is dropped, before the "
                    "next command takes effect, and the mirror port can send it in the sending step of the same "
                    "tick.")
        if p["when"] == "SEND":
            cut = (" When a packet cuts through (see Cut-through), its port begins to send it in the forwarding step, "
                   "and the copy is made there." if spec.has("cutthrough") else "")
            again = [text for name, text in (("preempt", "a preemption stopped it (see Preemption)"),
                                             ("noise", "it was lost on its link and queued again (see Noisy links)"))
                     if spec.has(name) and (name != "noise" or spec.param("noise", "retry") == "RESEND")]
            if again:
                cut += (f" A packet that a port begins to send again, because {and_list(again, 'or')}, is copied each "
                        "time a port begins to send it, and each copy is a new packet.")
            return ("When a port that has a mirror port begins to send a packet, the router copies the packet right "
                    "after the `SEND` event and the rules of the sections above this one on a port that begins to "
                    "send a packet. This happens each time the port begins to send a packet, in whichever "
                    f"step it does so.{cut} When the copy enters the queue of its mirror port in the sending step "
                    "before that step reaches the mirror port, as when the mirror port comes after the port in "
                    + ("the order in which the sending step takes the ports (see Port order)" if spec.has("portprio")
                       else "port order")
                    + ", the mirror port can begin to send the copy in the same step when it is `IDLE`.")
        lost = ""
        if spec.has("noise"):
            lost = (" A packet that a port loses on its link has a `LOST` event and no `SENT` event (see Noisy links), "
                    "so it is not copied then" + (": a lost packet that is queued again is copied only when a port "
                                                   "sends it later." if spec.param("noise", "retry") == "RESEND"
                                                   else "."))
        return ("When a port that has a mirror port sends a packet, in the transmission step, the router copies the "
                "packet right after the `SENT` event and the rules of the sections above this one on a port that "
                "sends a packet, before the transmission step goes on with the next port. A "
                "packet that is dropped while a port is sending it is not copied. The mirror port can send the "
                "copy in the sending step of the same tick." + lost)

    def section(self, spec, p):
        prio = "priority 3" if p["prio"] == "LOW" else "the priority of the packet"
        notes = []
        if spec.has("linkdown"):
            notes.append("The mirror port can be `DOWN`: the copy then asks to enter its queue as usual and stays "
                         "there until the port is `IDLE` again, unless it is dropped.")
        if spec.has("ttl"):
            notes.append("A copy has no ttl.")
        if spec.has("fragment"):
            notes.append("A copy that is larger than the MTU of its mirror port is split like any packet (see "
                         "Fragmentation).")
        if p["when"] == "ARRIVE":
            notes.append("The packets that the router creates do not arrive on a port, so they are never copied.")
        else:
            if spec.has("multicast"):
                notes.append("A replica (see Groups) is not a copy: it is copied like any other packet.")
            if spec.has("fragment"):
                notes.append("The fragments of a copy are not copies: they are copied like any other packet.")
        return "\n\n".join([
            "A port can have a mirror port, another port of the router. At tick 0 no port has one. When a `MIRROR` "
            "command takes effect and the router has both of its ports, whatever their states: when `to` is not "
            "`from`, port `from` gets the port `to` as its mirror port, in place of the mirror port that it had, if "
            "any, and the simulator writes `MIRROR_SET <from> <to>`; when `to` is `from`, port `from` has no mirror "
            "port from then on, whether it had one or not, and the simulator writes `MIRROR_OFF <from>`. When the "
            "router lacks `from` or `to`, the command changes nothing, and the simulator writes `MIRROR_FAILED "
            "<from> <to>`, with the two ports of the command. A port can be the mirror port of several ports, and a "
            "mirror port can have a mirror port of its own.",
            self.when_text(spec, p),
            " ".join([
                "To copy a packet, the router creates a new packet, the copy, with the next number, with the in port, "
                "the source address, the destination address and the size that the packet has at that moment, and "
                f"with {prio}. The simulator writes `COPY <copy> <packet>`. No `ARRIVE` event is written for a copy, "
                "and it does not count as a packet that arrived on a port. A copy does not wait in the ingress "
                "queue, takes no route and makes no route's hits grow: right after the `COPY` event, it asks to "
                "enter the queue of the mirror port, which is its out port (see Queues), and it may be dropped "
                "there like any packet. Once it is queued, a copy is a packet like any other, but a copy is never "
                "copied."] + notes),
        ])

    def commands(self, spec, p):
        return ["`MIRROR at=<tick> from=<port> to=<port>`: port `from` gets the mirror port `to`, or no mirror port "
                "when `to` is `from` (see Port mirroring)."]

    def events(self, spec, p):
        return [Event("MIRROR_SET", "port, port", "A MIRROR command gave the first port the second one as its mirror "
                                                  "port."),
                Event("MIRROR_OFF", "port", "A MIRROR command left the port with no mirror port."),
                Event("MIRROR_FAILED", "port, port", "A MIRROR command named a port that the router lacks."),
                Event("COPY", "packet, packet", "The router created the first packet as a copy of the second one.")]

    def packet_rules(self, spec, p):
        if p["when"] == "ARRIVE":
            return ["A packet that arrives on a port that has a mirror port is copied, and the router creates the copy "
                    "as a new packet (see Port mirroring)."]
        return ["The router also creates packets as copies of packets that ports send (see Port mirroring)."]

    def transmit_rules(self, spec, p):
        if p["when"] == "SEND":
            return ["When a port that has a mirror port begins to send a packet, the packet is copied (see Port "
                    "mirroring)."]
        if p["when"] == "SENT":
            return ["When a port that has a mirror port sends a packet, the packet is copied (see Port mirroring)."]
        return []

    def port_report_fields(self, spec, p):
        return [f"`<copies>` is the number of copies made of {COPIED[p['when']]}"]

    def extra_commands(self, gen, p, focus):
        commands = []
        n = gen.rnd.randint(1, 3) if focus else gen.rnd.choice((0, 1, 1))
        for _ in range(n):
            tick = 0 if gen.chance(0.5) else gen.rnd.randint(0, 12)
            source = gen.port()
            commands.append((tick, f"MIRROR at={tick} from={source} to={gen.port()}"))
            if gen.chance(0.25):
                stop = min(gen.end - 1, tick + gen.rnd.randint(2, 10))
                commands.append((stop, f"MIRROR at={stop} from={source} to={source}"))
        return commands
