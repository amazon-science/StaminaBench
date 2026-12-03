"""Wait histogram (see engine/features/histogram.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import FeatureDef, ParamChange

WAITS = ("REPORT", "SPAN", "SHIP")
MEASURED = {"REPORT": "the wait of the report line of an order", "SPAN": "the ticks from the placing of an order to its "
            "finish", "SHIP": "the ticks from the placing of an order to its first shipment"}
COUNTS = ("EACH", "UPTO")
LINE = "`HIST <low> <high> <orders> <percent>`"


def wait_text(spec, p) -> str:
    if p["wait"] == "REPORT":
        return ("The wait of an order here is its wait as its ORDER line of the report gives it: the number of tally "
                "steps in which it was `OPEN` with a need of 1 or more.")
    if p["wait"] == "SPAN":
        return ("The wait of an order here is the number of ticks from its placing to its finish: its finish tick "
                "minus the tick at which it was placed, the `at` of its ORDER command. For an order that has not "
                "terminated at the end, it is the tick at which the simulation ended minus the tick at which it was "
                "placed.")
    return ("The wait of an order here is the number of ticks from its placing to its first shipment: the tick of its "
            "first `SHIP` event minus the tick at which it was placed, the `at` of its ORDER command"
            + (", whatever the step that wrote the event (see Due ticks)" if spec.has("due") and spec.param("due", "late") == "CLOSE" else "")
            + ". For an order that has no `SHIP` event, it is the tick at which the simulation "
            "ended minus the tick at which it was placed, whatever its state at the end.")


def count_text(p) -> str:
    if p["count"] == "EACH":
        return "orders is the number of placed orders whose wait is from low to high"
    return ("orders is the number of placed orders whose wait is at most high, so that the line of a bucket also "
            "counts the orders of every bucket before it, and the last line counts every placed order")


class HistogramDef(FeatureDef):
    NAME = "histogram"
    TITLE = "Wait histogram"
    ADDED = "The report now has a histogram of the waits of the orders"

    def sample_params(self, spec, rnd):
        return {"width": rnd.randint(2, 4), "wait": rnd.choice(WAITS), "count": rnd.choice(COUNTS)}

    def param_changes(self, spec, p, rnd):
        width = rnd.choice([v for v in (2, 3, 4) if v != p["width"]])
        wait = rnd.choice([w for w in WAITS if w != p["wait"]])
        count = "UPTO" if p["count"] == "EACH" else "EACH"
        return [
            ParamChange("width", width, f"Each bucket of the wait histogram now holds {width} waits, instead of "
                                        f"{p['width']}"),
            ParamChange("wait", wait, f"The wait histogram now counts {MEASURED[wait]}, instead of "
                                      f"{MEASURED[p['wait']]}"),
            ParamChange("count", count,
                        "A line of the wait histogram now counts every order whose wait is at most the largest wait "
                        "of its bucket, instead of only the orders whose wait is in its bucket" if count == "UPTO" else
                        "A line of the wait histogram now counts only the orders whose wait is in its bucket, instead "
                        "of every order whose wait is at most the largest wait of its bucket"),
        ]

    def section(self, spec, p):
        w = p["width"]
        rejected = (" A rejected order is not placed and does not count (see Credit)."
                    if spec.has("credit") and spec.param("credit", "mode") == "REJECT" else "")
        return "\n\n".join([
            "The report has a histogram of the waits of the orders that were placed, those with a `PLACED` event, "
            f"whatever their state at the end, also those that have not terminated.{rejected} " + wait_text(spec, p),
            f"The waits are counted in buckets of {w} waits each, numbered from 0: bucket k holds the waits from "
            f"{w} × k to {w} × k + {w - 1}, so that bucket 0 holds the waits 0 to {w - 1}, bucket 1 the waits {w} to "
            f"{2 * w - 1}, and so on. The report has a line per bucket, {LINE}, from bucket 0 up to the bucket that "
            "holds the largest wait of the placed orders, in the order of the bucket numbers, also for a bucket that "
            "holds no wait. In the line of a bucket, low and high are the smallest and the largest wait that the "
            f"bucket holds, and {count_text(p)}. The percent of a line is ⌊orders × 100 / n⌋, where n is the number "
            "of placed orders. When no order was placed, the report has no `HIST` line.",
        ])

    def report_lines(self, spec, p):
        return [f"The histogram lines {LINE}, one per bucket, in the order of the buckets (see Wait histogram)."]
