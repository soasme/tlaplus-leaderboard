import json
import stat

from leaderboard.examples import check, measure, models
from leaderboard.registry import Checker


def examples(tmp_path):
    spec = tmp_path / "Examples" / "specifications" / "Clock"
    spec.mkdir(parents=True)
    (spec / "Clock.tla").write_text("---- MODULE Clock ----\n====\n")
    (spec / "Clock.cfg").write_text("INIT Init\n")
    models = [
        {
            "path": "specifications/Clock/Clock.cfg",
            "runtime": "00:00:01",
            "mode": "exhaustive search",
            "result": "success",
            "distinctStates": 12,
        },
        {"path": "specifications/Clock/Slow.cfg", "runtime": "01:00:00", "mode": "exhaustive search", "result": "success"},
        {"path": "specifications/Clock/Sym.cfg", "runtime": "00:00:01", "mode": "symbolic", "result": "success"},
        {"path": "specifications/Clock/Odd.cfg", "runtime": "00:00:01", "mode": "exhaustive search", "result": "unknown"},
    ]
    (spec / "manifest.json").write_text(
        json.dumps({"modules": [{"path": "specifications/Clock/Clock.tla", "features": [], "models": models}]})
    )
    return tmp_path / "Examples"


def fake(tmp_path, script):
    exe = tmp_path / "fake"
    exe.write_text("#!/bin/sh\n" + script)
    exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
    return Checker(id="fake", name="Fake", repo="", language="sh", run=(str(exe), "-config", "{config}", "{module}"))


def test_models_keep_exhaustive_ones_with_a_result_in_time(tmp_path):
    found = models(examples(tmp_path), "00:01:00")
    assert [(m.path, m.expected, m.states) for m in found] == [("specifications/Clock/Clock.cfg", "pass", 12)]


def test_check_compares_result_and_states(tmp_path):
    root = examples(tmp_path)
    model = models(root, "00:01:00")[0]
    library = tmp_path / "lib"
    library.mkdir()
    (library / "Extra.tla").write_text("")
    (library / "TLC.tla").write_text("")
    right = fake(
        tmp_path,
        '[ -f "$(dirname "$4")/Extra.tla" ] && [ ! -f "$(dirname "$4")/TLC.tla" ] || exit 3\n'
        'echo "20 states generated, 12 distinct states found, 0 states left on queue."\n',
    )
    run = check(right, model, root, [library], {}, 1, 10)
    assert (run.model, run.status, run.states, run.outcome) == ("Clock/Clock", 0, 12, "agree")
    wrong = fake(tmp_path, 'echo "20 states generated, 13 distinct states found, 0 states left on queue."\n')
    assert check(wrong, model, root, [], {}, 1, 10).outcome == "state count"
    assert check(fake(tmp_path, "exit 12\n"), model, root, [], {}, 1, 10).outcome == "violation disputed"


def test_measure_kills_at_the_timeout(tmp_path):
    status, seconds, _, _ = measure(["sh", "-c", "sleep 5 & wait"], tmp_path, 0.3)
    assert status is None and seconds < 3
    status, _, rss, output = measure(["sh", "-c", "echo hi; exit 7"], tmp_path, 5)
    assert (status, output) == (7, "hi\n") and rss > 0
