"""Warm-up (see engine/features/warmup.py)."""

from staminabench.benchmarks.router_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.texts import and_list, quoted, ticks_text

COLDS = (3, 4, 5, 6)


class WarmupDef(FeatureDef):
    NAME = "warmup"
    TITLE = "Warm-up"
    ADDED = "A port that was idle with an empty queue for some ticks is now cold, and its next packets take longer"

    def sample_params(self, spec, rnd):
        return {"cold": rnd.choice(COLDS), "extra": rnd.choice((1, 2)), "which": rnd.choice(("FIRST", "RUN"))}

    def param_changes(self, spec, p, rnd):
        cold = rnd.choice([v for v in COLDS if v != p["cold"]])
        extra = 3 - p["extra"]
        return [
            ParamChange("which", "RUN", "A cold port now stays cold until a packet that it begins leaves its queue "
                                        "empty")
            if p["which"] == "FIRST" else
            ParamChange("which", "FIRST", "A cold port now is warm again as soon as it begins to send a packet"),
            ParamChange("cold", cold, f"A port now becomes cold after {cold} tally steps in a row instead of "
                                      f"{p['cold']}"),
            ParamChange("extra", extra, f"A packet that a cold port begins to send now takes {ticks_text(extra)} more "
                                        f"instead of {p['extra']}"),
        ]

    def states_text(self, spec) -> str:
        others = (["`DOWN`"] if spec.has("linkdown") else []) + (quoted(("ASLEEP", "WAKING")) if spec.has("sleep")
                                                                  else []) + (["`GAP`"] if spec.has("gap") else []) \
            + (["`OFF`"] if spec.has("drain") else [])
        if not others:
            return ""
        return f", also when it is {and_list(others, 'or')}"

    def which_text(self, spec, p) -> str:
        if p["which"] == "FIRST":
            return ("Right after that, the port is warm: of the packets that a cold port begins to send, only the "
                    "first takes the extra ticks.")
        return ("Right after that, when the queue of the port is empty, the port is warm; otherwise it stays cold. So "
                "a cold port stays cold while it begins packets that leave packets in its queue, and each of them "
                "takes the extra ticks, up to the one after which its queue is empty, which takes them too.")

    def train_text(self, spec, p) -> str:
        if p["which"] == "FIRST":
            return (" A train (see Coalescing) takes the extra ticks once, at the `SEND` event of its lead: the port "
                    "is warm at the `SEND` events of the followers.")
        return (" When the port begins a train (see Coalescing), the warm-up rule acts on the lead before any "
                "follower begins, so the followers are still in the queue when the port checks whether its queue is "
                "empty. The `SEND` events of the followers count like any other: a follower "
                "that the port begins while it is still cold makes the remaining ticks of the port, those of the "
                "train, grow by the extra ticks again.")

    def section(self, spec, p):
        cold, extra = p["cold"], p["extra"]
        sleep = ", and after ports fell asleep (see Sleeping ports)" if spec.has("sleep") else ""
        aging = (" This happens before packets are dropped for their wait (see Queue aging), so a queue that those "
                 "drops empty does not count as empty in this tally step." if spec.has("aging") else "")
        cut = ""
        if spec.has("cutthrough"):
            cut = (" This holds in whichever step the port begins the packet: a packet that cuts through (see "
                   "Cut-through) takes the extra ticks too")
            cut += (", on top of the tick that cutting through adds." if spec.param("cutthrough", "extra") else ".")
        found = (", also when they are the remaining ticks that a preemption left the packet (see Preemption)"
                 if spec.has("preempt")
                 and spec.param("preempt", "resume") == "RESUME" else "")
        parts = [
            "Each port has a cold count, which is 0 at tick 0, and each port is cold or warm; at tick 0 every port is "
            f"warm. In the tally step, after the waits and the busy ticks grew{sleep}, the ports are taken one after "
            "another in port order: the cold count of a port that is not `BUSY` and whose queue is empty grows by 1, "
            f"whatever its other state{self.states_text(spec)}, and the cold count of any other port becomes 0. When "
            f"the cold count of a port reaches {cold}, the port becomes cold. A port becomes cold only in the tally "
            f"step in which its cold count becomes {cold}: a port that warmed up while its cold count was above {cold} "
            f"stays warm until a tally step sets its cold count back to 0 and it then reaches {cold} again. A cold "
            "port stays cold until it begins "
            "to send a packet, as said below, whatever its cold count does in the meantime." + aging,
            "When a cold port begins to send a packet, right after the `SEND` event and the rules of the sections "
            f"above this one on a port that begins to send a packet, its remaining ticks grow by {extra}, however "
            f"they were found{found}, so that the packet is sent {ticks_text(extra)} later.{cut} "
            + self.which_text(spec, p) + " The slowed packets of a port are the number of `SEND` events of the port "
            "at which its remaining ticks grew this way.",
        ]
        if spec.has("coalesce"):
            parts[-1] += self.train_text(spec, p)
        if spec.has("rates") and spec.param("rates", "busy") == "REDO":
            parts[-1] += (" When a RATE command computes the remaining ticks of a `BUSY` port again (see Port rates), "
                          "they come from the bytes that the port has still to send alone: the extra ticks are not "
                          "added again.")
        return "\n\n".join(parts)

    def transmit_rules(self, spec, p):
        return ["A cold port takes more ticks to send a packet (see Warm-up)."]

    def step_notes(self, spec, p):
        return {"TALLY": ["Then the cold counts of the ports change (see Warm-up)."]}

    def port_report_fields(self, spec, p):
        return ["`<slowed>` is the number of slowed packets of the port (see Warm-up)"]

    def shape(self, gen, p, focus):
        """In focus, the packets are spread over the ticks, so that ports get cold between them."""
        if not focus:
            return
        for k in gen.packets:
            if gen.chance(0.4):
                k.tick = gen.rnd.randint(0, 16)
        gen.packets.sort(key=lambda k: k.tick)
