"""Fair sources (FAIR) on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes

FLOW_WORKLOAD = """
    ROUTE at=0 net=0.0.0.0/0 port=P1
    PACKET at=0 in=P2 src=1.1.1.1 dst=5.5.5.5 size=100 prio=2
    PACKET at=0 in=P2 src=1.1.1.1 dst=6.6.6.6 size=100 prio=2
    PACKET at=0 in=P2 src=1.1.1.1 dst=5.5.5.5 size=100 prio=2
    PACKET at=0 in=P2 src=2.2.2.2 dst=5.5.5.5 size=100 prio=2
    END at=6
"""


def fair_spec(key):
    return spec_of(buffer=1000, fwd=4, policy="FAIR", features={"fairsrc": {"key": key}})


def test_fair_sources_wrap_around():
    # Sources A 1.1.1.1 < B 2.2.2.2 < C 3.3.3.3. No last packet: the smallest source A (#2). Then the source after
    # A: B (#1, the first of B in queue order), after B: C (#4). #5 of A came at 2; after C no source is larger, so
    # the turn goes round to the smallest, A (#5), then B (#3). The last source of P1 at the end is B.
    out = run(fair_spec("SOURCE"), """
        ROUTE at=0 net=0.0.0.0/0 port=P1
        PACKET at=0 in=P2 src=2.2.2.2 dst=9.9.9.1 size=100 prio=1
        PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.2 size=100 prio=2
        PACKET at=0 in=P2 src=2.2.2.2 dst=9.9.9.3 size=100 prio=1
        PACKET at=0 in=P2 src=3.3.3.3 dst=9.9.9.4 size=100 prio=3
        PACKET at=2 in=P2 src=1.1.1.1 dst=9.9.9.5 size=100 prio=1
        END at=7
    """)
    assert out == [
        "0 ROUTE_SET 0.0.0.0/0 P1",
        "0 ARRIVE #1 P2 9.9.9.1 100", "0 ARRIVE #2 P2 9.9.9.2 100", "0 ARRIVE #3 P2 9.9.9.3 100",
        "0 ARRIVE #4 P2 9.9.9.4 100",
        "0 FORWARD #1 P1", "0 FORWARD #2 P1", "0 FORWARD #3 P1", "0 FORWARD #4 P1", "0 SEND P1 #2",
        "1 SENT P1 #2", "1 SEND P1 #1",
        "2 SENT P1 #1", "2 ARRIVE #5 P2 9.9.9.5 100", "2 FORWARD #5 P1", "2 SEND P1 #4",
        "3 SENT P1 #4", "3 SEND P1 #5",
        "4 SENT P1 #5", "4 SEND P1 #3",
        "5 SENT P1 #3",
        "END 7",
        "PACKET #1 SENT P2 P1 2 1", "PACKET #2 SENT P2 P1 1 0", "PACKET #3 SENT P2 P1 5 4",
        "PACKET #4 SENT P2 P1 3 2", "PACKET #5 SENT P2 P1 4 1",
        "PORT P1 0 5 500 0 5 2.2.2.2", "PORT P2 5 0 0 0 0 -", "PORT P3 0 0 0 0 0 -",
        "ROUTE 0.0.0.0/0 P1 5",
    ]


def test_fair_sources_versus_flows():
    # A 1.1.1.1 sends to X 5.5.5.5 (#1, #3) and Y 6.6.6.6 (#2), B 2.2.2.2 to X (#4). SOURCE: A (#1), B (#4), A
    # again (#2), A (#3). FLOW: the flows (A, X) < (A, Y) < (B, X): #1, then the flow after (A, X), (A, Y) (#2), then
    # (B, X) (#4), then round to (A, X) (#3). Both end with the last source A.
    for key, order in (("SOURCE", ["#1", "#4", "#2", "#3"]), ("FLOW", ["#1", "#2", "#4", "#3"])):
        out = run(fair_spec(key), FLOW_WORKLOAD)
        sends = [line for line in out if " SEND " in line]
        assert sends == [f"{t} SEND P1 {n}" for t, n in enumerate(order)], key
        assert "PORT P1 0 4 400 0 4 1.1.1.1" in out


def test_fair_last_packet_under_another_policy():
    # Whatever the policy, the last source is that of the last packet a port began to send: FIFO sends #4 last.
    out = run(spec_of(buffer=1000, fwd=4, features={"fairsrc": {"key": "FLOW"}}), FLOW_WORKLOAD)
    assert "PORT P1 0 4 400 0 4 2.2.2.2" in out


def test_fair_smoke_and_witnesses():
    smoke(["fairsrc"])
    smoke(["fairsrc", "ttl", "linkdown", "aging"], n_specs=10, seed=1)
    found = witnessed_changes("fairsrc")
    assert found.get("add", 0) >= 8, found
    assert found.get("Under `FAIR`, the turns", 0) >= 5, found
