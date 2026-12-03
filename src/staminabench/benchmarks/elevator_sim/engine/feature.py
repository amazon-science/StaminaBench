"""The simulator side of an optional feature.

The core calls every feature of the spec at fixed points, in registry order (engine/features/__init__.py), which is
also the order of their sections in the specification. A feature overrides only the hooks it needs and keeps its
own state, keyed by passenger or car, instead of adding attributes to the core's objects.
"""


class Feature:
    NAME = ""
    COMMANDS = ()  # names of the workload commands the feature adds
    CALL_KEYS = ()  # keys the feature adds to CALL commands
    POLICIES = ()  # names of the dispatch policies the feature adds

    def __init__(self, sim, params):
        self.sim = sim
        self.params = params  # key -> value

    # Workload
    def on_call(self, p, fields):
        """A CALL command created passenger `p`, before its CALL event; `fields` holds the command's keys."""

    def command(self, name, fields):
        """Process one of the feature's own commands."""
        raise NotImplementedError

    def before_command(self, name, fields):
        """A command of a feature (not CALL) is about to take effect, before its owner processes it."""

    # Hall calls and the assignment step
    def pick(self, floor, direction, cars):
        """For a feature policy: the car, among the eligible `cars` (in car order), to which the hall call of
        `floor` in `direction` is assigned, or None."""
        raise NotImplementedError

    def eligible(self, car, floor, direction):
        """Whether `car` can be assigned the hall call of `floor` in `direction`."""
        return True

    def candidates(self, floor, direction, cars):
        """The cars among which the policy picks the car of the hall call of `floor` in `direction`, from `cars`, the
        cars that can take it (in car order) after the features before."""
        return cars

    def pick_instead(self, floor, direction, cars):
        """The car among `cars` (the candidates, see `candidates`) to which the hall call of `floor` in `direction`
        goes instead of the dispatch policy's choice, or None to leave the choice to the features after and the
        policy."""
        return None

    def before_assignment(self):
        """The assignment step begins, before the calls with no car are assigned: the feature may take hall calls
        from their cars and assign them again (sim.unassign, sim.choose, sim.assign)."""

    def call_order(self, calls):
        """The hall calls [(floor, direction)] that the assignment step assigns, in the order in which it assigns
        them, from their order after the core and the features before."""
        return calls

    def counts_in_call(self, p):
        """Whether the waiting passenger `p` puts on the hall call of its floor in its direction."""
        return True

    def on_assign(self, floor, direction, car):
        """The hall call of `floor` in `direction` was assigned to `car`, after its ASSIGN event."""

    def on_unassign(self, floor, direction, car):
        """The hall call of `floor` in `direction` lost `car`: it went off or the car lost it."""

    # Cars
    def targets(self, car):
        """Floors that the feature adds to the stops of `car` (see Simulator.stops)."""
        return ()

    def stop_reason(self, car):
        """`car` reached its floor while moving: whether the feature makes it stop there and open."""
        return False

    def passes(self, car):
        """`car` reached its floor while moving: whether the feature makes it go on without stopping, whatever the
        reasons to stop. The features are asked before the reasons."""
        return False

    def passes_calls(self, car):
        """`car` reached its floor while moving, no rider's destination is that floor, no feature's `stop_reason`
        holds, and one of the reasons to stop that are hall calls holds: whether the feature makes it go on past
        them (the core then goes on or halts)."""
        return False

    def travel_ticks(self, car, ticks):
        """The ticks that `car` takes to travel to the next floor, from `ticks`, their number after the core and the
        features before; asked when the car departs and each time it goes on past a floor."""
        return ticks

    def dwell_ticks(self, car, ticks):
        """The ticks that the door of `car` stays open, from `ticks`, their number after the core and the features
        before; asked when the car opens."""
        return ticks

    def hold_door(self, car):
        """`car` is about to close its door in the doors step (its open ticks are used up). Return True to keep it
        open instead; the feature must then let it close later (sim.close) or set its open ticks."""
        return False

    def open_instead(self, car):
        """`car` is about to open its door (Simulator.open). Return True when the feature handles it instead (the
        core then does nothing); the feature must call sim.open again later and return False then."""
        return False

    def close_instead(self, car):
        """`car` is about to close its door (Simulator.close). Return True when the feature handles it instead (the
        core then does nothing); the feature must call sim.close again later and return False then."""
        return False

    def doors_instead(self, car):
        """The doors step reaches `car`, in car order, whatever its state. Return True when the feature handles the
        car in this step instead of the core (the core then does nothing for it)."""
        return False

    def keeps_open_ticks(self, car):
        """`car`, open, has boarded passengers in the doors step: whether its open ticks stay as they are in this
        step instead of going down by 1."""
        return False

    def open_ticks(self, car, ticks):
        """The open ticks of `car` at the end of its doors step, after the boarding, from `ticks`, their number
        after the core (car.left still holds their number at the start of the step) and the features before; the
        car closes when the result is 0 or less."""
        return ticks

    def depart_instead(self, car):
        """The idle `car` is about to take the departure step. Return True when the feature handles the car
        instead this tick (the core then does nothing for it)."""
        return False

    def open_direction(self, car, direction):
        """The direction that `car` takes as it opens, from `direction`, the one after the core and the features
        before."""
        return direction

    def on_reach(self, car):
        """`car` reached a new floor while moving (its floor is set), before the stop check."""

    def on_go_on(self, car):
        """`car`, moving, reached its floor and goes on toward the next floor, after its travel ticks were set."""

    def on_open(self, car):
        """`car` opened its door, after its OPEN event and the ALIGHT events."""

    def on_close(self, car):
        """`car` closed its door, after its CLOSE event and after the hall calls it loses lost it."""

    def on_depart(self, car):
        """`car` departed, after its DEPART event."""

    def on_halt(self, car):
        """`car` halted at its floor without opening, after its HALT event."""

    # Passengers
    def can_board(self, p, car):
        """Whether the waiting passenger `p` may board the open `car` (the core has checked its direction)."""
        return True

    def fits(self, p, car):
        """Whether `p` fits into `car` beside its riders (the core has checked the number of riders)."""
        return True

    def counts_as(self, p, n):
        """The number of riders that passenger `p` counts as for the capacity (see Simulator.riders_count), from
        `n`, the number after the core (1) and the features before."""
        return n

    def board_order(self, passengers, car):
        """The waiting passengers that may board `car` at its floor, in the order in which they try to board, from
        their order after the core (waiting order) and the features before."""
        return passengers

    def on_board(self, p, car):
        """`p` boarded `car`, after its BOARD event."""

    def alights(self, p, car):
        """Whether the rider `p` of `car` alights when the car opens, besides the core's rule (its destination is
        the floor of the car)."""
        return False

    def arrive_instead(self, p, floor):
        """The rider `p` alighted at `floor`, which is its destination. Return True when the feature handles the
        passenger instead of the core, which would put it in the state DONE."""
        return False

    def on_alight(self, p, car):
        """`p` alighted from `car`, after its ALIGHT event and after it arrived or went on."""

    def on_call_event(self, p):
        """`p` began to wait at its floor, right after its CALL event and before the on_wait hooks of every
        feature, which may make it leave the waiting line at once."""

    def on_wait(self, p):
        """`p` began to wait at its floor, after its CALL event."""

    def on_terminate(self, p):
        """`p` terminated, after its termination event and the core's clean-up."""

    # Steps
    def on_step(self, step):
        """A point of the tick: START (before the motion step), MOTION, COMMANDS, ASSIGNMENT, DOORS and DEPARTURE
        (after those steps) and TALLY (after the tally step)."""

    def busy(self):
        """Whether the feature still has work that keeps the simulation going after every passenger terminated and
        every car is idle."""
        return False

    # Report
    def passenger_fields(self, p):
        """Fields the feature appends to the PASSENGER line of `p`."""
        return ()

    def car_fields(self, car):
        """Fields the feature appends to the CAR line of `car`."""
        return ()

    def report(self):
        """Lines the feature adds to the end of the report, after the CAR lines."""
        return ()
