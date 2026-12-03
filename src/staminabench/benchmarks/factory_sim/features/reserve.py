"""Reserve (see engine/features/reserve.py)."""

from staminabench.benchmarks.factory_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.factory_sim.texts import and_list

KEPT = ("LAST", "TOP")
MIN_PRIO, MAX_PRIO = 3, 7  # the thresholds that changes can reach


def kept_text(kept: str) -> str:
    if kept == "LAST":
        return "the only idle machine of the station, when exactly one is idle"
    return "the machine of the station with the highest number"


def not_idle_conditions(spec) -> list:
    """(feature, condition) of the features in force, in registry order, that keep a machine that holds no job from
    counting as idle in the dispatch step."""
    conditions = [
        ("recall", "its job was recalled at that tick (see Recall)",
         spec.has("recall") and spec.param("recall", "rest")),
        ("breakdowns", "it is down (see Breakdowns)", spec.has("breakdowns")),
        ("maintenance", "it is in maintenance (see Maintenance)", spec.has("maintenance")),
        ("shifts", "the tick is a break tick (see Shifts)", spec.has("shifts")),
        ("buffers", "a blocked job holds it (see Buffers)", spec.has("buffers")),
        ("energy", "the power limit keeps it from counting as idle (see Energy)", spec.has("energy")),
    ]
    return [(name, text) for name, text, on in conditions if on]


def urgent_range(spec, prio: int) -> str:
    if spec.urgent == "HIGH":
        return f"from {prio} to 9"
    return f"from 1 to {prio}"


def factory_text(spec, p) -> str:
    """The stations, or for TOP the machines, that keep a machine in the factory of `spec`."""
    pairs = [(s, n) for s, n in zip(spec.station_names(), spec.stations) if n >= 2]
    if not pairs:
        return "In this factory, no station has two machines, so no machine is kept."
    if p["kept"] == "LAST":
        names = [s for s, _ in pairs]
        if len(names) == 1:
            return f"In this factory, the only station with at least two machines is {names[0]}."
        return f"In this factory, the stations with at least two machines are {and_list(names)}."
    names = [f"{s}{n}" for s, n in pairs]
    if len(names) == 1:
        return f"In this factory, the only kept machine is {names[0]}."
    return f"In this factory, the kept machines are {and_list(names)}."


class ReserveDef(FeatureDef):
    NAME = "reserve"
    TITLE = "Reserve"
    RESTRICTS_MACHINES = True
    ADDED = "At a station with two or more machines, one machine is now kept for urgent jobs"

    def available(self, spec):
        return any(n >= 2 for n in spec.stations)

    def sample_params(self, spec, rnd):
        return {"prio": rnd.randint(4, 6), "kept": rnd.choice(KEPT)}

    def param_changes(self, spec, p, rnd):
        new = "TOP" if p["kept"] == "LAST" else "LAST"
        changes = [ParamChange("kept", new, f"The machine kept for urgent jobs at a station is now {kept_text(new)}, "
                                            f"instead of {kept_text(p['kept'])}")]
        v = rnd.choice([x for x in (p["prio"] - 1, p["prio"] + 1) if MIN_PRIO <= x <= MAX_PRIO])
        changes.append(ParamChange("prio", v, f"A job is now urgent when its effective priority is {v} or more "
                                              f"urgent, instead of {p['prio']} or more urgent"))
        return changes

    def section(self, spec, p):
        prio = p["prio"]
        conditions = and_list([text for _, text in not_idle_conditions(spec)], "or")
        parts = [f"A job is urgent at a moment when its effective priority at that moment is {prio} or more urgent "
                 f"(see Jobs), that is, a priority {urgent_range(spec, prio)}. At a station with at least two "
                 "machines, one machine is kept for urgent jobs. A station with one machine keeps no machine."
                 + ("" if p["kept"] == "TOP" else " " + factory_text(spec, p))]
        if p["kept"] == "LAST":
            parts.append(
                "The machine kept is the only idle machine of the station, when exactly one machine of the station "
                "is idle. When two or more machines of the station are idle, or none, no machine is kept. In the "
                "dispatch step, a job of the queue of the station that is not urgent cannot start on the kept "
                "machine, and an urgent job can (see Ticks). The number of idle machines is counted each time the "
                "dispatch step looks for a job that can start, so that when two or more machines of the station are "
                "idle, a job that is not urgent can start on one of them, and the next job then finds only one idle "
                "machine."
                + (" Only the machines that hold no job and count as idle in the dispatch step at that moment are "
                   "counted as idle, in this rule and in the `RESERVE` line of the report (see Ticks), so that a "
                   f"machine is not counted when {conditions}." if conditions else ""))
            if spec.preempts():
                parts.append(
                    "The reserve never keeps a job from preempting: when no job of the queue of the station can start, "
                    "the first job of the queue in rule order can preempt a job on any machine of the station by the "
                    "rules of the Dispatching rule section, also when it is not urgent and the kept machine of the "
                    "station stays idle."
                    + (" A pin can still keep the job from preempting (see Pinning): a job that its pin restricts and "
                       "whose pin machine is the kept machine preempts no job." if spec.has("pinning") else ""))
        else:
            parts.append(
                "The machine kept is the machine of the station with the highest number, whatever its state. "
                + factory_text(spec, p) + " A job that is not urgent never starts on the kept machine of its station, "
                "and it can start on the other idle machines of the station (see Ticks). An urgent job can start on "
                "every machine of the station."
                + (" In the `RESERVE` line of the report, the kept machine is counted as idle only when it holds no job "
                   "and counts as idle in the dispatch step (see Ticks), so that it is not counted when "
                   f"{conditions}." if conditions else ""))
            if spec.preempts():
                parts.append(
                    "A job that is not urgent cannot preempt the job on the kept machine either: when the first job of "
                    "the queue in rule order is not urgent, it can only preempt a job on another machine of the "
                    "station, by the rules of the Dispatching rule section, as if the kept machine were not part of "
                    "the station. An urgent job can preempt a job on any machine of the station."
                    + (" A pin can still keep a job, urgent or not, from preempting (see Pinning)."
                       if spec.has("pinning") else ""))
        return "\n\n".join(parts)

    def step_notes(self, spec, p):
        return {"DISPATCH": ["The reserve can keep a job that is not urgent from starting on an idle machine (see "
                             "Reserve)."]}

    def report_lines(self, spec, p):
        counted = "counted as idle (see Reserve)" if not_idle_conditions(spec) else "was idle"
        if p["kept"] == "LAST":
            idle = f"exactly one machine of the station {counted}"
        else:
            idle = f"its machine with the highest number {counted}"
        return ["A line per station, in the order of the station letters: `RESERVE <station> <kept>`, where kept is "
                "the number of ticks at the end of whose dispatch step the station had at least two machines, "
                f"{idle}, and its queue held a job that is not urgent."]

    def shape_route(self, gen, p, route, focus):
        """In focus, most operations go to stations with at least two machines, where a machine is kept."""
        multi = [s for s, n in zip(gen.spec.station_names(), gen.spec.stations) if n >= 2]
        if not focus or not multi:
            return route
        return [gen.rnd.choice(multi) + token[1:] if gen.is_operation(token) and gen.chance(0.6) else token
                for token in route]
