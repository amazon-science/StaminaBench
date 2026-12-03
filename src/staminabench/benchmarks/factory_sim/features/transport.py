"""Transport (see engine/features/transport.py)."""

from staminabench.benchmarks.factory_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.factory_sim.texts import ticks_text


def vehicles_text(n: int) -> str:
    return "one vehicle, vehicle 1" if n == 1 else "two vehicles, 1 and 2"


def back_summary(back: bool) -> str:
    """The summary of the change to `back`."""
    if back:
        return ("A vehicle now drives back empty after each ride, for as many ticks as the ride, before it is free "
                "again")
    return "A vehicle is now free again as soon as its ride ends, instead of driving back empty"


class TransportDef(FeatureDef):
    NAME = "transport"
    TITLE = "Transport"
    ADDED = "A move to another station now needs a vehicle, and a job that finds no free vehicle waits for one"

    def sample_params(self, spec, rnd):
        return {"vehicles": rnd.choice((1, 2)), "ticks": rnd.choice((1, 2)), "back": rnd.random() < 0.5}

    def param_changes(self, spec, p, rnd):
        n = 3 - p["vehicles"]
        ticks = 3 - p["ticks"]
        return [
            ParamChange("back", not p["back"], back_summary(not p["back"])),
            ParamChange("vehicles", n, f"The factory now has {n} {'vehicle' if n == 1 else 'vehicles'} instead of "
                                       f"{p['vehicles']}"),
            ParamChange("ticks", ticks, f"A ride of a vehicle now takes {ticks_text(ticks)} instead of "
                                        f"{ticks_text(p['ticks'])}"),
        ]

    def section(self, spec, p):
        n = p["ticks"]
        if p["back"]:
            busy = (f"from tick t, at which a job takes it, to tick t + {2 * n}: it carries the job during its "
                    f"move, which ends at tick t + {n}, and then drives back empty for {ticks_text(n)}")
            free_at = f"t + {2 * n}"
        else:
            busy = (f"from tick t, at which a job takes it, to tick t + {n}, at which the move of the job ends")
            free_at = f"t + {n}"
        return "\n\n".join([
            f"The factory has {vehicles_text(p['vehicles'])}. A vehicle is free or busy, and every vehicle is free at "
            "tick 0. A move to another station by a job that has started an operation needs a vehicle, which carries "
            f"the job for {ticks_text(n)} (see Routes). A move to the station "
            "of the operation that the job started last, or by a job that has not started an operation yet, needs "
            "no vehicle.",
            "The vehicle queue holds the jobs that wait for a vehicle (`WAIT <job> VEHICLE`), in the order in which "
            "they began to wait; a job joins it at its tail. A job leaves the vehicle queue when it takes a vehicle "
            "or when it terminates. While a vehicle is free, the vehicle queue is empty, so that a job that moves "
            "to another station takes a free vehicle when there is one.",
            f"A vehicle is busy {busy}, also when the job terminates before. It becomes free again in the vehicle "
            f"step of tick {free_at}. The vehicle step comes right after the wakeups step (see Ticks): first the "
            "vehicles that become free at tick t are free, and then, as long as a vehicle is free and the vehicle "
            "queue is not empty, the first job of the vehicle queue takes the free vehicle with the lowest number. "
            "That job leaves the vehicle queue, the simulator writes `LOAD <job> <vehicle>`, and its wait for a "
            "vehicle becomes the wait for its move, without a wakeup: the simulator writes `WAIT <job> MOVE`, and "
            f"its wait ends at tick t + {n}. For the order of the wakeups (see Ticks), the job began this wait when it "
            "took the vehicle, at its `WAIT <job> MOVE` event, and not at its `WAIT <job> VEHICLE` event. When it "
            "wakes, it enters the queue of the station it moved to.",
        ])

    def transfer_rule(self, spec, p):
        n = p["ticks"]
        return ("Otherwise the job needs a vehicle (see Transport). When a vehicle is free, the job takes the free "
                "vehicle with the lowest number: the simulator writes `LOAD <job> <vehicle>`, and the job waits: the "
                f"simulator writes `WAIT <job> MOVE`, and its wait ends at tick t + {n}, where t is the tick of the "
                "step in which it took the vehicle. When no vehicle is free, the job waits for one: the simulator "
                "writes `WAIT <job> VEHICLE`, and the job joins the tail of the vehicle queue (see Transport). When "
                "the job wakes after its move, it enters the queue of the station it moved to.")

    def events(self, spec, p):
        return [Event("LOAD", "job, vehicle", "The job took the vehicle for its move to another station.")]

    def wait_reasons(self, spec, p):
        return [("VEHICLE", "a move that waits for a free vehicle (see Transport)")]

    def step_notes(self, spec, p):
        return {"WAKE": ["Then the vehicle step happens (see Transport)."]}

    def termination(self, spec, p):
        return ["The job leaves the vehicle queue, if it is in it. A vehicle that carries the job stays busy until "
                "the vehicle step in which it becomes free (see Transport)."]

    def report_lines(self, spec, p):
        return ["A line per vehicle, in ascending order of number: `VEHICLE <vehicle> <rides>`, where rides is the "
                "number of `LOAD` events with the vehicle."]
