"""Last-in first-out (LIFO) and the overtake counts on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    ROUTE at=0 net=0.0.0.0/0 port=P1
    PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.1 size=100 prio=2
    PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.2 size=100 prio=1
    PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.3 size=100 prio=3
    PACKET at=1 in=P2 src=1.1.1.1 dst=9.9.9.4 size=100 prio=2
    END at=5
"""
HEAD = [
    "0 ROUTE_SET 0.0.0.0/0 P1",
    "0 ARRIVE #1 P2 9.9.9.1 100", "0 ARRIVE #2 P2 9.9.9.2 100", "0 ARRIVE #3 P2 9.9.9.3 100",
    "0 FORWARD #1 P1", "0 FORWARD #2 P1", "0 FORWARD #3 P1",
]


def lifo_spec(prio, policy="LIFO", **features):
    return spec_of(fwd=4, policy=policy, features={**features, "lifo": {"prio": prio}})


def test_lifo_all():
    # ALL: tick 0, the last in queue order, #3, overtaking #1 and #2 (the count grows by 1). Tick 1: #4 entered in the
    # forwarding step, before the sending step: #4, overtaking. Tick 2: #2, overtaking #1. Tick 3: #1, the first in
    # queue order, no overtake. Overtakes 3.
    out = run(lifo_spec("ALL"), WORKLOAD)
    assert out == HEAD + [
        "0 SEND P1 #3",
        "1 SENT P1 #3", "1 ARRIVE #4 P2 9.9.9.4 100", "1 FORWARD #4 P1", "1 SEND P1 #4",
        "2 SENT P1 #4", "2 SEND P1 #2",
        "3 SENT P1 #2", "3 SEND P1 #1",
        "4 SENT P1 #1",
        "END 5",
        "PACKET #1 SENT P2 P1 4 3", "PACKET #2 SENT P2 P1 3 2", "PACKET #3 SENT P2 P1 1 0",
        "PACKET #4 SENT P2 P1 2 0",
        "PORT P1 0 4 400 0 4 3", "PORT P2 4 0 0 0 0 0", "PORT P3 0 0 0 0 0 0",
        "ROUTE 0.0.0.0/0 P1 4",
    ]


def test_lifo_priority():
    # PRIORITY: tick 0, priority 1 first: #2, overtaking #1. Tick 1: priority 2 holds #1 and #4, the last in queue
    # order first: #4, overtaking. Tick 2: #1 (priority 2), the first in queue order. Tick 3: #3. Overtakes 2.
    out = run(lifo_spec("PRIORITY"), WORKLOAD)
    assert [line for line in out if " SEND " in line] == ["0 SEND P1 #2", "1 SEND P1 #4", "2 SEND P1 #1",
                                                          "3 SEND P1 #3"]
    assert "PORT P1 0 4 400 0 4 2" in out


def test_lifo_overtakes_under_another_policy():
    # The counts grow whatever the policy. PRIORITY: #2, overtaking #1, at 0; then priority 2: #1 at 1, the first in
    # queue order; #4 at 2, which overtakes #3 (#3 entered at 0, #4 at 1); #3 at 3. Overtakes 2.
    out = run(lifo_spec("ALL", policy="PRIORITY"), WORKLOAD)
    assert [line for line in out if " SEND " in line] == ["0 SEND P1 #2", "1 SEND P1 #1", "2 SEND P1 #4",
                                                          "3 SEND P1 #3"]
    assert "PORT P1 0 4 400 0 4 2" in out


def test_lifo_preempted_packet_keeps_its_place():
    # Preemption (priority 2 or 3, RESTART). Tick 0: #1 (300 bytes) is begun. Tick 1: #2 (priority 1) enters, which
    # stops #1: #1 is queued again with its place, before #2. The sending step of tick 1 takes the last in queue
    # order, #2, overtaking #1. Tick 2: #1 again, from the start (3 ticks), sent at 5.
    spec = lifo_spec("ALL", preempt={"lower": "LOWER", "resume": "RESTART"})
    out = run(spec, """
        ROUTE at=0 net=0.0.0.0/0 port=P1
        PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.1 size=300 prio=3
        PACKET at=1 in=P2 src=1.1.1.1 dst=9.9.9.2 size=100 prio=1
        END at=6
    """)
    assert out == [
        "0 ROUTE_SET 0.0.0.0/0 P1", "0 ARRIVE #1 P2 9.9.9.1 300", "0 FORWARD #1 P1", "0 SEND P1 #1",
        "1 ARRIVE #2 P2 9.9.9.2 100", "1 FORWARD #2 P1", "1 PREEMPT P1 #1", "1 SEND P1 #2",
        "2 SENT P1 #2", "2 SEND P1 #1",
        "5 SENT P1 #1",
        "END 6",
        "PACKET #1 SENT P2 P1 5 1", "PACKET #2 SENT P2 P1 2 0",
        "PORT P1 0 2 400 0 5 1 1", "PORT P2 2 0 0 0 0 0 0", "PORT P3 0 0 0 0 0 0 0",
        "ROUTE 0.0.0.0/0 P1 2",
    ]


def test_lifo_smoke_and_witnesses():
    smoke(["lifo"])
    smoke(["lifo", "ttl", "linkdown", "aging", "preempt", "noise", "llq", "shaper"], n_specs=10, seed=1)
    found = witnessed_changes("lifo")
    assert found.get("add", 0) >= 8, found
    assert found.get("Under `LIFO`, the packets are", 0) >= 6, found
