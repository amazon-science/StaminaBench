"""Access lists on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_acl_first_dst_and_action_change():
    # FIRST, DST, default PERMIT. #1 (10.1.0.5) matches DENY 10.1.0.0/16, the first rule in list order: DENIED, no
    # route hit. #2 (10.2.0.5) matches only PERMIT 10.0.0.0/8 and takes route 10.0.0.0/8. At tick 1 the PACKET line
    # comes before the PERMIT line, but both take effect in the command step, before the forwarding step: #3 finds
    # the rule 10.1.0.0/16 with the action PERMIT, which kept its first place and its hit.
    spec = spec_of(features={"acl": {"field": "DST", "default": "PERMIT", "match": "FIRST"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        DENY at=0 net=10.1.0.0/16
        PERMIT at=0 net=10.0.0.0/8
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.1.0.5 size=100 prio=2
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.2.0.5 size=100 prio=2
        PACKET at=1 in=P2 src=1.1.1.1 dst=10.1.0.6 size=100 prio=2
        PERMIT at=1 net=10.1.0.0/16
        END at=4
    """)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ACL_SET DENY 10.1.0.0/16", "0 ACL_SET PERMIT 10.0.0.0/8",
        "0 ARRIVE #1 P2 10.1.0.5 100", "0 ARRIVE #2 P2 10.2.0.5 100", "0 DROP #1 DENIED", "0 FORWARD #2 P1",
        "0 SEND P1 #2",
        "1 SENT P1 #2", "1 ARRIVE #3 P2 10.1.0.6 100", "1 ACL_SET PERMIT 10.1.0.0/16", "1 FORWARD #3 P1",
        "1 SEND P1 #3",
        "2 SENT P1 #3",
        "END 4",
        "PACKET #1 DROPPED P2 - 0 0", "PACKET #2 SENT P2 P1 1 0", "PACKET #3 SENT P2 P1 2 0",
        "PORT P1 0 2 200 0 2", "PORT P2 3 0 0 0 0", "PORT P3 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 2",
        "ACL PERMIT 10.1.0.0/16 2", "ACL PERMIT 10.0.0.0/8 1",
    ]


def test_acl_longest_src_default_deny():
    # LONGEST, SRC, default DENY. #1 (source 20.5.1.1) matches both rules; the longest network, 20.5.0.0/16, decides
    # although it comes second: DENIED. #2 (source 20.6.1.1) matches only PERMIT 20.0.0.0/8. #3 has a source that no
    # rule matches (its destination would match, but the rules look at sources): the default drops it at tick 1, as
    # fwd 2 lets it wait one tick. Neither rule's hits grow for #3.
    spec = spec_of(features={"acl": {"field": "SRC", "default": "DENY", "match": "LONGEST"}})
    out = run(spec, """
        ROUTE at=0 net=0.0.0.0/0 port=P1
        PERMIT at=0 net=20.0.0.0/8
        DENY at=0 net=20.5.0.0/16
        PACKET at=0 in=P2 src=20.5.1.1 dst=9.9.9.9 size=100 prio=2
        PACKET at=0 in=P2 src=20.6.1.1 dst=9.9.9.9 size=100 prio=2
        PACKET at=0 in=P3 src=30.0.0.1 dst=20.5.1.1 size=100 prio=2
        END at=3
    """)
    assert out == [
        "0 ROUTE_SET 0.0.0.0/0 P1", "0 ACL_SET PERMIT 20.0.0.0/8", "0 ACL_SET DENY 20.5.0.0/16",
        "0 ARRIVE #1 P2 9.9.9.9 100", "0 ARRIVE #2 P2 9.9.9.9 100", "0 ARRIVE #3 P3 20.5.1.1 100",
        "0 DROP #1 DENIED", "0 FORWARD #2 P1", "0 SEND P1 #2",
        "1 SENT P1 #2", "1 DROP #3 DENIED",
        "END 3",
        "PACKET #1 DROPPED P2 - 0 0", "PACKET #2 SENT P2 P1 1 0", "PACKET #3 DROPPED P3 - 1 1",
        "PORT P1 0 1 100 0 1", "PORT P2 2 0 0 0 0", "PORT P3 1 0 0 0 0",
        "ROUTE 0.0.0.0/0 P1 1",
        "ACL PERMIT 20.0.0.0/8 1", "ACL DENY 20.5.0.0/16 1",
    ]


def test_acl_after_ttl_and_replies():
    # The hop limit acts first: #1 (ttl 1) is dropped TTL without being decided on, and its reply #3 goes to
    # 1.1.1.1. #2 has its ttl lowered to 1, matches no rule and goes on (default PERMIT). At tick 1 the reply is
    # decided on by its destination 1.1.1.1 and denied: the rule 1.1.1.1/32 has 1 hit.
    spec = spec_of(features={"ttl": {"reply": "SEND", "rprio": 1},
                             "acl": {"field": "DST", "default": "PERMIT", "match": "FIRST"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        DENY at=0 net=1.1.1.1/32
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2 ttl=1
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.2 size=100 prio=2 ttl=2
        END at=3
    """)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ACL_SET DENY 1.1.1.1/32",
        "0 ARRIVE #1 P2 10.0.0.1 100", "0 ARRIVE #2 P2 10.0.0.2 100",
        "0 DROP #1 TTL", "0 REPLY #3 #1", "0 FORWARD #2 P1", "0 SEND P1 #2",
        "1 SENT P1 #2", "1 DROP #3 DENIED",
        "END 3",
        "PACKET #1 DROPPED P2 - 0 0 0", "PACKET #2 SENT P2 P1 1 0 1", "PACKET #3 DROPPED P2 - 1 1 -",
        "PORT P1 0 1 100 0 1", "PORT P2 2 0 0 0 0", "PORT P3 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 1",
        "TTL 1 1",
        "ACL DENY 1.1.1.1/32 1",
    ]


def test_acl_smoke_and_witnesses():
    smoke(["acl"])
    smoke(["acl", "ttl", "linkdown", "aging"], n_specs=10, seed=1)
    found = witnessed_changes("acl")
    assert found.get("add", 0) >= 8, found
    assert found.get("The access list", 0) >= 7, found  # field
    assert found.get("The rule of the access list that decides on a packet is", 0) >= 6, found  # match
    default = found.get("A packet that no rule of the access list matches", 0) + found.get(
        "A packet that no rule of the access list matches is", 0)
    assert default >= 7, found
