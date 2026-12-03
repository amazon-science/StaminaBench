"""Closing channels on hand-checked workloads, derived from the texts of the Closing channels section."""

from kernel_sim_helpers import run, smoke, spec_of, witnessed_changes

EMPTY = ["CHANNEL 1 0 0 0", "CHANNEL 2 0 0 0"]


def close_spec(cpus, capacities, order="QUEUE", broken="LOSE", timeout=10, **features):
    return spec_of(cpus=cpus, policy="FCFS",
                   features={"channel": {"capacities": capacities, "serve": "FIFO", "timeout": timeout},
                             "chclose": {"order": order, "broken": broken}, **features})


def test_waiting_receivers_get_eof_and_later_uses_never_block():
    # ra and rb wait to receive on channel 1 (capacity 0) from t1 and t2. The close at t4 lets them go in the order
    # in which they joined: EOF then WAKE for each. sx then sends on the closed channel at t6 (LOST, it goes on) and
    # receives at t7 from an empty buffer (EOF, it goes on).
    out = run(close_spec(2, (0, 1)), """
        SPAWN at=0 name=ra prio=3 prog=C1,R1,C1
        SPAWN at=0 name=rb prio=7 prog=C2,R1,C1
        CLOSE at=4 channel=1
        SPAWN at=5 name=sx prio=5 prog=C1,M1,C1,R1,C1
    """)
    assert out == [
        "0 ARRIVE ra", "0 ARRIVE rb", "0 DISPATCH ra 0", "0 DISPATCH rb 1",
        "1 BLOCK ra RECV", "2 BLOCK rb RECV",
        "4 CHANNEL_CLOSED 1", "4 EOF ra 1", "4 WAKE ra", "4 EOF rb 1", "4 WAKE rb",
        "4 DISPATCH ra 0", "4 DISPATCH rb 1",
        "5 EXIT ra", "5 EXIT rb", "5 ARRIVE sx", "5 DISPATCH sx 0",
        "6 LOST sx 1", "7 EOF sx 1", "8 EXIT sx",
        "END 8", "PROC ra EXITED 5 2 0", "PROC rb EXITED 5 3 0", "PROC sx EXITED 8 3 0",
        "CPU 0 5 3", "CPU 1 3 2",
    ] + EMPTY + ["CLOSE 1 4 1", "CLOSE 2 - 0"]


def test_urgency_order_kills_senders_and_the_buffer_stays_receivable():
    # sa fills the buffer of channel 2 (capacity 1) at t1; sb and sc wait as senders. The close at t3 takes them
    # most urgent first, sc (8) then sb (4), and kills each: LOST, KILLED. The second CLOSE fails. rr then receives
    # sa's message from the buffer of the closed channel at t6, and gets EOF at t7.
    out = run(close_spec(3, (0, 1), order="URGENCY", broken="KILL"), """
        SPAWN at=0 name=sa prio=2 prog=C1,M2,C1
        SPAWN at=0 name=sb prio=4 prog=C1,M2,C1
        SPAWN at=0 name=sc prio=8 prog=C2,M2,C1
        CLOSE at=3 channel=2
        CLOSE at=4 channel=2
        SPAWN at=5 name=rr prio=5 prog=C1,R2,C1,R2,C1
    """)
    assert out == [
        "0 ARRIVE sa", "0 ARRIVE sb", "0 ARRIVE sc", "0 DISPATCH sa 0", "0 DISPATCH sb 1", "0 DISPATCH sc 2",
        "1 SENT sa 2", "1 BLOCK sb SEND",
        "2 EXIT sa", "2 BLOCK sc SEND",
        "3 CHANNEL_CLOSED 2", "3 LOST sc 2", "3 KILLED sc", "3 LOST sb 2", "3 KILLED sb",
        "4 CLOSE_FAILED 2",
        "5 ARRIVE rr", "5 DISPATCH rr 0",
        "6 RECEIVED rr 2 sa", "7 EOF rr 2", "8 EXIT rr",
        "END 8", "PROC sa EXITED 2 2 0", "PROC sb KILLED 3 1 0", "PROC sc KILLED 3 2 0", "PROC rr EXITED 8 3 0",
        "CPU 0 5 2", "CPU 1 1 1", "CPU 2 2 1",
    ] + EMPTY + ["CLOSE 1 - 0", "CLOSE 2 3 2"]


def test_queue_order_takes_senders_in_join_order():
    # The same workload with the order QUEUE: sb joined first, so it is killed first.
    out = run(close_spec(3, (0, 1), order="QUEUE", broken="KILL"), """
        SPAWN at=0 name=sa prio=2 prog=C1,M2,C1
        SPAWN at=0 name=sb prio=4 prog=C1,M2,C1
        SPAWN at=0 name=sc prio=8 prog=C2,M2,C1
        CLOSE at=3 channel=2
    """)
    assert out[10:15] == ["3 CHANNEL_CLOSED 2", "3 LOST sb 2", "3 KILLED sb", "3 LOST sc 2", "3 KILLED sc"]


def test_killed_sender_releases_its_mutex():
    # Channel 1 is closed at t0. hol takes mutex 1 at t1 and sends on channel 1 at t2: LOST and KILLED, and its
    # clean-up passes the mutex to wai, which wakes and runs at once.
    out = run(close_spec(2, (1, 1), broken="KILL", mutex={"handoff": "FIFO"}), """
        CLOSE at=0 channel=1
        SPAWN at=0 name=hol prio=5 prog=C1,L1,C1,M1,C1
        SPAWN at=0 name=wai prio=5 prog=C1,L1,C1
    """)
    assert out == [
        "0 CHANNEL_CLOSED 1", "0 ARRIVE hol", "0 ARRIVE wai", "0 DISPATCH hol 0", "0 DISPATCH wai 1",
        "1 LOCK hol 1", "1 BLOCK wai MUTEX",
        "2 LOST hol 1", "2 KILLED hol", "2 UNLOCK hol 1", "2 LOCK wai 1", "2 WAKE wai", "2 DISPATCH wai 0",
        "3 EXIT wai", "3 UNLOCK wai 1",
        "END 3", "PROC hol KILLED 2 2 0", "PROC wai EXITED 3 2 0", "CPU 0 3 2", "CPU 1 1 1",
        "MUTEX 1 - 0", "MUTEX 2 - 0", "MUTEX 3 - 0",
    ] + EMPTY + ["CLOSE 1 0 1", "CLOSE 2 - 0"]


def test_stopped_receiver_does_not_wake_and_no_timeout_follows():
    # rcv waits on channel 1 from t1 (timeout at t6) and is stopped at t3; snd waits on channel 2 from t2. At t4 the
    # close of channel 1 gives rcv EOF, and it enters STOPPED without WAKE; the close of channel 2 loses snd's
    # message, and snd wakes. rcv no longer times out at t6; it is continued then.
    out = run(close_spec(1, (0, 0), timeout=5, stop={"cont_queue": "TAIL", "slice": "NEW"}), """
        SPAWN at=0 name=rcv prio=5 prog=C1,R1,C1
        SPAWN at=0 name=snd prio=5 prog=C1,M2,C1
        STOP at=3 name=rcv
        CLOSE at=4 channel=1
        CLOSE at=4 channel=2
        CONT at=6 name=rcv
    """)
    assert out == [
        "0 ARRIVE rcv", "0 ARRIVE snd", "0 DISPATCH rcv 0",
        "1 BLOCK rcv RECV", "1 DISPATCH snd 0",
        "2 BLOCK snd SEND",
        "3 STOPPED rcv",
        "4 CHANNEL_CLOSED 1", "4 EOF rcv 1", "4 CHANNEL_CLOSED 2", "4 LOST snd 2", "4 WAKE snd", "4 DISPATCH snd 0",
        "5 EXIT snd",
        "6 CONTINUED rcv", "6 DISPATCH rcv 0",
        "7 EXIT rcv",
        "END 7", "PROC rcv EXITED 7 2 0", "PROC snd EXITED 5 2 1", "CPU 0 4 4",
    ] + EMPTY + ["CLOSE 1 4 0", "CLOSE 2 4 1"]


def test_smoke():
    smoke(["chclose"])
    smoke(["chclose", "kill", "stop", "mutex", "inherit"], n_specs=10, seed=1)


def test_changes_have_witnesses():
    found = witnessed_changes("chclose", n_specs=10)
    assert found.get("add", 0) >= 8, found
    assert found.get("The processes that wait on a channel that closes", 0) >= 6, found
    assert found.get("A process that sends on a closed channel, or waits to send on a channel that closes,", 0) >= 8, \
        found
