"""Build the leaderboard site from the result files."""

from __future__ import annotations

import html
import re
import shutil
from pathlib import Path

import markdown

from . import charts, report, theme
from .outcome import GROUPS, JUDGMENTS, OUTCOMES
from .registry import ROOT, Checker

FINDINGS_URL = "https://github.com/tlaplus/model-checker-hardening/blob/main/"
GROUP_NAMES = {
    "g-agree": "agree",
    "g-unsupported": "unsupported",
    "g-failed": "crash, timeout or unconfirmed",
    "g-disputed": "disputed",
}
JUDGMENT_NAMES = {f"j-{i}": j for i, j in enumerate(JUDGMENTS)}
TABS = [
    ("", "Leaderboard"),
    ("conformance", "Conformance"),
    ("real-specs", "Real specs"),
    ("performance", "Performance"),
    ("findings", "Findings"),
    ("methodology", "Methodology"),
]
e = html.escape
NUM = ' class="num"'


def pct(x: float) -> str:
    return f"{100 * x:.1f}%"


def td(text: object, sort: object = None, cls: str = "num") -> str:
    v = "" if sort is None else f' data-v="{sort}"'
    return f'<td class="{cls}"{v}>{text}</td>'


def table(head: list[str], rows: list[str], *, text: int = 1) -> str:
    """A sortable table whose first `text` columns hold text and the others numbers."""
    ths = "".join(f'<th{NUM if i >= text else ""} data-sort="{i}">{h}</th>' for i, h in enumerate(head))
    body = "".join(f"<tr>{r}</tr>" for r in rows)
    return f'<div class="table-wrap"><table><thead><tr>{ths}</tr></thead><tbody>{body}</tbody></table></div>'


def name_cell(c: Checker) -> str:
    return f'<td><a href="{{ROOT}}checkers/{c.id}/index.html">{e(c.name)}</a></td>'


def times(x: float | None) -> str:
    return "—" if x is None else f"{x:.2f}×"


def model_name(path: str) -> str:
    spec = e(path.rsplit("/", 1)[0])
    return f'<a href="https://github.com/tlaplus/Examples/tree/master/specifications/{spec}">{e(path).replace("/", "/<wbr>")}</a>'


def parts(g: dict[str, int]) -> dict[str, int]:
    return {f"g-{k}": n for k, n in g.items()}


def judgment_parts(judgments: dict[str, int]) -> dict[str, int]:
    return {f"j-{i}": judgments[j] for i, j in enumerate(JUDGMENTS)}


# ---------------------------------------------------------------------------
# Pages


def leaderboard(checkers: dict[str, Checker], data: dict) -> str:
    conf, ex = data["conformance"], data["examples"]
    tlc = report.tlc_conformance(conf)
    ranked, pending = [], []
    for c in checkers.values():
        f = report.findings(data["findings"], c.findings)
        if not (c.id in conf or c.id in ex or c.run):
            pending.append(
                name_cell(c)
                + td(e(c.language), None, "")
                + f'<td><a href="{e(c.repo)}">{e(c.repo.removeprefix("https://github.com/"))}</a></td>'
                + td(f["open"], f["open"])
            )
            continue
        if c.id == "tlc" and tlc:
            cells = td("—", "") + td(f"{tlc['per_1k']:.2f}", tlc["per_1k"]) + td("—", "") + td("—", "")
            key = (tlc["per_1k"], 0.0)
        elif c.id in conf:
            s = report.conformance(conf[c.id])
            defects, unresolved = s["per_1k"]["checker defect"], s["per_1k"]["unresolved"]
            cells = (
                td(pct(s["share"]["agree"]), s["share"]["agree"])
                + td(f"{defects:.2f}", defects)
                + td(f"{unresolved:.2f}", unresolved)
                + td(pct(s["share"]["unsupported"]), s["share"]["unsupported"])
            )
            key = (defects, unresolved)
        else:
            cells = td("—", "") * 4
            key = (float("inf"), float("inf"))
        if c.id in ex:
            s = report.examples(ex[c.id])
            speed = "baseline" if c.id == "tlc" else times(s["speedup"])
            cells += td(f"{s['groups']['agree']}/{s['total']}", s["groups"]["agree"] / (s["total"] or 1))
            cells += td(speed, s["speedup"] or "")
        else:
            cells += td("—", "") * 2
        cells += td(f["open"], f["open"])
        ranked.append((key, c.name.lower(), name_cell(c) + cells))
    rows = [r for *_, r in sorted(ranked)]
    head = [
        "Checker",
        "Agrees",
        "Defects / 1k",
        "Unresolved / 1k",
        "Unsupported",
        "Recorded results",
        "Speed vs TLC",
        "Open findings",
    ]
    charts_html = ""
    if conf:
        charts_html = charts.figure(
            "Conformance: how each checker's verdicts compare with TLC's",
            charts.segmented(
                [(checkers[id].name, parts(report.conformance(c)["groups"])) for id, c in conf.items()],
                GROUP_NAMES,
                "Share of generated modules per outcome",
            ),
            "Share of FuzzTLA's generated modules; the number is the share that agree. A dispute is not a defect "
            "until it is settled.",
            charts.legend(GROUP_NAMES),
        ) + charts.figure(
            "Disputes, by how they were settled",
            charts.counts(
                [(checkers[id].name, judgment_parts(c["judgments"])) for id, c in conf.items()], JUDGMENT_NAMES, "Disputes"
            ),
            "Modules on which the checker and TLC disagree, settled by a FuzzTLA finding or conformance document.",
            charts.legend(JUDGMENT_NAMES),
        )
    body = (
        f'<p class="lead">{e(theme.TAGLINE)}</p>'
        "<p>No checker is the oracle, TLC included. Where two checkers disagree, the module is a <b>dispute</b>. "
        "It counts against a checker only when it is settled against TLA⁺'s semantics, by a "
        '<a href="{ROOT}findings/index.html">finding</a> that FuzzTLA filed against that checker. '
        "<b>Defects / 1k</b> counts those per 1,000 generated modules; TLC's row counts the disputes settled "
        "against TLC. <b>Unresolved</b> disputes are not settled yet. <b>Recorded results</b> counts the "
        "tlaplus/Examples models whose recorded result a checker reaches.</p>"
        + charts_html
        + table(head, rows)
        + f'<p class="muted">{stamps(data)} Rows are ordered by defects, then unresolved disputes; click a column '
        'to sort by it. <a href="{ROOT}methodology/index.html">How it is measured</a>.</p>'
    )
    if pending:
        body += (
            '<h2 id="not-measured">Not measured yet</h2><p>These checkers have no build recipe in FuzzTLA yet. '
            'Adding one is how a checker joins (see <a href="{ROOT}methodology/index.html#joining">Methodology</a>).</p>'
            + table(["Checker", "Language", "Repository", "Open findings"], pending, text=3)
        )
    return body


def stamps(data: dict) -> str:
    dates = sorted({d["date"] for track in ("conformance", "examples") for d in data[track].values()})
    if not dates:
        return "No results yet."
    span = dates[0] if len(dates) == 1 else f"{dates[0]} to {dates[-1]}"
    return f"Measured {span}; findings at FuzzTLA <code>{e(data['findings']['fuzztla'])}</code>."


def outcome_definitions() -> str:
    return (
        '<h2 id="outcomes">Outcomes</h2><ul>'
        "<li><b>Agree</b>: the same verdict; for two passes, the same number of distinct states.</li>"
        "<li><b>Unsupported</b>: the checker cannot parse the spec (exit status 150 or 151).</li>"
        "<li><b>Crash</b> and <b>timeout</b>: the checker died or ran out of time.</li>"
        "<li><b>Unconfirmed</b>: a checker that exits 1 for every failure did so where the other side finds a violation.</li>"
        "<li><b>Violation disputed</b>: one side finds a violation and the other passes.</li>"
        "<li><b>Error disputed</b>: one side reports an error, such as an evaluation error, and the other does not.</li>"
        "<li><b>State count</b>: both pass, with different numbers of distinct states.</li></ul>"
        "<p>A dispute does not say which side is wrong; that takes a judgment against TLA⁺'s semantics.</p>"
    )


def conformance_page(checkers: dict[str, Checker], data: dict) -> str:
    conf = data["conformance"]
    setup = next(iter(conf.values()), None)
    if not setup:
        return "<p>No campaign has run yet.</p>"
    rows, judged = [], []
    for id, c in conf.items():
        s = report.conformance(c)
        rows.append(
            name_cell(checkers[id])
            + td(f"{s['total']:,}", s["total"])
            + "".join(td(s["counts"][o], s["counts"][o]) for o in OUTCOMES)
        )
        disputes = sum(s["judgments"].values())
        judged.append(
            name_cell(checkers[id])
            + td(disputes, disputes)
            + "".join(td(s["judgments"][j], s["judgments"][j]) for j in JUDGMENTS)
        )
    return (
        '<p class="lead">FuzzTLA generates random TLA⁺ modules, and TLC and the checker each check every one.</p>'
        f"<p>Each campaign has {setup['entries']:,} modules, seed <code>{setup['seed']}</code>, FuzzTLA "
        f"<code>{e(setup['fuzztla'])}</code> and TLC <code>{e(setup['tlc'])}</code>; each check is killed after "
        f"{setup['timeout']} s. Modules on which TLC crashes or times out are left out: there is nothing to compare.</p>"
        + charts.figure(
            "Outcomes per checker",
            charts.segmented(
                [(checkers[id].name, parts(report.conformance(c)["groups"])) for id, c in conf.items()], GROUP_NAMES, "Outcomes"
            ),
            "Share of the modules compared; the number is the share that agree.",
            charts.legend(GROUP_NAMES),
        )
        + table(["Checker", "Compared", *(o.capitalize() for o in OUTCOMES)], rows)
        + '<h2 id="disputes">How disputes were settled</h2>'
        "<p>FuzzTLA's triager names, for each dispute, the document that explains it:</p><ul>"
        "<li><b>Checker defect</b>: a finding filed against the checker.</li>"
        "<li><b>TLC defect</b>: a finding filed against TLC; the checker is right.</li>"
        "<li><b>Documented difference</b>: a conformance document, where TLA⁺ leaves the result open or the tools "
        "knowingly differ.</li>"
        "<li><b>Unresolved</b>: no document yet. Someone has to judge it against TLA⁺'s semantics.</li></ul>"
        + charts.figure(
            "Disputes, by how they were settled",
            charts.counts(
                [(checkers[id].name, judgment_parts(c["judgments"])) for id, c in conf.items()], JUDGMENT_NAMES, "Disputes"
            ),
            key=charts.legend(JUDGMENT_NAMES),
        )
        + table(["Checker", "Disputes", *(j.capitalize() for j in JUDGMENTS)], judged)
        + outcome_definitions()
    )


def examples_matrix(checkers: dict[str, Checker], data: dict, cell) -> str:
    ids = list(data["examples"])
    by_model: dict[str, dict[str, dict]] = {}
    expected: dict[str, list] = {}
    for id in ids:
        expected.update(data["examples"][id]["expected"])
        for r in data["examples"][id]["runs"]:
            by_model.setdefault(r["model"], {})[id] = r
    rows = []
    for model, results in sorted(by_model.items()):
        want, states = expected.get(model, ["", None])
        rows.append(
            td(model_name(model), None, "wrap")
            + td(want, None, "")
            + td(f"{states:,}" if states else "—", states or "")
            + "".join(cell(results[id]) if id in results else td("—", "") for id in ids)
        )
    return table(["Model", "Recorded", "States", *(e(checkers[id].name) for id in ids)], rows, text=2)


def real_specs_page(checkers: dict[str, Checker], data: dict) -> str:
    ex = data["examples"]
    first = next(iter(ex.values()), None)
    if not first:
        return "<p>No run yet.</p>"
    rows = []
    for id, d in ex.items():
        s = report.examples(d)
        rows.append(
            name_cell(checkers[id]) + td(s["total"], s["total"]) + "".join(td(s["counts"][o], s["counts"][o]) for o in OUTCOMES)
        )

    def cell(r: dict) -> str:
        text = f'<span class="bad">{e(r["outcome"])}</span>' if r["outcome"] in GROUPS["disputed"] else e(r["outcome"])
        return td(text)

    return (
        '<p class="lead">The specs people write: the models of tlaplus/Examples, each compared with the result '
        "its manifest records.</p>"
        "<p>The recorded result is what the spec's authors and Examples' CI expect: the verdict, and the number "
        "of distinct states when the manifest has it. TLC computed it, so TLC is measured against it like every "
        "other checker, and a difference is a dispute, not a verdict on either side.</p>"
        f"<p>tlaplus/Examples at <code>{e(first['examples'])}</code>: every exhaustive-search model recorded to finish "
        f"in {e(first['max_runtime'])} or less. Each run has one worker and {first['timeout']:.0f} s.</p>"
        + charts.figure(
            "Outcomes per checker",
            charts.segmented(
                [(checkers[id].name, parts(report.examples(d)["groups"])) for id, d in ex.items()], GROUP_NAMES, "Outcomes"
            ),
            "Share of the models; the number is the share that match the recorded result.",
            charts.legend(GROUP_NAMES),
        )
        + table(["Checker", "Models", *(o.capitalize() for o in OUTCOMES)], rows)
        + '<h2 id="models">Every model</h2>'
        + examples_matrix(checkers, data, cell)
        + outcome_definitions()
    )


def performance_page(checkers: dict[str, Checker], data: dict) -> str:
    if not data["examples"]:
        return "<p>No run yet.</p>"
    rows, speed, speed_long, memory, scatters = [], [], [], [], []
    for id, d in data["examples"].items():
        if id == "tlc":
            continue
        s, name = report.examples(d), checkers[id].name
        rows.append(
            name_cell(checkers[id])
            + td(s["groups"]["agree"], s["groups"]["agree"])
            + td(s["both"], s["both"])
            + td(times(s["speedup"]), s["speedup"] or "")
            + td(f'{times(s["speedup_long"])} <span class="muted">on {s["long"]}</span>', s["speedup_long"] or "")
            + td(times(s["memory"]), s["memory"] or "")
            + td(f"{s['par2']:.1f}", s["par2"])
        )
        speed.append((name, s["speedup"], f"{s['both']} models"))
        speed_long.append((name, s["speedup_long"], f"{s['long']} models"))
        memory.append((name, s["memory"], f"{s['both']} models"))
        tlc = {r["model"]: r for r in d["tlc"]}
        points = [
            (tlc[r["model"]]["seconds"], r["seconds"], r["model"])
            for r in d["runs"]
            if r["outcome"] == "agree"
            and tlc[r["model"]]["outcome"] == "agree"
            and min(r["seconds"], tlc[r["model"]]["seconds"]) > 0
        ]
        scatters.append(charts.scatter(points, name))

    def cell(r: dict) -> str:
        if r["outcome"] != "agree":
            return td(f'<span class="muted">{e(r["outcome"])}</span>', "")
        return td(f'{r["seconds"]:.2f} s <span class="muted">{r["rss_mb"]:.0f} MB</span>', r["seconds"])

    machines = sorted({d["machine"] for d in data["examples"].values()})
    return (
        '<p class="lead">Time and memory on tlaplus/Examples against TLC, run one after the other on the same '
        "runner, on the models where both reach the recorded result.</p>"
        "<p>TLC is the baseline because it is the implementation people compare with, not because it is right. "
        f"Measured on {e(', '.join(machines))}. Times on shared runners vary by a few percent between runs.</p>"
        + charts.figure(
            "Speed vs TLC, all compared models",
            charts.ratios(speed, "Speed vs TLC", "right"),
            "Geometric mean of TLC's time over the checker's; right of 1× is faster than TLC.",
        )
        + charts.figure(
            "Speed vs TLC, models that take TLC 1 s or more",
            charts.ratios(speed_long, "Speed vs TLC on longer models", "right"),
            "On smaller models the time mostly measures startup, and TLC's includes starting the JVM.",
        )
        + charts.figure(
            "Peak memory vs TLC",
            charts.ratios(memory, "Memory vs TLC", "left"),
            "Geometric mean of the checker's peak resident memory over TLC's; left of 1× uses less. TLC's includes the JVM's.",
        )
        + '<h2 id="per-model">Time per model</h2><p>Each dot is a model both solve, on log scales; below the diagonal '
        "the checker is faster. Hover or focus a dot for its model.</p>"
        + f'<div class="multiples">{"".join(scatters)}</div>'
        + '<h2 id="summary">Summary</h2><ul>'
        "<li><b>Solved</b>: models that reach the recorded result in time. <b>Compared</b>: those TLC solves too.</li>"
        "<li><b>PAR-2</b>: the mean time per model, a model not solved counted as twice the timeout, as in the SAT "
        "competitions. Lower is better.</li></ul>"
        + table(["Checker", "Solved", "Compared", "Speed vs TLC", "TLC ≥ 1 s", "Memory vs TLC", "PAR-2 (s)"], rows)
        + '<h2 id="models">Every model</h2><p>Wall-clock time and peak memory of each run that reaches the recorded result.</p>'
        + examples_matrix(checkers, data, cell)
    )


def findings_page(checkers: dict[str, Checker], data: dict) -> str:
    rows, lists, bars = [], [], []
    for c in checkers.values():
        if not c.findings:
            continue
        f = report.findings(data["findings"], c.findings)
        rows.append(name_cell(c) + td(f["open"], f["open"]) + td(f["closed"], f["closed"]))
        bars.append((c.name, {"s-4": f["open"], "s-1": f["closed"]}))
        lists.append(f'<h2 id="{c.id}">{e(c.name)}</h2>' + findings_list(f["list"]))
    names = {"s-4": "open", "s-1": "closed"}
    return (
        '<p class="lead">Defects FuzzTLA found and filed, each confirmed against TLA⁺\'s semantics. Neither TLC nor '
        "Apalache is an oracle: they have findings too.</p><p>A closed finding is fixed or answered; each file has its "
        "history. A checker FuzzTLA has no label for has none filed yet.</p>"
        + charts.figure("Findings per checker", charts.counts(bars, names, "Findings"), key=charts.legend(names))
        + table(["Checker", "Open", "Closed"], rows)
        + "".join(lists)
    )


def findings_list(found: list[dict]) -> str:
    if not found:
        return '<p class="muted">None filed.</p>'
    items = "".join(
        f'<li><a href="{FINDINGS_URL}{e(f["path"])}"><code>{e(f["id"])}</code></a> '
        f'<span class="muted">{e(f["state"])}</span> {render_title(f["title"])}</li>'
        for f in found
    )
    return f"<ul>{items}</ul>"


def render_title(title: str) -> str:
    return re.sub(r"`([^`]+)`", r"<code>\1</code>", e(title))


def sample(c: Checker, s: dict) -> str:
    def side(name: str, verdict: str, states: int | None) -> str:
        return f"{e(name)} {e(verdict)}" + (f" ({states:,} states)" if states else "")

    document = f": {e(s['document'])}" if s.get("document") else ""
    settled = f' <span class="muted">— {e(s["judgment"])}{document}</span>' if s["judgment"] else ""
    detail = f": {e(s['detail'])}" if s["detail"] else ""
    return (
        f"<details><summary><code>{e(s['hash'][:8])}</code>: {side('TLC', s['tlc'], s['tlc_states'])}, "
        f"{side(c.name, s['got'], s['states'])}{detail}{settled}</summary>"
        f"<pre><code>{e(s['module'])}</code></pre></details>"
    )


def checker_page(c: Checker, data: dict) -> str:
    out = [f'<p class="lead"><a href="{e(c.repo)}">{e(c.repo.removeprefix("https://"))}</a>, in {e(c.language)}.</p>']
    conf, ex = data["conformance"].get(c.id), data["examples"].get(c.id)
    tlc = report.tlc_conformance(data["conformance"])
    if c.id == "tlc" and tlc:
        out.append(
            f'<h2 id="conformance">Conformance</h2><p>TLC is one side of every campaign. Of the {tlc["total"]:,} modules '
            f"compared, {tlc['defects']} disputes were settled against TLC: {tlc['per_1k']:.2f} per 1,000.</p>"
        )
    if conf:
        s = report.conformance(conf)
        j = s["judgments"]
        out.append(
            f'<h2 id="conformance">Conformance</h2><p>Revision <code>{e(conf["revision"])}</code>, {s["total"]:,} modules '
            f"compared with TLC on {e(conf['date'])}: {pct(s['share']['agree'])} agree. Of the disputes, "
            f"{j['checker defect']} were settled against {e(c.name)}, {j['TLC defect']} against TLC, "
            f"{j['documented difference']} as documented differences, and {j['unresolved']} are unresolved.</p>"
            + charts.legend(GROUP_NAMES)
            + charts.segmented([(c.name, parts(s["groups"]))], GROUP_NAMES, "Outcomes")
            + table(["Outcome", "Modules"], [td(o, None, "") + td(n, n) for o, n in s["counts"].items() if n])
        )
        for outcome, samples in conf["samples"].items():
            out.append(f"<h3>{e(outcome.capitalize())}</h3>" + "".join(sample(c, x) for x in samples))
    if ex:
        s = report.examples(ex)
        differ = [r for r in ex["runs"] if r["outcome"] != "agree"]
        versus = (
            ""
            if c.id == "tlc"
            else f" {times(s['speedup'])} TLC's speed and {times(s['memory'])} its memory on the {s['both']} both solve."
        )
        out.append(
            f'<h2 id="real-specs">Real specs</h2><p>{s["groups"]["agree"]} of {s["total"]} tlaplus/Examples models reach '
            f"the recorded result.{versus}</p>" + charts.segmented([(c.name, parts(s["groups"]))], GROUP_NAMES, "Outcomes")
        )
        if differ:
            out.append(
                table(
                    ["Model", "Outcome", "Exit status", "States"],
                    [
                        td(model_name(r["model"]), None, "wrap")
                        + td(e(r["outcome"]), None, "")
                        + td("—" if r["status"] is None else r["status"], r["status"] or "")
                        + td(f"{r['states']:,}" if r["states"] else "—", r["states"] or "")
                        for r in differ
                    ],
                    text=2,
                )
            )
    if not (conf or ex or (c.id == "tlc" and tlc)):
        out.append("<p>Not measured yet.</p>")
    if c.findings:
        out.append('<h2 id="findings">Findings</h2>' + findings_list(report.findings(data["findings"], c.findings)["list"]))
    return "".join(out)


def methodology() -> str:
    text = (ROOT / "docs" / "methodology.md").read_text().split("\n", 1)[1]  # the page's title is its h1
    return markdown.markdown(text, extensions=["tables", "fenced_code", "toc"])


def page(slug: str, title: str, section: str, description: str, body: str) -> dict:
    return {"slug": slug, "title": title, "section": section, "description": description, "body": body}


def build(results: Path, out: Path, checkers: dict[str, Checker]) -> None:
    data = report.load(results)
    pages = [
        page("", "Leaderboard", "Leaderboard", theme.TAGLINE, leaderboard(checkers, data)),
        page(
            "conformance",
            "Conformance",
            "Tracks",
            "TLC and each checker on the same generated TLA⁺ modules.",
            conformance_page(checkers, data),
        ),
        page(
            "real-specs",
            "Real specs",
            "Tracks",
            "Each checker on the models of tlaplus/Examples.",
            real_specs_page(checkers, data),
        ),
        page(
            "performance",
            "Performance",
            "Tracks",
            "Time and memory against TLC where both reach the recorded result.",
            performance_page(checkers, data),
        ),
        page("findings", "Findings", "Tracks", "Confirmed defects FuzzTLA filed, per checker.", findings_page(checkers, data)),
        *(
            page(f"checkers/{c.id}", c.name, "Checkers", f"{c.name} on the TLA⁺ leaderboard.", checker_page(c, data))
            for c in checkers.values()
        ),
        page("methodology", "Methodology", "About", "How the leaderboard measures correctness and performance.", methodology()),
    ]
    if out.exists():
        shutil.rmtree(out)
    (out / "assets").mkdir(parents=True)
    (out / "assets" / "site.css").write_text(theme.CSS.strip() + "\n")
    (out / "assets" / "site.js").write_text(theme.JS.strip() + "\n")
    (out / "assets" / "logo.svg").write_text(theme.LOGO_FILE + "\n")
    for i, p in enumerate(pages):
        dest = out / theme.page_href(p["slug"])
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(theme.render(pages, i, TABS))
    if results.exists():
        shutil.copytree(results, out / "results")  # the raw results, for anyone to check
    (out / "CNAME").write_text(theme.DOMAIN + "\n")
    (out / ".nojekyll").write_text("")
    verify_links(out)
    print(f"Built {len(pages)} pages into {out}")


def verify_links(out: Path) -> None:
    broken = []
    for p in sorted(out.rglob("*.html")):
        for href in re.findall(r'href="([^"#]+)', p.read_text()):
            if not href.startswith(("http://", "https://")) and not (p.parent / href).exists():
                broken.append(f"{p.relative_to(out)} -> {href}")
    if broken:
        raise SystemExit("Broken links:\n  " + "\n  ".join(broken))
