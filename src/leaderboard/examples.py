"""The real-specs track: check tlaplus/Examples' models and time them.

Each exhaustive-search model whose manifest records its result runs once with
the checker and once with TLC, on the same machine. Each is compared with the
result the manifest records, and the distinct states when it records them: what
the spec's authors and Examples' CI expect, though a checker computed it too.
TLC's time and memory are the baseline of the checker's, on the models where
both reach the recorded result.
"""

from __future__ import annotations

import json
import os
import platform
import re
import shutil
import signal
import subprocess
import tempfile
import threading
import time
from dataclasses import asdict, dataclass
from pathlib import Path

from .outcome import classify, verdict_of_status
from .registry import RESULTS, Checker

COUNTS = re.compile(r"(\d+) states generated, (\d+) distinct states found")
EXPECTED = {"success": "pass", "safety failure": "violation", "liveness failure": "violation"}
# Models that need a setup Examples' CI gives them, and this harness does not.
SKIP = {
    # Its trace, named by the JSON variable, is written by another workflow first.
    "specifications/ewd998/EWD998ChanTrace.cfg",
}
# Modules every checker provides, which a library must not shadow.
STANDARD = {
    "Naturals",
    "Integers",
    "Reals",
    "Sequences",
    "FiniteSets",
    "TLC",
    "Bags",
    "Randomization",
    "RealTime",
    "Toolbox",
    "TLCExt",
}


@dataclass(frozen=True)
class Model:
    path: str  # specifications/<spec>/<model>.cfg
    module: str  # specifications/<spec>/<module>.tla
    runtime: str  # hh:mm:ss on Examples' CI
    expected: str
    states: int | None


@dataclass(frozen=True)
class Run:
    model: str
    status: int | None
    seconds: float
    rss_mb: float
    states: int | None
    outcome: str


def models(examples: Path, max_runtime: str, only: str = "") -> list[Model]:
    found = []
    for manifest in sorted(examples.glob("specifications/*/manifest.json")):
        for module in json.loads(manifest.read_text())["modules"]:
            for model in module["models"]:
                if (
                    model["mode"] == "exhaustive search"
                    and model["result"] in EXPECTED
                    and model["runtime"] != "unknown"
                    and model["runtime"] <= max_runtime
                    and only in model["path"]
                    and "action composition" not in module["features"]
                    and model["path"] not in SKIP
                ):
                    found.append(
                        Model(
                            model["path"],
                            module["path"],
                            model["runtime"],
                            EXPECTED[model["result"]],
                            model.get("distinctStates"),
                        )
                    )
    return found


def measure(command: list[str], cwd: Path, timeout: float) -> tuple[int | None, float, float, str]:
    """Exit status (None on timeout), wall seconds, peak resident MB, and output."""
    with tempfile.TemporaryFile() as out:
        start = time.perf_counter()
        process = subprocess.Popen(command, cwd=cwd, stdout=out, stderr=subprocess.STDOUT, start_new_session=True)
        timer = threading.Timer(timeout, os.killpg, (process.pid, signal.SIGKILL))
        timer.start()
        _, wait_status, usage = os.wait4(process.pid, 0)
        seconds = time.perf_counter() - start
        timed_out = not timer.is_alive()
        timer.cancel()
        process.returncode = os.waitstatus_to_exitcode(wait_status)
        out.seek(0)
        output = out.read().decode(errors="replace")
    # ru_maxrss is in kilobytes on Linux and bytes on macOS.
    rss_mb = usage.ru_maxrss / (2**20 if platform.system() == "Darwin" else 2**10)
    return (None if timed_out else process.returncode), seconds, rss_mb, output


def stage(examples: Path, model: Model, libraries: list[Path], directory: Path) -> None:
    shutil.copytree(examples / Path(model.path).parent, directory)
    for library in libraries:
        for module in library.glob("*.tla"):
            if module.stem not in STANDARD and not (directory / module.name).exists():
                shutil.copy(module, directory)


def check(
    checker: Checker,
    model: Model,
    examples: Path,
    libraries: list[Path],
    tools: dict[str, str],
    workers: int,
    timeout: float,
) -> Run:
    """Check one model; `tools` fills the command's other placeholders, such as {tla2tools}."""
    with tempfile.TemporaryDirectory() as tmp:
        directory = Path(tmp).resolve() / "spec"
        stage(examples, model, libraries, directory)
        command = checker.command(
            dir=str(directory),
            module=str(directory / Path(model.module).name),
            config=str(directory / Path(model.path).name),
            workers=str(workers),
            **tools,
        )
        status, seconds, rss_mb, output = measure(command, directory, timeout)
    counts = COUNTS.findall(output)
    states = int(counts[-1][1]) if counts else None
    got = "timeout" if status is None else verdict_of_status(status, nonzero=checker.nonzero)
    outcome = classify(model.expected, got, model.states, states, nonzero=checker.nonzero)
    return Run(
        model.path.removeprefix("specifications/").removesuffix(".cfg"),
        status,
        round(seconds, 3),
        round(rss_mb, 1),
        states,
        outcome,
    )


def run(
    checker: Checker,
    tlc: Checker,
    examples: Path,
    libraries: list[Path],
    tools: dict[str, str],
    *,
    workers: int,
    timeout: float,
    max_runtime: str,
    only: str = "",
) -> Path:
    """Check every model with the checker and, on the same machine, with TLC, whose times are the baseline."""
    chosen = models(examples, max_runtime, only)
    runs: dict[str, list[Run]] = {checker.id: [], "tlc": []}
    for i, model in enumerate(chosen, 1):
        for c in {checker.id: checker, "tlc": tlc}.values():
            result = check(c, model, examples, libraries, tools, workers, timeout)
            runs[c.id].append(result)
            print(f"[{i}/{len(chosen)}] {c.name} {result.model}: {result.outcome} in {result.seconds:.2f} s", flush=True)
    path = RESULTS / "examples" / f"{checker.id}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "checker": checker.id,
                "revision": checker.revision(),
                "examples": examples.name.rsplit("-", 1)[-1][:12],
                "machine": f"{platform.system()} {platform.machine()}, {os.cpu_count()} CPUs",
                "date": time.strftime("%Y-%m-%d"),
                "workers": workers,
                "timeout": timeout,
                "max_runtime": max_runtime,
                "expected": {m.path.removeprefix("specifications/").removesuffix(".cfg"): [m.expected, m.states] for m in chosen},
                "runs": [asdict(r) for r in runs[checker.id]],
                "tlc": [asdict(r) for r in runs["tlc"]],
            },
            indent=1,
        )
        + "\n"
    )
    return path
