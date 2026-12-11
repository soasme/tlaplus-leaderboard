"""The numbers the site shows, derived from the result files."""

from __future__ import annotations

import json
from pathlib import Path
from statistics import median

from .outcome import GROUP_OF, GROUPS, OUTCOMES, tally


def load(results: Path) -> dict:
    """Every result file, keyed by track and checker."""
    tracks = {
        track: {p.stem: json.loads(p.read_text()) for p in sorted((results / track).glob("*.json"))}
        for track in ("conformance", "examples")
    }
    findings = results / "findings.json"
    tracks["findings"] = json.loads(findings.read_text()) if findings.exists() else {"fuzztla": "", "findings": []}
    return tracks


def groups(counts: dict[str, int]) -> dict[str, int]:
    out = dict.fromkeys(GROUPS, 0)
    for outcome, n in counts.items():
        out[GROUP_OF[outcome]] += n
    return out


def conformance(data: dict) -> dict:
    """Shares of each outcome group, and the disputes per 1,000 modules by how they were settled."""
    counts = {**dict.fromkeys(OUTCOMES, 0), **data["counts"]}  # results older than an outcome lack it
    judgments = data["judgments"]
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
    """TLC's side of every campaign: the disputes settled against TLC, and those unresolved, per 1,000 modules."""
    total = sum(sum(c["counts"].values()) for c in campaigns.values())
    if not total:
        return None
    defects = sum(c["judgments"]["TLC defect"] for c in campaigns.values())
    unresolved = sum(c["judgments"]["unresolved"] for c in campaigns.values())
    return {"total": total, "defects": defects, "per_1k": 1000 * defects / total, "unresolved_per_1k": 1000 * unresolved / total}


def examples(data: dict) -> dict:
    """Outcomes, and the checker's own time and memory."""
    runs = data["runs"]
    counts = tally([r["outcome"] for r in runs])
    solved = [r for r in runs if r["outcome"] == "agree"]
    return {
        "total": len(runs),
        "counts": counts,
        "groups": groups(counts),
        "solved": len(solved),
        "median_seconds": median([r["seconds"] for r in solved]) if solved else None,
        "rss_mb": median([r["rss_mb"] for r in solved]) if solved else None,
    }


def shared_time(ex: dict[str, dict]) -> tuple[int, dict[str, float]]:
    """The number of models every checker solves, and each checker's time on all of them together."""
    solved = {id: {r["model"]: r["seconds"] for r in d["runs"] if r["outcome"] == "agree"} for id, d in ex.items()}
    models = set.intersection(*map(set, solved.values())) if solved else set()
    return len(models), {id: sum(s[m] for m in models) for id, s in solved.items()}


def findings(data: dict, labels: tuple[str, ...]) -> dict:
    mine = [f for f in data["findings"] if set(f["labels"]) & set(labels)]
    return {"open": sum(f["state"] == "open" for f in mine), "closed": sum(f["state"] == "closed" for f in mine), "list": mine}
