"""The numbers the site shows, derived from the result files."""

from __future__ import annotations

import json
import math
from pathlib import Path

from .outcome import GROUP_OF, GROUPS, tally


def load(results: Path) -> dict:
    """Every result file, keyed by track and checker."""
    tracks = {
        track: {p.stem: json.loads(p.read_text()) for p in sorted((results / track).glob("*.json"))}
        for track in ("conformance", "examples")
    }
    # Every examples job runs TLC beside its checker; the first job's run is TLC's row.
    if first := next(iter(tracks["examples"].values()), None):
        tracks["examples"]["tlc"] = {**first, "checker": "tlc", "revision": "", "runs": first["tlc"]}
    findings = results / "findings.json"
    tracks["findings"] = json.loads(findings.read_text()) if findings.exists() else {"fuzztla": "", "findings": []}
    return tracks


def groups(counts: dict[str, int]) -> dict[str, int]:
    out = dict.fromkeys(GROUPS, 0)
    for outcome, n in counts.items():
        out[GROUP_OF[outcome]] += n
    return out


def geomean(values: list[float]) -> float | None:
    return math.exp(sum(map(math.log, values)) / len(values)) if values else None


def conformance(data: dict) -> dict:
    """Shares of each outcome group, and the disputes per 1,000 modules by how they were settled."""
    counts, judgments = data["counts"], data["judgments"]
    total = sum(counts.values())
    g = groups(counts)
    return {
        "total": total,
        "counts": counts,
        "groups": g,
        "judgments": judgments,
        "share": {k: v / total if total else 0 for k, v in g.items()},
        "per_1k": {k: 1000 * v / total if total else 0 for k, v in judgments.items()},
    }


def tlc_conformance(campaigns: dict[str, dict]) -> dict | None:
    """TLC's side of every campaign: the disputes settled against TLC, per 1,000 modules."""
    total = sum(sum(c["counts"].values()) for c in campaigns.values())
    if not total:
        return None
    defects = sum(c["judgments"]["TLC defect"] for c in campaigns.values())
    return {"total": total, "defects": defects, "per_1k": 1000 * defects / total}


def examples(data: dict) -> dict:
    """Outcomes, and time and memory against TLC's on the models both match the recorded result."""
    tlc = {r["model"]: r for r in data["tlc"]}
    runs = data["runs"]
    counts = tally([r["outcome"] for r in runs])
    both = [(r, tlc[r["model"]]) for r in runs if r["outcome"] == "agree" and tlc[r["model"]]["outcome"] == "agree"]
    par2 = sum(r["seconds"] if r["outcome"] == "agree" else 2 * data["timeout"] for r in runs) / len(runs) if runs else 0
    return {
        "total": len(runs),
        "counts": counts,
        "groups": groups(counts),
        "both": len(both),
        "speedup": geomean([t["seconds"] / r["seconds"] for r, t in both if r["seconds"] > 0]),
        # Where TLC takes a second or more, its JVM's startup weighs less.
        "long": sum(t["seconds"] >= 1 for _, t in both),
        "speedup_long": geomean([t["seconds"] / r["seconds"] for r, t in both if r["seconds"] > 0 and t["seconds"] >= 1]),
        "memory": geomean([r["rss_mb"] / t["rss_mb"] for r, t in both if r["rss_mb"] > 0 and t["rss_mb"] > 0]),
        "par2": par2,
    }


def findings(data: dict, labels: tuple[str, ...]) -> dict:
    mine = [f for f in data["findings"] if set(f["labels"]) & set(labels)]
    return {"open": sum(f["state"] == "open" for f in mine), "closed": sum(f["state"] == "closed" for f in mine), "list": mine}
