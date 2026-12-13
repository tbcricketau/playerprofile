"""The scouting reports as web pages in the Coaches Hub's look (12-10-2026).

One page per player with a scope switch at the top (all batters / right-handers / left-handers for
a bowler; all bowling / one bowler type for a batter), sections in the order the round-2 mockup
settled (playerprofile/docs/PLAYER_PACK_REDESIGN.md, decision 7), the CricViz pictures drawn into
the page, the planner's coaches' notes and fields fetched when it opens, and the reels from the
coach bundle's clip lists.

The numbers come from the same helpers the A4 reports use (report.py, batting_report.py), so the
two never disagree; only the layout and the pictures are new. Served beside the A4 reports at
coach/<slug>/web/ until Scouting is switched over.

Pictures:
  * wicket pitch maps and beehives are CricViz SVG, inline (a few hundred dots at most)
  * the over/round pitch maps carry every ball, which is thousands of dots, so the dot view is a
    picture file (WebP) and the Density view is a light SVG drawn here
  * the release point and the play-and-miss grid are drawn here in the CricViz flat look

Stdlib only, apart from PIL for the WebP (it comes with python-pptx and is already in the venv).
"""
from __future__ import annotations

import html
import math

E = html.escape
REUSE_PICS = False      # True keeps an over/round picture already on disk (a rebuild of the words only)

# ── pitch-map density ─────────────────────────────────────────────────────────────────────────
# The strip geometry must match cricviz.pitch_map(metrics=False) exactly, so the density sits on
# the same strip the dot map draws. Those numbers are cricviz's own: the strip centred at half the
# width, 96% of the height spanning top_m..bottom_m.
_DENSITY_RAMP = ((0.00, (255, 246, 196, 0.0)), (0.15, (255, 230, 120, 0.55)), (0.40, (246, 170, 60, 0.75)),
                 (0.70, (226, 92, 52, 0.85)), (1.00, (168, 28, 40, 0.92)))


def _ramp(t):
    for (a, ca), (b, cb) in zip(_DENSITY_RAMP, _DENSITY_RAMP[1:]):
        if t <= b:
            k = (t - a) / (b - a) if b > a else 0
            r, g, bl, al = (ca[i] + (cb[i] - ca[i]) * k for i in range(4))
            return f"rgb({r:.0f},{g:.0f},{bl:.0f})", al
    r, g, bl, al = _DENSITY_RAMP[-1][1]
    return f"rgb({r},{g},{bl})", al


def density_svg(rows, *, lhb=False, bands=None, width=600, height=1000, top_m=-1.6, bottom_m=13.5,
                cell_m=0.1, blur=2) -> str:
    """Where the balls pitch as a smoothed heat map on the CricViz strip.

    Binned on a 10 cm grid and blurred with a small box kernel twice (close to a Gaussian), shaded
    on one yellow-to-red ramp from the busiest cell. Off side on the left for a right-hander, as
    the dot map."""
    from cricket_core import cricviz as cv
    bands = bands or cv.PACE_BANDS
    base = cv.pitch_map([], lhb=lhb, width=width, height=height, bands=bands, top_m=top_m,
                        bottom_m=bottom_m, metrics=False)
    span = bottom_m - top_m
    scale = (height * 0.96) / span
    y0 = height * 0.02
    cx = width * 0.5
    half_w = cv.PITCH_HALF_W_M * 1.3
    nx = int(round(2 * half_w / cell_m))
    ny = int(round(span / cell_m))
    grid = [[0.0] * nx for _ in range(ny)]
    sign = 1 if lhb else -1
    n = 0
    for r in rows:
        x, y = cv._mm(r.get("pitch_line")), cv._mm(r.get("pitch_length"))
        if x is None or y is None or abs(x) > half_w:
            continue
        y = max(top_m + 0.05, min(bottom_m - 0.05, y))
        i = min(ny - 1, int((y - top_m) / cell_m))
        j = min(nx - 1, int((sign * x + half_w) / cell_m))
        grid[i][j] += 1
        n += 1
    if n < 5:
        return base

    def box(g, kx, ky):
        h, w = len(g), len(g[0])
        out = [[0.0] * w for _ in range(h)]
        for i in range(h):                                  # along each row
            row, acc = g[i], 0.0
            pre = [0.0]
            for v in row:
                acc += v
                pre.append(acc)
            for j in range(w):
                a, b = max(0, j - kx), min(w, j + kx + 1)
                out[i][j] = (pre[b] - pre[a]) / (2 * kx + 1)
        res = [[0.0] * w for _ in range(h)]
        for j in range(w):                                  # then down each column
            acc, pre = 0.0, [0.0]
            for i in range(h):
                acc += out[i][j]
                pre.append(acc)
            for i in range(h):
                a, b = max(0, i - ky), min(h, i + ky + 1)
                res[i][j] = (pre[b] - pre[a]) / (2 * ky + 1)
        return res

    # length is coarser than line in the data (a ball pitches over a wider spread of lengths), so
    # smooth length twice as far as line
    g = box(box(grid, blur, 2 * blur), blur, 2 * blur)
    mx = max(max(r) for r in g) or 1
    # One pixel per cell, as a PNG inside the SVG: the browser smooths it as it scales it up, so a
    # 34 x 151 image reads as a continuous heat map at a few KB, where a rect per cell was 119 KB.
    import base64, io
    from PIL import Image
    img = Image.new("RGBA", (nx, ny), (0, 0, 0, 0))
    px = img.load()
    for i, row in enumerate(g):
        for j, v in enumerate(row):
            t = v / mx
            if t >= 0.03:
                col, al = _ramp(t)
                r_, g_, b_ = (int(c) for c in col[4:-1].split(","))
                px[j, i] = (r_, g_, b_, int(al * 255))
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    uri = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
    heat = (f"<image href='{uri}' x='{cx - half_w * scale:.1f}' y='{y0:.1f}' width='{2 * half_w * scale:.1f}' "
            f"height='{span * scale:.1f}' preserveAspectRatio='none'/>")
    # the stumps on top again, so the heat never hides them
    stumps = "".join(f"<circle cx='{cx + k * cv.STUMP_HALF_M * scale:.1f}' cy='{y0 + (0 - top_m) * scale:.1f}' "
                     f"r='{max(1.6, scale * 0.045):.1f}' fill='{cv.INK}'/>" for k in (-1, 0, 1))
    return base.replace("</svg>", heat + stumps + "</svg>")


# ── small builders ────────────────────────────────────────────────────────────────────────────
def _n(v, dp=0, suffix=""):
    """A number for a table cell, a dash for nothing."""
    if v is None:
        return "–"
    try:
        return f"{v:,.{dp}f}{suffix}"
    except (TypeError, ValueError):
        return E(str(v))


def _cap(s):
    s = str(s or "")
    return s[:1].upper() + s[1:]


def _day(iso):
    """dd-mm-yyyy from an ISO date, as every reader-facing date in the estate."""
    s = str(iso or "")[:10]
    return f"{s[8:10]}-{s[5:7]}-{s[:4]}" if len(s) == 10 and s[4] == "-" else s


def sec(sid, title, sub, inner, extra=""):
    s = f"<span>{E(sub)}</span>" if sub else ""
    return f"<section class='sx' id='{sid}'><header><h2>{E(title)}{s}</h2>{extra}</header>{inner}</section>"


def table(heads, rows, hi=None, cls="", w=None, rc=None):
    """rows are lists of cell HTML (escape before passing); `hi` = row indexes to shade.
    `w`, one filter a row (or None): the row's balls in the page's ball file, which report_web.js
    plays from a play mark in front of the row's label (Tom, atq 10-12-2026). In the label, not a
    column of its own: a last column ran off the narrow tables. Keys are ball fields, a value is
    matched as written and a [low, high] pair as a range. `rc`, a class string a row (or None)."""
    import json as _j
    his = set() if hi is None else (set(hi) if isinstance(hi, (set, list, tuple)) else {hi})
    th = "".join(f"<th>{E(h)}</th>" for h in heads)

    def attrs(i):
        f = w[i] if w and i < len(w) else None
        c = " ".join(x for x in (("hi" if i in his else ""), (rc[i] if rc and i < len(rc) and rc[i] else "")) if x)
        return (f" class='{c}'" if c else "") + (f" data-w='{E(_j.dumps(f, ensure_ascii=False))}'" if f else "")
    trs = "".join(f"<tr{attrs(i)}>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>"
                  for i, r in enumerate(rows))
    return f"<div class='tw'><table class='t {cls}'><thead><tr>{th}</tr></thead><tbody>{trs}</tbody></table></div>"


def figs(items, cls=""):
    return f"<div class='figs {cls}'>" + "".join(
        f"<div class='fg'><div class='v'>{v}</div><div class='k'>{E(k)}</div></div>" for v, k in items if v is not None) + "</div>"


def facts(rows, title="The facts"):
    rows = [(k, v) for k, v in rows if v]
    if not rows:
        return ""
    return (f"<div class='fx'><div class='lbl'>{E(title)}</div><div class='facts'>"
            + "".join(f"<span class='k'>{E(k)}</span><span class='v'>{v}</span>" for k, v in rows) + "</div></div>")


def label(t):
    return f"<div class='lbl'>{E(t)}</div>"


def _blocks(*parts):
    """A Summary's blocks with a light rule between them (Tom, 12-12-2026); empty ones left out."""
    return "".join(f"<div class='blk'>{p}</div>" for p in parts if p)


def switch(items, on=0):
    """A row of toggles that shows one of the `.pane`s inside the nearest [data-switch] box."""
    return "<div class='tg'>" + "".join(
        f"<button type='button' class='{'on' if i == on else ''}' data-pane='{i}'>{E(t)}</button>"
        for i, t in enumerate(items)) + "</div>"


def panes(heads, bodies, title=""):
    """A label with toggles over two or more panes; with one pane, just the label and the pane."""
    if len(bodies) == 1:
        return f"<div>{label(title or heads[0])}{bodies[0]}</div>"
    ps = "".join(f"<div class='pane'{'' if i == 0 else ' hidden'}>{b}</div>" for i, b in enumerate(bodies))
    return f"<div data-switch><div class='bar-row'>{label(title)}{switch(heads)}</div>{ps}</div>"


def band_word(p):
    """The house percentile bands (root CLAUDE.md)."""
    if p is None:
        return ""
    return ("among the highest" if p >= 80 else "above average" if p >= 60 else "around average" if p >= 40
            else "below average" if p >= 20 else "among the lowest")


def pct_rows(fp):
    """The fingerprint as strips: the career mark solid, the last-three-years mark dotted gold."""
    out = []
    for f in fp or []:
        p = f.get("pctl")
        if p is None:
            continue
        p = max(0, min(100, round(p)))
        r = f.get("pctl_recent")
        r = None if r is None else max(0, min(100, round(r)))
        mk = f"<i style='left:{p}%'></i>" + (f"<i class='r' style='left:{r}%'></i>" if r is not None else "")
        trend = f" · last 3 years P{r}" if r is not None else ""
        out.append(f"<div class='pr'><div class='n'>{E(f.get('label') or '')}</div><div class='bar'>{mk}</div>"
                   f"<div class='w'><b class='v'>P{p}</b> {E(band_word(p))} · {E(str(f.get('disp') or ''))}{E(trend)}</div></div>")
    return "<div class='pcts'>" + "".join(out) + "</div>" if out else ""


def _inline_svg(svg, cls=""):
    """A CricViz SVG made to scale with its box."""
    return f"<div class='{cls}'>" + svg.replace("<svg ", "<svg preserveAspectRatio='xMidYMid meet' ", 1) + "</div>"


class Defs:
    """Drawings defined once per page and shown wherever they are needed.

    Each scope pane repeats the sections, and most drawings are the same in two or three of them
    (the release point is all batters in every pane; a hand's wicket balls show in the All pane and
    in that hand's pane). Inline, that tripled the page to 661 KB. Each drawing becomes a <symbol>
    in one hidden <svg> at the end of the page, and every place that shows it is a <use>."""

    def __init__(self):
        self.items = {}

    def use(self, key, svg, cls=""):
        import re
        vb = re.search(r"viewBox=['\"]([^'\"]+)['\"]", svg).group(1)
        st = re.search(r"<svg[^>]*\sstyle=['\"]([^'\"]*)['\"]", svg)
        lab = re.search(r"<svg[^>]*\saria-label=['\"]([^'\"]*)['\"]", svg)
        if key not in self.items:
            inner = svg[svg.index(">") + 1: svg.rindex("</svg>")]
            self.items[key] = f"<symbol id='{key}' viewBox='{vb}'>{inner}</symbol>"
        style = f" style=\"{st.group(1)}\"" if st else ""
        al = f" aria-label=\"{lab.group(1)}\"" if lab else ""
        return (f"<div class='{cls}'><svg viewBox='{vb}' preserveAspectRatio='xMidYMid meet' role='img'{style}{al}>"
                f"<use href='#{key}'/></svg></div>")

    def html(self):
        # not display:none: Chrome drops gradients defined inside an undisplayed <svg>
        return ("<svg aria-hidden='true' focusable='false' style='position:absolute;width:0;height:0;overflow:hidden'>"
                + "".join(self.items.values()) + "</svg>")


# ── bowler pictures ───────────────────────────────────────────────────────────────────────────
def wicket_pics(P, lhb, defs, key):
    """Where the wicket balls pitched and passed the stumps (CricViz). Returns (html, n)."""
    from cricket_core import cricviz as cv
    wk = [dict(r, striker_dismissed="1") for r in P["df"] if r.get("is_legal") and r.get("is_wicket")]
    if len(wk) < 5:
        return "<p class='note'>Too few wickets to draw.</p>", len(wk)
    bands = {"bands": cv.SPIN_BANDS} if P.get("is_spin") else {}
    pm = cv.pitch_map(wk, lhb=lhb, metrics=False, **bands)
    bh = cv.beehive(wk, lhb=lhb)
    return f"<div class='pics2'>{defs.use(key + '-pm', pm, 'pm')}{defs.use(key + '-bh', bh, 'bh')}</div>", len(wk)


def release_svg(rows, left_arm=False):
    """Release positions seen from behind the bowler, in the CricViz flat look: pale field, the
    stumps and both return creases, the 45 cm and 75 cm guides, a dot per ball (up to 1,400, an
    even sample), over the wicket in green and round in gold, and the average release height.
    Returns (html, n balls drawn)."""
    pts = [(r["release_line_n"] / 1000, r["release_height_n"] / 1000, r["is_round"]) for r in rows
           if r.get("is_legal") and r.get("release_line_n") is not None and r.get("release_height_n") is not None
           and r.get("is_round") is not None and abs(r["release_line_n"]) <= 1500
           and 500 < r["release_height_n"] < 2800]
    if len(pts) < 30:
        return "", 0
    n_all = len(pts)
    if len(pts) > 1400:
        step = len(pts) / 1400
        pts = [pts[int(i * step)] for i in range(1400)]
    over = [a for a, _, r in pts if not r]
    rnd = [a for a, _, r in pts if r]
    over_mean = sum(over) / len(over) if over else -(sum(rnd) / len(rnd))
    # a right-armer's over-the-wicket release is on the viewer's left from behind them
    want_left = not left_arm
    flip = -1 if (over_mean > 0) == want_left else 1
    W, Hh = 560, 340
    X = lambda m: W / 2 + flip * m * 150
    Y = lambda m: Hh - 30 - m * 115
    p = [f"<svg viewBox='0 0 {W} {Hh}' role='img' aria-label='Release points from behind the bowler'>",
         f"<rect width='{W}' height='{Hh}' fill='#b5d197'/>",
         f"<rect x='{W / 2 - 1.5 * 150}' y='{Y(2.7)}' width='{3 * 150}' height='{Y(0) - Y(2.7)}' fill='#f3efc0'/>"]
    for m, lab in ((0.45, "45 cm"), (0.75, "75 cm")):
        for s in (1, -1):
            p.append(f"<line x1='{X(s * m):.0f}' x2='{X(s * m):.0f}' y1='{Y(0)}' y2='{Y(2.7)}' stroke='#ffffff' "
                     f"stroke-dasharray='4 4' stroke-width='1.2'/>")
        p.append(f"<text x='{W / 2 + m * 150 + 4:.0f}' y='{Y(0) + 16}' font-size='11' fill='#3c5a46'>{lab}</text>")
    for s in (1, -1):
        p.append(f"<line x1='{X(s * 1.32):.0f}' x2='{X(s * 1.32):.0f}' y1='{Y(0)}' y2='{Y(2.7)}' stroke='#ffffff' stroke-width='2.5'/>")
    for dx in (-0.11, 0, 0.11):
        p.append(f"<rect x='{X(dx) - 2:.0f}' y='{Y(0.71):.0f}' width='4' height='{Y(0) - Y(0.71):.0f}' fill='#d8c08a' stroke='#b89a5c'/>")
    p.append(f"<line x1='0' x2='{W}' y1='{Y(0)}' y2='{Y(0)}' stroke='#ffffff' stroke-width='2'/>")
    for a, b, r in pts:
        p.append(f"<circle cx='{X(a):.1f}' cy='{Y(b):.1f}' r='3.2' fill='{'#e9b311' if r else '#0d5b3b'}' fill-opacity='.55'/>")
    avg_h = sum(b for _, b, _ in pts) / len(pts)
    p.append(f"<line x1='0' x2='{W}' y1='{Y(avg_h):.0f}' y2='{Y(avg_h):.0f}' stroke='#b5452f' stroke-dasharray='6 4' stroke-width='1.4'/>"
             f"<text x='8' y='{Y(avg_h) - 6:.0f}' font-size='12' font-weight='700' fill='#b5452f'>average release {avg_h:.2f} m</text>")
    if over:
        p.append(f"<text x='{X(over_mean):.0f}' y='22' font-size='14' font-weight='700' fill='#0d3b2a' text-anchor='middle'>OVER</text>")
    if len(rnd) >= 20:
        p.append(f"<text x='{X(sum(rnd) / len(rnd)):.0f}' y='22' font-size='14' font-weight='700' fill='#8a6a00' "
                 f"text-anchor='middle'>ROUND</text>")
    for m in (0.5, 1.0, 1.5, 2.0, 2.5):
        p.append(f"<text x='{W - 6}' y='{Y(m) + 4:.0f}' font-size='11' fill='#3c5a46' text-anchor='end'>{m:.1f} m</text>")
    p.append("</svg>")
    return "".join(p), n_all


_LINE_ORDER = ("wide outside off", "outside off", "channel", "mid and off", "in line", "leg and mid", "outside leg")
_LINE_WORDS = {"wide outside off": "Wide outside off", "channel": "The channel", "in line": "In line",
               "outside leg": "Outside leg", "outside off": "Outside off", "mid and off": "Middle and off",
               "leg and mid": "Leg and middle"}


def beaten_grid(beaten, spin=False):
    """The play-and-miss grid: pitch length in metres down, pitching line across, each cell the
    count and share, shaded on one green ramp, the busiest cell outlined in gold. A spinner's lines
    are the spin groups (outside off, middle and off, leg and middle, outside leg)."""
    col = "pitch_line_group_spin" if spin else "pitch_line_group_pace"
    cells = {}
    for r in beaten:
        L, g = r.get("pitch_length_m"), str(r.get(col) or "").strip()
        if L is None or not g or L < 0 or L >= 13:
            continue
        key = (int(L), g)
        cells[key] = cells.get(key, 0) + 1
    if sum(cells.values()) < 20:
        return "<p class='note'>Too few play-and-misses on tracked balls to draw.</p>"
    order = lambda g: next((i for i, k in enumerate(_LINE_ORDER) if k in g.lower()), 99)
    groups = sorted({g for _, g in cells}, key=order)
    mx = max(cells.values())
    tot = sum(cells.values())
    top = max(cells, key=cells.get)
    word = lambda g: _LINE_WORDS.get(g.lower(), g)
    th = "".join(f"<th>{E(word(g))}</th>" for g in groups)
    rows = []
    for L in range(0, 13):
        tds = []
        for g in groups:
            n = cells.get((L, g), 0)
            t = n / mx
            bg = f"rgba(13,91,59,{0.04 + 0.86 * t:.2f})" if n else "#fff"
            ink = "#fff" if t > 0.55 else "#122219"
            ring = "outline:2px solid #e9b311;outline-offset:-2px;" if (L, g) == top else ""
            tds.append(f"<td style='background:{bg};color:{ink};{ring}text-align:center'>{n if n else ''}"
                       + (f"<small style='display:block;opacity:.8'>{n / tot * 100:.0f}%</small>"
                          if n >= max(4, mx * 0.15) else "") + "</td>")
        rows.append(f"<tr><td>{L}-{L + 1} m</td>{''.join(tds)}</tr>")
    return (f"<div class='tw'><table class='t narrow'><thead><tr><th>Pitch length</th>{th}</tr></thead>"
            f"<tbody>{''.join(rows)}</tbody></table></div>"
            f"<p class='note'>{tot:,} play-and-misses on tracked balls. Busiest cell outlined in gold: "
            f"{top[0]}-{top[0] + 1} m, {E(word(top[1]).lower())} ({cells[top]}).</p>")


def speed_chart(df):
    """Median speed by spell, innings and day as dots on one km/h scale. Returns (html, groups)."""
    import statistics as st
    by = {}
    for r in df:
        v = r.get("ball_speed_n")
        if not r.get("is_legal") or v is None or v < 60:
            continue
        # the spell profile.process_rows put on the row (cricket_core.spells.assign): the column read
        # raw put every ball of an innings it does not number in Spell 1 (12-12-2026)
        sp = r.get("spell_n")
        if sp and sp >= 1:
            by.setdefault(("By spell", "Spell 5+" if sp >= 5 else f"Spell {sp}"), []).append(v)
        ig = r.get("innings_group")
        if ig in ("1st Innings", "2nd Innings"):
            by.setdefault(("By innings", ig.replace("Innings", "innings")), []).append(v)
        d = r.get("match_day_n")
        if d and d >= 1:
            by.setdefault(("By day", f"Day {min(int(d), 5)}"), []).append(v)
    groups = []
    for g in ("By spell", "By innings", "By day"):
        items = sorted(((lab, st.median(vs), len(vs)) for (gg, lab), vs in by.items() if gg == g and len(vs) >= 60),
                       key=lambda t: t[0])
        if items:
            groups.append((g, items))
    if not groups:
        return "", []
    vals = [v for _, it in groups for _, v, _ in it]
    lo, hi = math.floor(min(vals) - 0.5), math.ceil(max(vals) + 0.5)
    if hi - lo < 4:
        hi = lo + 4
    W, rowh, left = 560, 26, 120
    rows = sum(len(it) for _, it in groups) + len(groups)
    Ht = rows * rowh + 28
    xs = lambda v: left + (v - lo) / (hi - lo) * (W - left - 30)
    p = [f"<svg viewBox='0 0 {W} {Ht}' role='img' aria-label='Median speed by spell, innings and day'>"]
    for v in range(lo, hi + 1):
        p.append(f"<line x1='{xs(v):.0f}' x2='{xs(v):.0f}' y1='8' y2='{Ht - 20}' stroke='rgba(13,59,42,.12)'/>"
                 f"<text x='{xs(v):.0f}' y='{Ht - 6}' font-size='11' text-anchor='middle' fill='#5a6b61'>{v}</text>")
    y = 18
    for name, items in groups:
        p.append(f"<text x='0' y='{y + 4}' font-size='11' font-weight='700' fill='#5a6b61' letter-spacing='.06em'>"
                 f"{E(name.upper())}</text>")
        y += rowh
        for lab, v, _n_ in items:
            p.append(f"<text x='12' y='{y + 4}' font-size='12.5' fill='#122219'>{E(lab)}</text>"
                     f"<line x1='{left}' x2='{xs(v):.0f}' y1='{y}' y2='{y}' stroke='#cfdcd3' stroke-width='2'/>"
                     f"<circle cx='{xs(v):.0f}' cy='{y}' r='6' fill='#0d5b3b'/>"
                     f"<text x='{xs(v) + 10:.0f}' y='{y + 4}' font-size='12' font-weight='700' fill='#122219'>{v:.1f}</text>")
            y += rowh
    p.append("</svg>")
    return "<div class='chart'>" + "".join(p) + "</div>", groups


def angle_map_png(rows, path, lhb, spin):
    """The dot view of an over/round pitch map: every ball, so a picture file rather than SVG.
    Rendered by CricViz to PNG and kept as WebP (a fifth of the size). Skips the work when the
    file is already there and newer than the rows' build (pass a fresh path to force it)."""
    import os
    from cricket_core import cricviz as cv
    from PIL import Image
    if REUSE_PICS and os.path.exists(path):
        return os.path.basename(path)
    marked = [dict(r, striker_dismissed="1" if r.get("is_wicket") else "0") for r in rows]
    bands = {"bands": cv.SPIN_BANDS} if spin else {}
    import tempfile
    tmp = os.path.join(tempfile.gettempdir(), "rw_" + os.path.basename(path) + ".png")
    # the headless browser now and then hangs on one picture (seen 12-10-2026); a second try works
    for attempt in (1, 2):
        try:
            cv.render("pitch_map", marked, tmp, lhb=lhb, scale=2, **bands)
            break
        except Exception:
            if attempt == 2:
                raise
    im = Image.open(tmp)
    im.thumbnail((900, 1500))
    im.save(path, "WEBP", quality=82, method=6)
    os.remove(tmp)
    return os.path.basename(path)


# ── words ─────────────────────────────────────────────────────────────────────────────────────
def person(name):
    """'Rabada, Kagiso' -> 'Kagiso Rabada' (the warehouse keeps surname first)."""
    s = str(name or "").strip()
    if "," in s:
        a, b = (x.strip() for x in s.split(",", 1))
        return f"{b} {a}".strip()
    return s


def team_word(team):
    """'South Africa M' -> 'South Africa' (the warehouse tags the men's and women's sides)."""
    s = str(team or "").strip()
    return s[:-2] if s.endswith((" M", " W")) else s


def type_word(pt):
    """'Right Fast' -> 'Right-arm pace', 'Right Off Spin' -> 'Off spin'."""
    s = str(pt or "").lower()
    arm = "Left-arm" if s.startswith("left") else "Right-arm"
    if "off" in s:
        return "Off spin"
    if "leg" in s:
        return "Leg spin"
    if "orthodox" in s:
        return "Left-arm orthodox"
    if "wrist" in s or "chinaman" in s:
        return "Left-arm wrist spin"
    if "spin" in s:
        return f"{arm} spin"
    return f"{arm} pace"


def _len_word(length):
    from profile import _LEN_PHRASE
    return _LEN_PHRASE.get(length, str(length or "").lower())


def _zone(length, line):
    from profile import ball_phrase
    return _cap(ball_phrase(length, line))


def _rate_line(d):
    """'28 wickets in 739 balls · a wicket every 26 balls' from a danger dict (a rate is balls per
    wicket, never per 100 balls: Tom, 11-11-2026)."""
    if not d or not d.get("balls"):
        return ""
    every = f" · a wicket every {d['balls'] / d['wickets']:.0f} balls" if d.get("wickets") else ""
    return f"{d['wickets']} wickets in {d['balls']:,} balls{every}"


# ── a bowler's page ───────────────────────────────────────────────────────────────────────────
SCOPES = (("all", "All", "All batters", "all batters"), ("rhb", "RHB", "Right-handers", "right-handers"),
          ("lhb", "LHB", "Left-handers", "left-handers"))
_FIELD_NAME = {"Bouncer plan": "Bouncer"}


_WIDTHS = (("close to the stumps", 0, 45), ("standard width", 45, 75), ("wide of the crease", 75, None))
_BAND_SHORT = {"Yorker/Full": "Yorker", "Full": "Full", "Good Length": "Good", "Back of Length": "Back", "Short": "Short"}


def _width_line(rows):
    """'Release: wide of the crease (64%)', the release band most of these balls came from
    (profile._crease_usage's bands, defined in the cards' note), or '' under 20 balls with a release.
    Short, as Tom asked of the cards on 13-12-2026."""
    cm = [abs(r["release_line_n"]) / 10 for r in rows if r.get("is_legal") and r.get("release_line_n") is not None
          and abs(r["release_line_n"]) <= 1500]
    if len(cm) < 20:
        return ""
    n, nm, a, b = max((sum(1 for c in cm if c >= a and (b is None or c < b)), nm, a, b) for nm, a, b in _WIDTHS)
    return f"Release: {nm} ({n / len(cm) * 100:.0f}%)"


def _econ_cell(rows, LZ, NZ, floor=60, share=0.05):
    """The area (pitching line and length) that cost the fewest runs an over: runs off the bat, wides
    and no-balls per six legal balls, among areas holding `floor` legal balls and `share` of the set's.
    Tom, 12-12-2026: the Threat cards are the bowler's strengths, so not where the runs go. None when
    no area has the balls. {line, length, econ, balls, share (%), all (the set's economy)}."""
    zl = lambda v, zs: None if v is None else next((lbl for a, b, lbl in zs if a <= v < b), None)
    agg, n_all, runs_all = {}, 0, 0.0
    for r in rows:
        runs = (r.get("bat_score_n") or 0) + (r.get("wide_runs_n") or 0) + (r.get("noball_runs_n") or 0)
        lg = 1 if r.get("is_legal") else 0
        n_all += lg
        runs_all += runs
        ln, lz = zl(r.get("pitch_line_m"), LZ), zl(r.get("pitch_length_m"), NZ)
        if ln is None or lz is None:                 # an untracked ball (-20 m) is in no area
            continue
        a = agg.setdefault((ln, lz), [0, 0.0])
        a[0] += lg
        a[1] += runs
    if not n_all:
        return None
    need = max(floor, share * n_all)
    ok = [(v[1] / v[0] * 6, k, v[0]) for k, v in agg.items() if v[0] >= need]
    if not ok:
        return None
    econ, (ln, lz), balls = min(ok)
    return {"line": ln, "length": lz, "econ": econ, "balls": balls, "share": balls / n_all * 100,
            "all": runs_all / n_all * 6}


def _binom_sf(k, n, p):
    """P(X >= k) for X ~ Binomial(n, p), in logs."""
    if k <= 0:
        return 1.0
    if p <= 0:
        return 0.0
    if p >= 1:
        return 1.0
    lp, lq = math.log(p), math.log1p(-p)
    return min(1.0, sum(math.exp(math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1) + i * lp + (n - i) * lq)
                        for i in range(k, n + 1)))


_PREV_WORD = {"Yorker/Full": "a yorker", "Full": "a full ball", "Good Length": "a good-length ball",
              "Back of Length": "a ball back of a length", "Short": "a short ball"}
_NEXT_WORD = {"Yorker/Full": "yorker", "Full": "full", "Good Length": "good length",
              "Back of Length": "back of a length", "Short": "short"}


def _sequences(rows, NZ):
    """'<b>Sequences</b> · After a short ball: short 5.3× as often (16%, usually 3%), back of a length
    2.5× as often (27%, usually 11%)',
    the lengths a bowler goes to next far more often than usual (Tom, 13-12-2026: "after a bouncer, they
    are very likely to bowl another"), from every ball in `rows` (one hand, both angles: a habit, not
    an angle). A pair is two legal balls in a row in an over to the same batter. Strong only: twice the
    usual share or more, on 15 balls after 30 or more of the first, chance alone under 1 in 1,000.
    Measured on every Test pace bowler (batters 1-7): 63 of 100 have such a repeat, mostly back of a
    length or short, and the ball of the over shows nothing for anyone. '' when none passes."""
    import profile as PR
    trk = [(a, b) for over in PR._build_overs(rows) for a, b in zip(over, over[1:])
           if str(a.get("striker_id")) == str(b.get("striker_id"))
           and _length_zone(a, NZ) is not None and _length_zone(b, NZ) is not None]
    if not trk:
        return ""
    labs = [lab for _lo, _hi, lab in NZ]
    base = {x: sum(1 for _a, b in trk if _length_zone(b, NZ) == x) / len(trk) for x in labs}
    parts = []
    for y in labs:
        after = [b for a, b in trk if _length_zone(a, NZ) == y]
        if len(after) < 30:
            continue
        hits = []
        for x in labs:
            k = sum(1 for b in after if _length_zone(b, NZ) == x)
            if base[x] > 0 and k >= 15 and k / len(after) >= 2 * base[x] and _binom_sf(k, len(after), base[x]) < 0.001:
                # how much more likely leads (Tom, atq 13-12-2026), the two shares follow for scale
                hits.append(f"{_NEXT_WORD.get(x, x.lower())} {k / len(after) / base[x]:.1f}× as often "
                            f"({k / len(after) * 100:.0f}%, usually {base[x] * 100:.0f}%)")
        if hits:
            parts.append(f"After {_PREV_WORD.get(y, 'a ' + y.lower() + ' ball')}: {', '.join(hits)}")
    return f"<p class='lead'><b>Sequences</b> · {E(' · '.join(parts))}</p>" if parts else ""


def _zone_cards(P, key="all"):
    """The Threat cards, a set for each angle to each hand the bowler uses on 60 balls or more (Tom,
    12-12-2026: a threat ball is always one angle to one hand, the danger line changes with both),
    each naming the release width its balls mostly came from and carrying the zone its picture
    outlines. Each plays its own balls (atq 11-12-2026): the cell, line or length it names, by the
    zone tags on the ball file (`lz`, `nz`, `ow`, `h`, bowl_ball_file)."""
    import json as _j
    import profile as PR
    from profile import _LINE_PHRASE
    from cricket_core.charts import danger_cell, danger_length, danger_line, zone_concentration
    LZ = PR.build_line_zones()
    NZ = PR.LENGTH_ZONES_PACE if P.get("is_pace") else PR.LENGTH_ZONES_SPIN
    zl = lambda v, zs: None if v is None else next((lbl for a, b, lbl in zs if a <= v < b), None)
    span = lambda lab, zs: next(((a, b) for a, b, l in zs if l == lab), (None, None))
    W, FAR = 1.525, NZ[-1][1]
    df = P["df"]
    # every set is one angle to one hand (Tom, 12-12-2026: "when creating threat balls, we make sure
    # we split over/round"): a hand tab by angle, the All tab by hand and angle, since over the wicket
    # to a right-hander and to a left-hander are two angles to the batter
    by_hand = key == "all"
    angles = (("o", "over the wicket", False), ("r", "round the wicket", True))
    if by_hand:
        sets = [({"h": hk, "ow": ak}, f"To {hw}, {aw}", hk,
                 [r for r in df if bool(r.get("is_lhb")) == (hk == "lhb") and r.get("is_round") is fl])
                for hk, hw in (("rhb", "right-handers"), ("lhb", "left-handers")) for ak, aw, fl in angles]
    else:
        sets = [({"ow": ak}, _cap(aw), None, [r for r in df if r.get("is_round") is fl]) for ak, aw, fl in angles]
    legal = [sum(1 for r in rs if r.get("is_legal")) for _f, _l, _h, rs in sets]
    tot = sum(legal) or 1
    # the lengths they go to next far more often than usual, one line per hand above its cards, from
    # all their balls to that hand (Tom, atq 13-12-2026)
    out = [] if by_hand else [_sequences(df, NZ)]
    seq_done = set()
    for (fs, lab, hk, rows), n_set in zip(sets, legal):
        if by_hand and hk not in seq_done:
            seq_done.add(hk)
            line = _sequences([r for r in df if bool(r.get("is_lhb")) == (hk == "lhb")], NZ)
            out.append(line.replace("<b>Sequences</b>", f"<b>Sequences to {'left' if hk == 'lhb' else 'right'}-handers</b>"))
        if n_set < 60:
            continue
        # each card: the ball, then a few numbers ending in how often they bowl it, then the release
        # width (Tom, 13-12-2026: fewer words, and how often each ball is bowled)
        every = lambda d: f"A wicket every {d['balls'] / d['wickets']:.0f} balls ({d['wickets']} wickets)"
        cards = []
        w = zone_concentration(rows, LZ, NZ, "wickets")
        r = _econ_cell(rows, LZ, NZ)
        if w:
            cards.append(("w", "Most wickets", _zone(w["length"], w["line"]),
                          f"{w['share'] * 100:.0f}% of wickets", w["line"], w["length"]))
        if r:
            cards.append(("", "Most economical", _zone(r["length"], r["line"]),
                          f"{r['econ']:.1f} an over ({r['all']:.1f} overall)", r["line"], r["length"]))
        d = danger_cell(rows, LZ, NZ)
        if d and d.get("wickets"):
            cards.append(("w", "Most wickets per ball", _zone(d["length"], d["line"]), every(d), d["line"], d["length"]))
        d = danger_line(rows, LZ)
        if d and d.get("wickets"):
            cards.append(("w", "Danger pitching line", _cap(_LINE_PHRASE.get(d["line"], d["line"])), every(d), d["line"], None))
        d = danger_length(rows, NZ)
        if d and d.get("wickets"):
            cards.append(("w", "Danger length", _cap(_len_word(d["length"])), every(d), None, d["length"]))
        if not cards:
            continue
        # how often they bowl each: of the set's legal balls with a tracked length
        n_trk = sum(1 for x in rows if x.get("is_legal") and zl(x.get("pitch_length_m"), NZ) is not None) or 1
        html_ = []
        for c, k, v, lead, ln, lg in cards:
            f = {**fs, **({"lz": ln} if ln else {}), **({"nz": lg} if lg else {})}
            # tracked balls only: an untracked ball's line of 0 reads as pitching in line
            zone_rows = [x for x in rows if zl(x.get("pitch_length_m"), NZ) is not None
                         and (not ln or zl(x.get("pitch_line_m"), LZ) == ln)
                         and (not lg or zl(x.get("pitch_length_m"), NZ) == lg)]
            n_z = sum(1 for x in zone_rows if x.get("is_legal"))
            s = f"{lead} · {n_z / n_trk * 100:.0f}% of balls"
            x0, x1 = span(ln, LZ) if ln else (-W, W)
            y0, y1 = span(lg, NZ) if lg else (0, FAR)
            zb = {"x0": max(x0, -W), "x1": min(x1, W), "y0": y0, "y1": y1, "far": FAR,
                  "bands": [[a, b, _BAND_SHORT.get(l, l)] for a, b, l in NZ]}
            rel = _width_line(zone_rows)
            html_.append(f"<div class='z {c}' data-w='{E(_j.dumps(f, ensure_ascii=False))}'><div class='k'>{E(k)}</div>"
                         f"<div class='v'>{E(v)}</div><div class='s'>{E(s)}</div>"
                         + (f"<div class='s rel'>{E(rel)}</div>" if rel else "")
                         + f"<div class='zm' data-zone='{E(_j.dumps(zb))}'><canvas class='mpm' aria-label='Where these balls pitched'>"
                           "</canvas><div class='zr'><canvas class='mbh' aria-label='Where they passed the stumps'></canvas>"
                           "<canvas class='mrl' aria-label='Where they were released'></canvas></div></div></div>")
        head = f"{lab} · {n_set:,} balls ({n_set / tot * 100:.0f}%)"
        # a set across both hands carries its hand, so the pictures draw a left-hander's off side on the right
        hand = f" data-hand='{hk}'" if hk else ""
        out.append(label(head) + f"<div class='zc three'{hand} data-set='{E(lab.lower())}'>" + "".join(html_) + "</div>")
    few = [(lab, n) for (_f, lab, _h, _r), n in zip(sets, legal) if 0 < n < 60]
    note = ("<p class='note'>Too few for cards of their own (60 balls): "
            + " · ".join(f"{lab.lower()}, {n} {'ball' if n == 1 else 'balls'}" for lab, n in few) + ".</p>" if few else "")
    seqs = any("<b>Sequences" in o for o in out)
    seq_note = ("Sequences is the length of the next ball to the same batter in the over, shown where it comes at "
                "least twice as often as usual after a given length, on 15 balls or more, beyond chance. "
                if seqs else "")
    if not any("class='zc" in o for o in out):
        return "".join(out) + note + (f"<p class='note'>{seq_note}</p>" if seq_note else "")
    return ("".join(out) + note
            + f"<p class='note'>Each card is picked from where the balls pitched, for one angle{' to one hand' if by_hand else ''}. "
              "% of balls is how often they pitch it there, of the set's tracked balls. Most economical is the area that cost "
              "the fewest runs an over, of those holding 60 balls and 5% of the set. Release is the width most of the "
              "card's balls came from, measured from middle stump: close to the stumps under 45 cm, standard width 45 to "
              f"75 cm, wide of the crease beyond 75 cm. {seq_note}Under each card: where those balls pitched, the zone in "
              "gold, wickets in red · where they passed the stumps · where they were released, from behind the bowler, "
              "the dashed lines at 45 and 75 cm.</p>")


def _how_out(P):
    rows, w = [], []
    for d in P.get("dismissal_index") or []:
        if d["count"] < 2:
            continue
        idx = d.get("index")
        rows.append([E(d["type"]), f"{d['count']}", f"{d['share']:.0f}%",
                     f"{d['base_share']:.0f}%" if d.get("base_share") is not None else "–",
                     (f"<b>{idx:.2f}×</b>" if idx and idx >= 1.15 else f"{idx:.2f}×") if idx is not None else "–"])
        w.append({"ho": d["type"]})
    if not rows:
        return ""
    return table(["How out", "Wickets", "Share", "Type", "Index"], rows, cls="narrow", w=w)


def _mu_filter(label_):
    """The balls behind a match-up row (profile._matchups' own splits): the new ball is overs 1-30."""
    s = str(label_)
    if s.startswith("New ball"):
        return {"ov": [1, 30]}
    if s.startswith("Old ball"):
        return {"ov": [31, 999]}
    for word, lo, hi in (("Top order", 1, 3), ("Middle", 4, 7), ("Tail", 8, 11)):
        if s.startswith(word):
            return {"bp": [lo, hi]}
    return None


def _catches(P):
    c = P.get("catch_pos_counts")
    if not c:
        return ""
    top = [(k, v) for k, v in c.most_common(6) if v >= 3][:5]
    if not top:
        return ""
    word = lambda k: {"Keeper": "the keeper"}.get(k, k.replace("Slip: ", "").replace(": regulation", "").lower()
                                                     + (" slip" if k.startswith("Slip") else ""))
    return "<p class='note'>Catches: " + ", ".join(f"{E(word(k))} {v}" for k, v in top) + ".</p>"


def _form_table(P, all_note=""):
    rf = P.get("recent_form")
    if not rf:
        return ""
    def row(lab, s):
        return [E(lab), _n(s["balls"]), _n(s["wkts"]), _n(s["avg"], 1), _n(s["econ"], 2), _n(s["sr"], 1),
                _n(s["false_pct"], 0, "%"), _n(s["speed"]), _n(s["length"], 2, " m")]
    r, c = rf["recent"], rf["career"]
    note = ""
    if r.get("sr") and c.get("sr"):
        note = (f"A wicket every {r['sr']:.0f} balls in the last {rf['n_matches']} Tests, every {c['sr']:.0f} across the career")
        if r.get("false_pct") is not None and c.get("false_pct") is not None:
            note += f". False shots {r['false_pct']:.0f}% against {c['false_pct']:.0f}%"
        note += "."
    return (label(f"Current form{all_note} · last {rf['n_matches']} Tests, {_day(rf['date_from'])} to {_day(rf['date_to'])}")
            + table(["", "Balls", "Wkts", "Avg", "Econ", "Bowl SR", "False shots", "km/h", "Length"],
                    [row(f"Last {rf['n_matches']} Tests", r), row("Career", c)], hi=0)
            + (f"<p class='note'>{E(note)}</p>" if note else ""))


def _summary_facts(P, Ps, key):
    """The facts block: the profile's own factual lines, then angle and stumps."""
    from cricket_core import stumps
    out = []
    bt = (P.get("ball_types") or {}).get("stock")
    if bt:
        out.append(("Stock ball", f"<b>{E(bt['phrase'])}</b> · {bt['pct']:.0f}% of balls"
                    + (f", economy {bt['econ']:.2f}" if bt.get("econ") is not None else "")
                    + f", {bt['wkts']} wickets"))
    for f in (P.get("how_to_play") or {}).get("facts") or []:
        out.append((f["label"], f["text"]))            # already factual HTML from the profile
    if key == "all":
        a, b = P.get("round_lhb"), P.get("round_rhb")
        if a is not None or b is not None:
            out.append(("Angle", f"round the wicket to left-handers {_n(a, 0, '%')}, to right-handers {_n(b, 0, '%')}"))
    elif P.get("round_pct") is not None:
        out.append(("Angle", f"round the wicket on {P['round_pct']:.0f}% of balls"))
    s = stumps.bowler_vs_type(P["df"], fmt="Test")
    if s:
        out.append(("Hit the stumps", f"{s['rate']:.1f}% of tracked balls on course for the stumps · "
                    f"an average {E(s['label'])} bowler {s['expected']:.1f}%"))
    return out


def _over_construction(P):
    sq = P.get("sequencing")
    if not sq or not sq.get("over_shape"):
        return ""
    shape = sq["over_shape"]
    best = max(range(len(shape)), key=lambda i: shape[i]["wkt_rate"])
    rows = [[f"{o['pos']}", _n(o["med_len"], 1, " m"), f"{o['short_pct']:.0f}%", f"{o['econ']:.2f}", f"{o['wkt_rate']:.1f}%"]
            for o in shape]
    fx = []
    if sq.get("length_sd") is not None:
        fx.append(("Length spread", f"±{sq['length_sd']:.1f} m"))
    sp = P.get("seq_patterns") or {}
    # the wicket ball against the ball before it is in Threat (The set-up), and the ball after a
    # boundary in Ball types, since the new sections of 11-12-2026 (call 4)
    if sp.get("after_short_fuller_pct") is not None and (sp.get("after_short_n") or 0) >= 30:
        fx.append(("After a short ball", f"pitches up {sp['after_short_fuller_pct']:.0f}% of the time "
                   f"({sp['after_short_n']:,} short balls)"))
    return (label("Over construction")
            + "<div class='two'><div>" + table(["Ball", "Median length", "Short", "Econ", "Wicket %"], rows, hi=best, cls="narrow")
            + "</div><div>" + facts(fx, "Through the over") + "</div></div>")


def _crease(P):
    c = P.get("crease")
    if not c:
        return ""
    fx = []
    ref = P.get("crease_ref") or {}
    fp = {f["label"]: f for f in P.get("fingerprint") or []}
    if c.get("height_cm"):
        h = fp.get("Release height")
        fx.append(("Release height", f"{c['height_cm'] / 100:.2f} m"
                   + (f" · P{h['pctl']:.0f} against {E(h['peer'])} ({band_word(h['pctl'])})" if h and h.get("pctl") is not None else "")))
    dom = c.get(c.get("dominant") or "over") or {}
    if dom:
        w = fp.get("Crease variation")
        fx.append(("Crease", f"about {dom['width_cm']:.0f} cm from middle stump {'over' if c.get('dominant') == 'over' else 'round'} the wicket · "
                   f"moves ±{dom['sd_cm']:.0f} cm on it"
                   + (f" · P{w['pctl']:.0f} for variation ({band_word(w['pctl'])})" if w and w.get("pctl") is not None else "")))
    del ref
    use = []
    for nm, k, share in (("Over the wicket", "over", c.get("over_share")), ("Round the wicket", "round", c.get("round_share"))):
        m = c.get(k)
        if m and m["n"] >= 50:
            use.append([nm, _n(share, 0, "%"), f"{m['tight_pct']:.0f}%", f"{m['std_pct']:.0f}%", f"{m['wide_pct']:.0f}%"])
    bands = []
    lab = {"tight": "Tight (under 45 cm)", "standard": "Standard (45-75 cm)", "wide": "Wide (over 75 cm)"}
    for b in ("tight", "standard", "wide"):
        m = (c.get("bands") or {}).get(b)
        if m:
            bands.append([lab[b], f"{m['balls']:,} ({m['share']:.0f}%)", f"{m['econ']:.2f}", str(m["wkts"]),
                          _n(m["avg"], 1), _n(m["sr"], 0)])
    return (facts(fx, "At the crease")
            + (table(["Angle", "Balls", "Tight", "Standard", "Wide"], use, cls="narrow") if use else "")
            + (table(["Crease position", "Balls", "Econ", "Wkts", "Avg", "Bowl SR"], bands) if bands else ""))


def _movement(P):
    m = P.get("movement")
    if not m:
        return ""
    spin = P.get("is_spin")
    def d(x):
        return f"{x['out_pct']:.0f}% away · {x['in_pct']:.0f}% in" if x else ""
    rows = []
    # Bounce is height at the stumps above the usual for the length, in cm and signed.
    bounce = m.get("bounce_above_cm")
    for lab, val, pc, dr in (("Drift" if spin else "Swing", _n(m.get("avg_swing"), 2, "°"), m.get("swing_pctl"), m.get("swing_dir")),
                             ("Turn" if spin else "Seam", _n(m.get("avg_seam"), 2, "°"), m.get("seam_pctl"), m.get("seam_dir")),
                             ("Bounce", f"{bounce:+.1f} cm" if bounce is not None else "–",
                              m.get("bounce_above_pctl"), None)):
        if pc is None:
            continue
        rows.append([lab, val, f"P{pc:.0f} · {band_word(pc)}", d(dr)])
    peer = "spinner" if spin else "pace bowler"
    return table(["", "Average", f"Against the average {peer}", "Direction"], rows) if rows else ""


def _fields_block(bid, plan, hand, title):
    opts = [{"slot": f.get("slot", ""), "name": _FIELD_NAME.get(f["label"], f["label"]),
             "fielders": [{"angle": p["angle"], "radius": p["radius"]} for p in f["fielders"]],
             "spare": f.get("spare")}
            for f in ((plan or {}).get("hands", {}).get(hand) or {}).get("fields") or [] if f.get("fielders")]
    import json as _j
    data = _j.dumps(opts, ensure_ascii=False, separators=(",", ":"))
    return (f"<div class='fb' data-fb='{E(str(bid))}' data-kind='bowler' data-hand='{hand}' "
            f"data-pack='vs_{hand.lower()}' data-opts='{E(data)}'>{label(title)}<div class='fbody'></div></div>")


def _vision(clips):
    """The reels in the A4 report's clip list, as the packs' reel rows."""
    if not clips:
        return "<p class='thin'>No available footage.</p>"
    def title(t):
        t = str(t or "")
        return t.capitalize() if t.istitle() and " " in t else t        # "Danger Cell" -> "Danger cell"
    rows = [(k, title(v.get("title") or k), len(v.get("items") or [])) for k, v in clips.items() if v.get("items")]
    if not rows:
        return "<p class='thin'>No available footage.</p>"
    return "<div class='reels'>" + "".join(
        f"<a class='vlink rl' data-pl='{E(k)}' data-n='{n}' href='#'>{E(t)}</a>" for k, t, n in rows) + "</div>"


def _fc_line(P, against=""):
    """What a section is built on when it reads first-class cricket beside a short Test record
    (fc_topup, Tom 01-12-2026), as the first line of its summary. Nothing for a Tests-only section."""
    if not (P or {}).get("fc"):
        return ""
    import fc_topup
    return f"<p class='note rec'>{E(fc_topup.label(P['fc'], against))}</p>"


def _bowler_scope(key, P, Ps, ctx):
    """One scope pane: every section for all batters, or for one hand."""
    sid = lambda s: f"{key}-{s}"
    hands = [h for h in ("RHB", "LHB") if Ps.get(h) and Ps[h].get("n_balls")] if key == "all" else [key.upper()]
    hword = {"RHB": "Right-handers", "LHB": "Left-handers"}
    who = "all batters" if key == "all" else hword[key.upper()].lower()
    s = []

    # ── summary ──
    notes = "<div class='notes2'>" + "".join(
        f"<div class='cn' data-notes='{E(P['bowler_id'])}' data-pack='vs_{h.lower()}' "
        f"data-title=\"Coaches' notes{' · to ' + hword[h].lower() if key == 'all' else ''}\" hidden></div>" for h in hands) + "</div>"
    top = f"{P['max_spd_99']:.0f}" if P.get("max_spd_99") else None
    fg = [(f"{P['n_balls']:,}", "Balls"), (f"{P['n_wkts']}", "Wickets"), (_n(P.get("bowl_avg"), 1), "Average"),
          (_n(P.get("strike_rate"), 1), "Bowl SR"), (_n(P.get("economy"), 2), "Economy")]
    if P.get("avg_spd"):
        fg.append((f"{P['avg_spd']:.0f}" + (f"<small> /{top}</small>" if top else ""), "km/h · top"))
    fp = pct_rows(P.get("fingerprint"))
    peer = next((f.get("peer") for f in P.get("fingerprint") or [] if f.get("peer")), "bowlers of the type")
    # new-ball swing in and away to each hand, as on Their bowlers (build_swing_split.py)
    sw = (ctx.get("swing") or {})
    swf = [("New-ball swing" + (f" · {hword[h].lower()}" if key == "all" else ""), E(sw[h])) for h in hands if sw.get(h)]
    s.append(sec(sid("sum"), "Summary", who,
                 notes + _fc_line(P, "" if key == "all" else ("to left-handers" if key == "lhb" else "to right-handers"))
                 + _blocks(figs(fg), facts(_summary_facts(P, Ps, key) + swf), _form_table(P, "" if key == "all" else " · all batters"),
                   (label(f"Against other {type_word(P.get('primary_type')).lower()} bowlers, career and last 3 years" + ("" if key == "all" else ", all batters")) + fp
                     + "<p class='note'>The solid mark is the career, the dotted gold mark the last three years. Bands: 80 and above "
                       "among the highest, 60-80 above average, 40-60 around average, 20-40 below average, under 20 among the lowest. "
                       "Repeatability is the spread of length, so a higher percentile is a tighter spread.</p>") if fp else "")))
    del peer

    # ── pitch visuals: the cards' own pictures, from this page's ball file. The All tab shows the two
    #    hands side by side, never on one pitch map (SCOUTING_PICTURES_PLAN call 7) ──
    if ctx.get("balls_src"):
        s.append(_pv_sec(sid, [_pv_block(ctx["balls_src"], {"h": h.lower(), "all": 1} if key == "all" else {"h": h.lower()},
                                         f"Their bowling to {hword[h].lower()}", f"bowled to {hword[h].lower()}", "Wickets",
                                         "Where the runs go", spin=bool(P.get("is_spin")))
                               for h in hands]))

    # ── threat (the wicket balls' pictures are in Pitch visuals, Wickets) ──
    tracked = P.get("n_tracked") or 0
    from cricket_core import stumps
    st_ = stumps.bowler_vs_type(P["df"], fmt="Test")
    tfig = [(_n(P.get("beaten_pct"), 1, "%"), "Beaten"), (_n(P.get("false_pct"), 1, "%"), "False shots")]
    if st_:
        tfig.append((f"{st_['rate']:.1f}%<small class='ln'>type {st_['expected']:.1f}</small>", "Hit the stumps"))
    # the set-up pairs and the balls after a boundary, from every ball the page holds (call 6)
    if "_seq" not in ctx:
        ctx["_seq"] = _seq(Ps)
    seq = ctx["_seq"]
    s.append(sec(sid("thr"), "Threat", who,
                 "<div class='two'><div class='col'>" + figs(tfig)
                 + f"<p class='note'>Beaten and false shots on {tracked:,} balls with a recorded shot.</p></div><div class='col'>"
                 + _how_out(P) + _catches(P) + "</div></div>"
                 # the cards across the page, a set per angle, each with its pictures (Tom, atq 12-12-2026)
                 + f"<div class='thz' data-rflip='{ctx.get('rflip', 1)}'>{_zone_cards(P, key)}</div>"
                 # the Their bowlers card's Set-up fact lands here (coach_bowlers.js FACT_SEC), set-up or not
                 + f"<div class='anc' id='{sid('su')}'></div>" + _setup_sec(P, seq, key)))

    # ── ball types ──
    bt = P.get("ball_types") or {}
    import report as R
    btr = R._ball_type_rows(P)
    stock = ""
    if bt.get("stock"):
        sv = None if P["is_spin"] else R._swing_verdict(P.get("movement"))
        desc = R._ball_type_desc(bt["stock"], P["is_spin"], R._swing_cell_word(sv) if sv else None, hand=P["filters"]["hand"])
        stock = (f"<p class='lead'><b>Stock ball:</b> {E(desc)}, {bt['stock']['pct']:.0f}% of balls"
                 + (f" at {bt['stock']['econ']:.2f} an over" if bt['stock'].get("econ") is not None else "") + ".</p>")
    # each ball type plays its own balls: classify_balls tags each row (band, region), the file carries it
    bty = [f"{t['band']}|{t['region']}" for t in (bt.get("types") or [])[:len(btr)]]
    tb = table(["Pitch length and line", "Movement", "Balls", "Economy", "Wkts", "Beaten"],
               [[E(_cap(r["phrase"])), f"<span class='wr'>{E(r['move'])}</span>", r["pct"], r["econ"], r["wkts"], r["beat"]] for r in btr],
               hi=0, w=[{"bty": k} for k in bty]) if btr else ""
    ba = R._ball_age_data(P) or {}
    age = []
    raw_age = P.get("ball_age") or {}
    import json as _j
    import profile as PR
    # the new ball and the old are stated apart only where the wicket ball moves between them beyond
    # chance (Tom, atq 12-12-2026: Starc, Jansen, Lakmal do, most bowlers do not). The overs are of
    # the ball's life, so the second new ball (81-110) is new
    so = raw_age.get("split_over") or 30
    age_note = ""
    if raw_age.get("shift_p") is not None and raw_age["shift_p"] < PR.SHIFT_P:
        for k in ("new", "old"):
            b, rb = ba.get(k), raw_age.get(k) or {}
            if not b:
                continue
            lab = f"New ball · overs 1-{so} and {81}-{80 + so}" if k == "new" else f"Old ball · overs {so + 1}-80 and {81 + so} on"
            ts = rb.get("threats")
            if ts is None and rb.get("danger_cell"):          # an age too thin for an angle: read whole
                ts = [{"words": "", "tail": "", "hand": None, "angle": None, "kind": "cell", "d": rb["danger_cell"]}]
            # right-handers then left-handers, over then round, so the new and old ball rows line up
            for t in sorted(ts or [], key=lambda t: (t.get("hand") == "lhb", t.get("angle") == "r")):
                d, kind = t["d"], t["kind"]
                f = {"ba": k[0], **({"ow": t["angle"]} if t.get("angle") else {}), **({"h": t["hand"]} if t.get("hand") else {}),
                     "nz": d["length"], **({"lz": d["line"]} if kind == "cell" else {})}
                age.append(f"<div class='z w' data-w='{E(_j.dumps(f, ensure_ascii=False))}'><div class='k'>"
                           f"{E(lab + (' · ' + t['words'] if t.get('words') else ''))}</div><div class='v'>Most wickets per ball: "
                           f"{E(PR.threat_phrase(kind, d))}</div>"
                           f"<div class='s'>{E(_rate_line(d))}{E(' · ' + t['tail'] if t.get('tail') else '')} · "
                           f"all {b['wkts']} wickets in {b['n']} balls · economy {b['econ']}</div></div>")
        if age:
            age_note = ("<p class='note'>Where they take wickets moves between the new ball and the old by more than "
                        "chance would give, so each has its card. The overs are of the ball's life: the second new ball "
                        "starts again at over 81.</p>")
    elif raw_age.get("shift_p") is not None:
        age_note = ("<p class='note'>Where they take wickets does not move between the new ball (overs 1-30 of each "
                    "ball) and the old by more than chance would give, so Threat's cards hold for both.</p>")
    s.append(sec(sid("bt"), "Ball types", who, stock + tb + (f"<div class='zc two-up'>{''.join(age)}</div>" if age else "")
                 + age_note + _after_boundary(P, seq, key)))

    # ── match-ups ──
    mt = R._matchup_split_tables(P)
    heads = ["", "Balls", "Wkts", "Avg", "Econ", "Bowl SR", "False", "Length"]
    mu = "<div class='two'>"
    if mt.get("ball"):
        mu += "<div>" + label("New ball and old ball") + table(heads, [[E(c) for c in r] for r in mt["ball"]],
                                                               w=[_mu_filter(r[0]) for r in mt["ball"]]) + "</div>"
    if mt.get("position"):
        mu += "<div>" + label("By batting position") + table(heads, [[E(c) for c in r] for r in mt["position"]],
                                                             w=[_mu_filter(r[0]) for r in mt["position"]]) + "</div>"
    mu += "</div>"
    vs = ctx.get("vs_squad")
    if vs and key == "all":
        bits = []
        if vs.get("threats"):
            bits.append("<p>Lowest expected averages against this bowler: " + ", ".join(
                f"<b>{E(n)}</b> {a:.1f}" for n, _h, a, _d in vs["threats"]) + ".</p>")
        if vs.get("targets"):
            bits.append("<p>Highest expected averages against this bowler: " + ", ".join(
                f"<b>{E(n)}</b> {a:.1f}" for n, _h, a in vs["targets"]) + ".</p>")
        if bits:
            mu += ("<div class='cn'><div class='t'><b>Against our squad</b><span class='sim'>Match simulation</span></div>"
                   + "".join(bits) + "<p class='note'>From the match simulation, which plays each pairing thousands of times "
                   "from full Test records. Only batters well clear of the rest are named.</p></div>")
    s.append(sec(sid("mu"), "Match-ups", who, mu))

    # ── scoring ──
    sc = P.get("scoring")
    if sc:
        # the scoring wheel is in Pitch visuals, drawn for each hand the right way round (until
        # 11-12-2026 a left-hander's runs were drawn a right-hander's way here, call 9's second fault)
        d = sc.get("dir_pct") or {}
        sfig = [(f"{sc['bdry_pct']:.0f}%", "Runs in boundaries"), (f"{sc['milked_pct']:.0f}%", "Rotated"),
                (_n(sc.get("balls_per_bdry"), 0), "Balls per boundary")]
        if d:
            sfig.append((f"{d['off']:.0f}%", "Runs off side"))
        fam = [[E(f["name"].replace("/", " / ").lower().capitalize()), f"{f['balls']:,}", f"{f['runs']:,.0f}", f"{f['runs_pct']:.0f}%",
                str(f["bdry"]), f"{f['rpb']:.2f}"] for f in sc.get("families") or []]
        fw = [{"sf": f["name"]} for f in sc.get("families") or []]
        # the figures across the top and the table under them, as How they score (Tom, 12-12-2026)
        s.append(sec(sid("sc"), "Scoring", who,
                     "<div class='blk'>" + figs(sfig)
                     + (table(["Shot", "Balls", "Runs", "% runs", "4s and 6s", "Per ball"], fam, w=fw) if fam else "")
                     + "</div>"))

    # ── pace ──
    chart, groups = speed_chart(P["df"])
    sa = _spell_age(P)                   # by spell and by the age of the ball (call 6)
    if chart or sa:
        g = dict(groups or [])
        lead = ""
        sp = g.get("By spell")
        if chart and sp and len(sp) >= 2:
            lead = f"Median {sp[0][1]:.1f} km/h in the first spell, {sp[-1][1]:.1f} in {sp[-1][0].lower()}"
            dy = g.get("By day")
            if dy and len(dy) >= 2:
                lead += f" — {dy[0][1]:.1f} on {dy[0][0].lower()}, {dy[-1][1]:.1f} on {dy[-1][0].lower()}"
            lead += "."
        s.append(sec(sid("pace"), "Pace", who, (f"<p class='lead'>{E(lead)}</p>" if lead else "")
                     + (f"<div class='speed'>{chart}</div><p class='note'>Median speed in km/h, legal balls with a recorded speed. "
                        f"Top speed (99th percentile of every recorded ball) {_n(P.get('max_spd_99'), 1)} km/h.</p>" if chart else "")
                     + sa))

    # ── angle and release ──
    orr = P.get("over_round")
    ang = ""
    if orr:
        rows = []
        for nm, share, n, m in (("Over the wicket", orr["over_share"], orr["over_n"], orr["over"]),
                                ("Round the wicket", orr["round_share"], orr["round_n"], orr["round"])):
            if m:
                rows.append([nm, f"{n:,} ({share:.0f}%)", E(_cap(m.get("modal_zone") or "–")), _n(m.get("med_len"), 1, " m"),
                             _n(m.get("short_pct"), 0, "%"), _n(m.get("econ"), 2), str(m["wkts"])])
            else:
                rows.append([nm, f"{n:,} ({share:.0f}%)", "–", "–", "–", "–", "0"])
        ang += table(["", "Balls", "Pitching line", "Median length", "Short", "Econ", "Wkts"], rows, w=[{"o": 1}, {"o": 0}])
        # the separate over and round maps went with call 4: Pitch visuals has Over and Round as a filter
    rel, nrel = ctx["release"]
    ang += ("<div class='two'><div>" + (label("Release point · from behind the bowler, all batters") + rel
            + f"<p class='note'>{min(nrel, 1400):,} of {nrel:,} tracked balls. Green over the wicket, gold round. Dashed white: "
              "45 cm and 75 cm from middle stump. Solid white: the return creases.</p>" if rel else "")
            + "</div><div class='col'>" + _crease(P) + "</div></div>")
    ang += _over_construction(P)
    s.append(sec(sid("ang"), "Angle and release", who, ang))

    # ── movement ──
    # where they beat the bat: our pitch map in Heat map on the Beaten measure, one block a hand, in
    # place of the generic play-and-miss grid (Tom, 12-12-2026: always our visuals, never the generic)
    beat = ""
    if ctx.get("balls_src"):
        beat = (label("Where they beat the bat") + f"<div class='pvs{' two-pv' if len(hands) > 1 else ''}'>" + "".join(
            _pv_block(ctx["balls_src"], {"h": h.lower(), "all": 1} if key == "all" else {"h": h.lower()},
                      f"To {hword[h].lower()}", f"bowled to {hword[h].lower()}", "Wickets", "Where the runs go",
                      spin=bool(P.get("is_spin")), state={"disp": "heat", "meas": "bn"}) for h in hands) + "</div>"
                + "<p class='note'>Opens on Heat map, each cell the share of balls with a recorded shot that the batter played "
                  "and missed. Balls shows the balls themselves.</p>")
    s.append(sec(sid("mv"), "Movement", who + ", against the average " + ("spinner" if P["is_spin"] else "pace bowler"),
                 _movement(P) + beat))

    # ── field and vision ──
    fb = "".join(f"<div>{_fields_block(P['bowler_id'], ctx['plan'], h, 'To ' + hword[h].lower())}</div>" for h in hands)
    s.append(sec(sid("fld"), "Their field", "", f"<div class='two'>{fb}</div>"
                 "<p class='note'>The planner's fields for this bowler. A field the coaches set replaces the estimate and carries a "
                 "gold dot.</p>"))
    s.append(sec(sid("vis"), "Vision", "", _vision((ctx.get("scope_clips") or {}).get(key))))
    return "".join(s)


_JUMP = (("sum", "Summary"), ("pv", "Pitch visuals"), ("thr", "Threat"), ("bt", "Ball types"), ("mu", "Match-ups"), ("sc", "Scoring"),
         ("pace", "Pace"), ("ang", "Angle and release"), ("mv", "Movement"), ("fld", "Their field"), ("vis", "Vision"))


def bowler_page(bid, Ps, ctx):
    """The whole page: header with the scope switch, the jump strip, a pane per scope."""
    P = Ps["All"]
    name = person(P["name"])
    have = [(k, lab) for k, H, lab, _w in SCOPES if Ps.get(H) and Ps[H].get("n_balls")]
    seg = ("<div class='seg' role='tablist' aria-label='Batters'>" + "".join(
        f"<button type='button' data-scope='{k}' class='{'on' if i == 0 else ''}'>{E(lab)}</button>"
        for i, (k, lab) in enumerate(have)) + "</div>")
    last = max((r.get("match_date") or "" for r in P["raw"]), default="")
    img = ctx.get("img") or ""
    av = (f"<img class='av lg' src='{E(img)}' alt=''>" if img else
          f"<span class='av lg ini'>{E(''.join(w[0] for w in name.split()[:2]))}</span>")
    head = (f"<header class='ph'><div class='in'><a class='back' href='{E(ctx.get('back_href', 'index.html'))}'>‹ "
            f"{E(ctx.get('back_label', 'Reports'))}</a>"
            f"<div class='who'>{av}<div><h1>{E(name)}</h1><div class='sb'>{E(type_word(P.get('primary_type')))} · "
            f"{E(team_word(P.get('team')))} · {'Tests and first-class cricket' if P.get('fc') else 'Tests'}, career</div>"
            f"</div></div>"
            f"<div class='ctl'><span class='k'>Batters</span>{seg}<span class='stamp'>Built {E(ctx['built'])} · "
            f"{'Record' if P.get('fc') else 'Tests'} to {_day(last)}</span></div></div></header>")
    nav = ("<nav class='jump'><div class='in'>" + "".join(
        f"<a href='#all-{a}' data-to='{a}'>{E(t)}</a>" for a, t in _JUMP) + "</div></nav>")
    body = "".join(f"<div class='scope' data-scope='{k}'{'' if i == 0 else ' hidden'}>"
                   f"{_bowler_scope(k, Ps[H], Ps, ctx)}</div>"
                   for i, (k, H, _l, _w) in enumerate(s for s in SCOPES if Ps.get(s[1]) and Ps[s[1]].get("n_balls")))
    hp = {"series": ctx.get("planner") or "", "pid": str(bid), "kind": "bowler", "balls": ctx.get("balls_src") or ""}
    return head + nav + f"<main class='hpw'>{body}</main>" + ctx["defs"].html(), hp, f"{name} · bowling"


# ── the pictures a bowler's page needs, made once per hand ────────────────────────────────────
def _angle_block(Ph, hand, pics_dir, bid, defs):
    """Over and round the wicket side by side, with a Dots / Density switch."""
    import os
    legal = [r for r in Ph["df"] if r.get("is_legal")]
    lhb, spin = hand == "LHB", bool(Ph.get("is_spin"))
    dots, dens = [], []
    for ang, flag, word in (("over", False, "Over the wicket"), ("round", True, "Round the wicket")):
        rows = [r for r in legal if r.get("is_round") is flag]
        cap = f"<figcaption>{word} · {len(rows):,}</figcaption>"
        if len(rows) < 150:
            none = f"<figure>{cap}<div class='none'>{len(rows)} balls, too few to draw</div></figure>"
            dots.append(none)
            dens.append(none)
            continue
        f = angle_map_png(rows, os.path.join(pics_dir, f"bowl_{bid}_{hand.lower()}_{ang}.webp"), lhb, spin)
        dots.append(f"<figure>{cap}<img src='pics/{f}' loading='lazy' alt='{word}, every ball'></figure>")
        from cricket_core import cricviz as cv
        dsvg = density_svg(rows, lhb=lhb, bands=cv.SPIN_BANDS if spin else None)
        dens.append(f"<figure>{cap}{defs.use(f'dens-{hand.lower()}-{ang}', dsvg)}</figure>")
    return panes(["Dots", "Density"], [f"<div class='angle'>{''.join(dots)}</div>", f"<div class='angle'>{''.join(dens)}</div>"],
                 "")


def bowler_ctx(bid, Ps, pics_dir, *, plan=None, clips=None, img="", planner="", built="", back=("index.html", "Reports"),
               opp=""):
    import os
    os.makedirs(pics_dir, exist_ok=True)
    P = Ps["All"]
    ctx = {"plan": plan or {}, "clips": clips or {}, "img": img, "planner": planner, "built": built,
           "back_href": back[0], "back_label": back[1], "defs": Defs()}
    d = ctx["defs"]
    # the wicket balls' pictures and the over and round maps are the Pitch visuals block now (Tom, atq
    # 10-12-2026). The release point, pace chart and beaten-bat grid stay (call 4)
    left_arm = str(P.get("primary_type") or "").lower().startswith("left")
    rel, n = release_svg(P["raw"], left_arm=left_arm)
    ctx["release"] = (d.use("rel", rel, "chart") if rel else "", n)
    # the Threat cards' release pictures turn the release as release_svg does: from behind the bowler,
    # a right-armer's over-the-wicket release on the viewer's left
    over = [r["release_line_n"] for r in P["raw"] if r.get("is_legal") and r.get("is_round") is False
            and r.get("release_line_n") is not None and abs(r["release_line_n"]) <= 1500]
    rnd = [r["release_line_n"] for r in P["raw"] if r.get("is_legal") and r.get("is_round") is True
           and r.get("release_line_n") is not None and abs(r["release_line_n"]) <= 1500]
    om = sum(over) / len(over) if over else (-(sum(rnd) / len(rnd)) if rnd else -1)
    ctx["rflip"] = -1 if (om > 0) == (not left_arm) else 1
    ctx["vs_squad"] = _vs_squad(bid, _store(opp))
    return ctx


# ── the page ──────────────────────────────────────────────────────────────────────────────────
def page(title, body, hp, *, fields_v="0", snippet="", cards_v=None):
    """`cards_v`: the page carries pitch visuals, drawn by the cards' script (/coach/cards.js, which
    build_coach_site copies from hub_cards.js), and needs the in-page player whether or not it has
    reels of its own, since a picked ball or a table row plays there."""
    import json, os
    from cricket_core import webcharts as wc
    from cricket_core.video import click_guard, inline_player_shell
    here = os.path.dirname(os.path.abspath(__file__))
    css = wc.CSS + "".join(open(os.path.join(here, f), encoding="utf-8").read() for f in ("hub_pack.css", "report_web.css"))
    js = open(os.path.join(here, "report_web.js"), encoding="utf-8").read()
    if cards_v and not snippet:
        snippet = inline_player_shell()
    cards = f"<script src='/coach/cards.js?v={cards_v}'></script>" if cards_v else ""
    return (f"<!doctype html><html lang='en'><head><meta charset='utf-8'>"
            f"<meta name='viewport' content='width=device-width, initial-scale=1'>"
            f"<title>{E(title)}</title>{wc.head_links()}<style>{css}</style>{click_guard() if snippet else ''}</head>"
            f"<body class='hp'><!--hub-bar-->{body}"
            f"<script>window.HP={json.dumps(hp, ensure_ascii=False)};</script>"
            f"<script src='/static/fields.js?v={fields_v}'></script>{cards}<script>{js}</script>{snippet}</body></html>")


def bowler_profiles(bid, raw=None, fmt="Test", level="international", before=None):
    """All batters, then each hand, from one load of the rows. `before` (ISO) cuts the record there,
    inside the loader so the first-class rule counts the cut record (fc_topup.cutting)."""
    import fc_topup
    import profile as PR
    from data_loaders import load_bowler_deliveries
    with fc_topup.cutting(before):
        raw = PR.process_rows(raw if raw is not None else load_bowler_deliveries(bid, fmt=fmt, level=level))
    if before:
        raw = [r for r in raw if (r.get("match_date") or "") < before]
    Ps = {}
    for H, hand in (("All", "All"), ("RHB", "vs RHB"), ("LHB", "vs LHB")):
        P = PR.build_profile(bid, hand=hand, raw=raw, fmt=fmt, level=level)
        if P.get("n_balls"):
            Ps[H] = P
    return Ps


# ── a batter's page ───────────────────────────────────────────────────────────────────────────
# The scopes: all bowling, then each type our attack carries. Our side's types, not every type the
# batter has faced: the page is for planning against them.
# Leg spin since 09-11-2026 (Tom): Root had 570 ODI balls against it and no tab.
# Left-arm wrist spin since 11-12-2026 (the third fault of SCOUTING_PICTURES_PLAN call 9): the list
# had no tab for it, so a series whose attack carries one had nowhere for its notes. The page shows
# the types our squad bowls (`groups=` from build_pack_extras._our_groups), so a series without one
# carries no tab for it.
BAT_GROUPS = (("right_pace", "Right-arm pace"), ("left_pace", "Left-arm pace"), ("off_spin", "Off spin"),
              ("left_orthodox", "Left-arm orthodox"), ("leg_spin", "Leg spin"), ("left_unorthodox", "Left-arm wrist spin"))
_FIVE = ("right_pace", "left_pace", "off_spin", "left_orthodox", "leg_spin")
# A tab needs this many legal balls against the type: build_overview's MIN_BALLS, so every Bowling
# plans card with a plan has a tab (Tom, 09-11-2026). It was 300, which left most of the England
# ODI XI with a right-arm pace tab alone. A type tab's summary leads with its ball count.
MIN_TAB_BALLS = 60
# One-off tabs under the minimum, (player, group, format) (Tom, 09-11-2026): Sam Curran's 57 ODI balls
# of leg spin, which fell under 60 when Saim Ayub's balls were typed per ball.
TAB_EXCEPTIONS = {("4352441", "leg_spin", "ODI")}
_TYPE_GROUP = {"Right Fast": "right_pace", "Right Medium": "right_pace", "Left Fast": "left_pace",
               "Left Medium": "left_pace", "Off Spin": "off_spin", "Left Orthodox": "left_orthodox",
               "Leg Break": "leg_spin", "Left Unorthodox": "left_unorthodox"}
_OR_MIN = 30   # an over or round the wicket row in By bowler type shows from this many balls
_TYPE_WORD = {"Right Fast": "Right-arm fast", "Right Medium": "Right-arm medium", "Left Fast": "Left-arm fast",
              "Left Medium": "Left-arm medium", "Off Spin": "Off spin", "Left Orthodox": "Left-arm orthodox",
              "Leg Break": "Leg spin", "Left Unorthodox": "Left-arm wrist spin"}


def _bpd(d):
    """Balls per dismissal, or None with no dismissal."""
    return d["balls"] / d["outs"] if d.get("outs") else None


def _bat_row(label_html, d):
    return [label_html, _n(d.get("avg"), 1), _n(d.get("sr"), 0), _n(d.get("false_pct"), 0, "%"), _n(_bpd(d), 0),
            f"{d['balls']:,}"]


_BAT_HEADS = ["Average", "Strike rate", "False shots", "BPD", "Balls"]


# a batter's table key -> the ball field the report's ball file carries it in (bat_ball_file)
_DIM_FIELD = {"length_band": "lb", "line_region": "lr", "seam_dir": "sd", "speed_band": "spb", "stroke_family": "sf"}


def _dim_table(dim, key, title, is_spin=False, wbase=None):
    """A dimension of the record as a table, the lowest average (on 40 balls or more) shaded. Each
    row plays its own balls (`wbase` is the scope's own filter: the family on the All tab)."""
    import batting_report as BR
    if not dim:
        return ""
    scored = [i for i, d in enumerate(dim) if d.get("avg") is not None and d["balls"] >= 40]
    hi = min(scored, key=lambda i: dim[i]["avg"]) if scored else None
    rows = [_bat_row(E(_cap(BR._blabel(d["bucket"], key, is_spin))), d) for d in dim]
    fld = _DIM_FIELD.get(key)
    w = [dict(wbase or {}, **{fld: d["bucket"]}) for d in dim] if fld else None
    return table([title] + _BAT_HEADS, rows, hi=hi, w=w)


def _pv_block(src, only, title, of, wk, runs, spin=False, sweeps=False, state=None):
    """One pitch visuals block: hub_cards.js draws it from the page's ball file, `only` picking the
    tab's part ({"g": type}, {"h": hand}, {"all": 1}, or a hand within the whole record). `state`, the
    view it opens on ({"disp": "heat", "meas": "bn"})."""
    import json as _j
    # `wide`: the cards' one-row layout and size (hub_pack.css), so the report matches Scouting and the
    # packs. `data-measures`: the heat map's cells can show BPD, average or false shots as well as the
    # share (Tom, atq 11-12-2026: Line, length and pace drawn as the cards draw)
    return (f"<div class='bw wide pvb' data-src='{E(src)}' data-only='{E(_j.dumps(only))}' data-title='{E(title)}' "
            f"data-of='{E(of)}' data-wk='{E(wk)}' data-runs='{E(runs)}' data-measures='1'" + (" data-spin='1'" if spin else "")
            + (" data-sweeps='1'" if sweeps else "") + (f" data-state='{E(_j.dumps(state))}'" if state else "") + "></div>")


def _pv_sec(sid, blocks):
    """Pitch visuals (Tom, atq 10-12-2026): the cards' pitch map, beehive and wheel, with the
    filters and Watch. Two blocks (a bowler's All tab: one per hand) sit side by side."""
    return sec(sid("pv"), "Pitch visuals", "",
               f"<div class='pvs{' two-pv' if len(blocks) > 1 else ''}'>" + "".join(blocks) + "</div>")


_SHOT_WORD = {"sweep": "Sweep", "reverse": "Reverse sweep", "slog": "Slog sweep", "ramp": "Ramp", "rramp": "Reverse ramp",
              "reverse_ramp": "Reverse ramp"}


def _shot_figs(entry):
    """A batter's sweeps (spin) or ramps (pace) against one type, from build_shot_types.py: the
    cards' own figures, a row a shot (share of balls, runs, strike rate, outs), and false shots
    against slower balls on a pace type."""
    if not entry or not entry.get("balls") or not entry.get("kinds"):
        return ""
    n = entry["balls"]
    rows = []
    for k, v in entry["kinds"].items():
        if not v.get("n"):
            continue
        sr = v["runs"] / v["n"] * 100 if v["n"] else None
        rows.append([E(_SHOT_WORD.get(k, k.replace("_", " ").capitalize())), f"{v['n']:,}", f"{v['n'] / n * 100:.1f}%",
                     f"{v['runs']:,}", _n(sr, 0), str(v.get("outs") or 0)])
    if not rows:
        return ""
    sweeps = any(k in ("sweep", "reverse", "slog") for k in entry["kinds"])
    slow = entry.get("slow")
    note = (f"<p class='note'>False shots v the slower ball: {slow['false_pct']:.0f}% of {slow['balls']:,} balls.</p>"
            if slow and slow.get("balls") else "")
    return (label("Sweeps" if sweeps else "Ramps") + table(["Shot", "Balls", "Share", "Runs", "Strike rate", "Outs"], rows, cls="narrow")
            + f"<p class='note'>Of {n:,} balls against the type.</p>" + note)


def _bat_facts(P, key):
    """The facts block for a batter, each a computed number and what it is of."""
    import batting_report as BR
    out = []
    isg = bool(P.get("is_spin_group"))
    # all bowling: the length and line splits are v pace (or spin); a type's scope is that type
    against = ("v spin" if isg else "v pace") if key == "all" else "v " + dict(BAT_GROUPS)[key].lower()
    dims = P.get("dims") or {}
    avg = P.get("average")
    for k, word in (("length", "length"), ("line", "pitching line")):
        w = BR._worst(dims.get(k) or [])
        if w and avg and w["avg"] < avg * 0.9:
            out.append((f"Lowest by {word}", f"<b>{E(BR._pitch_line(w['bucket']) if k == 'line' else str(w['bucket']).lower())}</b> "
                        f"· average {w['avg']:.1f} over {w['balls']:,} balls ({against}, "
                        f"{avg:.1f} {'overall' if key == 'all' else 'against the type in all'})"))
    mv = [d for d in dims.get("seam") or [] if d["balls"] >= 40 and d.get("avg") is not None]
    if mv:
        out.append(("Movement", " · ".join(f"{E(BR._blabel(d['bucket'], 'seam_dir', isg))} {d['avg']:.1f}" for d in mv)))
    g = P.get("grid_danger")
    if g and g.get("outs"):
        out.append(("Out most often to", f"<b>{E(g['length_band'].lower())} {E(g['line_region'])}</b> · "
                    f"BPD {_bpd(g):.0f}, average {_n(g.get('avg'), 0)}, {g['balls']} balls"))
    dis = P.get("dismissals")
    if dis:
        n = sum(dis.values())
        out.append(("How out", " · ".join(f"{E(k.lower())} {v / n * 100:.0f}%" for k, v in dis.most_common(3))))
    ph = P.get("phase") or {}
    if ph.get("early") and ph.get("set"):
        out.append(("First 30 balls", f"average {_n(ph['early']['avg'], 1)}, BPD {_n(_bpd(ph['early']), 0)} · "
                    f"once set {_n(ph['set']['avg'], 1)}, BPD {_n(_bpd(ph['set']), 0)}"))
    off, leg = _sides(P)
    if off is not None:
        out.append(("Runs by side", f"off side <b>{off:.0f}%</b> · leg side <b>{leg:.0f}%</b>"))
    if key == "all":
        # the By bowler type table's own types and figures, so both name the same lowest average (Tom,
        # 12-12-2026). Fast against medium came from the coded style, uncorrected on the batting side.
        from batter_profile import _split_stats
        vd = []
        for g, word in BAT_GROUPS:
            d = _split_stats([r for r in P["raw"] if _TYPE_GROUP.get(r.get("bowler_type_simple")) == g])
            if d["balls"] >= 300 and d.get("avg"):
                vd.append((word, d))
        if len(vd) >= 2:
            lo, hi_ = min(vd, key=lambda tv: tv[1]["avg"]), max(vd, key=lambda tv: tv[1]["avg"])
            out.append(("By bowler type", f"lowest {E(lo[0].lower())} {lo[1]['avg']:.1f} · "
                        f"highest {E(hi_[0].lower())} {hi_[1]['avg']:.1f} (300 balls or more)"))
    return out


def _bat_pct(fp):
    """Batting fingerprint strips. A false-shot row is better low, which the note says."""
    rows = [dict(f, label=f["label"].replace("False-shot %", "False shots").replace("False % vs", "False shots v"))
            for f in fp or []]
    return pct_rows(rows)


def _bat_wicket_pics(P, defs, key):
    from cricket_core import cricviz as cv
    outs = [dict(r, striker_dismissed="1") for r in P["raw"] if r.get("is_legal") and (r.get("is_out") or r.get("is_wicket"))]
    if len(outs) < 5:
        return "<p class='note'>Too few dismissals to draw.</p>", len(outs)
    lhb = bool(P.get("is_lhb"))
    bands = {"bands": cv.SPIN_BANDS} if P.get("is_spin_group") else {}
    pm = cv.pitch_map(outs, lhb=lhb, metrics=False, **bands)
    bh = cv.beehive(outs, lhb=lhb)
    return f"<div class='pics2'>{defs.use(key + '-opm', pm, 'pm')}{defs.use(key + '-obh', bh, 'bh')}</div>", len(outs)


def _bat_wheel(P, defs, key):
    """Runs by fielding area (the packs' zones wheel) with the CricViz spider beside it on a toggle."""
    from cricket_core import charts, cricviz as cv
    from build_hub_packs import _zones_svg
    lhb = bool(P.get("is_lhb"))
    rows = [r for r in P["raw"] if r.get("is_legal")]
    zones = {}
    for r in rows:
        runs = r.get("bat_score_n") or 0
        if runs:
            k = charts.wagon_sector(r, lhb)
            if k:
                zones[k] = zones.get(k, 0) + runs
    if not zones:
        return ""
    spider = cv.wagon_wheel([r for r in rows if (r.get("bat_score_n") or 0) > 0], lhb=lhb)
    side = "left" if not lhb else "right"
    return (panes(["Zones", "Every scoring shot"],
                  [f"<div class='wheelbox'>{_zones_svg(zones, lhb)}</div>",
                   f"<div class='wheelbox'>{defs.use(key + '-spider', spider)}</div>"], "Runs")
            + f"<p class='note' style='text-align:center'>{int(sum(zones.values())):,} runs · off side on the {side}</p>")


def _attacked(pid, name):
    try:
        from attack_cards import card_for
        card = card_for(pid, name)
        return card if card and card.get("series") else None
    except Exception:
        return None


def _store(opp):
    """The series' match-up store, chosen by name. Not the first store that mentions the player:
    a South Africa batter is in both the ODI store (matchup_store_south_africa) and the Test one,
    and the ODI one sorts first (12-10-2026)."""
    import json as _j
    import os
    if not opp:
        return None
    try:
        from cricket_core.config import project_path
        p = os.path.join(project_path("matchupmodel"), "data", f"matchup_store_{opp}.json")
        return _j.load(open(p, encoding="utf-8")) if os.path.exists(p) else None
    except Exception:
        return None


def _sim_options(pid, store):
    """Our bowlers against this batter, best first."""
    cells = [c for c in (store or {}).get("they_bat", []) if c["batter_id"] == str(pid) and c["sim_avg"] is not None]
    return sorted(cells, key=lambda c: c["sim_avg"])


def _vs_squad(bid, store):
    """Our frontline batters against this bowler, exceptions only, gated as the A4 report gates
    them (report._vs_squad_ctx): medium or high confidence and well clear of the median."""
    import json as _j
    import os
    roles_p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "players.json")
    roles = ({k: r.get("role") for k, r in _j.load(open(roles_p, encoding="utf-8")).items()}
             if os.path.exists(roles_p) else {})
    cells = [c for c in (store or {}).get("we_bat", []) if c["bowler_id"] == str(bid) and c["sim_avg"] is not None
             and roles.get(c["batter_id"]) != "Bowler"]
    if not cells:
        return None
    solid = [c for c in cells if c["confidence"] in ("Med", "High")]
    med = sorted(c["sim_avg"] for c in cells)[len(cells) // 2]
    threats = sorted([c for c in solid if c["sim_avg"] <= 0.75 * med], key=lambda c: c["sim_avg"])[:3]
    targets = sorted([c for c in solid if c["sim_avg"] >= 1.3 * med], key=lambda c: -c["sim_avg"])[:3]
    if not (threats or targets):
        return None
    return {"threats": [(c["batter"], c["bat_hand"], c["sim_avg"], c.get("top_dismissal", "")) for c in threats],
            "targets": [(c["batter"], c["bat_hand"], c["sim_avg"]) for c in targets]}


def _bat_fields(pid, rows_by_group, group, title, hand, fmt="Test", always=False):
    """`always`: draw the box with no estimate in it too, so the coaches' fields against the type
    show (and "No field yet." where there are none)."""
    import json as _j
    row = rows_by_group.get(group) or {}
    opts = [{"slot": "", "name": _FIELD_NAME.get(f["label"], f["label"]),
             "fielders": [{"angle": p["angle"], "radius": p["radius"]} for p in f["fielders"]], "spare": f.get("spare")}
            for f in row.get("fields") or [] if f.get("fielders") and "alternative" not in f["label"]]
    if not opts and fmt != "Test":
        from build_hub_packs import _batter_field_opts  # white-ball: the packs' GPS fields, in their planner slots
        opts = _batter_field_opts(row, fmt, group, hand)
    if not opts and not always:
        return ""
    data = _j.dumps(opts, ensure_ascii=False, separators=(",", ":"))
    return (f"<div class='fb' data-fb='{E(str(pid))}' data-kind='batter' data-hand='{hand}' "
            f"data-pack='{E(group)}' data-opts='{E(data)}'>{label(title)}<div class='fbody'></div></div>")


# ── a batter: Tom's 16-10-2026 read of the England pages ─────────────────────────────────────────
# Facts as tiles across the page, not a list down its left; each reel beside the numbers it shows
# rather than a Vision section at the end; the scoring split by side only (no shot types — "off the
# hook" against spin made no sense); and three questions answered from the record: is hitting the
# stumps worth more, which length and line, and how they go against the slower ball.
_OFF_SECTORS = {"Third Man", "Cover Point", "Cover", "Mid-Off"}


def fact_tiles(rows, title="The facts"):
    rows = [(k, v) for k, v in rows if v]
    if not rows:
        return ""
    return (f"<div class='fx'><div class='lbl'>{E(title)}</div><div class='ftiles'>"
            + "".join(f"<div class='ft'><div class='k'>{E(k)}</div><div class='v'>{v}</div></div>" for k, v in rows)
            + "</div></div>")


def _reels(clips, keys, used=None):
    """Reel buttons for these clip keys, in a row under the numbers they show."""
    out = []
    for k in keys:
        v = (clips or {}).get(k) or {}
        if v.get("items"):
            t = str(v.get("title") or k)
            t = t.capitalize() if t.istitle() and " " in t else t
            out.append(f"<a class='vlink rl' data-pl='{E(k)}' data-n='{len(v['items'])}' href='#'>{E(t)}</a>")
            if used is not None:
                used.add(k)
    return f"<div class='reels inline'>{''.join(out)}</div>" if out else ""


def _sides(P):
    """Runs to the off side and the leg side, from the same eight areas the wheel draws."""
    from cricket_core import charts
    lhb = bool(P.get("is_lhb"))
    off = leg = 0.0
    for r in P["raw"]:
        runs = r.get("bat_score_n") or 0
        if r.get("is_legal") and runs:
            k = charts.wagon_sector(r, lhb)
            if k:
                if k in _OFF_SECTORS:
                    off += runs
                else:
                    leg += runs
    tot = off + leg
    return (off / tot * 100, leg / tot * 100) if tot else (None, None)


def _hits_stumps(r):
    """Would this ball have hit the stumps: through the stumps' width (plus the ball) and under the
    bails, from the tracked line and height at the stumps. None when the ball was not tracked."""
    line, height = r.get("at_stumps_line_m"), r.get("at_stumps_height_m")
    if line is None or height is None or height <= 0 or height > 2.5 or abs(line) > 3:
        return None
    return abs(line) <= 0.15 and height <= 0.75


_SPEED_REF = {}
_SPEED_WORD = {"Test": "first-class", "ODI": "one-day", "T20": "T20", "T20I": "T20"}


def _off_pace(fmt):
    """{bowler_id: the speed below which a ball is well off their stock pace}, for this format."""
    if fmt in _SPEED_REF:
        return _SPEED_REF[fmt]
    import csv
    import os
    from cricket_core.config import project_path
    want = {"Test": "multi-day", "ODI": "one-day", "T20": "T20", "T20I": "T20"}.get(fmt, "multi-day")
    p = os.path.join(project_path("referencebuilder"), "data", "bowler_speed_profile_by_format.csv")
    out = {}
    if os.path.exists(p):
        for row in csv.DictReader(open(p, encoding="utf-8")):
            if row.get("format") == want and row.get("off_pace_kph"):
                try:
                    out[str(row["bowler_id"])] = float(row["off_pace_kph"])
                except ValueError:
                    pass
    _SPEED_REF[fmt] = out
    return out


def _line_length(key, P, ctx, isg, against):
    """Is hitting the stumps worth more, which length and line, and the slower ball — each from the
    record against this scope's bowling (pace for the all-bowling page, spin for a spin type)."""
    from batter_profile import _split_stats
    legal = [r for r in P["raw"] if r.get("is_legal")]
    rows = [r for r in legal if bool(r.get("vs_pace")) != isg] if key == "all" else legal
    blocks, grid = [], ""
    # the stumps: on the all-bowling page pace and spin both, since a batter bowled or LBW to one
    # and never the other is the point (Duckett's six in ODIs all came from spin)
    sets = ([("pace", [r for r in legal if r.get("vs_pace")]), ("spin", [r for r in legal if not r.get("vs_pace")])]
            if key == "all" else [(against, rows)])
    trs, his, notes, ws = [], [], [], []
    for word, rs in sets:
        hit = [r for r in rs if _hits_stumps(r) is True]
        miss = [r for r in rs if _hits_stumps(r) is False]
        tracked = len(hit) + len(miss)
        if tracked < 120 or len(hit) < 30:
            continue
        a, b = _split_stats(hit), _split_stats(miss)
        bm = sum(1 for r in hit if r.get("is_out") and r.get("how_out") in ("Bowled", "LBW"))
        pre = f"{_cap(word)} · " if key == "all" else ""
        if (_bpd(a) or 1e9) < (_bpd(b) or 1e9):
            his.append(len(trs))
        elif _bpd(b):
            his.append(len(trs) + 1)
        trs += [_bat_row(f"{pre}hitting", a), _bat_row(f"{pre}missing", b)]
        fam = {"fm": "p" if word == "pace" else "s"} if key == "all" else {}
        ws += [dict(fam, hs="y"), dict(fam, hs="n")]
        outs = (f"{bm} of the {a['outs']} dismissals off them bowled or LBW" if a["outs"]
                else "no dismissals off them")
        notes.append(f"v {word}, {len(hit) / tracked * 100:.0f}% of {tracked:,} tracked balls were hitting the stumps, {outs}")
    if trs:
        # the stumps chart went (Tom, atq 11-12-2026): the beehive in Pitch visuals draws these balls,
        # and its Heat map shows BPD, average or false shots by where they passed the stumps
        blocks.append(label("Hitting the stumps") + table(["Stumps"] + _BAT_HEADS, trs, hi=his, w=ws)
                      + f"<p class='note'>{'. '.join(_cap(n) for n in notes)}. Hitting = through the stumps' width and under the bails "
                        "at the stumps, from ball tracking. The shaded row in each pair has the lower BPD.</p>")
    # length x pitching line
    lengths = [d["bucket"] for d in (P.get("dims") or {}).get("length") or []]
    lines = [d["bucket"] for d in (P.get("dims") or {}).get("line") or []]
    if key != "all":
        lengths = lengths or sorted({r.get("length_band") for r in rows if r.get("length_band")})
    cells = {}
    for r in rows:
        lb, lr = r.get("length_band"), r.get("line_region")
        if lb in lengths and lr in lines:
            cells.setdefault((lb, lr), []).append(r)
    stats = {k: _split_stats(v) for k, v in cells.items()}
    good = {k: s for k, s in stats.items() if s["balls"] >= 20}
    if len(good) >= 4:
        import batting_report as BR
        low = min((k for k, s in good.items() if s["outs"] >= 2), key=lambda k: _bpd(good[k]), default=None)
        head = "<tr><th></th>" + "".join(f"<th>{E(_cap(str(BR._blabel(l, 'line_region', isg))))}</th>" for l in lines) + "</tr>"
        body = ""
        for lb in lengths:
            tds = ""
            for lr in lines:
                s = good.get((lb, lr))
                if not s:
                    tds += "<td class='thin'>–</td>"
                    continue
                cls = " class='hi'" if (lb, lr) == low else ""
                sub = f"avg {_n(s.get('avg'), 0)} · {s['balls']} balls" if s["outs"] else f"{s['balls']} balls"
                tds += f"<td{cls}><b>{f'BPD {_bpd(s):.0f}' if s['outs'] else 'no outs'}</b><small>{sub}</small></td>"
            body += f"<tr><th>{E(_cap(str(BR._blabel(lb, 'length_band', isg)).lower()))}</th>{tds}</tr>"
        # the BPD map went (Tom, atq 11-12-2026): Pitch visuals' pitch map in Heat map shows BPD, average
        # or false shots for each cell, drawn as Scouting and the packs draw it
        grid = (label(f"By length and pitching line · v {against}")
                + f"<div class='tw'><table class='t grid'><thead>{head}</thead><tbody>{body}</tbody></table></div>"
                + "<p class='note'>BPD (balls per dismissal), then the average and the balls, on 20 balls or more. "
                  "The shaded cell has the lowest BPD on two dismissals or more. The pitch map in Pitch visuals, in Heat "
                  "map, shows BPD, average or false shots for each cell on its own length bands.</p>")
    # pace bands and the slower ball (call 5: 140 km/h and faster, under 130, the slower ball). They
    # replace the two-row slower-ball table: a slower ball is its own row and in no speed band
    if not isg:
        sped = [r for r in rows if r.get("ball_speed_n")]
        grp = {c: [r for r in rows if _pace_band(r) == c] for _l, c in _PACE_BANDS}
        prs, pws = [], []
        for lab, c in _PACE_BANDS:
            if len(grp[c]) >= 25:
                prs.append((lab, _split_stats(grp[c])))
                pws.append({"pb": c})
        if len(prs) >= 2:
            low = [(_bpd(d), i) for i, (_l, d) in enumerate(prs) if d["outs"] >= 2]
            nslow = len(grp["x"])
            blocks.append(label(f"Pace bands · v {against}") + table(
                ["Speed"] + _BAT_HEADS, [_bat_row(lab, d) for lab, d in prs], hi=min(low)[1] if low else None, w=pws)
                + f"<p class='note'>Speeds from ball tracking, on {len(sped):,} of the {len(rows):,} balls. A slower ball is "
                  f"one the coders marked as a variation (slower ball, off or leg cutter, back of the hand, knuckle ball), "
                  f"as on the cards' False v slower ball: {nslow:,} balls, in no speed band"
                  + ("" if len(grp["x"]) >= 25 else ", and too few for a row of their own (25)")
                  + ". The shaded row has the lowest BPD on two dismissals or more. A row plays its balls.</p>")
    # the stumps and the slower ball down the left, the length-by-line grid on the right
    if not (blocks or grid):
        return ""
    if not (blocks and grid):
        return "".join(blocks) + grid
    return f"<div class='two'><div class='col'>{''.join(blocks)}</div><div class='col'>{grid}</div></div>"


# ── the deep dive's new sections (SCOUTING_PICTURES_PLAN calls 5 and 6, placed by call 4 of 11-12) ──
_NAMES = {}


def _names(players=(), teams=()):
    """A lookup of display names for player and team ids, one query each, kept for the process."""
    want = {"p": sorted({str(i) for i in players if str(i).isdigit()} - {i for k, i in _NAMES if k == "p"}),
            "t": sorted({str(i) for i in teams if str(i).isdigit()} - {i for k, i in _NAMES if k == "t"})}
    if want["p"] or want["t"]:
        from cricket_core.warehouse import run_query, set_conn_cursor
        from config import DATA_SCHEMA
        conn, cur = set_conn_cursor()
        try:
            for kind, tab, col, nm in (("p", "Players", "player_id", "name"), ("t", "Teams", "team_id", "team_name")):
                ids = want[kind]
                for i in range(0, len(ids), 300):
                    part = ",".join(f"'{x}'" for x in ids[i:i + 300])
                    for r in run_query(f"SELECT [{col}] AS i, [{nm}] AS n FROM [{DATA_SCHEMA}].[{tab}] WHERE [{col}] IN ({part})",
                                       conn, cur):
                        _NAMES[(kind, str(r["i"]))] = person(r["n"]) if kind == "p" else team_word(r["n"])
                for x in ids:
                    _NAMES.setdefault((kind, x), "")
        finally:
            conn.close()
    return lambda kind, i: _NAMES.get((kind, str(i)), "")


def _two_years_before(iso):
    """The day two years before an ISO date (28 February for a 29 February)."""
    import datetime as dt
    d = dt.date.fromisoformat(str(iso)[:10])
    try:
        return d.replace(year=d.year - 2).isoformat()
    except ValueError:
        return d.replace(year=d.year - 2, day=28).isoformat()


def _z_prop(a, n1, b, n2):
    """Two proportions a/n1 and b/n2: the gap over its standard error, pooled."""
    if not n1 or not n2:
        return 0.0
    p = (a + b) / (n1 + n2)
    se = math.sqrt(p * (1 - p) * (1 / n1 + 1 / n2)) if 0 < p < 1 else 0
    return (a / n1 - b / n2) / se if se else 0.0


def _z_mean(x, y):
    """Two samples' means: the gap over its standard error (Welch)."""
    if len(x) < 2 or len(y) < 2:
        return 0.0
    import statistics as st
    se = math.sqrt(st.variance(x) / len(x) + st.variance(y) / len(y))
    return (st.fmean(x) - st.fmean(y)) / se if se else 0.0


_CHANCE = 2.0           # a change is listed when it is more than twice the variation the samples alone give


def _recent_lines(P, last):
    """The last two years of the record against the rest of it, a line only where the gap is larger
    than chance (SCOUTING_PICTURES_PLAN call 5): strike rate, balls per dismissal, false shots."""
    from batter_profile import _split_stats
    if not last:
        return ""
    cut = _two_years_before(last)
    rec = [r for r in P["raw"] if str(r.get("match_date") or "") >= cut]
    old = [r for r in P["raw"] if str(r.get("match_date") or "") < cut]
    a, b = _split_stats(rec), _split_stats(old)
    head = label(f"The last two years against the rest of the record · from {_day(cut)}")
    if a["balls"] < 120 or b["balls"] < 120:
        return "" if not a["balls"] else head + (
            f"<p class='note'>{a['balls']:,} balls in the last two years and {b['balls']:,} before, too few to set one "
            "against the other.</p>")
    lines = []
    z = _z_mean([r["runs"] for r in rec if r["is_legal"]], [r["runs"] for r in old if r["is_legal"]])
    if abs(z) >= _CHANCE and a.get("sr") and b.get("sr"):
        lines.append(f"Strike rate {a['sr']:.0f} in the last two years against {b['sr']:.0f} before.")
    z = _z_prop(a["outs"], a["balls"], b["outs"], b["balls"])
    if abs(z) >= _CHANCE and a["outs"] and b["outs"]:
        lines.append(f"Out every {_bpd(a):.0f} balls in the last two years against every {_bpd(b):.0f} before.")
    fa = sum(1 for r in rec if r.get("has_shot_q") and r.get("is_false_shot"))
    fb = sum(1 for r in old if r.get("has_shot_q") and r.get("is_false_shot"))
    z = _z_prop(fa, a["n_shotq"], fb, b["n_shotq"])
    if abs(z) >= _CHANCE and a.get("false_pct") is not None and b.get("false_pct") is not None:
        lines.append(f"False shots on {a['false_pct']:.0f}% of balls in the last two years against {b['false_pct']:.0f}% before.")
    if not lines:
        lines = [f"No change in strike rate, balls per dismissal or false shots too large to be chance, on {a['balls']:,} balls "
                 f"in the last two years against {b['balls']:,} before."]
    tab = table(["", "Average", "Strike rate", "False shots", "BPD", "Balls"],
                [_bat_row("Last two years", a), _bat_row("Before", b)])
    return (head + "".join(f"<p class='lead'>{E(t)}</p>" for t in lines) + tab
            + "<p class='note'>A change is written out only when the gap is more than twice what the luck of the two samples "
              "would give.</p>")


def _early_set(P):
    """The first 30 balls of an innings against the rest. A ball's place counts every ball faced in
    that innings, whatever the bowling, so a type tab splits that type's balls inside and after them."""
    from batter_profile import EARLY_BALLS, _split_stats
    a = _split_stats([r for r in P["raw"] if r.get("is_early")])
    b = _split_stats([r for r in P["raw"] if r.get("is_early") is False])
    if a["balls"] < 60 or b["balls"] < 60:
        return ""
    lo = 0 if (_bpd(a) or 1e9) < (_bpd(b) or 1e9) else 1
    outs = a["outs"] + b["outs"]
    note = f"{a['outs']} of the {outs} dismissals came in the first {EARLY_BALLS} balls of an innings. " if outs else ""
    return (label(f"Early in the innings and set · the first {EARLY_BALLS} balls against the rest")
            + table([""] + _BAT_HEADS, [_bat_row(f"First {EARLY_BALLS} balls", a), _bat_row(f"After {EARLY_BALLS} balls", b)],
                    hi=lo, w=[{"bi": [1, EARLY_BALLS]}, {"bi": [EARLY_BALLS + 1, 100000]}])
            + f"<p class='note'>{note}A ball's place counts every ball faced in that innings. The shaded row has the lower "
              "BPD.</p>")


def _dismissal_key(r):
    """A dismissal's key in the ball file: a batter is out at most once an innings."""
    return f"{r.get('match_id')}.{r.get('match_innings')}"


def _innings_scores(Pb):
    """{(match, innings): (runs, balls)} over every ball the page holds, for the dismissal log."""
    seen, out = set(), {}
    for P in [Pb.get("All")] + [Pb.get(g) for g, _l in BAT_GROUPS] + list((Pb.get("_thin") or {}).values()):
        for r in (P or {}).get("raw") or []:
            if id(r) in seen:
                continue
            seen.add(id(r))
            k = (r.get("match_id"), r.get("match_innings"))
            runs, balls = out.get(k, (0, 0))
            out[k] = (runs + (r.get("runs") or 0), balls + (1 if r.get("is_legal") else 0))
    return out


def _dismissal_log(P, Pb, ctx):
    """Every dismissal in this scope, newest first, each row playing its own ball."""
    import batting_report as BR
    from cricket_core.lookups import country_code, BOWLER_TYPE_OVERRIDE
    outs = sorted((r for r in P["raw"] if r.get("is_out")),
                  key=lambda r: (str(r.get("match_date") or ""), str(r.get("match_innings") or "")), reverse=True)
    if not outs:
        return ""
    nm = _names([r.get("bowler_id") for r in outs], [r.get("team_bowling_id") for r in outs])
    inn = ctx.setdefault("_innings", _innings_scores(Pb))
    rows, ws = [], []
    for r in outs:
        team = nm("t", r.get("team_bowling_id"))
        who = nm("p", r.get("bowler_id")) or "–"
        # the bowler's type as their own report names it: the coded style, with the corrections list
        bt = BOWLER_TYPE_OVERRIDE.get(str(r.get("bowler_id"))) or r.get("bowler_type_simple")
        typ = _TYPE_WORD.get(bt, "")
        lb, lr = r.get("length_band"), r.get("line_region")
        ball = (_cap(f"{BR._blabel(lb, 'length_band', bool(r.get('vs_spin')))} {lr}".lower()) if lb and lr else "–")
        sp = r.get("ball_speed_n")
        runs, faced = inn.get((r.get("match_id"), r.get("match_innings")), (None, None))
        fc = " · first-class" if r.get("fc") == "1" else ""
        cp = str(r.get("catch_position") or "")
        cp = "" if cp in ("None", "nan") or r.get("how_out") != "Caught" else _cap(
            {"Keeper": "the keeper"}.get(cp, cp.replace("Slip: ", "").replace(": regulation", "").lower()
                                     + (" slip" if cp.startswith("Slip") else "")))
        rows.append([f"{_day(r.get('match_date'))}<small class='sub'>{E((country_code(team) if team else '') + fc)}</small>",
                     f"{E(who)}<small class='sub'>{E(typ)}</small>",
                     E(r.get("how_out") or "–") + (f"<small class='sub'>{E(cp)}</small>" if cp else ""),
                     f"<span class='wr'>{E(ball)}</span>" + (f"<small class='sub'>{sp:.0f} km/h</small>" if sp and r.get("vs_pace") else ""),
                     E(_cap((r.get("stroke_txt") or "–").lower())),
                     f"{runs:.0f} ({faced})" if runs is not None else "–"])
        ws.append({"mi": _dismissal_key(r)})
    n = len(outs)
    return (label(f"Every dismissal · {n}, newest first")
            + f"<div class='scr'>{table(['Date', 'Bowler', 'How out', 'Ball', 'Shot', 'Score (balls)'], rows, cls='log', w=ws)}</div>"
            + "<p class='note'>Score is the innings' runs and balls faced. The play mark on a row plays that dismissal.</p>")


_SHOT_ORDER = ("Leave", "Defend", "Drive", "Cut", "Pull/Hook", "Work/Nudge", "Sweep", "Slog", "Ramp/Scoop")
_SHOT_WORD = {"Pull/Hook": "Pull or hook", "Work/Nudge": "Work or nudge", "Ramp/Scoop": "Ramp or scoop"}
_LEAVES = {"Leave", "No Shot", "Padded"}
_DEFENDS = {"Forward defence", "Backward defence"}


def _shot_group(r):
    """The shot a ball was played with: the stroke family, or a leave or a defensive stroke, which
    carry no family."""
    f = r.get("stroke_family")
    if f:
        return f
    t = r.get("stroke_txt")
    return "Leave" if t in _LEAVES else "Defend" if t in _DEFENDS else None


def _shot_by_length(key, P, isg, wbase, against):
    """What they play at each length: the share of that length's balls played with each shot.
    Each cell plays its own balls."""
    import json
    import batting_report as BR
    from batter_profile import _ORDER
    legal = [r for r in P["raw"] if r.get("is_legal") and r.get("length_band") and _shot_group(r)]
    rows = [r for r in legal if bool(r.get("vs_pace")) != isg] if key == "all" else legal
    if len(rows) < 120:
        return ""
    lengths = [lb for lb in _ORDER["length_band"] if sum(1 for r in rows if r["length_band"] == lb) >= 40]
    tot = {c: sum(1 for r in rows if _shot_group(r) == c) for c in _SHOT_ORDER}
    cols = [c for c in _SHOT_ORDER if tot[c] / len(rows) >= 0.02]
    if len(lengths) < 2 or len(cols) < 2:
        return ""
    head = "<tr><th></th>" + "".join(f"<th>{E(_SHOT_WORD.get(c, c))}</th>" for c in cols) + "</tr>"
    body = ""
    for lb in lengths:
        at = [r for r in rows if r["length_band"] == lb]
        tds = ""
        for c in cols:
            sub = [r for r in at if _shot_group(r) == c]
            if not sub:
                tds += "<td class='thin'>–</td>"
                continue
            pct = len(sub) / len(at) * 100
            outs = sum(1 for r in sub if r.get("is_out"))
            f = E(json.dumps(dict(wbase, lb=lb, sf=c), ensure_ascii=False))
            tds += (f"<td data-w='{f}' style='--s:{min(pct / 50, 1):.2f}'><b>{'under 1' if pct < 0.5 else f'{pct:.0f}'}%</b>"
                    + (f"<small>{outs} out</small>" if outs else "") + "</td>")
        body += (f"<tr><th>{E(_cap(str(BR._blabel(lb, 'length_band', isg)).lower()))}<small>{len(at):,} balls</small></th>"
                 f"{tds}</tr>")
    return (label(f"Shot by length · v {against}")
            + f"<div class='tw'><table class='t grid mx'><thead>{head}</thead><tbody>{body}</tbody></table></div>"
            + "<p class='note'>Each row is the share of balls at that length played with each shot, on balls with a recorded "
              "length and shot, and the dismissals off it. A cell plays its own balls.</p>")


def _pace_band(r):
    """A ball from pace in its speed band: f 140 km/h and faster, m 130 to 139, s under 130, x a slower
    ball, None without a speed. A slower ball is a coded variation (build_shot_types.SLOWER), the
    definition behind the cards' False v slower ball, which links here, and is in no speed band."""
    from build_shot_types import SLOWER
    if not r.get("vs_pace"):
        return None
    if str(r.get("ball_movement_id")) in SLOWER:
        return "x"
    sp = r.get("ball_speed_n")
    if not sp:
        return None
    return "f" if sp >= 140 else "m" if sp >= 130 else "s"


_PACE_BANDS = (("140 km/h and faster", "f"), ("130 to 139 km/h", "m"), ("Under 130 km/h", "s"), ("Slower balls", "x"))


# ── a bowler's new sections ──
def _bowl_rows(Ps):
    """Every ball the page holds, once (the All tab's and each hand tab's)."""
    seen, rows = set(), []
    for H in ("All", "RHB", "LHB"):
        for r in (Ps.get(H) or {}).get("df") or []:
            if id(r) not in seen:
                seen.add(id(r))
                rows.append(r)
    return rows


def _ball_key(r):
    return f"{r.get('match_id')}.{r.get('match_innings')}.{r.get('over')}.{r.get('ball_in_over')}"


def _length_zone(r, NZ):
    from cricket_core.charts import is_tracked_length
    v = r.get("pitch_length_m")
    if v is None or not is_tracked_length(v):
        return None
    return next((lbl for a, b, lbl in NZ if a <= v < b), None)


def _seq(Ps):
    """The set-up pairs (a wicket ball and the ball before it in the over, to the same batter) and the
    balls after a boundary, from every ball the page holds: an over is bowled to whoever is on strike."""
    import profile as PR
    NZ = PR.LENGTH_ZONES_PACE if Ps["All"].get("is_pace") else PR.LENGTH_ZONES_SPIN
    pairs, after, first, other = [], [], [], []
    for over in PR._build_overs(_bowl_rows(Ps)):
        for i, cur in enumerate(over):
            prev = over[i - 1] if i else None
            if cur.get("is_wicket"):
                if prev is None:
                    first.append(cur)
                elif str(prev.get("striker_id")) != str(cur.get("striker_id")):
                    other.append(cur)
                else:
                    pairs.append((prev, cur))
            if prev is not None and (prev.get("bat_score_n") or 0) in (4.0, 6.0):
                after.append((prev, cur))
    tags = {}
    for prev, cur in pairs:
        k, z = _ball_key(cur), _length_zone(prev, NZ)
        for r in (prev, cur):
            tags.setdefault(id(r), {}).update({"su": k, "sz": z})
    for _b, cur in after:
        tags.setdefault(id(cur), {})["ab"] = 1
    return {"pairs": pairs, "after": after, "first": first, "other": other, "tags": tags, "NZ": NZ}


_ZONE_WORD = {"Yorker/Full": "Yorker or very full", "Full": "Full", "Good Length": "Good length",
              "Back of Length": "Back of a length", "Short": "Short"}


def _zone_label(lab, NZ):
    """A length zone as a table label with its metres: 'Good length<small>6-9 m</small>'."""
    a, b = next(((a, b) for a, b, l in NZ if l == lab), (None, None))
    m = f"<small class='sub'>{a:g}-{b:g} m</small>" if a is not None else ""
    return E(_ZONE_WORD.get(lab, lab)) + " " + m


def _in_hand(r, key):
    return key == "all" or bool(r.get("is_lhb")) == (key == "lhb")


def _ball_words(r, NZ, LZ):
    """'Back of a length pitching in line · 138' for a ball, '–' untracked."""
    z = _length_zone(r, NZ)
    x = r.get("pitch_line_m")
    ln = next((lbl for a, b, lbl in LZ if a <= x < b), None) if x is not None else None
    sp = r.get("ball_speed_n")
    w = _zone(z, ln) if z and ln else (_len_word(z) if z else "–")
    return E(w) + (f"<small class='sub'>{sp:.0f} km/h</small>" if sp else "")


def _setup_sec(P, seq, key):
    """The set-up: the ball before each wicket ball, as a pair with its clips (call 6, under Threat)."""
    import statistics as st
    import profile as PR
    from cricket_core.charts import is_tracked_length
    pairs = [p for p in seq["pairs"] if _in_hand(p[1], key)]
    nw = sum(1 for r in P["df"] if r.get("is_wicket"))
    if len(pairs) < 8:
        return ""
    first = sum(1 for r in seq["first"] if _in_hand(r, key))
    other = sum(1 for r in seq["other"] if _in_hand(r, key))
    lines = [f"{len(pairs)} of the {nw} wickets had a ball before them in the over to the same batter. "
             f"{first} came first ball of an over and {other} after a ball to the other batter."]
    tr = [(p, c) for p, c in pairs if is_tracked_length(p.get("pitch_length_m")) and is_tracked_length(c.get("pitch_length_m"))]
    if len(tr) >= 12:
        dl = st.median(c["pitch_length_m"] - p["pitch_length_m"] for p, c in tr)
        sv = [c["ball_speed_n"] - p["ball_speed_n"] for p, c in tr if c.get("ball_speed_n") and p.get("ball_speed_n")]
        dv = st.median(sv) if len(sv) >= 12 else None
        same_l, same_p = abs(dl) < 0.25, dv is None or abs(dv) < 2
        lw = f"{abs(dl) * 100:.0f} cm {'fuller' if dl < 0 else 'shorter'}"
        pw = f"{abs(dv):.0f} km/h {'quicker' if (dv or 0) > 0 else 'slower'}" if dv is not None else ""
        if same_l and same_p:
            txt = "the same length" + (" and pace" if dv is not None else "") + " as the ball before it"
        elif same_l:
            txt = f"the same length as the ball before it, {pw}"
        elif same_p:
            txt = f"{lw} than the ball before it" + (", at the same pace" if dv is not None else "")
        else:
            txt = f"{lw} and {pw} than the ball before it"
        lines.append(f"Typically the wicket ball was {txt} (the median of {len(tr)} pairs with both lengths tracked).")
    NZ = seq["NZ"]
    allz = [z for z in (_length_zone(r, NZ) for r in P["df"] if r.get("is_legal")) if z]
    prevz = [z for z in (_length_zone(p, NZ) for p, _c in pairs) if z]
    rows, ws, gaps = [], [], []
    for _a, _b, lab in NZ:
        k = prevz.count(lab)
        if not k and not allz.count(lab):
            continue
        sp, sa = k / len(prevz) * 100 if prevz else 0, allz.count(lab) / len(allz) * 100 if allz else 0
        gaps.append((sp - sa if k >= 5 else -1e9, len(rows)))
        rows.append([_zone_label(lab, NZ), str(k), f"{sp:.0f}%", f"{sa:.0f}%"])
        ws.append({"sz": lab})
    best = max(gaps)[1] if gaps and max(gaps)[0] > 0 else None
    LZ = PR.build_line_zones()
    nm = _names([c.get("striker_id") for _p, c in pairs])
    log = sorted(pairs, key=lambda pc: (str(pc[1].get("match_date") or ""), _ball_key(pc[1])), reverse=True)
    lrows = [[f"{_day(c.get('match_date'))}<small class='sub'>{E(nm('p', c.get('striker_id')) or '–')}</small>",
              _ball_words(p, NZ, LZ), _ball_words(c, NZ, LZ) + f"<small class='sub'>{E(c.get('how_out') or '')}</small>"]
             for p, c in log]
    # the lines across the page, then the length table and the pairs side by side, so neither column
    # leaves a gap under it (Tom, 12-12-2026)
    return (label("The set-up · the ball before the wicket ball")
            + "".join(f"<p class='lead'>{E(t)}</p>" for t in lines)
            + "<div class='two'><div class='col'>"
            + (table(["Ball before, length", "Wickets after it", "Of the pairs", "Of all balls"], rows, hi=best, w=ws)
               + "<p class='note'>The ball before each wicket ball by its length, against how often the bowler pitches there. "
                 "The shaded row is the length most over-used before a wicket, on five pairs or more. A row plays its pairs.</p>"
               if prevz else "")
            + f"</div><div class='col'>{label(f'Every pair · {len(log)}, newest first')}"
            + f"<div class='scr short'>{table(['Date and batter', 'Ball before', 'Wicket ball'], lrows, cls='log txt', w=[{'su': _ball_key(c)} for _p, c in log])}</div>"
            + "<p class='note'>The play mark on a row plays the ball before, then the wicket ball.</p></div></div>")


_AGES = (("Overs 1-10", 1, 10), ("Overs 11-30", 11, 30), ("Overs 31-60", 31, 60), ("Overs 61-80", 61, 80), ("Overs 81 on", 81, 999))


def _spell_age(P):
    """By spell and by the age of the ball (the over of the innings), under Pace (call 6)."""
    import profile as PR
    df = P["df"]
    heads = ["", "Balls", "Wkts", "Avg", "Econ", "Bowl SR", "False shots", "km/h"]

    def row(lab, s):
        return [E(lab), _n(s["balls"]), _n(s["wkts"]), _n(s["avg"], 1), _n(s["econ"], 2), _n(s["sr"], 1),
                _n(s["false_pct"], 0, "%"), _n(s["speed"], 1)]

    def block(title, groups):
        rows, ws, srs = [], [], []
        for lab, sub, w in groups:
            s = PR._form_stats(sub)
            if s["balls"] < 60:
                continue
            if s["sr"] and s["balls"] >= 120:
                srs.append((s["sr"], len(rows)))
            rows.append(row(lab, s))
            ws.append(w)
        if len(rows) < 2:
            return ""
        return label(title) + table(heads, rows, hi=min(srs)[1] if srs else None, w=ws)

    sp = block("By spell", [("First spell", [r for r in df if r.get("spell_group") == "Spell 1"], {"spl": "1"}),
                            ("Second spell", [r for r in df if r.get("spell_group") == "Spell 2"], {"spl": "2"}),
                            ("Third spell and later", [r for r in df if r.get("spell_group") not in ("Spell 1", "Spell 2")], {"spl": "3"})])
    ag = block("By the age of the ball", [(lab, [r for r in df if lo <= (r.get("over_n") or 0) <= hi], {"ov": [lo, hi]})
                                          for lab, lo, hi in _AGES])
    if not (sp or ag):
        return ""
    return (f"<div class='two'><div class='col'>{sp}</div><div class='col'>{ag}</div></div>"
            "<p class='note'>The age of the ball is the over of the innings: a second new ball can be taken after 80 overs. "
            "The shaded row in each table has the lowest Bowl SR (balls per wicket) on 120 balls or more. km/h is the mean "
            "of the balls with a recorded speed.</p>")


def _after_boundary(P, seq, key):
    """The ball after a boundary, in the same over, against the bowler's balls as a whole (call 6,
    under Ball types)."""
    import profile as PR
    from cricket_core.charts import is_tracked_length
    after = [(b, c) for b, c in seq["after"] if _in_hand(c, key)]
    if len(after) < 30:
        return ""
    nxt = [c for _b, c in after]
    s, al = PR._form_stats(nxt), PR._form_stats(P["df"])
    tr = [(b, c) for b, c in after if is_tracked_length(b.get("pitch_length_m")) and is_tracked_length(c.get("pitch_length_m"))]
    shorter = sum(1 for b, c in tr if c["pitch_length_m"] - b["pitch_length_m"] >= 1.0)
    fuller = sum(1 for b, c in tr if c["pitch_length_m"] - b["pitch_length_m"] <= -1.0)
    NZ = seq["NZ"]
    allz = [z for z in (_length_zone(r, NZ) for r in P["df"] if r.get("is_legal")) if z]
    nz = [z for z in (_length_zone(c, NZ) for c in nxt) if z]
    rows, ws = [], []
    for _a, _b, lab in NZ:
        if not nz.count(lab) and not allz.count(lab):
            continue
        wk = sum(1 for c in nxt if c.get("is_wicket") and _length_zone(c, NZ) == lab)
        rows.append([_zone_label(lab, NZ), f"{nz.count(lab) / len(nz) * 100:.0f}%" if nz else "–",
                     f"{allz.count(lab) / len(allz) * 100:.0f}%" if allz else "–", str(wk)])
        ws.append({"ab": 1, "nz": lab})
    fg = [(f"{len(nxt):,}", "Balls after a boundary"), (str(s["wkts"]), "Wickets on them"),
          (_n(s["econ"], 2) + f"<small class='ln'>all {_n(al['econ'], 2)}</small>", "Economy")]
    if tr:
        fg.append((f"{shorter / len(tr) * 100:.0f}%", "Shorter by a metre or more"))
        fg.append((f"{fuller / len(tr) * 100:.0f}%", "Fuller by a metre or more"))
    # the figures across the top and the table under them: beside it they left a column of white
    # space (Tom, 12-12-2026, on How they score)
    return (label("After a boundary · the next ball in the over")
            + "<div class='blk'>" + figs(fg)
            + (f"<p class='note'>Shorter and fuller against the boundary ball, on {len(tr):,} pairs with both lengths tracked. "
               "Economy is the next ball's runs per six balls.</p>" if tr else "")
            + (table(["Length", "After a boundary", "All balls", "Wickets"], rows, w=ws)
               + "<p class='note'>Where the next ball pitched against where all their balls pitch. A row plays those balls.</p>"
               if nz else "")
            + "</div>")


def _batter_scope(key, P, Pb, ctx):
    import batting_report as BR
    sid = lambda s: f"{key}-{s}"
    pid = str(P["batter_id"])
    # every type our attack carries, whatever the sample: a coach's notes and fields against a type
    # must have somewhere to show (Tom, 01-12-2026)
    groups = list(ctx.get("groups") or _FIVE) if key == "all" else [key]
    gword = dict(BAT_GROUPS)
    who = "all bowling" if key == "all" else gword[key].lower()
    isg = bool(P.get("is_spin_group"))
    # the tables' rows play their own balls (report_web.js): the All tab's length, line and
    # movement tables are v pace (or v spin), so their rows carry the family too
    wbase = {"fm": "s" if isg else "p"} if key == "all" else {}
    s = []

    # ── summary ──
    optional = " data-optional='1'" if key == "all" else ""
    notes = "<div class='notes2'>" + "".join(
        f"<div class='cn' data-notes='{E(pid)}' data-pack='{E(g)}'{optional} "
        f"data-title=\"Coaches' notes{' · v ' + gword[g].lower() if key == 'all' else ''}\" hidden></div>" for g in groups) + "</div>"
    fg = [(f"{P['runs']:,.0f}", "Runs"), (_n(P.get("average"), 1), "Average"), (_n(P.get("strike_rate"), 1), "Strike rate"),
          (f"{P.get('n_out') or 0}", "Dismissals")]
    nb = sum(1 for r in P["raw"] if r.get("is_legal"))
    if key != "all":                    # a type tab can be as thin as MIN_TAB_BALLS, so it says its sample
        fg.insert(0, (f"{nb:,}", "Balls"))
    if P.get("n_out"):
        fg.append((f"{nb / P['n_out']:.0f}", "BPD"))
    sh = P.get("share") or {}
    if key == "all" and sh.get("team_share_median") is not None:
        fg.append((f"{sh['team_share_median']:.1f}%", "Typical share of team runs"))
    fp = _bat_pct(ctx["fp"]) if key == "all" else ""
    # early against set and the last two years, in the Summary (call 4 of 11-12-2026)
    last = ctx.setdefault("_last", max((str(r.get("match_date") or "") for r in Pb["All"].get("raw") or []), default=""))
    es, rc = _early_set(P), _recent_lines(P, last)
    form = f"<div class='two'><div class='col'>{es}</div><div class='col'>{rc}</div></div>" if es and rc else es + rc
    s.append(sec(sid("sum"), "Summary", who,
                 notes + _fc_line(P, "" if key == "all" else f"against {gword[key].lower()}")
                 + _blocks(figs(fg), fact_tiles(_bat_facts(P, key)), form,
                   (label(f"Against {ctx.get('one', 'Test')} batters, career and last 3 years" if ctx.get("fmt", "Test") == "Test"
                          else f"Against {'T20I' if ctx.get('fmt') == 'T20' else ctx.get('one')} batters: internationals between "
                               "full members since 2015") + fp
                    + (f"<p class='note'>On {ctx['fp'][0]['n_balls']:,} balls, below the cohort's floor: ranked against the "
                       "cohort, a small sample.</p>" if ctx["fp"] and ctx["fp"][0].get("small") else "")
                     + "<p class='note'>For the false-shot rows a low percentile is good: fewer false shots than most. The solid mark "
                       "is the career, the dotted gold mark the last three years. Bands: 80 and above among the highest, 60-80 above "
                       "average, 40-60 around average, 20-40 below average, under 20 among the lowest.</p>") if fp else "")))

    # ── pitch visuals: the cards' own pictures, from this page's ball file ──
    if ctx.get("balls_src"):
        t = "all bowling" if key == "all" else gword[key].lower()
        s.append(_pv_sec(sid, [_pv_block(ctx["balls_src"], {"all": 1} if key == "all" else {"g": key},
                                         "Their batting, all bowling" if key == "all" else f"Their batting against {t}",
                                         "faced" if key == "all" else f"faced from {t}", "Dismissals", "Where they score",
                                         sweeps=True)]))

    # ── by bowler type (all bowling only) ──
    if key == "all":
        # Pace, then right-arm and left-arm pace under it, then Spin and its types (Tom, 12-12-2026),
        # each type split by over and round the wicket behind a tick box, so the better angle shows
        from batter_profile import _split_stats
        import report_visuals as RV
        fams = (("Pace", "pace", ("right_pace", "left_pace")),
                ("Spin", "spin", ("off_spin", "left_orthodox", "leg_spin", "left_unorthodox")))
        gword_ = dict(BAT_GROUPS)
        rows, ws, rc, bars, typed, better = [], [], [], [], [], []
        for fam_lab, fk, gs in fams:
            v = (P.get("vs") or {}).get(fk)
            if not v:
                continue
            rows.append(_bat_row(f"<b>{fam_lab}</b>", v))
            ws.append({"fm": fk[0]})
            rc.append("fam")
            bars.append((f"<b>{fam_lab}</b>", v, ""))
            for g in gs:
                rs = [r for r in P["raw"] if _TYPE_GROUP.get(r.get("bowler_type_simple")) == g]
                d = _split_stats(rs)
                if not d["balls"]:
                    continue
                if d.get("avg") is not None and d["balls"] >= 300:
                    typed.append((d["avg"], len(rows)))
                rows.append(_bat_row(f"<span class='in1'>{E(gword_[g])}</span>", d))
                ws.append({"tg": g})
                rc.append("typ")
                bars.append((f"<span class='in1'>{E(gword_[g])}</span>", d, ""))
                pair = []
                for nm, rnd in (("Over the wicket", False), ("Round the wicket", True)):
                    s2 = _split_stats([r for r in rs if r.get("is_round") is rnd])
                    if s2["balls"] < _OR_MIN:          # a handful of balls is no angle (Tom, 12-12-2026)
                        continue
                    if s2["balls"] >= 60 and s2.get("avg") is not None:
                        pair.append((s2["avg"], len(rows)))
                    rows.append(_bat_row(f"<span class='in2'>{nm}</span>", s2))
                    ws.append({"tg": g, "ow": "r" if rnd else "o"})
                    rc.append("orw")
                    bars.append((f"<span class='in2'>{nm}</span>", s2, "orw"))
                if len(pair) == 2 and pair[0][0] != pair[1][0]:
                    better.append(min(pair)[1])
        rc = [c + (" b2" if i in better else "") for i, c in enumerate(rc)]
        tab = (table(["Bowler type"] + _BAT_HEADS, rows, hi=min(typed)[1] if typed else None, w=ws, rc=rc)
               + "<p class='note'>The shaded row is the lowest average against a type, on 300 balls or more. Split by over "
                 f"and round the wicket, an angle shows from {_OR_MIN} balls, and the green row in each pair has the lower "
                 "average, on 60 balls or more each. The switch at the top narrows the whole page to one type.</p>")
        chart = RV.type_bars(bars, P.get("average"))
        tick = ("<label class='orsw'><input type='checkbox'> Split each type by over and round the wicket</label>"
                if any(c.startswith("orw") for c in rc) else "")
        body = panes(["Chart", "Table"], [chart, tab], "Average") if chart else tab
        s.append(sec(sid("type"), "By bowler type", who, f"<div class='orwrap'>{tick}{body}</div>"))

    # ── where they get out (the dismissal pictures are in Pitch visuals, Dismissals) ──
    dims = P.get("dims") or {}
    g = P.get("grid_danger")
    danger = (f"<div class='z w' style='margin-top:10px'><div class='k'>Out most often to"
              f"{' (v ' + ('spin' if isg else 'pace') + ')' if key == 'all' else ''}</div><div class='v'>"
              f"{E(_cap(g['length_band'].lower()))} {E(g['line_region'])}</div><div class='s'>BPD {_bpd(g):.0f} · average "
              f"{_n(g.get('avg'), 0)} · {g['balls']} balls · false shots {_n(g.get('false_pct'), 0, '%')}</div></div>"
              if g and g.get("outs") else "")
    against = "spin" if isg else "pace"
    dtabs = (_dim_table(dims.get("length"), "length_band", "Length", wbase=wbase)
             + _dim_table(dims.get("line"), "line_region", "Pitching line", wbase=wbase)
             + _dim_table(dims.get("seam"), "seam_dir", "Turn" if isg else "Seam movement", isg, wbase=wbase))
    dis = P.get("dismissals")
    how = ""
    if dis:
        import report_visuals as RV
        n = sum(dis.values())
        how = table(["How out", "Count", "Share"], [[E(k), str(v), f"{v / n * 100:.0f}%"] for k, v in dis.most_common()], cls="narrow",
                    w=[{"ho": k} for k, _v in dis.most_common()])
        ground = RV.catch_map(P["raw"], bool(P.get("is_lhb")))
        how = panes(["Ground", "Table"], [ground, how], "How out") if ground else how
    extra = []
    for k, word in (("speed", "speed"), ("over_round", "angle")):
        w = BR._worst(dims.get(k) or [])
        if w:
            extra.append(f"Lowest average by {word}{' v ' + against if key == 'all' else ''}: "
                         f"{E(str(BR._blabel(w['bucket'], k)).lower())} {w['avg']:.1f} over {w['balls']:,} balls.")
    # the reels sit with the numbers they show, and are this scope's own: the off-spin tab plays
    # balls from off spin and nothing else (Tom, 30-11-2026). Until then every tab played the one
    # all-bowling set, so a spin tab was mostly pace. vision_gate.py holds each tab to its type.
    clips = (ctx.get("scope_clips") or {}).get(key) or {}
    sx = scope_suffix(key)
    used = set()
    s.append(sec(sid("vul"), "Where they get out", who,
                 _reels(clips, (f"dismissals{sx}", f"danger{sx}"), used)
                 + "<div class='two wide-l'><div class='col'>" + danger + how + "</div>"
                 f"<div class='col'>{label('By ball, v ' + against) if key == 'all' else ''}{dtabs}</div></div>"
                 f"<p class='note'>{' '.join(extra)} The shaded row in each table is the lowest average on 40 balls or more. "
                 "BPD is balls per dismissal.</p>" + _dismissal_log(P, Pb, ctx)))

    # ── how they score ──
    off, leg = _sides(P)
    sfig = [(f"{off:.0f}%", "Runs off side"), (f"{leg:.0f}%", "Runs leg side")] if off is not None else []
    st = dims.get("stroke") or []
    shot = lambda b: "Pull" if isg and b == "Pull/Hook" else b.replace("/", " / ")
    worst_false = max(range(len(st)), key=lambda i: st[i].get("false_pct") or 0) if st else None
    stab = (label("Shots v " + against) if key == "all" and st else "") + table(
        ["Shot"] + _BAT_HEADS, [_bat_row(E(shot(d["bucket"])), d) for d in st], hi=worst_false,
        w=[dict(wbase, sf=d["bucket"]) for d in st]) if st else ""
    rest = [k for k in (clips or {}) if k not in used and k not in (f"risky_stroke{sx}", f"false_shots{sx}")]
    # sweeps against a spin type, ramps against pace (build_shot_types.py, the cards' own figures)
    shots = _shot_figs((ctx.get("shot_types") or {}).get(key)) if key != "all" else ""
    # the side figures across the top and the tables under them: beside a table the two figures left
    # a column of white space (Tom, 12-12-2026)
    snote = "<p class='note'>The shaded shot has the most false shots.</p>" if st else ""
    tabs = (f"<div class='two'><div class='col'>{shots}</div><div class='col'>{stab}{snote}</div></div>"
            if shots and stab else shots + stab + snote)
    s.append(sec(sid("score"), "How they score", who,
                 _reels(clips, (f"risky_stroke{sx}", f"false_shots{sx}", *rest), used)
                 + f"<div class='blk'>{figs(sfig)}{tabs}</div>"
                 + _shot_by_length(key, P, isg, wbase, against if key == "all" else gword[key].lower())))

    # ── line, length and pace ──
    llp = _line_length(key, P, ctx, isg, against if key == "all" else gword[key].lower())
    if llp:
        s.append(sec(sid("llp"), "Line, length and pace", who, llp))

    # ── how attacks bowled, and our options (all bowling only) ──
    if key == "all" and ctx.get("attacked") and ctx.get("fmt", "Test") == "Test":
        a = ctx["attacked"]
        rows = []
        for r in a.get("series") or []:
            rows.append([f"v {E(str(r.get('opp') or ''))}<small style='display:block;color:var(--muted)'>{_day(r.get('d0'))}</small>",
                         str(r.get("tests") or ""), _n(r.get("balls")), _n(r.get("runs")), _n(r.get("avg"), 1),
                         f"<span class='wr'>{E(str(r.get('summary') or ''))}</span>"])
        if rows:
            s.append(sec(sid("att"), "How attacks bowled to them", "last 3 series",
                         table(["Series", "Tests", "Balls", "Runs", "Average", "What they bowled"], rows)))
    opts = ctx.get("sim") or []
    if key != "all":
        opts = [c for c in opts if c.get("bowler_type_key") == key]
    if opts:
        rows = [[E(c["bowler"]), E(c.get("bowler_type") or ""), f"{c['sim_avg']:.1f}",
                 _n(c.get("fail_to_set_pct"), 1, "%"), E(c.get("top_dismissal") or "")] for c in opts[:6]]
        s.append(sec(sid("opt"), "Our options", "", "<p class='note'>From the match simulation, which plays each pairing "
                     f"thousands of times from full {ctx.get('one', 'Test')} records. A lower expected average favours our bowler.</p>"
                     + table(["Bowler", "Type", "Expected avg", "Out in first 30", "Top dismissal"], rows, hi=0),
                     extra="<span class='sim'>Match simulation</span>"))

    # ── field and vision ──
    s.append(_field_sec(sid, pid, groups, gword, P, ctx))
    return "".join(s)


def _field_sec(sid, pid, groups, gword, P, ctx):
    """Your field: a box per type, always (Tom, 01-12-2026). A type with no estimate still has its
    box, so a field the coaches set against it shows here."""
    # the key fielders, spares and out fielders the coaches set in Set Field Plans (kf_<type> notes),
    # read-only under the field, as on the plan summary (report_web.js)
    fb = [(gword[g], _bat_fields(pid, ctx["field_rows"], g, "v " + gword[g].lower(), "LHB" if P.get("is_lhb") else "RHB",
                                 ctx.get("fmt") or "Test", always=True)
           + (f"<div class='kfl' data-kf='{E(pid)}' data-pack='kf_{E(g)}' hidden></div>" if ctx.get("planner") else ""))
          for g in groups]
    # every type's field side by side across the page, the note above them: the note in a column of its
    # own left that column empty under it (Tom, 12-12-2026)
    return sec(sid("fld"), "Your field", "", "<p class='note'>The planner's fields for this batter, one per situation. A field "
               "the coaches set replaces the estimate and carries a gold dot.</p>"
               + "<div class='fgrid'>" + "".join(f"<div>{f[1]}</div>" for f in fb) + "</div>")


def _batter_thin_scope(key, P, Pb, ctx):
    """A type tab for a sample too small to profile (under MIN_TAB_BALLS, or no balls at all). Until
    01-12-2026 there was no tab, so the coaches had nowhere to read or reach their notes and fields
    against that type (Tom, on Glenn Phillips and left-arm pace). It carries the count, the figures
    the balls give, the coaches' notes and the field."""
    sid = lambda s: f"{key}-{s}"
    pid = str(Pb["All"]["batter_id"])
    gword = dict(BAT_GROUPS)
    who = gword[key].lower()
    notes = (f"<div class='notes2'><div class='cn' data-notes='{E(pid)}' data-pack='{E(key)}' "
             f"data-title=\"Coaches' notes\" hidden></div></div>")
    nb = sum(1 for r in (P or {}).get("raw") or [] if r.get("is_legal"))
    many = ctx.get("many", "Tests")
    rec = (P or {}).get("fc")
    if not nb:
        line = f"No balls faced against {who} in {many}" + (" or first-class cricket" if _fc_series(pid, ctx) else "") + "."
        body = f"<p class='note'>{E(line)}</p>"
    else:
        cricket = ("first-class cricket" if rec and not rec["test"] else f"{many} and first-class cricket" if rec else many)
        fg = [(f"{nb:,}", "Balls"), (f"{P['runs']:,.0f}", "Runs"), (_n(P.get("average"), 1), "Average"),
              (f"{P.get('n_out') or 0}", "Dismissals")]
        body = (f"<p class='note'>{E(f'{nb:,} ball' + ('' if nb == 1 else 's'))} faced against {E(who)} in {E(cricket)}, "
                f"under the {MIN_TAB_BALLS} a profile needs. The figures are shown as they stand.</p>"
                + (_fc_line(P, f"against {who}") if rec and rec["test"] else "") + figs(fg))
    pv = (_pv_sec(sid, [_pv_block(ctx["balls_src"], {"g": key}, f"Their batting against {who}", f"faced from {who}",
                                  "Dismissals", "Where they score", sweeps=True)]) if nb and ctx.get("balls_src") else "")
    return sec(sid("sum"), "Summary", who, notes + body) + pv + _field_sec(sid, pid, [key], gword, Pb["All"], ctx)


def _fc_series(pid, ctx):
    """Is this batter read with first-class cricket (fc_topup)?"""
    import fc_topup
    return fc_topup.reads(pid, "Test" if ctx.get("fmt", "Test") == "Test" else ctx.get("fmt"), "international")


_BAT_JUMP = (("sum", "Summary"), ("pv", "Pitch visuals"), ("type", "By bowler type"), ("vul", "Where they get out"), ("score", "How they score"),
             ("llp", "Line, length and pace"), ("att", "How attacks bowled"), ("opt", "Our options"), ("fld", "Your field"))


def batter_profiles(pid, raw=None, fmt="Test", level="international", source="warehouse", groups=None, before=None):
    """All bowling, each of our attack's types (`groups`, the five of old when not given), and the
    last three years for the fingerprint. `before` (ISO) cuts the record there, inside the loader."""
    import datetime as dt
    import fc_topup
    from batting_loaders import load_batter_deliveries
    from batter_profile import build_batter_profile, process_batting_rows
    with fc_topup.cutting(before):
        raw = process_batting_rows(raw if raw is not None else load_batter_deliveries(pid, fmt=fmt, level=level, source=source))
    if before:
        raw = [r for r in raw if (r.get("match_date") or "") < before]
    Pb = {"All": build_batter_profile(pid, raw=raw, fmt=fmt, level=level, source=source), "_source": source,
          # the types under MIN_TAB_BALLS: a short tab each (the count, the notes, the field), so
          # every batter has a section against every type our attack carries (Tom, 01-12-2026)
          "_thin": {}}
    want = set(groups or _FIVE)
    for g, _l in BAT_GROUPS:
        if g not in want:
            continue
        P = build_batter_profile(pid, raw=raw, group=g, fmt=fmt, level=level, source=source)
        nb = sum(1 for r in P["raw"] if r.get("is_legal"))
        if nb >= MIN_TAB_BALLS or (nb and (str(pid), g, fmt) in TAB_EXCEPTIONS):
            Pb[g] = P
        else:
            Pb["_thin"][g] = P
    cut = (dt.date.today() - dt.timedelta(days=int(365.25 * 3))).isoformat()
    rec = [r for r in raw if (r.get("match_date") or "") >= cut]
    Pb["_recent"] = (build_batter_profile(pid, raw=rec, fmt=fmt, level=level, source=source)
                     if sum(1 for r in rec if r.get("is_legal")) >= 300 else None)
    return Pb


def batter_ctx(pid, Pb, pics_dir, *, clips=None, img="", planner="", built="", back=("index.html", "Reports"),
               field_rows=None, opp="", fmt="Test"):
    import batting_report as BR
    P = Pb["All"]
    d = Defs()
    one, many = {"Test": ("Test", "Tests"), "ODI": ("ODI", "ODIs"), "T20": ("T20I", "T20Is")}.get(fmt, ("Test", "Tests"))
    ctx = {"clips": clips or {}, "img": img, "planner": planner, "built": built, "back_href": back[0], "back_label": back[1],
           "defs": d, "field_rows": field_rows or {}, "fmt": fmt, "one": one, "many": many}
    # the dismissal pictures and the scoring wheel are the Pitch visuals block now (Tom, atq 10-12-2026)
    fp_recent = {}
    Pr = Pb.get("_recent")
    if Pr and (Pr.get("n_out") or 0) >= 6:
        vp, vs = (Pr.get("vs") or {}).get("pace") or {}, (Pr.get("vs") or {}).get("spin") or {}
        fp_recent = {k: v for k, v in (("Average", Pr.get("average")), ("Strike rate", Pr.get("strike_rate")),
                                       ("False % vs pace", vp.get("false_pct")), ("False % vs spin", vs.get("false_pct")))
                     if v is not None}
    # Each format ranks against its own reference (batter_vulnerability_profile[_odi|_t20i].csv). The
    # white-ball ones count internationals between full members from 2015, so the last-three-years
    # mark (from this page's own rows: every ODI, or every T20 league for T20) is left off there.
    ctx["fp"] = BR._fingerprint_cards(P, recent_vals=fp_recent if fmt == "Test" else {})
    ctx["attacked"] = _attacked(pid, P.get("name")) if fmt == "Test" else None    # attack cards read Tests
    ctx["sim"] = _sim_options(pid, _store(opp))
    return ctx


def batter_page(pid, Pb, ctx):
    P = Pb["All"]
    rec_note = ctx.get("rec_note") or ""            # no ODI record: domestic one-day (domestic_topup)
    if not rec_note and Pb.get("_source", "warehouse") != "warehouse":
        import batting_report as BR
        rec_note = BR._record_label(P.get("raw") or [], ctx.get("fmt", "Test"), "international")
    if not rec_note and P.get("fc"):                # a short Test record read with first-class cricket
        import fc_topup
        rec_note = fc_topup.label(P["fc"])
        ctx["rec_note"] = rec_note
    name = person(P["name"])
    thin = Pb.get("_thin") or {}
    scopes = [("all", "All")] + [(g, lab) for g, lab in BAT_GROUPS if Pb.get(g) or g in thin]
    seg = ("<div class='seg' role='tablist' aria-label='Bowling'>" + "".join(
        f"<button type='button' data-scope='{k}' class='{'on' if i == 0 else ''}'>{E(lab)}</button>"
        for i, (k, lab) in enumerate(scopes)) + "</div>")
    last = max((r.get("match_date") or "" for r in P["raw_all"] if isinstance(r, dict)), default="") if P.get("raw_all") else \
        max((r.get("match_date") or "" for r in P["raw"]), default="")
    img = ctx.get("img") or ""
    av = (f"<img class='av lg' src='{E(img)}' alt=''>" if img else
          f"<span class='av lg ini'>{E(''.join(w[0] for w in name.split()[:2]))}</span>")
    head = (f"<header class='ph'><div class='in'><a class='back' href='{E(ctx.get('back_href', 'index.html'))}'>‹ "
            f"{E(ctx.get('back_label', 'Reports'))}</a>"
            f"<div class='who'>{av}<div><h1>{E(name)}</h1><div class='sb'>{'Left-hander' if P.get('is_lhb') else 'Right-hander'} · "
            f"{E(team_word(P.get('team')) or 'first-class')}{'' if rec_note else ' · ' + ctx.get('many', 'Tests') + ', career'}</div>"
            f"{('<div class=\'sb\'>' + E(rec_note) + '</div>') if rec_note else ''}</div></div>"
            f"<div class='ctl'><span class='k'>Bowling</span>{seg}<span class='stamp'>Built {E(ctx['built'])} · "
            f"{'Record' if ctx.get('rec_note') else ctx.get('many', 'Tests')} to {_day(last)}</span></div></div></header>")
    nav = ("<nav class='jump'><div class='in'>" + "".join(
        f"<a href='#all-{a}' data-to='{a}'>{E(t)}</a>" for a, t in _BAT_JUMP) + "</div></nav>")
    def pane(k):
        if k != "all" and not Pb.get(k):
            return _batter_thin_scope(k, thin.get(k), Pb, ctx)
        return _batter_scope(k, P if k == "all" else Pb[k], Pb, ctx)
    body = "".join(f"<div class='scope' data-scope='{k}'{'' if i == 0 else ' hidden'}>{pane(k)}</div>"
                   for i, (k, _l) in enumerate(scopes))
    hp = {"series": ctx.get("planner") or "", "pid": str(pid), "kind": "batter", "balls": ctx.get("balls_src") or ""}
    return head + nav + f"<main class='hpw'>{body}</main>" + ctx["defs"].html(), hp, f"{name} · batting"


# ── a series ──────────────────────────────────────────────────────────────────────────────────
_FMT_WORD = {"test": "Test", "odi": "ODI", "t20": "T20I"}


def _snippet(clips, src):
    if not clips:
        return ""
    from cricket_core.video import inline_player_snippet
    return inline_player_snippet({k: v.get("items") or [] for k, v in clips.items()},
                                 {k: v.get("title") or "" for k, v in clips.items()}, src=src)


def scope_suffix(key):
    """A scope tab's reels carry the tab in their key (`dismissals__off_spin`). All has none."""
    return "" if key == "all" else f"__{key}"


def scoped_clips(by_scope, titles=None):
    """`{scope: {reel: [resolved items]}}` -> (`{scope: {reel+suffix: {title, items}}}`, and the flat
    dict the page's own clips file holds). One reel set per scope tab, each built from that scope's
    rows alone, so a tab can only play what it is about."""
    from cricket_core.video import playlist_payload
    by, flat = {}, {}
    for sk, pls in by_scope.items():
        pay = playlist_payload(pls, (titles or {}).get(sk))
        by[sk] = {f"{k}{scope_suffix(sk)}": v for k, v in pay.items()}
        flat.update(by[sk])
    return by, flat


# ── the report's ball file (Tom, atq 10-12-2026: the web report as the deep dive) ─────────────────
# One file a player, web/balls/<bat|bowl>_<pid>.json, written from the same profiles as the page's
# figures, so a picture, a table row and its Watch button count the same balls. Each ball says which
# tab holds it: a batter's `g` (the type tab) and `na` (not in the All tab: a first-class ball the
# whole record's 300-ball rule leaves out, fc_topup), a bowler's `h` (the hand tab) and `na`. And the
# buckets the tables split by, so a row can play its own balls (report_web.js, `data-w`). The card
# fields are build_card_balls._balls' own, so hub_cards.js draws it as it draws a card's file.
_BT_CODE = {"Right Fast": "RF", "Right Medium": "RM", "Left Fast": "LF", "Left Medium": "LM", "Off Spin": "OS",
            "Left Orthodox": "LO", "Leg Break": "LB", "Left Unorthodox": "LU", "Ambi Spin": "AS"}
_SPELL_CODE = {"Spell 1": "1", "Spell 2": "2"}


def _keep(d):
    return {k: v for k, v in d.items() if v not in (None, "", False)}


def _shot_flags(r):
    """A ball's shot quality for the heat map's false-shot measure (`q` recorded, `fs` false), and
    whether it was hitting the stumps (`hs` "y" or "n", none untracked) for the stumps table's rows."""
    h = _hits_stumps(r)
    return {"q": 1 if r.get("has_shot_q") else None, "fs": 1 if r.get("is_false_shot") else None,
            "hs": None if h is None else ("y" if h else "n")}


def _ball_file(rows, extra, head, sweeps):
    """(file dict, clip count): the rows as card balls, oldest first, each with `extra(row)`."""
    import build_card_balls as BCB
    import c21_source
    from cricket_core.video import clip_stem
    rows = sorted(rows, key=lambda r: (str(r.get("match_date") or ""), str(r.get("delivery_id") or "")))
    balls, refs = BCB._balls(rows, sweeps=sweeps)       # sorts on the same key, so the order holds
    for i, (b, r) in enumerate(zip(balls, rows)):
        b.update(_keep(extra(r)))
        if r.get("fc") == "1":
            b["fc"] = 1
        # the report plays false shots too (Tom, atq 11-12-2026): an edge or a play and miss carries its
        # clip, so a row or a picked cell plays the balls behind its false-shot figure. The cards do not
        elif refs[i] is None and r.get("is_false_shot"):
            refs[i] = c21_source.clip_ref(r, clip_stem(r.get("season"), r.get("gender_id"), r.get("match_length_id"),
                                                       r.get("match_id"), r.get("video_file_name")))
    n = BCB._attach(balls, refs)
    for i, b in enumerate(balls):
        b["i"] = i
    return dict(head, fc=any(b.get("fc") for b in balls), balls=balls), n


def bat_ball_file(pid, Pb, before=None):
    """A batter's whole record as the page shows it: the All tab's balls and every type tab's."""
    import report_visuals as RV
    in_all = {id(r) for r in Pb["All"]["raw"]}
    g_of, rows, seen = {}, [], set()
    scopes = [("all", Pb["All"])] + [(g, Pb.get(g) or (Pb.get("_thin") or {}).get(g)) for g, _l in BAT_GROUPS]
    for g, P in scopes:
        for r in (P or {}).get("raw") or []:
            if g != "all":
                g_of[id(r)] = g
            if id(r) not in seen:
                seen.add(id(r))
                rows.append(r)

    def extra(r):
        sp = r.get("ball_speed_n")
        # sf carries a leave and a defensive stroke as well as the families, for the shot-by-length
        # grid; mi the dismissal's key, pb the pace band (the deep dive's new sections, 12-12-2026)
        return {"g": g_of.get(id(r)), "na": 0 if id(r) in in_all else 1, "bt": _BT_CODE.get(r.get("bowler_type_simple")),
                "fm": "p" if r.get("vs_pace") else "s" if r.get("vs_spin") else None,
                "lb": r.get("length_band"), "lr": r.get("line_region"), "sd": r.get("seam_dir"), "spb": r.get("speed_band"),
                "sf": _shot_group(r), "ho": r.get("how_out"), "bi": r.get("ball_of_innings"),
                "mi": _dismissal_key(r) if r.get("is_out") else None, "pb": _pace_band(r),
                # the How out ground plays by catch position (cp) and way out (hw), By bowler type by type
                # group (tg) and over or round (ow) (Tom, 12-12-2026)
                "cp": r.get("catch_position") if r.get("is_out") and r.get("how_out") == "Caught" else None,
                "hw": RV._how(r) if r.get("is_out") and r.get("how_out") else None,
                "tg": _TYPE_GROUP.get(r.get("bowler_type_simple")),
                "ow": None if r.get("is_round") is None else ("r" if r["is_round"] else "o"),
                "sp": round(sp) if sp else None, **_shot_flags(r)}
    P = Pb["All"]
    counts = {g: sum(1 for r in rows if g_of.get(id(r)) == g and r.get("is_legal")) for g, _l in BAT_GROUPS}
    head = {"kind": "batter", "id": str(pid), "name": P.get("name"), "format": P.get("fmt") or "Test",
            "lhb": bool(P.get("is_lhb")), "before": before, "groups": {g: n for g, n in counts.items() if n}}
    return _ball_file(rows, extra, head, sweeps=True)


def bowl_ball_file(bid, Ps, before=None):
    """A bowler's whole record as the page shows it: the All tab's balls and each hand tab's."""
    in_all = {id(r) for r in Ps["All"]["df"]}
    h_of, rows, seen = {}, [], set()
    for H in ("All", "RHB", "LHB"):
        for r in (Ps.get(H) or {}).get("df") or []:
            if H != "All":
                h_of[id(r)] = H.lower()
            if id(r) not in seen:
                seen.add(id(r))
                rows.append(r)

    # the Threat cards' zones (profile.build_profile's own: hand-agnostic line zones, the type's
    # length zones) and the ball type classify_balls tagged the row with, for their play marks
    import profile as PR
    LZ = PR.build_line_zones()
    NZ = PR.LENGTH_ZONES_PACE if Ps["All"].get("is_pace") else PR.LENGTH_ZONES_SPIN

    def zone(v, zs):
        return None if v is None else next((lbl for a, b, lbl in zs if a <= v < b), None)

    # the set-up pairs (su, sz) and the balls after a boundary (ab), as Threat and Ball types read them
    tags = _seq(Ps)["tags"]

    def extra(r):
        sp = r.get("ball_speed_n")
        bt = r.get("ball_type")
        return {"h": h_of.get(id(r)) or ("lhb" if r.get("is_lhb") else "rhb"), "na": 0 if id(r) in in_all else 1,
                # no length, no line: an untracked ball's line of 0 would read as pitching in line
                "lz": zone(r.get("pitch_line_m"), LZ) if zone(r.get("pitch_length_m"), NZ) else None,
                "nz": zone(r.get("pitch_length_m"), NZ),
                "bty": f"{bt[0]}|{bt[1]}" if isinstance(bt, tuple) else None,
                "sp": round(sp) if sp else None, "ov": r.get("over_n"), "bp": r.get("bat_pos_n"),
                "sf": r.get("stroke_family"), "ho": r.get("how_out"), "spl": _SPELL_CODE.get(r.get("spell_group"), "3"),
                "bn": 1 if r.get("is_beaten") else None,
                # new or old ball by the overs of the ball's own life (profile's ball_age, the second
                # new ball at 81), for the Ball types age cards
                "ba": None if r.get("over_n") is None else ("n" if (r["over_n"] if r["over_n"] <= 80 else r["over_n"] - 80) <= 30 else "o"),
                # the Threat cards: the angle each set is for (ow) and the release for their pictures
                # (rl cm from middle stump as measured, rh m high) (Tom, atq 12-12-2026)
                "ow": None if r.get("is_round") is None else ("r" if r["is_round"] else "o"),
                "rl": round(r["release_line_n"] / 10) if r.get("release_line_n") is not None and abs(r["release_line_n"]) <= 1500 else None,
                "rh": round(r["release_height_n"] / 1000, 2) if r.get("release_height_n") else None,
                **tags.get(id(r), {}), **_shot_flags(r)}
    P = Ps["All"]
    head = {"kind": "bowler", "id": str(bid), "name": P.get("name"), "format": "Test", "spin": bool(P.get("is_spin")),
            "before": before, "hands": {h.lower(): Ps[h].get("n_balls") for h in ("RHB", "LHB") if Ps.get(h)}}
    return _ball_file(rows, extra, head, sweeps=False)


def write_balls(web, name, d):
    """Write a ball file under web/balls/ and return its src with the content's hash, for the page."""
    import hashlib
    import json
    import os
    os.makedirs(os.path.join(web, "balls"), exist_ok=True)
    body = json.dumps(d, ensure_ascii=False, separators=(",", ":"))
    tmp = os.path.join(web, "balls", name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(body)
    os.replace(tmp, os.path.join(web, "balls", name))
    return f"balls/{name}?v={hashlib.sha1(body.encode('utf-8')).hexdigest()[:10]}"


def write_clips(web, name, flat):
    """Write a page's clips file beside it and return the src the page fetches, or ('' when none)."""
    import json
    import os
    path = os.path.join(web, name)
    if not flat:
        if os.path.exists(path):
            os.remove(path)          # a rebuild with no footage must not leave the last build's file
        return ""
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(flat, fh, ensure_ascii=False, separators=(",", ":"))
    return name


def _index(title, sub, groups, back):
    """web/index.html: everyone with a new-look report, bowlers then batters."""
    tiles = []
    for head, rows in groups:
        if not rows:
            continue
        t = "".join(f"<a class='tile' href='{E(href)}'>"
                    + (f"<img class='av sm' src='{E(img)}' alt=''>" if img else
                       f"<span class='av sm ini'>{E(''.join(w[0] for w in name.split()[:2]))}</span>")
                    + f"<span><b>{E(name)}</b><span>{E(what)}</span></span></a>" for name, what, href, img in rows)
        tiles.append(f"<h2 class='sec'>{E(head)}</h2><div class='tiles'>{t}</div>")
    return (f"<header class='ph'><div class='in'><a class='back' href='{E(back[0])}'>‹ {E(back[1])}</a>"
            f"<div class='who'><div><h1>{E(title)}</h1><div class='sb'>{E(sub)}</div></div></div></div></header>"
            f"<main class='hpw'>{''.join(tiles)}</main>")


def _extra_reels(opp, slug):
    """The cards' reels the report had not carried (Tom, atq 10-12-2026), from their sidecars, read
    and never written: boundaries per hand and per exact type (build_boundary_reels.py), the
    analyst's Variations and the supplied Front on video (publish_variations.py)."""
    import json
    import os
    here = os.path.dirname(os.path.abspath(__file__))

    def load(name):
        p = os.path.join(here, "data", name)
        try:
            return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}
        except ValueError:
            return {}
    out = {"bdy": load(f"boundaries_{opp}.json"), "fro": load(f"fronton_{opp}.json")}
    try:
        from build_coach_site import _variations
        out["var"] = _variations(slug)
    except Exception:                                                # noqa: BLE001
        out["var"] = {}
    return out


def _sidecar_items(clips, caption=None):
    """Resolved playlist items from a sidecar's clips (a Fairplay stem, or a url that plays as is)."""
    from cricket_core.video import playlist_item, resolve_playlist
    items = []
    for c in clips or []:
        stem = c.get("clip_stem")
        it = playlist_item(c.get("delivery_id"), stem, caption=c.get("caption") or caption or "")
        if not stem and c.get("url"):
            it["url"] = c["url"]
        items.append(it)
    resolved, avail, _n = resolve_playlist(items) if items else ([], 0, 0)
    return resolved if avail else []


def build(slug, out_root=None, only=None, kinds=("bowling", "batting"), before=None):
    """Write coach/<slug>/web/ into the coach build: a page per player and an index. The pictures
    go in web/pics/. Reads the same series entry, roster and clip lists as build_coach_site.
    `before` (ISO) cuts every record there (Tom, atq 10-12-2026: during a series, the record before
    its first Test), inside the loaders so the first-class rule counts the cut record."""
    import datetime
    import hashlib
    import json
    import os
    import time
    import fc_topup
    from build_coach_site import _series, _fmt_level, _about, _bowler_plans, _opp_key
    fc_topup.cut_before(before)
    here = os.path.dirname(os.path.abspath(__file__))
    out_root = out_root or os.path.join(here, "coach_build")
    try:
        entry = _series(slug)
        fk, level = _fmt_level(entry)
    except SystemExit:
        # an archived series has left series.json; squads.json still carries its name and format
        sq = json.load(open(os.path.join(here, "squads.json"), encoding="utf-8")).get(slug)
        if not sq:
            raise
        entry = {"name": sq.get("name") or slug, "format": sq.get("format"), "level": sq.get("level")}
        fk = {"test": "test", "odi": "odi"}.get(str(sq.get("format") or "Test").lower(), "t20")
        level = "a-team" if str(sq.get("level") or "").lower().startswith("a") else "international"
    fmt = {"test": "Test", "odi": "ODI", "t20": "T20"}[fk]
    bowlers, batters = _about(slug)
    planner = entry.get("planner_series") or ""
    plans = (_bowler_plans(slug) or {}).get("bowlers") or {}
    opp = _opp_key(slug)
    import whiteball_fields
    whiteball_fields.for_series(opp)      # the starting fields differ by series (17-11-2026)
    overview = {}
    for g, _l in BAT_GROUPS:
        p = os.path.join(here, "data", f"overview_{g}_{opp}.json")
        if os.path.exists(p):
            overview[g] = {str(r.get("bid")): r for r in json.load(open(p, encoding="utf-8")).get("rows") or []}
    root = os.path.join(out_root, "coach", slug)
    web = os.path.join(root, "web")
    os.makedirs(os.path.join(web, "pics"), exist_ok=True)
    built = datetime.date.today().strftime("%d-%m-%Y")
    fields_v = "0"
    fj = os.path.join(here, "..", "playerpacks", "static", "fields.js")
    if os.path.exists(fj):
        import hashlib
        fields_v = hashlib.sha1(open(fj, "rb").read()).hexdigest()[:10]

    def img(pid):
        for ext in (".png", ".jpg"):
            if os.path.exists(os.path.join(root, "img", f"{pid}{ext}")):
                return f"../img/{pid}{ext}"
        return ""

    # Every page builds its own reels, one set per scope tab, from the rows that tab shows (Tom,
    # 30-11-2026). Until then a page borrowed the A4 report's one clip list for every tab. That
    # needs a credential that can tell whether a clip is in storage: with none, every reel would
    # come out empty and the page would say "No available footage" of a player with plenty.
    from cricket_core.video import prime_vision
    if not prime_vision(ttl_hours=72):
        raise SystemExit("report_web: no way to probe clips here (no SAS and no identity). "
                         "Build on the build machine, or sign in first.")
    target = entry.get("target_country")
    # the types our squad bowls: a batter's page has a tab for each (left-arm wrist spin only where
    # the attack carries one)
    try:
        from build_pack_extras import _our_groups
        ours = set(_our_groups(slug))
    except Exception:                                                # noqa: BLE001
        ours = set()
    groups = [g for g, _l in BAT_GROUPS if g in ours] or list(_FIVE)
    # the pitch visuals' script (build_coach_site copies hub_cards.js to coach/cards.js)
    cards_v = hashlib.sha1(open(os.path.join(here, "hub_cards.js"), "rb").read()).hexdigest()[:10]
    import build_swing_split as SW
    swings = SW.load(opp)
    shot_p = os.path.join(here, "data", f"shot_types_{opp}.json")
    shot_types = (json.load(open(shot_p, encoding="utf-8")).get("batters") or {}) if os.path.exists(shot_p) else {}
    extra = _extra_reels(opp, slug)

    order = lambda people: sorted(people.items(), key=lambda kv: (int(kv[1].get("order") or 99), kv[1].get("name") or ""))
    # Scouting links these pages in place of the A4 reports (Tom, 13-10-2026), so the way back is
    # into Scouting: a bowler from Their bowlers, a batter from the Bowling plans their card sits in
    back_bowl = ("../batting/index.html", "Their bowlers")
    back_bat = ("../index.html", "Bowling plans")
    if not os.path.exists(os.path.join(root, "batting", "index.html")):
        # an older series' coach view has no Their bowlers page: back to the series
        back_bowl = back_bat = ("../index.html", entry.get("name") or "Scouting")

    import domestic_topup as DT

    def no_odi(pid, role):
        """A player with no ODI record in the role: their domestic one-day cricket, and the line that
        says so (Tom, 13-11-2026). None for everyone else."""
        return DT.no_record(opp, pid, role) if fmt == "ODI" and level == "international" else None

    def one_bowler(pid):
        if fmt != "Test":
            import report_web_wb as WB
            dom = no_odi(pid, "bowl")
            P = WB.wb_profile(pid, fmt=fmt, level=DT.LEVEL if dom else level)
            if P.get("empty"):
                return f"no {fmt} bowling"
            by, flat = scoped_clips(WB.scope_playlists(P, fmt, target))
            src = write_clips(web, f"bowling_{pid}.clips.json", flat)
            ctx = {"scope_clips": by, "img": img(pid), "planner": planner, "built": built,
                   "back_href": back_bowl[0], "back_label": back_bowl[1],
                   "rec_note": DT.label(dom) if dom else ""}
            body, hp, title = WB.wb_bowler_page(pid, P, ctx, fmt)
            open(os.path.join(web, f"bowling_{pid}.html"), "w", encoding="utf-8").write(
                page(title, body, hp, fields_v=fields_v, snippet=_snippet(flat, src)))
            return "bowling"
        Ps = bowler_profiles(pid, fmt=fmt, level=level, before=before)
        if not Ps.get("All"):
            return f"no {fmt} bowling"
        from playlists import build_playlists
        pls, titles = {}, {}
        for H in ("All", "RHB", "LHB"):          # each hand's reels from that hand's own profile
            if Ps.get(H):
                b = build_playlists(Ps[H], cap=8, target_country=target)
                pls[H.lower()], titles[H.lower()] = b["playlists"], dict(b["meta"].get("titles") or {})
        # the cards' other reels: boundaries to each hand, and the hand-free Variations and Front on
        # on the All tab (the gate holds the first to the bowler and hand, the others as hand-cut)
        hw = {"rhb": "right-handers", "lhb": "left-handers"}
        for h in ("rhb", "lhb"):
            items = _sidecar_items((((extra["bdy"].get("bowlers") or {}).get(pid) or {}).get(h) or {}).get("clips"))
            if items and h in pls:
                pls[h]["boundaries"], titles[h]["boundaries"] = items, f"Boundaries to {hw[h]}"
        for k, src_, word in (("variations", extra["var"], "Variations"), ("fronton", extra["fro"].get("bowlers") or {}, "Front on")):
            items = _sidecar_items(((src_ or {}).get(pid) or {}).get("clips"), word)
            if items and "all" in pls:
                pls["all"][k], titles["all"][k] = items, word
        by, flat = scoped_clips(pls, titles)
        src = write_clips(web, f"bowling_{pid}.clips.json", flat)
        ctx = bowler_ctx(pid, Ps, os.path.join(web, "pics"), plan=plans.get(pid), img=img(pid),
                         planner=planner, built=built, back=back_bowl, opp=opp)
        ctx["scope_clips"] = by
        ctx["swing"] = swings.get(str(pid)) or {}
        bf, nclip = bowl_ball_file(pid, Ps, before)
        ctx["balls_src"] = write_balls(web, f"bowl_{pid}.json", bf)
        body, hp, title = bowler_page(pid, Ps, ctx)
        open(os.path.join(web, f"bowling_{pid}.html"), "w", encoding="utf-8").write(
            page(title, body, hp, fields_v=fields_v, snippet=_snippet(flat, src), cards_v=cards_v))
        return f"bowling, {len(bf['balls']):,} balls, {nclip:,} with vision"

    def one_batter(pid):
        # as the packs decide it (build_pack_extras): a batter whose clips are scoped to Cricket-21
        # has no record at this level, and is profiled from Cricket-21 as well
        meta = batters.get(pid) or {}
        source = "both" if any(str(v).startswith("C21:") for k, v in meta.items() if k.startswith("clip_scope_")) else "warehouse"
        dom = no_odi(pid, "bat")
        Pb = batter_profiles(pid, fmt=fmt, level=DT.LEVEL if dom else level, source=source,
                             groups=groups if fmt == "Test" else None, before=before)
        if not Pb.get("All"):
            return f"no {fmt} batting"
        from playlists import build_batting_playlists
        pls = {"all": build_batting_playlists(Pb["All"], cap=8)}
        for g, _l in BAT_GROUPS:                 # each type tab's reels from that type's own rows
            if Pb.get(g):
                pls[g] = build_batting_playlists(Pb[g], cap=8)
        titles = {}
        if fmt == "Test":
            # boundaries against each exact type, as on the cards (build_boundary_reels.py). A reel the
            # builder widened to the family is left off: a type tab plays that type alone
            for g, e in ((((extra["bdy"].get("batters") or {}).get(pid) or {}).get("groups")) or {}).items():
                if g in pls and e.get("scope") == g:
                    items = _sidecar_items(e.get("clips"))
                    if items:
                        pls[g]["boundaries"] = items
                        titles.setdefault(g, {})["boundaries"] = f"Boundaries v {dict(BAT_GROUPS).get(g, g).lower()}"
        by, flat = scoped_clips(pls, titles)
        src = write_clips(web, f"batting_{pid}.clips.json", flat)
        ctx = batter_ctx(pid, Pb, os.path.join(web, "pics"), img=img(pid), planner=planner,
                         built=built, back=back_bat, opp=opp, fmt=fmt,
                         field_rows={g: rows[pid] for g, rows in overview.items() if pid in rows})
        ctx["scope_clips"] = by
        ctx["groups"] = groups
        ctx["shot_types"] = (shot_types.get(pid) or {}).get("groups") or {}
        if dom:
            ctx["rec_note"] = DT.label(dom)
        said = "batting"
        if fmt == "Test":
            bf, nclip = bat_ball_file(pid, Pb, before)
            ctx["balls_src"] = write_balls(web, f"bat_{pid}.json", bf)
            said += f", {len(bf['balls']):,} balls, {nclip:,} with vision"
        body, hp, title = batter_page(pid, Pb, ctx)
        open(os.path.join(web, f"batting_{pid}.html"), "w", encoding="utf-8").write(
            page(title, body, hp, fields_v=fields_v, snippet=_snippet(flat, src), cards_v=cards_v if fmt == "Test" else None))
        return said

    # A warehouse timeout part-way through a squad (seen 12-10-2026, after six bowlers) costs that
    # player one retry, then is reported at the end; it does not stop the rest of the squad.
    failed = []
    for kind, people, fn in (("bowling", bowlers, one_bowler), ("batting", batters, one_batter)):
        if kind not in kinds:
            continue
        for pid, meta in order(people):
            pid = str(pid)
            if only and pid not in only:
                continue
            t0 = time.time()
            for attempt in (1, 2):
                try:
                    what = fn(pid)
                    print(f"  {meta.get('name')}: {what}, {time.time() - t0:.0f} s", flush=True)
                    break
                except Exception as exc:
                    print(f"  {meta.get('name')}: {kind} failed ({type(exc).__name__}: {str(exc)[:120]})"
                          + (", trying once more" if attempt == 1 else ""), flush=True)
                    if attempt == 2:
                        failed.append(f"{meta.get('name')} ({kind})")
                    else:
                        time.sleep(20)
    if failed:
        print("NOT BUILT: " + ", ".join(failed), flush=True)
    if not only:
        from build_coach_site import _tiers
        gone = {p for p, t in _tiers(entry).items() if t == "withdrawn"}

        # every page on disk, not just this run's: a batting-only rebuild keeps the bowlers listed;
        # a withdrawn player keeps their report and says so (Tom, 13-11-2026)
        def listed(people, kind, what):
            return [(meta.get("name") or pid, what(meta) + (" · withdrawn" if str(pid) in gone else ""),
                     f"{kind}_{pid}.html", img(str(pid))) for pid, meta in order(people)
                    if os.path.exists(os.path.join(web, f"{kind}_{pid}.html"))]
        rows_b = listed(bowlers, "bowling", lambda m: str(m.get("type") or "Bowler"))
        rows_t = listed(batters, "batting", lambda m: "Left-hander" if str(m.get("hand") or "").upper().startswith("L")
                        else "Right-hander")
        body = _index("Reports, new look", f"{entry.get('name') or slug} · {fmt} reports",
                      [("Their bowlers", rows_b), ("Their batters", rows_t)],
                      ("../index.html", entry.get("name") or "Scouting"))
        open(os.path.join(web, "index.html"), "w", encoding="utf-8").write(page("Reports, new look", body, {}))
    return web


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="Write the web reports for a series into the coach build.")
    ap.add_argument("slug")
    ap.add_argument("--only", nargs="*", help="player ids (skips the index)")
    ap.add_argument("--kinds", nargs="*", default=["bowling", "batting"])
    ap.add_argument("--reuse-pics", action="store_true", help="keep over/round pictures already drawn")
    ap.add_argument("--before", help="ISO date: every record cut there (during a series, its first Test)")
    ap.add_argument("--out", help="a coach build folder other than coach_build (a draft)")
    a = ap.parse_args()
    REUSE_PICS = a.reuse_pics
    if a.before:
        import re as _re
        if not _re.fullmatch(r"\d{4}-\d{2}-\d{2}", a.before):
            ap.error("--before takes an ISO date, YYYY-MM-DD")
    print(build(a.slug, out_root=a.out, only=set(a.only) if a.only else None, kinds=tuple(a.kinds), before=a.before))
