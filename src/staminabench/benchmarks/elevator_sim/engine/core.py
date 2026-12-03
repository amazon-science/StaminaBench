"""The simulator: floors, cars, passengers, hall calls, the dispatch policies, the steps of a tick and the report,
with hooks that call the optional features."""

import json
import sys

from .core_names import (CAR_LETTERS, DONE, DOWN, IDLE, MOVING, NONE, OPEN, RIDING, TERMINATED, UP,  # noqa: F401
                         WAITING, beyond, opposite, step_of)
from .features import FEATURES

DIRECTIONS = (UP, DOWN)


class Passenger:
    def __init__(self, name, origin, dest, order, created):
        self.name = name
        self.origin = origin  # the floor of its CALL command
        self.dest = dest  # its destination floor
        self.order = order  # creation index
        self.created = created  # tick of creation
        self.state = None  # set when it begins to wait
        self.floor = None  # the floor where it waits, while it waits
        self.car = None  # the car it rides, while it rides
        self.wno = None  # its waiting number: the order in which passengers began to wait
        self.wait = 0  # ticks it waited at floors
        self.ride = 0  # ticks it rode in cars
        self.finish = None  # tick at which it terminated

    def direction(self):
        """The direction of the trip of a waiting passenger, from the floor where it waits."""
        return UP if self.dest > self.floor else DOWN


class Car:
    def __init__(self, name, index, floor):
        self.name = name
        self.index = index  # position in car order
        self.floor = floor  # the floor where it is, or that it last reached or departed from while it moves
        self.dir = NONE
        self.state = IDLE
        self.left = 0  # while moving: ticks until it reaches the next floor; while open: ticks until it closes
        self.riders = []  # in boarding order
        self.floors = 0  # floors travelled
        self.opens = 0  # OPEN events
        self.idle_since = 0  # tick at which it last became idle


def parse_line(line):
    name, *pairs = line.split()
    fields = dict(pair.split("=", 1) for pair in pairs)
    return name, fields


class CorePolicy:
    """NEAREST, LEAST or ROUND: which car gets a hall call in the assignment step."""

    def __init__(self, sim, name):
        self.sim = sim
        self.name = name

    def pick(self, floor, direction, cars):
        sim = self.sim
        if self.name == "NEAREST":
            return sim.best(cars, lambda c: sim.distance(c, floor))
        if self.name == "LEAST":
            return sim.best(cars, lambda c: (len(sim.calls_of(c)), sim.distance(c, floor)))
        # ROUND: the first eligible car after the car of the previous ROUND assignment, in car order, wrapping
        n = len(sim.cars)
        for k in range(1, n + 1):
            car = sim.cars[(sim.round_last + k) % n]
            if car in cars:
                sim.round_last = car.index
                return car
        return None


class FeaturePolicy:
    """A policy that a feature adds: the feature picks the car."""

    def __init__(self, feature):
        self.feature = feature

    def pick(self, floor, direction, cars):
        return self.feature.pick(floor, direction, cars)


class Simulator:
    def __init__(self, spec, lenient=False):
        self.spec = spec
        # Lenient: commands and keys of features that the spec lacks do nothing, as in a simulator that ignores
        # them. Only the generation of witnesses uses it.
        self.lenient = lenient
        self.t = 0
        self.n_floors = spec["floors"]
        self.cars = [Car(CAR_LETTERS[k], k, spec["starts"][k]) for k in range(spec["cars"])]
        self.car_by_name = {c.name: c for c in self.cars}
        self.passengers = []  # creation order
        self.by_name = {}
        self.hall = {f: [] for f in range(self.n_floors)}  # waiting passengers of each floor, in waiting order
        self.assigned = {}  # (floor, direction) -> car
        self.wait_no = 0
        self.round_last = -1  # index of the car of the last ROUND assignment
        self.events = []
        self.commands = []
        self.next_command = 0
        self.features = [FEATURES[name](self, params) for name, params in spec["features"].items()]
        self.by_feature = {f.NAME: f for f in self.features}
        self.command_owner = {name: f for f in self.features for name in f.COMMANDS}
        owners = [f for f in self.features if spec["policy"] in f.POLICIES]
        self.policy = FeaturePolicy(owners[0]) if owners else CorePolicy(self, spec["policy"])

    # ------------------------------------------------------------------
    # Helpers for the features
    # ------------------------------------------------------------------

    def emit(self, *parts):
        self.events.append(" ".join(str(p) for p in (self.t,) + parts))

    def feature(self, name):
        return self.by_feature.get(name)

    def live(self):
        return [p for p in self.passengers if p.state not in TERMINATED]

    def distance(self, car, floor):
        return abs(car.floor - floor)

    def tie(self, car):
        """The tie-break between cars that a policy ranks equal: car order, or idle cars first."""
        if self.spec["ties"] == "IDLE":
            return (car.state != IDLE, car.index)
        return (car.index,)

    def best(self, cars, key):
        """The car of `cars` with the smallest `key`, and among equal ones the first by the tie-break."""
        return min(cars, key=lambda c: (key(c), self.tie(c)))

    def in_call(self, p):
        return all(f.counts_in_call(p) for f in self.features)

    def call_on(self, floor, direction):
        """Whether the hall call of `floor` in `direction` is on: a passenger waits there to go that way."""
        return any(p.direction() == direction and self.in_call(p) for p in self.hall[floor])

    def first_wno(self, floor, direction):
        return min(p.wno for p in self.hall[floor] if p.direction() == direction and self.in_call(p))

    def on_calls(self):
        """The hall calls that are on, in the order of the waiting numbers of their first passengers."""
        calls = [(f, d) for f in range(self.n_floors) for d in DIRECTIONS if self.call_on(f, d)]
        return sorted(calls, key=lambda c: self.first_wno(*c))

    def calls_of(self, car):
        return [c for c, owner in self.assigned.items() if owner is car]

    def stops(self, car):
        """The floors that `car` has work at: the destinations of its riders, the floors of the hall calls
        assigned to it and the floors that features add."""
        floors = {p.dest for p in car.riders} | {f for f, _ in self.calls_of(car)}
        for f in self.features:
            floors |= set(f.targets(car))
        return floors

    def work_beyond(self, car, floor, direction):
        return any(beyond(floor, s, direction) for s in self.stops(car))

    def counts_as(self, p):
        """The number of riders that passenger `p` counts as: 1, unless features make it more."""
        n = 1
        for f in self.features:
            n = f.counts_as(p, n)
        return n

    def riders_count(self, car):
        """The number of riders of `car`, each rider counted as the number of riders it counts as."""
        return sum(self.counts_as(p) for p in car.riders)

    def has_room(self, car, p=None):
        """Whether `car` has room for one more passenger (`p`, when given)."""
        if self.riders_count(car) >= self.spec["capacity"]:
            return False
        return p is None or all(f.fits(p, car) for f in self.features)

    def travel_ticks(self, car):
        ticks = self.spec["travel"]
        for f in self.features:
            ticks = f.travel_ticks(car, ticks)
        return ticks

    def dwell_ticks(self, car):
        ticks = self.spec["dwell"]
        for f in self.features:
            ticks = f.dwell_ticks(car, ticks)
        return ticks

    def eligible(self, car, floor, direction):
        return all(f.eligible(car, floor, direction) for f in self.features)

    # ------------------------------------------------------------------
    # Transitions
    # ------------------------------------------------------------------

    def create(self, name, origin, dest):
        p = Passenger(name, origin, dest, len(self.passengers), self.t)
        self.passengers.append(p)
        self.by_name[name] = p
        return p

    def begin_wait(self, p, floor):
        """`p` begins to wait at `floor`, at the tail of its waiting line."""
        assert p.state not in TERMINATED, f"{p.name} waits after it terminated"
        p.state = WAITING
        p.floor = floor
        p.car = None
        self.wait_no += 1
        p.wno = self.wait_no
        self.hall[floor].append(p)
        self.emit("CALL", p.name, floor, p.direction())
        for f in self.features:
            f.on_call_event(p)
        for f in self.features:
            f.on_wait(p)

    def leave_hall(self, p):
        """The waiting `p` leaves the waiting line of its floor; its hall call goes off when no one else is in it."""
        floor, direction = p.floor, p.direction()
        self.hall[floor].remove(p)
        p.floor = None
        self.refresh_call(floor, direction)

    def refresh_call(self, floor, direction):
        """A hall call that went off loses its car."""
        if (floor, direction) in self.assigned and not self.call_on(floor, direction):
            self.unassign(floor, direction)

    def assign(self, floor, direction, car):
        self.assigned[(floor, direction)] = car
        self.emit("ASSIGN", floor, direction, car.name)
        for f in self.features:
            f.on_assign(floor, direction, car)

    def unassign(self, floor, direction):
        car = self.assigned.pop((floor, direction))
        for f in self.features:
            f.on_unassign(floor, direction, car)

    def board(self, p, car):
        self.hall[p.floor].remove(p)
        floor, direction = p.floor, p.direction()
        p.floor = None
        p.state = RIDING
        p.car = car
        car.riders.append(p)
        self.emit("BOARD", p.name, car.name)
        self.refresh_call(floor, direction)
        for f in self.features:
            f.on_board(p, car)

    def alight(self, p, car):
        car.riders.remove(p)
        p.car = None
        p.state = None
        self.emit("ALIGHT", p.name, car.name)
        floor = car.floor
        if p.dest == floor and not any(f.arrive_instead(p, floor) for f in self.features):
            p.state = DONE
            p.finish = self.t
            for f in self.features:
                f.on_terminate(p)
        for f in self.features:
            f.on_alight(p, car)
        assert p.state is not None, f"{p.name} alighted before its destination and no feature placed it"

    def terminate(self, p, how):
        """A feature ends the trip of `p` (how is a feature's terminal state), after the feature's event."""
        assert p.state not in TERMINATED, f"{p.name} terminates twice"
        if p.state == WAITING:
            self.leave_hall(p)
        elif p.state == RIDING:
            p.car.riders.remove(p)
            p.car = None
        p.state = how
        p.finish = self.t
        for f in self.features:
            f.on_terminate(p)

    def open_direction(self, car):
        """The direction that `car` takes when it opens at its floor."""
        floor, d = car.floor, car.dir
        if d != NONE and self.work_beyond(car, floor, d):
            return d
        for direction in ((d, opposite(d)) if d != NONE else DIRECTIONS):
            if self.assigned.get((floor, direction)) is car:
                return direction
        if d != NONE and self.work_beyond(car, floor, opposite(d)):
            return opposite(d)
        return NONE

    def open(self, car):
        """`car`, stopped at its floor, opens its door: its riders for that floor alight."""
        if any(f.open_instead(car) for f in self.features):
            return
        car.state = OPEN
        car.opens += 1
        direction = self.open_direction(car)
        for f in self.features:
            direction = f.open_direction(car, direction)
        car.dir = direction
        car.left = self.dwell_ticks(car)
        self.emit("OPEN", car.name, car.floor, car.dir)
        for p in list(car.riders):
            if p.dest == car.floor or any(f.alights(p, car) for f in self.features):
                self.alight(p, car)
        for f in self.features:
            f.on_open(car)

    def close(self, car):
        if any(f.close_instead(car) for f in self.features):
            return
        self.emit("CLOSE", car.name, car.floor)
        car.state = IDLE
        car.idle_since = self.t
        if not self.spec["keep"]:
            for direction in DIRECTIONS:
                if self.assigned.get((car.floor, direction)) is car:
                    self.unassign(car.floor, direction)
        for f in self.features:
            f.on_close(car)

    def depart(self, car, direction):
        car.dir = direction
        car.state = MOVING
        car.left = self.travel_ticks(car)
        self.emit("DEPART", car.name, car.floor, direction)
        for f in self.features:
            f.on_depart(car)

    def halt(self, car):
        car.state = IDLE
        car.idle_since = self.t
        self.emit("HALT", car.name, car.floor)
        for f in self.features:
            f.on_halt(car)

    # ------------------------------------------------------------------
    # Steps
    # ------------------------------------------------------------------

    def call_reason(self, car):
        """Whether one of the reasons to stop that are hall calls holds for `car`, moving, at the floor it reached."""
        floor, d = car.floor, car.dir
        if self.assigned.get((floor, d)) is car:
            return True
        if (self.spec["stop_any"] and self.has_room(car) and self.work_beyond(car, floor, d)
                and any(p.direction() == d and self.in_call(p) and self.may_board(p, car) for p in self.hall[floor])):
            return True
        return self.assigned.get((floor, opposite(d))) is car and not self.work_beyond(car, floor, d)

    def wants_stop(self, car):
        """Whether `car`, moving, stops and opens at the floor it just reached."""
        if any(f.passes(car) for f in self.features):
            return False
        if any(p.dest == car.floor for p in car.riders) or any(f.stop_reason(car) for f in self.features):
            return True
        return self.call_reason(car) and not any(f.passes_calls(car) for f in self.features)

    def motion_step(self):
        for car in self.cars:
            if car.state != MOVING:
                continue
            car.left -= 1
            if car.left > 0:
                continue
            car.floor += step_of(car.dir)
            car.floors += 1
            for f in self.features:
                f.on_reach(car)
            if car.state != MOVING:  # a feature handled the car
                continue
            if self.wants_stop(car):
                self.open(car)
            elif self.work_beyond(car, car.floor, car.dir):
                car.left = self.travel_ticks(car)
                for f in self.features:
                    f.on_go_on(car)
            else:
                self.halt(car)

    def command_step(self):
        while self.next_command < len(self.commands):
            name, fields = self.commands[self.next_command]
            if int(fields["at"]) != self.t:
                break
            self.next_command += 1
            if name == "CALL":
                self.call(fields)
            elif not (self.lenient and name not in self.command_owner):
                for f in self.features:
                    f.before_command(name, fields)
                self.command_owner[name].command(name, fields)

    def call(self, fields):
        p = self.create(fields["name"], int(fields["from"]), int(fields["to"]))
        for f in self.features:
            f.on_call(p, fields)
        if p.state is None:  # a feature may have placed it already
            self.begin_wait(p, p.origin)

    def choose(self, floor, direction, cars):
        """The car to which the hall call of `floor` in `direction` goes, among `cars`, the cars that can take it (in
        car order), or None: the features narrow the candidates, and may pick one instead of the dispatch policy."""
        for f in self.features:
            cars = f.candidates(floor, direction, cars)
        if not cars:
            return None
        for f in self.features:
            car = f.pick_instead(floor, direction, cars)
            if car is not None:
                return car
        return self.policy.pick(floor, direction, cars)

    def assignment_step(self):
        for f in self.features:
            f.before_assignment()
        calls = [c for c in self.on_calls() if c not in self.assigned]
        for f in self.features:
            calls = f.call_order(calls)
        for floor, direction in calls:
            if (floor, direction) in self.assigned or not self.call_on(floor, direction):
                continue
            car = self.choose(floor, direction, [c for c in self.cars if self.eligible(c, floor, direction)])
            if car is not None:
                self.assign(floor, direction, car)

    def may_board(self, p, car):
        return all(f.can_board(p, car) for f in self.features)

    def boarding_line(self, car):
        """The waiting passengers of the floor of the open `car` that may board it, in the order in which they
        try."""
        line = [p for p in self.hall[car.floor] if p.direction() == car.dir and self.may_board(p, car)]
        for f in self.features:
            line = f.board_order(line, car)
        return line

    def board_all(self, car):
        if car.dir == NONE:
            first = next((p for p in self.hall[car.floor] if self.may_board(p, car)), None)
            if first is None:
                return
            car.dir = first.direction()
        for p in self.boarding_line(car):
            if p.state == WAITING and p.floor == car.floor and self.has_room(car, p):
                self.board(p, car)

    def doors_step(self):
        for car in self.cars:
            if any(f.doors_instead(car) for f in self.features) or car.state != OPEN:
                continue
            self.board_all(car)
            ticks = car.left if any(f.keeps_open_ticks(car) for f in self.features) else car.left - 1
            for f in self.features:
                ticks = f.open_ticks(car, ticks)
            car.left = ticks
            if car.left <= 0 and not any(f.hold_door(car) for f in self.features):
                self.close(car)

    def departure_step(self):
        for car in self.cars:
            if car.state != IDLE or any(f.depart_instead(car) for f in self.features):
                continue
            floor, d = car.floor, car.dir
            if d != NONE and self.work_beyond(car, floor, d):
                self.depart(car, d)
            elif any(self.assigned.get((floor, direction)) is car for direction in DIRECTIONS):
                self.open(car)
            elif d != NONE and self.work_beyond(car, floor, opposite(d)):
                self.depart(car, opposite(d))
            elif d == NONE and self.stops(car) - {floor}:
                nearest = min(abs(s - floor) for s in self.stops(car) - {floor})
                self.depart(car, UP if floor + nearest in self.stops(car) else DOWN)
            else:
                car.dir = NONE

    def tally_step(self):
        for p in self.passengers:
            if p.state == WAITING:
                p.wait += 1
            elif p.state == RIDING:
                p.ride += 1

    def finished(self):
        return (self.next_command == len(self.commands) and not self.live()
                and all(c.state == IDLE for c in self.cars) and not any(f.busy() for f in self.features))

    def steps(self, *names):
        for name in names:
            for f in self.features:
                f.on_step(name)

    def run(self, lines):
        self.commands = [parse_line(line) for line in lines if line.strip()]
        while True:
            self.steps("START")
            if self.finished() or self.t >= self.spec["horizon"]:
                break
            self.motion_step()
            self.steps("MOTION")
            self.command_step()
            self.steps("COMMANDS")
            if self.spec["assign_first"]:
                self.assignment_step()
                self.steps("ASSIGNMENT")
                self.doors_step()
                self.steps("DOORS")
            else:
                self.doors_step()
                self.steps("DOORS")
                self.assignment_step()
                self.steps("ASSIGNMENT")
            self.departure_step()
            self.steps("DEPARTURE")
            self.tally_step()
            self.steps("TALLY")
            self.t += 1
        return self.events + self.report()

    def report(self):
        lines = [f"END {self.t}"]
        for p in self.passengers:
            fields = [p.name, p.state, "-" if p.finish is None else p.finish, p.wait, p.ride]
            for f in self.features:
                fields += list(f.passenger_fields(p))
            lines.append(" ".join(str(x) for x in ["PASSENGER"] + fields))
        for c in self.cars:
            fields = [c.name, c.floor, c.floors, c.opens]
            for f in self.features:
                fields += list(f.car_fields(c))
            lines.append(" ".join(str(x) for x in ["CAR"] + fields))
        for f in self.features:
            lines += list(f.report())
        return lines


def run_workload(spec, lines, lenient=False):
    """The output lines of the simulator on a workload, for a spec in its plain-dict form."""
    return Simulator(spec, lenient).run(lines)


def main():
    spec = json.loads(open(sys.argv[1]).read())
    lines = open(sys.argv[2]).read().splitlines()
    sys.stdout.write("\n".join(run_workload(spec, lines)) + "\n")
