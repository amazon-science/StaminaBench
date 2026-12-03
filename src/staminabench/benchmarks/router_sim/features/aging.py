"""Queue aging (see engine/features/aging.py)."""

from staminabench.benchmarks.router_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.features.classes import congest


class AgingDef(FeatureDef):
    NAME = "aging"
    TITLE = "Queue aging"
    ADDED = "Packets that wait too long are now dropped"

    def sample_params(self, spec, rnd):
        return {"limit": rnd.choice((8, 10, 12, 15)), "scope": rnd.choice(("QUEUED", "ALL"))}

    def param_changes(self, spec, p, rnd):
        limit = rnd.choice([v for v in (6, 8, 10, 12, 15) if v != p["limit"]])
        scope = "ALL" if p["scope"] == "QUEUED" else "QUEUED"
        return [
            ParamChange("limit", limit, f"Packets are now dropped for their wait when it reaches {limit} instead "
                                        f"of {p['limit']}"),
            ParamChange("scope", scope, "Waiting packets are now dropped for their wait too" if scope == "ALL"
                        else "Waiting packets are now never dropped for their wait, only queued ones"),
        ]

    def section(self, spec, p):
        which = ("every `QUEUED` packet" if p["scope"] == "QUEUED" else "every packet that is `WAITING` or `QUEUED`")
        never = (" A `WAITING` packet is never dropped for its wait, whatever its wait." if p["scope"] == "QUEUED"
                 else "")
        return (f"At the end of the tally step, after the waits grew, {which} whose wait is {p['limit']} or more is "
                "dropped with the reason `AGED`, one packet after another in the order of their numbers. A packet "
                f"that a port is sending is never dropped for its wait.{never} The wait of a packet counts the tally "
                "steps in which it was `WAITING` as well as those in which it was `QUEUED`, as the Report section "
                "says.")

    def drop_reasons(self, spec, p):
        return [("AGED", "its wait reached the limit (see Queue aging)")]

    def step_notes(self, spec, p):
        return {"TALLY": ["Then packets that waited too long are dropped (see Queue aging)."]}

    def port_report_fields(self, spec, p):
        return ["`<aged>` is the number of packets dropped with the reason `AGED` whose out port is the port"]

    def shape(self, gen, p, focus):
        """In focus, much traffic to one host, so that its queue stays long and packets wait."""
        if focus:
            congest(gen, 0.6)
