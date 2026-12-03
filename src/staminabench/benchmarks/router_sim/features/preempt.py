"""Preemption (see engine/features/preempt.py)."""

from staminabench.benchmarks.router_sim.features.base import Event, FeatureDef, ParamChange

BIG_SIZES = (300, 400, 500, 600)  # long packets, so that urgent ones find them being sent


class PreemptDef(FeatureDef):
    NAME = "preempt"
    TITLE = "Preemption"
    ADDED = "A packet of priority 1 that enters a queue can now stop the sending of a less urgent packet"

    def sample_params(self, spec, rnd):
        return {"lower": rnd.choice(("LOWEST", "LOWER")), "resume": rnd.choice(("RESTART", "RESUME"))}

    def param_changes(self, spec, p, rnd):
        return [
            ParamChange("lower", "LOWER", "A packet of priority 1 now also stops the sending of a packet of "
                                          "priority 2")
            if p["lower"] == "LOWEST" else
            ParamChange("lower", "LOWEST", "A packet of priority 1 now stops only the sending of a packet of "
                                           "priority 3"),
            ParamChange("resume", "RESUME", "A stopped packet is now sent again with the remaining ticks that it "
                                            "had when it was stopped")
            if p["resume"] == "RESTART" else
            ParamChange("resume", "RESTART", "A stopped packet is now sent again from the start"),
        ]

    def resume_text(self, spec, p) -> str:
        if p["resume"] == "RESTART":
            return ("When a port begins to send a stopped packet again, it sends it from the start: its remaining "
                    "ticks are k, as for any packet (see Sending), and the ticks in which it was sent before it was "
                    "stopped are lost.")
        rate = ", whatever the rate of the port at that moment (see Port rates)" if spec.has("rates") else ""
        return ("When a port begins to send a stopped packet again, its remaining ticks are not k (see Sending): "
                "they are the remaining ticks that the port had when it stopped sending it" + rate + ". A packet "
                "that is stopped more than once keeps the remaining ticks of its last stop. For example, a packet "
                "that takes 4 ticks, that a port began to send at tick 2 and that is stopped in the forwarding step "
                "of tick 3, has 3 remaining ticks; when a port begins to send it again at tick 6, it is sent in the "
                "transmission step of tick 9.")

    def section(self, spec, p):
        if p["lower"] == "LOWEST":
            which, never = "of priority 3", "of priority 1 or 2"
        else:
            which, never = "of priority 2 or 3", "of priority 1"
        if spec.send_first:
            when = ("When the packet entered the queue in the forwarding step, the sending step of that tick came "
                    "before it, so the port begins its next packet at the earliest in the sending step of the next "
                    "tick.")
        else:
            when = ("When the packet entered the queue in the forwarding step, the port may begin its next packet "
                    "in the sending step of the same tick, which comes after the forwarding step.")
        parts = [
            f"When a packet of priority 1 enters the queue of a port that is `BUSY` and is sending a packet {which}, "
            "the port stops sending that packet, right after the `FORWARD` event of the packet that entered: the "
            "simulator writes `PREEMPT <port> <packet>`, with the stopped packet. The stopped packet is `QUEUED` "
            "again in the queue of the port, with the place in queue order that it had before the port began to "
            "send it, so that it comes before every packet that entered the queue after it. It keeps its out port, "
            "and its wait keeps its value and grows again in the tally steps in which it is queued. The port "
            f"becomes `IDLE`. A packet of priority 1 that enters the queue of a port that is sending a packet "
            f"{never} does not stop it, and a packet of priority 2 or 3 never stops a port. The stopped packet goes "
            "back into the queue even when the room of the queue is smaller than its size, and no packet is "
            "dropped for it: the room of the queue may then be below 0 until packets leave it.",
            when + " The port takes its next packet as any `IDLE` port does, and it may be the stopped packet "
            "again. " + self.resume_text(spec, p),
        ]
        if spec.has("pause"):
            parts[-1] += (" A port stops sending its packet whether it is paused or not; once `IDLE`, a paused port "
                          "begins a packet only as Pause frames says.")
        if spec.has("linkdown"):
            parts[-1] += (" A stopped packet is a queued packet like the others when its port goes `DOWN` (see Link "
                          "failures).")
        if spec.has("cutthrough"):
            parts[-1] += (" A stopped packet goes back into its queue without a `FORWARD` event, so it never cuts "
                          "through (see Cut-through): a port begins to send it again only in a sending step.")
            if p["resume"] == "RESUME" and spec.param("cutthrough", "extra"):
                parts[-1] += (" A packet that cut through is stopped like any other, and the remaining ticks that it "
                              "keeps are those that the port had, which count the extra tick of Cut-through.")
        if spec.has("gap"):
            parts[-1] += (" A port that stops sending a packet has not sent it, so no gap follows (see Gaps): the "
                          "port is `IDLE` at once.")
        if spec.has("drain"):
            parts[-1] += (" No packet enters the queue of a draining port (see Draining), so a draining port never "
                          "stops sending its packet.")
        return "\n\n".join(parts)

    def events(self, spec, p):
        return [Event("PREEMPT", "port, packet", "The port stopped sending the packet, which is queued again.")]

    def transmit_rules(self, spec, p):
        return ["A port may stop sending its packet before it is sent, when a packet of priority 1 enters its queue "
                "(see Preemption)."]

    def port_report_fields(self, spec, p):
        return ["`<preempted>` is the number of times that the port stopped sending a packet for a packet of "
                "priority 1"]

    def shape(self, gen, p, focus):
        if not focus:
            return
        for k in gen.packets:
            if gen.chance(0.3):
                k.prio, k.size = gen.rnd.choice((2, 3)), gen.rnd.choice(BIG_SIZES)
            elif gen.chance(0.4):
                k.prio = 1
