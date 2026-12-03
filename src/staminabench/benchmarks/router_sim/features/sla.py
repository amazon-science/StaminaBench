"""Service levels (see engine/features/sla.py)."""

from staminabench.benchmarks.router_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.texts import and_list, ticks_text, router_creates

TARGETS = {1: (2, 3, 4), 2: (4, 5, 6), 3: (6, 8, 10)}
LINE = "`SLA <prio> <met> <late> <dropped>`"


def changers(spec):
    """The sections whose rules change the priority of a packet after it was created."""
    titles = []
    if spec.has("police") and spec.param("police", "exceed") == "DEMOTE":
        titles.append("Policing")
    if spec.has("remark"):
        titles.append("Priority marking")
    if spec.has("boost"):
        titles.append("Priority aging")
    return titles


class SlaDef(FeatureDef):
    NAME = "sla"
    TITLE = "Service levels"
    ADDED = ("Packets now have delay targets by priority: a `LATE` event for a sent packet that missed its target, "
             "PORT fields with the packets that met their targets and the late ones, and a SLA line per priority")

    def sample_params(self, spec, rnd):
        params = {f"target{k}": rnd.choice(values) for k, values in TARGETS.items()}
        params.update({"start": rnd.choice(("CREATED", "QUEUED")), "side": rnd.choice(("OUT", "IN"))})
        return params

    def param_changes(self, spec, p, rnd):
        start = "QUEUED" if p["start"] == "CREATED" else "CREATED"
        side = "IN" if p["side"] == "OUT" else "OUT"
        changes = [
            ParamChange("start", start,
                        "The delay of a sent packet is now counted from the tick at which it first entered a queue, "
                        "instead of the tick at which it was created" if start == "QUEUED" else
                        "The delay of a sent packet is now counted from the tick at which it was created, instead of "
                        "the tick at which it first entered a queue"),
            ParamChange("side", side,
                        "The service level fields of a PORT line now count the sent packets that arrived on the port, "
                        "instead of the packets that the port sent" if side == "IN" else
                        "The service level fields of a PORT line now count the packets that the port sent, instead "
                        "of the sent packets that arrived on the port"),
        ]
        for k, values in TARGETS.items():
            value = rnd.choice([v for v in values if v != p[f"target{k}"]])
            changes.append(ParamChange(f"target{k}", value, f"The delay target of priority {k} is now "
                                                            f"{ticks_text(value)} instead of {p[f'target{k}']}"))
        return changes

    def start_text(self, spec, p) -> str:
        if p["start"] == "CREATED":
            return ("Its start tick is the tick at which it was created, the `at` of its command for a packet of a "
                    "PACKET command, so that the ticks in which it waited in the ingress queue count.")
        text = ("Its start tick is the tick at which it first entered a queue, the tick of its first `FORWARD` event, "
                "so that the ticks in which it waited in the ingress queue do not count.")
        again = ["Preemption"] if spec.has("preempt") else []
        if spec.has("noise") and spec.param("noise", "retry") == "RESEND":
            again.append("Noisy links")
        if again:
            text += (" A packet that a port stopped sending and that was queued again keeps that start tick (see "
                     + and_list(again) + ").")
        return text

    def side_text(self, spec, p) -> str:
        if p["side"] == "OUT":
            return ("The met packets of a port are the packets that met their targets and that the port sent, those "
                    "whose `SENT` event names the port, and its late packets the late packets that it sent.")
        return ("The met packets of a port are the packets that met their targets and whose in port is the port, "
                "whichever port sent them, and its late packets the late packets whose in port is the port."
                + (" A packet that the router created has the in port that its section gives it."
                   if router_creates(spec) else ""))

    def section(self, spec, p):
        targets = and_list([f"{ticks_text(p[f'target{k}'])} for priority {k}" for k in (1, 2, 3)])
        moved = changers(spec)
        changed = (" The priority of a packet may change after it was created (see " + and_list(moved) + "): only "
                   "its priority at the moment of the event counts." if moved else "")
        lost = (" A packet that a port loses on a noisy link has no `SENT` event then (see Noisy links): it counts "
                "only if a port sends it later." if spec.has("noise") else "")
        copy = (", such as the `COPY` event of a copy of the packet and the events of that copy (see Port mirroring)"
                if spec.has("mirror") and spec.param("mirror", "when") == "SENT" else "")
        return "\n\n".join([
            f"Each priority has a delay target, a number of ticks: {targets}. When a port sends a packet, in the "
            "transmission step, the delay of the packet is the tick of its `SENT` event minus its start tick. "
            + self.start_text(spec, p) + " The target of the packet is the target of its priority at the moment of its `SENT` event. The packet met its target "
            "when its delay is at most its target, and it is late when its delay is larger than its target." + changed
            + lost,
            "Right after the `SENT` event of a late packet, and after the events that the rules of other sections "
            f"write right after that `SENT` event{copy}, the simulator writes `LATE <packet> <delay>`, with the "
            "packet and its delay. A packet that met its target gets no event."
            + (" When the late packet is the lead of a train (see Coalescing), its `LATE` event comes right after "
               "its own `SENT` event and the events that the rules of other sections write right after it, before "
               "the `SENT` events of the followers." if spec.has("coalesce") else ""),
            self.side_text(spec, p) + " For each priority, met is the number of sent packets that met their targets and "
            "late the number of late packets, each with that priority at its `SENT` event, and dropped is the number "
            "of packets that were dropped with that priority at their `DROP` event, whatever the reason and the step "
            "of the drop. A packet that is in any other state at the end counts in none of them.",
            f"The report has three lines {LINE}, one for each priority, in the order 1, 2, 3, with the priority and "
            "its counts.",
        ])

    def events(self, spec, p):
        return [Event("LATE", "packet, delay", "The port sent the packet later than its delay target allows; the "
                                               "delay is its delay (see Service levels).")]

    def transmit_rules(self, spec, p):
        return ["A packet that a port sends later than its delay target allows gets a `LATE` event (see Service "
                "levels)."]

    def port_report_fields(self, spec, p):
        return ["`<slamet>` is the number of met packets of the port (see Service levels)",
                "`<slalate>` is the number of late packets of the port (see Service levels)"]

    def report_lines(self, spec, p):
        return [f"The service level lines {LINE}, for the priorities 1, 2 and 3 in this order (see Service levels)."]
