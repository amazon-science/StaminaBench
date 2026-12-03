"""Shaping (see engine/features/shaper.py)."""

from staminabench.benchmarks.router_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.features.budget import credit_and_budget
from staminabench.benchmarks.router_sim.texts import and_list, quoted

BURSTS = (500, 600, 700, 800)
FILLS = (25, 50, 75)


class ShaperDef(FeatureDef):
    NAME = "shaper"
    TITLE = "Shaping"
    ADDED = "Each port now has a send credit, counted in bytes, that limits the packets that it begins to send"
    RESTRICTS_PORTS = True

    def sample_params(self, spec, rnd):
        return {"burst": rnd.choice(BURSTS), "fill": rnd.choice(FILLS), "skip": rnd.choice(("HOLD", "SKIP"))}

    def param_changes(self, spec, p, rnd):
        burst = rnd.choice([v for v in BURSTS if v != p["burst"]])
        fill = rnd.choice([v for v in FILLS if v != p["fill"]])
        return [
            ParamChange("skip", "SKIP", "A port whose first packet is larger than its send credit now sends the "
                                        "first packet that fits")
            if p["skip"] == "HOLD" else
            ParamChange("skip", "HOLD", "A port whose first packet is larger than its send credit now sends nothing "
                                        "in that sending step"),
            ParamChange("burst", burst, f"The send credit of a port is now at most {burst} bytes instead of "
                                        f"{p['burst']}"),
            ParamChange("fill", fill, f"The send credit of a port now grows by {fill} bytes per sending step "
                                      f"instead of {p['fill']}"),
        ]

    def states_text(self, spec) -> str:
        states = ["`BUSY`"] + (["`DOWN`"] if spec.has("linkdown") else []) + (
            quoted(("ASLEEP", "WAKING")) if spec.has("sleep") else [])
        return f"whatever the state of the port, also when it is {and_list(states, 'or')}"

    def skip_text(self, p) -> str:
        if p["skip"] == "HOLD":
            return ("In the sending step, a port that is `IDLE` and that the rules of the other sections let send "
                    "takes its packet as the Sending section says: of its queued packets that the rules of the other "
                    "sections let it send, the first in the order in which it considers them. When the size of that "
                    "packet is at most the credit of the port, the port begins to send it. Otherwise the port is "
                    "held: it begins no packet in this step, and it does not look for another packet that would "
                    "fit. The packet stays queued; the port begins to send it in a later sending step once its "
                    "credit is at least its size, unless another packet comes first by then.")
        return ("In the sending step, a port that is `IDLE` and that the rules of the other sections let send passes "
                "over the queued packets whose size is larger than its credit: of its queued packets that the rules "
                "of the other sections let it send and whose size is at most its credit, it takes the first in the "
                "order in which it considers them, and begins to send it. When the rules of the other sections let "
                "it send one or more of its queued packets, but the size of each of them is larger than its credit, "
                "the port is held: it begins no packet in this step.")

    def section(self, spec, p):
        burst, fill = p["burst"], p["fill"]
        parts = [
            f"Each port has a send credit, its credit for short, a number of bytes. At tick 0 the credit of every "
            f"port is {burst}. At the start of every sending step, before any port begins to send a packet, the "
            f"credit of every port grows by {fill}, {self.states_text(spec)}, but a credit is never more than "
            f"{burst}: when it would be more, it is {burst}. When a port begins to send a packet, at its `SEND` "
            "event, its credit goes down by the size of the packet. A port may begin to send a packet only when its "
            "credit is at least the size of the packet, so its credit is never below 0, and a packet larger than "
            f"{burst} bytes is never sent.",
            self.skip_text(p) + " The held steps of a port are the number of sending steps in which it was held.",
        ]
        if spec.has("pause"):
            if spec.param("pause", "prios") == "ALL":
                parts[-1] += (" A port that is paused begins no packet whatever its credit, and it is not held "
                              "(see Pause frames).")
            else:
                parts[-1] += (" Of the queued packets of a port that is paused, the rules of the other sections let "
                              "it send only those of priority 1 (see Pause frames).")
        if spec.has("preempt"):
            parts[-1] += (" Each time a port begins to send a packet that a preemption stopped (see Preemption), its "
                          "credit goes down by the whole size of the packet again, and the credit that the packet "
                          "took before is not given back.")
        if spec.has("budget"):
            parts[-1] += " " + credit_and_budget(spec)
        return "\n\n".join(parts)

    def send_rules(self, spec, p):
        if p["skip"] == "HOLD":
            return ["A port whose credit is smaller than the size of the packet that it takes begins no packet in "
                    "that step (see Shaping)."]
        return ["A port may send only the packets whose size is at most its credit (see Shaping)."]

    def step_notes(self, spec, p):
        return {"SENDING": ["First, the credit of every port grows (see Shaping)."]}

    def port_report_fields(self, spec, p):
        return ["`<credit>` is the credit of the port at the end",
                "`<held>` is its held steps, the number of sending steps in which it was held"]

    def shape(self, gen, p, focus):
        """In focus, most packets go to one destination, with small and large sizes mixed, so that a queue holds
        packets that fit the credit behind packets that do not."""
        if not focus or not gen.packets:
            return
        hot = gen.rnd.choice(gen.packets).dst
        for k in gen.packets:
            if gen.chance(0.6):
                k.dst = hot
            if gen.chance(0.5):
                k.size = gen.rnd.choice((64, 100, 400, 500))
