"""Event counts (see engine/features/eventcount.py)."""

from staminabench.benchmarks.factory_sim.features.base import FeatureDef, ParamChange

ORDERS = ("NAME", "FIRST", "COUNT")
MEASURES = ("LINES", "TICKS")

ORDER_SUMMARIES = {"NAME": "in alphabetical order of their event names",
                   "FIRST": "in the order in which their event names first appear in the event log",
                   "COUNT": "by their counts, the largest count first"}
MEASURE_SUMMARIES = {"LINES": "the number of event lines with its name",
                     "TICKS": "the number of different ticks at which the event log has an event line with its name"}


def code_order() -> str:
    """The sentences on how event names, words of capital letters and underscores, are compared."""
    return ("Two names are compared character by character from their first characters on, by the codes of the "
            "characters in ASCII: the letters come in alphabetical order, the underscore `_` comes after every "
            "letter, and a name that is the beginning of a longer name comes before it. For example, `QUEUE` comes "
            "before `START` and `WAIT` before `WAKE`, and the made-up names `AB_C`, `ABC` and `AB` would come in "
            "the order `AB`, `ABC`, `AB_C`.")


class EventcountDef(FeatureDef):
    NAME = "eventcount"
    TITLE = "Event counts"
    ADDED = "The report now has a line per event name that counts the events of that name in the event log"

    def sample_params(self, spec, rnd):
        return {"order": rnd.choice(ORDERS), "measure": rnd.choice(MEASURES)}

    def param_changes(self, spec, p, rnd):
        measure = "TICKS" if p["measure"] == "LINES" else "LINES"
        return [ParamChange("order", order, f"The `EVENTS` lines now come {ORDER_SUMMARIES[order]}, instead of "
                                            f"{ORDER_SUMMARIES[p['order']]}")
                for order in ORDERS if order != p["order"]] + [
            ParamChange("measure", measure, f"The count of an `EVENTS` line is now {MEASURE_SUMMARIES[measure]}, "
                                            f"instead of {MEASURE_SUMMARIES[p['measure']]}")]

    def section(self, spec, p):
        log = ("The event counts count the lines of the event log, which are all the event lines that the "
               "simulator writes before the report (see Output), whichever section defines their events. The lines "
               "of the report, such as the `JOB` lines and the `EVENTS` lines themselves, are not event lines and "
               "do not count. The name of an event line is the word right after its tick, so that the name of "
               "`12 START kor A1` is `START`, and an event without fields has a name too.")
        if p["measure"] == "LINES":
            count = ("The count of a name is the number of event lines of the log with that name. For example, when "
                     "the log has two `QUEUE` lines at tick 0, one at tick 3 and no other `QUEUE` line, the count of "
                     "`QUEUE` is 3.")
        else:
            count = ("The count of a name is the number of different ticks at which the log has at least one event "
                     "line with that name: several lines with that name at one tick count once. For example, when "
                     "the log has two `QUEUE` lines at tick 0, one at tick 3 and no other `QUEUE` line, the count of "
                     "`QUEUE` is 2.")
        lines = ("The report has one line `EVENTS <name> <count>` for each name that at least one event line of the "
                 "log has, with the count of that name, and no line for another name.")
        if p["order"] == "NAME":
            order = "These lines come in ascending order of their names. " + code_order()
        elif p["order"] == "FIRST":
            order = ("These lines come in the order in which their names first appear in the log: first the name of "
                     "the first event line of the log, then the name of the first event line with another name, and "
                     "so on.")
        else:
            order = ("These lines come in descending order of their counts, the largest count first. Lines with the "
                     "same count come in ascending order of their names. " + code_order())
        return "\n\n".join([log, " ".join([count, lines, order])])

    def report_lines(self, spec, p):
        return ["A line per event name of the event log: `EVENTS <name> <count>`, with the count of the name, in the "
                "order that the Event counts section gives."]
