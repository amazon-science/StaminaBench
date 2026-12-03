"""Queue histogram (see engine/features/histogram.py)."""

from staminabench.benchmarks.router_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.texts import and_list

WIDTHS = (100, 200, 300)
LINE = "`QHIST <port> <c0> <c1> <c2> <c3>`"


class HistogramDef(FeatureDef):
    NAME = "histogram"
    TITLE = "Queue histogram"
    ADDED = "The report now has a histogram of the loads of the ports, a line per port"

    def sample_params(self, spec, rnd):
        return {"unit": rnd.choice(("PACKETS", "BYTES")), "width": rnd.choice(WIDTHS),
                "sending": rnd.choice(("EXCLUDE", "INCLUDE"))}

    def param_changes(self, spec, p, rnd):
        unit = "BYTES" if p["unit"] == "PACKETS" else "PACKETS"
        sending = "INCLUDE" if p["sending"] == "EXCLUDE" else "EXCLUDE"
        changes = [
            ParamChange("unit", unit,
                        "The queue histogram now counts the loads of the ports in bytes, instead of in packets"
                        if unit == "BYTES" else
                        "The queue histogram now counts the loads of the ports in packets, instead of in bytes"),
            ParamChange("sending", sending,
                        "The load of a port in the queue histogram now counts the packet that the port is sending "
                        "too" if sending == "INCLUDE" else
                        "The load of a port in the queue histogram now leaves out the packet that the port is "
                        "sending"),
        ]
        if p["unit"] == "BYTES":
            width = rnd.choice([w for w in WIDTHS if w != p["width"]])
            changes.append(ParamChange("width", width, f"The bands of the queue histogram are now {width} bytes "
                                                       f"wide, instead of {p['width']}"))
        return changes

    def load_text(self, p) -> str:
        if p["unit"] == "PACKETS":
            text = "The load of a port is the number of packets of its queue"
            if p["sending"] == "INCLUDE":
                text += ", plus 1 when the port is sending a packet"
            return text + "."
        text = "The load of a port is the bytes of its queue, the sum of the sizes of its queued packets"
        if p["sending"] == "INCLUDE":
            text += ", plus the size of the packet that the port is sending, when it is sending one"
        return text + "."

    def sending_text(self, p) -> str:
        if p["sending"] == "INCLUDE":
            return ""
        return " A packet that the port is sending is not in its queue, and it does not count in the load."

    def bands_text(self, p) -> str:
        if p["unit"] == "PACKETS":
            return ("Band 0 holds a load of 0 packets, band 1 a load of 1 packet, band 2 a load of 2 packets and band "
                    "3 a load of 3 packets or more.")
        w = p["width"]
        return (f"Band 0 holds a load of 0 bytes, band 1 a load of 1 to {w} bytes, band 2 a load of {w + 1} to "
                f"{2 * w} bytes and band 3 a load of more than {2 * w} bytes.")

    def meetings_text(self, spec) -> str:
        text = ""
        others = [state for name, states in (("sleep", ("`ASLEEP`", "`WAKING`")), ("gap", ("`GAP`",)),
                                             ("drain", ("`OFF`",))) if spec.has(name) for state in states]
        if spec.param("histogram", "sending") == "INCLUDE" and (others or spec.has("pause")):
            paused = ", also when it is paused (see Pause frames)" if spec.has("pause") else ""
            idle = f": a port that is {and_list(others, 'or')} is sending none" if others else ""
            text += f" A port is sending a packet only while it is `BUSY`{paused}{idle}."
        if spec.has("linkdown"):
            text += " A port that is `DOWN` is counted too, with the packets that its queue holds (see Link failures)."
        if spec.has("aging"):
            text += (" The packets that the tally step drops for their wait (see Queue aging) are dropped before the "
                     "loads are found, so they do not count.")
        return text

    def section(self, spec, p):
        return "\n\n".join([
            "At the end of every tally step, after the other rules of that step, the simulator finds the load of "
            "every port of the router, in port order and whatever the state of the port, and counts that tally "
            "step in the band of the port that holds the load. Each port has four bands, numbered from 0 to 3. "
            + self.load_text(p) + self.sending_text(p) + " " + self.bands_text(p) + self.meetings_text(spec),
            f"The report has a line per port of the router, in port order: {LINE}, where c0, c1, c2 and c3 are the "
            "numbers of tally steps counted in band 0, 1, 2 and 3 of the port. They count every tally step of the "
            "run, so that their sum is the number of tally steps.",
        ])

    def step_notes(self, spec, p):
        return {"TALLY": ["Then the load of every port is counted (see Queue histogram)."]}

    def report_lines(self, spec, p):
        return [f"The histogram lines {LINE}, one per port of the router, in port order (see Queue histogram)."]
