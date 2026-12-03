"""Time slots (see engine/features/slots.py)."""

from staminabench.benchmarks.router_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.texts import and_list

CYCLES = ("ROUND", "EVEN", "SPLIT")
CYCLE_SUMMARIES = {
    "ROUND": "The slots now belong to the ports in turn, one port per slot",
    "EVEN": "The slots now belong to every port when they are even and to P1 alone when they are odd",
    "SPLIT": "The slots now belong to the ports with an odd number when they are even and to the others when they are "
             "odd",
}


class SlotsDef(FeatureDef):
    NAME = "slots"
    TITLE = "Time slots"
    ADDED = "A port may now begin to send packets only at the ticks of its time slots"
    RESTRICTS_PORTS = True

    def sample_params(self, spec, rnd):
        return {"cycle": rnd.choice(CYCLES), "width": rnd.choice((1, 2))}

    def param_changes(self, spec, p, rnd):
        cycle = rnd.choice([c for c in CYCLES if c != p["cycle"]])
        width = 3 - p["width"]
        return [
            ParamChange("cycle", cycle, CYCLE_SUMMARIES[cycle]),
            ParamChange("width", width, f"A time slot now lasts {width} {'tick' if width == 1 else 'ticks'} instead "
                                        f"of {p['width']}"),
        ]

    def width_text(self, p) -> str:
        if p["width"] == 1:
            return "The ticks are cut into slots of 1 tick: slot s is tick s, for s = 0, 1, 2 and so on."
        return ("The ticks are cut into slots of 2 ticks from tick 0: slot s holds the ticks 2 × s and 2 × s + 1, for "
                "s = 0, 1, 2 and so on, so that tick t is in slot t divided by 2, rounded down.")

    def cycle_text(self, spec, p) -> str:
        names = list(spec.port_names())
        n = len(names)
        if p["cycle"] == "ROUND":
            turns = ", ".join(f"slot {k} to {names[k]}" for k in range(n))
            return (f"The slots belong to the ports in turn, one port per slot: slot s belongs to the port whose "
                    f"place in port order is the remainder of s divided by {n}, plus 1. So {turns}, slot {n} to "
                    f"{names[0]} again, and so on.")
        if p["cycle"] == "EVEN":
            return ("A slot s is even when s is even and odd otherwise. An even slot belongs to every port of the "
                    "router, and an odd slot belongs to P1 alone.")
        odd = [x for x in names if int(x[1]) % 2 == 1]
        even = [x for x in names if int(x[1]) % 2 == 0]
        return ("A slot s is even when s is even and odd otherwise. An even slot belongs to the ports whose number is "
                f"odd, {and_list(odd)}, and an odd slot belongs to the ports whose number is even, {and_list(even)}.")

    def section(self, spec, p):
        cut = (" The same holds in the forwarding step: no packet cuts through at a port at a tick that does not "
               "belong to it (see Cut-through)." if spec.has("cutthrough") else "")
        through = (" A packet that cuts through in the forwarding step (see Cut-through) does not count as a packet "
                   "that the port began in the sending step." if spec.has("cutthrough") else "")
        parts = [
            self.width_text(p) + " " + self.cycle_text(spec, p) + " A tick belongs to a port when the slot that holds "
            "it belongs to the port.",
            "A port may begin to send a packet only at the ticks that belong to it. In the sending step of any other "
            "tick, the sending step passes the port over, whatever its state and its queue: it takes no packet and "
            "begins no packet in that step, so nothing that happens when a port takes or begins to send a packet "
            f"happens for it.{cut} A port that is `BUSY` at a tick that does not belong to it goes on sending its "
            "packet, which is sent as usual, and packets enter its queue as usual.",
            "At the end of the sending step of a tick that belongs to a port, after every port took its turn, the "
            "tick is unused by the port when the port began no packet in that sending step and its queue holds a "
            "packet at that moment, whatever the state of the port and whatever kept it from beginning a packet. "
            f"The unused ticks of a port are the number of ticks that it left unused.{through}",
        ]
        if spec.has("lag"):
            parts[-1] += (" A port of a bundle takes packets of the queue of its partner only at the ticks that belong "
                          "to it, whether or not they belong to its partner, and a packet of its queue may be sent by "
                          "its partner at a tick that belongs to the partner (see Link bundles). For its unused ticks, "
                          "the queue that must hold a packet is its own queue, whatever the queue of its partner "
                          "holds.")
        return "\n\n".join(parts)

    def send_rules(self, spec, p):
        return ["A port may begin to send a packet only at the ticks of its time slots (see Time slots)."]

    def step_notes(self, spec, p):
        return {"SENDING": ["At its end, the ports that left their tick unused are counted (see Time slots)."]}

    def port_report_fields(self, spec, p):
        return ["`<unused>` is the number of ticks that the port left unused (see Time slots)"]
