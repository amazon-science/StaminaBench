"""Anti-starvation (starve) on hand-derived workloads."""

from staminabench.benchmarks.router_sim.describe import describe_spec
from router_sim_helpers import run, smoke, spec_of, witnessed_changes

# Two packets of priority 3 behind a stream of packets of priority 1 under PRIORITY.
STREAM = """
    ROUTE at=0 net=0.0.0.0/0 port=P1
    PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.1 size=100 prio=3
    PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.2 size=100 prio=3
    PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.3 size=200 prio=1
    PACKET at=1 in=P2 src=1.1.1.1 dst=9.9.9.4 size=200 prio=1
    PACKET at=3 in=P2 src=1.1.1.1 dst=9.9.9.5 size=200 prio=1
    END at=9
"""


def starve_spec(limit, scope, streak, policy="PRIORITY", fwd=4, buffer=600, **features):
    return spec_of(fwd=fwd, buffer=buffer, policy=policy, features={**features,
                                                     "starve": {"limit": limit, "scope": scope, "streak": streak}})


def sends(out):
    return [line for line in out if " SEND " in line]


def test_starve_always():
    # Limit 4, queued ticks. Tick 0: PRIORITY, #3 (2 ticks). Tick 2: the ages of #1, #2 are 2, of #4 1: none starves,
    # #4. Tick 4: #1 and #2 have the age 4 and starve; equal ages, the first in queue order: #1. Tick 5: #2 (age 5)
    # still starves and is taken before #5 (priority 1). Tick 6: #5. Starved count 2.
    out = run(starve_spec(4, "QUEUED", "ALWAYS"), STREAM)
    assert sends(out) == ["0 SEND P1 #3", "2 SEND P1 #4", "4 SEND P1 #1", "5 SEND P1 #2", "6 SEND P1 #5"]
    assert [line for line in out if line.startswith(("PACKET", "PORT"))] == [
        "PACKET #1 SENT P2 P1 5 4", "PACKET #2 SENT P2 P1 6 5", "PACKET #3 SENT P2 P1 2 0",
        "PACKET #4 SENT P2 P1 4 1", "PACKET #5 SENT P2 P1 8 3",
        "PORT P1 0 5 800 0 8 2", "PORT P2 5 0 0 0 0 0", "PORT P3 0 0 0 0 0 0",
    ]


def test_starve_alternate():
    # ALTERNATE: at 4 the port has begun no starving packet yet: #1. At 5 the last packet it began, #1, was starving,
    # so it takes its packet by PRIORITY: #5 (2 ticks), which does not starve. At 7 #2 (age 7) starves again: #2.
    out = run(starve_spec(4, "QUEUED", "ALTERNATE"), STREAM)
    assert sends(out) == ["0 SEND P1 #3", "2 SEND P1 #4", "4 SEND P1 #1", "5 SEND P1 #5", "7 SEND P1 #2"]
    assert "PORT P1 0 5 800 0 8 2" in out


def test_starve_without_it():
    # The same workload under PRIORITY alone: the packets of priority 3 go last.
    out = run(spec_of(fwd=4, policy="PRIORITY"), STREAM)
    assert sends(out) == ["0 SEND P1 #3", "2 SEND P1 #4", "4 SEND P1 #5", "6 SEND P1 #1", "7 SEND P1 #2"]


WAITED = """
    ROUTE at=0 net=0.0.0.0/0 port=P1
    PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.1 size=100 prio=1
    PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.2 size=300 prio=1
    PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.3 size=100 prio=3
    PACKET at=2 in=P2 src=1.1.1.1 dst=9.9.9.4 size=100 prio=1
    END at=7
"""


def test_starve_scope_all_counts_the_waiting_ticks():
    # fwd 2: #3 waits in the ingress queue at 0 and enters the queue at 1. Tick 0: #1; tick 1: #2 (3 ticks). Tick 4:
    # the wait of #3 is 4 (tally steps 0 to 3), so under ALL it starves and goes before #4 (priority 1).
    out = run(starve_spec(4, "ALL", "ALWAYS", fwd=2), WAITED)
    assert out == [
        "0 ROUTE_SET 0.0.0.0/0 P1",
        "0 ARRIVE #1 P2 9.9.9.1 100", "0 ARRIVE #2 P2 9.9.9.2 300", "0 ARRIVE #3 P2 9.9.9.3 100",
        "0 FORWARD #1 P1", "0 FORWARD #2 P1", "0 SEND P1 #1",
        "1 SENT P1 #1", "1 FORWARD #3 P1", "1 SEND P1 #2",
        "2 ARRIVE #4 P2 9.9.9.4 100", "2 FORWARD #4 P1",
        "4 SENT P1 #2", "4 SEND P1 #3",
        "5 SENT P1 #3", "5 SEND P1 #4",
        "6 SENT P1 #4",
        "END 7",
        "PACKET #1 SENT P2 P1 1 0", "PACKET #2 SENT P2 P1 4 1", "PACKET #3 SENT P2 P1 5 4",
        "PACKET #4 SENT P2 P1 6 3",
        "PORT P1 0 4 600 0 6 1", "PORT P2 4 0 0 0 0 0", "PORT P3 0 0 0 0 0 0",
        "ROUTE 0.0.0.0/0 P1 4",
    ]


def test_starve_scope_queued_leaves_out_the_waiting_ticks():
    # QUEUED: at 4 #3 has been queued in the tally steps 1 to 3 only, age 3: #4 goes first. At 5 #3 (age 4) is the
    # only packet; it starves, so it counts in the starved count although the policy would take it anyway.
    out = run(starve_spec(4, "QUEUED", "ALWAYS", fwd=2), WAITED)
    assert sends(out) == ["0 SEND P1 #1", "1 SEND P1 #2", "4 SEND P1 #4", "5 SEND P1 #3"]
    assert "PORT P1 0 4 600 0 6 1" in out


def test_starve_comes_before_the_low_latency_queue():
    # FIFO with a low-latency queue of 3. Ticks 0 and 2: #2 and #3 (priority 1), the run is 2. Tick 4: #1 (priority 2)
    # has the age 4 and starves: it goes before #4 (priority 1) that the low-latency queue would take, its run becomes
    # 0, and as the run was 2 it is no yield. Tick 5: #4.
    spec = starve_spec(4, "QUEUED", "ALWAYS", policy="FIFO", llq={"burst": 3, "other": "POLICY"})
    out = run(spec, """
        ROUTE at=0 net=0.0.0.0/0 port=P1
        PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.1 size=100 prio=2
        PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.2 size=200 prio=1
        PACKET at=1 in=P2 src=1.1.1.1 dst=9.9.9.3 size=200 prio=1
        PACKET at=3 in=P2 src=1.1.1.1 dst=9.9.9.4 size=200 prio=1
        END at=8
    """)
    assert sends(out) == ["0 SEND P1 #2", "2 SEND P1 #3", "4 SEND P1 #1", "5 SEND P1 #4"]
    assert "PORT P1 0 4 700 0 7 0 1" in out


def test_starve_meets_shaping_hold():
    # Buffer 1200. Shaping, HOLD, credit at most 500, growing by 25. Tick 0: #2 (priority 1, 400 bytes), credit 500
    # -> 100. Tick 4: credit 200; #1 (300 bytes, priority 3, age 4) starves and is the packet that the port takes, but
    # it is larger than the credit: the port is held, and does not take #3 (100 bytes, priority 1) instead. Ticks 5
    # to 7: held with the credits 225, 250 and 275, #1 still first as the older starving packet. Tick 8: credit 300:
    # #1 (3 ticks), credit 0. Tick 11: credit 75, #3 starves too but is larger: held a fifth time. Tick 12: credit
    # 100: #3, credit 0, and 25 after the sending step of 13. Starved count 2.
    spec = starve_spec(4, "QUEUED", "ALWAYS", buffer=1200, shaper={"burst": 500, "fill": 25, "skip": "HOLD"})
    out = run(spec, """
        ROUTE at=0 net=0.0.0.0/0 port=P1
        PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.1 size=300 prio=3
        PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.2 size=400 prio=1
        PACKET at=1 in=P2 src=1.1.1.1 dst=9.9.9.3 size=100 prio=1
        END at=14
    """)
    assert sends(out) == ["0 SEND P1 #2", "8 SEND P1 #1", "12 SEND P1 #3"]
    assert "PORT P1 0 3 800 0 8 25 5 2" in out


def test_starve_under_drr_takes_the_deficit_below_zero():
    # DRR, quantum 100, deficits kept. From tick 1 on, the first packet of priority 1 (100 bytes) is larger than the
    # deficit 0 of priority 1, so priority 3 gets 100 more (the 500 bytes of #1 never fit), then priority 1 gets 100
    # and sends: #2 to #5 at 0 to 3, while the deficit of priority 3 grows to 300. Tick 4: DRR finds the priority to
    # serve as usual (deficit of priority 3 400, of priority 1 100), but #1 starves (queued ticks 4): it is taken, and
    # the deficit of priority 3 goes down by 500, to -100. Tick 9: #6, queued since 4, also starves; DRR serves
    # priority 1 with its deficit 100, which ends at 0. Starved count 2.
    spec = starve_spec(4, "QUEUED", "ALWAYS", policy="DRR", buffer=1200,
                       drr={"quantum": 100, "weights": "EQUAL", "empty": "KEEP"})
    out = run(spec, """
        ROUTE at=0 net=0.0.0.0/0 port=P1
        PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.1 size=500 prio=3
        PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.2 size=100 prio=1
        PACKET at=1 in=P2 src=1.1.1.1 dst=9.9.9.3 size=100 prio=1
        PACKET at=2 in=P2 src=1.1.1.1 dst=9.9.9.4 size=100 prio=1
        PACKET at=3 in=P2 src=1.1.1.1 dst=9.9.9.5 size=100 prio=1
        PACKET at=4 in=P2 src=1.1.1.1 dst=9.9.9.6 size=100 prio=1
        END at=11
    """)
    assert sends(out) == ["0 SEND P1 #2", "1 SEND P1 #3", "2 SEND P1 #4", "3 SEND P1 #5", "4 SEND P1 #1",
                          "9 SEND P1 #6"]
    assert "PORT P1 0 6 1000 0 10 1 0 0 -100 2" in out


def test_starve_counts_a_starving_follower():
    # A follower leaves the queue right before its SEND event, and it counts as starving by its age as it left the
    # queue. Limit 2, waits. Tick 0: PRIORITY takes #1 (priority 1, 2 ticks). Ticks 0 and 1: #2 and #3 wait in the
    # queue, their ages grow to 2. Tick 2: both starve; of equal ages the first in queue order, #2, leads, and #3 (ANY)
    # follows. Both were starving, so the starved count is 2, not 1.
    spec = spec_of(fwd=4, policy="PRIORITY", features={"coalesce": {"small": 150, "max": 2, "match": "ANY"},
                                                     "starve": {"limit": 2, "scope": "ALL", "streak": "ALWAYS"}})
    out = run(spec, """
        ROUTE at=0 net=0.0.0.0/0 port=P1
        PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.1 size=200 prio=1
        PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.2 size=100 prio=3
        PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.3 size=100 prio=3
        END at=6
    """)
    assert sends(out) == ["0 SEND P1 #1", "2 SEND P1 #2", "2 SEND P1 #3"]
    assert "PORT P1 0 3 400 0 4 1 2" in out  # 1 follower, 2 starving packets begun
    assert ("A follower of a train (see Coalescing) leaves the queue right before its `SEND` event. For the starved "
            "count, it was starving right before that event when its age was 2 or more as it left the queue."
            ) in describe_spec(spec)
    alternate = spec_of(features={"coalesce": {"small": 150, "max": 2, "match": "ANY"},
                                  "starve": {"limit": 3, "scope": "QUEUED", "streak": "ALTERNATE"}})
    assert "For the starved count and the exception above, it was starving" in describe_spec(alternate)
    assert "A follower of a train" not in describe_spec(spec_of(features={"starve": {
        "limit": 3, "scope": "QUEUED", "streak": "ALTERNATE"}}))


def test_starve_smoke_and_witnesses():
    smoke(["starve"])
    smoke(["starve", "ttl", "linkdown", "aging", "llq", "shaper", "pause", "preempt", "noise", "drr", "roundrobin",
           "cutthrough", "backpressure"], n_specs=10, seed=1)
    found = witnessed_changes("starve")
    assert found.get("add", 0) >= 8, found
    assert found.get("A queued packet is", 0) >= 6, found
    assert found.get("The age of a packet for anti-starvation", 0) + found.get(
        "The age of a packet for anti-starvation is", 0) >= 6, found
    assert found.get("A port that may send a starving packet", 0) + found.get(
        "A port whose last packet was starving", 0) >= 6, found
