"""Pause frames (see engine/features/pause.py)."""

from staminabench.benchmarks.router_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.texts import and_list


class PauseDef(FeatureDef):
    NAME = "pause"
    TITLE = "Pause frames"
    ADDED = "A port can now be paused for some ticks with PAUSE commands"
    RESTRICTS_PORTS = True

    def sample_params(self, spec, rnd):
        return {"prios": rnd.choice(("ALL", "LOW")), "again": rnd.choice(("EXTEND", "RESET"))}

    def param_changes(self, spec, p, rnd):
        return [
            ParamChange("prios", "LOW", "A paused port now still sends packets of priority 1")
            if p["prios"] == "ALL" else
            ParamChange("prios", "ALL", "A paused port now sends no packet at all"),
            ParamChange("again", "RESET", "A PAUSE command for a paused port now starts the pause again from its "
                                          "own tick, even when that ends it earlier")
            if p["again"] == "EXTEND" else
            ParamChange("again", "EXTEND", "A PAUSE command for a paused port now ends the pause at the later of "
                                           "the two ends"),
        ]

    def again_text(self, p) -> str:
        if p["again"] == "EXTEND":
            return ("When it is paused at tick t, its pause end becomes the later of its pause end and t + `ticks`, "
                    "so that a PAUSE command never makes a pause shorter.")
        return ("When it is paused at tick t, its pause end becomes t + `ticks` too, even when that is earlier than "
                "its pause end: the pause starts again from tick t, and it may end earlier than it would have.")

    def prios_text(self, p) -> str:
        if p["prios"] == "ALL":
            return ("In the sending step of a tick at which a port is paused, the port begins no packet, whatever "
                    "its queue holds: the sending step passes it over.")
        return ("In the sending step of a tick at which a port is paused, the port begins no packet of priority 2 "
                "or 3: of its queued packets, it may send only those of priority 1, and it takes the first of them "
                "in the order in which it considers them (see Sending). A paused port whose queue holds no packet "
                "of priority 1 begins no packet.")

    def section(self, spec, p):
        down = " and the port is not `DOWN`" if spec.has("linkdown") else ""
        lacks = "When the router lacks the port, or the port is `DOWN`," if spec.has("linkdown") else \
            "When the router lacks the port,"
        parts = [
            "A port is paused at tick t when it has a pause end, a tick, and t is smaller than its pause end. At "
            "tick 0 no port has a pause end. A `PAUSE` command at tick t sets the pause end of the port that it "
            f"names, when the router has that port{down}. When the port is not paused at tick t, its pause end "
            "becomes t + `ticks`. " + self.again_text(p) + " The simulator writes `PAUSED <port> <end>`, with the "
            "new pause end of the port. The port is then paused from tick t up to the tick before its pause end. "
            f"{lacks} the command does nothing but write `PAUSE_FAILED <port>`, with the port of the command.",
            self.prios_text(p) + " A pause does not change the state of the port: a paused port that is `BUSY` goes "
            "on sending its packet, which is sent as usual, and a paused port receives packets, and packets enter "
            "its queue, as usual. The paused ticks of a port are the number of tally steps at whose tick it was "
            "paused.",
        ]
        if spec.has("linkdown"):
            parts[-1] += (" When a `DOWN` command takes the link of a port down, at its `LINK_DOWN` event, the "
                          "port loses its pause end: it is not paused from then on, also after its link comes back, "
                          "until a new PAUSE command pauses it.")
        if spec.has("sleep"):
            parts[-1] += (" A PAUSE command for a port that is `ASLEEP` or `WAKING` sets its pause end as for any "
                          "other port, and does not wake it.")
        others = [state for name, state in (("gap", "`GAP`"), ("drain", "`OFF`")) if spec.has(name)]
        if others:
            parts[-1] += (f" A PAUSE command for a port that is {and_list(others, 'or')} sets its pause end as for "
                          "any other port and does not change its state; the port begins no packet in that state "
                          "anyway, and its paused ticks grow as for any paused port.")
        if spec.has("cutthrough"):
            parts[-1] += (" The same holds in the forwarding step: a packet cuts through at a port while it is paused "
                          "only when its priority is 1 (see Cut-through)." if p["prios"] == "LOW" else
                          " The same holds in the forwarding step: no packet cuts through at a port while it is paused "
                          "(see Cut-through).")
        return "\n\n".join(parts)

    def commands(self, spec, p):
        return ["`PAUSE at=<tick> port=<port> ticks=<ticks>`: the port pauses for that many ticks (see Pause "
                "frames)."]

    def workload_notes(self, spec, p):
        return ["The `ticks` of a PAUSE command is 1 or more."]

    def events(self, spec, p):
        return [Event("PAUSED", "port, tick", "A PAUSE command paused the port until the tick, its new pause end."),
                Event("PAUSE_FAILED", "port", "A PAUSE command could not take effect.")]

    def send_rules(self, spec, p):
        if p["prios"] == "ALL":
            return ["A port that is paused begins no packet (see Pause frames)."]
        return ["A port that is paused may send only its packets of priority 1 (see Pause frames)."]

    def step_notes(self, spec, p):
        return {"TALLY": ["The paused ticks of every port that is paused at tick t grow by 1 (see Pause frames)."]}

    def port_report_fields(self, spec, p):
        return ["`<paused>` is its paused ticks"]

    def extra_commands(self, gen, p, focus):
        commands = []
        n = gen.rnd.randint(2, 4) if focus else gen.rnd.choice((0, 0, 1, 2))
        for _ in range(n):
            port = gen.port()
            tick = gen.rnd.randint(0, min(16, gen.end - 1))
            commands.append((tick, f"PAUSE at={tick} port={port} ticks={gen.rnd.randint(1, 6)}"))
            if gen.chance(0.5 if focus else 0.2):
                again = min(gen.end - 1, tick + gen.rnd.randint(0, 3))
                commands.append((again, f"PAUSE at={again} port={port} ticks={gen.rnd.randint(1, 4)}"))
        return commands
