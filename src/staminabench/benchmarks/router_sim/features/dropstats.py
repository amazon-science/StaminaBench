"""Drop statistics (see engine/features/dropstats.py)."""

from staminabench.benchmarks.router_sim.features.base import FeatureDef, ParamChange

ORDERS = ("NAME", "COUNT", "FIRST")
ORDER_NAMES = {"NAME": "the alphabetical order of their reasons",
               "COUNT": "the order of their packets, the reason with the most packets first",
               "FIRST": "the order in which their reasons first happened"}
LINE = "`DROPS <reason> <packets> <bytes>`"
NAME_ORDER = ("compared character by character from the first by their ASCII codes, so that names of capital letters "
              "come in alphabetical order, and a name that is the beginning of a longer one comes first")
FIELDS = {"PACKETS": "indropped", "BYTES": "indroppedbytes"}


class DropstatsDef(FeatureDef):
    NAME = "dropstats"
    TITLE = "Drop statistics"
    ADDED = ("The report now has a line per drop reason, and the PORT lines give the drops of the packets of each in "
             "port")

    def sample_params(self, spec, rnd):
        return {"order": rnd.choice(ORDERS), "unit": rnd.choice(("PACKETS", "BYTES"))}

    def param_changes(self, spec, p, rnd):
        order = rnd.choice([o for o in ORDERS if o != p["order"]])
        unit = "BYTES" if p["unit"] == "PACKETS" else "PACKETS"
        return [
            ParamChange("order", order, f"The DROPS lines of the report now come in {ORDER_NAMES[order]}, instead of "
                                        f"{ORDER_NAMES[p['order']]}"),
            ParamChange("unit", unit,
                        "The drop field of a PORT line now gives the sum of the sizes of the dropped packets of its "
                        "in port, instead of their number" if unit == "BYTES" else
                        "The drop field of a PORT line now gives the number of the dropped packets of its in port, "
                        "instead of the sum of their sizes"),
        ]

    def order_text(self, p) -> str:
        if p["order"] == "NAME":
            return f"The `DROPS` lines come in the order of the names of their reasons, {NAME_ORDER}."
        if p["order"] == "COUNT":
            return ("The `DROPS` lines come in the order of their packets, the reason with the most packets first, "
                    f"and reasons with equal packets in the order of their names, {NAME_ORDER}.")
        return ("The `DROPS` lines come in the order in which their reasons first happened: the line of a reason "
                "comes before the line of another reason when the first `DROP` event with its reason was written "
                "before the first `DROP` event with the other reason.")

    def in_port_text(self, spec, p) -> str:
        what = ("the number of the dropped packets whose in port is the port" if p["unit"] == "PACKETS" else
                "the sum of the sizes of the dropped packets whose in port is the port, each size as it was when "
                "the packet was dropped")
        text = (f"The in drops of a port are {what}, whatever the reason, the step in which they were dropped and "
                "their out port. A packet whose in port the router lacks, which is dropped with the reason `NOPORT`, "
                "counts in the `DROPS` lines and in the in drops of no port.")
        if spec.has("ttl") and spec.param("ttl", "reply") == "SEND":
            text += (" A reply (see Hop limits) has an in port, the in port of the packet that it answers, so a "
                     "reply that is dropped counts in the in drops of that port, though it did not arrive on it.")
        return text

    def section(self, spec, p):
        return "\n\n".join([
            "The drop statistics count the `DROP` events of the run, one packet each, whatever the step that wrote "
            "them. For a drop reason, packets is the number of `DROP` events with that reason, and bytes the sum of "
            "the sizes of the packets that these events dropped, each size as it was when the packet was dropped. "
            f"The report has a line {LINE} for every drop reason that at least one `DROP` event wrote, and no line "
            "for the other reasons. " + self.order_text(p),
            self.in_port_text(spec, p),
        ])

    def port_report_fields(self, spec, p):
        return [f"`<{FIELDS[p['unit']]}>` is the in drops of the port (see Drop statistics)"]

    def report_lines(self, spec, p):
        return [f"The drop lines {LINE}, one per drop reason that happened, in the order that the section Drop "
                "statistics gives."]
