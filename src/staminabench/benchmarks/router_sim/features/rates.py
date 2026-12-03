"""Port rates (see engine/features/rates.py)."""

from staminabench.benchmarks.router_sim.features.base import Event, FeatureDef, ParamChange

RATE_VALUES = (50, 80, 100, 150, 200, 300)


class RatesDef(FeatureDef):
    NAME = "rates"
    TITLE = "Port rates"
    ADDED = "The rate of each port can now be set with RATE commands"

    def sample_params(self, spec, rnd):
        return {"busy": rnd.choice(("KEEP", "REDO"))}

    def param_changes(self, spec, p, rnd):
        if p["busy"] == "KEEP":
            return [ParamChange("busy", "REDO", "A RATE command for a busy port now computes its remaining ticks "
                                                "again from the bytes that it has still to send")]
        return [ParamChange("busy", "KEEP", "A RATE command for a busy port now keeps its remaining ticks")]

    def busy_text(self, spec, p) -> str:
        if p["busy"] == "KEEP":
            return ("A RATE command for a port that is `BUSY` does not change its remaining ticks: the packet that it "
                    "is sending is sent as planned, and the new rate counts from the next packet that it begins to "
                    "send.")
        text = ("When a RATE command sets the rate of a port that is `BUSY`, its remaining ticks are computed again, "
                "right after the `RATE_SET` event: they become b divided by the new rate, rounded up, where b is the "
                "number of bytes of its packet that the port has still to send: the size of the packet minus the "
                "bytes of it that the port sent so far, but at least 1. The bytes that the port sent of its packet "
                "are counted from the `SEND` event of the packet: in each later transmission step in which the "
                "remaining ticks of the port go down by 1, the port sends as many bytes of the packet as its rate in "
                "that step. A RATE command at tick t takes effect after the transmission step of tick t, so that "
                "step counts. For example, a port with the rate 100 that "
                "begins to send a packet of 500 bytes at tick 3 has sent 200 bytes of it after the transmission "
                "step of tick 5; a RATE command at tick 5 that sets its rate to 150 gives it 300 divided by 150, so "
                "2 remaining ticks, and the packet is sent in the transmission step of tick 7.")
        if spec.has("preempt"):
            text += (" For a packet that a preemption stopped, only the transmission steps after its last `SEND` "
                     "event count: the bytes that it sent before it was stopped do not count, whatever its "
                     "remaining ticks (see Preemption).")
        return text

    def section(self, spec, p):
        text = ("Each port has a rate, the number of bytes that it sends per tick. At tick 0 the rate of every port "
                f"is {spec.rate}. A `RATE` command sets the rate of the port that it names to `bytes`, when the "
                "router has that port, whatever the state of the port: the simulator writes `RATE_SET <port> "
                "<bytes>`. When the router lacks the port, the command does nothing but write `RATE_FAILED <port>`, "
                "with the port of the command. When a port begins to send a packet, k, its remaining ticks (see "
                "Sending), is the size of the packet divided by the rate of the port at that moment, rounded up.")
        if spec.has("linkdown"):
            text += (" A RATE command for a port that is `DOWN` sets its rate as for any port, and the rate stays "
                     "when its link comes back.")
        return "\n\n".join([text, self.busy_text(spec, p)])

    def commands(self, spec, p):
        return ["`RATE at=<tick> port=<port> bytes=<bytes>`: the port now sends that many bytes per tick (see Port "
                "rates)."]

    def workload_notes(self, spec, p):
        return ["The `bytes` of a RATE command is 1 or more."]

    def events(self, spec, p):
        return [Event("RATE_SET", "port, bytes", "A RATE command set the rate of the port to that many bytes per "
                                                 "tick."),
                Event("RATE_FAILED", "port", "A RATE command named a port that the router lacks.")]

    def transmit_rules(self, spec, p):
        redo = (", and a RATE command can change the remaining ticks of a `BUSY` port" if p["busy"] == "REDO"
                else "")
        return [f"Once a RATE command has set the rate of a port, k is computed with the rate of the port instead "
                f"of {spec.rate}{redo} (see Port rates)."]

    def port_report_fields(self, spec, p):
        return ["`<rate>` is the rate of the port at the end"]

    def extra_commands(self, gen, p, focus):
        commands = []
        n = gen.rnd.randint(2, 4) if focus else gen.rnd.choice((0, 1, 1, 2))
        for _ in range(n):
            tick = gen.rnd.randint(0, min(16, gen.end - 1))
            commands.append((tick, f"RATE at={tick} port={gen.port()} bytes={gen.rnd.choice(RATE_VALUES)}"))
        return commands
