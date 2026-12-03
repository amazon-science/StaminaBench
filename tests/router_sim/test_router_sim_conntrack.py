"""Stateful firewall (conntrack) on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes

# P2 is guarded from 0 to 5. #1 and #3 come in on P2 from 8.8.8.8 to 10.0.0.1, #2 goes out to P2 from 10.0.0.1 to
# 8.8.8.8. fwd 3 takes #1, #2, #3 at 0.
WORKLOAD = """
    ROUTE at=0 net=8.0.0.0/8 port=P2
    ROUTE at=0 net=10.0.0.0/8 port=P1
    GUARD at=0 port=P2
    GUARD at=0 port=P2
    PACKET at=0 in=P2 src=8.8.8.8 dst=10.0.0.1 size=100 prio=2
    PACKET at=0 in=P1 src=10.0.0.1 dst=8.8.8.8 size=100 prio=2
    PACKET at=0 in=P2 src=8.8.8.8 dst=10.0.0.1 size=100 prio=2
    PACKET at=3 in=P2 src=8.8.8.8 dst=10.0.0.1 size=100 prio=2
    PACKET at=4 in=P2 src=8.8.8.8 dst=10.0.0.1 size=100 prio=2
    PACKET at=4 in=P2 src=8.8.8.8 dst=10.0.0.2 size=100 prio=2
    PACKET at=4 in=P1 src=10.0.0.2 dst=8.8.4.4 size=100 prio=2
    UNGUARD at=5 port=P2
    PACKET at=5 in=P2 src=8.8.8.8 dst=10.0.0.1 size=100 prio=2
    END at=7
"""


def guard(scope, refresh):
    return spec_of(fwd=3, features={"conntrack": {"idle": 4, "scope": scope, "refresh": refresh}})


def test_pair_out():
    # Idle 4: a connection last opened at u is open at u to u + 3. #1 finds no connection from 10.0.0.1 to 8.8.8.8:
    # BLOCKED. #2 enters the queue of the guarded P2 and opens it (0). #3, later in the same step, passes. #4 at 3
    # passes (0 to 3). #5 at 4: closed, BLOCKED; #6 has no connection from 10.0.0.2: BLOCKED. #7 opens 10.0.0.2 to
    # 8.8.4.4 at 4, open up to 7, the end. #8 comes in on P2 once it is no longer guarded: not checked.
    out = run(guard("PAIR", "OUT"), WORKLOAD)
    assert out == [
        "0 ROUTE_SET 8.0.0.0/8 P2", "0 ROUTE_SET 10.0.0.0/8 P1", "0 GUARDED P2", "0 GUARD_FAILED P2",
        "0 ARRIVE #1 P2 10.0.0.1 100", "0 ARRIVE #2 P1 8.8.8.8 100", "0 ARRIVE #3 P2 10.0.0.1 100",
        "0 DROP #1 BLOCKED", "0 FORWARD #2 P2", "0 FORWARD #3 P1", "0 SEND P1 #3", "0 SEND P2 #2",
        "1 SENT P1 #3", "1 SENT P2 #2",
        "3 ARRIVE #4 P2 10.0.0.1 100", "3 FORWARD #4 P1", "3 SEND P1 #4",
        "4 SENT P1 #4", "4 ARRIVE #5 P2 10.0.0.1 100", "4 ARRIVE #6 P2 10.0.0.2 100", "4 ARRIVE #7 P1 8.8.4.4 100",
        "4 DROP #5 BLOCKED", "4 DROP #6 BLOCKED", "4 FORWARD #7 P2", "4 SEND P2 #7",
        "5 SENT P2 #7", "5 UNGUARDED P2", "5 ARRIVE #8 P2 10.0.0.1 100", "5 FORWARD #8 P1", "5 SEND P1 #8",
        "6 SENT P1 #8",
        "END 7",
        "PACKET #1 DROPPED P2 - 0 0", "PACKET #2 SENT P1 P2 1 0", "PACKET #3 SENT P2 P1 1 0",
        "PACKET #4 SENT P2 P1 4 0", "PACKET #5 DROPPED P2 - 4 0", "PACKET #6 DROPPED P2 - 4 0",
        "PACKET #7 SENT P1 P2 5 0", "PACKET #8 SENT P2 P1 6 0",
        "PORT P1 2 3 300 0 3", "PORT P2 6 2 200 0 2", "PORT P3 0 0 0 0 0",
        "ROUTE 8.0.0.0/8 P2 2", "ROUTE 10.0.0.0/8 P1 3",
        "CONNS 1 3", "CONN 10.0.0.2 8.8.4.4 4",
    ]


def test_host_both():
    # HOST: #2 opens the connection of 8.8.8.8 (0) and #7 that of 8.8.4.4 (4). #1 comes before #2: BLOCKED. Every
    # later packet from 8.8.8.8 passes and refreshes it: #3 (0), #4 (3), #5 and #6 (4), so it is open at the end.
    out = run(guard("HOST", "BOTH"), WORKLOAD)
    assert [line for line in out if " DROP " in line] == ["0 DROP #1 BLOCKED"]
    assert out[-3:] == ["CONNS 2 1", "CONN 8.8.4.4 4", "CONN 8.8.8.8 4"]


def test_pair_both():
    # PAIR with refresh: #3 (0) and #4 (3) refresh 10.0.0.1 to 8.8.8.8, so #5 at 4 passes; #6 is still BLOCKED.
    out = run(guard("PAIR", "BOTH"), WORKLOAD)
    assert [line for line in out if " DROP " in line] == ["0 DROP #1 BLOCKED", "4 DROP #6 BLOCKED"]
    assert out[-3:] == ["CONNS 2 2", "CONN 10.0.0.1 8.8.8.8 4", "CONN 10.0.0.2 8.8.4.4 4"]


def test_conntrack_smoke_and_witnesses():
    smoke(["conntrack", "nat", "ttl", "linkdown", "mirror", "multicast", "fragment", "local", "backpressure"],
          n_specs=8, n_workloads=8)
    found = witnessed_changes("conntrack")
    assert found.get("add", 0) >= 7, found
    assert found.get("A connection of the stateful firewall is", 0) >= 6, found
    assert found.get("A connection of the stateful firewall", 0) >= 6, found
    assert found.get("A packet that a connection lets in", 0) >= 5, found
