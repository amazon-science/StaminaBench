"""Noisy links (see engine/features/noise.py)."""

from staminabench.benchmarks.router_sim.features.base import Event, FeatureDef, ParamChange


class NoiseDef(FeatureDef):
    NAME = "noise"
    TITLE = "Noisy links"
    ADDED = "The link of a port can now be noisy for some ticks, with NOISE commands, and lose the packets it sends"

    def sample_params(self, spec, rnd):
        return {"retry": rnd.choice(("RESEND", "DROP")), "tries": rnd.choice((1, 2)),
                "place": rnd.choice(("SAME", "LAST"))}

    def param_changes(self, spec, p, rnd):
        changes = [ParamChange("retry", "DROP" if p["retry"] == "RESEND" else "RESEND",
                               "A packet lost on a noisy link is now dropped at once" if p["retry"] == "RESEND"
                               else "A packet lost on a noisy link is now queued again and sent again")]
        if p["retry"] == "RESEND":
            tries = 3 - p["tries"]
            changes.append(ParamChange("tries", tries, f"A lost packet is now queued again at most "
                                                       f"{'once' if tries == 1 else 'twice'} instead of "
                                                       f"{'once' if tries == 2 else 'twice'}"))
            changes.append(ParamChange("place", "LAST" if p["place"] == "SAME" else "SAME",
                                       "A lost packet that is queued again now gets the last place in queue order"
                                       if p["place"] == "SAME" else
                                       "A lost packet that is queued again now keeps its place in queue order"))
        return changes

    def retry_text(self, spec, p) -> str:
        if p["retry"] == "DROP":
            return ("Right after the `LOST` event, the packet is dropped with the reason `ERROR`, and the port is "
                    "`IDLE`.")
        before = ("when the packet was never queued again after a loss before" if p["tries"] == 1 else
                  "when the packet was queued again after a loss fewer than 2 times before")
        place = ("with the place in queue order that it had before the port began to send it"
                 if p["place"] == "SAME" else
                 "with a new place in queue order, after every packet that is queued at that moment in any queue, as "
                 "if it entered its queue right then")
        times = "once" if p["tries"] == 1 else "twice"
        text = (f"Right after the `LOST` event, {before}, it is queued again in the queue of the port, {place}: it "
                "is `QUEUED` again, and the port is `IDLE`. It does not ask to enter the queue: it goes back whatever "
                "the room of the queue, no drop rule acts, and no `FORWARD` event is written. Otherwise the packet "
                "is dropped with the reason `ERROR`, and the port is `IDLE`. So a packet is queued again at most "
                f"{times}, and it is dropped when it is lost once more. A packet that is queued again is sent like "
                "any queued packet: when a port begins to send it again, it gets its remaining ticks as for any "
                "packet, and its wait grows again in the tally steps in which it is `QUEUED`.")
        if spec.has("aging"):
            text += (" A packet that is queued again keeps the wait that it had, so it may be dropped for its wait "
                     "like any queued packet (see Queue aging).")
        return text

    def section(self, spec, p):
        parts = [
            "Each port may have a last noisy tick; at tick 0 no port has one. A NOISE command at tick t with "
            "`ticks=k` names a port. When the router has that port, whatever the state of the port, the last noisy "
            "tick of the port becomes t + k, or stays as it is when it is already later than t + k, and the "
            "simulator writes `NOISY <port> <tick>` with the last noisy tick of the port. When the router lacks the "
            "port, the command does nothing but write `NOISE_FAILED <port>`, with the port of the command. The link "
            "of a port is noisy in the transmission step of tick t when the port has a last noisy tick and that "
            "tick is t or later. As the commands step comes after the transmission step, a NOISE command at tick t "
            "acts from the transmission step of tick t + 1 on.",
            "In the transmission step, when the remaining ticks of a `BUSY` port whose link is noisy reach 0, the "
            "port does not send its packet: the packet is lost on the link. The simulator writes `LOST <port> "
            "<packet>` instead of `SENT <port> <packet>`, at the same place in the step, the packet does not enter "
            "the state `SENT`, and the sent packets and bytes of the port in the report do not grow. "
            + self.retry_text(spec, p) + " Either way, the port may begin to send a packet in the sending step of "
            "the same tick.",
        ]
        if spec.has("linkdown"):
            parts.append("A port that is `DOWN` is not `BUSY`, so it loses no packet, but a NOISE command for it "
                         "sets its last noisy tick as for any port of the router (see Link failures).")
        return "\n\n".join(parts)

    def commands(self, spec, p):
        return ["`NOISE at=<tick> port=<port> ticks=<ticks>`: the link of the port is noisy in the transmission "
                "steps of the next `ticks` ticks (see Noisy links)."]

    def workload_notes(self, spec, p):
        return ["The `ticks` of a NOISE command is 1 or more."]

    def events(self, spec, p):
        return [Event("NOISY", "port, tick", "A NOISE command made the link of the port noisy up to the "
                                             "transmission step of that tick."),
                Event("NOISE_FAILED", "port", "A NOISE command named a port that the router lacks."),
                Event("LOST", "port, packet", "The port finished sending the packet on a noisy link, and the "
                                              "packet was lost.")]

    def drop_reasons(self, spec, p):
        if p["retry"] == "DROP":
            return [("ERROR", "it was lost on a noisy link (see Noisy links)")]
        return [("ERROR", "it was lost on a noisy link and may not be queued again (see Noisy links)")]

    def transmit_rules(self, spec, p):
        return ["A port whose link is noisy loses the packet that it finishes sending instead of sending it (see "
                "Noisy links)."]

    def port_report_fields(self, spec, p):
        return ["`<lost>` is the number of `LOST` events of the port"]

    def extra_commands(self, gen, p, focus):
        commands = []
        for _ in range(gen.rnd.randint(2, 4) if focus else gen.rnd.choice((0, 1, 1))):
            tick = gen.rnd.randint(0, min(16, gen.end - 1))
            commands.append((tick, f"NOISE at={tick} port={gen.port()} ticks={gen.rnd.choice((1, 2, 3, 4, 6))}"))
        return commands
