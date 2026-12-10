"""The bowling plan summary (Tom, 07-12-2026): every opposition batter on one page against one
bowling type. Batter | Bowling plan | Key field placements, as the pace meeting slide read.

Two builders write it and `plan_summary.js` draws both:
  build_hub_packs.py   <player>-plans-<type>.html, opened from the first row of a bowling pack.
                       One type, the planner as at the last Publish to players.
  build_coach_site.py  plans/summary.html, a tab under Bowling plans. Every type the series has an
                       overview for, the coaches' saves as they stand, and a Print button.

The page holds what a build knows: who the batters are, in the pack's order, and the plan from the
data. The coaches' notes are fetched from the planner when the page opens, so nothing a coach wrote
is stored in a built file, and no build writes to the planner.

Key field placements names only the key fielders, and a coach picks them on the Scouting page
(Tom, 07-12-2026, his option C): slips with a count, the key fielders and the fielders out on the
rope, per batter and bowling type. They are not read from the saved fields. The page saves them
through the planner's own notes save, under the pack `kf_<type>`, so each save is a revision, a
Publish to players sends them with everything else, and `fieldbackup.py` covers them.

The pack page's name carries neither "-batting" nor "-bowling-", so `audit_pack_hands` does not
read it as a pack page. It holds no vision.
"""
import html
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
JS = os.path.join(HERE, "plan_summary.js")
E = html.escape

LABEL = {"right_pace": "Right-arm pace", "left_pace": "Left-arm pace", "off_spin": "Off spin",
         "left_orthodox": "Left-arm orthodox", "leg_spin": "Leg spin", "left_unorthodox": "Left-arm wrist spin",
         "pace": "Pace", "spin": "Spin"}

CSS = """
.psum{--a:var(--accent,#0d5b3b);--b:var(--band,#0a3d2a);--g:var(--gold,#e8b400);--l:var(--line,#e5e7eb);--m:var(--muted,#6b7280);
  background:#fff;border:1px solid var(--l);border-radius:8px;padding:16px;font-size:14.5px;color:var(--ink,#1a1a2e)}
.psum .shead{display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:12px}
.psum h2{margin:0;font-weight:700;font-size:24px;line-height:1.1;color:var(--b)} .psum h2 span{color:var(--a);white-space:nowrap}
.psum .ctl{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.psum .types{display:flex;flex-wrap:wrap;gap:4px}
.psum button{font:600 13px/1.2 inherit;font-family:inherit;letter-spacing:0;text-transform:none;width:auto;min-height:0;cursor:pointer;
  color:var(--a);background:#fff;border:1px solid var(--line-strong,#cbd5e1);border-radius:4px;padding:7px 11px}
.psum button.on{color:#fff;background:var(--a);border-color:var(--a)}
.psum button.print{border-color:var(--a)}
.psum .phead{display:none} .psum .shead h2{flex:1 1 auto}
.psum table.sum{width:100%;border-collapse:collapse;table-layout:fixed}
.psum table.sum th{text-align:left;background:var(--b);color:#fff;font-weight:700;font-size:13px;letter-spacing:.06em;text-transform:uppercase;padding:8px 12px}
.psum table.sum td{border-bottom:1px solid var(--l);padding:10px 12px;vertical-align:top;line-height:1.4;white-space:normal;overflow-wrap:anywhere}
.psum table.sum th:first-child{width:210px} .psum table.sum th:last-child{width:38%}
.psum tr.brk td{background:#f3f5f4;font-weight:700;font-size:12px;letter-spacing:.06em;text-transform:uppercase;color:var(--m);padding:6px 12px}
.psum td.who a,.psum td.who .a{display:flex;gap:10px;align-items:center;color:inherit;text-decoration:none}
.psum td.who .av{width:40px;height:40px;border-radius:50%;object-fit:cover;object-position:top;background:#e6efe9;flex:none;display:flex;align-items:center;justify-content:center;font-weight:700;font-size:13px;color:var(--a)}
.psum td.who .nm{display:flex;flex-direction:column;align-items:flex-start;min-width:0}
.psum td.who b{font-size:15.5px} .psum td.who i{font-style:normal;font-size:12.5px;color:var(--m)}
.psum td.who .xi{font-size:10.5px;font-weight:700;letter-spacing:.06em;color:#fff;background:var(--a);border-radius:3px;padding:1px 5px;margin:2px 0}
.psum td.who a:hover b{text-decoration:underline}
.psum ul{margin:0;padding-left:18px} .psum li{margin:1px 0} .psum td p{margin:0 0 2px}
.psum .gen{color:var(--m)}
.psum .tag{display:inline-block;font-size:11px;font-weight:700;letter-spacing:.05em;text-transform:uppercase;border:1px solid var(--line-strong,#cbd5e1);border-radius:3px;padding:1px 5px;margin-right:6px}
.psum a.kset{display:inline-block;font-size:12px;margin-top:5px;color:var(--accent,#0b5f3a);text-decoration:underline}
.psum .kfe{border:1px solid var(--a);border-radius:8px;padding:10px 12px;background:#fff}
.psum .kfe .kl{font-weight:700;font-size:11.5px;letter-spacing:.07em;text-transform:uppercase;color:var(--m);margin:8px 0 5px}
.psum .kfe .kl:first-child{margin-top:0}
.psum .chips{display:flex;flex-direction:row;flex-wrap:wrap;gap:5px}
.psum .chips button{flex:0 0 auto;min-height:36px;padding:0 11px;border-radius:6px}
.psum .chips .step{display:inline-flex;align-items:center;border:1px solid var(--line-strong,#cbd5e1);border-radius:6px;overflow:hidden;min-height:36px;font-weight:600;font-size:13px;color:var(--a);background:#fff}
.psum .chips .step.on{background:var(--a);color:#fff;border-color:var(--a)}
.psum .chips .step button{border:0;border-radius:0;background:transparent;color:inherit;padding:0 11px;min-height:36px}
.psum .chips .step span{padding:0 4px;white-space:nowrap}
.psum .kact{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-top:10px} .psum .kact span{font-size:12px;color:var(--m)}
.psum .kact button[disabled]{opacity:.5;cursor:default}
.psum .kmsg{font-size:13px;color:#9a3412;margin:8px 0 0}
.psum .src{font-size:12px;color:var(--m);margin-top:4px}
.psum .src.set::before{content:"";display:inline-block;width:7px;height:7px;border-radius:50%;background:var(--g);margin-right:6px}
.psum .cap,.psum .wait{font-size:12.5px;color:var(--m);margin:10px 0 0}
a.sumrow{display:flex;align-items:center;gap:12px;background:var(--accent,#0d5b3b);color:#fff;border-radius:8px;padding:11px 14px;min-height:52px;text-decoration:none;margin-bottom:6px}
a.sumrow b{display:block;font-family:var(--font-d,inherit);font-size:18px;letter-spacing:.04em;text-transform:uppercase}
a.sumrow span span{font-size:13px;opacity:.85} a.sumrow i{margin-left:auto;font-style:normal;font-weight:700;white-space:nowrap}
a.sumrow:hover{background:var(--accent-deep,#0a4a30)}
@media (max-width:700px){
  .psum{padding:12px} .psum table.sum thead{display:none}
  .psum table.sum,.psum table.sum tbody,.psum table.sum tr,.psum table.sum td{display:block;width:auto !important}
  .psum table.sum tr{border:1px solid var(--l);border-radius:8px;margin-bottom:8px;padding:4px 0}
  .psum table.sum tr.brk{border:0;margin:12px 0 6px;padding:0} .psum tr.brk td{background:transparent;padding:0}
  .psum table.sum td{border:0;padding:6px 12px}
  .psum td.plan::before{content:"Bowling plan"} .psum td.fld::before{content:"Key field placements"}
  .psum td.plan::before,.psum td.fld::before{display:block;font-weight:700;font-size:12px;letter-spacing:.08em;text-transform:uppercase;color:var(--m);margin-bottom:2px}
}
.psum tr.xih{display:none}
/* Print (Tom, 10-12-2026: the preamble was printing and the XI ran over two pages). plan_summary.js
   puts `ps-print` on <html> before any print (the Print button or Ctrl+P), marks everything outside
   the table's own chain `ps-hide`, and zooms the table so the likely XI fits one A4 landscape page.
   These rules are under the class, not `@media print`, so the script can measure the print layout
   on the screen first. "Also in the squad" starts a new page. */
html.ps-print .ps-hide{display:none !important}
html.ps-print .ps-anc{margin:0 !important;padding:0 !important;max-width:none !important;min-height:0 !important;
  border:0 !important;box-shadow:none !important;background:#fff !important;transform:none !important}
html.ps-print body{background:#fff !important;margin:0 !important;padding:0 !important}
html.ps-print .psum{border:0;border-radius:0;padding:0;font-size:10.5px;box-sizing:border-box}
html.ps-print .psum .shead{flex-wrap:nowrap;align-items:baseline;margin:0 0 4px}
html.ps-print .psum .ctl{display:none} html.ps-print .psum h2{font-size:15px}
html.ps-print .psum .phead{display:block;margin:0;color:#444;font-size:10px;text-align:right}
html.ps-print .psum table.sum th{font-size:9.5px;padding:3px 6px}
html.ps-print .psum table.sum td{padding:3px 6px;line-height:1.25}
html.ps-print .psum table.sum th:first-child{width:17%} html.ps-print .psum table.sum th:last-child{width:31%}
html.ps-print .psum td.who .xi{display:none}
html.ps-print .psum td.who .a,html.ps-print .psum td.who a{gap:6px}
html.ps-print .psum td.who .av{width:26px;height:26px;font-size:9px;-webkit-print-color-adjust:exact;print-color-adjust:exact}
html.ps-print .psum td.who b{font-size:11px} html.ps-print .psum td.who i{font-size:9px}
html.ps-print .psum ul{padding-left:12px} html.ps-print .psum li{margin:0}
html.ps-print .psum.ps-cols td.plan ul{columns:2;column-gap:16px} html.ps-print .psum.ps-cols td.plan li{break-inside:avoid}
html.ps-print .psum .tag{font-size:8.5px;padding:0 3px}
html.ps-print .psum tr.brk td{font-size:9px;padding:3px 6px}
html.ps-print .psum tr.xih{display:table-row}
html.ps-print .psum tr.brk.more{break-before:page}
html.ps-print .psum .kset,html.ps-print .psum .cap,html.ps-print .psum .src{display:none}
@media print{
  @page{size:A4 landscape;margin:8mm}
  body{background:#fff !important;max-width:none !important;padding:0 !important}
  header.top,.crumb,.snav,header.ph,.psum .ctl,.psum .kset,.psum .cap{display:none !important}
  .psum{border:0;padding:0}
  .psum table.sum th,.psum tr.brk td,.psum td.who .xi{-webkit-print-color-adjust:exact;print-color-adjust:exact}
  .psum tr{break-inside:avoid} .psum thead{display:table-header-group}
  /* the pack copy (no Print button, so no ps-print) prints as it did before 10-12-2026 */
  html:not(.ps-print) .psum{font-size:11.5px} html:not(.ps-print) .psum .phead{display:block;margin:0 0 6px;color:#444}
  html:not(.ps-print) .psum h2{font-size:18px}
  html:not(.ps-print) .psum table.sum th,html:not(.ps-print) .psum table.sum td{padding:5px 8px}
  html:not(.ps-print) .psum .src{display:none}
  html:not(.ps-print) .psum td.who .av{width:26px;height:26px;font-size:10px}
}
"""


def initials(name):
    return "".join(w[0] for w in str(name or "").split()[:2]).upper()


def plan_text(row):
    """The plan from the data as one plain line, the type dropped from its front: the table is
    already one type ("Lowest average v left-arm pace: …" reads "Lowest average: …")."""
    t = re.sub(r"<[^>]+>", "", (row or {}).get("plan") or "").strip()
    t = re.sub(r"^Lowest average v [^:]+: ", "Lowest average: ", t)
    t = re.sub(r"^Plan for [^:]+: ", "", t)
    return t[:1].upper() + t[1:] if t else ""


def row(bid, meta, ov_row, tier, est, img="", href=""):
    lhb = str((meta or {}).get("hand") or "").upper().startswith("L")
    role = str((meta or {}).get("role") or "").lower()
    return {"bid": str(bid), "name": (meta or {}).get("name") or str(bid), "ini": initials((meta or {}).get("name")),
            "img": img or "", "href": href or "", "tier": tier or "",
            "sub": " · ".join(["Left-hander" if lhb else "Right-hander"] + ([role] if role else [])),
            "plan": plan_text(ov_row)}       # `est` (the estimated fields) is no longer shown here


def group(key, rows, long_label=""):
    return {"key": key, "label": LABEL.get(key, key), "long": long_label or LABEL.get(key, key).lower(), "rows": rows}


def block(series, groups, players, title="", start="", print_button=False):
    """The table's slot and its data. The page that holds it loads /static/fields.js and this
    module's script after it."""
    ps = {"series": series or "", "players": bool(players), "print": bool(print_button), "title": title,
          "start": start or (groups[0]["key"] if groups else ""), "groups": groups}
    data = json.dumps(ps, separators=(",", ":"), ensure_ascii=False).replace("</", "<\\/")
    return f'<div class="psum" id="psum"></div><script>window.PS={data};</script>'
