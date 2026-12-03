"""Alternates (see engine/features/alternates.py)."""

from staminabench.benchmarks.factory_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.factory_sim.texts import and_list


def extra_summary(extra: bool) -> str:
    return "1 more tick than its step gives" if extra else "as many ticks as its step gives"


class AlternatesDef(FeatureDef):
    NAME = "alternates"
    TITLE = "Alternates"
    ADDED = ("Every station now has an alternate station, to which a job moves instead when the queue of its station "
             "is longer")

    def sample_params(self, spec, rnd):
        letters = spec.station_names()
        return {"alt": [rnd.choice([t for t in letters if t != s]) for s in letters], "extra": rnd.random() < 0.5}

    def param_changes(self, spec, p, rnd):
        letters = spec.station_names()
        k = rnd.randrange(len(letters))
        old = p["alt"][k]
        alt = list(p["alt"])
        alt[k] = rnd.choice([t for t in letters if t not in (letters[k], old)])
        return [
            ParamChange("alt", alt, f"The alternate of station {letters[k]} is now station {alt[k]} instead of "
                                    f"station {old}"),
            ParamChange("extra", not p["extra"], f"An operation at an alternate station now takes "
                                                 f"{extra_summary(not p['extra'])}, instead of "
                                                 f"{extra_summary(p['extra'])}"),
        ]

    def section(self, spec, p):
        pairs = and_list([f"the alternate of {s} is {t}" for s, t in zip(spec.station_names(), p["alt"])])
        if p["extra"] and spec.has("lotsize"):
            mode = spec.param("lotsize", "mode")
            lots, more = ("n + q − 1", "n + q") if mode == "ADD" else ("n × q", "n × q + 1")
            ticks = ("with 1 more tick than its step gives the job: for a step `<station><n>` and a job of quantity q, "
                     f"the operation at the alternate has {more} ticks, 1 more than the {lots} ticks of Lot sizes, and "
                     f"the job gets {more} ticks left")
        elif p["extra"]:
            ticks = ("with 1 more tick than its step gives: for a step `<station><n>`, the operation at the alternate "
                     "has n + 1 ticks, and the job gets n + 1 ticks left")
        else:
            ticks = "with as many ticks as its step gives"
        preempt = (", also when it is preempted and enters the queue of that station again" if spec.preempts()
                   else "")
        blocked = (" The queues are compared by the number of jobs in them, whatever the room of the stations (see "
                   "Buffers), and a job that is blocked keeps the station it moves to: the queues are not compared "
                   "again when it is unblocked." if spec.has("buffers") else "")
        return "\n\n".join([
            f"Every station has an alternate station, another station of the factory: {pairs}.",
            "Whenever a job moves to the station of an operation (see Routes), also right after it was created, "
            "the simulator first compares the queue of that station with the queue of its alternate, before the job "
            "gets its ticks left and before any other rule of the move. When the queue of the station holds more "
            "jobs than the queue of its alternate, the job moves to the alternate instead: the simulator writes "
            "`ALTERNATE <job> <station>` with the alternate station, and the operation of the job becomes an "
            f"operation at the alternate, {ticks}. The job then moves to the alternate by the rules of Routes, as to "
            "the station of its operation. Otherwise, when the queue of the station holds as many jobs as the queue "
            "of its alternate or fewer, the job moves to the station of its operation.",
            "The queues are compared once per move: a job that moves to an alternate does not compare the queue of "
            "the alternate with the queue of the alternate's alternate. The job keeps the station it moved to for "
            f"its whole operation{preempt}.{blocked}",
        ])

    def events(self, spec, p):
        return [Event("ALTERNATE", "job, station", "The job moves to the alternate station instead of the station of "
                                                   "its operation.")]

    def move_rules(self, spec, p):
        return ["Before anything else, the job can move to the alternate of the station instead, and its operation "
                "then becomes an operation at the alternate (see Alternates)."]
