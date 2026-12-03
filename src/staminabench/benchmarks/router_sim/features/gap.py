"""Inter-packet gaps (see engine/features/gap.py)."""

from staminabench.benchmarks.router_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.texts import ticks_text


class GapDef(FeatureDef):
    NAME = "gap"
    TITLE = "Gaps"
    ADDED = "A port now waits a gap of some ticks after it sends a packet before it begins the next one"

    def sample_params(self, spec, rnd):
        return {"gap": rnd.choice((1, 2)), "small": rnd.choice(("EXEMPT", "ALL"))}

    def param_changes(self, spec, p, rnd):
        gap = 3 - p["gap"]
        return [
            ParamChange("gap", gap, f"The gap of a port after a packet now lasts {ticks_text(gap)} instead of "
                                    f"{ticks_text(p['gap'])}"),
            ParamChange("small", "ALL" if p["small"] == "EXEMPT" else "EXEMPT",
                        "Packets of 100 bytes or less now need a gap after them too" if p["small"] == "EXEMPT"
                        else "Packets of 100 bytes or less now need no gap after them"),
        ]

    def section(self, spec, p):
        g = p["gap"]
        if p["small"] == "EXEMPT":
            which = ("When a port sends a packet of more than 100 bytes in the transmission step of tick t, right "
                     "after the `SENT` event")
            small = (" A packet of 100 bytes or less needs no gap: the port that sends it is `IDLE` right after the "
                     "`SENT` event, as usual.")
        else:
            which = ("When a port sends a packet in the transmission step of tick t, whatever the size of the "
                     "packet, right after the `SENT` event")
            small = ""
        parts = [
            f"{which}, the port enters the state `GAP` instead of `IDLE`, and its gap ends at tick t + {g}.{small} "
            "A port that is `GAP` begins no packet: it is not `IDLE`, so the sending step passes it over. Packets "
            "still enter its queue, and its queue keeps them. The busy ticks of a port do not grow while it is "
            "`GAP`.",
            "At the start of the transmission step of every tick, before the remaining ticks of any port go down, "
            "every port that is `GAP` and whose gap ends at that tick becomes `IDLE`. No event is written. A port "
            "has one gap at most: when it enters the state `GAP`, its new gap end replaces the one before. So a port "
            f"that sends a packet at tick t and enters the state `GAP` may begin to send its next packet at tick "
            f"t + {g} at the earliest"
            + (", unless a `DOWN` command and then an `UP` command make it `IDLE` before its gap ends (see below)."
               if spec.has("linkdown") else "."),
        ]
        if spec.has("noise"):
            parts.append("A packet that a port loses on its link (see Noisy links) is not sent, so no gap follows "
                         "it: the port does not enter the state `GAP`.")
        if spec.has("linkdown"):
            parts.append("A `DOWN` command for a port that is `GAP` takes its link down as for an `IDLE` port (see "
                         "Link failures): the port is `DOWN`, and it stays `DOWN` when its gap ends. An `UP` "
                         "command makes it `IDLE`, even before its gap would have ended.")
        return "\n\n".join(parts)

    def port_states(self, spec, p):
        return [("GAP", "it waits for the end of its gap after sending a packet (see Gaps)")]

    def transmit_rules(self, spec, p):
        return ["A port that sends a packet may enter the state `GAP` instead of `IDLE` (see Gaps)."]

    def step_notes(self, spec, p):
        return {"TRANSMISSION": ["First, the gaps that end at tick t end (see Gaps)."]}

    def port_report_fields(self, spec, p):
        return ["`<gap>` is the number of tally steps in which the port was `GAP`"]
