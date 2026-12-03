"""Alarm (see engine/features/alarm.py)."""

from staminabench.benchmarks.factory_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.factory_sim.features.hold import held_places
from staminabench.benchmarks.factory_sim.features.outsourcing import crowd_route, hot_station
from staminabench.benchmarks.factory_sim.texts import and_list

LEVELS = (2, 3, 4)  # with every feature on, buffers, alternates and outsourcing keep queues short
CLEARS = ("BELOW", "EMPTY")  # an alarm goes off when the length is below the level, or 0
COUNTS = ("QUEUE", "LOAD")  # the length of a station: the jobs in its queue, or also those on its machines

COUNT_SUMMARIES = {
    "QUEUE": "the number of jobs in its queue",
    "LOAD": "the number of jobs in its queue and on its machines",
}


def off_text(p) -> str:
    if p["clear"] == "EMPTY":
        return "when the alarm length of the station is 0"
    return f"when the alarm length of the station is less than {p['level']}"


def crowd_station(spec, count: str) -> str:
    """The station that the routes in focus crowd: for the queue alone, the hot station of Outsourcing, whose queue
    and that of its alternate can grow the longest; with the machines, the station with the largest buffer, and then
    with the most machines."""
    if count == "QUEUE":
        return hot_station(spec)
    letters = spec.station_names()
    caps = spec.param("buffers", "caps") if spec.has("buffers") else [0] * len(letters)
    return max(zip(letters, caps, spec.stations), key=lambda t: (t[1], t[2]))[0]


class AlarmDef(FeatureDef):
    NAME = "alarm"
    TITLE = "Queue alarms"
    ADDED = "Every station now has a queue alarm, which goes on when the station holds many jobs"
    CROWDS = True

    def sample_params(self, spec, rnd):
        return {"level": rnd.choice(LEVELS), "clear": rnd.choice(CLEARS), "count": rnd.choice(COUNTS)}

    def param_changes(self, spec, p, rnd):
        level = rnd.choice([v for v in LEVELS if abs(v - p["level"]) == 1])
        clear = "EMPTY" if p["clear"] == "BELOW" else "BELOW"
        count = "LOAD" if p["count"] == "QUEUE" else "QUEUE"
        return [
            ParamChange("level", level, f"The alarm of a station now goes on when its alarm length is at least "
                                        f"{level} instead of {p['level']}"),
            ParamChange("clear", clear, f"An alarm that is on now goes off {off_text(dict(p, clear=clear))}, "
                                        f"instead of {off_text(p)}"),
            ParamChange("count", count, f"The alarm length of a station is now {COUNT_SUMMARIES[count]}, "
                                        f"instead of {COUNT_SUMMARIES[p['count']]}"),
        ]

    def section(self, spec, p):
        level = p["level"]
        stays = ""
        if p["clear"] == "EMPTY":
            lengths = "1" if level == 2 else f"from 1 to {level - 1}"
            stays = (f" So an alarm that is on stays on while the alarm length of the station is {lengths}, and an "
                     "alarm that is off stays off then.")
        parts = [
            "Every station has an alarm, which is on or off. At tick 0 every alarm is off. The alarm length of a "
            f"station at a moment is {COUNT_SUMMARIES[p['count']]} at that moment." + self.length_notes(spec, p),
            "At the end of the dispatch step of every tick, after the last station was served, the simulator checks "
            "the alarms of the stations, one after another in the order of the station letters, with the alarm "
            "lengths of that moment. When the alarm of a station is off and the alarm length of the station is at "
            f"least {level}, the alarm goes on: the simulator writes `ALARM <station> <length>`, with the alarm "
            f"length of the station. When the alarm of a station is on, it goes off {off_text(p)}: the simulator "
            "writes `CLEAR <station> <length>`, with the alarm length of the station. Otherwise the alarm stays as "
            "it is, without an event, so that an alarm that is on stays on while the alarm length of the station is "
            f"at least {level}.{stays}",
            "The alarm of a station is on or off in the run step of a tick as the check of that tick left it. "
            "Alarms do not keep the simulation going: the end check does not wait for them, and an alarm that is on "
            "when the simulation ends stays on, without a `CLEAR` event.",
        ]
        return "\n\n".join(parts)

    def length_notes(self, spec, p):
        notes = []
        if p["count"] == "LOAD":
            notes.append("A job on a machine counts from its `START` event until it leaves the machine, whether the "
                         "machine processes it or not, and a machine that holds no job adds nothing.")
        if spec.has("buffers"):
            notes.append("A blocked job is in no queue and on no machine, also when it holds a machine (see "
                         "Buffers), so that it does not count.")
        if spec.has("hold"):
            places = held_places(spec, p["count"] == "LOAD")
            counts = f"; a held job counts while it is {and_list(places, 'or')}" if places else ""
            notes.append("A job in the state `HELD` is in no queue and on no machine (see Hold), so that it does not "
                         f"count{counts}.")
        if spec.has("cadence"):
            notes.append("The release queue is not a queue of a station (see Cadence).")
        if spec.has("conwip"):
            notes.append("The waitlist is not a queue of a station (see WIP limit).")
        return "".join(" " + n for n in notes)

    def events(self, spec, p):
        return [Event("ALARM", "station, length", "The alarm of the station went on (see Queue alarms)."),
                Event("CLEAR", "station, length", "The alarm of the station went off (see Queue alarms).")]

    def step_notes(self, spec, p):
        return {"DISPATCH": ["At the end of this step, after the last station was served, the alarms of the stations "
                             "go on and off (see Queue alarms)."]}

    def report_lines(self, spec, p):
        return ["A line per station, in the order of the station letters: `ALARMS <station> <alarms> <ticks>`, where "
                "alarms is the number of `ALARM` events for the station and ticks is the number of run steps in which "
                "its alarm was on."]

    def shape_route(self, gen, p, route, focus):
        """In focus, most operations go to one station, so that its alarm length grows past the level."""
        if not focus:
            return route
        return crowd_route(gen, route, crowd_station(gen.spec, p["count"]))
