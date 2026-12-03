"""Energy (see engine/features/energy.py)."""

from staminabench.benchmarks.factory_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.factory_sim.features.reserve import not_idle_conditions
from staminabench.benchmarks.factory_sim.texts import and_list

RELEASES = ("NOW", "TICK")
MIN_LIMIT, MAX_LIMIT = 2, 4


def limits(spec):
    """The limits from 2 to 4 that are below the number of machines of the factory, so that the limit can bind."""
    return list(range(MIN_LIMIT, max(MIN_LIMIT, min(MAX_LIMIT, sum(spec.stations) - 1)) + 1))


def release_text(release: str) -> str:
    if release == "TICK":
        return "draws power until the end of that tick"
    return "stops drawing power at once"


class EnergyDef(FeatureDef):
    NAME = "energy"
    TITLE = "Energy"
    ADDED = ("The factory now has a power limit: in the dispatch step, a job starts on an idle machine only while "
             "fewer machines draw power than the limit")

    def sample_params(self, spec, rnd):
        return {"limit": rnd.choice(limits(spec)), "release": rnd.choice(RELEASES),
                "setup_draws": rnd.random() < 0.5}

    def param_changes(self, spec, p, rnd):
        new = "NOW" if p["release"] == "TICK" else "TICK"
        old = "drawing power until the end of that tick" if p["release"] == "TICK" else "stopping at once"
        changes = [ParamChange("release", new, f"A machine that a job leaves now {release_text(new)}, instead of "
                                               f"{old}")]
        if spec.has("setups"):
            changes.append(ParamChange("setup_draws", not p["setup_draws"],
                                       "A machine in a setup now draws no power" if p["setup_draws"] else
                                       "A machine in a setup now draws power"))
        values = [v for v in limits(spec) if v != p["limit"]]
        if values:
            v = rnd.choice(values)
            changes.append(ParamChange("limit", v, f"The power limit is now {v} machines instead of {p['limit']}"))
        return changes

    def section(self, spec, p):
        limit = p["limit"]
        tick = p["release"] == "TICK"
        no_setup = spec.has("setups") and not p["setup_draws"]
        holds = "it holds a job that is not in a setup" if no_setup else "it holds a job"
        if tick:
            draw = (f"At every moment of a tick t, a machine draws power when {holds}, and also when a job left it "
                    "earlier in tick t, for any reason, whether the machine is idle again or holds another job at "
                    "that moment. So a machine that a job leaves draws power until the end of that tick.")
            if any(name != "energy" for name, _ in not_idle_conditions(spec)):
                draw += (" This holds also when the machine does not count as idle in the dispatch step (see Ticks)"
                         + (", for example when it began a maintenance after the job left it." if
                            spec.has("maintenance") else "."))
        else:
            draw = (f"A machine draws power while {holds}. A machine that a job leaves stops drawing power at once, "
                    "whatever the reason why the job left it.")
        unprocessed = [text for text, on in (
            ("while it is down (see Breakdowns)",
             spec.has("breakdowns") and spec.param("breakdowns", "mode") == "STAY"),
            ("in a break tick (see Shifts)", spec.has("shifts") and spec.param("shifts", "mode") == "STOP"),
            ("while it warms up (see Warmup)", spec.has("warmup"))) if on]
        if unprocessed:
            subject = "a machine that holds a job that is not in a setup" if no_setup else "a machine that holds a job"
            draw += (f" Whether the machine processes its job plays no part: {subject} draws power also "
                     f"{and_list(unprocessed, 'or')}.")
        parts = [f"The factory has a power limit of {limit} machines. {draw} The number of machines that draw power "
                 "is counted over all the machines of the factory, at every station."]
        if no_setup:
            parts.append("A machine is in a setup from the `SETUP` event of its job until the end of the last run step "
                         "of the setup, or until that job leaves it before (see Setups). So a job that starts with a "
                         "setup does not make its machine draw power until its setup is done"
                         + (", unless another job left that machine earlier in the tick." if tick else "."))
        elif spec.has("setups"):
            parts.append("A machine in a setup holds a job, so it draws power (see Setups).")
        dispatch = (f"In the dispatch step, while at least {limit} machines draw power, an idle machine that does not "
                    "draw power does not count as idle: no job starts on it, and the machine choice of the dispatch "
                    "step leaves it out (see Ticks). A job that starts on an idle machine makes that machine draw "
                    "power" + (", unless the machine is in a setup then" if no_setup else "")
                    + f", so that once {limit} machines draw power, the dispatch step starts no more jobs on idle "
                    "machines that do not draw power. The machines that draw power are counted each time the "
                    "dispatch step looks for a job that can start, with the machines as they are at that moment.")
        if tick:
            dispatch += (" The power limit never keeps an idle machine that draws power, because a job left it "
                         "earlier in the tick, from counting as idle, and a job that starts on it does not change the "
                         "number of machines that draw power.")
        parts.append(dispatch)
        keep = "The limit never makes a job leave its machine."
        if no_setup:
            keep += (f" So more than {limit} machines can draw power, for example when setups end in a run step: the "
                     f"machines keep their jobs, and no job starts on an idle machine that does not draw power until "
                     f"fewer than {limit} machines draw power.")
        parts.append(keep)
        if spec.preempts():
            preempt = ("A preemption is not a start on an idle machine: the preempting job takes the machine of the "
                       "preempted job, whatever the number of machines that draw power. So while the limit keeps the "
                       "idle machines of a station from counting as idle, the first job of its queue in rule order "
                       "can still preempt a job on a machine of the station, by the rules of the Dispatching rule "
                       "section, as when no machine of the station is idle. When no machine of the station holds a "
                       "job either, no job starts at the station in that case.")
            if not no_setup:
                preempt += " A preemption does not change the number of machines that draw power."
            elif tick:
                preempt += (" After a preemption, the machine draws power until the end of the tick, because the "
                            "preempted job left it in that tick, whether it drew power before or not.")
            else:
                preempt += (" A preemption can change the number of machines that draw power: after it, the machine "
                            "draws power when the preempting job starts without a setup and draws none when it "
                            "starts with one, whether the machine drew power before or not.")
            parts.append(preempt)
        return "\n\n".join(parts)

    def step_notes(self, spec, p):
        return {"DISPATCH": [f"While at least {p['limit']} machines draw power, an idle machine that does not draw "
                             "power does not count as idle in this step (see Energy)."]}

    def report_lines(self, spec, p):
        return [f"`ENERGY <peak> <full>`, where peak is the largest number of machines that drew power at the end of "
                f"a dispatch step, over all the dispatch steps of the run, and full is the number of ticks at the end "
                f"of whose dispatch step at least {p['limit']} machines drew power."]
