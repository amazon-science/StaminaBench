"""Hybrid scheduling (HYBRID) on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    ROUTE at=0 net=0.0.0.0/0 port=P1
    PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.1 size=100 prio=3
    PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.2 size=100 prio=3
    PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.3 size=100 prio=2
    PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.4 size=100 prio=1
    PACKET at=4 in=P2 src=1.1.1.1 dst=9.9.9.5 size=100 prio=3
    PACKET at=4 in=P2 src=1.1.1.1 dst=9.9.9.6 size=100 prio=2
    END at=7
"""


def hybrid_spec(turn, policy="HYBRID"):
    return spec_of(fwd=4, policy=policy, features={"hybrid": {"turn": turn}})


def sends(out):
    return [line for line in out if " SEND " in line]


def test_hybrid_stay():
    # Turn 2 at first. Tick 0: priority 1 first, #4; the turn stays 2. Tick 1: #3 (priority 2, the turn), the turn
    # goes to 3. Tick 2: #1, the turn goes to 2. Tick 3: priority 2 has no packet, so #2 (priority 3); STAY: the turn
    # stays 2. Tick 4: #5 and #6 entered before the sending step: #6 (priority 2), turn 3. Tick 5: #5, turn 2.
    out = run(hybrid_spec("STAY"), WORKLOAD)
    assert out == [
        "0 ROUTE_SET 0.0.0.0/0 P1",
        "0 ARRIVE #1 P2 9.9.9.1 100", "0 ARRIVE #2 P2 9.9.9.2 100", "0 ARRIVE #3 P2 9.9.9.3 100",
        "0 ARRIVE #4 P2 9.9.9.4 100",
        "0 FORWARD #1 P1", "0 FORWARD #2 P1", "0 FORWARD #3 P1", "0 FORWARD #4 P1", "0 SEND P1 #4",
        "1 SENT P1 #4", "1 SEND P1 #3",
        "2 SENT P1 #3", "2 SEND P1 #1",
        "3 SENT P1 #1", "3 SEND P1 #2",
        "4 SENT P1 #2", "4 ARRIVE #5 P2 9.9.9.5 100", "4 ARRIVE #6 P2 9.9.9.6 100", "4 FORWARD #5 P1",
        "4 FORWARD #6 P1", "4 SEND P1 #6",
        "5 SENT P1 #6", "5 SEND P1 #5",
        "6 SENT P1 #5",
        "END 7",
        "PACKET #1 SENT P2 P1 3 2", "PACKET #2 SENT P2 P1 4 3", "PACKET #3 SENT P2 P1 2 1",
        "PACKET #4 SENT P2 P1 1 0", "PACKET #5 SENT P2 P1 6 1", "PACKET #6 SENT P2 P1 5 0",
        "PORT P1 0 6 600 0 6 2", "PORT P2 6 0 0 0 0 2", "PORT P3 0 0 0 0 0 2",
        "ROUTE 0.0.0.0/0 P1 6",
    ]


def test_hybrid_move():
    # MOVE: at 3, #2 (priority 3) moves the turn from 2 to 3 although it was not the priority of the turn. Tick 4:
    # turn 3, #5 first, turn 2; tick 5: #6, turn 3.
    out = run(hybrid_spec("MOVE"), WORKLOAD)
    assert sends(out) == ["0 SEND P1 #4", "1 SEND P1 #3", "2 SEND P1 #1", "3 SEND P1 #2", "4 SEND P1 #5",
                          "5 SEND P1 #6"]
    assert "PORT P1 0 6 600 0 6 3" in out


def test_hybrid_turn_moves_under_another_policy():
    # FIFO sends #1, #2, #3, #4 (priorities 3, 3, 2, 1), then #5, #6 (3, 2). STAY: #1 (3, not the turn 2) keeps 2, #2
    # keeps 2, #3 (2) moves it to 3, #4 (priority 1) leaves it, #5 (3) moves it to 2, #6 (2) to 3. MOVE: every packet
    # of priority 2 or 3 moves it: five moves from 2 end at 3.
    out = run(hybrid_spec("STAY", policy="FIFO"), WORKLOAD)
    assert sends(out)[-1] == "5 SEND P1 #6"
    assert "PORT P1 0 6 600 0 6 3" in out
    out = run(hybrid_spec("MOVE", policy="FIFO"), WORKLOAD)
    assert "PORT P1 0 6 600 0 6 3" in out


def test_hybrid_packet_of_the_other_priority():
    # FIFO sends #1 (priority 3) and then #2 (priority 1). MOVE: #1 moves the turn from 2 to 3, and #2, of priority 1,
    # leaves it: 3. STAY: #1 does not have the priority 2 of the turn and leaves it: 2. P2 and P3 keep the turn 2.
    workload = """
        ROUTE at=0 net=0.0.0.0/0 port=P1
        PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.1 size=100 prio=3
        PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.2 size=100 prio=1
        END at=4
    """
    out = run(hybrid_spec("MOVE", policy="FIFO"), workload)
    assert out[-4:-1] == ["PORT P1 0 2 200 0 2 3", "PORT P2 2 0 0 0 0 2", "PORT P3 0 0 0 0 0 2"]
    out = run(hybrid_spec("STAY", policy="FIFO"), workload)
    assert out[-4:-1] == ["PORT P1 0 2 200 0 2 2", "PORT P2 2 0 0 0 0 2", "PORT P3 0 0 0 0 0 2"]


def test_hybrid_smoke_and_witnesses():
    smoke(["hybrid"])
    smoke(["hybrid", "ttl", "linkdown", "aging", "llq", "boost", "preempt", "pause"], n_specs=10, seed=1)
    found = witnessed_changes("hybrid")
    assert found.get("add", 0) >= 8, found
    assert found.get("The turn of a port of hybrid scheduling", 0) >= 6, found
