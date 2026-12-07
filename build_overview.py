"""build_overview.py — the per-batter MEETING OVERVIEW: one row per opposition batter with the
bowling plan and the field placements that plan implies, for a given bowler type. The bowlers' ask
(Boland) was the pace version; the same table scoped to `left_pace` answers Starc's, and any other
group works the same way.

Rows come from the same functions the reports use — `batting_report.plan_sentence` for the plan and
`field_engine.build_field` for the placements — so the table and the batter's own report never
disagree. Batters with too little against the type are listed with what they have, not a made-up row.

Run:  .\\venv\\Scripts\\python.exe build_overview.py --opp bangladesh --group pace
Out:  reports/overview_{group}_{opp}.html   (publish_site copies it + links it from the series index)
"""
import argparse
import html
import json
import os
import re
import time

from batter_profile import build_batter_profile, BOWLER_GROUPS, MACRO_GROUPS
import batting_report
from batting_report import plan_sentence, plan_facts
import field_engine

_warned_fmts = set()


def _warn_no_fields(fmt):
    if fmt not in _warned_fmts:
        _warned_fmts.add(fmt)
        print(f"  - suggested fields omitted: field_engine has {fmt} stock fields but no {fmt} "
              f"tactics or trigger norms (see ODI_PACKS_PLAN.md Layer 3)")
from site_render import page as _page

HERE = os.path.dirname(os.path.abspath(__file__))
MIN_BALLS = 60          # below this vs the type, we show the count and skip the plan/field
_CSS = """<style>
 .owrap{overflow-x:auto;border:1px solid #e5e7eb;border-radius:10px;background:#fff;margin:10px 0 22px}
 table.ov{border-collapse:collapse;font-size:13px;width:100%;min-width:720px}
 table.ov th{font-weight:600;color:#fff;background:#003087;padding:8px 10px;text-align:left;white-space:nowrap}
 table.ov td{padding:9px 10px;border-bottom:1px solid #f1f3f7;vertical-align:top}
 table.ov tr:last-child td{border-bottom:none}
 table.ov td.bat{font-weight:600;color:#1a1a2e;white-space:nowrap}
 table.ov td.bat span{display:block;font-weight:400;color:#6b7280;font-size:12px}
 .thin{color:#9ca3af;font-style:italic}
 .fld{color:#1a1a2e}
 /* inline label — a fixed label gutter left too little width for the value in a narrow column */
 .fl{padding:1px 0;font-size:13px;line-height:1.45}
 .fl .k{font-size:10.5px;letter-spacing:.06em;text-transform:uppercase;color:#9aa4b2;
   font-weight:650;margin-right:5px}
 .fl .v{font-size:13px}
 .note{color:#9ca3af;font-size:12px;margin-top:16px}
 h2.ov2{font-size:16px;color:#003087;margin:26px 0 2px}
 .sub2{color:#6b7280;font-size:13px;margin:0 0 6px}
 h1 .sub{display:block;font-size:14px;color:#6b7280;font-weight:400;margin-top:4px}
</style>"""


def _field_images(P, group, img_dir, bid, fmt="Test"):
    """Render each suggested field to a PNG file so the pack can open it as an overlay. Files, not
    data-URIs — one <img> per batter per phase would add megabytes of base64 to every bowling pack.
    Labels stay the descriptive ones (Early / Once set / Bouncer plan), matching the reports."""
    # field_engine is TEST-ONLY, and deliberately so. cricket_core.fields already carries ODI
    # stock fields and out-of-circle limits, but the TACTICS in field_engine do not: _STOCK_VARIANTS
    # is a Test-phase library, _rules encodes red-ball logic (R2 square early), and no ODI run of
    # build_field_trigger_norms.py exists. Producing a white-ball field from red-ball rules would
    # be a plausible, unjustified answer -- the exact failure this codebase keeps finding. Omit the
    # section instead, and say so. See ODI_PACKS_PLAN.md Layer 3.
    if str(fmt).lower() != "test":
        _warn_no_fields(fmt)
        return []
    sub = {"is_lhb": P.get("is_lhb"), "batter_id": P.get("batter_id"),
           "raw": P.get("raw"), "caught_positions": P.get("caught_positions")}
    wanted, short_ball = [], None
    for phase, title in (("early", "Early — first 30 balls"), ("set", "Once set")):
        try:
            fs = field_engine.build_field(sub, group, phase)
        except Exception:
            fs = None
        if not fs:
            continue
        short_ball = short_ball or fs.get("short_ball")
        # the spare: the fielder returning least, the first to move if one is wanted elsewhere
        # (Tom, 04-10-2026: of set / move / spare, the spare is the part a coach uses)
        spare = ((fs.get("floating") or [{}])[0]).get("position")
        wanted.append((title, fs["field"], spare))
        if fs.get("alt"):
            alt = fs["alt"]["field"]
            wanted.append((f"{title} — alternative", alt,
                           spare if any(f.get("position") == spare for f in alt) else None))
    if short_ball:
        wanted.append(("Bouncer plan", short_ball["field"], None))   # a set field, no run flow behind it
    os.makedirs(img_dir, exist_ok=True)
    out = []
    for i, (title, field, spare) in enumerate(wanted):
        # The positions themselves, batter-relative (angle from straight, + = off side; radius 0 at
        # the bat, 1 at the rope) — the field planner's convention, so the coach view draws the
        # engine's field and a coach's with one piece of code (04-10-2026). The keeper is the
        # diagram's own cue, as it is in the planner.
        kept = [f for f in field if f.get("position") != "Keeper"]
        fielders = [{"angle": round(float(f["angle"]), 1), "radius": round(float(f["radius"]), 3),
                     "label": f.get("position", ""), "tag": f.get("tag", "")} for f in kept]
        spare_i = next((k for k, f in enumerate(kept) if spare and f.get("position") == spare), None)
        fn = f"{group}_{bid}_{i}.png"       # group-qualified: the pack flattens all groups into one dir
        try:
            png = field_engine.field_diagram(field, P.get("is_lhb"), title="").to_image(
                format="png", width=340, height=340, scale=2)
            open(os.path.join(img_dir, fn), "wb").write(png)
        except Exception as e:
            print(f"     ! field image {title}: {type(e).__name__}: {str(e)[:40]}")
            fn = None
        out.append({"label": title, "file": fn, "fielders": fielders, "spare": spare_i,
                    "spare_name": field_engine.pretty_position(spare) if spare_i is not None else ""})
    return out


def _field_parts(P, group, fmt="Test"):
    """The field as three separate answers, because running them together behind dots hid what each
    one was: SET the orthodox field for this type, MOVE the one change the evidence supports, SPARE
    the fielder returning least. The reasoning behind each stays in the batter's own report."""
    # field_engine is TEST-ONLY, and deliberately so. cricket_core.fields already carries ODI
    # stock fields and out-of-circle limits, but the TACTICS in field_engine do not: _STOCK_VARIANTS
    # is a Test-phase library, _rules encodes red-ball logic (R2 square early), and no ODI run of
    # build_field_trigger_norms.py exists. Producing a white-ball field from red-ball rules would
    # be a plausible, unjustified answer -- the exact failure this codebase keeps finding. Omit the
    # section instead, and say so. See ODI_PACKS_PLAN.md Layer 3.
    if str(fmt).lower() != "test":
        _warn_no_fields(fmt)
        return None
    sub = {"is_lhb": P.get("is_lhb"), "batter_id": P.get("batter_id"),
           "raw": P.get("raw"), "caught_positions": P.get("caught_positions")}
    try:
        f = field_engine.build_field(sub, group, "set")
    except Exception:
        f = None
    if not f:
        return None
    base = ""
    if f.get("base_note"):
        # the note carries its reasoning after an em dash — keep the variant name only
        base = str(f["base_note"]).split("—")[0].strip().rstrip(".")
    moves = [field_engine.pretty_position(x["position"])
             for x in (f.get("field") or []) if x.get("tag") == "change"]
    fl = (f.get("floating") or [None])[0]
    spare = field_engine.pretty_position(fl["position"]) if fl and fl.get("position") else ""
    if not (base or moves or spare):
        return None
    return {"set": base or "standard field",
            "move": ", ".join(moves) if moves else "",
            "spare": spare}


_MIN_OUTS_FOR_BPD = 4      # below this, a balls-per-dismissal figure is noise — show the count instead
_MIN_SHORT_BALLS = 40


from batter_profile import _PACE_SUBS, _SPIN_SUBS       # the canonical sub-type lists


def _short_read(P):
    """False-shot rate against the short ball, or None if the sample is too small to quote.

    The short ball is pace pitched 10 m or further from the batter's stumps (Tom, 07-12-2026), the
    redesign's Short and Bouncer bands together. It used to be the `Short` length band alone, which
    is 12 m and further: 61 of Latham's 6,392 tracked pace balls against 422 from 10 m, and 13 of the
    16 New Zealand batters had no figure. Counted over tracked balls that carry a shot quality, as
    the card's false-shot figure is."""
    from batter_profile import short_ball_rows
    rows = [r for r in short_ball_rows(P.get("raw")) if r.get("has_shot_q")]
    if len(rows) < _MIN_SHORT_BALLS:
        return None
    return f"{100 * sum(1 for r in rows if r.get('is_false_shot')) / len(rows):.0f}% false ({len(rows)} balls)"


def _threat(P):
    """How they score and get out against this type. Rate metrics (false shot, scoring area) settle
    at these sample sizes; dismissal-based ones don't, so BPD is withheld under a few dismissals and
    the raw count shown instead."""
    raw = P.get("raw") or []
    sq = [r for r in raw if r.get("has_shot_q")]
    false_pct = 100 * sum(1 for r in sq if r.get("is_false_shot")) / len(sq) if sq else None
    n_out = int(P.get("n_out") or 0)
    dirp = P.get("dir_pct") or {}
    area = max(dirp.items(), key=lambda kv: kv[1]) if dirp else None
    short = next((d for d in (P.get("dims", {}).get("length") or [])
                  if str(d.get("bucket", "")).lower() == "short"), None)
    dis = P.get("dismissals") or {}
    top = max(dis.items(), key=lambda kv: kv[1]) if dis else None
    return {
        "balls": int(P.get("n_balls") or 0), "n_out": n_out,
        "bpd": (P["n_balls"] / n_out) if n_out >= _MIN_OUTS_FOR_BPD and P.get("n_balls") else None,
        "false_pct": false_pct,
        "area": (f"{area[0]} ({area[1]:.0f}% of runs)") if area else None,
        # false-shot rate only — a short-ball sample of 40-90 balls carries 0-2 dismissals, so any
        # BPD off it would be noise dressed as a number
        "short": _short_read(P),
        "top_out": (f"{top[0]} ({100 * top[1] / sum(dis.values()):.0f}%)") if top and sum(dis.values()) else None,
    }


def _c21_domestic_note(bid, fmt, group, balls):
    """"N of the M balls here are first-class cricket (Plunket Shield, ...), from Cricket-21." — said
    on a senior-level row whose figures include Cricket-21 domestic or A-team balls against this
    bowler group (New Zealand home Tests, 25-11-2026: Ravindra's left-arm pace plan is 160 balls,
    66 of them Tests). "" when none of the balls are domestic."""
    import c21_source as C
    types = (MACRO_GROUPS.get(group) or BOWLER_GROUPS.get(group) or (set(),))[0]
    dom = [r for r in C.domestic_rows(C.load_batter_deliveries(bid, fmt))
           if r.get("bowler_type_simple") in types
           and str(r.get("legal_ball")).strip().lower() in ("1", "true", "1.0")]
    if not dom:
        return ""
    return f"{len(dom)} of the {balls} balls here are {C.record_phrase(dom)}, from Cricket-21."


def build(opp, group, only=None, fmt="Test", level="international", source="warehouse",
          before=None, fallback_floor=None, odi_plan_for=None):
    """`only` = batter ids to (re)build, merging into the existing overview and leaving every other
    row as it was. Adding one player to a squad shouldn't re-profile the whole opposition.
    `before` (ISO date) profiles every batter as they stood before that day — see
    `build_batter_profile`; for a mid-series fix that must not pull in the games just played."""
    about = json.load(open(os.path.join(HERE, "data", f"opponent_about_{opp}.json"), encoding="utf-8"))
    batters = about.get("batters", {})
    label = (MACRO_GROUPS.get(group) or BOWLER_GROUPS.get(group) or (None, group))[1]
    rows = []
    kept = []
    if only:
        prev = os.path.join(HERE, "data", f"overview_{group}_{opp}.json")
        kept = [r for r in json.load(open(prev, encoding="utf-8")).get("rows", [])
                if r.get("bid") not in only]
        batters = {b: m for b, m in batters.items() if b in only}
        print(f"merge mode: rebuilding {', '.join(m.get('name', b) for b, m in batters.items())} "
              f"— keeping {len(kept)} existing row(s)")
    import domestic_topup as DT
    for bid, meta in sorted(batters.items(), key=lambda kv: -(kv[1].get("order") or 0)):
        name = (meta.get("name") or bid).strip()
        # a batter with no ODI record reads their domestic one-day cricket, and the row says so
        # (Tom, 13-11-2026); a short ODI record keeps the ODI-only row it had
        dom = DT.no_record(opp, bid, "bat") if fmt == "ODI" and level == "international" else None
        lvl = DT.LEVEL if dom else level
        # Retry: the warehouse connection drops intermittently, and a failed build must NOT be
        # written as a zero — "no record vs X" is a claim about the player, not about our pipeline.
        P, err = None, None
        for attempt in range(3):
            try:
                P = build_batter_profile(bid, group=group, fmt=fmt, level=lvl,
                                         source=source, before=before)
                break
            except Exception as e:
                err = f"{type(e).__name__}: {str(e)[:60]}"
                if attempt < 2:
                    time.sleep(8)
        if P is None:
            print(f"  ! {name}: FAILED after 3 tries — {err}")
            rows.append({"bid": bid, "name": name, "sub": meta.get("hand", ""), "balls": 0,
                         "plan": None, "field": None, "threat": None, "error": True})
            continue
        balls = int(P.get("n_balls") or 0)
        thin = balls < MIN_BALLS
        # A spin sub-type carries almost no straight balls of its own (the arm ball / flipper /
        # undercutter is ~2% of spin, and splits away to nothing per type), so the movement clause
        # has nothing to compare against and never fires. Pool the straight reference from the whole
        # spin record; the turn DIRECTION still comes from this bowler's actual type.
        baseline = None
        if group in _SPIN_SUBS and not thin:
            try:
                baseline = build_batter_profile(bid, group="spin", fmt=fmt, level=lvl,
                                                source=source, before=before).get("dims")
            except Exception as e:
                print(f"     ! spin baseline for {name}: {type(e).__name__}")
        # A row with no plan at the usual 40-ball floor is tried again at the lower one, so a plan
        # that already exists is never replaced by one resting on a thinner group (Tom, 30-11-2026)
        # The plan and its facts are read WHILE the floor is lowered: the length and line groups
        # picked from a thin group are dropped again by the usual 40 (the first run of this on the
        # box wrote no plan for Ravindra or Santner for exactly that reason).
        floored, fl_plan, fl_facts = False, None, []
        if fallback_floor and not thin and not plan_sentence(P, baseline=baseline):
            import batter_profile
            try:
                batting_report.BUCKET_FLOOR = batter_profile.LENLINE_MIN = fallback_floor
                P2 = build_batter_profile(bid, group=group, fmt=fmt, level=lvl,
                                          source=source, before=before)
                fl_plan = plan_sentence(P2, baseline=baseline)
                if fl_plan:
                    fl_facts = plan_facts(P2, baseline=baseline)
                    P, floored = P2, True
            except Exception as e:
                print(f"     ! lower-floor retry for {name}: {type(e).__name__}")
            finally:
                batting_report.BUCKET_FLOOR = batter_profile.LENLINE_MIN = 40
        rows.append({"bid": bid, "name": name,
                     "sub": " · ".join(x for x in (meta.get("hand"), meta.get("role")) if x),
                     "balls": balls,
                     "plan": None if thin else (fl_plan if floored else plan_sentence(P, baseline=baseline)),
                     # the same line as labelled facts, for pages that set them out as rows
                     "facts": [] if thin else (fl_facts if floored else plan_facts(P, baseline=baseline)),
                     "field": None if thin else _field_parts(P, group, fmt),
                     "fields": [] if thin else _field_images(
                         P, group, os.path.join(HERE, "reports", "fields", opp, group), bid, fmt),
                     "threat": _threat(P) if balls else None})
        if dom:
            rows[-1]["note"] = DT.label(dom)
        elif P.get("fc"):
            # a section under 300 Test balls reads first-class cricket beside them (fc_topup, Tom
            # 01-12-2026), and the row says what it is built on before anything else
            import fc_topup
            rows[-1]["note"] = fc_topup.label(P["fc"], f"against {label[:1].lower() + label[1:]}")
            rows[-1]["fc"] = P["fc"]
        elif source != "warehouse" and level == "international" and balls:
            note = _c21_domestic_note(bid, fmt, group, balls)
            if note:
                rows[-1]["note"] = note
        # a plan that only exists because the bucket floor was lowered says what it rests on
        # (Tom, 30-11-2026: 30 balls for the New Zealand left-arm pace rows)
        if floored and rows[-1]["plan"]:
            dims = P["dims"]
            sizes = []
            for k in ("length", "line"):         # the group each half of the plan picked
                cand = [d for d in dims.get(k, []) if d.get("avg") is not None]
                if cand:
                    w = min(cand, key=lambda d: d["avg"])
                    if w["balls"] < 40:
                        sizes.append(w["balls"])
            small = f"{min(sizes)} balls" if sizes else "fewer than 40 balls"
            note_thin = (f"Thin sample: this plan rests on a length or line group of {small}, "
                         f"where a plan usually needs 40 or more.")
            rows[-1]["note"] = (rows[-1]["note"] + " " + note_thin) if rows[-1].get("note") else note_thin
        # A named batter with no Test plan gets one from their ODI record, labelled as ODI in the plan
        # text itself so no page can show it as a Test plan (Tom, atq 30-11-2026: Glenn Phillips, whose
        # 49 measured Test balls v left-arm pace split four ways, and whose 45 Plunket Shield balls have
        # no measured length). The Test row is otherwise unchanged. Never for a batter with a plan.
        if bid in (odi_plan_for or ()) and fmt == "Test" and not rows[-1]["plan"] and not thin:
            try:
                import batter_profile
                PO = build_batter_profile(bid, group=group, fmt="ODI", level="international",
                                          source="warehouse", before=before)
                odi_plan = plan_sentence(PO)
                if odi_plan:
                    nb, nd = int(PO.get("n_balls") or 0), int(PO.get("n_out") or 0)
                    try:                      # how many of the Test balls have a measured length
                        batting_report.BUCKET_FLOOR = batter_profile.LENLINE_MIN = 1
                        measured = sum(d["balls"] for d in build_batter_profile(
                            bid, group=group, fmt=fmt, level=lvl, source=source,
                            before=before)["dims"].get("length", []))
                    finally:
                        batting_report.BUCKET_FLOOR = batter_profile.LENLINE_MIN = 40
                    lead = f"ODI record, not Test ({nb} balls, {nd} dismissals). "
                    bare = re.sub(r"^Lowest average v [^:]+: ", "Lowest average: ", odi_plan)
                    rows[-1]["plan"] = lead + bare
                    rows[-1]["facts"] = [{"label": "ODI record, not Test", "text": f"{nb} balls, {nd} dismissals"}] \
                        + plan_facts(PO)
                    why = (f"No Test plan: {measured} of these {balls} balls have a measured length, "
                           f"too few to split by length. The plan is from the ODI record.")
                    rows[-1]["note"] = (rows[-1]["note"] + " " + why) if rows[-1].get("note") else why
            except Exception as e:
                print(f"     ! ODI plan for {name}: {type(e).__name__}")
        # Short balls from ONE pace sub-type are too few to rate, so fall back to the batter's
        # whole pace record for that column and say so — an unanswered bouncer question is worse
        # than a wider-but-labelled one.
        t = rows[-1]["threat"]
        if t and not t["short"] and group in _PACE_SUBS:
            try:
                s = _short_read(build_batter_profile(bid, group="pace", fmt=fmt, level=lvl,
                                                     source=source, before=before))
                if s:
                    t["short"] = f"{s} — vs all pace"
            except Exception:
                pass
        print(f"  {name:22} balls={balls:5} plan={'y' if rows[-1]['plan'] else '-'} "
              f"field={'y' if rows[-1]['field'] else '-'}")

    # Don't let a bad run replace a good file. A warehouse drop mid-build fails every remaining
    # profile, and writing that over a previously-good dataset turns a transient outage into
    # persistent wrong data — which is how a good left_orthodox set was lost on 2026-08-04.
    n_err = sum(1 for r in rows if r.get("error"))
    if n_err and (only or n_err >= max(2, len(rows) // 3)):
        # in merge mode ANY failure aborts — one player is the whole run, so a failure is total
        raise SystemExit(
            f"ABORTING: {n_err}/{len(rows)} profile builds failed — almost certainly the warehouse "
            f"dropped, not a real absence of data. overview_{group}_{opp}.json left as it was; "
            f"re-run when the connection is back.")
    if only:
        # Merge BEFORE rendering. Until 30-09-2026 the page was built from the rebuilt rows alone and
        # the merge happened after, so every --only run wrote a page listing only the batters it had
        # just rebuilt while the JSON was complete: the South Africa Test coach view showed Ackerman
        # alone in all six plan tables after his merge. Sorted like a full build (career balls).
        order = {b: (m.get("order") or 0) for b, m in about.get("batters", {}).items()}
        rows = sorted(kept + rows, key=lambda r: -order.get(r.get("bid"), 0))

    # structured rows so the packs can render the same content inline (with headshots) rather than
    # linking out to this page
    json.dump({"opp": opp, "group": group, "label": label, "min_balls": MIN_BALLS, "rows": rows},
              open(os.path.join(HERE, "data", f"overview_{group}_{opp}.json"), "w", encoding="utf-8"),
              indent=1, ensure_ascii=False)
    write_page(opp, group, label, rows)


def write_page(opp, group, label, rows):
    """Render the meeting-overview page from its rows (all of them — see the merge note in build)."""
    body = [f'<h1>{html.escape(label.capitalize())} meeting overview'
            f'<span class="sub">One row per batter — the plan against {html.escape(label)}, and the '
            f'field placements it implies. Same numbers as each batter\'s own report.</span></h1>',
            '<div class=owrap><table class=ov>',
            f'<tr><th>Batter</th><th>Lowest average v {html.escape(label)}</th>'
            f'<th>Spare fielder</th></tr>']
    spin = group == "spin" or group in _SPIN_SUBS      # the short ball is a pace question
    for r in rows:
        if r["balls"] < MIN_BALLS:
            if r.get("error"):
                cell = ('<td colspan=2 class=thin>Profile could not be built — this is a pipeline '
                        'failure, not a gap in their record.</td>')
            elif r["balls"]:
                cell = (f'<td colspan=2 class=thin>Only {r["balls"]} balls faced vs '
                        f'{html.escape(label)} — too little to set a plan from.</td>')
            else:
                cell = f'<td colspan=2 class=thin>No record vs {html.escape(label)}.</td>'
        else:
            # the header names the type — don't repeat it per row (older files say "Plan for X: ")
            pl = r["plan"]
            for pre in (f"Lowest average v {label}: ", f"Plan for {label}: "):
                if pl and pl.startswith(pre):
                    pl = pl[len(pre):]
                    pl = pl[:1].upper() + pl[1:]
            # Only the spare (Tom, 04-10-2026): set and move were the engine describing its own
            # field; the spare is the decision a captain makes with it.
            fp = r.get("field")
            if fp and fp.get("spare"):
                fcell = f'<div class=fl><span class=v>{html.escape(fp["spare"])}</span></div>'
            elif fp:
                fcell = '<span class=thin>None stands out.</span>'
            else:
                fcell = '<span class=thin>Too few balls to set a field.</span>'
            cell = (f'<td>{pl or "<span class=thin>No clear length/line target.</span>"}</td>'
                    f'<td class=fld>{fcell}</td>')
        body.append(f'<tr><td class=bat>{html.escape(r["name"])}'
                    f'<span>{html.escape(r["sub"] or "")}</span></td>{cell}</tr>')
    body.append('</table></div>')

    # second table — how they score and get out against this type
    body.append(f'<h2 class=ov2>How they score and get out vs {html.escape(label)}</h2>'
                f'<p class=sub2>False-shot rate and scoring area settle at these sample sizes. '
                f'Balls per dismissal needs {_MIN_OUTS_FOR_BPD}+ dismissals to mean anything, so below '
                f'that the raw count is shown instead.</p>'
                '<div class=owrap><table class=ov>'
                '<tr><th>Batter</th><th>Balls</th><th>BPD</th><th>False shot</th>'
                '<th>Scores mostly</th>' + ('' if spin else '<th>Vs the short ball</th>')
                + '<th>Most often out</th></tr>')
    for r in rows:
        t = r["threat"]
        if not t:
            body.append(f'<tr><td class=bat>{html.escape(r["name"])}</td>'
                        f'<td colspan={5 if spin else 6} class=thin>No record vs {html.escape(label)}.</td></tr>')
            continue
        # every row is rated however few its balls, which the Balls column states (Tom, 10-11-2026)
        bpd = f'{t["bpd"]:.0f}' if t["bpd"] else f'<span class=thin>{t["n_out"]} out</span>'
        body.append(
            f'<tr><td class=bat>{html.escape(r["name"])}</td>'
            f'<td>{t["balls"]}</td><td>{bpd}</td>'
            f'<td>{f"{t['false_pct']:.1f}%" if t["false_pct"] is not None else "<span class=thin>—</span>"}</td>'
            f'<td>{html.escape(t["area"]) if t["area"] else "<span class=thin>—</span>"}</td>'
            + ('' if spin else f'<td>{html.escape(t["short"]) if t["short"] else "<span class=thin>too few</span>"}</td>')
            +             f'<td>{html.escape(t["top_out"]) if t["top_out"] else "<span class=thin>—</span>"}</td></tr>')
    body.append('</table></div>')

    body.append('<p class=note><b>Spare fielder</b> — the fielder returning least in the suggested '
                'field, so the first to relocate if you need someone elsewhere.</p>')
    body.append(f'<p class=note>Plan and field come from the same functions as the individual reports. '
                f'A batter needs {MIN_BALLS}+ balls vs {html.escape(label)} to carry a plan. '
                f'Field placements are the evidenced moves off the stock field — the reasoning behind '
                f'each one is in that batter\'s report.</p>')

    # Sanity check: a pace/spin sub-type can never exceed its macro group, and a batter with balls
    # against the macro but zero against BOTH sub-types means a build failed rather than a real gap.
    # Compare against the macro dataset if it's already been built.
    macro = "spin" if group in _SPIN_SUBS else ("pace" if group in _PACE_SUBS else None)
    if macro:
        mp = os.path.join(HERE, "data", f"overview_{macro}_{opp}.json")
        if os.path.exists(mp):
            mrows = {r["bid"]: r.get("balls") or 0 for r in json.load(open(mp, encoding="utf-8"))["rows"]}
            for r in rows:
                mb = mrows.get(r["bid"], 0)
                # only when the macro sample is real: a batter with 3 balls vs spin can legitimately
                # have 0 vs one sub-type, and a warning that cries wolf is one you stop reading
                if (r.get("balls") or 0) == 0 and mb >= 20:
                    print(f"  !! {r['name']}: 0 balls vs {group} but {mb} vs {macro} — "
                          f"suspect a failed build, NOT a real absence")

    out = os.path.join(HERE, "reports", f"overview_{group}_{opp}.html")
    open(out, "w", encoding="utf-8").write(
        _page(f"{label.capitalize()} meeting overview", _CSS + "".join(body),
              up=("index.html", "Series")))
    print(f"wrote {out} · {len(rows)} batters, {sum(1 for r in rows if r['plan'])} with a plan")


def render_only(opp, group):
    """Re-render the page from the existing JSON — no warehouse, no profiling."""
    d = json.load(open(os.path.join(HERE, "data", f"overview_{group}_{opp}.json"), encoding="utf-8"))
    about = json.load(open(os.path.join(HERE, "data", f"opponent_about_{opp}.json"), encoding="utf-8"))
    order = {b: (m.get("order") or 0) for b, m in about.get("batters", {}).items()}
    write_page(opp, group, d["label"], sorted(d["rows"], key=lambda r: -order.get(r.get("bid"), 0)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--opp", default="bangladesh")
    ap.add_argument("--group", default="pace", help="pace · spin · left_pace · right_pace · off_spin …")
    ap.add_argument("--only", default="", help="comma-separated batter ids — rebuild just these "
                                               "and merge, keeping every other row")
    ap.add_argument("--fmt", default="Test", choices=("Test", "ODI", "T20I"),
                    help="which format's internationals to profile (default: Test)")
    ap.add_argument("--level", default="international", choices=("international", "a-team"),
                    help="which standard of cricket. 'a-team' scopes to International 1st "
                         "Class / Tour Matches / List A ODI (default: international)")
    ap.add_argument("--source", default="warehouse",
                    choices=("warehouse", "c21", "both"),
                    help="where the ball record comes from. 'both' adds Cricket-21 "
                         "Indian domestic cricket, which the warehouse does not hold at "
                         "all — see c21_source and cricket21/docs/INDIA_DOMESTIC.md")
    ap.add_argument("--before", default=None, metavar="YYYY-MM-DD",
                    help="profile every batter as they stood before this date — for a mid-series "
                         "fix that must not pull in the games just played")
    ap.add_argument("--bucket-floor", type=int, default=None, metavar="N",
                    help="a row with no plan at the usual 40 balls per length or line group is tried "
                         "again at N. A plan that rests on a group under 40 says so in its note. "
                         "Rows that already have a plan are not touched")
    ap.add_argument("--odi-plan-for", default="", metavar="IDS",
                    help="comma-separated batter ids with no Test plan who get one from their ODI "
                         "record, labelled ODI in the plan text. Test only. A batter who has a plan "
                         "is not touched")
    ap.add_argument("--html-only", action="store_true",
                    help="re-render the page from the existing JSON (no warehouse)")
    a = ap.parse_args()
    if a.html_only:
        render_only(a.opp, a.group)
        return
    build(a.opp, a.group, only=[x.strip() for x in a.only.split(",") if x.strip()] or None,
          fmt=a.fmt, level=a.level, source=a.source, before=a.before,
          fallback_floor=a.bucket_floor,
          odi_plan_for=[x.strip() for x in a.odi_plan_for.split(",") if x.strip()] or None)


if __name__ == "__main__":
    main()
