"""Event histogram (see engine/features/histogram.py)."""

from staminabench.benchmarks.kernel_sim.features.base import FeatureDef, ParamChange

ORDERS = ("NAME", "COUNT", "FIRST")
BLOCKS = ("TOGETHER", "REASON")


def ascii_text(p) -> str:
    colon = "The colon `:` comes before the capital letters, and the" if p["blocks"] == "REASON" else "The"
    return ("Keys are compared by the ASCII codes of their characters, from the first character on, as by the C "
            "function `strcmp`: at the first character where two keys differ, the key with the smaller code comes "
            f"first, and a key that is the start of a longer key comes before it. {colon} capital letters come "
            "before the underscore `_`, so that `AB_C` comes after `ABC`.")


def order_text(order: str) -> str:
    if order == "NAME":
        return "in ASCII order of their keys"
    if order == "COUNT":
        return "from the largest count to the smallest"
    return "in the order in which their keys first appeared"


class HistogramDef(FeatureDef):
    NAME = "histogram"
    TITLE = "Event histogram"
    ADDED = "The report now ends with a histogram that counts the event lines of every event name"

    def sample_params(self, spec, rnd):
        return {"order": rnd.choice(ORDERS), "blocks": rnd.choice(BLOCKS)}

    def param_changes(self, spec, p, rnd):
        orders = [ParamChange("order", new, f"The lines of the event histogram now come {order_text(new)}, instead of "
                                            f"{order_text(p['order'])}")
                  for new in ORDERS if new != p["order"]]
        blocks = ParamChange("blocks", "REASON", "The event histogram now counts the `BLOCK` events by reason") if (
            p["blocks"] == "TOGETHER") else ParamChange("blocks", "TOGETHER", "The event histogram now counts all "
                                                                              "the `BLOCK` events under one key")
        return orders + [blocks]

    def section(self, spec, p):
        key = ("The key of an event line is its event name, the token after the tick, except for a `BLOCK` line, "
               "whose key is `BLOCK:` followed by its reason, such as `BLOCK:IO`. All the `BLOCK` lines with the same "
               "reason have one key." if p["blocks"] == "REASON" else
               "The key of an event line is its event name, the token after the tick, for every event, also `BLOCK`, "
               "whatever its reason.")
        if p["order"] == "NAME":
            order = f"The lines of the histogram come in ASCII order of their keys. {ascii_text(p)}"
        elif p["order"] == "COUNT":
            order = ("The lines of the histogram come from the largest count to the smallest, and lines of equal "
                     f"counts in ASCII order of their keys. {ascii_text(p)}")
        else:
            order = ("The lines of the histogram come in the order in which their keys first appeared: first the key "
                     "of the first event line, then the key of the first event line with another key, and so on.")
        return ("The event histogram counts the event lines that the simulator wrote, all of them, from the first one "
                "to the last one before the report, whatever section defines them. It counts them by key. "
                f"{key} The count of a key is the number of event lines with that key.\n\n"
                f"{order}")

    def report_lines(self, spec, p):
        return ["A line per key that at least one event line has, in the order of the event histogram (see Event "
                "histogram): `HIST <key> <count>`, where count is the count of the key."]
