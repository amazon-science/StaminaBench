"""Byte quotas (quota) on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes

# Source 1.1.1.1 sends #1 (200) and #2 (250) at 0 and #4 (100) at 1; 2.2.2.2 sends #3 (500) at 1. Under HEAD, #3 pushes
# #2 out of the queue of P2 (room 600 - 250 < 500).
WORKLOAD = """
    ROUTE at=0 net=0.0.0.0/0 port=P2
    PACKET at=0 in=P1 src=1.1.1.1 dst=9.9.9.1 size=200 prio=2
    PACKET at=0 in=P1 src=1.1.1.1 dst=9.9.9.2 size=250 prio=2
    PACKET at=1 in=P3 src=2.2.2.2 dst=9.9.9.3 size=500 prio=2
    PACKET at=1 in=P1 src=1.1.1.1 dst=9.9.9.4 size=100 prio=2
    END at=8
"""


def quota(count, edge):
    return spec_of(drop="HEAD", features={"quota": {"quota": 500, "count": count, "edge": edge}})


def test_forward_hard():
    # #1 (0 + 200) and #2 (200 + 250 = 450) pass and enter the queue: 1.1.1.1 has 450 bytes. #3 passes (500 is the
    # quota, not more) and pushes #2 out; under FORWARD #2 still counts, so #4 (450 + 100 > 500) is dropped QUOTA.
    out = run(quota("FORWARD", "HARD"), WORKLOAD)
    assert out == [
        "0 ROUTE_SET 0.0.0.0/0 P2", "0 ARRIVE #1 P1 9.9.9.1 200", "0 ARRIVE #2 P1 9.9.9.2 250", "0 FORWARD #1 P2",
        "0 FORWARD #2 P2", "0 SEND P2 #1",
        "1 ARRIVE #3 P3 9.9.9.3 500", "1 ARRIVE #4 P1 9.9.9.4 100", "1 DROP #2 PUSHED", "1 FORWARD #3 P2",
        "1 DROP #4 QUOTA",
        "2 SENT P2 #1", "2 SEND P2 #3",
        "7 SENT P2 #3",
        "END 8",
        "PACKET #1 SENT P1 P2 2 0", "PACKET #2 DROPPED P1 P2 1 1", "PACKET #3 SENT P3 P2 7 1",
        "PACKET #4 DROPPED P1 - 1 0",
        "PORT P1 3 0 0 0 0", "PORT P2 0 2 700 1 7", "PORT P3 1 0 0 0 0",
        "ROUTE 0.0.0.0/0 P2 3",
        "QUOTA 1.1.1.1 450 1", "QUOTA 2.2.2.2 500 0",
    ]


def test_sent_hard():
    # Under SENT the pushed-out #2 no longer counts: 1.1.1.1 has 200 bytes, so #4 (300) passes and enters the queue
    # behind #3; P2 begins it at 7, so it is still being sent at the end.
    out = run(quota("SENT", "HARD"), WORKLOAD)
    assert "1 DROP #4 QUOTA" not in out
    assert "1 FORWARD #4 P2" in out and "7 SEND P2 #4" in out
    assert out[-2:] == ["QUOTA 1.1.1.1 300 0", "QUOTA 2.2.2.2 500 0"]


def test_forward_soft():
    # SOFT: #4 finds 450 bytes, below the quota, and passes, though it takes 1.1.1.1 to 550.
    out = run(quota("FORWARD", "SOFT"), WORKLOAD)
    assert "1 DROP #4 QUOTA" not in out
    assert out[-2:] == ["QUOTA 1.1.1.1 550 0", "QUOTA 2.2.2.2 500 0"]


def test_quota_smoke_and_witnesses():
    smoke(["quota", "nat", "ttl", "local", "mirror", "multicast", "fragment", "tunnel", "backpressure", "arp"],
          n_specs=8, n_workloads=8)
    found = witnessed_changes("quota")
    assert found.get("add", 0) >= 7, found
    assert found.get("The quota of a source address is", 0) >= 6, found
    assert found.get("The bytes of a packet that is dropped after it entered a queue", 0) >= 5, found
    assert (found.get("A packet that would take its source beyond its quota", 0)
            + found.get("A packet whose source is still below its quota", 0)) >= 7, found
