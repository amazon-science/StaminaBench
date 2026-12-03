"""Device queues (see engine/features/ioqueue.py)."""

from staminabench.benchmarks.kernel_sim.features.base import Event, FeatureDef, ParamChange

DEPTHS = (1, 2, 3)


def requests_text(n: int) -> str:
    return "1 request" if n == 1 else f"{n} requests"


class IoqueueDef(FeatureDef):
    NAME = "ioqueue"
    TITLE = "Device queues"
    REQUIRES = ("devices",)
    ADDED = ("The queue of a device now holds a limited number of requests, and a request that finds it full waits "
             "in the overflow list of the device")

    def sample_params(self, spec, rnd):
        return {"depth": rnd.choice((1, 1, 2))}

    def param_changes(self, spec, p, rnd):
        depth = rnd.choice([d for d in (p["depth"] - 1, p["depth"] + 1) if d in DEPTHS])
        return [ParamChange("depth", depth, f"The queue of a device now holds at most {requests_text(depth)} "
                                            f"instead of {p['depth']}")]

    def section(self, spec, p):
        depth = requests_text(p["depth"])
        return "\n\n".join([
            f"The queue of every device holds at most {depth}; the request that the device serves is not in its "
            "queue. When a process makes a request (see Devices) while its device serves another request and the "
            f"queue of the device already holds {depth}, the queue is full, and the request does not join it. The "
            "process blocks: the simulator writes `BLOCK <process> IOFULL`, in place of `BLOCK <process> IO`, and "
            "the process leaves its CPU. Its request joins the tail of the overflow list of the device, which holds "
            "the requests that wait outside the queue, in list order. While its request is in the overflow list, "
            "the process waits for I/O, and its wait ends, as for every request, when the device finishes the "
            "request (see Devices).",
            "Whenever a request leaves the queue of a device, because the device starts it or because its process "
            "terminates (see Termination), and the overflow list of the device is not empty, the first request of "
            "the overflow list leaves the list and joins the tail of the queue: the simulator writes `IO_QUEUE "
            "<process> <device>`, where the process is the one that made the request. When the device starts a "
            "request, this comes right after its `IO_START` event, before anything else happens. A device starts "
            "requests only from its queue, never from its overflow list, and a request that joined the queue this "
            "way is served like every other request of the queue.",
        ])

    def events(self, spec, p):
        return [Event("IO_QUEUE", "process, device", "The request of the process left the overflow list and joined "
                                                     "the queue of the device.")]

    def block_reasons(self, spec, p):
        return [("IOFULL", "an I instruction whose device has a full queue")]

    def termination(self, spec, p):
        return ["When the request of the process is in the overflow list of a device, it leaves the list, and the "
                "simulator writes nothing for it."]

    def report_lines(self, spec, p):
        return ["A line per device, in ascending order: `OVERFLOW <d> <count>`, where count is the number of "
                "requests that joined the overflow list of the device."]

    def shape_program(self, gen, p, prog, focus):
        """In focus, a short first burst and then a long request, so that requests meet at the devices early."""
        if focus:
            prog = gen.insert([f"C{gen.rnd.randint(1, 2)}"] + prog[1:], 0, f"I{gen.rnd.randint(3, 8)}")
            if gen.chance(0.5):
                prog = gen.insert(prog, gen.rnd.choice(gen.c_positions(prog)), gen.io())
        return prog
