"""Status on hand-checked workloads: the fields in every core state, a name that no job has, the line written when
the command takes effect or at the end of the run step, the reasons of waits for a slot of the curing rack, the
effective priority of a promoted job and a blocked job."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes

ROUTE = """
    RELEASE at=0 name=aaa prio=4 route=A2,W2,B1
    STATUS at=0 name=aaa
    STATUS at=0 name=zzz
    STATUS at=1 name=aaa
    STATUS at=3 name=aaa
    STATUS at=9 name=aaa
"""
# aaa is queued at A at 0, runs on A1 at 0 and 1, cures from 2 to 4, moves to B from 4 to 5 and ends B1 at 6. The
# STATUS command of tick 9 keeps the simulation going until 9, so that it ends at 10.
TAIL = ["4 WAKE aaa", "4 WAIT aaa MOVE", "5 WAKE aaa", "5 QUEUE aaa B", "5 START aaa B1",
        "6 FINISH aaa B1", "6 DONE aaa"]
REPORT = ["END 10", "JOB aaa DONE 6 3 0", "MACHINE A1 2 1", "MACHINE B1 1 1"]


def test_status_when_the_command_takes_effect():
    spec = spec_of(stations=(1, 1), transfer=1, features={"status": {"when": "NOW"}})
    # In the commands step the run step of the tick has not happened: at 0 aaa is QUEUED with its 2 ticks left and
    # nothing done, at 1 it is BUSY on A1 with 1 tick left after one run step, at 3 it waits for its cure (reason
    # CURE, no ticks left field), and at 9 it is DONE, with `-` for its place, its ticks left and its priority.
    assert run(spec, ROUTE) == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 STATUS aaa QUEUED A 2 4 0 0", "0 STATUS_FAILED zzz",
        "0 START aaa A1",
        "1 STATUS aaa BUSY A1 1 4 1 0",
        "2 FINISH aaa A1", "2 WAIT aaa CURE",
        "3 STATUS aaa WAITING CURE - 4 2 0",
    ] + TAIL + ["9 STATUS aaa DONE - - - 3 0"] + REPORT


def test_status_at_the_end_of_the_run_step():
    spec = spec_of(stations=(1, 1), transfer=1, features={"status": {"when": "END"}})
    # The lines come after the run step of their tick, in file order: at 0 aaa has started and been processed once,
    # at 1 it has no tick left.
    assert run(spec, ROUTE) == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1",
        "0 STATUS aaa BUSY A1 1 4 1 0", "0 STATUS_FAILED zzz",
        "1 STATUS aaa BUSY A1 0 4 2 0",
        "2 FINISH aaa A1", "2 WAIT aaa CURE",
        "3 STATUS aaa WAITING CURE - 4 2 0",
    ] + TAIL + ["9 STATUS aaa DONE - - - 3 0"] + REPORT


def test_a_job_created_later_in_the_tick():
    workload = """
        RELEASE at=0 name=aaa prio=5 route=A2
        STATUS at=0 name=bbb
        RELEASE at=0 name=bbb prio=3 route=A1
    """
    # When the command takes effect, bbb has not been created; at the end of the run step it has, and it waited in
    # the queue of A for the run step of 0 behind aaa.
    head = ["0 RELEASE aaa", "0 QUEUE aaa A"]
    tail = ["2 FINISH aaa A1", "2 DONE aaa", "2 START bbb A1", "3 FINISH bbb A1", "3 DONE bbb",
            "END 3", "JOB aaa DONE 2 2 0", "JOB bbb DONE 3 1 2", "MACHINE A1 3 2"]
    now = run(spec_of(stations=(1,), features={"status": {"when": "NOW"}}), workload)
    assert now == head + ["0 STATUS_FAILED bbb", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1"] + tail
    end = run(spec_of(stations=(1,), features={"status": {"when": "END"}}), workload)
    assert end == head + ["0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1", "0 STATUS bbb QUEUED A 1 3 0 1"] + tail


def test_the_reason_of_the_last_wait_for_a_rack_slot():
    spec = spec_of(stations=(2,), features={"racks": {"slots": 1, "order": "FIFO", "full": "WAIT"},
                                            "status": {"when": "NOW"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,W3,A1
        RELEASE at=0 name=bbb prio=5 route=A1,W3,A1
        STATUS at=1 name=bbb
        STATUS at=4 name=bbb
    """)
    # aaa takes the only slot at 1 and cures until 4; bbb waits for a slot (RACK). At 4 aaa gives the slot back
    # before it wakes, so bbb's cure starts with `WAIT bbb CURE`, and the status of 4, after the wakeups step, shows
    # the reason of that last WAIT event.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1", "0 START bbb A2",
        "1 FINISH aaa A1", "1 WAIT aaa CURE", "1 FINISH bbb A2", "1 WAIT bbb RACK",
        "1 STATUS bbb WAITING RACK - 5 1 0",
        "4 WAIT bbb CURE", "4 WAKE aaa", "4 QUEUE aaa A", "4 STATUS bbb WAITING CURE - 5 1 0", "4 START aaa A1",
        "5 FINISH aaa A1", "5 DONE aaa",
        "7 WAKE bbb", "7 QUEUE bbb A", "7 START bbb A1",
        "8 FINISH bbb A1", "8 DONE bbb",
        "END 8", "JOB aaa DONE 5 2 0", "JOB bbb DONE 8 2 0", "MACHINE A1 3 3", "MACHINE A2 1 1", "RACKS 1 1",
    ]


def test_the_effective_priority_of_a_promoted_job():
    spec = spec_of(stations=(1, 1), features={"promote": {"mode": "SET", "scope": "END"},
                                              "status": {"when": "NOW"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=2 route=A1,P8,B2
        STATUS at=1 name=aaa
        STATUS at=3 name=aaa
    """)
    # The P step at 1 promotes aaa until it ends B2: its effective priority is 8 while it is queued at B and on B1;
    # once it has finished, the priority field is `-`.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1",
        "1 FINISH aaa A1", "1 PROMOTED aaa 8", "1 QUEUE aaa B", "1 STATUS aaa QUEUED B 2 8 1 0", "1 START aaa B1",
        "3 FINISH aaa B1", "3 DONE aaa", "3 STATUS aaa DONE - - - 3 0",
        "END 4", "JOB aaa DONE 3 3 0", "MACHINE A1 1 1", "MACHINE B1 2 1",
    ]


def test_a_blocked_job_has_the_station_it_is_blocked_for():
    spec = spec_of(stations=(1, 1), features={"buffers": {"caps": [3, 1], "order": "FIFO"},
                                              "status": {"when": "NOW"}})
    out = run(spec, """
        RELEASE at=0 name=bbb prio=5 route=B4
        RELEASE at=0 name=ccc prio=5 route=B1
        RELEASE at=0 name=aaa prio=5 route=A1,B1
        STATUS at=1 name=aaa
        STATUS at=1 name=ccc
    """)
    # bbb fills the buffer of B at 0, so ccc is blocked at its release and aaa when it ends A1 at 1; both are still
    # blocked in the commands step of 1 (ccc is unblocked in the dispatch step): place B, ticks left `-`.
    assert out == [
        "0 RELEASE bbb", "0 QUEUE bbb B", "0 RELEASE ccc", "0 BLOCKED ccc B", "0 RELEASE aaa", "0 QUEUE aaa A",
        "0 START aaa A1", "0 START bbb B1",
        "1 FINISH aaa A1", "1 BLOCKED aaa B", "1 STATUS aaa BLOCKED B - 5 1 0", "1 STATUS ccc BLOCKED B - 5 0 0",
        "1 UNBLOCKED ccc", "1 QUEUE ccc B",
        "4 FINISH bbb B1", "4 DONE bbb", "4 START ccc B1",
        "5 FINISH ccc B1", "5 DONE ccc", "5 UNBLOCKED aaa", "5 QUEUE aaa B", "5 START aaa B1",
        "6 FINISH aaa B1", "6 DONE aaa",
        "END 6", "JOB bbb DONE 4 4 0 0", "JOB ccc DONE 5 1 3 1", "JOB aaa DONE 6 2 0 4",
        "MACHINE A1 1 1", "MACHINE B1 6 3", "BUFFER A 0 0", "BUFFER B 2 0",
    ]


def test_smoke_and_witnesses():
    smoke(["status"], n_specs=8, n_workloads=10)
    smoke(["status", "hold", "buffers", "racks", "transport", "reroute", "split", "replace", "cancel"],
          n_specs=8, n_workloads=10, seed=1)
    found = witnessed_changes("status")
    assert found.get("add", 0) >= 8, found
    assert found.get("A STATUS command", 0) >= 7, found
