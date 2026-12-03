"""Queue alarms on hand-checked workloads: an alarm that goes on and off by both clear rules and both counts, the
order of the stations, an alarm that goes on again, and a held job that leaves the queue."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes


def alarm(level=3, clear="BELOW", count="QUEUE"):
    return {"level": level, "clear": clear, "count": count}


ONE = """
    RELEASE at=0 name=aaa prio=5 route=A2
    RELEASE at=0 name=bbb prio=5 route=A1
    RELEASE at=0 name=ccc prio=5 route=A1
    RELEASE at=0 name=ddd prio=5 route=A1
"""
BODY = ["0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc A",
        "0 RELEASE ddd", "0 QUEUE ddd A", "0 START aaa A1"]
REPORT = ["END 5", "JOB aaa DONE 2 2 0", "JOB bbb DONE 3 1 2", "JOB ccc DONE 4 1 3", "JOB ddd DONE 5 1 4",
          "MACHINE A1 5 4"]


def test_on_and_off_by_both_rules_and_both_counts():
    # One machine, FIFO, level 3. After the dispatch step, the queue of A holds 3 jobs at 0 and 1 (aaa is on A1),
    # 2 at 2, 1 at 3 and 0 at 4; aaa ends at 2, and then one job ends at each tick.
    spec = spec_of(stations=(1,), features={"alarm": alarm(3, "BELOW", "QUEUE")})
    # BELOW: on at 0 with length 3, off at 2 with length 2: on in the run steps of 0 and 1.
    assert run(spec, ONE) == BODY + [
        "0 ALARM A 3",
        "2 FINISH aaa A1", "2 DONE aaa", "2 START bbb A1", "2 CLEAR A 2",
        "3 FINISH bbb A1", "3 DONE bbb", "3 START ccc A1",
        "4 FINISH ccc A1", "4 DONE ccc", "4 START ddd A1",
        "5 FINISH ddd A1", "5 DONE ddd",
    ] + REPORT + ["ALARMS A 1 2"]
    # EMPTY: the alarm stays on with the lengths 2 and 1 and goes off at 4 with length 0: on at 0 to 3.
    spec = spec_of(stations=(1,), features={"alarm": alarm(3, "EMPTY", "QUEUE")})
    assert run(spec, ONE) == BODY + [
        "0 ALARM A 3",
        "2 FINISH aaa A1", "2 DONE aaa", "2 START bbb A1",
        "3 FINISH bbb A1", "3 DONE bbb", "3 START ccc A1",
        "4 FINISH ccc A1", "4 DONE ccc", "4 START ddd A1", "4 CLEAR A 0",
        "5 FINISH ddd A1", "5 DONE ddd",
    ] + REPORT + ["ALARMS A 1 4"]
    # LOAD: the job on A1 counts too, so the lengths are 4, 4, 3, 2 and 1: on at 0 with length 4, off at 3 with
    # length 2.
    spec = spec_of(stations=(1,), features={"alarm": alarm(3, "BELOW", "LOAD")})
    assert run(spec, ONE) == BODY + [
        "0 ALARM A 4",
        "2 FINISH aaa A1", "2 DONE aaa", "2 START bbb A1",
        "3 FINISH bbb A1", "3 DONE bbb", "3 START ccc A1", "3 CLEAR A 2",
        "4 FINISH ccc A1", "4 DONE ccc", "4 START ddd A1",
        "5 FINISH ddd A1", "5 DONE ddd",
    ] + REPORT + ["ALARMS A 1 3"]


def test_station_order_and_a_second_alarm():
    # Stations A and B with one machine each, level 3. Four jobs of 1 tick at each station at 0: after the dispatch
    # step of 0, each queue holds 3 jobs, and the alarms go on in the order of the station letters, after every START
    # of the step; they go off at 1. Two jobs released at A at 2 make its queue 3 again after the START of 2: a
    # second alarm, which goes off at 3. Only the alarm events and the report are checked.
    spec = spec_of(stations=(1, 1), features={"alarm": alarm(3)})
    workload = "\n".join([f"RELEASE at=0 name={n} prio=5 route=B1" for n in ("bba", "bbb", "bbc", "bbd")]
                         + [f"RELEASE at=0 name={n} prio=5 route=A1" for n in ("aaa", "aab", "aac", "aad")]
                         + [f"RELEASE at=2 name={n} prio=5 route=A1" for n in ("aae", "aaf")])
    out = run(spec, workload)
    assert out[out.index("0 START bba B1") + 1:out.index("0 START bba B1") + 3] == ["0 ALARM A 3", "0 ALARM B 3"]
    assert [line for line in out if "ALARM" in line or "CLEAR" in line] == [
        "0 ALARM A 3", "0 ALARM B 3", "1 CLEAR A 2", "1 CLEAR B 2", "2 ALARM A 3", "3 CLEAR A 2",
        "ALARMS A 2 2", "ALARMS B 1 1"]
    assert "END 6" in out


def test_a_held_job_leaves_the_queue():
    # Hold, a held queued job leaves its queue. Level 3: at 0 the queue of A holds bbb, ccc and ddd (alarm on); the
    # HOLD of ccc at 1 takes it out of the queue, so the length after the dispatch step of 1 is 2 and the alarm goes
    # off. With LOAD, aaa on A1 counts too: the length at 1 is 3 and the alarm stays on, until aaa ends at 2 and bbb
    # takes A1, which leaves ddd alone in the queue: the length is 2. ccc is freed at 6, when the queue is empty, and
    # starts at once, so no alarm goes on again.
    hold = {"queued": "LEAVE", "busy": "FINISH", "free_to": "TAIL"}
    workload = ONE + "HOLD at=1 name=ccc\nFREE at=6 name=ccc"
    spec = spec_of(stations=(1,), features={"hold": hold, "alarm": alarm(3, "BELOW", "QUEUE")})
    out = run(spec, workload)
    assert [line for line in out if "ALARM" in line or "CLEAR" in line or "HELD" in line] == [
        "0 ALARM A 3", "1 HELD ccc", "1 CLEAR A 2", "ALARMS A 1 1"]
    spec = spec_of(stations=(1,), features={"hold": hold, "alarm": alarm(3, "BELOW", "LOAD")})
    out = run(spec, workload)
    assert [line for line in out if "ALARM" in line or "CLEAR" in line] == [
        "0 ALARM A 4", "2 CLEAR A 2", "ALARMS A 1 2"]
    assert "END 7" in out


def test_smoke():
    smoke(["alarm"])
    smoke(["alarm", "pause", "quota", "buffers", "hold", "cadence", "conwip", "outsourcing", "transport", "split"],
          n_specs=10)


def test_every_change_has_witnesses():
    found = witnessed_changes("alarm")
    assert found.get("add", 0) >= 8, found
    assert len(found) == 4 and min(found.values()) >= 6, found
