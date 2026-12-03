"""Devices (see engine/features/devices.py)."""

from staminabench.benchmarks.kernel_sim.engine.features.devices import COUNT
from staminabench.benchmarks.kernel_sim.features.base import Event, FeatureDef, ParamChange

ORDERS = ("FIFO", "SHORTEST")
FACTORS = (1, 2, 3)


def next_text(p) -> str:
    if p["order"] == "FIFO":
        return "the first request of its queue"
    return ("the shortest request of its queue, the one that needs the fewest ticks of service, and among equally "
            "short ones the first of them in the queue")


class DevicesDef(FeatureDef):
    NAME = "devices"
    TITLE = "Devices"
    ADDED = (f"The machine now has {COUNT} I/O devices, which serve the I instructions of their processes one at a "
             "time, and the new SPAWN key `dev` gives a process its device")

    def sample_params(self, spec, rnd):
        return {"order": rnd.choice(ORDERS), "factors": tuple(rnd.choice((1, 1, 2, 3)) for _ in range(COUNT))}

    def param_changes(self, spec, p, rnd):
        if p["order"] == "FIFO":
            changes = [ParamChange("order", "SHORTEST", "A device now serves the shortest request of its queue next "
                                                        "instead of the first one")]
        else:
            changes = [ParamChange("order", "FIFO", "A device now serves the first request of its queue next "
                                                    "instead of the shortest one")]
        for d in range(1, COUNT + 1):
            old = p["factors"][d - 1]
            new = rnd.choice([f for f in FACTORS if f != old])
            factors = tuple(new if k == d - 1 else f for k, f in enumerate(p["factors"]))
            changes.append(ParamChange("factors", factors, f"Device {d} now has factor {new} instead of {old}"))
        return changes

    def section(self, spec, p):
        child = (" A child that an F instruction creates has the device of the process that created it, or no device "
                 "when that process has none." if spec.has("fork") else "")
        factors = ", and ".join(f"device {d} has factor {f}" for d, f in enumerate(p["factors"], 1))
        return "\n\n".join([
            f"The machine has {COUNT} I/O devices, numbered from 1 to {COUNT}. The key `dev=<d>` of a SPAWN command "
            f"gives its process device d. A process that a SPAWN command without `dev` creates has no device.{child} "
            "A process without a device does its I instructions as the Instructions section says, and the rest of "
            "this section does not apply to it.",
            "An instruction `I<n>` of a process with a device is a request to its device. The process blocks: the "
            "simulator writes `BLOCK <process> IO`" + (
                ", or `BLOCK <process> IOFULL` when the queue of its device is full (see Device queues)"
                if spec.has("ioqueue") else "") + ", and the process leaves its CPU. Its wait ends when the device "
            "finishes the request, and not at the tick that the Instructions section gives. A process has at most "
            "one request at a time.",
            "A device serves at most one request at a time, and it is idle when it serves none. The requests that "
            "wait for a device are in its queue, in queue order. On a device of factor f, a request of `I<n>` needs "
            f"n × f ticks of service: {factors}. A request that the device starts at tick s ends at tick "
            "s + n × f. The device serves it until it finishes it in the wakeups step of that tick, or until it "
            "stops it because its process terminated (see Termination).",
            "When a process makes a request and its device is idle, the device starts the request at once: the "
            "simulator writes `IO_START <process> <device>` right after the `BLOCK` event. Otherwise the request "
            "joins the tail of the queue of the device" + (", unless the queue is full (see Device queues)"
                                                          if spec.has("ioqueue") else "") + ".",
            "In the wakeups step of tick t (see Ticks), each device whose request ends at tick t finishes it, one "
            "device after another in ascending order of device number. When a "
            "device finishes a request, the wait of its process ends, so that the process wakes (see Processes). "
            f"Then, when its queue is not empty, the device at once starts {next_text(p)}: the request leaves the "
            "queue, and the simulator writes `IO_START <process> <device>`. Only then does the next device finish "
            "its request." + (
                " When the process of the finished request is killed instead of waking (see Killing), the request "
                "counts as finished, the termination of the process comes first, with every event of it, and the "
                "device starts its next request after it." if spec.has("kill") and spec.param("kill", "blocked")
                == "ON_WAKE" else "") + (
                " When the process of the finished request wakes while it is swapped out, it gets a block or waits "
                "for memory (see Swapping), with every event of that, before the device starts its next request."
                if spec.has("swap") else ""),
        ])

    def spawn_keys(self, spec, p):
        return [("dev=<device>", f"In `dev=<device>`, the device is a number from 1 to {COUNT}.")]

    def events(self, spec, p):
        return [Event("IO_START", "process, device", "The device started to serve the request of the process.")]

    def step_notes(self, spec, p):
        return {"WAKE": ["Then the devices finish the requests that end at tick t (see Devices)."]}

    def termination(self, spec, p):
        return ["When the process has a request at a device, the request is cancelled. A request that waits in the "
                "queue of the device leaves the queue. When the device serves the request, the device stops it, "
                "without finishing it, and, when its queue is not empty, starts its next request at once by the "
                "rules of Devices, writing `IO_START`."]

    def report_lines(self, spec, p):
        return ["A line per device, in ascending order: `DEVICE <d> <done> <busy>`, where done is the number of "
                "requests that the device finished, and busy is the number of ticks in which it served a request. A "
                "device serves a request in every tick from the tick at which it starts the request to the tick "
                "before the one at which it finishes or stops it, and only the ticks before the tick at which the "
                "simulation ended count."]

    def shape_program(self, gen, p, prog, focus):
        if focus:
            for _ in range(gen.rnd.randint(1, 2)):
                prog = gen.insert(prog, gen.rnd.choice(gen.c_positions(prog)), gen.io())
        return prog

    def spawn_fields(self, gen, p, name, focus):
        focus = focus or gen.focused("ioqueue")  # its focus is also a focus on devices
        if not gen.chance(0.9 if focus else 0.6):
            return []
        d = 1 if gen.chance(0.9 if gen.focused("ioqueue") else 0.65 if focus else 0.5) else 2  # ioqueue: crowd one
        return [f"dev={d}"]
