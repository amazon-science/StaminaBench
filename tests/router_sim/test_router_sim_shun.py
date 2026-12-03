"""Shunning (shun) on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes

# 1.1.1.1 sends two packets of 500 bytes at 0 to the queue of P2 (buffer 600, TAIL), so the second one is dropped
# FULL, and #3 and #7 arrive on P4, which the router lacks (NOPORT). #5 goes from 2.2.2.2 to 1.1.1.1.
WORKLOAD = """
    ROUTE at=0 net=0.0.0.0/0 port=P2
    PACKET at=0 in=P1 src=1.1.1.1 dst=9.9.9.1 size=500 prio=2
    PACKET at=0 in=P1 src=1.1.1.1 dst=9.9.9.2 size=500 prio=2
    PACKET at=0 in=P4 src=1.1.1.1 dst=9.9.9.3 size=100 prio=2
    PACKET at=1 in=P1 src=1.1.1.1 dst=9.9.9.4 size=100 prio=2
    PACKET at=1 in=P1 src=2.2.2.2 dst=1.1.1.1 size=100 prio=2
    PACKET at=3 in=P1 src=1.1.1.1 dst=9.9.9.5 size=100 prio=2
    PACKET at=3 in=P4 src=1.1.1.1 dst=9.9.9.6 size=100 prio=2
    PACKET at=3 in=P1 src=1.1.1.1 dst=9.9.9.7 size=100 prio=2
    END at=7
"""


def shun(count, block, **extra):
    return spec_of(fwd=4, features={"shun": {"limit": 2, "window": 4, "hold": 3, "count": count, "block": block},
                                    **extra})


def test_any_source():
    # Strikes of 1.1.1.1: #3 NOPORT (0), then #2 FULL (0): 2 strikes in the ticks t-3 to t, so it is shunned for the
    # ticks 0 to 2. #4 at 1 is dropped SHUNNED (no strike); #5 goes to 1.1.1.1 but SOURCE only looks at sources.
    # The shun ends in the tally step of 2. At 3 #6 passes; #7 (NOPORT) is a third strike with those of 0: shunned
    # again for 3 to 5, so #8 is dropped SHUNNED. The second shun ends in the tally step of 5.
    out = run(shun("ANY", "SOURCE"), WORKLOAD)
    assert out == [
        "0 ROUTE_SET 0.0.0.0/0 P2", "0 ARRIVE #1 P1 9.9.9.1 500", "0 ARRIVE #2 P1 9.9.9.2 500",
        "0 ARRIVE #3 P4 9.9.9.3 100", "0 DROP #3 NOPORT", "0 FORWARD #1 P2", "0 DROP #2 FULL",
        "0 SHUN 1.1.1.1 2", "0 SEND P2 #1",
        "1 ARRIVE #4 P1 9.9.9.4 100", "1 DROP #4 SHUNNED", "1 ARRIVE #5 P1 1.1.1.1 100", "1 FORWARD #5 P2",
        "2 UNSHUN 1.1.1.1",
        "3 ARRIVE #6 P1 9.9.9.5 100", "3 ARRIVE #7 P4 9.9.9.6 100", "3 DROP #7 NOPORT", "3 SHUN 1.1.1.1 5",
        "3 ARRIVE #8 P1 9.9.9.7 100", "3 DROP #8 SHUNNED", "3 FORWARD #6 P2",
        "5 SENT P2 #1", "5 SEND P2 #5", "5 UNSHUN 1.1.1.1",
        "6 SENT P2 #5", "6 SEND P2 #6",
        "END 7",
        "PACKET #1 SENT P1 P2 5 0", "PACKET #2 DROPPED P1 P2 0 0", "PACKET #3 DROPPED P4 - 0 0",
        "PACKET #4 DROPPED P1 - 1 0", "PACKET #5 SENT P1 P2 6 4", "PACKET #6 SENDING P1 P2 - 3",
        "PACKET #7 DROPPED P4 - 3 0", "PACKET #8 DROPPED P1 - 3 0",
        "PORT P1 6 0 0 0 0", "PORT P2 0 2 600 1 7", "PORT P3 0 0 0 0 0",
        "ROUTE 0.0.0.0/0 P2 4",
        "OFFENDER 1.1.1.1 3 2",
    ]


def test_any_both():
    # BOTH: #5, sent to the shunned 1.1.1.1, is dropped too.
    out = run(shun("ANY", "BOTH"), WORKLOAD)
    assert [line for line in out if "SHUNNED" in line] == ["1 DROP #4 SHUNNED", "1 DROP #5 SHUNNED",
                                                           "3 DROP #8 SHUNNED"]


def test_queue():
    # QUEUE: only #2 (FULL) is a strike, one of the 2 needed: no shun.
    out = run(shun("QUEUE", "BOTH"), WORKLOAD)
    assert not [line for line in out if "SHUN" in line]
    assert out[-1] == "OFFENDER 1.1.1.1 1 0"


def test_shun_comes_before_the_reply():
    # Both packets reach ttl 0 in the forwarding step of 0: the second drop shuns 1.1.1.1, and SHUN comes right
    # after its DROP event, before the REPLY of the hop limits. The replies come from 9.9.9.1 and 9.9.9.2.
    spec = shun("ANY", "SOURCE", ttl={"reply": "SEND", "rprio": 1})
    out = run(spec, """
        ROUTE at=0 net=0.0.0.0/0 port=P2
        PACKET at=0 in=P1 src=1.1.1.1 dst=9.9.9.1 size=100 prio=2 ttl=1
        PACKET at=0 in=P1 src=1.1.1.1 dst=9.9.9.2 size=100 prio=2 ttl=1
        END at=3
    """)
    assert out[:9] == [
        "0 ROUTE_SET 0.0.0.0/0 P2", "0 ARRIVE #1 P1 9.9.9.1 100", "0 ARRIVE #2 P1 9.9.9.2 100", "0 DROP #1 TTL",
        "0 REPLY #3 #1", "0 DROP #2 TTL", "0 SHUN 1.1.1.1 2", "0 REPLY #4 #2", "1 FORWARD #3 P2"]
    assert "2 UNSHUN 1.1.1.1" in out


def test_shun_smoke_and_witnesses():
    smoke(["shun", "dedup", "nat", "ttl", "linkdown", "aging", "blackhole", "ingresscap", "ratelimit", "classes",
           "red"], n_specs=8, n_workloads=8)
    found = witnessed_changes("shun")
    assert found.get("add", 0) >= 7, found
    assert (found.get("Only the drops with the reasons `FULL` and `PUSHED`", 0)
            + found.get("Every drop but those with the reason `SHUNNED`", 0)) >= 7, found
    for key in ("The packets sent to a shunned address are", "A source is", "The strikes of a source", "A shun"):
        assert found.get(key, 0) >= 6, (key, found)
