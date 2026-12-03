"""Breakdowns on hand-checked workloads: the three modes, failed commands (a machine that is down or up, a machine
the factory does not have), the IDLE choice after a repair, a setup and a preemption on a down machine, and a
pending cancel."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes

MODES_WORKLOAD = """
    RELEASE at=0 name=aaa prio=5 route=A3
    RELEASE at=0 name=bbb prio=5 route=A1
    RELEASE at=0 name=ccc prio=5 route=A2
    DOWN at=1 machine=A1
    DOWN at=1 machine=A3
    DOWN at=2 machine=A1
    UP at=2 machine=A2
    UP at=4 machine=A1
"""


def modes_spec(mode):
    # resume is off: a job that leaves a down machine keeps its progress all the same.
    return spec_of(stations=(2,), resume=False, features={"breakdowns": {"mode": mode}})


def test_head_and_tail_keep_the_progress_and_failed_commands():
    # At 0 aaa takes A1 and bbb A2; ccc waits. bbb ends at 1. At 1, A1 breaks down: aaa, with 2 ticks left, leaves
    # it without an event of its own and enters the queue. The factory has no A3: DOWN_FAILED. At 2, A1 is already
    # down and A2 is up: both commands fail. A1 is down in the run steps of 1, 2 and 3, and up from 4 on.
    head = ["0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc A",
            "0 START aaa A1", "0 START bbb A2",
            "1 FINISH bbb A2", "1 DONE bbb", "1 DOWN A1", "1 QUEUE aaa A", "1 DOWN_FAILED A3"]
    # HEAD: aaa goes before ccc and starts on A2 at once with its 2 ticks left; it ends at 3, and ccc runs 3 and 4.
    assert run(modes_spec("HEAD"), MODES_WORKLOAD) == head + [
        "1 START aaa A2", "2 DOWN_FAILED A1", "2 UP_FAILED A2",
        "3 FINISH aaa A2", "3 DONE aaa", "3 START ccc A2", "4 UP A1",
        "5 FINISH ccc A2", "5 DONE ccc",
        "END 5", "JOB aaa DONE 3 3 0", "JOB bbb DONE 1 1 0", "JOB ccc DONE 5 2 3",
        "MACHINE A1 1 1", "MACHINE A2 5 3", "DOWNTIME A1 1 3", "DOWNTIME A2 0 0",
    ]
    # TAIL: ccc goes first and runs 1 and 2; aaa waits in the queue in the run steps of 1 and 2, then runs 3 and 4
    # with the 2 ticks it had left.
    assert run(modes_spec("TAIL"), MODES_WORKLOAD) == head + [
        "1 START ccc A2", "2 DOWN_FAILED A1", "2 UP_FAILED A2",
        "3 FINISH ccc A2", "3 DONE ccc", "3 START aaa A2", "4 UP A1",
        "5 FINISH aaa A2", "5 DONE aaa",
        "END 5", "JOB aaa DONE 5 3 2", "JOB bbb DONE 1 1 0", "JOB ccc DONE 3 2 1",
        "MACHINE A1 1 1", "MACHINE A2 5 3", "DOWNTIME A1 1 3", "DOWNTIME A2 0 0",
    ]


def test_repaired_machine_is_idle_since_its_repair():
    spec = spec_of(stations=(2,), machine_pick="IDLE", features={"breakdowns": {"mode": "STAY"}})
    out = run(spec, """
        DOWN at=0 machine=A1
        RELEASE at=1 name=aaa prio=5 route=A1
        UP at=3 machine=A1
        RELEASE at=4 name=bbb prio=5 route=A1
    """)
    # A1, which never held a job, is down from 0 to 3. aaa takes A2 at 1 and leaves it at 2. The UP at 3 counts as
    # if the last job of A1 left it at 3, so at 4 A2 (idle since 2) has been idle longer than A1 (idle since 3).
    assert out == [
        "0 DOWN A1", "1 RELEASE aaa", "1 QUEUE aaa A", "1 START aaa A2", "2 FINISH aaa A2", "2 DONE aaa",
        "3 UP A1", "4 RELEASE bbb", "4 QUEUE bbb A", "4 START bbb A2", "5 FINISH bbb A2", "5 DONE bbb",
        "END 5", "JOB aaa DONE 2 1 0", "JOB bbb DONE 5 1 0", "MACHINE A1 0 0", "MACHINE A2 2 2",
        "DOWNTIME A1 1 3", "DOWNTIME A2 0 0",
    ]


def test_stay_keeps_the_setup_going_and_protects_the_job_from_preemption():
    spec = spec_of(stations=(2,), rule="PRIORITY", preempt=True, urgent="HIGH", preempted_to="TAIL", resume=True,
                   features={"setups": {"ticks": 3, "first": True}, "breakdowns": {"mode": "STAY"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=2 route=A4
        RELEASE at=1 name=bbb prio=3 route=A3
        DOWN at=2 machine=A1
        RELEASE at=2 name=top prio=9 route=A1
        UP at=4 machine=A1
    """)
    # Every machine needs a setup for its first job (first is on): aaa's setup on A1 takes the run steps of 0, 1
    # and 2, bbb's on A2 begins at 1. At 2, A1 breaks down with aaa on it, which stays. top finds no idle machine;
    # aaa (prio 2) is the least urgent job, but it is on a down machine and cannot be preempted, so top preempts
    # bbb (prio 3) on A2, whose setup is lost; A2 keeps family 1, so neither top nor bbb, when it starts again at
    # 3, needs a setup. The setup of A1 goes on in the run step of 2 although A1 is down; aaa is not processed in
    # the run step of 3 (down), then runs 4 to 7 and ends at 8. bbb, never processed before, runs 3 to 5.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1", "0 SETUP A1 1",
        "1 RELEASE bbb", "1 QUEUE bbb A", "1 START bbb A2", "1 SETUP A2 1",
        "2 DOWN A1", "2 RELEASE top", "2 QUEUE top A", "2 PREEMPT bbb A2", "2 QUEUE bbb A", "2 START top A2",
        "3 FINISH top A2", "3 DONE top", "3 START bbb A2",
        "4 UP A1",
        "6 FINISH bbb A2", "6 DONE bbb",
        "8 FINISH aaa A1", "8 DONE aaa",
        "END 8", "JOB aaa DONE 8 4 0", "JOB bbb DONE 6 3 1", "JOB top DONE 3 1 0",
        "MACHINE A1 4 1", "MACHINE A2 4 3", "SETUPS A1 1 1", "SETUPS A2 1 1", "DOWNTIME A1 1 2", "DOWNTIME A2 0 0",
    ]


def test_head_loses_the_setup_but_the_machine_keeps_its_family():
    spec = spec_of(stations=(1,), features={"setups": {"ticks": 2, "first": True}, "breakdowns": {"mode": "HEAD"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A2
        DOWN at=1 machine=A1
        UP at=2 machine=A1
    """)
    # aaa's setup on A1 takes 1 of its 2 run steps at 0; at 1, aaa leaves A1 with the DOWN event, and the rest of the
    # setup is lost. A1 keeps family 1, so aaa starts again at 2 without a setup and is processed at 2 and 3.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1", "0 SETUP A1 1",
        "1 DOWN A1", "1 QUEUE aaa A", "2 UP A1", "2 START aaa A1",
        "4 FINISH aaa A1", "4 DONE aaa",
        "END 4", "JOB aaa DONE 4 2 1", "MACHINE A1 2 2", "SETUPS A1 1 1", "DOWNTIME A1 1 1",
    ]


def test_pending_cancel_ends_the_job_at_the_breakdown():
    spec = spec_of(stations=(1,), features={"cancel": {"mode": "AFTER"}, "breakdowns": {"mode": "HEAD"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A3,A1
        CANCEL at=1 name=aaa
        DOWN at=2 machine=A1
        UP at=3 machine=A1
    """)
    # aaa is on A1 at 1, so its cancel is pending; at 2 it leaves A1 with the DOWN event and is cancelled right
    # after it instead of entering the queue. The simulation goes on until the UP command at 3 has taken effect.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1", "1 CANCEL_PENDING aaa", "2 DOWN A1", "2 CANCELLED aaa",
        "3 UP A1",
        "END 4", "JOB aaa CANCELLED 2 2 0", "MACHINE A1 2 1", "DOWNTIME A1 1 1",
    ]


def test_breakdowns_smoke_and_witnesses():
    smoke(["breakdowns"], n_specs=8, n_workloads=10)
    smoke(["breakdowns", "setups", "cancel", "fixtures", "setupaware", "maintenance", "shifts"], n_specs=8,
          n_workloads=10, seed=1)
    found = witnessed_changes("breakdowns", n_specs=8)
    assert found.get("add", 0) >= 7, found
    assert found.get("The job on a machine that breaks down", 0) >= 9, found
