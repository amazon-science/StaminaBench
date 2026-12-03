"""Low-latency queue (llq) on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    ROUTE at=0 net=10.0.0.0/8 port=P1
    PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=200 prio=2
    PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.2 size=100 prio=3
    PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.3 size=100 prio=1
    PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.4 size=100 prio=1
    PACKET at=1 in=P2 src=1.1.1.1 dst=10.0.0.5 size=100 prio=1
    PACKET at=1 in=P2 src=1.1.1.1 dst=10.0.0.6 size=100 prio=3
    END at=8
"""


def test_llq_policy():
    # SHORTEST, burst 2. At 0 the run is 0: the first priority-1 packet in SHORTEST order (#2, #3, #4, #1) is #3. At
    # 1 the run is 1: #4. At 2 the run is 2 and P1 has #5 (priority 1) and others: POLICY takes the first other in
    # SHORTEST order, #2 (100 bytes), a yield; the run is 0. At 3: #5. At 4 no priority-1 packet is left: #6 (100),
    # then #1 (200) at 5, sent at 7.
    spec = spec_of(fwd=4, policy="SHORTEST", features={"llq": {"burst": 2, "other": "POLICY"}})
    assert run(spec, WORKLOAD) == [
        "0 ROUTE_SET 10.0.0.0/8 P1",
        "0 ARRIVE #1 P2 10.0.0.1 200", "0 ARRIVE #2 P2 10.0.0.2 100", "0 ARRIVE #3 P2 10.0.0.3 100",
        "0 ARRIVE #4 P2 10.0.0.4 100",
        "0 FORWARD #1 P1", "0 FORWARD #2 P1", "0 FORWARD #3 P1", "0 FORWARD #4 P1", "0 SEND P1 #3",
        "1 SENT P1 #3", "1 ARRIVE #5 P2 10.0.0.5 100", "1 ARRIVE #6 P2 10.0.0.6 100", "1 FORWARD #5 P1",
        "1 FORWARD #6 P1", "1 SEND P1 #4",
        "2 SENT P1 #4", "2 SEND P1 #2",
        "3 SENT P1 #2", "3 SEND P1 #5",
        "4 SENT P1 #5", "4 SEND P1 #6",
        "5 SENT P1 #6", "5 SEND P1 #1",
        "7 SENT P1 #1",
        "END 8",
        "PACKET #1 SENT P2 P1 7 5", "PACKET #2 SENT P2 P1 3 2", "PACKET #3 SENT P2 P1 1 0",
        "PACKET #4 SENT P2 P1 2 1", "PACKET #5 SENT P2 P1 4 2", "PACKET #6 SENT P2 P1 5 3",
        "PORT P1 0 6 700 0 7 1", "PORT P2 6 0 0 0 0 0", "PORT P3 0 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 6",
    ]


def test_llq_oldest():
    # OLDEST: at 2 the other packet first in queue order is #1 (200 bytes, sent at 4). Then the run is 0: #5 at 4,
    # and #2 (100 bytes, before #6 in SHORTEST order) at 5, #6 at 6.
    spec = spec_of(fwd=4, policy="SHORTEST", features={"llq": {"burst": 2, "other": "OLDEST"}})
    out = run(spec, WORKLOAD)
    assert out[16:24] == ["2 SENT P1 #4", "2 SEND P1 #1", "4 SENT P1 #1", "4 SEND P1 #5", "5 SENT P1 #5",
                          "5 SEND P1 #2", "6 SENT P1 #2", "6 SEND P1 #6"]
    assert "PORT P1 0 6 700 0 7 1" in out


def test_llq_fifo_run_without_others():
    # FIFO, burst 2: #1 to #3 have priority 1 and are begun at 0, 1, 2; no other packet is queued, so the run grows to
    # 3. #4 (priority 3) and #5 (priority 1) arrive at 3 and are forwarded before the sending step of 3, where the run
    # is 3 and both kinds are queued: #4 goes first, a yield, then #5 at 4.
    spec = spec_of(fwd=4, features={"llq": {"burst": 2, "other": "POLICY"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=100 prio=1
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.2 size=100 prio=1
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.3 size=100 prio=1
        PACKET at=3 in=P2 src=1.1.1.1 dst=10.0.0.4 size=100 prio=3
        PACKET at=3 in=P2 src=1.1.1.1 dst=10.0.0.5 size=100 prio=1
        END at=7
    """)
    sends = [line for line in out if " SEND " in line]
    assert sends == ["0 SEND P1 #1", "1 SEND P1 #2", "2 SEND P1 #3", "3 SEND P1 #4", "4 SEND P1 #5"]
    assert "PORT P1 0 5 500 0 5 1" in out


def test_llq_smoke_and_witnesses():
    smoke(["llq"])
    smoke(["llq", "noise", "gap", "linkdown", "aging"], n_specs=10)
    found = witnessed_changes("llq")
    assert found.get("add", 0) >= 7, found
