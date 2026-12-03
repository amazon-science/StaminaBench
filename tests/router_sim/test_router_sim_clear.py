"""Clearing counts on hand-derived workloads."""

import random

from router_sim_helpers import run, smoke, spec_of, with_features, witnessed_changes

from staminabench.benchmarks.router_sim.changes import param_steps, telling_workload
from staminabench.benchmarks.router_sim.engine.features.clear import COUNTS, KEPT
from staminabench.benchmarks.router_sim.features import BY_NAME
from staminabench.benchmarks.router_sim.sampling import sample_initial_spec

# 2 ports, fwd 2. P1 sends #1 (200 bytes) from 0 to 2, #2 from 2 to 3 and #3 from 3 to 4; it is busy in the tally
# steps of ticks 0 to 3. #3 arrives on P2 at 1, after the CLEAR commands of tick 1. P3 is a port that the router
# lacks. Without clears: P1 0 3 400 0 4, P2 3 0 0 0 0.
WORKLOAD = """
    ROUTE at=0 net=0.0.0.0/0 port=P1
    PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.1 size=200 prio=2
    PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.2 size=100 prio=2
    CLEAR at=1 port=P1
    CLEAR at=1 port=P2
    CLEAR at=1 port=P1
    PACKET at=1 in=P2 src=1.1.1.1 dst=9.9.9.3 size=100 prio=2
    CLEAR at=2 port=P3
    END at=5
"""


def clear_run(when, fields="CORE", workload=WORKLOAD, **extra):
    return run(spec_of(ports=2, features={**extra, "clear": {"fields": fields, "when": when}}), workload)


def test_now():
    # NOW: each CLEAR clears at once; the second clear of P1 finds nothing new. P1 keeps the busy tick of the tally
    # step of tick 1 and the three packets that it sends after the clears; P2 keeps #3, which arrives after them.
    out = clear_run("NOW")
    assert out[:out.index("END 5")] == [
        "0 ROUTE_SET 0.0.0.0/0 P1", "0 ARRIVE #1 P2 9.9.9.1 200", "0 ARRIVE #2 P2 9.9.9.2 100", "0 FORWARD #1 P1",
        "0 FORWARD #2 P1", "0 SEND P1 #1",
        "1 CLEARED P1", "1 CLEARED P2", "1 CLEARED P1", "1 ARRIVE #3 P2 9.9.9.3 100", "1 FORWARD #3 P1",
        "2 SENT P1 #1", "2 CLEAR_FAILED P3", "2 SEND P1 #2",
        "3 SENT P1 #2", "3 SEND P1 #3",
        "4 SENT P1 #3",
    ]
    assert [line for line in out if line.startswith("PORT")] == ["PORT P1 0 3 400 0 3 1", "PORT P2 1 0 0 0 0 1"]


def test_tally():
    # TALLY: the ports are cleared at the end of the tally step of tick 1, in port order and P1 once; the busy tick
    # of that tally step and #3 do not count.
    out = clear_run("TALLY")
    k = out.index("1 FORWARD #3 P1")
    assert out[k - 1:k + 4] == ["1 ARRIVE #3 P2 9.9.9.3 100", "1 FORWARD #3 P1", "1 CLEARED P1", "1 CLEARED P2",
                                "2 SENT P1 #1"]
    assert [line for line in out if line.startswith("PORT")] == ["PORT P1 0 3 400 0 2 1", "PORT P2 0 0 0 0 0 1"]


def test_after_tick_event():
    # With the timeline, the CLEARED events of a TALLY clear come after the TICK event of that tally step.
    out = clear_run("TALLY", timeline={"when": "ACTIVE", "unit": "PACKETS"})
    k = out.index("1 FORWARD #3 P1")
    assert out[k + 1:k + 4] == ["1 TICK 0 2 1", "1 CLEARED P1", "1 CLEARED P2"]


# P2 is DOWN in the tally steps of ticks 1 and 2 (UP at 3); #2 arrives on it at 2, after the CLEAR, and is dropped
# DOWN. Its PORT line: received, sent, bytes, dropped, busy, down (Link failures), indropped (Drop statistics),
# cleared.
DOWNS = """
    ROUTE at=0 net=0.0.0.0/0 port=P1
    PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.1 size=100 prio=2
    DOWN at=1 port=P2
    CLEAR at=2 port=P2
    PACKET at=2 in=P2 src=1.1.1.1 dst=9.9.9.2 size=100 prio=2
    UP at=3 port=P2
    END at=5
"""
OTHERS = {"linkdown": {"queue": "KEEP", "routes": "KEEP"}, "dropstats": {"order": "NAME", "unit": "PACKETS"}}


def p2_line(when, fields):
    return [line for line in clear_run(when, fields, DOWNS, **OTHERS) if line.startswith("PORT P2")][0]


def test_other_fields():
    # Without the clear P2 would show received 2, down 2 and indropped 1. NOW at 2 keeps #2 and the tally step of 2;
    # TALLY at 2 keeps nothing. CORE leaves down and indropped as they are.
    assert p2_line("NOW", "ALL") == "PORT P2 1 0 0 0 0 1 1 2"
    assert p2_line("NOW", "CORE") == "PORT P2 1 0 0 0 0 2 1 2"
    assert p2_line("TALLY", "ALL") == "PORT P2 0 0 0 0 0 0 0 2"
    assert p2_line("TALLY", "CORE") == "PORT P2 0 0 0 0 0 2 1 2"


# The PORT fields of the features, as their texts name them: the clear sets back to 0 those at the places COUNTS
# gives. A change in these fields must be followed in engine/features/clear.py.
FIELDS = {
    "police": ["<tokens>"], "rpf": ["<spoofed>"], "ingresscap": ["<ingress>"], "vlan": ["<vlans>"],
    "arp": ["<resolves>"], "linkdown": ["<down>"], "spill": ["<spilled>"], "shaper": ["<credit>", "<held>"],
    "pause": ["<paused>"], "preempt": ["<preempted>"], "sleep": ["<sleeps>"], "rates": ["<rate>"],
    "noise": ["<lost>"], "gap": ["<gap>"], "drain": ["<off>"], "llq": ["<yields>"], "aging": ["<aged>"],
    "classes": ["<class>"], "red": ["<early>"], "ecn": ["<marked>"], "roundrobin": ["<rrlast>"],
    "wrr": ["<wrrturn>", "<wrrcount>"], "drr": ["<drrprio>", "<d1>", "<d2>", "<d3>"], "fairsrc": ["<fairsrc>"],
    "mirror": ["<copies>"], "fragment": ["<mtu>", "<split>"], "cutthrough": ["<cut>"],
    "latency": [("<maxlatency>",), ("<meanlatency>", "<medianlatency>")],
    "dropstats": [("<indropped>", "<indroppedbytes>")], "watermark": ["<peak>", "<peaktick>"],
    "sla": ["<slamet>", "<slalate>"], "clear": ["<cleared>"],
    "nat": ["<natted>"], "dedup": ["<dups>"], "coalesce": ["<followers>"], "halfduplex": ["<collided>", "<deferred>"],
    "slots": ["<unused>"], "warmup": ["<slowed>"], "budget": ["<used>", "<stalled>"], "hogdrop": ["<pushed>"],
    "qlimit": ["<most>"], "lifo": ["<overtakes>"], "wfq": ["<vtime>"], "hybrid": ["<hybridturn>"],
    "starve": ["<starved>"], "lag": ["<partner>", "<taken>"], "portprio": ["<firsts>"], "egress": ["<filtered>"],
}


def test_known_fields():
    rnd = random.Random(0)
    spec = sample_initial_spec(rnd)
    assert set(FIELDS) == set(COUNTS) | set(KEPT)
    for name, expected in FIELDS.items():
        d = BY_NAME[name]
        for _ in range(5):
            names = [f.split(" ", 1)[0].strip("`") for f in d.port_report_fields(spec, d.sample_params(spec, rnd))]
            assert len(names) == len(expected), name
            assert all(n == e or n in e for n, e in zip(names, expected)), (name, names)


def test_clear_smoke_and_witnesses():
    smoke(["clear", "ttl", "linkdown", "aging", "sla", "timeline", "shaper", "latency"], n_specs=10, n_workloads=10)
    found = witnessed_changes("clear")
    assert found.get("add", 0) >= 9, found
    assert found.get("A CLEAR command", 0) >= 7, found  # `when` in every spec; `fields` has no count to clear here
    # With other counts in the PORT lines, `fields` shows too.
    rnd = random.Random(1)
    seen = 0
    for _ in range(8):
        spec = with_features(sample_initial_spec(rnd), ["linkdown", "aging", "sla", "clear"], rnd)
        step = next(s for s in param_steps(spec, rnd) if "clear" in s.entities and "PORT line" in s.summary)
        seen += telling_workload(step.patch(spec), spec, step.focus, rnd) is not None
    assert seen >= 6, seen
