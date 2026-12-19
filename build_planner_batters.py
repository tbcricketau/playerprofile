"""build_planner_batters.py — the field planner's batter side for a series with no decks.

The planner (playerpacks `/fields/<series>/`) starts each batter from presentationbuilder's
individual-opposition decks (`scripts/export_field_planner.py`). A white-ball series has no decks,
so the Bowling plans cards had nowhere to set a field (Tom, 29-10-2026). This writes the same
`fieldplanner/<planner series>/manifest.json` from our own data instead: a pack per bowler type the
coach view shows, a card per opposition batter (headshot, sample line, the runs-by-area wheel and the
spider), and the GPS-measured fields for that type and the batter's hand, one per phase, and for a
T20 its most-set alternative (whiteball_fields.phase_fields). The first is Option 1 and the rest follow as
seeded slots, so each is a starting point a coach can edit or delete (Tom, 30-10-2026). The slots are
the cards' own (build_coach_site, build_hub_packs), so a field saved here replaces the one on the card.

    venv/bin/python build_planner_batters.py --slug england-odi-home-2026 --out ~/fp_eng
    venv/bin/python build_planner_batters.py --slug england-odi-home-2026 --out ~/fp_eng --only 4352936

Run it on the build machine (it reads deliveries), with `build_bowler_plans.py --planner-out` into
the same --out for the planner's bowler side, then upload <out> with playerpacks/upload_packs.py.
"""
import argparse
import datetime
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

# the coach view's packs, in its order
GROUP_WORDS = {"right_pace": "right-arm pace", "left_pace": "left-arm pace", "off_spin": "off spin",
               "left_orthodox": "left-arm orthodox", "leg_spin": "leg spin", "left_unorthodox": "left-arm wrist spin"}
FMT_WORD = {"ODI": "ODIs", "T20": "T20s"}
# No floor on the wheels (Tom, 10-11-2026: "even if the sample is small, draw them anyway"): a batter
# with one ball against the type gets both, and the sample line says how many balls they are drawn from.


def build(slug, out_root, only=None):
    """`only`: just these batter ids, merged into the manifest already in out_root. Each one's entry
    is replaced where it is, a new one goes in by the about file's order, and every other batter's
    entry is left exactly as it was."""
    from batter_profile import build_batter_profile, process_batting_rows
    from batting_loaders import load_batter_deliveries
    from build_bowler_plans import _webp, _zones_png, WHEEL_PX
    from build_coach_site import _PACKS, _about, _fmt_level, _opp_key, _overview, _series
    from photos import get_photo_bytes
    from report import _start_kaleido
    from whiteball_fields import middle_field, phase_fields
    from cricket_core import cricviz
    import domestic_topup as DT

    entry = _series(slug)
    series = entry.get("planner_series")
    if not series:
        raise SystemExit(f"{slug} has no planner_series in series.json")
    fmt, level = _fmt_level(entry)
    FMT = {"odi": "ODI", "t20": "T20", "t20i": "T20"}.get(fmt.lower())
    if not FMT:
        raise SystemExit(f"{slug} is {fmt}: a Test series takes its planner from the decks")
    load_fmt = "T20" if FMT == "T20" else "ODI"       # a T20I series reads the pooled leagues, as the packs do
    import whiteball_fields
    whiteball_fields.for_series(_opp_key(slug))
    _start_kaleido()
    base = os.path.join(os.path.expanduser(out_root), "fieldplanner", series)
    img = os.path.join(base, "img")
    os.makedirs(img, exist_ok=True)

    _bowlers, batters = _about(slug)
    groups = [g for key in ("pace", "spin") for g in _PACKS[key][2] if _overview(slug, g)]
    order = sorted(batters.items(), key=lambda kv: (-int(kv[1].get("order") or 0), kv[1].get("name") or ""))
    hand_of = {}
    for g in groups:
        for r in _overview(slug, g)["rows"]:
            hand_of.setdefault(str(r["bid"]), (r.get("sub") or "").split(" · ")[0])
    packs = {g: [] for g in groups}
    for pid, meta in order:
        pid, name = str(pid), meta.get("name") or str(pid)
        if only and pid not in only:
            continue
        # no ODI record: their domestic one-day cricket, said so in the sample line (Tom, 13-11-2026)
        dom = DT.no_record(_opp_key(slug), pid, "bat") if FMT == "ODI" and level == "international" else None
        lvl = DT.LEVEL if dom else level
        hand = hand_of.get(pid) or meta.get("hand") or "RHB"
        lhb = hand.upper() == "LHB"
        head = ""
        try:
            data = get_photo_bytes(pid, fmt=load_fmt.lower(), name=name)
            if data:
                open(os.path.join(img, f"head_{pid}.webp"), "wb").write(_webp(data, 192))
                head = f"img/head_{pid}.webp"
        except Exception as e:
            print(f"  ! headshot {name}: {type(e).__name__}")
        raw = process_batting_rows(load_batter_deliveries(pid, fmt=load_fmt, level=lvl))
        seen = {}
        for g in groups:
            P = build_batter_profile(pid, raw=raw, group=g, fmt=load_fmt, level=lvl)
            rows = [r for r in (P.get("raw") or []) if r.get("is_legal")]
            runs = int(sum(r.get("bat_score_n") or 0 for r in rows))
            seen[g] = len(rows)
            fword = DT.short_words(dom) if dom else FMT_WORD[FMT]      # "Domestic and Lions one-day"
            words = f"{fword} v {GROUP_WORDS[g]}, career"
            wheels, note = {}, ""
            if rows:
                try:
                    name_a = f"{g}_{pid}_zones.webp"      # a new name for the green wheel: browsers keep images a day
                    open(os.path.join(img, name_a), "wb").write(_webp(_zones_png(rows, lhb), WHEEL_PX))
                    wheels["report"] = f"img/{name_a}"
                    tmp = os.path.join(img, f"_{g}_{pid}_spider.png")
                    cricviz.render("wagon_wheel", rows, tmp, lhb=lhb, scale=2)
                    name_s = f"{g}_{pid}_spider.webp"
                    open(os.path.join(img, name_s), "wb").write(_webp(open(tmp, "rb").read(), WHEEL_PX))
                    os.remove(tmp)                      # our own intermediate, written a line above
                    wheels["spider"] = f"img/{name_s}"
                except Exception as e:
                    print(f"  ! wheels {name} {g}: {type(e).__name__}: {str(e)[:60]}")
            else:
                note = f"No {DT.short_words(dom, cap=False) if dom else FMT} balls v {GROUP_WORDS[g]}"
            packs[g].append({"player_id": pid, "name": name, "hand": hand.upper(), "notes": [],
                             "sample": (f"{words} · {runs:,} run{'' if runs == 1 else 's'} off "
                                        f"{len(rows):,} ball{'' if len(rows) == 1 else 's'}") if rows else "",
                             "wheels": wheels, "wheel_note": note, "headshot": head,
                             **planner_seeds(phase_fields(FMT, g, hand.upper()))})
        print(f"  {name:22} {hand:4} " + " · ".join(f"{g} {n}" for g, n in seen.items()), flush=True)
    path = os.path.join(base, "manifest.json")
    if only and os.path.exists(path):
        man = json.load(open(path, encoding="utf-8"))
        rank = {str(p): -int(m.get("order") or 0) for p, m in batters.items()}
        for p in man["packs"]:
            fresh = {b["player_id"]: b for b in packs.get(p["key"], [])}
            kept = [fresh.pop(b["player_id"], b) for b in p["batters"]]
            for b in packs.get(p["key"], []):          # a batter new to the file: by the about file's order
                if b["player_id"] in fresh:
                    r = rank.get(b["player_id"], 0)
                    at = next((i for i, q in enumerate(kept) if rank.get(q["player_id"], 0) > r), len(kept))
                    kept.insert(at, b)
            p["batters"] = kept
        man["exported_utc"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        json.dump(man, open(path, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
        print(f"planner batter side: {', '.join(sorted(only))} merged into {path}")
        return man
    man = {"series": series, "format": FMT, "opposition": entry.get("opposition") or entry.get("target_country") or "",
           "coach_slug": slug, "coach_series_name": entry.get("name") or slug,
           "title": entry.get("name") or slug, "venue": "",
           "exported_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "source": "playerprofile build_planner_batters.py (no decks): the starting fields are the "
                     "GPS-measured fields for the type and hand, one per phase (and its most-set alternative "
                     "where whiteball_fields offers one)",
           "geometry": {"note": "angle: degrees from straight, + = batter's off side, +/-180 behind the "
                                "keeper. Radius: 0 at the bat, 1 at the rope in that direction. Batter-relative."},
           "packs": [{"key": g, "label": GROUP_WORDS[g][:1].upper() + GROUP_WORDS[g][1:], "bowler_type": GROUP_WORDS[g],
                      "deck": "", "stock_field": {"fielders": middle_field(FMT, g, "RHB")},
                      "batters": packs[g]} for g in groups]}
    json.dump(man, open(os.path.join(base, "manifest.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print(f"planner batter side: {len(groups)} packs, {len(order)} batters -> {base}")
    return man


def fill(slug, out_root, drop=None, start=False):
    """A Test series' planner comes from the decks, and a deck carries a page only for the batters
    it was built for: New Zealand's five packs held 12 batters each, so Matthew Fisher, William
    O'Rourke and Michael Rae had no card against any type, and nowhere for a coach to write a note
    or set a field (Tom, 01-12-2026: every opposition player needs a section for every bowler type
    we have). This adds a card for every pinned batter a pack lacks, from our own data: headshot,
    the sample line, both wheels, and the row's estimated field as the starting field where the
    overview has one (the pack's stock field otherwise, as the planner already does for a batter
    with no deck page).

    Nothing the decks exported is rewritten. A card already in a pack is left exactly as it is,
    whatever its figures say. `drop` takes players out of every pack, by id, and says who: for a
    provisional squad cut to the named one, after `playerpacks/fieldbackup.py who` has shown
    nothing is saved against them. Run it after every deck export, on the build machine.

    `start`: a Test series with no decks at all (India 2027, 19-12-2026) begins from an empty pack
    per bowler type we have, each with the decks' stock field (`planner_stock_fields.json`), and
    every batter is then added as above. Refused when a manifest is already there, so it never
    replaces an export."""
    from batter_profile import build_batter_profile, process_batting_rows
    from batting_loaders import load_batter_deliveries
    from build_bowler_plans import _webp, _zones_png, WHEEL_PX
    from build_coach_site import _about, _fmt_level, _opp_key, _overview, _series
    from photos import get_photo_bytes
    from report import _start_kaleido
    from cricket_core import cricviz
    import fc_topup

    entry = _series(slug)
    series = entry.get("planner_series")
    fmt, level = _fmt_level(entry)
    if fmt.lower() != "test":
        raise SystemExit(f"{slug} is {fmt}: its planner is built whole by this script, with no --fill")
    base = os.path.join(os.path.expanduser(out_root), "fieldplanner", series)
    path = os.path.join(base, "manifest.json")
    if start:
        if os.path.exists(path):
            raise SystemExit(f"{path} is already there: --start begins a planner with no decks and never "
                             f"replaces one. Run --fill without --start to add to it.")
        man = _start_manifest(slug, entry, series)
        os.makedirs(base, exist_ok=True)
    elif not os.path.exists(path):
        raise SystemExit(f"no {path}: export the planner from the decks first (presentationbuilder "
                         f"scripts/export_field_planner.py), or --start for a series with no decks")
    else:
        man = json.load(open(path, encoding="utf-8"))
    img = os.path.join(base, "img")
    os.makedirs(img, exist_ok=True)
    _bowlers, batters = _about(slug)
    order = sorted(batters.items(), key=lambda kv: (-int(kv[1].get("order") or 0), kv[1].get("name") or ""))
    rank = {str(p): i for i, (p, _m) in enumerate(order)}
    drop = {str(d) for d in (drop or ())}
    for p in man["packs"]:
        gone = [b["name"] for b in p["batters"] if str(b["player_id"]) in drop]
        if gone:
            p["batters"] = [b for b in p["batters"] if str(b["player_id"]) not in drop]
            print(f"  {p['key']}: taken out {', '.join(gone)}")
    _start_kaleido()
    added = 0
    for pid, meta in order:
        pid, name = str(pid), meta.get("name") or str(pid)
        if pid in drop:
            continue
        need = [p for p in man["packs"] if pid not in {str(b["player_id"]) for b in p["batters"]}]
        if not need:
            continue
        raw = process_batting_rows(load_batter_deliveries(pid, fmt="Test", level=level))
        head = ""
        try:
            data = get_photo_bytes(pid, fmt="test", name=name)
            if data:
                open(os.path.join(img, f"head_{pid}.webp"), "wb").write(_webp(data, 192))
                head = f"img/head_{pid}.webp"
        except Exception as e:
            print(f"  ! headshot {name}: {type(e).__name__}")
        seen = {}
        for p in need:
            g = p["key"]
            P = build_batter_profile(pid, raw=raw, group=g, fmt="Test", level=level)
            lhb = bool(P.get("is_lhb")) if raw else (meta.get("hand") or "").upper().startswith("L")
            rows = [r for r in (P.get("raw") or []) if r.get("is_legal")]
            runs = int(sum(r.get("bat_score_n") or 0 for r in rows))
            seen[g] = len(rows)
            wheels, note = {}, ""
            if rows:
                try:
                    name_a = f"{g}_{pid}_zones.webp"
                    open(os.path.join(img, name_a), "wb").write(_webp(_zones_png(rows, lhb), WHEEL_PX))
                    wheels["report"] = f"img/{name_a}"
                    tmp = os.path.join(img, f"_{g}_{pid}_spider.png")
                    cricviz.render("wagon_wheel", rows, tmp, lhb=lhb, scale=2)
                    name_s = f"{g}_{pid}_spider.webp"
                    open(os.path.join(img, name_s), "wb").write(_webp(open(tmp, "rb").read(), WHEEL_PX))
                    os.remove(tmp)                      # our own intermediate, written a line above
                    wheels["spider"] = f"img/{name_s}"
                except Exception as e:
                    print(f"  ! wheels {name} {g}: {type(e).__name__}: {str(e)[:60]}")
            else:
                note = f"No Test or first-class balls v {GROUP_WORDS[g]}" if fc_topup.reads(pid) else \
                    f"No Test balls v {GROUP_WORDS[g]}"
            b = {"player_id": pid, "name": name, "hand": "LHB" if lhb else "RHB", "notes": [],
                 "sample": (f"{fc_topup.sample_words(P.get('fc'))} v {GROUP_WORDS[g]}, career · {runs:,} "
                            f"run{'' if runs == 1 else 's'} off {len(rows):,} ball{'' if len(rows) == 1 else 's'}") if rows else "",
                 "wheels": wheels, "wheel_note": note, "headshot": head, "filled": "playerprofile"}
            row = next((r for r in ((_overview(slug, g) or {}).get("rows") or []) if str(r.get("bid")) == pid), None)
            est = next((f.get("fielders") for f in (row or {}).get("fields") or [] if len(f.get("fielders") or []) == 9), None)
            if est:
                b["deck_field"] = {"fielders": [{"angle": f["angle"], "radius": f["radius"]} for f in est]}
            at = next((i for i, q in enumerate(p["batters"]) if rank.get(str(q["player_id"]), 999) > rank[pid]),
                      len(p["batters"]))
            p["batters"].insert(at, b)
            added += 1
        print(f"  {name:22} added to " + " · ".join(f"{g} ({n} balls)" for g, n in seen.items()), flush=True)
    man["exported_utc"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    man["filled"] = ("playerprofile build_planner_batters.py --fill: a card for every pinned batter a deck "
                     "pack did not carry")
    json.dump(man, open(path, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    short = {p["key"]: [m.get("name") for q, m in order if str(q) not in drop
                        and str(q) not in {str(b["player_id"]) for b in p["batters"]}] for p in man["packs"]}
    print(f"planner batter side: {added} card(s) added, " + ", ".join(f"{k} {len(p['batters'])}" for k, p in
          ((p["key"], p) for p in man["packs"])) + f" -> {path}")
    if any(short.values()):
        raise SystemExit(f"still missing: {short}")
    return man


_PLANNER_ORDER = ("right_pace", "left_pace", "off_spin", "left_orthodox", "leg_spin")


def _start_manifest(slug, entry, series):
    """An empty Test planner: a pack per bowler type we have, in the decks' order, each starting
    from the decks' stock field (presentationbuilder's export_field_planner.stock_field, written to
    planner_stock_fields.json). The cards come from `fill`."""
    from build_pack_extras import _our_groups
    stock = json.load(open(os.path.join(HERE, "planner_stock_fields.json"), encoding="utf-8"))["packs"]
    ours = set(_our_groups(slug))
    groups = [g for g in _PLANNER_ORDER if g in ours]
    skipped = sorted(ours - set(groups))
    if skipped:
        print(f"  no stock field for {', '.join(skipped)}: no planner pack for it")
    if not groups:
        raise SystemExit(f"{slug}: no bowler types to start a planner from (squads.json roster or our_types)")
    print(f"  starting the planner with no decks: {', '.join(groups)}")
    return {"series": series, "format": "Test",
            "opposition": entry.get("opposition") or entry.get("target_country") or "",
            "coach_slug": slug, "coach_series_name": entry.get("name") or slug, "title": "", "venue": "",
            "exported_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "source": ("playerprofile build_planner_batters.py --fill --start (no decks): each pack starts "
                       "from the decks' stock field, and a batter from their estimated field where the "
                       "overview has one"),
            "geometry": {"note": "angle: degrees from straight, + = batter's off side, +/-180 behind the "
                                 "keeper. radius: 0 at the bat, 1 at the rope in that direction. Batter-relative."},
            "packs": [{"key": g, "label": stock[g]["label"], "bowler_type": stock[g]["bowler_type"], "deck": "",
                       "stock_field": stock[g]["stock_field"], "batters": []} for g in groups]}


def planner_seeds(fs):
    """A batter's starting fields as the planner reads them: `auto_fields` (slot, label, fielders,
    spare), and `deck_field` = the first, for a planner that reads Option 1 alone."""
    autos = [{"slot": c["slot"], "label": c["label"], "spare": c.get("spare"),
              "fielders": [{"angle": f["angle"], "radius": f["radius"]} for f in c["fielders"]]}
             for c in fs if len(c.get("fielders") or []) == 9]
    return {"deck_field": {"fielders": autos[0]["fielders"] if autos else []}, "auto_fields": autos}


def reseed(path):
    """Rewrite an exported manifest's starting fields in place, without the slow wheels and headshots."""
    from whiteball_fields import phase_fields
    m = json.load(open(path, encoding="utf-8"))
    for p in m["packs"]:
        for b in p["batters"]:
            b.update(planner_seeds(phase_fields(m["format"], p["key"], b["hand"])))
    m["source"] = ("playerprofile build_planner_batters.py (no decks): the starting fields are the "
                   "GPS-measured fields for the type and hand, one per phase (whiteball_fields: the most-set "
                   "field, or the corrected field for a series built on it)")
    json.dump(m, open(path, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    n = sum(len(b["auto_fields"]) for p in m["packs"] for b in p["batters"])
    print(f"reseeded {path}: {n} starting fields")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--slug", required=True)
    ap.add_argument("--out", required=True, help="the folder that gets fieldplanner/<series>/ (not the repo)")
    ap.add_argument("--reseed", action="store_true",
                    help="only rewrite the starting fields of the manifest already in --out")
    ap.add_argument("--only", nargs="*", help="just these batter ids, merged into the manifest already in --out")
    ap.add_argument("--fill", action="store_true",
                    help="a Test series: add a card for every pinned batter a deck pack lacks, to the manifest "
                         "the decks exported into --out (nothing already there is rewritten)")
    ap.add_argument("--drop", nargs="*", help="with --fill: take these player ids out of every pack")
    ap.add_argument("--start", action="store_true",
                    help="with --fill: a Test series with no decks begins its planner here, a pack per bowler "
                         "type with the decks' stock field (refused if a manifest is already in --out)")
    a = ap.parse_args()
    if a.fill:
        fill(a.slug, a.out, a.drop, a.start)
        from report import finish_rendering
        finish_rendering(0)
        return
    if a.reseed:
        from build_coach_site import _series, _opp_key
        import whiteball_fields
        whiteball_fields.for_series(_opp_key(a.slug))
        series = _series(a.slug).get("planner_series")
        reseed(os.path.join(os.path.expanduser(a.out), "fieldplanner", series, "manifest.json"))
        return
    build(a.slug, a.out, set(a.only) if a.only else None)
    from report import finish_rendering           # the wheels went through kaleido: skip its exit hang
    finish_rendering(0)


if __name__ == "__main__":
    main()
