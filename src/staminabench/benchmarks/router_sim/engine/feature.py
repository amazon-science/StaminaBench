"""The simulator side of an optional feature.

The core calls every feature of the spec at fixed points, in registry order (engine/features/__init__.py), which is
also the order of their sections in the specification. A feature overrides only the hooks it needs and keeps its
own state, keyed by packet, port or route, instead of adding attributes to the core's objects.
"""


class Feature:
    NAME = ""
    COMMANDS = ()  # names of the workload commands the feature adds
    PACKET_KEYS = ()  # keys the feature adds to PACKET commands
    ROUTE_KEYS = ()  # keys the feature adds to ROUTE commands
    POLICIES = ()  # names of the scheduling policies the feature adds
    DROPS = ()  # names of the drop rules the feature adds
    LOOKUPS = ()  # names of the lookup rules the feature adds

    def __init__(self, sim, params):
        self.sim = sim
        self.params = params  # key -> value

    # Workload
    def on_new_packet(self, packet):
        """`packet` was created (sim.new_packet), by a PACKET command or by a feature, before any event about it."""

    def on_packet(self, packet, fields):
        """A PACKET command created `packet`, before its ARRIVE event; `fields` holds the command's keys. Read keys
        here; write no event."""

    def arrive_instead(self, packet):
        """A PACKET command created the waiting `packet`, after every on_packet, before its ARRIVE event. Return True
        when the feature takes care of it instead (drops it, or makes it arrive later with sim.arrive); the core then
        writes no ARRIVE event, and the features after this one are not asked."""
        return False

    def on_arrive(self, packet):
        """`packet` arrived on a port of the router, after its ARRIVE event; it is waiting. The feature may drop it
        (sim.drop); the features after it are not asked then."""

    def on_route(self, route, fields):
        """A ROUTE command created `route` or changed its port, after its ROUTE_SET event. A feature command that
        sets a route the same way (NULL) calls it too, with its own fields."""

    def command(self, name, fields):
        """Process one of the feature's own commands."""
        raise NotImplementedError

    def before_command(self, name, fields):
        """A command of a feature (not PACKET or ROUTE) is about to take effect, before its owner processes it."""

    # Forwarding
    def forwardable(self, packet):
        """Whether the waiting `packet` may be forwarded in this forwarding step."""
        return True

    def ingress_order(self, packets):
        """The waiting packets that may be forwarded, in the order in which the forwarding step takes them, from
        their order after the ingress order and the features before."""
        return packets

    def ingress_first(self, packet):
        """A sort key of `packet` that comes on top of the ingress order and of every ingress_order: after them, the
        packets are sorted by the keys of all the features, in registry order, with a stable sort. The default, 0,
        keeps the order."""
        return 0

    def fwd_slots(self, slots):
        """The number of packets that this forwarding step takes, from `slots`, their number after the core (`fwd`)
        and the features before."""
        return slots

    def forward_instead(self, packet):
        """The forwarding step took `packet` (it used a slot) and is about to look up its route. Return True when the
        feature takes care of it instead (drops it, delivers it, ...); the core then does nothing more for it, and
        the features after this one are not asked."""
        return False

    def usable_route(self, route, packet):
        """Whether `packet`, whose destination matches `route`, may take that route."""
        return True

    def choose(self, routes, packet):
        """For a feature lookup rule: the route that `packet` takes, of `routes`, the routes that match its
        destination and that it may take, in route order (not empty)."""
        raise NotImplementedError

    def take_route(self, packet, route):
        """The route that the forwarding step found for `packet`, from `route`, the route that the lookup rule and
        the features before gave (None when it has none). Asked after the lookup, before the hits grow."""
        return route

    def route_instead(self, packet, route):
        """`packet` takes `route`, whose hits grew, before its out port is found (`route.port` may name no port of
        the router, such as a null route's). Return True when the feature takes care of the packet instead (drops
        it, ...); the core then does nothing more for it, and the features after this one are not asked."""
        return False

    def out_port(self, packet, route, port):
        """The port that `packet`, which takes `route`, is sent to, from `port`, the port after the route and the
        features before. Return None when the feature took care of the packet instead (dropped it, ...)."""
        return port

    # Queues
    def admit_instead(self, packet, port):
        """`packet` asks to enter the queue of `port` (sim.admit), which is now its out port, before any refuse.
        Return True when the feature takes care of it instead (drops it, splits it, ...); the core then does nothing
        more for it, and the features after this one are not asked."""
        return False

    def refuse(self, port, packet):
        """`packet` asks to enter the queue of `port`. Return a drop reason when the feature drops it before the
        buffer is checked, else None."""
        return None

    def room(self, port, packet, room):
        """The bytes that the queue of `port` has room for when `packet` asks to enter it, from `room`, their number
        after the core (`buffer` minus the bytes of the queued packets) and the features before. Dropping a queued
        packet of `port` must give the room its bytes back."""
        return room

    def fits(self, port, packet, victims):
        """Whether `packet` fits the queue of `port` by the feature's rule, besides its room in bytes, once the queued
        packets `victims` have left the queue (sim.fits, sim.admit). The default, True, adds no condition."""
        return True

    def victims(self, port, packet):
        """For a feature drop rule: the queued packets of `port` that may be dropped to make room for `packet`, in
        the order in which they are dropped."""
        raise NotImplementedError

    def before_queue(self, packet, port):
        """`packet` is about to enter the queue of `port` (sim.enqueue), which does not hold it yet; no event is
        written."""

    def on_queue(self, packet):
        """`packet` entered the queue of its out port, after its FORWARD event."""

    # Sending
    def rank(self, packets, port):
        """For a feature scheduling policy: the queued packets of `port` that it may send, in the order in which it
        considers them."""
        raise NotImplementedError

    def port_order(self, ports):
        """The ports in the order in which the sending step takes them, from their order after the core (port order)
        and the features before."""
        return ports

    def transmit_order(self, ports):
        """The ports in the order in which the transmission step takes them, from their order after the core (port
        order) and the features before."""
        return ports

    def send_candidates(self, port, packets):
        """The queued packets that the idle `port` considers when it looks for a packet to send, before can_send,
        from `packets`: its queue and the packets that the features before added. A packet of another port's queue
        that `port` begins to send leaves that queue, and `port` becomes its out port (sim.start_send)."""
        return packets

    def sends(self, port):
        """Whether the idle `port` may begin to send a packet in this sending step."""
        return True

    def can_send(self, port, packet):
        """Whether the idle `port` may send its queued `packet`."""
        return True

    def send_order(self, packets, port):
        """The queued packets that `port` may send, in the order in which it considers them, from their order after
        the scheduling policy and the features before."""
        return packets

    def send_first(self, packet):
        """A sort key of the queued `packet` that comes on top of the scheduling policy and of every send_order:
        after them, the packets are sorted by the keys of all the features, in registry order, with a stable sort.
        The default, 0, keeps the order."""
        return 0

    def send_instead(self, port, packet):
        """The idle `port`, which may send in this sending step, found `packet` (None when it found none). Return
        True when the feature does something else with the port instead (the core then does not send `packet`)."""
        return False

    def send_ticks(self, port, packet, ticks):
        """The ticks that `port` takes to send `packet`, from `ticks`, their number after the core and the features
        before; asked when the port begins to send it."""
        return ticks

    def stands_still(self, port):
        """Whether the remaining ticks of the busy `port` stand still in this transmission step: they do not go down,
        and no feature's transmit_instead is asked for it."""
        return False

    def transmit_instead(self, port):
        """The transmission step reaches the busy `port`. Return True when the feature handles the port in this step
        instead of the core (its remaining ticks then do not go down)."""
        return False

    def on_send(self, port, packet):
        """`port` began to send `packet`, after its SEND event."""

    def on_sent(self, port, packet):
        """`port` sent `packet` and is idle, after its SENT event."""

    def on_requeue(self, port, packet):
        """`port` stopped sending `packet`, which is queued again (sim.requeue)."""

    def on_drop(self, packet, was, reason):
        """`packet` was dropped, after its DROP event; `was` is its state before (WAITING, QUEUED or SENDING)."""

    # Ticks
    def skips_step(self, step):
        """Whether the step `step` (TRANSMISSION, COMMANDS, FORWARDING, SENDING, TALLY) does not take place at this
        tick: the core does not run it, and no feature's before_step or on_step is called for it."""
        return False

    def before_step(self, step):
        """A step of the tick begins: TRANSMISSION, COMMANDS, FORWARDING, SENDING, TALLY."""

    def on_step(self, step):
        """A step of the tick ends: START (before the end check), TRANSMISSION, COMMANDS, FORWARDING, SENDING,
        TALLY."""

    # Report
    def packet_fields(self, packet):
        return ()

    def port_fields(self, port):
        return ()

    def port_line(self, port, values):
        """The values of the PORT line of `port` after its name, from `values`: the core's counts and the port_fields
        of every feature (sim.port_values), after the port_line of the features before. A feature may change values
        of the core and of other features, such as counts that a command set back to 0."""
        return values

    def route_fields(self, route):
        return ()

    def report(self):
        return ()
