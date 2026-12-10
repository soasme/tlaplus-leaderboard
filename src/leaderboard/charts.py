"""Charts as inline SVG, drawn from the data when the site is built.

Colors are CSS classes, so a chart follows the page's light or dark theme.
Every mark has a `data-tip`, which site.js shows on hover and keyboard focus;
every chart sits beside a table with the same numbers.
"""

from __future__ import annotations

import html
import math

e = html.escape
WIDTH = 640
LABEL = 112  # the left column of names
ROW = 30


def legend(names: dict[str, str]) -> str:
    """A legend of `class: name`, in the order the parts are drawn."""
    return '<div class="legend">' + "".join(f'<span><i class="{c}"></i>{e(n)}</span>' for c, n in names.items()) + "</div>"


def figure(title: str, svg: str, caption: str = "", key: str = "") -> str:
    cap = f'<figcaption class="muted">{caption}</figcaption>' if caption else ""
    return f'<figure class="chart"><div class="chart-title">{e(title)}</div>{key}{svg}{cap}</figure>'


def _svg(height: int, body: str, label: str) -> str:
    return (
        f'<svg viewBox="0 0 {WIDTH} {height}" width="100%" role="img" aria-label="{e(label)}" '
        f'preserveAspectRatio="xMinYMin meet">{body}</svg>'
    )


def _name(y: float, text: str) -> str:
    return f'<text class="t-label" x="0" y="{y:.1f}" dominant-baseline="middle">{e(text)}</text>'


def segmented(rows: list[tuple[str, dict[str, int]]], names: dict[str, str], label: str) -> str:
    """One 100% bar per row, split into its parts; the first part's share is printed at the end.

    `names` maps each part's CSS class to its name, in drawing order.
    """
    span = WIDTH - LABEL - 64
    body = []
    for i, (row, parts) in enumerate(rows):
        y = 8 + i * ROW
        total = sum(parts.values())
        body.append(_name(y + 6, row))
        x = float(LABEL)
        for cls, n in parts.items():
            if not n:
                continue
            w = span * n / total
            tip = f"{row}: {names[cls]} {n:,} of {total:,} ({100 * n / total:.1f}%)"
            body.append(
                f'<rect class="{cls} mark" x="{x:.1f}" y="{y}" width="{max(w - 2, 1):.1f}" height="12" rx="3" '
                f'tabindex="0" data-tip="{e(tip)}"/>'
            )
            x += w
        first = next(iter(parts.values()))
        share = f"{100 * first / total:.1f}%" if total else "—"
        body.append(f'<text class="t-value" x="{WIDTH}" y="{y + 6}" text-anchor="end" dominant-baseline="middle">{share}</text>')
    return _svg(len(rows) * ROW + 6, "".join(body), label)


def counts(rows: list[tuple[str, dict[str, int]]], names: dict[str, str], label: str) -> str:
    """One bar per row, its parts stacked by count on a shared scale; the total is printed at the end."""
    top = max((sum(p.values()) for _, p in rows), default=0) or 1
    span = WIDTH - LABEL - 48
    body = []
    for i, (row, parts) in enumerate(rows):
        y = 8 + i * ROW
        body.append(_name(y + 6, row))
        x = float(LABEL)
        for cls, n in parts.items():
            if not n:
                continue
            w = span * n / top
            body.append(
                f'<rect class="{cls} mark" x="{x:.1f}" y="{y}" width="{max(w - 2, 1):.1f}" height="12" rx="3" '
                f'tabindex="0" data-tip="{e(f"{row}: {n} {names[cls]}")}"/>'
            )
            x += w
        body.append(f'<text class="t-value" x="{x + 6:.1f}" y="{y + 6}" dominant-baseline="middle">{sum(parts.values())}</text>')
    return _svg(len(rows) * ROW + 6, "".join(body), label)


def ratios(rows: list[tuple[str, float | None, str]], label: str, better: str) -> str:
    """Ratios to TLC on a log scale around 1×: a bar from 1× to each value.

    `better` is "right" when above 1× is better (speed) and "left" when below is (memory).
    """
    values = [v for _, v, _ in rows if v]
    if not values:
        return ""
    lo = 10 ** math.floor(math.log10(min(values + [1.0])))
    hi = 10 ** math.ceil(math.log10(max(values + [1.0])))
    if lo == hi:
        hi *= 10
    span = WIDTH - LABEL - 70

    def x(v: float) -> float:
        return LABEL + span * (math.log10(v) - math.log10(lo)) / (math.log10(hi) - math.log10(lo))

    top = 24
    body = []
    decade = lo
    while decade <= hi * 1.0001:
        gx = x(decade)
        cls = "axis-one" if abs(decade - 1) < 1e-9 else "grid"
        body.append(f'<line class="{cls}" x1="{gx:.1f}" x2="{gx:.1f}" y1="{top - 6}" y2="{top + len(rows) * ROW - 8}"/>')
        tick = f"{decade:g}×"
        body.append(f'<text class="t-tick" x="{gx:.1f}" y="10" text-anchor="middle">{tick}</text>')
        decade *= 10
    for i, (row, v, note) in enumerate(rows):
        y = top + i * ROW
        body.append(_name(y + 6, row))
        if not v:
            body.append(f'<text class="t-value" x="{x(1) + 6:.1f}" y="{y + 6}" dominant-baseline="middle">—</text>')
            continue
        x0, x1 = sorted((x(1), x(v)))
        tip = f"{row}: {v:.2f}× TLC{f' ({note})' if note else ''}"
        body.append(
            f'<rect class="s-1 mark" x="{x0:.1f}" y="{y}" width="{max(x1 - x0, 2):.1f}" height="12" rx="3" '
            f'tabindex="0" data-tip="{e(tip)}"/>'
        )
        tx, anchor = (x1 + 6, "start") if v >= 1 else (x0 - 6, "end")
        body.append(
            f'<text class="t-value" x="{tx:.1f}" y="{y + 6}" text-anchor="{anchor}" dominant-baseline="middle">{v:.2f}×</text>'
        )
    side = "right of 1× is faster" if better == "right" else "left of 1× uses less"
    return _svg(top + len(rows) * ROW, "".join(body), f"{label}; {side}")


def scatter(points: list[tuple[float, float, str]], name: str) -> str:
    """Each model's time with TLC (x) and with the checker (y), both on log scales.

    Below the diagonal, the checker is faster.
    """
    size, pad = 300, 40
    if not points:
        return ""
    lo = 10 ** math.floor(math.log10(min(min(p[0], p[1]) for p in points)))
    hi = 10 ** math.ceil(math.log10(max(max(p[0], p[1]) for p in points)))

    def s(v: float) -> float:
        return (math.log10(v) - math.log10(lo)) / (math.log10(hi) - math.log10(lo)) * (size - pad - 8)

    body = []
    decade = lo
    while decade <= hi * 1.0001:
        p = s(decade)
        body.append(f'<line class="grid" x1="{pad + p:.1f}" x2="{pad + p:.1f}" y1="8" y2="{size - pad}"/>')
        body.append(f'<line class="grid" x1="{pad}" x2="{size - 8}" y1="{size - pad - p:.1f}" y2="{size - pad - p:.1f}"/>')
        body.append(f'<text class="t-tick" x="{pad + p:.1f}" y="{size - pad + 14}" text-anchor="middle">{decade:g}</text>')
        body.append(f'<text class="t-tick" x="{pad - 4}" y="{size - pad - p + 3:.1f}" text-anchor="end">{decade:g}</text>')
        decade *= 10
    body.append(f'<line class="axis-one" x1="{pad}" y1="{size - pad}" x2="{size - 8}" y2="8"/>')
    for tlc, own, model in points:
        cx, cy = pad + s(tlc), size - pad - s(own)
        tip = f"{model}: {own:.2f} s, TLC {tlc:.2f} s"
        body.append(
            f'<g class="mark" tabindex="0" data-tip="{e(tip)}"><circle class="hit" cx="{cx:.1f}" cy="{cy:.1f}" r="12"/>'
            f'<circle class="s-1 dot" cx="{cx:.1f}" cy="{cy:.1f}" r="4"/></g>'
        )
    body.append(f'<text class="t-label" x="{(size + pad) / 2}" y="{size - 6}" text-anchor="middle">TLC (s)</text>')
    body.append(
        f'<text class="t-label" transform="translate(10 {(size - pad) / 2}) rotate(-90)" text-anchor="middle">{e(name)} (s)</text>'
    )
    return (
        f'<figure class="chart small"><div class="chart-title">{e(name)}</div>'
        f'<svg viewBox="0 0 {size} {size}" width="100%" role="img" aria-label="{e(name)} against TLC, time per model">'
        f"{''.join(body)}</svg></figure>"
    )
