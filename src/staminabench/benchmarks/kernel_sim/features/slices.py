"""Time slices by priority (see engine/features/slices.py)."""

from staminabench.benchmarks.kernel_sim.features.base import FeatureDef, ParamChange

EXTRAS = range(-2, 4)
BANDS = range(3)


def ranges(spec):
    """The priorities of the three bands, from the most urgent band to the least urgent one."""
    return ("7 to 9", "4 to 6", "1 to 3") if spec.urgent == "HIGH" else ("1 to 3", "4 to 6", "7 to 9")


def band_phrase(spec, n: int) -> str:
    """The band n of effective priorities, as the end of `when it is ...`."""
    return f"from {ranges(spec)[n]}"


def by_band(spec, values) -> str:
    """`a when the effective priority of the process is from ...; b when it is ...; and c when it is ...`."""
    return (f"{values[0]} when the effective priority of the process is {band_phrase(spec, 0)}, the three most "
            f"urgent priorities; {values[1]} when it is {band_phrase(spec, 1)}; and {values[2]} when it is "
            f"{band_phrase(spec, 2)}, the three least urgent priorities")


def number(v: int) -> str:
    return f"−{-v}" if v < 0 else str(v)


def extra_text(v: int) -> str:
    if v == 0:
        return "as long as that of the policy"
    ticks = "1 tick" if abs(v) == 1 else f"{abs(v)} ticks"
    return f"{ticks} {'longer' if v > 0 else 'shorter'} than that of the policy"


class SlicesDef(FeatureDef):
    NAME = "slices"
    TITLE = "Time slices by priority"
    ADDED = "The time slice of a process now depends on its effective priority"

    def sample_params(self, spec, rnd):
        while True:
            extra = tuple(rnd.choice(EXTRAS) for _ in BANDS)
            if any(extra):
                return {"extra": extra}

    def param_changes(self, spec, p, rnd):
        n = rnd.randrange(len(BANDS))
        old = p["extra"][n]
        new = rnd.choice([v for v in EXTRAS if v != old and abs(v - old) <= 2])
        extra = tuple(new if k == n else v for k, v in enumerate(p["extra"]))
        return [ParamChange("extra", extra, f"The time slice of a process whose effective priority is "
                                            f"{band_phrase(spec, n)} is now {extra_text(new)}, instead of "
                                            f"{extra_text(old).replace(' than that of the policy', '')}")]

    def section(self, spec, p):
        values = [number(v) for v in p["extra"]]
        return ("The length of the time slice of a process depends on its effective priority. Whenever the "
                "completion step checks whether a process has run a whole time slice, the length of its time slice "
                "is max(1, s + k), where s is the time slice that the Scheduling policy section gives for the "
                f"process and k is {by_band(spec, values)}. The effective priority is the one at the moment of the "
                "check, so the length can change while the process runs. A process has run a whole time slice when "
                "the number of ticks that it has run in its time slice is at least this length.\n\n"
                "These rules apply to every scheduling policy with time slices. A policy without time slices is not "
                "affected.")
