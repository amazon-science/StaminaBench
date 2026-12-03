"""Maintenance on hand-checked workloads: the count of starts, the point of the dispatch step at which maintenances
end and begin, the IDLE choice after a maintenance, the family of a maintained machine, preemptions, and a machine
that breaks down during a maintenance."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes


def maint(every=3, ticks=2, clear=False):
    return {"every": every, "ticks": ticks, "clear": clear}


def test_due_machine_is_maintained_once_its_job_leaves():
    spec = spec_of(stations=(1,), features={"maintenance": maint(every=3, ticks=2)})
    out = run(spec, "RELEASE at=0 name=aaa prio=5 route=A1,A1,A1,A1")
    # aaa starts on A1 at 0, 1 and 2: the count of A1 reaches 3 at its third START. At 3 aaa ends its operation and
    # enters the queue for the next one; at the start of the dispatch step A1 holds no job and is due, so it begins
    # a maintenance that ends at 3 + 2 = 5, before the dispatch step of 5, in which aaa starts again.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1",
        "1 FINISH aaa A1", "1 QUEUE aaa A", "1 START aaa A1",
        "2 FINISH aaa A1", "2 QUEUE aaa A", "2 START aaa A1",
        "3 FINISH aaa A1", "3 QUEUE aaa A", "3 MAINT_START A1",
        "5 MAINT_END A1", "5 START aaa A1",
        "6 FINISH aaa A1", "6 DONE aaa",
        "END 6", "JOB aaa DONE 6 4 2", "MACHINE A1 4 4", "MAINTENANCE A1 1 1",
    ]


def test_maintained_machine_is_idle_since_the_end_of_its_maintenance():
    spec = spec_of(stations=(2,), machine_pick="IDLE", features={"maintenance": maint(every=3, ticks=3)})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,A1,A1
        RELEASE at=0 name=bbb prio=5 route=A4
        RELEASE at=6 name=ccc prio=5 route=A1
    """)
    # At 0 both machines are idle since 0: aaa takes A1, bbb A2. aaa starts on A1 again at 1 and 2 (A2 is busy) and
    # leaves it at 3 with a count of 3: maintenance from 3 to 6. bbb leaves A2 at 4. At 6 the release comes first
    # (commands step), then the maintenance ends at the start of the dispatch step: A1 counts as idle since 6 and
    # A2 since 4, so ccc starts on A2.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1", "0 START bbb A2",
        "1 FINISH aaa A1", "1 QUEUE aaa A", "1 START aaa A1",
        "2 FINISH aaa A1", "2 QUEUE aaa A", "2 START aaa A1",
        "3 FINISH aaa A1", "3 DONE aaa", "3 MAINT_START A1",
        "4 FINISH bbb A2", "4 DONE bbb",
        "6 RELEASE ccc", "6 QUEUE ccc A", "6 MAINT_END A1", "6 START ccc A2",
        "7 FINISH ccc A2", "7 DONE ccc",
        "END 7", "JOB aaa DONE 3 3 0", "JOB bbb DONE 4 4 0", "JOB ccc DONE 7 1 0",
        "MACHINE A1 3 3", "MACHINE A2 5 2", "MAINTENANCE A1 0 1", "MAINTENANCE A2 2 0",
    ]


def test_maintenance_and_the_family_of_the_machine():
    workload = """
        RELEASE at=0 name=aaa prio=5 route=A1,A1,A1 fam=2
        RELEASE at=3 name=bbb prio=5 route=A1 fam=1
    """
    head = ["0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1",
            "1 FINISH aaa A1", "1 QUEUE aaa A", "1 START aaa A1",
            "2 FINISH aaa A1", "2 QUEUE aaa A", "2 START aaa A1",
            "3 FINISH aaa A1", "3 DONE aaa", "3 RELEASE bbb", "3 QUEUE bbb A", "3 MAINT_START A1",
            "4 MAINT_END A1", "4 START bbb A1"]
    setups = {"ticks": 1, "first": False}
    # A machine without a family needs no setup (first is off). With clear, A1 loses family 2 when its maintenance
    # begins at 3, so bbb (family 1) starts on it at 4 without a setup and ends at 5.
    clear = spec_of(stations=(1,), features={"setups": setups, "maintenance": maint(every=3, ticks=1, clear=True)})
    assert run(clear, workload) == head + [
        "5 FINISH bbb A1", "5 DONE bbb",
        "END 5", "JOB aaa DONE 3 3 0", "JOB bbb DONE 5 1 1", "MACHINE A1 4 4", "SETUPS A1 1 0", "MAINTENANCE A1 1 1",
    ]
    # Without clear, A1 keeps family 2: bbb needs a setup in the run step of 4 and ends at 6.
    keep = spec_of(stations=(1,), features={"setups": setups, "maintenance": maint(every=3, ticks=1, clear=False)})
    assert run(keep, workload) == head + [
        "4 SETUP A1 1", "6 FINISH bbb A1", "6 DONE bbb",
        "END 6", "JOB aaa DONE 3 3 0", "JOB bbb DONE 6 1 1", "MACHINE A1 4 4", "SETUPS A1 1 1", "MAINTENANCE A1 1 1",
    ]


def test_preemptions_do_not_free_the_machine():
    spec = spec_of(stations=(1,), rule="PRIORITY", preempt=True, urgent="HIGH", preempted_to="TAIL", resume=True,
                   features={"maintenance": maint(every=3, ticks=1)})
    out = run(spec, """
        RELEASE at=0 name=low prio=2 route=A3
        RELEASE at=1 name=mid prio=5 route=A2
        RELEASE at=2 name=top prio=8 route=A1
    """)
    # The count of A1 reaches 3 at top's START at 2, but A1 never holds no job until top ends at 3: the maintenance
    # takes the dispatch step of 3 only. At 4 mid (more urgent) starts first with its 1 tick left, then low with
    # its 2 ticks left; the count of A1 is 2 at the end.
    assert out == [
        "0 RELEASE low", "0 QUEUE low A", "0 START low A1",
        "1 RELEASE mid", "1 QUEUE mid A", "1 PREEMPT low A1", "1 QUEUE low A", "1 START mid A1",
        "2 RELEASE top", "2 QUEUE top A", "2 PREEMPT mid A1", "2 QUEUE mid A", "2 START top A1",
        "3 FINISH top A1", "3 DONE top", "3 MAINT_START A1",
        "4 MAINT_END A1", "4 START mid A1",
        "5 FINISH mid A1", "5 DONE mid", "5 START low A1",
        "7 FINISH low A1", "7 DONE low",
        "END 7", "JOB low DONE 7 3 4", "JOB mid DONE 5 2 2", "JOB top DONE 3 1 0",
        "MACHINE A1 6 5", "MAINTENANCE A1 2 1",
    ]


def test_breakdown_during_a_maintenance():
    spec = spec_of(stations=(1,), features={"breakdowns": {"mode": "HEAD"}, "maintenance": maint(every=3, ticks=2)})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,A1,A1,A2
        DOWN at=4 machine=A1
        UP at=7 machine=A1
    """)
    # The maintenance runs from 3 to 5. A1 breaks down at 4, during it: the maintenance still ends at 5, but A1
    # takes no job until its repair at 7, when aaa starts its last operation (run steps 7 and 8).
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1",
        "1 FINISH aaa A1", "1 QUEUE aaa A", "1 START aaa A1",
        "2 FINISH aaa A1", "2 QUEUE aaa A", "2 START aaa A1",
        "3 FINISH aaa A1", "3 QUEUE aaa A", "3 MAINT_START A1",
        "4 DOWN A1", "5 MAINT_END A1", "7 UP A1", "7 START aaa A1",
        "9 FINISH aaa A1", "9 DONE aaa",
        "END 9", "JOB aaa DONE 9 5 4", "MACHINE A1 5 4", "DOWNTIME A1 1 3", "MAINTENANCE A1 1 1",
    ]


def test_unfinished_maintenance_does_not_delay_the_end():
    spec = spec_of(stations=(2,), features={"maintenance": maint(every=3, ticks=3)})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,A1,A1
        RELEASE at=0 name=bbb prio=5 route=A4
    """)
    # A1 begins a maintenance at 3 that would end at 6, but every job has terminated at 4: the simulation ends then,
    # without a MAINT_END event.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1", "0 START bbb A2",
        "1 FINISH aaa A1", "1 QUEUE aaa A", "1 START aaa A1",
        "2 FINISH aaa A1", "2 QUEUE aaa A", "2 START aaa A1",
        "3 FINISH aaa A1", "3 DONE aaa", "3 MAINT_START A1",
        "4 FINISH bbb A2", "4 DONE bbb",
        "END 4", "JOB aaa DONE 3 3 0", "JOB bbb DONE 4 4 0", "MACHINE A1 3 3", "MACHINE A2 4 1",
        "MAINTENANCE A1 0 1", "MAINTENANCE A2 1 0",
    ]
    # When the last job ends at the third START's FINISH, the end check comes before the dispatch step: A1 is due
    # but never maintained.
    single = spec_of(stations=(1,), features={"maintenance": maint(every=3, ticks=3)})
    assert run(single, "RELEASE at=0 name=aaa prio=5 route=A1,A1,A1")[-6:] == [
        "3 FINISH aaa A1", "3 DONE aaa", "END 3", "JOB aaa DONE 3 3 0", "MACHINE A1 3 3", "MAINTENANCE A1 3 0"]


def test_maintenance_smoke_and_witnesses():
    smoke(["maintenance"], n_specs=8, n_workloads=10)
    smoke(["maintenance", "setups", "cancel", "fixtures", "setupaware", "breakdowns", "shifts"], n_specs=8,
          n_workloads=10, seed=1)
    found = witnessed_changes("maintenance", n_specs=8)
    assert found.get("add", 0) >= 7, found
    for key in ("A machine is", "A maintenance"):
        assert found.get(key, 0) >= 6, (key, found)
