"""build_boundary_reels.py — the boundaries hit off each opposition bowler, a reel per batter's hand
(Tom, 06-12-2026).

    venv/bin/python build_boundary_reels.py --slug new-zealand-home-2026-27 --hand lhb
    venv/bin/python build_boundary_reels.py --slug new-zealand-home-2026-27 --hand rhb
    venv/bin/python build_boundary_reels.py --slug new-zealand-home-2026-27 --only 2730017

A boundary is a ball the batter hit for four or six off the bat. Each reel is that bowler's newest
20 boundary balls to one hand that play, in the pack's own format and nothing borrowed, captioned
with four or six and the date. A hand with none has no reel.

A sidecar of its own, `data/boundaries_<opp>.json`, not a field in the about file, so adding these
rewrites nothing already there (playerprofile/CLAUDE.md § Adding a reel must not touch a coach's
notes or fields). A run for one hand or for named bowlers keeps everything else in the file.

build_player_site.py puts the reels in the Pages packs' clip files (keys bdyL_<bid>, bdyR_<bid>),
build_hub_packs.py draws the button on our batting packs, and audit_pack_hands.py holds each reel
to its bowler, its hand and the pack's format. Reads the warehouse and probes clips: run it on the
build machine.
"""
import argparse
import datetime
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
sys.path.insert(0, HERE)

REEL_CAP = 20


def _dmy(d):
    d = str(d or "")
    return f"{d[8:10]}-{d[5:7]}-{d[:4]}" if len(d) >= 10 else ""


def _refs(rows):
    """Clip references for these deliveries, newest first. Probed afterwards: a named clip is not
    footage (build_opponent_about._plays). A first-class row carries no footage (fc_topup)."""
    import c21_source
    from cricket_core.video import clip_stem
    out = []
    for r in sorted(rows, key=lambda r: str(r.get("match_date") or ""), reverse=True):
        if r.get("fc") == "1":
            continue
        ref = c21_source.clip_ref(r, clip_stem(r.get("season"), r.get("gender_id"), r.get("match_length_id"),
                                               r.get("match_id"), r.get("video_file_name")))
        if not ref:
            continue
        what = "Six" if int(r.get("bat_score_n") or 0) == 6 else "Four"
        out.append({"delivery_id": r.get("delivery_id"), **ref,
                    "caption": f"{what} · {_dmy(r.get('match_date'))}"})
    return out


def bowler_entry(bid, fmt, level, source, hands):
    """{hand: {fours, sixes, clips}} for the hands asked for."""
    import build_opponent_about as BOA
    from profile import process_rows
    from data_loaders import load_bowler_deliveries
    # dedupe=False, as bowler_clips_by_hand: this picks clips, and a match held by two sources has
    # footage in both
    raw = process_rows(load_bowler_deliveries(bid, fmt=fmt, level=level, source=source, dedupe=False))
    if not raw:
        # an empty load is a dropped connection far more often than a bowler with no deliveries
        raise RuntimeError(f"no deliveries loaded for bowler {bid} in {fmt}")
    out = {}
    for h in hands:
        hit = [r for r in raw if r.get("fc") != "1" and bool(r.get("is_lhb")) == (h == "lhb")
               and int(r.get("bat_score_n") or 0) in (4, 6)]
        out[h] = {"fours": sum(1 for r in hit if int(r["bat_score_n"]) == 4),
                  "sixes": sum(1 for r in hit if int(r["bat_score_n"]) == 6),
                  "clips": BOA._playable_first(_refs(hit), REEL_CAP)}
    return out


_EXACT = ("right_pace", "left_pace", "off_spin", "left_orthodox", "leg_spin", "left_unorthodox")
_FAMILY = {"right_pace": "pace", "left_pace": "pace", "off_spin": "spin", "left_orthodox": "spin",
           "leg_spin": "spin", "left_unorthodox": "spin"}


def _type_of(r):
    """The bowler's exact type on this ball, from the coded style and arm, or None. The same test
    audit_pack_hands applies to the clip, so what is built here is what the gate will hold it to. A
    ball with no type is in no reel: an untyped ball never counts as "any type"."""
    import build_opponent_about as BOA
    from config import is_seam_up
    s, h = str(r.get("bowler_style_id")), str(r.get("bowler_hand_id"))
    if is_seam_up(r) and s in ("4", "5"):              # a spinner's seam-up ball is not spin (Labuschagne)
        return None
    return next((g for g in _EXACT if BOA._STYLE_ROW[g](s, h)), None)


def batter_entry(bid, groups, fmt, level, source, before):
    """{group: {fours, sixes, scope, types, clips}}: the boundaries this batter hit against each
    bowling type our squad bowls (Tom, 06-12-2026).

    Every ball is typed by `_type_of`, and a reel holds ONE exact type. When the exact type has no
    boundary that plays, the reel is the batter's boundaries against the rest of the same family
    (pace stays pace, spin stays spin), `scope` says so and `types` names exactly which types are in
    it, so the button can say "against right-arm pace" on a left-arm bowler's pack. Pace is never
    shown for spin or spin for pace."""
    import build_opponent_about as BOA
    from batter_profile import process_batting_rows
    from batting_loaders import load_batter_deliveries
    from build_pack_extras import _cut
    raw = _cut(process_batting_rows(load_batter_deliveries(bid, fmt=fmt, level=level, source=source)), before)
    hit = [(r, _type_of(r)) for r in raw
           if r.get("fc") != "1" and int(r.get("bat_score_n") or 0) in (4, 6)]
    fam_reel = {}

    def family(fam):
        if fam not in fam_reel:
            rows = [r for r, t in hit if t and _FAMILY[t] == fam]
            by_id = {str(r.get("delivery_id")): _type_of(r) for r in rows}
            clips = BOA._playable_first(_refs(rows), REEL_CAP)
            fam_reel[fam] = (clips, sorted({by_id[str(c["delivery_id"])] for c in clips}))
        return fam_reel[fam]

    out = {}
    for g in groups:
        rows = [r for r, t in hit if t == g]
        e = {"fours": sum(1 for r in rows if int(r["bat_score_n"]) == 4),
             "sixes": sum(1 for r in rows if int(r["bat_score_n"]) == 6),
             "scope": g, "types": [g], "clips": BOA._playable_first(_refs(rows), REEL_CAP)}
        if not e["clips"]:
            clips, types = family(_FAMILY[g])
            e.update({"scope": _FAMILY[g], "types": types, "clips": clips})
        out[g] = e
    return out


def build_batters(slug, only=None):
    import build_opponent_about as BOA
    from build_coach_site import _series, _fmt_level, _opp_key, _about
    from build_pack_extras import _our_groups
    from domestic_topup import level_for
    entry = _series(slug)
    fmt, level = _fmt_level(entry)
    fmt = {"test": "Test", "odi": "ODI", "t20i": "T20I", "t20": "T20"}.get(str(fmt).lower(), fmt)
    opp = _opp_key(slug)
    _bowlers, batters = _about(slug)
    groups = [g for g in _our_groups(slug) if g in _EXACT]
    path = os.path.join(DATA, f"boundaries_{opp}.json")
    out = (json.load(open(path, encoding="utf-8")) if os.path.exists(path)
           else {"slug": slug, "opp": opp, "format": fmt, "level": level, "bowlers": {}})
    out.setdefault("batters", {})
    px = os.path.join(DATA, f"pack_extras_{opp}.json")
    before = (json.load(open(px, encoding="utf-8")).get("before") if os.path.exists(px) else None)
    out.update({"built": datetime.date.today().isoformat(), "groups": groups})
    print(f"{slug}: {len(batters)} batters, {fmt}, our types {', '.join(groups)}"
          + (f", record before {before}" if before else ""), flush=True)
    BOA._require_fairplay()
    failed = []
    for bid, meta in batters.items():
        if only and bid not in only:
            continue
        source = "both" if any(str(v).startswith("C21:") for k, v in meta.items()
                               if k.startswith("clip_scope_")) else "warehouse"
        t0 = time.time()
        try:
            e = batter_entry(bid, groups, fmt, level_for(opp, bid, "bat", fmt, level), source, before)
            out["batters"][bid] = {"name": meta.get("name") or bid, "groups": e}
            print(f"  {str(meta.get('name', bid)):22} {time.time() - t0:5.0f}s  "
                  + " · ".join(f"{g} {len(v['clips'])}" + ("" if v["scope"] == g else f" ({'+'.join(v['types']) or 'none'})")
                               for g, v in e.items()), flush=True)
        except Exception as ex:
            failed.append(bid)
            print(f"  ! {meta.get('name', bid)}: {type(ex).__name__}: {str(ex)[:120]}", flush=True)
    if failed:
        raise SystemExit(f"ABORTING: {len(failed)} batter(s) failed ({', '.join(failed)}) — "
                         f"{os.path.relpath(path, HERE)} left as it was")
    json.dump(out, open(path, "w", encoding="utf-8"), indent=1, ensure_ascii=False, default=str)
    print(f"wrote {os.path.relpath(path, HERE)}")
    return out


def build(slug, hands=("lhb", "rhb"), only=None):
    import build_opponent_about as BOA
    from build_coach_site import _series, _fmt_level, _opp_key, _about
    entry = _series(slug)
    fmt, level = _fmt_level(entry)
    fmt = {"test": "Test", "odi": "ODI", "t20i": "T20I", "t20": "T20"}.get(str(fmt).lower(), fmt)
    opp = _opp_key(slug)
    bowlers, _batters = _about(slug)
    path = os.path.join(DATA, f"boundaries_{opp}.json")
    out = (json.load(open(path, encoding="utf-8")) if os.path.exists(path)
           else {"slug": slug, "opp": opp, "format": fmt, "level": level, "bowlers": {}})
    out["built"] = datetime.date.today().isoformat()
    print(f"{slug}: {len(bowlers)} bowlers, {fmt}, to {' and '.join(hands)}", flush=True)
    BOA._require_fairplay()          # a reel probed with no credential would come out empty
    failed = []
    for bid, meta in bowlers.items():
        if only and bid not in only:
            continue
        # a bowler whose reels already carry Cricket-21 footage reads both sources, as they do
        source = "both" if any(v == "C21" for k, v in meta.items() if k.startswith("clip_format_")) else "warehouse"
        t0 = time.time()
        try:
            e = bowler_entry(bid, fmt, level, source, hands)
            rec = out["bowlers"].setdefault(bid, {"name": meta.get("name") or bid})
            rec.update(e)                      # only the hands built, the other hand is kept
            print(f"  {str(meta.get('name', bid)):22} {time.time() - t0:5.0f}s  "
                  + " · ".join(f"{h} {v['fours']}x4 {v['sixes']}x6, {len(v['clips'])} clips" for h, v in e.items()),
                  flush=True)
        except Exception as ex:
            failed.append(bid)
            print(f"  ! {meta.get('name', bid)}: {type(ex).__name__}: {str(ex)[:120]}", flush=True)
    if failed:
        raise SystemExit(f"ABORTING: {len(failed)} bowler(s) failed ({', '.join(failed)}) — "
                         f"{os.path.relpath(path, HERE)} left as it was")
    json.dump(out, open(path, "w", encoding="utf-8"), indent=1, ensure_ascii=False, default=str)
    print(f"wrote {os.path.relpath(path, HERE)}")
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--slug", required=True)
    ap.add_argument("--hand", choices=("lhb", "rhb", "both"), default="both")
    ap.add_argument("--only", nargs="*", help="rebuild these player ids into the existing file")
    ap.add_argument("--batters", action="store_true",
                    help="their batters' boundaries against each bowling type we bowl, for our bowling packs")
    a = ap.parse_args(argv)
    if a.batters:
        return build_batters(a.slug, only=set(a.only) if a.only else None)
    build(a.slug, hands=("lhb", "rhb") if a.hand == "both" else (a.hand,),
          only=set(a.only) if a.only else None)


if __name__ == "__main__":
    main()
