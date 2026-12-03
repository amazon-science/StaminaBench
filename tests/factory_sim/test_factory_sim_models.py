"""The three model features (fixtures, cancel, setups) on hand-checked workloads."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_fixture_handed_over_at_return():
    spec = spec_of(stations=(1, 1), features={"fixtures": {"counts": [1, 1], "handoff": "FIFO"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,F1,B2,R1,A1
        RELEASE at=0 name=bbb prio=5 route=A1,F1,B1
    """)
    # aaa takes the only fixture of type 1 at 1; bbb waits for it at 2 and takes it when aaa returns it at 3, before
    # aaa goes on to A. bbb returns it in its clean-up at 4.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1",
        "1 FINISH aaa A1", "1 TAKE aaa 1", "1 QUEUE aaa B", "1 START bbb A1", "1 START aaa B1",
        "2 FINISH bbb A1", "2 WAIT bbb FIXTURE",
        "3 FINISH aaa B1", "3 RETURN aaa 1", "3 TAKE bbb 1", "3 WAKE bbb", "3 QUEUE bbb B", "3 QUEUE aaa A",
        "3 START aaa A1", "3 START bbb B1",
        "4 FINISH aaa A1", "4 DONE aaa", "4 FINISH bbb B1", "4 DONE bbb", "4 RETURN bbb 1",
        "END 4", "JOB aaa DONE 4 4 0", "JOB bbb DONE 4 2 1", "MACHINE A1 3 3", "MACHINE B1 3 2",
        "FIXTURE 1 1 0", "FIXTURE 2 1 0",
    ]


def test_cancel_after_leaving_the_machine():
    spec = spec_of(stations=(1, 1), features={"cancel": {"mode": "AFTER"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A3,B1
        RELEASE at=0 name=bbb prio=5 route=A1
        CANCEL at=1 name=aaa
        CANCEL at=1 name=bbb
        CANCEL at=2 name=aaa
    """)
    # aaa is on A1 at 1, so its cancel is pending until its FINISH at 3; bbb is queued and is cancelled at once; the
    # second cancel of aaa fails because its cancel is pending.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1",
        "1 CANCEL_PENDING aaa", "1 CANCELLED bbb",
        "2 CANCEL_FAILED aaa",
        "3 FINISH aaa A1", "3 CANCELLED aaa",
        "END 3", "JOB aaa CANCELLED 3 3 0", "JOB bbb CANCELLED 1 0 1", "MACHINE A1 3 1", "MACHINE B1 0 0",
    ]


def test_setup_when_the_family_changes():
    spec = spec_of(stations=(1,), features={"setups": {"ticks": 2, "first": False}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1 fam=2
        RELEASE at=0 name=bbb prio=5 route=A1
        RELEASE at=0 name=ccc prio=5 route=A1
    """)
    # A1 has no family at 0 and needs no setup; bbb (family 1) needs a setup of 2 run steps after aaa (family 2).
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc A",
        "0 START aaa A1",
        "1 FINISH aaa A1", "1 DONE aaa", "1 START bbb A1", "1 SETUP A1 1",
        "4 FINISH bbb A1", "4 DONE bbb", "4 START ccc A1",
        "5 FINISH ccc A1", "5 DONE ccc",
        "END 5", "JOB aaa DONE 1 1 0", "JOB bbb DONE 4 1 1", "JOB ccc DONE 5 1 4", "MACHINE A1 3 3",
        "SETUPS A1 1 1",
    ]


def test_models_smoke_and_witnesses():
    smoke(["fixtures", "cancel", "setups"], n_specs=10, n_workloads=10)
    for name in ("fixtures", "cancel", "setups"):
        found = witnessed_changes(name, n_specs=6)
        assert found.get("add", 0) >= 5, (name, found)
