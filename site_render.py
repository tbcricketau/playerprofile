"""
site_render.py — the shared card + page shell for the scouting SITE (publish_site, the static
bundle) AND the local audit web app (webapp). Both render off this so the test app is identical to
the built app: bold name (no hyperlink), bowler type, a badge, then View report / ▶ Vision / PDF.

The only per-app difference is the badge (opposition site = likely-XI tier; audit app = a format
badge signifying a test report) and the hrefs (relative files vs Flask routes).
"""
import html as _html
import re

# Bowler type as printed in the report's sub-line (for the card's type label).
TYPE_RE = re.compile(r"(Right Fast|Left Fast|Right Medium|Left Medium|Off Spin|"
                     r"Left Orthodox|Leg Break|Left Unorthodox)")

# Badge → (section heading, short chip). Order = reading priority on the opposition site.
TIER_META = [("xi", "Most likely XI", "XI"),
             ("squad", "In the squad", "Squad"),
             ("fringe", "Fringe / outside chance", "Fringe"),
             # out of the squad, kept on record and on Scouting, off the player packs (Tom, 13-11-2026)
             ("withdrawn", "Withdrawn", "Withdrawn"),
             ("reference", "Reference — our bowlers", "Ref"),
             ("test", "Test report", "TEST")]        # audit-app badge (no XI/squad in that env)
TIER_CHIP = {t: chip for t, _h, chip in TIER_META}


def report_card(title, btype, report_href, pdf_href=None, vision_href=None,
                badge=None, badge_class="squad", photo=None, initials=""):
    """One report row: headshot, bold name (not a link), bowler type + badge, then
    View report / ▶ Vision / PDF."""
    chip = f'<span class="tier {badge_class}">{_html.escape(badge)}</span>' if badge else ""
    if photo:
        av = f'<img class="rav" src="{photo}" alt="" loading="lazy">'
    elif initials:
        av = f'<span class="rav">{_html.escape(initials)}</span>'
    else:
        av = ""                                   # no headshot context (e.g. the local audit app)
    btns = f'<a class="btn" href="{report_href}">View report</a>'
    if vision_href:
        btns += f'<a class="btn ghost" href="{vision_href}">▶ Vision</a>'
    if pdf_href:
        btns += f'<a class="btn ghost" href="{pdf_href}">View as PDF</a>'
    return (f'<li>{av}<div class="rinfo"><b>{_html.escape(title)}</b>{chip}'
            + (f'<span class="rtype">{_html.escape(btype)}</span>' if btype else "")
            + "</div>" + btns + "</li>")


def group_heading(title, count, cls=""):
    return f'<h2 class="tierhead {cls}">{_html.escape(title)}<span>{count}</span></h2>'


SHELL = """<!doctype html><meta charset=utf8><meta name=viewport content="width=device-width,initial-scale=1">
<title>{{title}}</title>
{{click_guard}}
<style>
 :root{color-scheme:light}
 body{font:15px/1.5 Inter,-apple-system,Segoe UI,sans-serif;max-width:760px;margin:0 auto;padding:24px 16px 48px;color:#1a1a2e;background:#F5F7FA}
 .crumb{font-size:13px;margin-bottom:14px} .crumb a{color:#6b7280;text-decoration:none} .crumb a:hover{color:#003087}
 h1{color:#003087;font-size:22px;margin:2px 0 2px} .lead{color:#6b7280;margin:0 0 16px}
 ul.cards{list-style:none;padding:0;margin:0}
 ul.cards li{padding:13px 15px;border:1px solid #e5e7eb;border-radius:10px;margin:8px 0;background:#fff;display:flex;align-items:center;gap:10px;box-shadow:0 1px 3px rgba(0,0,0,.04)}
 ul.cards a{color:#003087;text-decoration:none;font-weight:600;flex:1} ul.cards a:hover b{text-decoration:underline}
 ul.cards b{display:block} .sub{display:block;color:#6b7280;font-size:12px;font-weight:400;margin-top:2px}
 .n{color:#6b7280;font-size:12px;white-space:nowrap} .pdf{flex:0 0 auto;font-size:12px;background:#eef1f6;padding:3px 9px;border-radius:6px;font-weight:600}
 ul.reports{list-style:none;padding:0;margin:0}
 ul.reports li{padding:12px 15px;border:1px solid #e5e7eb;border-radius:10px;margin:8px 0;background:#fff;display:flex;align-items:center;gap:12px;box-shadow:0 1px 3px rgba(0,0,0,.04)}
 ul.reports .rav{width:44px;height:44px;border-radius:50%;object-fit:cover;background:#eef1f6;flex:0 0 auto;display:flex;align-items:center;justify-content:center;font-size:15px;font-weight:700;color:#9aa4b2}
 ul.reports .rinfo{flex:1;min-width:0} ul.reports .rinfo b{font-size:15px;color:#1a1a2e} ul.reports .rtype{display:block;color:#6b7280;font-size:13px;margin-top:1px}
 .tier{display:inline-block;margin-left:8px;font-size:11px;font-weight:700;padding:2px 8px;border-radius:999px;vertical-align:middle}
 .tier.xi{background:#dcfce7;color:#15803d} .tier.squad{background:#e0e7ff;color:#3730a3} .tier.fringe{background:#eef2f6;color:#64748b} .tier.reference{background:#fef3c7;color:#92400e} .tier.test{background:#e0e7ff;color:#3730a3} .tier.withdrawn{background:#f3f4f6;color:#6b7280}
 h2.tierhead{font-size:14px;color:#1a1a2e;margin:22px 0 8px;display:flex;align-items:center;gap:8px;padding-left:8px;border-left:3px solid #cbd5e1}
 h2.tierhead:first-of-type{margin-top:10px} h2.tierhead.xi{border-left-color:#15803d} h2.tierhead.squad{border-left-color:#3730a3} h2.tierhead.fringe{border-left-color:#94a3b8} h2.tierhead.test{border-left-color:#003087} h2.tierhead.withdrawn{border-left-color:#d1d5db;color:#6b7280}
 h2.tierhead span{font-size:12px;font-weight:600;color:#6b7280;background:#eef1f6;border-radius:999px;padding:1px 8px}
 ul.reports a.btn{flex:0 0 auto;font-size:13px;font-weight:600;text-decoration:none;padding:7px 14px;border-radius:7px;background:#003087;color:#fff;white-space:nowrap}
 ul.reports a.btn.ghost{background:#eef1f6;color:#003087;border:1px solid #d5dced}
 @media(max-width:520px){ul.reports li{flex-wrap:wrap} ul.reports .rinfo{flex:1 0 100%;margin-bottom:6px}}
 .empty{color:#6b7280;font-style:italic} .note{color:#9ca3af;font-size:12px;margin-top:22px}
 h2.sect{font-size:12px;letter-spacing:.06em;text-transform:uppercase;color:#6b7280;margin:18px 0 6px}
 /* one row of tabs for everything in a series (coach view, 04-10-2026) */
 nav.stabs{display:flex;gap:2px;margin:-4px 0 18px;border-bottom:1px solid #e5e7eb;overflow-x:auto;scrollbar-width:none}
 nav.stabs a{position:relative;padding:9px 11px;text-decoration:none;color:#6b7280;white-space:nowrap;font-weight:700;font-size:13px;letter-spacing:.04em;text-transform:uppercase}
 nav.stabs a.on{color:#003087} nav.stabs a.on::after{content:"";position:absolute;left:8px;right:8px;bottom:-1px;height:3px;background:#003087}
 /* two rows since Batting plans (Tom, 04-10-2026): the side, then that side's pages */
 .snav{margin:-4px 0 18px} .snav nav.stabs{margin:0} .snav nav.l1 a{font-size:15px;padding:10px 13px} .snav nav.l2{border-bottom:0} .snav nav.l2 a{font-size:12.5px;padding:8px 10px}
 .crumb .dot{color:#9ca3af;margin:0 6px}
 /* a bowler card's how-to-play rows and the field's estimate line */
 .pcard .htp{margin:12px 0 0;display:grid;gap:6px} .pcard .htp .row{display:grid;grid-template-columns:108px minmax(0,1fr);gap:10px;align-items:baseline}
 .pcard .htp .k{font-size:11px;font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:#6b7280} .pcard .htp ul{margin:0;padding-left:16px} .pcard .htp li,.pcard .htp .v{font-size:14.5px} .pcard .htp b{color:#003087}
 .pcard .who .t{color:#6b7280;font-size:13px;font-weight:600} .pcard .est{color:#6b7280;font-size:12.5px;margin:8px 0 0;padding-left:16px} .pcard .est li{margin:2px 0}
 .pcard .fig .v small{font-size:13px;font-weight:600;color:#6b7280} .pcard .fhead a{color:#003087}
 .pcard .figs.fn{grid-template-columns:repeat(var(--n,6),minmax(0,1fr))}
 @media(max-width:860px){.pcard .figs.fn{grid-template-columns:repeat(4,minmax(0,1fr))}}
 @media(max-width:860px){.pcard .htp .row{grid-template-columns:1fr;gap:0}}
 /* their bowlers as a grid of tiles */
 ul.bgrid{list-style:none;padding:0;margin:0 0 6px;display:grid;grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:10px}
 ul.bgrid a{display:flex;align-items:center;gap:11px;padding:10px 12px;border:1px solid #e5e7eb;border-radius:10px;background:#fff;text-decoration:none;color:#1a1a2e;box-shadow:0 1px 3px rgba(0,0,0,.04)}
 ul.bgrid a:hover{border-color:#003087} ul.bgrid .rav{width:44px;height:44px;border-radius:50%;object-fit:cover;background:#eef1f6;flex:0 0 auto;display:flex;align-items:center;justify-content:center;font-size:14px;font-weight:700;color:#9aa4b2}
 ul.bgrid .bi{min-width:0;flex:1} ul.bgrid .bi b{display:block;font-size:14.5px;line-height:1.2} ul.bgrid .bi span.t{display:block;color:#6b7280;font-size:12.5px;margin-top:1px}
 ul.bgrid .tier{margin-left:0}
 /* a plan pack: the technique switch, then a card per batter */
 .seg{display:flex;margin:0 0 16px;border:1px solid #cbd5e1;border-radius:6px;width:max-content;max-width:100%;overflow:hidden;background:#fff}
 .seg button{background:transparent;border:0;color:#1a1a2e;padding:8px 14px;font:inherit;font-weight:700;font-size:13px;letter-spacing:.04em;text-transform:uppercase;display:flex;flex-direction:column;align-items:flex-start;line-height:1.15;cursor:pointer}
 .seg button+button{border-left:1px solid #e5e7eb} .seg button.on{background:#003087;color:#fff}
 .seg small{font-weight:500;font-size:11.5px;letter-spacing:0;text-transform:none;opacity:.85}
 h2.tier{font-size:13px;letter-spacing:.06em;text-transform:uppercase;margin:16px 0 8px;padding-left:8px;border-left:3px solid #15803d;display:flex;align-items:center;gap:8px}
 h2.tier span{font-size:12px;font-weight:600;color:#6b7280;background:#eef1f6;border-radius:999px;padding:1px 8px} h2.tier.squad{border-left-color:#94a3b8} h2.tier.withdrawn{border-left-color:#d1d5db;color:#6b7280;margin-top:28px}
 .pcard{background:#fff;border:1px solid #e5e7eb;border-radius:10px;box-shadow:0 1px 3px rgba(0,0,0,.04);padding:16px 18px;margin:0 0 12px;display:grid;grid-template-columns:minmax(0,1.25fr) minmax(0,.9fr);gap:14px 26px;align-items:start}
 .pcard .who{display:flex;align-items:center;gap:12px} .pcard .who img,.pcard .who .rav{width:56px;height:56px;border-radius:50%;object-fit:cover;background:#eef1f6;flex:none;display:flex;align-items:center;justify-content:center;font-weight:700;color:#9aa4b2}
 .pcard .who h3{margin:0;font-size:21px;line-height:1.1;display:flex;align-items:center;gap:8px;flex-wrap:wrap} .pcard .hand{color:#6b7280;font-size:13px;font-weight:600}
 .pcard .plan{font-size:16px;line-height:1.45;margin:10px 0 0} .pcard .plan b{color:#003087} .pcard .thin{color:#6b7280;font-style:italic;font-size:14px}
 .pcard .notes{margin:10px 0 0;padding:9px 12px;background:#eef1f6;border-radius:6px} .pcard .notes .lbl{display:block;font-size:11px;letter-spacing:.06em;text-transform:uppercase;color:#6b7280;font-weight:700;margin-bottom:2px}
 .pcard .notes ul{margin:0;padding-left:18px;display:block} .pcard .notes li{font-weight:600;font-size:14px} .pcard .notes .none{color:#6b7280;font-style:italic;margin:0}
 /* the generated lines, under the coaches' notes (Tom, 04-10-2026) */
 .pcard .scout{margin:12px 0 0;padding:2px 0 2px 12px;border-left:3px solid #e5e7eb} .pcard .scout .lbl{display:block;font-size:11px;letter-spacing:.06em;text-transform:uppercase;color:#6b7280;font-weight:700;margin-bottom:2px}
 .pcard .scout .plan{margin:0} .pcard .scout .plan+.htp{margin-top:6px} .pcard .scout .htp{margin:2px 0 0} .pcard .scout .none{color:#6b7280;font-style:italic;margin:0}
 .pcard .figs{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:8px;margin:12px 0 0} .pcard .figs.f5{grid-template-columns:repeat(5,minmax(0,1fr))}
 .pcard .fig{border-top:2px solid #e5e7eb;padding-top:5px;min-width:0} .pcard .fig .v{font-size:20px;font-weight:700;line-height:1.05;font-variant-numeric:tabular-nums} .pcard .fig .v.sm{font-size:13.5px;font-weight:600;line-height:1.25;margin-top:3px}
 .pcard .fig .k{display:block;color:#6b7280;font-size:10.5px;letter-spacing:.04em;text-transform:uppercase;margin-top:2px} .pcard .fig .muted{color:#6b7280;font-style:italic;font-weight:500}
 .pcard .fig .s{display:block;color:#6b7280;font-size:11px;margin-top:1px} .pcard .fig .na{color:#9aa4b2}
 .pcard .scout ul.sl{margin:0;padding-left:18px} .pcard .scout ul.sl li{font-size:15px;line-height:1.45;margin:1px 0} .pcard .scout ul.sl b{color:#003087}
 .pcard .scout .foot{color:#6b7280;font-size:12px;line-height:1.4;margin:6px 0 0}
 /* a figure, scouting line or fact that opens the report at its section (Tom, atq 11-12-2026) */
 .pcard a.go{color:inherit;text-decoration:none} .pcard a.fig.go{display:block} .pcard a.fig.go:hover{border-top-color:#003087} .pcard a.fig.go:hover .k{color:#003087}
 .pcard a.fig.go .k::after,.pcard .scout a.go::after,.pcard .htp a.go::after{content:" \\203A";color:#9aa4b2;font-weight:700}
 .pcard .scout a.go:hover,.pcard .htp a.go:hover{text-decoration:underline;text-decoration-color:#9aa4b2;text-underline-offset:3px}
 .pcard .acts{display:flex;flex-wrap:wrap;gap:8px;margin:12px 0 0} .pcard .acts a{font-size:13px;font-weight:600;text-decoration:none;padding:7px 13px;border-radius:7px;background:#eef1f6;color:#003087;border:1px solid #d5dced} .pcard .acts a.solid{background:#003087;color:#fff;border-color:#003087}
 .pcard .fieldp{border-left:1px solid #e5e7eb;padding-left:22px;min-width:0}
 .pcard .fhead{display:flex;align-items:center;gap:6px 10px;flex-wrap:wrap;margin-bottom:6px} .pcard .fhead .ftags{display:flex;flex-wrap:wrap;gap:5px;flex:1 1 auto;min-width:0} .pcard .fhead .ftags .tag{font-size:11.5px;padding:2px 7px} .pcard .fhead a{margin-left:auto} .pcard .fhead .lbl{font-size:12px;font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:#003087} .pcard .fhead .by{color:#6b7280;font-size:12px} .pcard .fhead a{font-size:12.5px;font-weight:600;white-space:nowrap}
 .pcard .fieldp svg{width:100%;height:auto;display:block}
 .pcard .chips{display:flex;flex-wrap:wrap;gap:6px;margin:8px 0 0} .pcard .chips button{background:#fff;border:1px solid #e5e7eb;border-radius:6px;padding:5px 10px;font:inherit;font-size:12.5px;color:#6b7280;cursor:pointer} .pcard .chips button.on{border-color:#003087;color:#003087;font-weight:600;box-shadow:0 0 0 2px rgba(0,48,135,.12)}
 .pcard .setline{display:flex;flex-wrap:wrap;gap:4px 14px;margin:8px 0 0;font-size:12.5px} .pcard .setline b{letter-spacing:.06em;text-transform:uppercase;color:#6b7280;font-size:11px;margin-right:4px}
.pcard .kfl{margin:10px 0 0;border-top:1px solid #e5e7eb;padding-top:8px;font-size:13.5px} .pcard .kfl .lbl{display:block;font-size:11px;letter-spacing:.06em;text-transform:uppercase;color:#6b7280;font-weight:700;margin-bottom:2px} .pcard .kfl p{margin:2px 0 0} .pcard .kfl p:first-letter{text-transform:uppercase} .pcard .kfl b{letter-spacing:.06em;text-transform:uppercase;color:#6b7280;font-size:11px;margin-right:6px}
 .pcard .fnone{color:#6b7280;font-style:italic;font-size:13.5px;margin:0} .pcard .tags{display:flex;flex-wrap:wrap;gap:5px;margin:8px 0 0} .pcard .tag{background:#eef1f6;color:#003087;border-radius:4px;padding:2px 8px;font-size:12px;font-weight:600}
 .pcard .shots{margin:12px 0 0} .pcard .shots .lbl{display:block;font-size:11px;letter-spacing:.06em;text-transform:uppercase;color:#6b7280;font-weight:700}
 .pcard .shots .figs{margin-top:6px} .pcard .fig .v small.ln{display:block;margin-top:2px;font-size:11.5px;line-height:1.2}
 .pcard .fig .k i{display:inline-block;width:9px;height:9px;border-radius:2px;margin-right:5px;vertical-align:0}
 .pcard .cap{color:#6b7280;font-size:12px;margin:6px 0 0} .pcard .fieldp .cap{text-align:center} .pcard .pview{margin:0 0 8px}
 .pcard .sleg{display:flex;flex-wrap:wrap;justify-content:center;gap:6px 16px;font-size:13px;margin:6px 0 0} .pcard .sleg span{display:inline-flex;align-items:center;gap:6px} .pcard .sleg i{width:14px;height:4px;border-radius:2px;display:inline-block}
 @media(max-width:860px){.pcard{grid-template-columns:1fr} .pcard .fieldp{border-left:0;padding-left:0;border-top:1px solid #e5e7eb;padding-top:12px} .pcard .figs,.pcard .figs.f5{grid-template-columns:repeat(3,minmax(0,1fr))}}
 details.archive{margin-top:26px;border-top:1px solid #e5e7eb}
 details.archive>summary{cursor:pointer;list-style:none;display:flex;align-items:center;gap:8px;padding:12px 0 4px;font-weight:700;font-size:15px;color:#1a1a2e}
 details.archive>summary::-webkit-details-marker{display:none}
 details.archive>summary::before{content:"";width:7px;height:7px;border:solid #6b7280;border-width:0 2px 2px 0;transform:rotate(-45deg);margin:0 4px 0 2px;transition:transform .15s}
 details.archive[open]>summary::before{transform:rotate(45deg);margin-top:-3px}
 details.archive>.sub{margin:0 0 6px}
</style>
<div class="crumb">{{crumb}}</div>
{{tabs}}{{body}}
"""


def series_tabs(items, active):
    """The row of tabs every page of a series carries: [(key, label, href)], one marked `active`."""
    return ('<nav class="stabs" aria-label="This series">'
            + "".join(f'<a href="{href}"{" class=\"on\"" if key == active else ""}>{_html.escape(label)}</a>'
                      for key, label, href in items) + "</nav>")


def series_nav(sides, side, active, extra=""):
    """The two rows every page of a series carries since Batting plans (Tom, 04-10-2026): the sides,
    then the pages of the one open. `sides` is [(key, label, [(key, label, href)])], in the order
    the top row shows them. `extra` goes under the rows, inside the block (the Publish to players
    bar), and must hold no <div>: `build_coach_site._insert_tabs` finds the block's end by its first
    closing div."""
    top = "".join(f'<a href="{_html.escape(items[0][2])}"{" class=\"on\"" if key == side else ""}>{_html.escape(label)}</a>'
                  for key, label, items in sides if items)
    rows = next((items for key, _l, items in sides if key == side), [])
    second = ('<nav class="stabs l2" aria-label="Pages">'
              + "".join(f'<a href="{_html.escape(href)}"{" class=\"on\"" if key == active else ""}>{_html.escape(label)}</a>'
                        for key, label, href in rows) + "</nav>") if rows else ""
    return f'<div class="snav"><nav class="stabs l1" aria-label="Plans">{top}</nav>{second}{extra}</div>'


def bowler_tile(name, btype, href, badge=None, badge_class="squad", photo=None, initials=""):
    """One tile of the bowlers grid: headshot, name, type, tier chip; the whole tile opens the report."""
    av = (f'<img class="rav" src="{photo}" alt="" loading="lazy">' if photo
          else f'<span class="rav">{_html.escape(initials)}</span>')
    chip = f'<span class="tier {badge_class}">{_html.escape(badge)}</span>' if badge else ""
    return (f'<li><a href="{href}">{av}<span class="bi"><b>{_html.escape(name)}</b>'
            + (f'<span class="t">{_html.escape(btype)}</span>' if btype else "") + f'</span>{chip}</a></li>')


def page(title, body, up=None, tabs="", wide=False):
    """`wide` widens the shell for a page of cards with a field beside each (the plan packs). `up` is
    one (href, label) or a list of them — a series page's crumb is Scouting, then the series."""
    trail = [up] if up and isinstance(up[0], str) else list(up or [])
    crumb = '<span class="dot">·</span>'.join(
        f'<a href="{href}">{"← " if k == 0 else ""}{_html.escape(label)}</a>' for k, (href, label) in enumerate(trail))
    if wide:
        tabs = "<style>body{max-width:1120px}</style>" + (tabs or "")
    # The guard goes in the head so a play button clicked while the page is still downloading is
    # held rather than followed — the player's data block is a megabyte of JSON at the end of the
    # page, and until it lands the href leads to the standalone vision page (see click_guard).
    try:
        from cricket_core.video import click_guard
        guard = click_guard()
    except Exception:                                    # pragma: no cover - cosmetic only
        guard = ""
    return (SHELL.replace("{{title}}", _html.escape(title)).replace("{{click_guard}}", guard)
                 .replace("{{crumb}}", crumb).replace("{{tabs}}", tabs or "").replace("{{body}}", body))
