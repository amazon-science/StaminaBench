"""Sleeping ports (see engine/features/sleep.py)."""

from staminabench.benchmarks.router_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.texts import and_list, ticks_text

IDLES = (2, 3, 4)


class SleepDef(FeatureDef):
    NAME = "sleep"
    TITLE = "Sleeping ports"
    ADDED = "A port that stays idle with an empty queue now falls asleep, and wakes when packets come for it"

    def sample_params(self, spec, rnd):
        return {"idle": rnd.choice(IDLES), "wake": rnd.choice((1, 2)), "wake_on": rnd.choice(("QUEUE", "ROUTE"))}

    def param_changes(self, spec, p, rnd):
        idle = rnd.choice([v for v in IDLES if v != p["idle"]])
        return [
            ParamChange("wake_on", "ROUTE", "A sleeping port now wakes as soon as the route of a packet to it is "
                                            "found")
            if p["wake_on"] == "QUEUE" else
            ParamChange("wake_on", "QUEUE", "A sleeping port now wakes only when a packet enters its queue"),
            ParamChange("idle", idle, f"A port now falls asleep after {idle} idle tally steps in a row instead of "
                                      f"{p['idle']}"),
            ParamChange("wake", 3 - p["wake"], f"A waking port now becomes idle {ticks_text(3 - p['wake'])} after "
                                               f"it wakes instead of {p['wake']}"),
        ]

    def wake_text(self, p) -> str:
        if p["wake_on"] == "QUEUE":
            return ("When a packet enters the queue of a port that is `ASLEEP`, the port wakes, right after the "
                    "`FORWARD` event of the packet: the simulator writes `WAKE <port>`, and the port enters the "
                    "state `WAKING`. A packet that asks to enter the queue of an `ASLEEP` port and is dropped does "
                    "not wake it.")
        return ("When the forwarding step finds the route of a packet and its out port is `ASLEEP`, the port wakes at "
                "once, before the packet asks to enter its queue: the simulator writes `WAKE <port>`, and the port "
                "enters the state `WAKING`. The port wakes even when the packet is then dropped and does not enter "
                "its queue.")

    def before_wake_text(self, spec) -> str:
        """ROUTE: the rules of the Forwarding section on the out port that act before the wake, and those after it."""
        before = [words for name, key, value, words in (
            ("blackhole", None, None, "dropped with the reason `NULLED` (see Null routes)"),
            ("recursive", "miss", "DROP", "dropped with the reason `NOVIA` (see Recursive routes)"),
            ("backpressure", None, None, "held (see Backpressure)"),
            ("vlan", "miss", "DROP", "dropped with the reason `VLAN` on its out port (see VLANs)"))
            if spec.has(name) and (key is None or spec.param(name, key) == value)]
        moved = [words for name, words in (("ecmp", "the pick of Equal-cost paths"),
                                           ("spill", "the spill of Overflow ports")) if spec.has(name)]
        after = [words for name, key, value, words in (
            ("tunnel", "over", "DROP", "dropped with the reason `OVERSIZE` (see Tunnels)"),
            ("arp", None, None, "parked or dropped with the reason `UNRESOLVED` (see Neighbor resolution)"))
            if spec.has(name) and (key is None or spec.param(name, key) == value)]
        text = ""
        if before:
            text += (f" A packet that is {and_list(before, 'or')} wakes no port: these rules act before the wake, and "
                     "the wake acts only on a packet that they let go on.")
        if moved:
            text += f" The port that wakes is the out port after {and_list(moved)}."
        if after:
            text += (f" A packet that is {and_list(after, 'or')} after the wake has woken its out port all the "
                     "same.")
        return text

    def section(self, spec, p):
        aging = (" This happens before packets are dropped for their wait (see Queue aging), so a queue that those "
                 "drops empty does not count as empty in this tally step." if spec.has("aging") else "")
        wake = p["wake"]
        routed = ""
        if p["wake_on"] == "ROUTE":
            routed += self.before_wake_text(spec)
            if spec.has("arp"):
                routed += (" A packet that is parked once its route is found wakes its out port in the same way (see "
                           "Neighbor resolution).")
            unrouted = [text for name, text in (
                ("arp", "a parked packet that asks to enter the queue when its resolution ends (see Neighbor "
                        "resolution)"),
                ("mirror", "a copy (see Port mirroring)"),
                ("multicast", "a packet that goes to the member ports of its group or one of its replicas (see "
                              "Groups)"))
                if spec.has(name)]
            if unrouted:
                givers = [words for feature, words in (("pbr", "a policy route (see Policy routes)"),
                                             ("pinning", "a pin (see Flow pinning)")) if spec.has(feature)]
                found = (f" or the port of {and_list(givers, 'or')}, which wakes it as a route does" if givers
                         else "")
                routed += (" Only the forwarding step wakes a port, when it finds the route of a packet to it"
                           f"{found}: a packet that enters the queue of an `ASLEEP` port in another way, such as "
                           f"{and_list(unrouted, 'or')}, does not wake it, and the port stays `ASLEEP`.")
        parts = [
            "Each port has an idle count, which is 0 at tick 0. In the tally step, after the waits and the busy "
            "ticks grew, the ports are taken one after another in port order: the idle count of a port that is "
            "`IDLE` and whose queue is empty grows by 1, and the idle count of any other port becomes 0. When the "
            f"idle count of a port reaches {p['idle']}, the port falls asleep at once: the simulator writes `SLEEP "
            "<port>`, the port enters the state `ASLEEP`, and its idle count becomes 0." + aging,
            "A port that is `ASLEEP` or `WAKING` sends no packet: it is not `IDLE`, so the sending step passes it "
            "over. It still receives packets, and a packet that arrives on it waits in the ingress queue as usual. "
            "The routes to it are taken as usual. " + self.wake_text(p) + routed + " A port that wakes at tick t "
            f"stays `WAKING` until the sending step of tick t + {wake}: at the start of that sending step, before any "
            "port begins to send a packet, it becomes `IDLE`, and it may begin to send a packet in that step. "
            "Packets that enter the queue of a `WAKING` port do not change that tick.",
        ]
        if spec.has("linkdown"):
            parts[-1] += (" A `DOWN` command for a port that is `ASLEEP` or `WAKING` takes its link down as for any "
                          "port that is not `DOWN`: the port enters the state `DOWN`, and a `WAKING` port no longer "
                          "becomes `IDLE` at the end of its wake. An `UP` command makes the port `IDLE`, as for any "
                          "`DOWN` port.")
        return "\n\n".join(parts)

    def events(self, spec, p):
        return [Event("SLEEP", "port", "The port fell asleep."),
                Event("WAKE", "port", "The port began to wake up.")]

    def port_states(self, spec, p):
        return [("ASLEEP", "it sleeps and sends no packet (see Sleeping ports)"),
                ("WAKING", "it is waking up and sends no packet (see Sleeping ports)")]

    def out_rules(self, spec, p):
        if p["wake_on"] == "ROUTE":
            return ["When the out port is `ASLEEP`, it wakes (see Sleeping ports)."]
        return []

    def step_notes(self, spec, p):
        return {"SENDING": ["Before any port begins to send, every `WAKING` port whose wake ends at tick t becomes "
                            "`IDLE` (see Sleeping ports)."],
                "TALLY": ["Then ports that were idle long enough fall asleep (see Sleeping ports)."]}

    def port_report_fields(self, spec, p):
        return ["`<sleeps>` is the number of times that the port fell asleep"]

    def shape(self, gen, p, focus):
        if not focus:
            return
        for k in gen.packets:
            if gen.chance(0.4):
                k.tick = gen.rnd.randint(0, 16)
        gen.packets.sort(key=lambda k: k.tick)
