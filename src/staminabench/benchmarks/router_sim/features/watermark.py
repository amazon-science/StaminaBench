"""Queue watermarks (see engine/features/watermark.py)."""

from staminabench.benchmarks.router_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.texts import and_list


class WatermarkDef(FeatureDef):
    NAME = "watermark"
    TITLE = "Queue watermarks"
    ADDED = ("The queues of the ports now have watermarks: a `PEAK` event when a queue reaches a new peak, and "
             "the PORT lines of the report give the peak of the queue of the port and when it was reached")

    def sample_params(self, spec, rnd):
        return {"at": rnd.choice(("ENTER", "TALLY")), "ties": rnd.choice(("FIRST", "LAST"))}

    def param_changes(self, spec, p, rnd):
        at = "TALLY" if p["at"] == "ENTER" else "ENTER"
        ties = "LAST" if p["ties"] == "FIRST" else "FIRST"
        return [
            ParamChange("at", at,
                        "The queues are now measured for their watermarks at the end of every tally step, instead "
                        "of each time a packet enters a queue" if at == "TALLY" else
                        "The queues are now measured for their watermarks each time a packet enters a queue, "
                        "instead of at the end of every tally step"),
            ParamChange("ties", ties,
                        f"The peak tick of a port is now the tick of the {ties.lower()} measure that gave its peak, "
                        f"instead of the {p['ties'].lower()}"),
        ]

    def measure_text(self, spec, p) -> str:
        if p["at"] == "ENTER":
            text = ("Each time a packet enters the queue of a port, the simulator measures that queue once the "
                    "entering is over: after the `FORWARD` event of the packet, and after the rules of the other "
                    "sections that act when a packet enters a queue, if any, with their events. Only these moments "
                    "give measures: a queue is not measured when packets leave it, by being sent or dropped.")
            if spec.has("preempt"):
                text += (" When the packet that entered makes the port stop sending a packet (see Preemption), the "
                         "stopped packet is back in the queue when the queue is measured, so its bytes count.")
            if spec.has("cutthrough"):
                text += (" A packet that cuts through (see Cut-through) has left the queue when the queue is measured, "
                         "so its bytes do not count, and a queue that it left empty is not measured.")
            back = [words for name, words in (("preempt", "stopped by a preemption"),
                                              ("noise", "lost on its link and queued again (see Noisy links)"))
                    if spec.has(name) and (name != "noise" or spec.param("noise", "retry") == "RESEND")]
            if back:
                text += (f" A packet that goes back into its queue, {and_list(back, 'or')}, does not enter it, so it "
                         "gives no measure of its own.")
            return text
        text = ("At the end of every tally step, after the other rules of that step, the simulator measures the queue "
                "of every port of the router, one port after another in port order, whatever the state of the port.")
        if spec.has("linkdown"):
            text += " The queue of a port that is `DOWN` is measured too (see Link failures)."
        if spec.has("aging"):
            text += (" The packets that the tally step drops for their wait (see Queue aging) are dropped before the "
                     "queues are measured, so their bytes do not count.")
        return text

    def section(self, spec, p):
        if p["ties"] == "FIRST":
            tie = ("its peak tick is the tick of the first of those measures that gave the peak. A later measure that "
                   "gives as many bytes as the peak changes nothing")
        else:
            tie = ("its peak tick is the tick of the last of those measures that gave the peak. A later measure that "
                   "gives as many bytes as the peak makes its tick the peak tick, and writes no event")
        return "\n\n".join([
            "The queue watermarks give, for every port, the largest bytes that its queue held when it was measured, "
            "and when. " + self.measure_text(spec, p) + " A queue that holds no packet at such a moment is not "
            "measured, and otherwise the measure is the bytes of the queue at that moment. A packet that a port is "
            "sending is not in its queue, so its bytes do not count in a measure.",
            "The peak of a port is the largest of the measures of its queue, and " + tie + ". When a measure gives "
            "more bytes than every earlier measure of the queue, which is always so for its first measure, the "
            "queue reaches a new peak: right after the measure, the simulator writes `PEAK <port> <bytes>`, with "
            "the port and the bytes measured. When the queue of a port was never measured, its peak and its peak "
            "tick are both `-`.",
        ])

    def events(self, spec, p):
        return [Event("PEAK", "port, bytes",
                      "The queue of the port reached a new peak of the bytes given (see Queue watermarks).")]

    def step_notes(self, spec, p):
        if p["at"] == "TALLY":
            return {"TALLY": ["Then the queues are measured for their watermarks (see Queue watermarks)."]}
        return {}

    def port_report_fields(self, spec, p):
        return ["`<peak>` is the peak of the port, or `-` (see Queue watermarks)",
                "`<peaktick>` is the peak tick of the port, or `-` (see Queue watermarks)"]
