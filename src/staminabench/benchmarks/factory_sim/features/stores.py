"""Stores (see engine/features/stores.py)."""

from staminabench.benchmarks.factory_sim.engine.features.stores import NO_MAKER, STORES
from staminabench.benchmarks.factory_sim.features.base import Event, FeatureDef, ParamChange

ORDERS = ("FIFO", "PRIORITY")
PICKS = ("OLDEST", "NEWEST")
MAX_CAPACITY = 3


def next_text(order: str) -> str:
    if order == "FIFO":
        return "its first job, whatever the urgency of the jobs in it"
    return "its most urgent job, and among equally urgent ones the first of them in the queue"


def pick_text(pick: str) -> str:
    if pick == "OLDEST":
        return "the oldest component of the store, the one that went into it first"
    return "the newest component of the store, the one that went into it last"


def components_text(n: int) -> str:
    if n == 0:
        return "no component"
    return "1 component" if n == 1 else f"{n} components"


class StoresDef(FeatureDef):
    NAME = "stores"
    TITLE = "Stores"
    ADDED = ("The factory now has two stores of components, into which jobs put components and from which they take "
             "them with the new steps O and N")

    def sample_params(self, spec, rnd):
        capacities = [rnd.randint(1, MAX_CAPACITY) for _ in STORES]
        return {"capacities": capacities, "stocks": [rnd.randint(0, c) for c in capacities],
                "order": rnd.choice(ORDERS), "pick": rnd.choice(PICKS)}

    def param_changes(self, spec, p, rnd):
        order = "PRIORITY" if p["order"] == "FIFO" else "FIFO"
        pick = "NEWEST" if p["pick"] == "OLDEST" else "OLDEST"
        changes = [
            ParamChange("order", order, f"The next job of a wait queue of a store is now {next_text(order)}, instead "
                                        f"of {next_text(p['order'])}"),
            ParamChange("pick", pick, f"A job that takes a component from a store now takes {pick_text(pick)}, "
                                      f"instead of {pick_text(p['pick'])}"),
        ]
        s = rnd.choice(STORES)
        old, stock = p["capacities"][s - 1], p["stocks"][s - 1]
        values = [v for v in range(max(1, stock), MAX_CAPACITY + 1) if v != old]
        if values:
            capacities = list(p["capacities"])
            capacities[s - 1] = rnd.choice(values)
            changes.append(ParamChange("capacities", capacities,
                                       f"Store {s} now holds at most {components_text(capacities[s - 1])} instead "
                                       f"of {components_text(old)}"))
        s = rnd.choice(STORES)
        old = p["stocks"][s - 1]
        stocks = list(p["stocks"])
        stocks[s - 1] = rnd.choice([v for v in range(p["capacities"][s - 1] + 1) if v != old])
        changes.append(ParamChange("stocks", stocks, f"Store {s} now holds {components_text(stocks[s - 1])} at tick 0 "
                                                     f"instead of {components_text(old)}"))
        return changes

    def section(self, spec, p):
        (c1, c2), (k1, k2) = p["capacities"], p["stocks"]
        urgency = (" The urgency of a job is that of its effective priority at that moment (see Jobs), and the "
                   "tie-break of the dispatching rule plays no part."
                   if p["order"] == "PRIORITY" else "")
        return "\n".join([
            "The factory has two stores of components, 1 and 2. The capacity of a store is the number of components "
            f"it can hold: store 1 holds at most {components_text(c1)}, and store 2 at most {components_text(c2)}. "
            f"At tick 0, store 1 holds {components_text(k1)} and store 2 holds {components_text(k2)}. A store is "
            "full when it holds as many components as its capacity, and empty when it holds none.",
            "",
            "Every component has a maker: the job that put it into a store, or none for a component that a store "
            "holds at tick 0. The components of a store are in the order in which they went into it, those that it "
            "holds at tick 0 first.",
            "",
            "Each store has two wait queues, in queue order: its putters, the jobs that wait to put a component into "
            "it, and its takers, the jobs that wait to take a component from it. A job that joins a wait queue goes "
            f"to its tail. The next job of a wait queue is {next_text(p['order'])}.{urgency} Putters wait only while "
            "their store is full and takers only while it is empty, so that at most one of the two wait queues of a "
            "store holds jobs.",
            "",
            "When a job takes the step `O<s>`, it puts a component into store s:",
            "",
            "1. When store s has takers, the next one leaves the wait queue and gets the component at once: the "
            "simulator writes `PUT <job> <s>` and then `GOT <taker> <s> <job>`, where taker is the job that gets it, "
            "and the wait of the taker ends, so that it wakes (see Jobs). Then the job goes on with its route.",
            "2. Otherwise, when store s is not full, the simulator writes `PUT <job> <s>`, the component goes into the "
            "store, and the job goes on with its route.",
            "3. Otherwise the job waits as a putter of store s (see Routes).",
            "",
            "When a job takes the step `N<s>`, it takes a component from store s:",
            "",
            f"1. When store s is not empty, the job takes {pick_text(p['pick'])}: the simulator writes `GOT <job> <s> "
            f"<maker>`, where maker is the name of the maker of the component, or `{NO_MAKER}` when it has none. "
            "Then, when store s has putters, the next one leaves the wait queue and puts its component: the "
            "simulator writes `PUT <putter> <s>`, where putter is that job, the component goes into the store, and "
            "the wait of the putter ends, so that it wakes (see Jobs). Then the job goes on with its route.",
            "2. Otherwise the job waits as a taker of store s (see Routes).",
        ])

    def workload_notes(self, spec, p):
        return ["In the steps `O<s>` and `N<s>`, s is a store, 1 or 2."]

    def events(self, spec, p):
        return [Event("PUT", "job, store", "The job put a component into the store, or handed it to a taker."),
                Event("GOT", "job, store, maker", "The job took a component from the store, or got it from a putter; "
                                                  "the maker is the job that put the component, or `-`.")]

    def wait_reasons(self, spec, p):
        return [("FULL", "an O step"), ("EMPTY", "an N step")]

    def steps(self, spec, p):
        return [
            "`O<s>`: put a component into store s (see Stores). When the job cannot put it at once, it waits: the "
            "simulator writes `WAIT <job> FULL`, and the job joins the tail of the putters of store s. Its wait ends "
            "when it puts its component (see Stores).",
            "`N<s>`: take a component from store s (see Stores). When the job cannot take one at once, it waits: the "
            "simulator writes `WAIT <job> EMPTY`, and the job joins the tail of the takers of store s. Its wait ends "
            "when it gets a component (see Stores).",
        ]

    def termination(self, spec, p):
        return ["The job leaves the putters or the takers of a store, if it is in one of these wait queues; a putter "
                "that leaves them does not put its component. The components that the job put earlier stay where "
                "they are."]

    def report_lines(self, spec, p):
        return ["A line per store, in ascending order: `STORE <s> <components> <putters> <takers>`, where components "
                "is the number of components in the store at the end, and putters and takers are the numbers of jobs "
                "in its two wait queues at the end."]

    def shape_route(self, gen, p, route, focus):
        """Store steps keep, over the workload, every store between empty and full when each step is counted in
        the order of generation: a put on an empty store, a take from a full one, else either. A route uses a store
        at most once, so that no job waits for a component that only it would put later, and its later steps go
        after its earlier ones."""
        for _ in range(2 if focus else 1):
            unused = [s for s in STORES if f"O{s}" not in route and f"N{s}" not in route]
            if not unused or not gen.chance(0.85 if focus else 0.4):
                continue
            s = gen.rnd.choice(unused)
            routes = [r for _, _, _, r in gen.releases] + [route]
            net = p["stocks"][s - 1] + sum(r.count(f"O{s}") - r.count(f"N{s}") for r in routes)
            if net <= 0:
                op = "O"
            elif net >= p["capacities"][s - 1]:
                op = "N"
            else:
                op = gen.rnd.choice("ON")
            last = max([i for i, token in enumerate(route) if token[0] in "ON"], default=-1)
            gaps = [i for i in gen.gaps(route) if i > last]
            route = gen.insert(route, gen.rnd.choice(gaps), f"{op}{s}")
        return route
