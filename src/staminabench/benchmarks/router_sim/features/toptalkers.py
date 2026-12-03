"""Top talkers (see engine/features/toptalkers.py)."""

from staminabench.benchmarks.router_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.texts import router_creates

LINE = "`TOP <address> <bytes> <packets> <share>`"
TOPS = (2, 3, 4)
KEY_NAMES = {"SOURCE": "source", "DESTINATION": "destination"}


class ToptalkersDef(FeatureDef):
    NAME = "toptalkers"
    TITLE = "Top talkers"
    ADDED = "The report now lists the top talkers, the addresses with the most bytes"

    def sample_params(self, spec, rnd):
        return {"count": rnd.choice(("SENT", "ARRIVED")), "key": rnd.choice(("SOURCE", "DESTINATION")),
                "top": rnd.choice(TOPS)}

    def param_changes(self, spec, p, rnd):
        count = "ARRIVED" if p["count"] == "SENT" else "SENT"
        key = "DESTINATION" if p["key"] == "SOURCE" else "SOURCE"
        top = rnd.choice([n for n in TOPS if n != p["top"]])
        return [
            ParamChange("count", count,
                        "The top talkers now count the packets that arrive, instead of the packets that are sent"
                        if count == "ARRIVED" else
                        "The top talkers now count the packets that are sent, instead of the packets that arrive"),
            ParamChange("key", key, f"The top talkers now count the bytes of a packet for its {KEY_NAMES[key]} "
                                    f"address, instead of its {KEY_NAMES[p['key']]} address"),
            ParamChange("top", top, f"The report now has up to {top} TOP lines instead of {p['top']}"),
        ]

    def count_text(self, spec, p) -> str:
        key = KEY_NAMES[p["key"]]
        if p["count"] == "SENT":
            text = (f"Every `SENT` event counts the packet that it names for the {key} address of the packet: the "
                    "bytes of that address grow by the size of the packet, as it is at that moment, and its packets "
                    "by 1. Every packet that a port sends counts, however it was created. A packet that is never "
                    "sent does not count, nor does a packet that a port began to send and did not finish.")
            if spec.has("noise"):
                text += " A packet that a port loses on a noisy link has no `SENT` event then (see Noisy links)."
            return text
        text = (f"Every `ARRIVE` event counts the packet that it names for the {key} address of the packet: the "
                "bytes of that address grow by the size of the packet, the size that the event shows, and its "
                "packets by 1, whatever happens to the packet later, also when it is dropped right after the event, "
                "such as for the reason `NOPORT`.")
        if router_creates(spec):
            text += (" A packet that the router creates has no `ARRIVE` event, so it does not count, even when a "
                     "port sends it.")
        if spec.has("halfduplex"):
            later = (", or when it is deferred: it does not count again at its later `ARRIVE` event, and it counts "
                     "also when it is still `DEFERRED` at the end" if spec.param("halfduplex", "mode") == "DEFER"
                     else "")
            text += (" A packet whose PACKET command takes effect while its in port cannot receive it (see Half "
                     "duplex) counts in the same way when its command takes effect, with its size, also when it is "
                     f"dropped with the reason `COLLISION`, which has no `ARRIVE` event{later}.")
        return text

    def section(self, spec, p):
        n = p["top"]
        return "\n\n".join([
            f"The top talkers count bytes and packets by address. {self.count_text(spec, p)} An address that no "
            "packet counted for has no bytes and no packets.",
            f"The report has a line {LINE} for each of the {n} addresses with the most bytes, the address with the "
            "most bytes first, and addresses with equal bytes in the order of their values, the smallest first. "
            "The line gives the address, its bytes and its packets, and share is 100 times its bytes divided by the "
            "bytes of all addresses together, also of those without a line, rounded down. When fewer than "
            f"{n} addresses have bytes, there is a line for each of them, and when none has, there is no `TOP` line.",
        ])

    def report_lines(self, spec, p):
        return [f"The top talker lines {LINE}, up to {p['top']}, in the order that the section Top talkers gives."]
