"""Priority aging (see engine/features/boost.py)."""

from staminabench.benchmarks.router_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.features.classes import congest

EVERY = (3, 4, 5)


class BoostDef(FeatureDef):
    NAME = "boost"
    TITLE = "Priority aging"
    ADDED = "Packets that wait long now move up in priority"

    def sample_params(self, spec, rnd):
        return {"every": rnd.choice(EVERY), "scope": rnd.choice(("QUEUED", "ALL")),
                "reach": rnd.choice(("ONE", "TWO"))}

    def param_changes(self, spec, p, rnd):
        every = rnd.choice([v for v in EVERY if v != p["every"]])
        scope = "ALL" if p["scope"] == "QUEUED" else "QUEUED"
        reach = "TWO" if p["reach"] == "ONE" else "ONE"
        return [
            ParamChange("scope", scope, "Waiting packets now move up in priority too" if scope == "ALL" else
                        "Waiting packets now never move up in priority, only queued ones"),
            ParamChange("reach", reach, "Packets of priority 2 now never move up, and packets of priority 3 move up "
                                        "only to priority 2" if reach == "TWO" else
                        "Packets of priority 2 now move up to priority 1 too"),
            ParamChange("every", every, f"A packet now moves up in priority every {every} ticks of wait instead of "
                                        f"every {p['every']}"),
        ]

    def which(self, p) -> str:
        return "`QUEUED`" if p["scope"] == "QUEUED" else "`WAITING` or `QUEUED`"

    def section(self, spec, p):
        after = (", and after the packets that waited too long were dropped (see Queue aging)" if spec.has("aging")
                 else "")
        never = (" A `WAITING` packet never moves up, whatever its wait." if p["scope"] == "QUEUED" else "")
        if p["reach"] == "ONE":
            prios, moves, stays = "2 or 3", "from 3 to 2 or from 2 to 1", "A packet of priority 1 stays at priority 1."
        else:
            prios, moves, stays = "3", "from 3 to 2", "A packet of priority 1 or 2 keeps its priority."
        e = p["every"]
        return "\n\n".join([
            f"At the end of the tally step, after the waits grew{after}, every packet that is {self.which(p)}, whose "
            f"priority is {prios} and whose wait is {e}, {2 * e}, {3 * e} or another multiple of {e} moves one "
            f"priority up: its priority goes down by 1, {moves}, and the simulator writes `BOOST <packet> <prio>`, "
            "with its new priority. This happens one packet after another in the order of their numbers, and a packet "
            f"moves up at most once in a tally step. {stays} A packet that a port is sending, and a terminated "
            f"packet, never moves up.{never} From then on, every rule that reads the priority of the packet reads its "
            "new priority.",
        ])

    def events(self, spec, p):
        return [Event("BOOST", "packet, prio", "The packet moved up to the priority (see Priority aging).")]

    def packet_rules(self, spec, p):
        which = "queued" if p["scope"] == "QUEUED" else "waiting or queued"
        return [f"The priority of a {which} packet may change in the tally step (see Priority aging)."]

    def step_notes(self, spec, p):
        return {"TALLY": ["Then packets that waited long move up in priority (see Priority aging)."]}

    def packet_report_fields(self, spec, p):
        return ["`<boosts>` is the number of times that the packet moved up in priority"]

    def shape(self, gen, p, focus):
        if focus:
            congest(gen, 0.5)
