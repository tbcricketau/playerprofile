"""
build_player_site.py — build the PLAYER site: a roster of OUR squad, each name opening that player's
own pack (batting always; bowling for bowlers + all-rounders) plus their vs-opponent vision.
See INDIVIDUALIZATION_PLAN.md. Driven by squads.json + players.json (written by build_squad.py).

This is the SCAFFOLD: structure, navigation and pack shells only — the sections carry "coming soon"
placeholders until the assembly-from-scouting-report step lands.

Usage:
    .\\venv\\Scripts\\python.exe build_player_site.py                 # build player_site/
    .\\venv\\Scripts\\python.exe build_player_site.py --out player_site
"""
import argparse
import html
import json
import os
import re
import sys

from site_render import page as _page, TIER_CHIP, TIER_META
from photos import get_photo_data_uri, get_photo_path
from cricket_core.lookups import team_flag, country_code
from cricket_core.flags import flag_img_tag

# When the squad is locked in, set DROP_FRINGE=True (or CRICKET_DROP_FRINGE=1) to retire the
# provisional 'Fringe' marker — those players then read as plain squad, no chip.
DROP_FRINGE = os.environ.get("CRICKET_DROP_FRINGE", "") in ("1", "true", "True")


def _tier_chip(tier):
    """Squad-status chip (Most likely XI / In the squad / Fringe) for a pack. Fringe is hidden
    once DROP_FRINGE is set; an unknown/absent tier shows nothing."""
    tier = (tier or "").lower()
    if tier == "fringe" and DROP_FRINGE:
        return ""
    if tier not in TIER_CHIP or tier in ("reference", "test"):
        return ""
    return f'<span class="tier {tier}">{html.escape(TIER_CHIP[tier])}</span>'

# "file": pages reference img/{pid}.png (copied at build, lazy-loaded — keeps the roster page
# a few tens of KB instead of megabytes of inlined base64, which lagged on phone data).
# "datauri": inline images — only for the single-file preview artifact.
IMG_MODE = "file"
_SITE_IMGS: set = set()      # pids whose photo was copied into the bundle's img/

HERE = os.path.dirname(os.path.abspath(__file__))
SQUADS = os.path.join(HERE, "squads.json")
PLAYERS = os.path.join(HERE, "players.json")
CARDS = os.path.join(HERE, "data", "attack_cards.json")


def _load_cards():
    if os.path.exists(CARDS):
        return json.load(open(CARDS, encoding="utf-8"))
    return {}

N_OPP = 99              # opposition cards per pack — show ALL of them for the full/live build
ROLE_ORDER = [("Batter", "Batters"), ("All-rounder", "All-rounders"),
              ("Bowler", "Bowlers"), ("Unknown", "Unclassified")]
ROLE_CLASS = {"Batter": "squad", "All-rounder": "xi", "Bowler": "reference", "Unknown": "fringe"}

# Player-site-only styling, layered on top of the shared shell.
EXTRA_CSS = """<style>
 .roster{list-style:none;padding:0;margin:0}
 .roster li{padding:12px 14px;border:1px solid #e5e7eb;border-radius:10px;margin:8px 0;background:#fff;
   display:flex;align-items:center;gap:12px;flex-wrap:wrap;box-shadow:0 1px 3px rgba(0,0,0,.04)}
 .roster .rmain{color:#1a1a2e;font-weight:600;flex:1 1 auto;display:flex;align-items:center;gap:12px;min-width:0}
 .avatar{width:44px;height:44px;border-radius:50%;object-fit:cover;background:#eef1f6;flex:0 0 auto;
   display:flex;align-items:center;justify-content:center;font-size:20px;color:#9aa4b2}
 .roster b{display:block;font-size:15px;color:#1a1a2e} .roster .rr{color:#6b7280;font-size:12px;font-weight:400}
 .packchips{margin-left:auto;display:flex;gap:6px;flex-wrap:wrap;flex:0 0 auto}
 @media(max-width:560px){.packchips{margin-left:56px;flex-basis:100%;justify-content:flex-start}}
 .pchip{font-size:12px;font-weight:700;padding:7px 13px;border-radius:8px;text-decoration:none;display:inline-block}
 .pchip.batting{background:#e0e7ff;color:#3730a3} .pchip.batting:hover{background:#c7d2fe}
 .pchip.bowling{background:#fef3c7;color:#92400e} .pchip.bowling:hover{background:#fde68a}
 .rtabs{display:flex;flex-wrap:wrap;gap:8px;margin:-4px 0 16px}
 .rtab{font-size:13px;font-weight:700;padding:6px 15px;border-radius:8px;text-decoration:none;border:1px solid #d5dced;color:#003087;background:#fff}
 .rtab.on{background:#003087;color:#fff;border-color:#003087}
 .phead{display:flex;align-items:center;gap:16px;margin:4px 0 18px}
 .phead .big{width:72px;height:72px;border-radius:50%;object-fit:cover;background:#eef1f6;flex:0 0 auto;
   display:flex;align-items:center;justify-content:center;font-size:32px;color:#9aa4b2}
 .phead h1{margin:0} .phead .role{color:#6b7280;font-size:14px;margin-top:2px}
 .pack{border:1px solid #e5e7eb;border-radius:12px;background:#fff;padding:16px 18px;margin:14px 0;
   box-shadow:0 1px 3px rgba(0,0,0,.04)}
 .pack h2{font-size:16px;color:#003087;margin:0 0 4px} .pack .desc{color:#6b7280;font-size:13px;margin:0 0 10px}
 .soon{color:#9aa4b2;font-style:italic;font-size:13px;border:1px dashed #d5dced;border-radius:8px;
   padding:14px;text-align:center;background:#fafbfc}
 .sblock{border-top:1px solid #eef1f6;padding:10px 0 4px;margin-top:8px}
 .sblock .shead{font-size:14px;font-weight:700;color:#1a1a2e}
 .sblock .smeta{color:#6b7280;font-size:12px;margin:1px 0 7px}
 .ssum{font-size:13.5px;margin:0 0 10px;line-height:1.55}
 details.sblock2{border-top:1px solid #eef1f6;margin-top:8px}
 details.sblock2>summary{list-style:none;cursor:pointer;padding:9px 0 7px;display:flex;flex-wrap:wrap;align-items:baseline;gap:6px}
 details.sblock2>summary::-webkit-details-marker{display:none}
 details.sblock2>summary::before{content:"▸";color:#9aa4b2;font-size:12px;flex:0 0 auto}
 details.sblock2[open]>summary::before{content:"▾"}
 details.sblock2 .sh{font-size:14px;font-weight:700;color:#1a1a2e}
 details.sblock2 .sh .flag{font-size:16px;vertical-align:-1px}
 details.sblock2 .sh .flagcode{font-size:11px;font-weight:700;color:#6b7280;background:#eef1f6;border-radius:4px;padding:1px 5px;vertical-align:1px}
 details.sblock2 .smeta{color:#6b7280;font-size:12px}
 .cwatch{color:#003087;text-decoration:none;font-size:11px;margin-left:3px;white-space:nowrap}
 .dsect{margin-top:18px;padding-top:12px;border-top:1px solid #eef1f6}
 .sgrid{display:grid;grid-template-columns:minmax(0,5fr) minmax(0,4fr);gap:14px;align-items:start}
 @media(max-width:560px){.sgrid{grid-template-columns:1fr}}
 table.ct{border-collapse:collapse;width:100%;font-size:12px}
 table.ct caption{text-align:left;font-size:11px;font-weight:700;color:#6b7280;letter-spacing:.04em;text-transform:uppercase;padding-bottom:4px}
 table.ct th{font-weight:600;color:#6b7280;text-align:left;padding:3px 8px 3px 0;border-bottom:1px solid #e5e7eb;white-space:nowrap}
 table.ct td{padding:4px 8px 4px 0;border-bottom:1px solid #f1f3f7;color:#1a1a2e;font-variant-numeric:tabular-nums}
 table.ct td.num,table.ct th.num{text-align:right}
 table.ct td.dir{font-weight:700;white-space:nowrap}
 table.ct td.dir.more{color:#991b1b} table.ct td.dir.less{color:#075985}
 table.ct td.dir.even{color:#c2c9d4;font-weight:400;font-size:11px}
 table.ct tr:last-child td{border-bottom:0}
 .vwatch{font-size:11px;font-weight:700;color:#003087;text-decoration:none;background:#eef1f6;
   border:1px solid #d5dced;border-radius:6px;padding:2px 8px;margin-left:6px;letter-spacing:0;text-transform:none;
   white-space:nowrap;display:inline-block}
 .vwatch.off{color:#9aa4b2;border-style:dashed;cursor:default}
 .simrow{margin:2px 0 14px;padding:10px 12px;background:#eef3fb;border:1px solid #d5dced;border-radius:10px;display:flex;align-items:center;gap:10px;flex-wrap:wrap}
 .simrow .simnote{color:#6b7280;font-size:12px}
 .relwrap{margin:0}
 .relwrap .relnote{margin:0 0 10px;color:#6b7280;font-size:12px;line-height:1.5}
 .ovwrap{overflow-x:auto;margin:0 0 6px}
 table.ovt{border-collapse:collapse;font-size:13px;width:100%;min-width:560px}
 table.ovt th{text-align:left;font-weight:600;color:#6b7280;padding:5px 8px;border-bottom:1px solid #e5e7eb;white-space:nowrap}
 table.ovt td{padding:7px 8px;border-bottom:1px solid #f4f6f9;vertical-align:top;font-variant-numeric:tabular-nums}
 /* the cell stays a real table-cell — display:flex on a <td> drops it out of the table box model,
    so its bottom border drew at its own content height and the row divider broke in two */
 table.ovt td.obat{vertical-align:top}
 table.ovt .obw{display:flex;align-items:center;gap:8px}
 /* the .bav thumbnail rule is scoped to details.bwl (the opponent cards), so the table needs its
    own or the headshot renders at its natural 440px */
 table.ovt .bav{width:30px;height:30px;border-radius:50%;object-fit:cover;background:#eef1f6;
   flex:0 0 auto;display:flex;align-items:center;justify-content:center;font-size:11px;
   font-weight:700;color:#9aa4b2}
 table.ovt .on{display:flex;flex-direction:column;line-height:1.25}
 table.ovt .on b{color:#1a1a2e} table.ovt .os{color:#6b7280;font-size:11px}
 table.ovt .othin{color:#9ca3af;font-style:italic}
 h4.ovh{margin:14px 0 4px;font-size:13px;color:#003087}
 .fchips{display:inline-flex;flex-wrap:wrap;gap:5px;vertical-align:middle}
 table.ovt tr.ovmain>td{border-bottom:none;padding-bottom:2px}
 table.ovt tr.ovchips>td{padding:4px 8px 10px;border-bottom:1px solid #f1f3f7}
 /* label sits INLINE, not in a fixed gutter — a reserved label column left so little width in a
    narrow field column that "leg-side stock field" wrapped over four lines */
 .ofl{padding:1px 0;font-size:12.5px;line-height:1.45}
 .ofl .ok{font-size:10px;letter-spacing:.06em;text-transform:uppercase;color:#9aa4b2;
   font-weight:650;margin-right:5px}
 .ofl .ov{font-size:12.5px}
 /* share the width deliberately: without this the plan column grows and squeezes the field one */
 table.ovt.ovplan{table-layout:fixed}
 table.ovt.ovplan th:nth-child(1){width:30%}
 table.ovt.ovplan th:nth-child(2){width:38%}
 table.ovt.ovplan th:nth-child(3){width:32%}
 a.fchip{display:inline-block;padding:3px 8px;border:1px solid #cdd6e5;border-radius:999px;
   background:#f5f7fa;color:#003087;font-size:11px;font-weight:600;text-decoration:none;white-space:nowrap}
 a.fchip:hover{background:#e8eef8;border-color:#9fb3d4}
 a.fchip::before{content:"\\25CE";margin-right:4px}
 /* field-map overlay — same interaction as the video modal: click to open, click/Esc to close */
 .fieldlb{position:fixed;inset:0;background:rgba(15,20,32,.82);z-index:9999;display:none;
   align-items:center;justify-content:center;padding:16px}
 .fieldlb.on{display:flex}
 .fieldlb figure{margin:0;background:#fff;border-radius:12px;padding:12px;max-width:92vw;text-align:center}
 .fieldlb img{max-width:min(78vw,520px);max-height:72vh;display:block;margin:0 auto}
 .fieldlb figcaption{margin-top:8px;font-size:13px;font-weight:600;color:#1a1a2e}
 .fieldlb .fclose{margin-top:8px;font-size:12px;color:#6b7280}
 table.reltab{border-collapse:collapse;font-size:13px;width:100%}
 table.reltab th{text-align:left;font-weight:600;color:#6b7280;padding:4px 8px;border-bottom:1px solid #e5e7eb}
 table.reltab td{padding:5px 8px;border-bottom:1px solid #f4f6f9;font-variant-numeric:tabular-nums}
 table.reltab tr.grp td{font-weight:600;color:#1a1a2e;background:#f5f7fa;padding-top:7px}
 table.reltab .thin{color:#9ca3af}
 table.reltab .few{color:#9aa4b2}
 a.relwatch{color:#003087;text-decoration:none;font-size:12px}
 a.relwatch:hover{opacity:.7}
 /* collapsible sections */
 details.pack{border:1px solid #e5e7eb;border-radius:12px;background:#fff;margin:12px 0;box-shadow:0 1px 3px rgba(0,0,0,.04);overflow:hidden}
 details.pack>summary{list-style:none;cursor:pointer;padding:14px 16px;display:flex;align-items:baseline;gap:8px;flex-wrap:wrap}
 details.pack>summary::-webkit-details-marker{display:none}
 details.pack>summary::before{content:"▸";color:#9aa4b2;font-size:13px;transition:transform .15s;flex:0 0 auto}
 details.pack[open]>summary::before{transform:rotate(90deg)}
 details.pack>summary h2{font-size:16px;color:#003087;margin:0;display:inline}
 /* give the title a fixed column above phone width so every section's description starts at the
    same place — otherwise a short title pulls its description left and the boxes look ragged */
 @media(min-width:620px){details.pack>summary h2{flex:0 0 215px}}
 details.pack>summary .desc{color:#6b7280;font-size:12.5px;font-weight:400;margin:0}
 details.pack>.body{padding:0 16px 14px}
 /* per-bowler cards */
 details.bwl{border:1px solid #e5e7eb;border-radius:10px;background:#fff;margin:7px 0}
 details.bwl>summary{list-style:none;cursor:pointer;padding:9px 12px;display:flex;align-items:center;gap:10px}
 details.bwl>summary::-webkit-details-marker{display:none}
 details.bwl .bav{width:38px;height:38px;border-radius:50%;object-fit:cover;background:#eef1f6;flex:0 0 auto;display:flex;align-items:center;justify-content:center;font-size:13px;font-weight:700;color:#9aa4b2}
 details.bwl .bn{flex:1;min-width:0} details.bwl .bn b{font-size:14px;color:#1a1a2e;display:block}
 details.bwl .bn .bt{color:#6b7280;font-size:12px}
 details.bwl .rlink{font-size:13px;font-weight:600;color:#fff;text-decoration:none;background:#003087;padding:7px 14px;border-radius:7px;white-space:nowrap;flex:0 0 auto}
 details.bwl .rlink:hover{background:#00246b}
 .opptier{font-size:14px;font-weight:700;color:#1a1a2e;margin:14px 0 6px;display:flex;align-items:center;gap:8px;padding-left:8px;border-left:3px solid #cbd5e1}
 .opptier:first-child{margin-top:2px} .opptier.xi{border-left-color:#15803d} .opptier.squad{border-left-color:#3730a3} .opptier.fringe{border-left-color:#94a3b8}
 .opptier span{font-size:12px;font-weight:600;color:#6b7280;background:#eef1f6;border-radius:999px;padding:1px 8px}
 details.bwl .bhead{font-size:12px;font-weight:700;white-space:nowrap;padding:2px 9px;border-radius:999px}
 details.bwl .bhead.hard{background:#fee2e2;color:#991b1b} details.bwl .bhead.ok{background:#dcfce7;color:#15803d} details.bwl .bhead.mid{background:#eef1f6;color:#475569}
 details.bwl>.bbody{padding:2px 12px 11px 12px;font-size:13px;line-height:1.5}
 details.bwl>.bbody p{margin:5px 0} details.bwl .k{color:#6b7280}
 ul.afacts{margin:4px 0 8px;padding-left:18px} ul.afacts li{margin:3px 0}
 .cohort{color:#9aa4b2;font-size:11.5px;font-style:italic}
 .vfoot{color:#9aa4b2;font-size:11px;margin:10px 2px 0;line-height:1.45}
</style>"""


def _dfmt(iso):
    """ISO -> day-first dd-mm-yyyy."""
    try:
        y, m, d = iso.split("-")
        return f"{d}-{m}-{y}"
    except Exception:
        return iso


_FLAG = {"more": ("▲ more", "dir more"), "less": ("▼ less", "dir less"),
         "even": ("· even", "dir even"), "thin": ("few balls", "dir even")}


def _plkey(href):
    """The playlist key from a '…-vision.html#key' href (for the in-page modal trigger)."""
    m = re.search(r"#([\w]+)$", href or "")
    return m.group(1) if m else ""


def _vwatch(href, label, cls="vwatch"):
    """A ▶ link that plays IN-PAGE — inline_player_snippet intercepts a.vlink[data-pl] and opens a
    modal over the current page, so closing it returns you to the same report. The '…-vision.html#key'
    href stays as the no-JS fallback."""
    if not href:
        return ""
    k = _plkey(href)
    cls_full = f"{cls} vlink" if k else cls
    dp = f' data-pl="{k}"' if k else ""
    return f'<a class="{cls_full}"{dp} href="{href}">{label}</a>'


def _cells_table(cells, caption, href_for=None):
    rows = []
    for idx, c in enumerate(cells):
        watch = ""
        if c["flag"] == "more" and href_for:
            h = href_for(idx)
            if h:
                watch = " " + _vwatch(h, "▶", cls="cwatch")
        rows.append(
            f'<tr><td>{html.escape(c["label"].capitalize())}{watch}</td>'
            f'<td class="num">{c["pct"]:.0f}%</td><td class="num">{c["ctrl_pct"]:.0f}%</td>'
            f'<td class="{_FLAG[c["flag"]][1]}">{_FLAG[c["flag"]][0]}</td></tr>')
    return (f'<table class="ct"><caption>{html.escape(caption)}</caption>'
            '<tr><th>Ball</th><th class="num">You</th><th class="num">Others</th><th></th></tr>'
            + "".join(rows) + '</table>')


def _dismissals_table(dismissals, vision_href=None):
    rows = "".join(
        f'<tr><td>{html.escape(str(o["bowler"] or "?"))}</td>'
        f'<td>{html.escape(o["how"])}</td>'
        f'<td>{html.escape(o["length"] or "—")}, {html.escape(o["line"] or "—")}</td>'
        f'<td>{html.escape(o["stroke"] or "—")}</td></tr>'
        for o in dismissals)
    watch = (" " + _vwatch(vision_href, "▶ Watch")) if vision_href else ""
    return (f'<table class="ct"><caption>Dismissals{watch}</caption>'
            '<tr><th>Bowler</th><th>How</th><th>Ball</th><th>Shot</th></tr>'
            + rows + '</table>')


def _attack_card_html(card, opp_label, vision=None, cell_vision=None, subject="you"):
    """The 'how previous attacks bowled to you' block — one collapsible series each, with the
    pace plan (left) and spin plan (right) side by side, ▶ on the cells they went at you more,
    and the dismissals. `vision` = {series_i: dismissal href}; `cell_vision` = {(i,fam,idx): href}.
    `subject` = 'you' in the player packs, the player's name on the coach scouting page."""
    if not card or not card.get("series"):
        return ('<div class="soon">Coming soon — will be built from the scouting report.</div>')
    vision, cell_vision = vision or {}, cell_vision or {}
    n = len(card["series"])
    lead = (f"How the last attack bowled to {subject}." if n == 1
            else f"How the last {n} attacks bowled to {subject}.")
    parts = [f'<p class="desc" style="margin-top:8px">{lead}</p>']
    for i, s in enumerate(card["series"]):
        meta = (f'{s["tests"]} Test{"s" if s["tests"] != 1 else ""} · {_dfmt(s["d0"])} → {_dfmt(s["d1"])} · '
                f'{s["balls"]} balls · {s["runs"]} runs · '
                + (f'avg {s["avg"]}' if s.get("avg") is not None else 'not dismissed'))
        # small flag IMAGE (emoji flags render inconsistently across OS); fall back to the code chip
        img = flag_img_tag(s["opp"], height=13)
        flag_html = (f'{img} ' if img
                     else f'<span class="flagcode">{html.escape(country_code(s["opp"]) or "")}</span> ')
        summ = (f'<summary><span class="sh">{flag_html}v {html.escape(s["opp"])}</span>'
                f'<span class="smeta">{meta}</span></summary>')
        # pace column (left)
        if s.get("cells"):
            pace_col = (f'<p class="ssum">{html.escape(s["summary"])}</p>'
                        + _cells_table(s["cells"], "Their pace plan vs your teammates",
                                       lambda idx: cell_vision.get((i, "cells", idx))))
        else:
            pace_col = (f'<p class="ssum" style="color:#6b7280">Too few balls to compare a pace '
                        f'plan ({s["pace_balls"]} balls tracked).</p>')
        # spin gets a side-by-side column ONLY when there's a distinctive spin plan (cells). Otherwise
        # a single CENTRED line under the pace plan states the spin situation plainly (nothing to flag,
        # or not enough spin) — no lopsided half-empty column.
        spin_col, spin_note = "", ""
        if s.get("spin_cells"):
            spin_col = ((f'<p class="ssum">{html.escape(s["spin_summary"])}</p>' if s.get("spin_summary") else "")
                        + _cells_table(s["spin_cells"], "Their spin plan vs your teammates",
                                       lambda idx: cell_vision.get((i, "spin_cells", idx))))
        else:
            msg = (f'Spin: nothing distinctive — {s["spin_balls"]} balls, in line with your teammates.'
                   if s.get("spin_balls", 0) >= 120 else "Not enough spin data to read a spin plan.")
            spin_note = (f'<p class="ssum" style="text-align:center;color:#6b7280;margin-top:12px">{msg}</p>')
        body = [f'<div class="sgrid"><div>{pace_col}</div><div>{spin_col}</div></div>' if spin_col
                else pace_col]
        if spin_note:
            body.append(spin_note)
        if s.get("dismissals"):
            body.append('<div class="dsect">' + _dismissals_table(s["dismissals"], vision.get(i)) + '</div>')
        op = " open" if i == 0 else ""
        parts.append(f'<details class="sblock2"{op}>{summ}<div class="sbody">{"".join(body)}</div></details>')
    return "".join(parts)


def _slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


# The FORMAT of the pack being built. Set once per squad in build() — it is a property of the
# whole pack, not of each card, and threading it through five layers of HTML helpers buys no
# extra correctness. Used for the inline headshot kit and for labelling head-to-head footage
# that came from another format.
#
# The default is None, NOT "test". `_avatar` used to default to "test" and not one of its five
# callers passed anything, so every inline headshot in an ODI pack showed the player in Test
# whites while the store held their ODI shot. A default that silently picks a format is the same
# shape of bug as the group filter that silently picked every delivery: None means "no preference"
# and the store falls back through what it has.
_PACK_FMT = None


def _avatar(pid, cls, initials, fmt=None, name=None):
    fmt = fmt or _PACK_FMT
    if pid and IMG_MODE == "file":
        if str(pid) in _SITE_IMGS:
            return f'<img class="{cls}" src="img/{pid}.png" alt="" loading="lazy">'
    elif pid:
        uri = get_photo_data_uri(pid, fmt=fmt, name=name)
        if uri:
            return f'<img class="{cls}" src="{uri}" alt="">'
    return f'<span class="{cls}">{html.escape(initials)}</span>'


def _initials(name):
    parts = [p for p in name.split() if p]
    return (parts[0][0] + parts[-1][0]).upper() if len(parts) >= 2 else (parts[0][:2].upper() if parts else "??")


def _roster_body(meta, roster):
    """roster: list of (pid, rec). Grouped by role."""
    by_role = {}
    for pid, rec in roster:
        by_role.setdefault(rec.get("role", "Unknown"), []).append((pid, rec))
    sections = []
    for role, heading in ROLE_ORDER:
        group = by_role.get(role)
        if not group:
            continue
        items = []
        for pid, rec in group:
            name = rec.get("name", pid)
            sl = _slug(name)
            bts = rec.get("bowl_types", [])
            chips = [f'<a class="pchip batting" href="{sl}-batting.html">Batting</a>']
            for bt in bts:
                lbl = "Bowling" if len(bts) == 1 else f"Bowling: {bt.capitalize()}"
                chips.append(f'<a class="pchip bowling" href="{sl}-bowling-{bt}.html">{lbl}</a>')
            items.append(
                f'<li><span class="rmain">'
                f'{_avatar(pid, "avatar", _initials(name), name=name)}'
                f'<span><b>{html.escape(name)}</b>'
                f'<span class="rr">{html.escape(role)}</span></span></span>'
                f'<span class="packchips">{"".join(chips)}</span></li>')
        sections.append(f'<h2 class="tierhead {ROLE_CLASS.get(role,"squad")}">{heading}'
                        f'<span>{len(group)}</span></h2><ul class="roster">{"".join(items)}</ul>')
    lead = html.escape(meta.get("opposition") or meta.get("name", ""))
    return (EXTRA_CSS + f'<h1>Player packs</h1><p class="lead">{lead} · tap <b>Batting</b> or '
            '<b>Bowling</b></p>'
            + "".join(sections)
            + '<p class="note">Batting: how their attack will come at you. Bowling: how to bowl to '
              'each of their batters. Both carry footage of the real meetings — video links refresh '
              'periodically.</p>')


def _pack_section(title, desc, inner=None, open=True):
    """A collapsible pack section (details/summary)."""
    body = inner or '<div class="soon">Coming soon — will be built from the scouting report.</div>'
    return (f'<details class="pack"{" open" if open else ""}>'
            f'<summary><h2>{html.escape(title)}</h2>'
            f'<span class="desc">{html.escape(desc)}</span></summary>'
            f'<div class="body">{body}</div></details>')


# ── Per-opposition-bowler matchup (SCOUTING_REBUILD.md we_bat direction) ──────────
def _opp_key(slug):
    """Which opposition data files this series reads. See squads.opp_key — the default is the
    slug's first token, overridable so two live squads facing the same opponent in different
    formats (india-a-4day-2026 / india-a-od-2026) do not share one store, h2h and overview set."""
    from squads import opp_key
    return opp_key(slug, SQUADS)


def _matchups(slug):
    """{our_batter_id: [we_bat cells]} sorted most-dangerous first, from the matchup store."""
    try:
        from cricket_core.config import project_path
        opp = _opp_key(slug)
        p = os.path.join(project_path("matchupmodel"), "data", f"matchup_store_{opp}.json")
        store = json.load(open(p, encoding="utf-8"))
        by_bat = {}
        for c in store.get("we_bat", []):
            if c.get("sim_avg") is not None:
                by_bat.setdefault(c["batter_id"], []).append(c)
        for cells in by_bat.values():
            cells.sort(key=lambda c: c["sim_avg"])         # lowest exp avg = most dangerous
        return by_bat
    except Exception:
        return {}


def _opp_roster(slug):
    """({bowler_id: (name, type)}, {batter_id: (name, hand)}) for the opposition, from the store.
    Used only as a roster + labels — no matchup numbers reach the player packs."""
    try:
        from cricket_core.config import project_path
        opp = _opp_key(slug)
        p = os.path.join(project_path("matchupmodel"), "data", f"matchup_store_{opp}.json")
        store = json.load(open(p, encoding="utf-8"))
        bowlers, batters = {}, {}
        for c in store.get("we_bat", []):
            bowlers.setdefault(c["bowler_id"], (c["bowler"], c.get("bowler_type", "")))
        for c in store.get("they_bat", []):
            batters.setdefault(c["batter_id"], (c["batter"], c.get("bat_hand", "")))
        # series.json is the squad roster of record: union in any named squad member the sim store
        # lacks (uncapped players with no profile) so they still get a roster card, flagged no-data.
        cfg_path = os.path.join(HERE, "series.json")
        if os.path.exists(cfg_path):
            cfg = json.load(open(cfg_path, encoding="utf-8"))
            base = slug.split("-")[0]              # CA XI slug reuses the base opponent's roster
            match = next((s for s in cfg.get("series", []) if s.get("slug") == slug), None) \
                or next((s for s in cfg.get("series", []) if s.get("slug", "").startswith(base + "-")), None)
            for s in ([match] if match else []):
                for g in s.get("groups", []):
                    is_bat = "batters" in g["slug"] or g.get("bowl_group") or g.get("kind") == "batting"
                    for r in g.get("reports", []):
                        rid = str(r["id"])
                        if is_bat:
                            batters.setdefault(rid, (r.get("name", rid), (r.get("hand", "") or "").upper()))
                        else:
                            bowlers.setdefault(rid, (r.get("name", rid), ""))
        # ...and the pin. `roster_check` passes a pinned player the store lacks (under the sim
        # floor, footage-only by design), but a Test series lists only bowler groups, so a pinned
        # BATTER outside the store had no card on any pack: Matthew Breetzke, 15-10-2026.
        pin_path = os.path.join(project_path("matchupmodel"), "data", f"opp_squad_{opp}.json")
        if os.path.exists(pin_path):
            pin = json.load(open(pin_path, encoding="utf-8"))
            names = pin.get("names", {})
            for rid in pin.get("batters", []):
                batters.setdefault(str(rid), (names.get(str(rid), str(rid)), ""))
            for rid in pin.get("bowlers", []):
                bowlers.setdefault(str(rid), (names.get(str(rid), str(rid)), ""))
        return bowlers, batters
    except Exception:
        return {}, {}


def _scouting_urls(series_slug, up="../"):
    """({bowler_id: {hand: url}}, {batter_id: url}, {batter_id: {group: url}}) — the player-mode
    scouting reports in the assembled bundle. Bowler reports are hand-specific; batter reports have
    a combined overview plus per-bowler-type ('_vs_{group}') variants a bowler links type-scoped."""
    import glob
    from publish_site import _LEVEL_DIRS, _fmt_key, _level_key

    # The series' format, from the SQUAD (a squad is picked for a format). Batter reports are named
    # `_batting_{fmt}_{hand}[_vs_{group}]`, and without filtering on it a batter with both a Test
    # and an ODI report resolved to whichever glob returned last — arbitrary, and silently the
    # wrong format's numbers on a pack.
    try:
        _sq = json.load(open(SQUADS, encoding="utf-8")).get(series_slug, {})
        _sfmt = _fmt_key(_sq.get("format"))
        _slvl = _level_key(_sq.get("level"))
    except Exception:
        _sfmt, _slvl = "test", "international"
    _bat_tag = f"_batting_{_sfmt}_"

    # Which folder publish_site actually baked each bowler into, taken from series.json rather than
    # inferred. The old code assumed "bowlers-vs-{hand}", which is only true because the Test series
    # groups happen to be named that — a white-ball group is "bowlers" (no hand split), so every
    # link would have pointed at a folder that does not exist.
    grp_of = {}
    try:
        cfg = json.load(open(os.path.join(HERE, "series.json"), encoding="utf-8"))
        for s in cfg.get("series", []):
            if s.get("slug") != series_slug:
                continue
            for g in s.get("groups", []):
                gf = _fmt_key(g.get("format") or s.get("format"))
                for r in g.get("reports", []):
                    hand = r.get("hand", "all") if gf == "test" else "all"
                    grp_of[(str(r["id"]), hand)] = g["slug"]
    except Exception:
        pass

    bowl, bat, bat_groups = {}, {}, {}
    # One report per (player, hand/group) — and when two FILES claim the same one, the newer render
    # wins and the clash is printed. Nishant Sindhu was rendered as `nishant_sindu_*` (07-09) and
    # `nishant_sindhu_*` (11-09); the glob order (alphabetical) picked the stale spelling for three
    # of his four plans, every link resolved, and every gate passed. Never pick by glob order.
    seen = {}                                        # (kind, id, sub) -> (mtime, url)

    def _keep(kind, bid, sub, url, sc_path):
        mt = os.path.getmtime(sc_path)
        prev = seen.get((kind, bid, sub))
        if prev and prev[1] != url:
            keep_new = mt > prev[0]
            print(f"  !! DUPLICATE {kind} report for {bid} [{sub}]: keeping "
                  f"{os.path.basename(url if keep_new else prev[1])} (newer), ignoring "
                  f"{os.path.basename(prev[1] if keep_new else url)}")
            if not keep_new:
                return False
        seen[(kind, bid, sub)] = (mt, url)
        return True
    # Scan every format's output dir — the white-ball builders write to reports/odi and reports/t20,
    # so a glob of reports/ alone finds no ODI report at all.
    # …and only this series' LEVEL. An A-team pack must link the A-team report, not the senior
    # one for the same player in the same format — they are different cricket under one filename,
    # separated by the folder they render into (reports/ vs reports/ateam/).
    _dirs = _LEVEL_DIRS[_slvl]
    for _fmt, _dir in _dirs.items():
        # …and only this series' FORMAT. The batting loop below filters on `_batting_{fmt}_`; this
        # loop did not, and gated only on "is the player in this series' groups" — so a player in
        # two live squads (Markram, Bosch, Coetzee, Maharaj, Jansen on 28-09-2026: both the ODI and
        # the Test squad) had his Test report and his ODI report claim ONE key, and `_keep` handed
        # both packs whichever was rendered last. An ODI pack linking a Test bowling report resolves,
        # carries no reel for the hand audit, and is not a batter plan for the scope gate: every
        # gate passed it. It only surfaced because the duplicate detector prints its choice.
        if _fmt != _sfmt:
            continue
        for sc in glob.glob(os.path.join(_dir, "*.playlists.json")):
            base = os.path.basename(sc)[: -len(".playlists.json")]
            try:
                meta = json.load(open(sc, encoding="utf-8")).get("meta", {})
            except Exception:
                continue
            if not ("_bowling_" in base and meta.get("bowler_id")):
                continue
            bid = str(meta["bowler_id"])
            # A Test report is hand-specific; ODI/T20 carry both hands inside one report.
            hand = ("lhb" if base.endswith("_lhb")
                    else "rhb" if base.endswith("_rhb") else "all")
            grp = grp_of.get((bid, hand))
            if not grp:
                continue                        # not in this series' groups — not ours to link
            # link the reduced PLAYER-MODE report (matchup verdicts stripped), not the coach cut
            variant = ".pmode.html" if os.path.exists(
                os.path.join(_dir, f"{base}.pmode.html")) else ".html"
            url = f"{up}scouting/{series_slug}/{grp}/{base}{variant}"
            if _keep("bowling", bid, hand, url, sc):
                bowl.setdefault(bid, {})[hand] = url

    _bat_dir = _dirs["test"]        # batting reports render to the level's root folder
    for sc in glob.glob(os.path.join(_bat_dir, "*.playlists.json")):
        base = os.path.basename(sc)[: -len(".playlists.json")]
        try:
            meta = json.load(open(sc, encoding="utf-8")).get("meta", {})
        except Exception:
            continue
        if _bat_tag in base and meta.get("batter_id"):
            bid = str(meta["batter_id"])
            m = re.search(r"_vs_([a-z_]+)$", base)     # a per-bowler-type player report
            variant = ".pmode.html" if os.path.exists(
                os.path.join(_bat_dir, f"{base}.pmode.html")) else ".html"
            url = f"{up}scouting/{series_slug}/batters/{base}{variant}"
            if m:
                if _keep("batting", bid, m.group(1), url, sc):
                    bat_groups.setdefault(bid, {})[m.group(1)] = url
            elif _keep("batting", bid, "combined", url, sc):
                bat[bid] = url                         # the combined overview (fallback link)
    return bowl, bat, bat_groups


_TYPESTR_TO_GROUP = {
    "right pace": "right_pace", "left pace": "left_pace",
    "off-spin": "off_spin", "off spin": "off_spin",
    "leg-spin": "leg_spin", "leg spin": "leg_spin", "leg break": "leg_spin",
    "left-arm orthodox": "left_orthodox", "left orthodox": "left_orthodox", "slow left-arm orthodox": "left_orthodox",
    "left-arm wrist": "left_unorthodox", "left unorthodox": "left_unorthodox", "left-arm unorthodox": "left_unorthodox",
}
_PACE_GROUPS = {"right_pace", "left_pace"}


_OV_LABEL = {"pace": "pace", "spin": "spin", "left_pace": "left-arm pace",
             "right_pace": "right-arm pace", "off_spin": "off spin", "leg_spin": "leg spin",
             "left_orthodox": "left-arm orthodox", "left_unorthodox": "left-arm wrist spin"}


def _load_overview(slug, group):
    """Structured overview rows for this bowler's own type, falling back to the broad pace/spin set
    when their exact type hasn't been built. None if neither exists."""
    opp = _opp_key(slug)
    for g in (group, "spin" if str(group).endswith(("spin", "orthodox", "unorthodox")) else "pace"):
        p = os.path.join(HERE, "data", f"overview_{g}_{opp}.json") if g else None
        if p and os.path.exists(p):
            ov = json.load(open(p, encoding="utf-8"))
            # An exact-type file where NOT ONE batter carries a plan is worse than the broad set.
            # India A's four-day batters faced no leg spin at all in either source, so the leg-spin
            # overview built 2026-09-12 had 0 plans of 10, and because the file existed Jason
            # Sangha's pack would have swapped the spin plans it had for a column of "No record vs
            # leg spin". A partial file stays (each empty row says why). The macro file labels
            # itself, so the section still says which bowling type its plans are for.
            if g == group and g not in ("pace", "spin") and not any(
                    r.get("plan") for r in ov.get("rows") or []):
                continue
            return ov
    return None


_FIELD_LIGHTBOX = """
<div class="fieldlb" id="fieldlb"><figure>
  <img id="fieldlbimg" src="" alt="Suggested field">
  <figcaption id="fieldlbcap"></figcaption>
  <div class="fclose">Tap anywhere to close</div>
</figure></div>
<script>
(function(){
  var lb=document.getElementById('fieldlb');
  if(!lb) return;
  document.addEventListener('click', function(e){
    var a = e.target.closest && e.target.closest('[data-field]');
    if(a){
      e.preventDefault(); e.stopPropagation();
      document.getElementById('fieldlbimg').src = a.getAttribute('data-field');
      document.getElementById('fieldlbcap').textContent = a.getAttribute('data-fcap')||'';
      lb.classList.add('on');
      return;
    }
    if(lb.classList.contains('on')) lb.classList.remove('on');
  }, true);
  document.addEventListener('keydown', function(e){
    if(e.key==='Escape') lb.classList.remove('on');
  });
})();
</script>"""


def _strip_plan_prefix(plan, label):
    """The column header names the bowler type, so the cell shouldn't repeat "Plan for X:" on
    every row. Returns the plan from "bowl …" onward, sentence-cased."""
    pre = f"Plan for {label}: "
    if plan and plan.startswith(pre):
        rest = plan[len(pre):]
        return rest[:1].upper() + rest[1:]
    return plan


# Batting order, near enough: the role band from their modal Test position. Players asked for the
# lists to read down the order rather than by sample size, so this sorts WITHIN each squad tier.
_ROLE_RANK = {"Opener": 0, "Top order": 1, "Middle order": 2, "Lower order": 3}


def _bat_rank(role, order=0):
    """Sort key — role band, then balls faced, so two openers stay in a sensible order and anyone
    without a role (uncapped, no Test position on record) falls to the bottom of their tier."""
    return (_ROLE_RANK.get(role, 4), -(order or 0))


def _overview_section(ov, opp):
    """The whole opposition on one page, inline in the pack: a headshot + the plan and field per
    batter, then how they score and get out. Rendered here rather than linked so the pack stays
    self-contained (a link out to the coach site's series page 404s from the bundle)."""
    if not ov or not ov.get("rows"):
        return ""
    label, mb = ov.get("label", "this type"), ov.get("min_balls", 60)
    plan_rows = []
    for r in ov["rows"]:
        av = _avatar(r.get("bid"), "bav", _initials(r["name"]), name=r["name"])
        who = (f'<td class=obat><div class=obw>{av}<span class=on><b>{html.escape(r["name"])}</b>'
               f'<span class=os>{html.escape(r.get("sub") or "")}</span></span></div></td>')
        chips = ""
        if (r.get("balls") or 0) < mb:
            if r.get("error"):
                cell = ('<td colspan=2 class=othin>Profile could not be built — a pipeline failure, '
                        'not a gap in their record.</td>')
            elif r.get("balls"):
                cell = (f'<td colspan=2 class=othin>Only {r["balls"]} balls faced vs '
                        f'{html.escape(label)} — too little to set a plan from.</td>')
            else:
                cell = f'<td colspan=2 class=othin>No record vs {html.escape(label)}.</td>'
        else:
            plan = _strip_plan_prefix(r.get("plan"), label)
            chips = "".join(
                f'<a class="fchip" href="#" data-field="img/fields/{html.escape(fi["file"])}" '
                f'data-fcap="{html.escape(r["name"])} — {html.escape(fi["label"])}">'
                f'{html.escape(fi["label"])}</a>' for fi in (r.get("fields") or []))
            fp = r.get("field")
            if fp:
                fcell = "".join(
                    f'<div class=ofl><span class=ok>{k}</span><span class=ov>{html.escape(v)}</span></div>'
                    for k, v in (("Set", fp.get("set")), ("Move", fp.get("move")),
                                 ("Spare", fp.get("spare"))) if v)
            else:
                fcell = '<span class=othin>Too few balls to set a field.</span>'
            cell = (f'<td>{plan or "<span class=othin>No clear length/line target.</span>"}</td>'
                    f'<td>{fcell}</td>')
        # the field buttons run full width UNDER the row — stacked in the cell they dragged the
        # row's height out and left dead space beside the photo
        # no label on this row — the section description says what the ◎ buttons do, so repeating
        # "Fields" above every strip just cost vertical space
        tail = (f'<tr class=ovchips><td colspan=3>'
                f'<span class=fchips>{chips}</span></td></tr>') if chips else ""
        plan_rows.append(f'<tr class="{"ovmain" if chips else ""}">{who}{cell}</tr>{tail}')

    thr = []
    for r in ov["rows"]:
        t = r.get("threat")
        av = _avatar(r.get("bid"), "bav", _initials(r["name"]), name=r["name"])
        who = (f'<td class=obat><div class=obw>{av}<span class=on>'
               f'<b>{html.escape(r["name"])}</b></span></div></td>')
        if not t:
            thr.append(f'<tr>{who}<td colspan=6 class=othin>No record vs {html.escape(label)}.</td></tr>')
            continue
        # every row is rated however few its balls, which the Balls column states (Tom, 10-11-2026)
        bpd = f'{t["bpd"]:.0f}' if t.get("bpd") else f'<span class=othin>{t.get("n_out", 0)} out</span>'
        f_ = f'{t["false_pct"]:.1f}%' if t.get("false_pct") is not None else '<span class=othin>—</span>'
        thr.append(f'<tr>{who}<td>{t["balls"]}</td><td>{bpd}</td><td>{f_}</td>'
                   f'<td>{html.escape(t["area"]) if t.get("area") else "—"}</td>'
                   f'<td>{html.escape(t["short"]) if t.get("short") else "<span class=othin>too few</span>"}</td>'
                   f'<td>{html.escape(t["top_out"]) if t.get("top_out") else "—"}</td></tr>')

    inner = (f'<div class=ovwrap><table class="ovt ovplan">'
             f'<tr><th>Batter</th><th>Plan for {html.escape(label)}</th><th>Field</th></tr>'
             f'{"".join(plan_rows)}</table></div>'
             f'<h4 class=ovh>How they score and get out</h4>'
             f'<div class=ovwrap><table class=ovt>'
             f'<tr><th>Batter</th><th>Balls</th><th>BPD</th><th>False shot</th><th>Scores mostly</th>'
             f'<th>Vs the short ball</th><th>Most often out</th></tr>{"".join(thr)}</table></div>')
    has_maps = any(r.get("fields") for r in ov["rows"])
    return _pack_section(
        "Overall opposition overview",
        f"All {opp} batters on one page vs {label}, field options, how they score and get out. "
        f"The ◎ buttons open a field map.",
        inner=inner, open=False) + (_FIELD_LIGHTBOX if has_maps else "")


def _our_bowl_groups(slug):
    """{our_bowler_id: {'pace': group, 'spin': group}} — the exact batter-report group to link for
    each of our bowlers' pace / spin, from their type in the matchup store's they_bat rows."""
    out = {}
    try:
        from cricket_core.config import project_path
        opp = _opp_key(slug)
        store = json.load(open(os.path.join(project_path("matchupmodel"), "data",
                                             f"matchup_store_{opp}.json"), encoding="utf-8"))
        for c in store.get("they_bat", []):
            g = _TYPESTR_TO_GROUP.get(str(c.get("bowler_type", "")).strip().lower())
            if g:
                out.setdefault(str(c["bowler_id"]), {})["pace" if g in _PACE_GROUPS else "spin"] = g
    except Exception:
        pass
    # players.json can name the group directly — domestic bowlers have no sim profile, so the store
    # can't type them, and without this their footage/report links fall back to the broad set
    try:
        for pid, rec in json.load(open(PLAYERS, encoding="utf-8")).items():
            if rec.get("bowl_groups"):
                out.setdefault(str(pid), {}).update(rec["bowl_groups"])
    except Exception:
        pass
    return out


def _our_hands(slug):
    """{our_batter_id: 'lhb'/'rhb'} from the matchup store's we_bat rows."""
    try:
        from cricket_core.config import project_path
        opp = _opp_key(slug)
        p = os.path.join(project_path("matchupmodel"), "data", f"matchup_store_{opp}.json")
        store = json.load(open(p, encoding="utf-8"))
        out = {}
        for c in store.get("we_bat", []):
            h = str(c.get("bat_hand", "")).strip().upper()
            out[c["batter_id"]] = "lhb" if (h.startswith("L") or "LEFT" in h) else "rhb"
        return out
    except Exception:
        return {}


def _opp_card(bid, name, sub, facts, vision_href, h2h_row, h2h_verb, opp_vision=None, report_url=None,
              kinds=None, tier=None, limited=None, xhand=None, general=None):
    """A per-opponent card in a PLAYER report: the distilled 'what they're about' facts (type-scoped
    by the caller), a link to the reduced PLAYER-MODE report on this opponent, video of their stock
    ball + wicket balls, and neutral footage against them. NO good/poor matchup verdict. `kinds`
    scopes which vision buttons show — an all-rounder carries both bowler (stock/wicket) and batter
    (scoring/dismissal) clips, but a bowler card must only offer the bowling ones (and vice versa).
    `tier` = the opposition player's squad status (Most likely XI / In the squad / Fringe).
    `limited` = kinds whose footage isn't the exact thing asked for (a wider bowler type, or a
    white-ball match) — starred, so nobody reads a fallback reel as the real sample."""
    opp_vision = opp_vision or {}
    limited = limited or set()
    rl = (f'<a class="rlink" href="{report_url}" onclick="event.stopPropagation()" '
          f'title="full report on {html.escape(name)}">View report</a>') if report_url else ""
    av = _avatar(bid, "bav", _initials(name), name=name)
    summ = (f'<summary>{av}<span class="bn"><b>{html.escape(name)} {_tier_chip(tier)}</b>'
            f'<span class="bt">{html.escape(sub or "")}</span></span>{rl}</summary>')
    lines = []
    if facts:
        # facts are generated (distilled facts / report summary points with bold lead-ins) — trusted HTML
        lines.append('<ul class="afacts">' + "".join(f'<li>{f}</li>' for f in facts) + '</ul>')
    elif (opp_vision or {}).get((bid, "footage")):
        # no warehouse record, but someone has cut footage — say what IS available
        lines.append('<p class="cohort">No Test record to profile — footage only. '
                     'Watch the clips below.</p>')
    else:
        lines.append('<p class="cohort">Not enough data on this opponent yet.</p>')
    watch = []
    all_kinds = (("stock", "Stock ball"), ("wicket", "Wicket balls"), ("new_ball", "New ball"),
                 ("middle", "Middle overs"), ("death", "Death overs"),
                 ("scoring", "Scoring shots"), ("dismissal", "Dismissals"),
                 ("footage", "Footage"))       # hand-supplied — the only vision for uncapped players
    show = [(k, l) for k, l in all_kinds if kinds is None or k in kinds]
    for kind, label in show:
        if opp_vision.get((bid, kind)):
            star = "*" if kind in limited else ""
            # a reel standing in from the other hand says so on the button itself
            side = ""
            if (xhand or {}).get(kind):
                side = " — to " + ("left-handers" if xhand[kind] == "lhb" else "right-handers")
            # a stock slot holding untracked recent deliveries is not a stock ball — say what it is
            shown = "Recent bowling" if kind in (general or ()) else label
            watch.append(_vwatch(opp_vision[(bid, kind)], f"&#9654; {shown}{side}{star}"))
    if watch:
        lines.append('<p>' + " ".join(watch) + '</p>')
    if h2h_row:                                        # footage only — no runs/wickets (that reads
        fl = h2h_row.get("format_label", "Test")       # as a matchup verdict). Label the format so
        # Name the PACK's format, not Test. Hardcoded, an ODI pack said "(T20I, not Test)" about a
        # side it is about to play a one-day series against.
        pf = (_PACK_FMT or "Test").strip()
        note = "" if fl == pf else f' <span class="cohort">({fl}, not {html.escape(pf)})</span>' 
        met = f'{h2h_row["balls"]} balls of you {h2h_verb} them.{note}'
        if vision_href:
            met += " " + _vwatch(vision_href, "&#9654; Watch")
        lines.append(f'<p>{met}</p>')
    return f'<details class="bwl">{summ}<div class="bbody">{"".join(lines)}</div></details>'


def _over_round_point(ab, our_hand):
    """Over/round-the-wicket split for the angle matchup — an LHB facing a RIGHT-arm pace bowler,
    or an RHB facing a LEFT-arm pace bowler (the case where round-the-wicket creates the angle).
    Returns a card point stating the split, or None when it's not that matchup."""
    if not ab.get("is_pace"):
        return None
    arm = ab.get("arm")
    if our_hand == "lhb" and arm == "right":
        r, who = ab.get("round_lhb"), "left-handers"
    elif our_hand == "rhb" and arm == "left":
        r, who = ab.get("round_rhb"), "right-handers"
    else:
        return None
    if r is None:
        return None
    return f"To {who}: <b>{100 - r:.0f}% over, {r:.0f}% round the wicket.</b>"


def _tiered_inner(ordered, opp_tiers, card_fn):
    """Group opponent cards into Most likely XI / In the squad / Fringe sections (mirrors the
    scouting index). `ordered` = [(bid, meta), …]; `card_fn(bid, meta)` renders one card. With no
    tier spread (all one tier), the headings are skipped and it's a plain list."""
    opp_tiers = opp_tiers or {}
    by_tier = {}
    for bid, m in ordered:
        by_tier.setdefault((opp_tiers.get(bid) or "squad"), []).append((bid, m))
    if len(by_tier) <= 1:
        return "".join(card_fn(bid, m) for bid, m in ordered)
    parts = []
    for tier, heading, _chip in TIER_META:
        grp = by_tier.get(tier)
        if not grp:
            continue
        parts.append(f'<div class="opptier {tier}">{html.escape(heading)}<span>{len(grp)}</span></div>')
        parts.extend(card_fn(bid, m) for bid, m in grp)
    return "".join(parts)


def _short_opp(meta):
    """'Australia v Bangladesh · 2 Tests · in Australia' -> 'Bangladesh'."""
    if meta.get("opponent"):
        return meta["opponent"]
    sub = meta.get("opposition") or meta.get("name", "the opposition")
    if " v " in sub:
        return sub.split(" v ", 1)[1].split("·", 1)[0].strip()
    return sub


def _load_h2h(slug):
    """h2h_{opp}.json for this series, indexed both ways, or None."""
    opp = _opp_key(slug)
    p = os.path.join(HERE, "data", f"h2h_{opp}.json")
    if not os.path.exists(p):
        return None
    d = json.load(open(p, encoding="utf-8"))
    return d


def _opp_names(slug):
    """id -> display name for the opposition, from the matchup store (matchupmodel)."""
    try:
        from cricket_core.config import project_path
        opp = _opp_key(slug)
        p = os.path.join(project_path("matchupmodel"), "data", f"matchup_store_{opp}.json")
        store = json.load(open(p, encoding="utf-8"))
        names = {}
        for blk in ("we_bat", "they_bat"):
            for c in store.get(blk, []):
                names[c["batter_id"]] = c["batter"]
                names[c["bowler_id"]] = c["bowler"]
        return names
    except Exception:
        return {}


def _h2h_playlists(h2h, pid, players, opp_names=None):
    """This player's real meetings, one playlist per opponent: batting rows where they struck,
    bowling rows where they bowled. Returns (playlists, titles) with unresolved stems."""
    from cricket_core.video import playlist_item
    playlists, titles = {}, {}
    name_of = {p: r.get("name", p) for p, r in players.items()}
    name_of.update(opp_names or {})

    def add(rows, me_key, them_key, prefix, label):
        mine = [r for r in rows if r[me_key] == pid]
        mine.sort(key=lambda r: -r["balls"])
        for r in mine:
            if not r.get("clips"):
                continue
            them = r[them_key]
            key = f"{prefix}_{them}"                 # hbat_/hbowl_ so both directions coexist
            items = [_clip_item(d,
                                   caption=f'{d["date"][8:10]}-{d["date"][5:7]}-{d["date"][:4]} · '
                                           + (f'OUT {d["wicket"]}' if d["wicket"] else f'{d["runs"]} run{"s" if d["runs"] != 1 else ""}'))
                     for d in r["deliveries"] if _playable(d)]
            if items:
                playlists[key] = items
                titles[key] = (f'{label} {name_of.get(them, them)} · {r["balls"]} balls '
                               f'({r.get("format_label", "Test")})')
    add(h2h.get("our_batting", []), "striker_id", "bowler_id", "hbat", "You v")
    add(h2h.get("our_bowling", []), "bowler_id", "striker_id", "hbowl", "You to")
    return playlists, titles


def _clip_item(e, caption="", meta=None):
    """playlist_item from an entry that carries EITHER a Fairplay `clip_stem` or a finished C21
    `url`. Six call sites filtered on `clip_stem` alone, so every Cricket-21 clip was discarded
    before it reached a reel — a source with footage on 100% of its balls produced nothing."""
    from cricket_core.video import playlist_item
    it = playlist_item(e.get("delivery_id"), e.get("clip_stem"), caption=caption, meta=meta)
    if not e.get("clip_stem") and e.get("url"):
        it["url"] = e["url"]
    return it


def _playable(e):
    """Does this entry point at a clip that plays, from either source? A Cricket-21 url is probed
    (cached, `c21_source.url_plays`): the vendor answers a missing clip with a stub or a 404, and
    until 02-10-2026 every one reached a reel. `_load_about` warms the probes in parallel."""
    if e.get("clip_stem"):
        return True
    u = e.get("url")
    if not u:
        return False
    if "cricket-21.com" in u:
        import c21_source
        return c21_source.url_plays(u)
    return True


def _build_vision(dest_dir, page_slug, name, card, extra=None, opp_clips=None, similar=None,
                  manual=None, release=None, manual_keys=None):
    """One modal-player page per player: a 'Dismissals — v X' playlist per attack-card series,
    plus any `extra` (playlists, titles) — the real head-to-head meetings. Fresh SAS minted at
    build time, like publish_site. Returns (dismissal_hrefs, h2h_links): {series_index: href#key}
    and [(href, title)] for the h2h playlists whose clips resolved."""
    from cricket_core.video import (playlist_item, resolve_playlist, build_player_html,
                                     inline_player_snippet)
    playlists, titles, hrefs, h2h_links = {}, {}, {}, []
    for i, s in enumerate(card.get("series", []) if card else []):
        items = [_clip_item(o,
                               caption=f'{o["how"]} — {o["bowler"] or "?"} · '
                                       f'{o["length"] or "?"}, {o["line"] or "?"} · {_dfmt(o["date"])}')
                 for o in s.get("dismissals", []) if _playable(o)]
        if not items:
            continue
        resolved, avail, _tot = resolve_playlist(items)
        if avail:
            key = f"s{i}"
            playlists[key] = resolved
            titles[key] = f'Dismissals — v {s["opp"]}'
            hrefs[i] = f"{page_slug}-vision.html#{key}"
    # per-cell "where they went at you more" example playlists (pace + spin)
    cell_vision = {}
    for i, s in enumerate(card.get("series", []) if card else []):
        for fam, key_fam in (("cells", "p"), ("spin_cells", "s")):
            for idx, c in enumerate(s.get(fam, []) or []):
                if c.get("flag") != "more" or not c.get("examples"):
                    continue
                items = [_clip_item(e,
                                       caption=f'{c["label"]} — {s["opp"]}')
                         for e in c["examples"] if _playable(e)]
                if not items:
                    continue
                resolved, avail, _tot = resolve_playlist(items)
                if avail:
                    key = f"c{i}{key_fam}{idx}"
                    playlists[key] = resolved
                    titles[key] = f'{c["label"].capitalize()} — v {s["opp"]}'
                    cell_vision[(i, fam, idx)] = f"{page_slug}-vision.html#{key}"
    h2h_map = {}                                     # full key (hbat_/hbowl_) -> href
    for key, items in (extra[0] if extra else {}).items():
        resolved, avail, _tot = resolve_playlist(items)
        if avail:
            playlists[key] = resolved
            titles[key] = extra[1][key]
            href = f"{page_slug}-vision.html#{key}"
            h2h_links.append((href, extra[1][key]))
            h2h_map[key] = href
    # each opponent's own signature footage — bowlers: stock ball + wicket balls; batters: their
    # scoring shots + dismissals (their deliveries, not the h2h)
    opp_vision = {}
    for bid, clips in (opp_clips or {}).items():
        for kind, kk, tit in (("stock", "stock", "Stock ball"), ("wicket", "wkt", "Wicket balls"),
                              ("new_ball", "nb", "New ball"),
                              ("stock_lhb", "stockL", "Stock ball to left-handers"),
                              ("wicket_lhb", "wktL", "Wicket balls to left-handers"),
                              ("new_ball_lhb", "nbL", "New ball to left-handers"),
                              ("stock_rhb", "stockR", "Stock ball to right-handers"),
                              ("wicket_rhb", "wktR", "Wicket balls to right-handers"),
                              ("new_ball_rhb", "nbR", "New ball to right-handers"),
                              # Death overs (41+) — the mirror of the new-ball reel, ODI packs only.
                              # Keys are dth/dthL/dthR so audit_pack_hands collects and hand-checks
                              # them like every other bowler reel.
                              ("death", "dth", "Death overs"),
                              ("death_lhb", "dthL", "Death overs to left-handers"),
                              ("death_rhb", "dthR", "Death overs to right-handers"),
                              # Middle overs (11-40 in an ODI, 7-15 in a T20I) — the phase a
                              # white-ball pack may fill with Test footage, per the borrowing rule
                              # in build_opponent_about._BORROW. Keys mid/midL/midR, so
                              # audit_pack_hands collects and hand-checks them like the rest.
                              ("middle", "mid", "Middle overs"),
                              ("middle_lhb", "midL", "Middle overs to left-handers"),
                              ("middle_rhb", "midR", "Middle overs to right-handers"),
                              ("scoring", "sco", "Scoring shots"), ("dismissal", "dsm", "Dismissals"),
                              ("scoring_pace", "scop", "Scoring shots vs pace"),
                              ("dismissal_pace", "dsmp", "Dismissals vs pace"),
                              ("scoring_spin", "scos", "Scoring shots vs spin"),
                              ("dismissal_spin", "dsms", "Dismissals vs spin"),
                              ("scoring_right_pace", "scoRP", "Scoring shots vs right-arm pace"),
                              ("dismissal_right_pace", "dsmRP", "Dismissals vs right-arm pace"),
                              ("scoring_left_pace", "scoLP", "Scoring shots vs left-arm pace"),
                              ("dismissal_left_pace", "dsmLP", "Dismissals vs left-arm pace"),
                              ("scoring_off_spin", "scoOS", "Scoring shots vs off spin"),
                              ("dismissal_off_spin", "dsmOS", "Dismissals vs off spin"),
                              ("scoring_left_orthodox", "scoLO", "Scoring shots vs left-arm orthodox"),
                              ("dismissal_left_orthodox", "dsmLO", "Dismissals vs left-arm orthodox"),
                              ("scoring_leg_spin", "scoLS", "Scoring shots vs leg spin"),
                              ("dismissal_leg_spin", "dsmLS", "Dismissals vs leg spin"),
                              ("scoring_left_unorthodox", "scoLU", "Scoring shots vs left-arm wrist spin"),
                              ("dismissal_left_unorthodox", "dsmLU", "Dismissals vs left-arm wrist spin")):
            xh = (clips.get("_xhand") or {}).get(kind)
            if xh:
                # The other hand's reel standing in for a hand with no footage at all. Its own key
                # (stockXR_), so audit_pack_hands holds it to the hand it declares rather than
                # passing or failing it as this pack's hand, and a title that says what it is.
                kk = kk[:-1] + "X" + ("L" if xh == "lhb" else "R")
                shown = "left-handers" if xh == "lhb" else "right-handers"
                asked = "left-handers" if kind.endswith("_lhb") else "right-handers"
                tit = f"{tit.split(' to ')[0]} to {shown} (no footage to {asked})"
            if kind in (clips.get("_general") or set()):
                # untracked footage: their latest deliveries, not an identified stock ball
                tit = tit.replace("Stock ball", "Recent bowling", 1)
            stems = clips.get(kind) or []
            items = [_clip_item(e, caption=tit)
                     for e in stems if _playable(e)]
            if not items:
                continue
            resolved, avail, _tot = resolve_playlist(items)
            resolved = resolved[:12]                 # candidates are generous + newest-first; cap the shown playlist
            if avail:
                key = f"{kk}_{bid}"
                playlists[key] = resolved
                titles[key] = tit
                opp_vision[(bid, kind)] = f"{page_slug}-vision.html#{key}"
    # example balls per release cell — 5 per angle/hand/band so the bowler can see each position
    release_vision = {}
    for i, c in enumerate((release or {}).get("cells", [])):
        stems = c.get("clips") or []
        items = [_clip_item(e,
                               caption=f'{c["angle"].capitalize()} the wicket to {c["hand"]} — '
                                       f'{c["band"]} of the stumps')
                 for e in stems if _playable(e)]
        if not items:
            continue
        resolved, avail, _tot = resolve_playlist(items)
        if avail:
            key = f"rel{i}"
            playlists[key] = resolved
            titles[key] = (f'{c["angle"].capitalize()} to {c["hand"]} — {c["band"]}')
            release_vision[i] = f"{page_slug}-vision.html#{key}"
    # hand-supplied footage for opponents the warehouse has nothing on (uncapped call-ups). These
    # carry a playable url already, so they skip resolve_playlist's storage probe entirely.
    # One playlist per AUDIENCE, not one lump: a batter's clips are keyed by the bowler group facing
    # them, a bowler's by the batter's hand. Showing a right-arm quick the left-arm-pace footage was
    # just noise they had to sift.
    manual_href = {}
    for bid, mv in (manual or {}).items():
        buckets = {}
        want = manual_keys if manual_keys else None
        for c in (mv.get("clips") or []):
            if not c.get("url"):
                continue
            key = c.get("group") or c.get("hand")
            if not key:
                continue
            item = {"delivery_id": None, "clip_stem": None, "caption": c.get("caption", ""),
                    "url": c["url"], "meta": {}}
            buckets.setdefault(key, []).append(item)
            # also file it under the broad family, so a bowler whose exact type we can't resolve
            # still gets the pace/spin set rather than an empty button
            fam = ("pace" if key.endswith("_pace")
                   else "spin" if key.endswith(("spin", "orthodox", "unorthodox")) else None)
            if fam and fam != key:
                buckets.setdefault(fam, []).append(item)
        emit = {k for k in buckets if want is None or k in want}
        # the broad pace/spin bucket only earns its place when the exact type has no clips — with
        # both, a left-arm quick's "vs pace" set would quietly hand back the right-arm footage
        for fam in ("pace", "spin"):
            suffix = "_pace" if fam == "pace" else ("spin", "orthodox", "unorthodox")
            if fam in emit and any(k != fam and k.endswith(suffix) for k in emit):
                emit.discard(fam)
        for key, items in buckets.items():
            # only the sets THIS player can reach — otherwise their vision tab lists every reel,
            # including the ones their card deliberately doesn't link
            if key not in emit:
                continue
            pk = f"man_{bid}_{key}"
            playlists[pk] = items
            titles[pk] = f'{mv.get("name", "Footage")} — {_MKEY_LABEL.get(key, key)}'
            manual_href[(bid, key)] = f"{page_slug}-vision.html#{pk}"
    # An analyst's hand-cut VARIATIONS reel, keyed var_<bid> so the pack card can offer it beside
    # the stock-ball and wicket reels (Tom, 09-11-2026). Read from its own sidecar and only ADDED —
    # nothing already in `playlists` is touched, and the hand-maintained manual_vision_*.json is
    # left alone (playerprofile/CLAUDE.md: adding a reel must not touch a coach's notes or fields).
    # A variation is not a property of the batter's hand, so there is one reel, not one per hand.
    # Only for a bowler this pack actually covers: a set stays in the sidecar after its bowler is
    # cut from the squad (Crane, Tongue and Coles went on 09-11-2026, and their clips stay in
    # storage for a recall), and without this every pack carried their reels for nothing.
    for bid, v in (_load_variations(_VAR_KEY) or {}).items():
        vclips = [c for c in (v.get("clips") or []) if c.get("url")]
        if not vclips or f"var_{bid}" in playlists or bid not in (opp_clips or {}):
            continue
        items = [{"delivery_id": None, "clip_stem": None, "url": c["url"],
                  "caption": c.get("caption") or "Variation", "meta": {}} for c in vclips]
        playlists[f"var_{bid}"] = items
        titles[f"var_{bid}"] = "Variations"
    # A front-on video of each opposition bowler (Tom, 07-12-2026), keyed fro_<bid>. Supplied
    # footage like the variations: its own sidecar, only ADDED, one reel whatever the batter's hand,
    # and only for a bowler this pack covers.
    for bid, v in (_load_fronton(_VAR_KEY) or {}).items():
        fclips = [c for c in (v.get("clips") or []) if c.get("url")]
        if not fclips or f"fro_{bid}" in playlists or bid not in (opp_clips or {}):
            continue
        playlists[f"fro_{bid}"] = [{"delivery_id": None, "clip_stem": None, "url": c["url"],
                                    "caption": c.get("caption") or "Front on", "meta": {}} for c in fclips]
        titles[f"fro_{bid}"] = "Front on"
    # Each opposition batter's sweeps against spin and ramps against pace (Tom, 10-11-2026), read
    # from build_shot_types.py's sidecar and only ADDED, as the variations above. One reel per shot
    # and bowling type, keyed like the scoring reels (swpLS_<bid>, rmpRP_<bid>; s/p for the wider
    # set a type with none falls back to), so audit_pack_hands holds each to its batter, the type it
    # declares and the pack's format.
    for bid, e in ((_load_shot_types(_VAR_KEY) or {}).get("batters") or {}).items():
        if bid not in (opp_clips or {}):
            continue
        for _g, ge in (e.get("groups") or {}).items():
            for kind, rv in (ge.get("reels") or {}).items():
                key = f"{_SHOT_KEY[kind]}{_SHOT_CODE[rv['scope']]}_{bid}"
                if key in playlists:
                    continue
                items = [_clip_item(c, caption=c.get("caption") or "") for c in rv.get("clips") or [] if _playable(c)]
                if not items:
                    continue
                resolved, avail, _tot = resolve_playlist(items)
                if avail:
                    playlists[key] = resolved[:20]
                    titles[key] = f"{_SHOT_TITLE[kind]} v {_SHOT_GROUP[rv['scope']]}"
    # The boundaries hit off each opposition bowler, a reel per batter's hand (Tom, 06-12-2026), read
    # from build_boundary_reels.py's sidecar and only ADDED, as the reels above. Keys bdyL_<bid> and
    # bdyR_<bid>, so audit_pack_hands holds each to its bowler, its hand and the pack's format like
    # the stock and wicket reels.
    for bid, e in ((_load_boundaries(_VAR_KEY) or {}).get("bowlers") or {}).items():
        if bid not in (opp_clips or {}):
            continue
        for h, H, word in (("lhb", "L", "left-handers"), ("rhb", "R", "right-handers")):
            key = f"bdy{H}_{bid}"
            if key in playlists:
                continue
            items = [_clip_item(c, caption=c.get("caption") or "")
                     for c in (e.get(h) or {}).get("clips") or [] if _playable(c)]
            if not items:
                continue
            resolved, avail, _tot = resolve_playlist(items)
            if avail:
                playlists[key] = resolved[:20]
                titles[key] = f"Boundaries hit by {word}"
    # …and each opposition batter's boundaries against each bowling type we bowl, for our bowling
    # packs. One reel per exact type, keyed bnd<type code>_<bid>. A type with none on film takes the
    # batter's boundaries against the rest of the same family, keyed bndp_/bnds_ like the scoring
    # reels' wider set, and its TITLE names the types that are in it ("Boundaries v right-arm
    # pace"), which the pack button repeats. audit_pack_hands holds an exact key to its exact type
    # and a family key to its family, so pace can never sit under spin.
    for bid, e in ((_load_boundaries(_VAR_KEY) or {}).get("batters") or {}).items():
        if bid not in (opp_clips or {}):
            continue
        for g, ge in (e.get("groups") or {}).items():
            scope = ge.get("scope") or g
            key = f"bnd{_SHOT_CODE[scope]}_{bid}"
            if key in playlists:
                continue
            items = [_clip_item(c, caption=c.get("caption") or "") for c in ge.get("clips") or [] if _playable(c)]
            if not items:
                continue
            resolved, avail, _tot = resolve_playlist(items)
            if avail:
                playlists[key] = resolved[:20]
                titles[key] = "Boundaries v " + " and ".join(_SHOT_GROUP[t] for t in (ge.get("types") or [scope]))

    # similar reference bowler (e.g. Sajid Khan for Lyon) — how they went vs the opposition batters
    similar_href = None
    if similar and similar.get("clips"):
        items = [_clip_item(e, caption=f'{similar["name"]}')
                 for e in similar["clips"] if _playable(e)]
        if items:
            resolved, avail, _tot = resolve_playlist(items)
            resolved = resolved[:20]                 # cap the shown playlist at 20 balls
            if avail:
                playlists["similar"] = resolved
                titles["similar"] = similar["title"]
                similar_href = f"{page_slug}-vision.html#similar"
    snippet = ""
    from cricket_core.video import playlist_payload
    if playlists and playlist_payload(playlists, titles):
        # The clips go in ONE sidecar file per player, which this player's batting page, bowling
        # page and vision page all point at. Inlined, that JSON was over a megabyte in every one of
        # them, and a play button did nothing until the whole page had arrived — so an early click
        # followed the link to the vision page instead (24-09-2026). Fetched on the first click,
        # and then cached by the browser across this player's three pages.
        clips_file = f"{page_slug}-clips.json"
        build_player_html(playlists, os.path.join(dest_dir, f"{page_slug}-vision.html"),
                          title=f"{name} — vision", subtitle="dismissals + head-to-head",
                          titles=titles, src=clips_file,
                          write_to=os.path.join(dest_dir, clips_file))
        # in-page modal: injected into each of this player's pack pages so ▶ plays over the report
        snippet = inline_player_snippet(playlists, titles, src=clips_file)
    return (hrefs, h2h_links, h2h_map, cell_vision, opp_vision, snippet, similar_href,
            release_vision, manual_href)


def _report_top(pid, name, role, sname, pages=None, current=None, tier=None):
    """Shared header: avatar, name (+ squad-status chip), role, and a tab per report page
    (Batting, Bowling: Pace, …). `pages` = [(label, href), …]; `current` = the active href."""
    tabs = ""
    if pages and len(pages) > 1:
        parts = [(f'<span class="rtab on">{html.escape(lbl)}</span>' if href == current
                  else f'<a class="rtab" href="{href}">{html.escape(lbl)}</a>')
                 for lbl, href in pages]
        tabs = f'<div class="rtabs">{"".join(parts)}</div>'
    chip = _tier_chip(tier)
    return (f'<div class="phead">{_avatar(pid, "big", _initials(name), name=name)}'
            f'<div><h1>{html.escape(name)} {chip}</h1><div class="role">{html.escape(role)} · '
            f'{html.escape(sname)}</div></div></div>{tabs}')


def _vision_list(h2h_links, prefix, had_meetings, verb, fmt="Test"):
    """The 'all footage' section body, filtered to one direction (#hbat_ / #hbowl_)."""
    links = [(h, t) for h, t in (h2h_links or []) if f"#{prefix}_" in h]
    if links:
        items = "".join(f'<li style="margin:6px 0">{_vwatch(href, "▶ Watch")} '
                        f'<span style="font-size:13px">{html.escape(title)}</span></li>'
                        for href, title in links)
        return '<ul style="list-style:none;padding:0;margin:0">' + items + '</ul>'
    # Name the format the pack is FOR. Hardcoded "Tests", an ODI pack told a player they had no
    # Test meetings with a side they are about to play a one-day series against.
    fw = {"Test": "Tests", "ODI": "ODIs", "T20I": "T20Is"}.get(fmt, fmt)
    if had_meetings:
        return (f'<p class="ssum" style="color:#6b7280">You have {verb} them in {fw}, but that '
                'vision is not in our library — older matches are largely unclipped.</p>')
    # NOT "no meetings" (Tom, 2026-09-20). `had_meetings` is computed from the h2h file, and a
    # pairing only reaches that file if its clip stem RESOLVED — so this branch fires when we have
    # no vision, which is not the same as no meeting and cannot tell the two apart. Jack Edwards
    # has bowled 28 balls to this South Africa squad in Major League Cricket and would have been
    # told he had never met them. Say what we know: we have nothing to show.
    fs = fw[:-1] if fw.endswith("s") else fw            # "ODIs" -> "ODI" as an adjective
    return (f'<p class="ssum" style="color:#6b7280">No {fs} vision of you against this opposition. '
            f'That may mean you have not {verb} them in {fw}, or that we do not hold the vision — '
            'this library does not cover every match.</p>')


def _batting_body(meta, pid, rec, card=None, vision=None, h2h_links=None, had_meetings=False,
                  opp_bowlers=None, about=None, report_urls=None, h2h_map=None, h2h_rows=None,
                  pages=None, current=None, hand="rhb", cell_vision=None, opp_vision=None,
                  opp_tiers=None, manual_href=None, fmt="Test"):
    """Batting pack: (1) how previous attacks bowled to you, (2) the opposition attack — one card
    per bowler with the distilled facts + a link to the hand-correct report + your footage."""
    name, role = rec.get("name", pid), rec.get("role", "")
    opp = _short_opp(meta)
    about = about or {}
    report_urls = report_urls or {}
    h2h_map = h2h_map or {}
    h2h_rows = h2h_rows or {}
    handword = "left-handers" if hand == "lhb" else "right-handers"
    body = [EXTRA_CSS, _report_top(pid, name, role, meta.get("name", ""), pages, current)]

    # "How previous attacks have bowled to you" moved to the coach scouting side (2026-07-21) —
    # removed from the player packs; the pack now opens straight into the opposition attack.
    if opp_bowlers:
        ordered = sorted(opp_bowlers.items(),
                         key=lambda kv: -(about.get(kv[0], {}).get("order", 0)))[:N_OPP]
        borrowed = set()      # formats a reel had to fall back to; drives the footnote below
        other_hand = set()    # bowlers whose reel shows the other hand; drives the second footnote
        recent_bowl = set()   # bowlers whose stock slot is recent untracked bowling; third footnote

        def _card(bid, meta_):
            nm, ty = meta_
            ab = about.get(bid) or {}
            facts = list(ab.get("facts") or [])
            orp = _over_round_point(ab, hand)   # over/round split for the angle matchup (LHB vs RH pace …)
            if orp:
                facts.append(orp)
            # bowler card: bowling vision only. Top-order batters (rec.new_ball_footage) also get the
            # New-ball playlist for bowlers who take the new ball (built into opp_vision when clips exist).
            # "death" is offered to every batter, not gated on new_ball_footage: who bowls the last
            # ten overs matters to the whole order, not just the top of it. The button only renders
            # where the reel actually has clips, so a bowler who never bowls there shows nothing.
            bkinds = ("stock", "wicket", "new_ball", "middle", "death", "footage") \
                if rec.get("new_ball_footage") else ("stock", "wicket", "middle", "death", "footage")
            # their bowling footage, filtered to OUR batter's hand — a right-hander has no use for
            # the to-left-handers reel
            # scope the reels to OUR batter's hand — the stock ball, the wicket balls and the angle
            # all change between bowling to a left-hander and a right-hander
            ov = dict(opp_vision)
            lim = set()
            for _k in ("stock", "wicket", "new_ball", "middle", "death"):
                # NO fallback to the pooled reel. Ebadot Hossain has 10 wicket clips to left-handers
                # and none of them resolve to a playable blob, so a pooled fallback served a
                # left-hander's pack 40 wicket balls that were all to right-handers. Better to show
                # no button than the wrong hand — which is the whole point of scoping it.
                _h = opp_vision.get((bid, f"{_k}_{hand}"))
                ov[(bid, _k)] = _h if _h else None
                if not _h:
                    ov.pop((bid, _k), None)
            fh = _manual_for(manual_href, bid, hand)
            if fh:
                ov[(bid, "footage")] = fh
            # This bowler's record in the pack's own format left the hands with no footage, so the
            # reel was built from a neighbouring white-ball format (build_opponent_about steps
            # ODI -> T20I -> T20). Allowed, but the player should know what they are watching.
            _cf = ab.get("clip_format")
            if _cf:
                lim.update(k for k in ("stock", "wicket", "new_ball") if ov.get((bid, k)))
                if lim:
                    borrowed.add(_cf)
            # Per reel since 2026-09-11: build_opponent_about steps each hand's stock and wicket
            # reel on its own, so one button can be T20I footage while the one beside it is ODI —
            # and a hand with no footage at all may show the other hand's, which the button names.
            xh, gen = {}, set()
            for _k in ("stock", "wicket", "new_ball", "middle", "death"):
                if not ov.get((bid, _k)):
                    continue
                _kf = ab.get(f"clip_format_{_k}_{hand}")
                if _kf and _kf != fmt:
                    lim.add(_k)
                    if _kf == "C21":          # Cricket-21 domestic footage, named by the builder (16-11-2026)
                        _w = ab.get("c21_words") or "Cricket-21"
                        _kf = _w[:1].lower() + _w[1:]
                    borrowed.add(_kf)
                if ab.get(f"clip_hand_{_k}_{hand}"):
                    xh[_k] = ab[f"clip_hand_{_k}_{hand}"]
                if ab.get(f"clip_general_{_k}_{hand}"):
                    gen.add(_k)
            if xh:
                other_hand.add(bid)
            if gen:
                recent_bowl.add(bid)
            return _opp_card(bid, nm, ty, facts,
                             h2h_map.get(f"hbat_{bid}"), h2h_rows.get((pid, bid)), "facing",
                             opp_vision=ov, report_url=report_urls.get(bid),
                             kinds=bkinds, tier=(opp_tiers or {}).get(bid), limited=lim,
                             xhand=xh, general=gen)
        inner = _tiered_inner(ordered, opp_tiers, _card)
        if borrowed:
            inner += (f'<p class="vfoot">* this bowler has too little {html.escape(fmt)} footage, '
                      f'so the reel is their {" / ".join(sorted(html.escape(b) for b in borrowed))} '
                      f'bowling — the same bowler, a different format.</p>')
        if other_hand:
            other = "right-handers" if hand == "lhb" else "left-handers"
            inner += (f'<p class="vfoot">Where a button says "to {other}", there is no footage of '
                      f'that bowler bowling to {handword}, so the reel shows them bowling to '
                      f'{other} instead.</p>')
        if recent_bowl:
            inner += ('<p class="vfoot">"Recent bowling" is their latest footage. Those deliveries '
                      'have no ball-tracking, so their stock ball cannot be picked out of them.</p>')
        body.append(_pack_section(f"The {opp} attack",
                                  "Grouped by how likely they are to play. Tap a bowler for what "
                                  "they're about, the fuller report, and any footage of you facing them.",
                                  inner=inner))
    body.append(_pack_section(f"Your vision vs {opp}",
                              f"Your most recent balls facing each of their bowlers — {html.escape(fmt)} "
                              f"where you've met, otherwise your nearest-format footage "
                              f"(the format is labelled).",
                              inner=_vision_list(h2h_links, "hbat", had_meetings, "faced", fmt),
                              open=False))
    return "".join(body)


def _bowling_body(meta, pid, rec, opp_batters=None, about=None, report_urls=None, h2h_links=None,
                  had_meetings=False, h2h_map=None, h2h_rows=None, pages=None, current=None,
                  btype="pace", opp_vision=None, opp_tiers=None, similar_href=None, similar_name=None,
                  overview=None, release=None, release_vision=None, manual_href=None,
                  group=None, clip_scopes=None, fmt="Test"):
    """Bowling pack, SCOPED to one bowling type (pace or spin): one card per opposition batter,
    showing only how they play THAT type + footage of you bowling to them."""
    name, role = rec.get("name", pid), rec.get("role", "")
    opp = _short_opp(meta)
    about = about or {}
    report_urls = report_urls or {}
    h2h_map = h2h_map or {}
    h2h_rows = h2h_rows or {}
    tw = "spin" if btype == "spin" else "pace"
    body = [EXTRA_CSS, _report_top(pid, name, role, meta.get("name", ""), pages, current)]
    if similar_href and similar_name:               # a similar reference bowler vs this opposition
        body.append(f'<div class="simrow">{_vwatch(similar_href, f"&#9654; How {html.escape(similar_name)} bowled to {html.escape(opp)}")}'
                    f'<span class="simnote">A similar bowler’s recent footage against these batters.</span></div>')
    if release:                                     # opt-in, this bowler's pack only
        body.append(_release_block(release, release_vision))
    if overview:                                    # the whole opposition, inline for this type
        _ovr = dict(overview)
        _ovr["rows"] = sorted(overview.get("rows") or [],
                              key=lambda r: _bat_rank((about.get(r.get("bid")) or {}).get("role"),
                                                      (about.get(r.get("bid")) or {}).get("order", 0)))
        body.append(_overview_section(_ovr, opp))

    if opp_batters:
        # take the N most-seen batters, then read them down the batting order rather than by sample
        # size — that's the order players think in
        ordered = sorted(opp_batters.items(),
                         key=lambda kv: -(about.get(kv[0], {}).get("order", 0)))[:N_OPP]
        ordered.sort(key=lambda kv: _bat_rank((about.get(kv[0]) or {}).get("role"),
                                              (about.get(kv[0]) or {}).get("order", 0)))
        starred = set()
        c21_starred = set()          # starred because the player has no record at this level

        def _card(bid, meta_):
            nm, hnd = meta_
            role = (about.get(bid) or {}).get("role")
            # their batting footage, filtered to the group OUR bowler actually bowls
            ov = dict(opp_vision)
            # exact type first (off spin, not "spin" — pooled spin put Jadeja and Abrar Ahmed in an
            # off spinner's reel), then the macro group if that type has no footage
            lim = set()
            scope = (clip_scopes or {}).get((bid, group)) if group else None
            for _k in ("scoring", "dismissal"):
                _h = (opp_vision.get((bid, f"{_k}_{group}")) if group else None)
                if _h:
                    # the reel exists for this exact type, but the clips inside it may have come from
                    # a wider bowler type or a white-ball match (see batter_clips_best)
                    # Compare against the PACK's format, not Test. Hardcoded, an ODI pack would
                    # star every reel as mis-scoped even when it is perfectly scoped "ODI:off_spin",
                    # and a footnote that fires on everything stops meaning anything.
                    if group and scope and scope != f"{fmt}:{group}":
                        lim.add(_k)
                else:
                    _h = opp_vision.get((bid, f"{_k}_{tw}"))
                    if _h:
                        lim.add(_k)
                if _h:
                    ov[(bid, _k)] = _h
                else:
                    # NO pooled fallback — the same rule the batting packs follow for bowler reels.
                    # _build_vision builds an unscoped `sco_{id}` / `dsm_{id}` playlist for every
                    # batter, and `ov = dict(opp_vision)` copies it in before this loop runs, so a
                    # batter with no footage against this bowler's type kept the pooled reel and the
                    # card showed it unstarred. Zampa's leg-spin pack served Brad Evans scoring off
                    # Asitha Fernando, a right-arm quick (found by Tom, 2026-09-13). Showing nothing
                    # beats showing the wrong bowling type.
                    ov.pop((bid, _k), None)
            if lim:
                starred.add(bid)
                if (scope or "").startswith("C21:"):
                    c21_starred.add(bid)
            fh = _manual_for(manual_href, bid, group)
            if fh:
                ov[(bid, "footage")] = fh
            # The cached card facts are built on the MACRO group (pace/spin). For a bowler whose exact
            # type is known, swap in that type's plan — pooled spin told Lyon to turn it away from a
            # right-hander, which an off spinner cannot do. The overview row already holds it.
            facts = list((about.get(bid) or {}).get(f"facts_{tw}") or [])
            row = next((r for r in ((overview or {}).get("rows") or []) if r.get("bid") == bid), None)
            if row and row.get("plan"):
                facts = [row["plan"] if f.startswith("Plan for ") else f for f in facts]
                if not any(f.startswith("Plan for ") for f in facts):
                    facts.insert(1 if facts else 0, row["plan"])
            return _opp_card(bid, nm, (f"{hnd} · {role}" if role else hnd), facts,
                             h2h_map.get(f"hbowl_{bid}"), h2h_rows.get((pid, bid)), "bowling to",
                             opp_vision=ov, report_url=report_urls.get(bid),
                             kinds=("scoring", "dismissal", "footage"),  # batter card: batting vision only
                             tier=(opp_tiers or {}).get(bid), limited=lim)
        inner = _tiered_inner(ordered, opp_tiers, _card)   # renders the cards, so it fills `starred`
        if starred:
            _fw = {"Test": "Tests", "ODI": "ODIs", "T20I": "T20Is"}.get(fmt, fmt)
            inner += (f'<p class="vfoot">* limited vision — no footage of them against this exact '
                      f'bowling type in {_fw}, so the reel widens to a near-enough type or to '
                      'another format.'
                      + (f' A player with no {fmt} record at all is shown from their domestic and '
                         'A-team cricket, which their card says.' if c21_starred else '')
                      + '</p>')
        body.append(_pack_section(f"The {opp} batters",
                                  "Grouped by how likely they are to play. Tap a batter to see their "
                                  "summary and get links to vision.",
                                  inner=inner))
    body.append(_pack_section(f"Your vision vs {opp}",
                              "Your most recent balls bowling to each of their batters — Test where "
                              "you've met, otherwise your ODI / T20 footage (the format is labelled).",
                              inner=_vision_list(h2h_links, "hbowl", had_meetings, "bowled to", fmt),
                              open=False))
    return "".join(body)


def _load_about(slug):
    """(bowlers, batters) — each id-keyed. Kept SEPARATE: an all-rounder (Shakib, Taijul,
    Mehidy) is in both, and a flat id→facts merge let the batter entry clobber the bowler
    entry, so their bowler card served batting (scoring) clips."""
    opp = _opp_key(slug)
    p = os.path.join(HERE, "data", f"opponent_about_{opp}.json")
    if not os.path.exists(p):
        return {}, {}
    d = json.load(open(p, encoding="utf-8"))
    # Probe every Cricket-21 clip the cards name, in parallel, before `_playable` asks one at a time.
    import c21_source
    c21_source.probe_urls(re.findall(r'https://hdvod\.cricket-21\.com/[^"\s]+',
                                     json.dumps(d, ensure_ascii=False)))
    return d.get("bowlers", {}), d.get("batters", {})


def _load_similar(slug):
    """{our_bowler_pid: {name, clips}} from data/similar_bowler_{opp}.json — a reference bowler's
    footage vs the opposition batters (e.g. Sajid Khan for Lyon), or {}."""
    opp = _opp_key(slug)
    p = os.path.join(HERE, "data", f"similar_bowler_{opp}.json")
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}


_MKEY_LABEL = {"lhb": "to left-handers", "rhb": "to right-handers",
               "left_pace": "vs left-arm pace", "right_pace": "vs right-arm pace",
               "off_spin": "vs off spin", "leg_spin": "vs leg spin",
               "left_orthodox": "vs left-arm orthodox", "left_unorthodox": "vs left-arm wrist spin",
               "pace": "vs pace", "spin": "vs spin"}


def _manual_keys_for(pid, our_hands, our_groups, bts):
    """Which footage sets this player can actually reach: their batting hand, plus the group (and
    broad family) of each type they bowl."""
    keys = set()
    h = our_hands.get(pid)
    if h:
        keys.add(h)
    for bt in (bts or []):
        g = (our_groups.get(pid) or {}).get(bt) or bt
        keys.add(g)
        if str(g).endswith("_pace"):
            keys.add("pace")
        elif str(g).endswith(("spin", "orthodox", "unorthodox")):
            keys.add("spin")
    return keys


def _manual_for(manual_href, bid, key):
    """Their footage for this audience: the exact type first, then the broad pace/spin set. A
    left-arm orthodox bowler has no left-orthodox reel of a batter who's only been filmed against
    off spin — the spin footage is still worth seeing, and each clip's caption names what it is."""
    if not manual_href or not key:
        return None
    fam = ("pace" if str(key).endswith("_pace")
           else "spin" if str(key).endswith(("spin", "orthodox", "unorthodox")) else None)
    return manual_href.get((bid, key)) or (manual_href.get((bid, fam)) if fam else None)


# Which variations sidecar this build reads, set once per run from the pack's series slug.
_VAR_KEY = ""


def _load_variations(key):
    """{bid: {name, variations, clips:[{caption, url}]}} — an analyst's hand-cut variation reels,
    written by `videobuilder/scripts/publish_variations.py` as `data/variations_<key>.json`.

    Its own file on purpose: `manual_vision_*.json` is maintained BY HAND for uncapped players and
    must never be written over, and `opponent_about_*.json` is regenerated in full by its own
    builder, so a reel put there would be lost on the next run. The clips carry a playable url and
    no Fairplay stem, so they pass through `resolve_playlist` untouched."""
    if not key:
        return {}
    import variations_source
    p = variations_source.path(key)                # its own file, or the series it reads from
    if not os.path.exists(p):
        return {}
    try:
        return (json.load(open(p, encoding="utf-8")) or {}).get("bowlers") or {}
    except Exception as e:                                               # noqa: BLE001
        print(f"  variations sidecar unreadable ({type(e).__name__}) — skipped")
        return {}


def _load_fronton(key):
    """{bid: {name, clips:[{caption, url}]}} — a front-on video of each opposition bowler (Tom,
    07-12-2026), written by `videobuilder/scripts/publish_variations.py --kind fronton` as
    `data/fronton_<key>.json`. Its own file for the reasons `_load_variations` gives."""
    if not key:
        return {}
    p = os.path.join(HERE, "data", f"fronton_{key}.json")
    if not os.path.exists(p):
        return {}
    try:
        return (json.load(open(p, encoding="utf-8")) or {}).get("bowlers") or {}
    except Exception as e:                                               # noqa: BLE001
        print(f"  front-on sidecar unreadable ({type(e).__name__}) — skipped")
        return {}


# The sweep and ramp reels (build_shot_types.py): key prefix, button title and type word per reel.
# The type codes are the scoring reels' own, which audit_pack_hands reads.
_SHOT_KEY = {"sweep": "swp", "reverse": "rsw", "slog": "slg", "ramp": "rmp", "reverse_ramp": "rrm"}
_SHOT_TITLE = {"sweep": "Sweeps", "reverse": "Reverse sweeps", "slog": "Slog sweeps",
               "ramp": "Ramps", "reverse_ramp": "Reverse ramps"}
_SHOT_CODE = {"right_pace": "RP", "left_pace": "LP", "off_spin": "OS", "left_orthodox": "LO",
              "leg_spin": "LS", "left_unorthodox": "LU", "pace": "p", "spin": "s"}
_SHOT_GROUP = {"right_pace": "right-arm pace", "left_pace": "left-arm pace", "off_spin": "off spin",
               "leg_spin": "leg spin", "left_orthodox": "left-arm orthodox",
               "left_unorthodox": "left-arm wrist spin", "pace": "pace", "spin": "spin"}
_SHOT_CACHE = {}


def _load_shot_types(key):
    """build_shot_types.py's sidecar, `data/shot_types_<key>.json`, read once per build. Missing or
    unreadable reads as empty: the packs are then exactly what they were before the reels existed."""
    if not key:
        return {}
    if key not in _SHOT_CACHE:
        p = os.path.join(HERE, "data", f"shot_types_{key}.json")
        try:
            _SHOT_CACHE[key] = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}
        except Exception as e:                                           # noqa: BLE001
            print(f"  shot types sidecar unreadable ({type(e).__name__}) — skipped")
            _SHOT_CACHE[key] = {}
    return _SHOT_CACHE[key]


_BDY_CACHE = {}


def _load_boundaries(key):
    """build_boundary_reels.py's sidecar, `data/boundaries_<key>.json`, read once per build. Missing
    or unreadable reads as empty: the packs are then exactly what they were before the reels existed."""
    if not key:
        return {}
    if key not in _BDY_CACHE:
        p = os.path.join(HERE, "data", f"boundaries_{key}.json")
        try:
            _BDY_CACHE[key] = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}
        except Exception as e:                                           # noqa: BLE001
            print(f"  boundaries sidecar unreadable ({type(e).__name__}) — skipped")
            _BDY_CACHE[key] = {}
    return _BDY_CACHE[key]


def _load_manual_vision(slug):
    """{opposition_player_id: {name, clips:[{caption, url}]}} — hand-supplied footage for players the
    warehouse has nothing on (uncapped call-ups). The urls are already playable, so these skip the
    storage probe that Fairplay clips go through."""
    p = os.path.join(HERE, "data", f"manual_vision_{slug.split('-')[0]}.json")
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}


def _load_release_detail():
    """{our_bowler_pid: {name, seasons, cells}} from data/release_detail.json — where on the crease
    they release from and what it returns, by batter hand and over/round. Opt-in per bowler."""
    p = os.path.join(HERE, "data", "release_detail.json")
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}


_BAND_LABEL = {"close": "Close to the stumps", "medium": "Medium", "wide": "Wide"}


def _release_block(rel, vision=None):
    """The bowler's own release-point table — their pack only, and only when they've asked for it.
    Average and strike rate need enough WICKETS (they're per-dismissal measures), economy enough
    balls; a cell short of that shows its counts rather than a number built on two dismissals."""
    if not rel or not rel.get("cells"):
        return ""
    vision = vision or {}
    rows = []
    last = None
    for c in rel["cells"]:
        key = (c["angle"], c["hand"])
        if key != last:
            rows.append(f'<tr class=grp><td colspan=7>{c["angle"].capitalize()} the wicket '
                        f'to {html.escape(c["hand"])}</td></tr>')
            last = key
        watch = _vwatch(vision.get(rel["cells"].index(c)), "&#9654;", cls="relwatch")
        lo = ' class="few"' if c.get("low") else ""      # few wickets behind it — softened, not hidden

        def _v(x, cls=lo):
            return f'<span{cls}>{x}</span>' if x is not None else '<span class=thin>—</span>'
        rows.append(
            f'<tr><td>{watch}</td><td>{html.escape(_BAND_LABEL.get(c["band"], c["band"]))}</td>'
            f'<td>{c["balls"]}</td><td>{c["wkts"]}</td>'
            f'<td>{_v(c.get("avg"))}</td><td>{_v(c.get("sr"))}</td>'
            f'<td>{_v(c.get("econ"), "")}</td></tr>')
    note = (f'Where you let the ball go across the crease, and what it returned — split by the '
            f"batter's hand and by over/round. Your last {rel.get('years', 3)} years of Test cricket"
            + (f' ({html.escape(rel["seasons"])})' if rel.get("seasons") else "") + '. Figures off '
            f'fewer than {rel.get("low_wkts", 5)} wickets are greyed — read them next to the ball '
            f'and wicket counts. &#9654; plays five balls from that position.')
    inner = (f'<div class="relwrap"><p class="relnote">{note}</p>'
             f'<table class="reltab"><tr><th></th><th>Release</th><th>Balls</th><th>Wkts</th>'
             f'<th>Avg</th><th>SR</th><th>Econ</th></tr>{"".join(rows)}</table></div>')
    return _pack_section("Your release point",
                         "Where you release from across the crease, and what each position returns.",
                         inner=inner, open=False)


def _opp_tiers(slug):
    """{opposition_player_id: tier} from series.json — the squad-status (Most likely XI / In the
    squad / Fringe) coaches assigned per opposition report. Shown on the opponent cards."""
    cfg_path = os.path.join(HERE, "series.json")
    if not os.path.exists(cfg_path):
        return {}
    cfg = json.load(open(cfg_path, encoding="utf-8"))
    base = slug.split("-")[0]                       # e.g. a CA XI slug reuses the base opponent's tiers
    match = next((s for s in cfg.get("series", []) if s.get("slug") == slug), None) \
        or next((s for s in cfg.get("series", []) if s.get("slug", "").startswith(base + "-")), None)
    if match:
        out = {}
        for g in match.get("groups", []):
            for r in g.get("reports", []):
                out.setdefault(str(r["id"]), r.get("tier", "squad"))
        # `tiers` covers the whole squad, batters included (30-09-2026). The group reports only
        # reach the players a group bakes — the bowlers — so every opposition batter card read as
        # "In the squad" whatever the coaches had decided.
        for pid, tier in (match.get("tiers") or {}).items():
            out.setdefault(str(pid), tier)
        return out
    return {}


def render_attack_section(dest_dir, slug=None, no_video=False):
    """Coach-side scouting section: 'How bowlers in the last 3 series have attacked our squad'.
    An index of the whole squad, each opening a page with the EXACT attack-card block from the
    player packs (pace + spin plans, cell vision, dismissals + video). Writes index.html +
    <player>.html + <player>-vision.html + img/ into dest_dir. Returns the player count."""
    import shutil
    squads = json.load(open(SQUADS, encoding="utf-8"))
    players = json.load(open(PLAYERS, encoding="utf-8"))
    cards = _load_cards()
    # Default to the first LIVE squad — an archived one is still in the file, and picking it would
    # bake a finished series' squad into whatever series is being published.
    slug = slug or next((s for s, m in squads.items() if not m.get("archived")), None)
    if slug is None:
        print("  ! attack section: every squad in squads.json is archived — nothing to render")
        return 0
    meta = squads.get(slug, {})
    global _PACK_FMT
    _PACK_FMT = (meta.get("format") or "Test").strip()
    os.makedirs(os.path.join(dest_dir, "img"), exist_ok=True)
    if not no_video:
        try:
            from cricket_core.video import prime_vision
            if not prime_vision(ttl_hours=156):
                raise RuntimeError("no credential can probe a clip")
        except Exception as e:
            print(f"  ! attack-section vision prime failed ({e})")
    opp = _short_opp(meta)
    built = []
    for pid in meta.get("players", []):
        rec = players.get(pid, {"name": pid, "role": "Unknown"})
        name, role = rec.get("name", pid), rec.get("role", "Unknown")
        pslug = _slug(name)
        photo = None
        p = get_photo_path(pid, fmt=(meta.get("format") or "Test"), name=name)
        if p:
            shutil.copy(p, os.path.join(dest_dir, "img", f"{pid}.png"))
            _SITE_IMGS.add(str(pid))
            photo = f"img/{pid}.png"
        card = cards.get(pid)
        vision, cell_vision, snippet = {}, {}, ""
        if not no_video and card and card.get("series"):
            try:
                vision, _hl, _hm, cell_vision, _ov, snippet, _sh, _rv, _mh = _build_vision(
                    dest_dir, pslug, name, card, ({}, {}), opp_clips=None)
            except Exception as e:
                print(f"  ! attack vision {name}: {type(e).__name__}: {e}")
        first = html.escape(name.split()[0])
        body = (EXTRA_CSS
                + _report_top(pid, name, role, meta.get("name", ""))
                + _pack_section(f"How the last attacks bowled to {html.escape(name)}",
                                f"The opposition's trends to {first} over their last few series.",
                                inner=_attack_card_html(card, opp, vision, cell_vision, subject=first)))
        open(os.path.join(dest_dir, f"{pslug}.html"), "w", encoding="utf-8").write(
            _page(f"{name} — how attacks bowled to them", body + snippet,
                  up=("index.html", "Our squad")))
        built.append((pid, name, role, photo, pslug))

    # index — the squad, grouped by role, each row opening that player's attack page
    by_role = {}
    for pid, name, role, photo, pslug in built:
        by_role.setdefault(role, []).append((pid, name, photo, pslug))
    sections = []
    for role, heading in ROLE_ORDER:
        grp = by_role.get(role)
        if not grp:
            continue
        items = []
        for pid, name, photo, pslug in grp:
            av = (f'<img class="avatar" src="{photo}" alt="" loading="lazy">' if photo
                  else f'<span class="avatar">{html.escape(_initials(name))}</span>')
            items.append(f'<li><a href="{pslug}.html" class="rmain" style="text-decoration:none">'
                         f'{av}<span><b>{html.escape(name)}</b>'
                         f'<span class="rr">{html.escape(role)}</span></span></a></li>')
        sections.append(f'<h2 class="tierhead {ROLE_CLASS.get(role,"squad")}">{heading}'
                        f'<span>{len(grp)}</span></h2><ul class="roster">{"".join(items)}</ul>')
    idx = (EXTRA_CSS + '<h1>How attacks have bowled to our squad</h1>'
           f'<p class="lead">{html.escape(meta.get("name",""))} · each squad player\'s last few '
           'series — how the opposition attacks came at them. Tap a player.</p>' + "".join(sections))
    open(os.path.join(dest_dir, "index.html"), "w", encoding="utf-8").write(
        _page("How attacks bowled to our squad", idx, up=("../index.html", meta.get("name", ""))))
    return len(built)


def build(out_dir, no_video=False, only=None, squad=None, include_archived=False, nest=False):
    squads = json.load(open(SQUADS, encoding="utf-8"))
    players = json.load(open(PLAYERS, encoding="utf-8"))
    cards = _load_cards()

    # Resolve WHAT WE ARE BUILDING BEFORE CLEARING ANYTHING. This function empties out_dir, so a
    # refusal after the clear leaves an empty bundle — the "never publish a partial build" trap with
    # nothing left to publish. Decide first, destroy second.
    #
    # A finished series keeps its roster in squads.json so it can be read and restored, but no
    # routine build prepares for it. Without this, adding the next opposition would rebuild every
    # squad ever named — the leak that had CA XI's 14 still being simulated eleven days after their
    # site went offline.
    for s in (squad or []):
        if s not in squads:
            raise SystemExit(f"no squad {s!r} in {os.path.basename(SQUADS)} — "
                             f"have {', '.join(squads)}")
    slugs = [s for s in (squad or squads)
             if include_archived or not squads.get(s, {}).get("archived")]
    skipped = [s for s in (squad or squads) if s not in slugs]
    if not slugs:
        raise SystemExit(
            f"nothing to build: every squad in {os.path.basename(SQUADS)} is archived, so "
            f"{os.path.basename(out_dir)} was left untouched.\n"
            f"Add the next series' roster to squads.json, or pass --include-archived to rebuild a "
            f"finished one.")
    if skipped:
        print(f"  skipping archived squad(s): {', '.join(skipped)}  (--include-archived to build)")
    # A one-squad build normally writes the packs flat at players/<player>.html; two or more nest
    # each squad under its slug. `nest` forces the nested layout for a single squad, and exists for
    # one reason: the layout IS the public URL. South Africa was published nested on 2026-09-19
    # beside Zimbabwe, and when Zimbabwe was archived two days later the automatic flip back to
    # flat would have 404'd every South Africa link a second time in three days.
    single = len(slugs) == 1 and not nest

    os.makedirs(out_dir, exist_ok=True)
    # clear (keep any .git) — unless this is an --only build, which rewrites the named players'
    # pages in place and leaves everyone else's alone. It used to clear everything and then
    # build only the named players, so a targeted run deleted every other pack — the same
    # trap publish_site --only was fixed for on 2026-09-13.
    if only:
        print(f"  --only: rebuilding {len(only)} player(s) in place, other packs left as they are")
    else:
        for f in os.listdir(out_dir):
            if f == ".git":
                continue
            p = os.path.join(out_dir, f)
            if os.path.isdir(p):
                import shutil
                shutil.rmtree(p, ignore_errors=True)
            else:
                os.remove(p)

    if not no_video:                                   # prime a long read SAS so vision links don't
        try:                                           # die after the default 6 h (was the bug)
            from cricket_core.video import prime_vision
            mode = prime_vision(ttl_hours=156)
            if not mode:
                raise RuntimeError("no credential can probe a clip")
            if mode == "identity":
                print("  vision: identity mode — clips resolve UNSIGNED; storage target only, or "
                      "restamp_sas before a GitHub push")
        except Exception as e:
            print(f"  ! vision prime failed ({e}) — vision links may be short-lived or absent")

    for slug in slugs:
        meta = squads[slug]
        # The pack's format comes from the SQUAD, which is where it is recorded — a squad is picked
        # for a format. It decides which reel scope counts as correctly scoped (an ODI pack must not
        # star "ODI:off_spin" as a fallback), which reports the cards link, and which kit the
        # headshots show.
        fmt = (meta.get("format") or "Test").strip()
        global _PACK_FMT
        _PACK_FMT = fmt
        # The whole squad for the index and the photos; only the named players for the pages.
        # With --only the index used to list just the named players, which is a roster page
        # missing most of the roster.
        # A hidden player (squads.json "hidden", Tom 01-12-2026) stays in the squad for the data
        # and gets no pack, no index line and no clip file.
        off = {str(k) for k in (meta.get("hidden") or {})}
        if off:
            print(f"  {slug}: {len(off)} hidden player(s) get no pack: "
                  + ", ".join(players.get(p, {}).get("name", p) for p in sorted(off)))
        roster_all = [(pid, players.get(pid, {"name": pid, "role": "Unknown", "packs": ["batting"]}))
                      for pid in meta.get("players", []) if str(pid) not in off]
        roster = [(pid, rec) for pid, rec in roster_all if not only or pid in only]
        s_dir = out_dir if single else os.path.join(out_dir, slug)
        os.makedirs(s_dir, exist_ok=True)
        if IMG_MODE == "file":                       # copy each roster photo into the bundle once
            img_dir = os.path.join(s_dir, "img")
            os.makedirs(img_dir, exist_ok=True)
            import shutil
            for pid, rec in roster_all:
                p = get_photo_path(pid, fmt=fmt, name=rec.get("name"))
                if p:
                    shutil.copy(p, os.path.join(img_dir, f"{pid}.png"))
                    _SITE_IMGS.add(str(pid))
            # suggested-field maps for the overview overlay (build_overview renders them per
            # bowler group; the pack links whichever group each of our bowlers sees)
            fsrc = os.path.join(HERE, "reports", "fields", _opp_key(slug))
            if os.path.isdir(fsrc):
                fdst = os.path.join(img_dir, "fields")
                os.makedirs(fdst, exist_ok=True)
                n_f = 0
                for grp in os.listdir(fsrc):
                    gdir = os.path.join(fsrc, grp)
                    if not os.path.isdir(gdir):
                        continue
                    for f in os.listdir(gdir):
                        if f.endswith(".png"):
                            shutil.copy(os.path.join(gdir, f), os.path.join(fdst, f))
                            n_f += 1
                if n_f:
                    print(f"  field maps copied: {n_f}")
        up = None if single else ("../index.html", "Series")
        open(os.path.join(s_dir, "index.html"), "w", encoding="utf-8").write(
            _page(f"{meta.get('name','')} — player packs", _roster_body(meta, roster_all), up=up))
        h2h = _load_h2h(slug)
        opp_names = _opp_names(slug)
        opp_bowlers, opp_batters = _opp_roster(slug)  # {id: (name, type/hand)}
        about_bowl, about_bat = _load_about(slug)      # distilled facts, per role, id-keyed
        opp_tiers = _opp_tiers(slug)                    # opposition squad status (XI/squad/fringe)
        # a withdrawn player stays on record and on Scouting, and is off the player packs (Tom, 13-11-2026)
        gone = {p for p, t in opp_tiers.items() if t == "withdrawn"}
        opp_bowlers = {b: v for b, v in opp_bowlers.items() if str(b) not in gone}
        opp_batters = {b: v for b, v in opp_batters.items() if str(b) not in gone}
        similar_data = _load_similar(slug)              # reference-bowler footage per our bowler
        release_data = _load_release_detail()            # opt-in own-release table (per bowler)
        manual_vision = _load_manual_vision(slug)        # hand-supplied footage for uncapped opponents
        global _VAR_KEY                                  # the analyst's variation reels, if published
        _VAR_KEY = _opp_key(slug)
        # signature footage for the opponents shown (N_OPP each) — bowlers get stock/wicket balls
        # (linked from batting packs), batters get scoring/dismissal (linked from bowling packs).
        # An all-rounder gets ALL four kinds (distinct keys → no collision), so their bowler card
        # keeps stock/wicket while their batter card keeps scoring/dismissal.
        _ord = lambda d, ab: sorted((d or {}).items(),
                                    key=lambda kv: -(ab.get(kv[0], {}).get("order", 0)))[:N_OPP]
        opp_clips, clip_scopes = {}, {}
        for bid, _ in _ord(opp_bowlers, about_bowl):
            a = about_bowl.get(bid) or {}
            opp_clips.setdefault(bid, {}).update(
                {"stock": a.get("stock_clips") or [], "wicket": a.get("wicket_clips") or [],
                 "new_ball": a.get("new_ball_clips") or [],
                 "middle": a.get("middle_clips") or [],
                 "death": a.get("death_clips") or []})
            # per batter hand — the stock ball, the wicket balls and the angle all change between
            # bowling to a left-hander and a right-hander, so a pack must show only its own hand.
            # Death overs are hand-scoped for the same reason: the ball a bowler goes to at the
            # death against a left-hander is not the one they go to against a right-hander.
            for _h in ("lhb", "rhb"):
                for _k in ("stock", "wicket", "new_ball", "middle", "death"):
                    opp_clips[bid][f"{_k}_{_h}"] = a.get(f"{_k}_clips_{_h}") or []
                    # a reel standing in from the OTHER hand, declared by build_opponent_about when
                    # this hand has no footage at all — it gets its own playlist key (stockXR_) and
                    # the button says which hand it shows
                    if a.get(f"clip_hand_{_k}_{_h}"):
                        opp_clips[bid].setdefault("_xhand", {})[f"{_k}_{_h}"] = a[f"clip_hand_{_k}_{_h}"]
                    # no stock ball could be identified (the footage that plays is untracked), so
                    # the stock slot holds their recent deliveries — relabelled, never called stock
                    if a.get(f"clip_general_{_k}_{_h}"):
                        opp_clips[bid].setdefault("_general", set()).add(f"{_k}_{_h}")
        for bid, _ in _ord(opp_batters, about_bat):
            a = about_bat.get(bid) or {}
            # per bowling type where we have it — an unscoped reel on a spinner's pack is mostly
            # pace, since that's most of what any batter faces
            d = {"scoring": a.get("scoring_clips") or [], "dismissal": a.get("dismissal_clips") or []}
            for _g in ("pace", "spin", "right_pace", "left_pace", "off_spin", "left_orthodox",
                       "leg_spin", "left_unorthodox"):
                d[f"scoring_{_g}"] = a.get(f"scoring_clips_{_g}") or []
                d[f"dismissal_{_g}"] = a.get(f"dismissal_clips_{_g}") or []
                # how far the reel had to reach for those clips — "Test:off_spin" is the real thing,
                # anything else gets starred on the card
                clip_scopes[(bid, _g)] = a.get(f"clip_scope_{_g}") or ""
            opp_clips.setdefault(bid, {}).update(d)
        # Depth matters: assemble_packs copies this tree to <bundle>/players/, and a MULTI-squad
        # build nests each squad under its slug. A page at players/<slug>/x.html reaching
        # "../scouting/" lands on players/scouting/, which does not exist — every scouting link
        # in a two-squad bundle would be dead. (check_site would refuse the push rather than
        # publish it, but the build has to be right, not merely blocked.)
        bowl_urls, bat_urls, bat_group_urls = _scouting_urls(
            slug, up=("../" if single else "../../"))   # +{batter:{group:url}}
        our_groups = _our_bowl_groups(slug)            # our_bowler -> {pace/spin: batter group}
        our_hands = _our_hands(slug)                   # our_batter_id -> lhb/rhb
        # h2h counts kept per DIRECTION — an all-rounder can both face and bowl to the same
        # opponent, so a single (me, them) dict would collide (wrong count vs a correct video).
        bat_rows = {(r["striker_id"], r["bowler_id"]): r for r in (h2h or {}).get("our_batting", [])}
        bowl_rows = {(r["bowler_id"], r["striker_id"]): r for r in (h2h or {}).get("our_bowling", [])}
        # copy opposition photos (bowlers + batters). Deduped on the DESTINATION FILE, not the
        # player id: `img/` is per squad folder when squads nest, and a module-level set of ids
        # meant the second squad built skipped every opponent the first had already copied. On
        # 28-09-2026 that was the nine South Africans in both the ODI and the Test squad — 353 dead
        # headshot links on the Test packs, caught by check_site at the dry run.
        if IMG_MODE == "file":
            import shutil
            for oid, (onm, _t) in list(opp_bowlers.items()) + list(opp_batters.items()):
                target = os.path.join(s_dir, "img", f"{oid}.png")
                if os.path.exists(target):
                    continue
                p = get_photo_path(oid, fmt=fmt, name=onm)
                if p:
                    shutil.copy(p, target)
                    _SITE_IMGS.add(str(oid))
        for pid, rec in roster:
            name = rec.get("name", pid)
            if only and pid not in only:               # prototype: build a chosen few
                continue
            pslug = _slug(name)
            bts = rec.get("bowl_types", [])            # [] for a batter, [pace]/[spin]/[pace,spin]
            vision, h2h_links, h2h_map, cell_vision, opp_vision, vsnip = {}, [], {}, {}, {}, ""
            # `sb` (this bowler's similar-reference-bowler record) is read further down when the
            # bowling page is written, but was only ASSIGNED inside the vision branch below. Any
            # build that skips vision — --no-video, or a bowler with no attack card, no h2h and no
            # opposition clips — reached it unbound and died with UnboundLocalError.
            sb = None
            similar_href, release_vision, manual_href = None, {}, {}
            extra = _h2h_playlists(h2h, pid, players, opp_names) if h2h else ({}, {})
            had_bat = bool(h2h and any(r["striker_id"] == pid for r in h2h.get("our_batting", [])))
            had_bowl = bool(h2h and any(r["bowler_id"] == pid for r in h2h.get("our_bowling", [])))
            # opponent signature footage (bowler stock/wicket, batter scoring/dismissal) shows
            # even with no h2h footage, so build the vision page whenever there are opp clips
            if not no_video and (cards.get(pid) or extra[0] or opp_clips):
                sb = similar_data.get(pid)
                sb_payload = ({"name": sb["name"], "clips": sb["clips"],
                               "title": f'How {sb["name"]} bowled to {_short_opp(meta)}'}
                              if sb and sb.get("clips") else None)
                try:
                    (vision, h2h_links, h2h_map, cell_vision, opp_vision, vsnip, similar_href,
                     release_vision, manual_href) = _build_vision(
                        s_dir, pslug, name, cards.get(pid), extra, opp_clips=opp_clips,
                        similar=sb_payload, manual=manual_vision,
                        release=release_data.get(pid),
                        manual_keys=_manual_keys_for(pid, our_hands, our_groups, bts))
                except Exception as e:
                    print(f"  ! vision for {name}: {type(e).__name__}: {e}")
            # tab list: Batting + one page per bowling type
            bat_href = f"{pslug}-batting.html"
            pages = [("Batting", bat_href)]
            for bt in bts:
                lbl = "Bowling" if len(bts) == 1 else f"Bowling: {bt.capitalize()}"
                pages.append((lbl, f"{pslug}-bowling-{bt}.html"))
            hand = our_hands.get(pid, "rhb")           # link the bowler report for THIS hand
            # ... falling back to the hand-agnostic report where that is all there is. A Test report
            # is rendered per hand; an ODI/T20 report carries both hands in its match-ups table and
            # is keyed "all". Without the fallback an ODI batting pack linked no reports at all.
            bat_report = {bid: (hmap.get(hand) or hmap.get("all"))
                          for bid, hmap in bowl_urls.items() if (hmap.get(hand) or hmap.get("all"))}
            open(os.path.join(s_dir, bat_href), "w", encoding="utf-8").write(
                _page(f"{name} — batting",
                      _batting_body(meta, pid, rec, cards.get(pid), vision, h2h_links, had_bat,
                                    opp_bowlers=opp_bowlers, about=about_bowl, report_urls=bat_report,
                                    h2h_map=h2h_map, h2h_rows=bat_rows,
                                    pages=pages, current=bat_href, hand=hand, cell_vision=cell_vision,
                                    opp_vision=opp_vision, opp_tiers=opp_tiers,
                                    manual_href=manual_href, fmt=fmt) + vsnip,
                      up=("index.html", "Squad")))
            for bt in bts:
                bowl_href = f"{pslug}-bowling-{bt}.html"
                # link the opposition-batter report SCOPED to this bowler's exact type (Green→
                # right_pace, Lyon→off_spin); fall back to the combined overview if not rendered.
                grp = (our_groups.get(pid) or {}).get(bt)
                bt_report = {bid: ((bat_group_urls.get(bid, {}).get(grp) if grp else None)
                                   or bat_urls.get(bid))
                             for bid in opp_batters} if opp_batters else {}
                # SAY SO WHEN THE FALLBACK FIRES (2026-09-21). The `or bat_urls.get(bid)` above is
                # deliberate — a missing focused render must not break a build — but it was silent,
                # so a pack serving plans pooled across every bowling type looked identical to a
                # correct one. Zampa's South Africa pack linked reports with 0 mentions of leg spin
                # and shipped twice. The publish gate now refuses this; this line is so the build
                # itself says it, which is where it is cheapest to notice.
                if opp_batters:
                    _comb = [b for b in opp_batters
                             if not (grp and bat_group_urls.get(b, {}).get(grp))]
                    if _comb:
                        print(f"  ! {name} ({grp or 'UNTYPED — no bowl_groups'}): "
                              f"{len(_comb)}/{len(opp_batters)} batters link the COMBINED report "
                              f"— plans pooled across all bowling types")
                open(os.path.join(s_dir, bowl_href), "w", encoding="utf-8").write(
                    _page(f"{name} — bowling ({bt})",
                          _bowling_body(meta, pid, rec, opp_batters=opp_batters, about=about_bat,
                                        report_urls=bt_report, h2h_links=h2h_links,
                                        had_meetings=had_bowl, h2h_map=h2h_map, h2h_rows=bowl_rows,
                                        pages=pages, current=bowl_href, btype=bt,
                                        opp_vision=opp_vision, opp_tiers=opp_tiers,
                                        similar_href=similar_href,
                                        similar_name=(sb["name"] if sb else None),
                                        overview=_load_overview(slug, grp or bt),
                                        release=(release_data.get(pid) if bt == "pace" else None),
                                        release_vision=release_vision,
                                        manual_href=manual_href, group=(grp or bt),
                                        clip_scopes=clip_scopes, fmt=fmt) + vsnip,
                      up=("index.html", "Squad")))
        print(f"  {slug}: {len(roster)} players -> {s_dir}")

    if not single:
        items = "\n".join(
            f'<li><a href="{s}/index.html"><b>{html.escape(squads[s].get("name", s))}</b>'
            f'<span class="sub">{html.escape(squads[s].get("opposition",""))}</span></a>'
            f'<span class="n">{len(set(map(str, squads[s].get("players", []))) - set(map(str, squads[s].get("hidden") or {})))}'
            f' players</span></li>' for s in slugs)
        open(os.path.join(out_dir, "index.html"), "w", encoding="utf-8").write(
            _page("Player packs", f'<h1>Player packs</h1><p class="lead">Select a series.</p>'
                                  f'<ul class="cards">{items}</ul>'))
    open(os.path.join(out_dir, ".nojekyll"), "w").close()
    print(f"Built player site -> {out_dir}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default="player_site")
    ap.add_argument("--no-video", action="store_true",
                    help="skip minting SAS / resolving dismissal clips (fast offline build)")
    ap.add_argument("--only", nargs="*", help="build only these player ids (prototype)")
    ap.add_argument("--squad", nargs="*", help="build only these squad slugs (default: every LIVE "
                    "squad in squads.json). `python squads.py` lists them.")
    ap.add_argument("--include-archived", action="store_true",
                    help="also build squads marked `archived` (deliberate override — the series is "
                         "over and the packs for it have been taken offline)")
    ap.add_argument("--nest", action="store_true",
                    help="keep each squad under players/<slug>/ even when only one is built — the "
                         "layout is the published URL, so use this when a bundle drops back to a "
                         "single squad and its links must keep working")
    ap.add_argument("--squads", help="alternate squads file (default squads.json). Legacy: the CA XI "
                    "roster now lives in squads.json as its own slug, so prefer --squad.")
    args = ap.parse_args()
    if args.squads:
        global SQUADS
        SQUADS = os.path.join(HERE, args.squads)
    build(os.path.join(HERE, args.out), no_video=args.no_video,
          only=set(args.only) if args.only else None,
          squad=args.squad, include_archived=args.include_archived, nest=args.nest)
    # A clip storage could not answer for (after retries) is dropped from its reel, and a reel
    # with none left disappears — on 01-10-2026 that was 47 head-to-head reels whose clips all
    # existed, through a build that reported success. Refuse to call that a finished build.
    from cricket_core.video import probe_errors
    if not args.no_video and probe_errors():
        sys.exit(f"REFUSING: {probe_errors()} clip(s) got no answer from storage (network), so "
                 f"their reels may be short or missing. The pages are written but must not be "
                 f"published — re-run the build.")


if __name__ == "__main__":
    main()
