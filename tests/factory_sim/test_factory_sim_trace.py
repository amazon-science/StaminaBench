"""The trace on hand-checked workloads."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes


def trace_spec(until, mode="PROCESSED", follow=False, stations=(1, 1), **features):
    return spec_of(stations=stations, features={**features, "trace": {"until": until, "follow": follow,
                                                                      "mode": mode}})


def test_trace_until_termination_and_failures():
    out = run(trace_spec("END"), """
        RELEASE at=0 name=aaa prio=5 route=A2,B1
        RELEASE at=0 name=bbb prio=5 route=A1
        TRACE at=0 name=bbb
        TRACE at=0 name=bbb
        TRACE at=1 name=aaa
        TRACE at=1 name=zzz
        TRACE at=4 name=aaa
    """)
    # The second TRACE of bbb fails, as bbb is already traced; zzz does not exist and aaa has terminated at 4. bbb is
    # queued in run steps 0 and 1 and writes no line then. In run step 2 the lines come in machine order: A1, B1.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 TRACED bbb QUEUED",
        "0 TRACE_FAILED bbb", "0 START aaa A1",
        "1 TRACED aaa BUSY", "1 TRACE_FAILED zzz", "1 TRACE aaa A1 0",
        "2 FINISH aaa A1", "2 QUEUE aaa B", "2 START bbb A1", "2 START aaa B1", "2 TRACE bbb A1 0",
        "2 TRACE aaa B1 0",
        "3 FINISH bbb A1", "3 DONE bbb", "3 FINISH aaa B1", "3 DONE aaa",
        "4 TRACE_FAILED aaa",
        "END 5", "JOB aaa DONE 3 3 0", "JOB bbb DONE 3 1 2", "MACHINE A1 3 2", "MACHINE B1 1 1",
    ]


def test_trace_until_finish_with_setup_ticks():
    spec = trace_spec("FINISH", "HELD", stations=(1,), setups={"ticks": 1, "first": True})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A2,A1
        TRACE at=0 name=aaa
        TRACE at=2 name=aaa
        TRACE at=3 name=aaa
    """)
    # Mode HELD: the setup run step 0 has a line too, with the ticks left unchanged (2). At 2 aaa is still traced.
    # Its FINISH at 3 ends the trace, so the TRACE command of tick 3, after the completion step, traces it again.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 TRACED aaa QUEUED", "0 START aaa A1", "0 SETUP A1 1",
        "0 TRACE aaa A1 2",
        "1 TRACE aaa A1 1",
        "2 TRACE_FAILED aaa", "2 TRACE aaa A1 0",
        "3 FINISH aaa A1", "3 QUEUE aaa A", "3 TRACED aaa QUEUED", "3 START aaa A1", "3 TRACE aaa A1 0",
        "4 FINISH aaa A1", "4 DONE aaa",
        "END 4", "JOB aaa DONE 4 3 0", "MACHINE A1 3 2", "SETUPS A1 1 1",
    ]


def test_processed_mode_leaves_out_setup_ticks():
    spec = trace_spec("END", "PROCESSED", stations=(1,), setups={"ticks": 1, "first": True})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A2
        TRACE at=0 name=aaa
    """)
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 TRACED aaa QUEUED", "0 START aaa A1", "0 SETUP A1 1",
        "1 TRACE aaa A1 1", "2 TRACE aaa A1 0",
        "3 FINISH aaa A1", "3 DONE aaa",
        "END 3", "JOB aaa DONE 3 2 0", "MACHINE A1 2 1", "SETUPS A1 1 1",
    ]


SPLIT = """
    RELEASE at=0 name=aaa prio=5 route=A1,S2,B1
    TRACE at=0 name=aaa
    CANCEL at=2 name=aaa.1
"""
FOLLOW_FEATURES = {"split": {"queue": "TAIL", "prio": "SAME", "first": "JOB"}, "cancel": {"mode": "NOW"},
                   "replace": {"route": "WHOLE", "queue": "TAIL"}}


def test_children_and_replacements_follow_the_trace():
    # aaa.1 is traced from its SPLIT, but is never on a machine; it is traced when it is cancelled, so its
    # replacement aaa.1r is traced and writes a line in run step 2.
    out = run(trace_spec("END", follow=True, **FOLLOW_FEATURES), SPLIT)
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 TRACED aaa QUEUED", "0 START aaa A1", "0 TRACE aaa A1 0",
        "1 FINISH aaa A1", "1 SPLIT aaa aaa.1", "1 QUEUE aaa B", "1 QUEUE aaa.1 B", "1 START aaa B1",
        "1 TRACE aaa B1 0",
        "2 FINISH aaa B1", "2 DONE aaa", "2 CANCELLED aaa.1", "2 REPLACE aaa.1 aaa.1r", "2 QUEUE aaa.1r B",
        "2 START aaa.1r B1", "2 TRACE aaa.1r B1 0",
        "3 FINISH aaa.1r B1", "3 DONE aaa.1r",
        "END 3", "JOB aaa DONE 2 2 0", "JOB aaa.1 CANCELLED 2 0 1", "JOB aaa.1r DONE 3 1 0", "MACHINE A1 1 1",
        "MACHINE B1 2 2",
    ]


def test_children_do_not_follow_without_follow():
    out = run(trace_spec("END", follow=False, **FOLLOW_FEATURES), SPLIT)
    assert "2 TRACE aaa.1r B1 0" not in out and "1 TRACE aaa B1 0" in out


def test_trace_smoke_and_witnesses():
    smoke(["trace", "setups", "split", "replace", "buffers", "wiplog"], n_specs=8, n_workloads=10)
    found = witnessed_changes("trace", n_specs=6)
    assert found.get("add", 0) >= 5, found
    assert found.get("A TRACE command", 0) >= 4, found
