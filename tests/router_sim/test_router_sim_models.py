"""The three model features (ttl, linkdown, aging) on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_ttl_reply():
    # #1 has ttl 1: it reaches 0 in the forwarding step, is dropped and gets the reply #3 (created in the forwarding
    # step, after the two PACKET commands), which waits until the next forwarding step and goes back to 20.0.0.5.
    spec = spec_of(features={"ttl": {"reply": "SEND", "rprio": 1}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        ROUTE at=0 net=20.0.0.0/8 port=P2
        PACKET at=0 in=P3 src=20.0.0.5 dst=10.0.0.1 size=100 prio=2 ttl=1
        PACKET at=0 in=P3 src=20.0.0.6 dst=10.0.0.2 size=100 prio=2 ttl=2
        END at=3
    """)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ROUTE_SET 20.0.0.0/8 P2",
        "0 ARRIVE #1 P3 10.0.0.1 100", "0 ARRIVE #2 P3 10.0.0.2 100",
        "0 DROP #1 TTL", "0 REPLY #3 #1", "0 FORWARD #2 P1", "0 SEND P1 #2",
        "1 SENT P1 #2", "1 FORWARD #3 P2", "1 SEND P2 #3",
        "2 SENT P2 #3",
        "END 3",
        "PACKET #1 DROPPED P3 - 0 0 0", "PACKET #2 SENT P3 P1 1 0 1", "PACKET #3 SENT P3 P2 2 1 -",
        "PORT P1 0 1 100 0 1", "PORT P2 0 1 64 0 1", "PORT P3 2 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 1", "ROUTE 20.0.0.0/8 P2 1",
        "TTL 1 1",
    ]


def test_linkdown_keep_avoid():
    # DOWN at 1 drops #1, which P2 is sending, and keeps #2 queued. #3 leaves out the route to the DOWN port and takes
    # 10.0.0.0/8 (P1); #4 arrives on P2 and is dropped. The second DOWN fails; UP at 3 lets P2 send #2.
    spec = spec_of(features={"linkdown": {"queue": "KEEP", "routes": "AVOID"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        ROUTE at=0 net=10.1.0.0/16 port=P2
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.1.0.1 size=200 prio=2
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.1.0.2 size=100 prio=2
        DOWN at=1 port=P2
        PACKET at=1 in=P3 src=1.1.1.1 dst=10.1.0.3 size=100 prio=2
        PACKET at=1 in=P2 src=1.1.1.1 dst=10.0.0.9 size=100 prio=2
        DOWN at=2 port=P2
        UP at=3 port=P2
        UP at=3 port=P4
        END at=6
    """)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ROUTE_SET 10.1.0.0/16 P2",
        "0 ARRIVE #1 P3 10.1.0.1 200", "0 ARRIVE #2 P3 10.1.0.2 100", "0 FORWARD #1 P2", "0 FORWARD #2 P2",
        "0 SEND P2 #1",
        "1 LINK_DOWN P2", "1 DROP #1 DOWN", "1 ARRIVE #3 P3 10.1.0.3 100", "1 ARRIVE #4 P2 10.0.0.9 100",
        "1 DROP #4 DOWN", "1 FORWARD #3 P1", "1 SEND P1 #3",
        "2 SENT P1 #3", "2 LINK_FAILED P2",
        "3 LINK_UP P2", "3 LINK_FAILED P4", "3 SEND P2 #2",
        "4 SENT P2 #2",
        "END 6",
        "PACKET #1 DROPPED P3 P2 1 0", "PACKET #2 SENT P3 P2 4 3", "PACKET #3 SENT P3 P1 2 0",
        "PACKET #4 DROPPED P2 - 1 0",
        "PORT P1 0 1 100 0 1 0", "PORT P2 1 1 100 1 2 2", "PORT P3 3 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 1", "ROUTE 10.1.0.0/16 P2 2",
    ]


AGING_WORKLOAD = """
    ROUTE at=0 net=0.0.0.0/0 port=P1
    PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.1 size=300 prio=2
    PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.2 size=100 prio=2
    PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.3 size=100 prio=2
    END at=4
"""


def test_aging_all():
    # fwd 1: #2 is forwarded at 1, #3 still waits. Both have a wait of 2 after the tally step of tick 1.
    out = run(spec_of(fwd=1, features={"aging": {"limit": 2, "scope": "ALL"}}), AGING_WORKLOAD)
    assert out == [
        "0 ROUTE_SET 0.0.0.0/0 P1", "0 ARRIVE #1 P2 9.9.9.1 300", "0 ARRIVE #2 P2 9.9.9.2 100",
        "0 ARRIVE #3 P2 9.9.9.3 100", "0 FORWARD #1 P1", "0 SEND P1 #1",
        "1 FORWARD #2 P1", "1 DROP #2 AGED", "1 DROP #3 AGED",
        "3 SENT P1 #1",
        "END 4",
        "PACKET #1 SENT P2 P1 3 0", "PACKET #2 DROPPED P2 P1 1 2", "PACKET #3 DROPPED P2 - 1 2",
        "PORT P1 0 1 300 1 3 1", "PORT P2 3 0 0 0 0 0", "PORT P3 0 0 0 0 0 0",
        "ROUTE 0.0.0.0/0 P1 2",
    ]


def test_aging_queued():
    # QUEUED: #3 is not dropped while it waits; it is forwarded at 2 with a wait of 2 and dropped in that tally step,
    # with a wait of 3.
    out = run(spec_of(fwd=1, features={"aging": {"limit": 2, "scope": "QUEUED"}}), AGING_WORKLOAD)
    assert out[6:10] == ["1 FORWARD #2 P1", "1 DROP #2 AGED", "2 FORWARD #3 P1", "2 DROP #3 AGED"]
    assert "PACKET #3 DROPPED P2 P1 2 3" in out


def test_models_smoke_and_witnesses():
    smoke(["ttl", "linkdown", "aging"])
    for name in ("ttl", "linkdown", "aging"):
        found = witnessed_changes(name)
        assert found.get("add", 0) >= 7, (name, found)
