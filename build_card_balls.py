"""build_card_balls.py — the balls behind an opposition card's pictures (Tom, atq 08-12-2026).

    venv/bin/python build_card_balls.py --slug new-zealand-home-2026-27
    venv/bin/python build_card_balls.py --slug new-zealand-home-2026-27 --only 2730017
    venv/bin/python build_card_balls.py --slug new-zealand-home-2026-27 --bowlers      (or --batters)

The round 3 cards (docs/PLAYER_PACK_REDESIGN.md) draw the pitch map, the beehive and the wagon wheel
in the page from the balls themselves, so a coach or player can switch the view, filter by over or
round the wicket and by period, and click a ball to watch it. This writes one file per card:

    data/card_balls_<opp>/bowl_<bid>_<lhb|rhb>.json    their bowler to one hand (our batting packs)
    data/card_balls_<opp>/bat_<bid>_<group>.json       their batter against one bowling type we bowl

**The record is the card's own.** A bowler's balls are `profile.build_profile(hand=…)["df"]` and a
batter's `batter_profile.build_batter_profile(group=…)["raw"]`, the rows build_pack_extras reads the
card's figures from, so a picture and the figure beside it count the same balls. First-class balls
read under fc_topup are in the pictures and carry no vision.

**A ball that can be clicked carries its clip** when one plays: a scoring shot, a wicket, a sweep.
Every clip is probed (a named clip is not footage, build_opponent_about._plays). A dot ball is drawn
only as part of a region's share and carries none.

A folder of its own, so nothing already built is rewritten (playerprofile/CLAUDE.md § Adding a reel
must not touch a coach's notes or fields). `build_hub_packs.py` copies the files beside the pack
pages, `vision_gate.py` holds each file's clips to its bowler and hand or its batter and type, and
`audit_pack_hands.py` counts them. Reads the warehouse and probes clips: run it on the build machine.
"""
import argparse
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
sys.path.insert(0, HERE)

_SWEEP = {"9": "sweep", "26": "sweep", "18": "reverse", "15": "slog"}      # build_shot_types' codes
_SPIN = ("off_spin", "left_orthodox", "leg_spin", "left_unorthodox", "spin")
_TRUE = ("1", "True", "true", True, 1)


def out_dir(opp):
    return os.path.join(DATA, f"card_balls_{opp}")


def _f(v, d=3):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    return None if v != v else round(v, d)


def _dmy(d):
    d = str(d or "")
    return f"{d[8:10]}-{d[5:7]}-{d[:4]}" if len(d) >= 10 else ""


def _kind(r):
    """How they got out, one of the card's seven: bowled, lbw, behind (the keeper), cordon (slips
    and gully), field, stumped, other. A catch is split by the coded catch position, and a catch
    with no position coded is "caught"."""
    how = str(r.get("how_out") or "").lower()
    if "bowled" in how:
        return "bowled"
    if "lbw" in how or "leg before" in how:
        return "lbw"
    if "stump" in how:
        return "stumped"
    if "caught" in how:
        pos, grp = str(r.get("catch_position") or "").lower(), r.get("catch_group")
        if "keeper" in pos:
            return "behind"
        if grp == "behind":
            return "cordon"
        return "field" if grp == "field" else "caught"
    return "other"


def _what(b, kind_names):
    if b["w"]:
        return kind_names.get(b.get("k"), "Wicket")
    return {4: "Four", 6: "Six"}.get(b["r"], f'{b["r"]} run{"" if b["r"] == 1 else "s"}')


_KIND_NAME = {"bowled": "Bowled", "lbw": "LBW", "behind": "Caught behind", "cordon": "Caught in the cordon",
              "field": "Caught in the field", "caught": "Caught", "stumped": "Stumped", "other": "Out"}


def _balls(rows, sweeps=False):
    """The rows as the card script reads them, oldest first, and the clip reference of each ball
    that can be clicked. Returns (balls, refs) with refs[i] None where a ball has no named clip."""
    import c21_source
    from cricket_core.charts import is_tracked_length
    from cricket_core.video import clip_stem
    balls, refs = [], []
    for r in sorted(rows, key=lambda r: (str(r.get("match_date") or ""), str(r.get("delivery_id") or ""))):
        runs = int(r.get("bat_score_n") or r.get("runs") or 0)
        out = bool(r.get("is_wicket") or r.get("is_out"))
        pn, sh = _f(r.get("pitch_length_m"), 2), _f(r.get("at_stumps_height_m"))
        tracked = bool(pn is not None and is_tracked_length(pn) and sh is not None and sh > 0)
        ang, ln = _f(r.get("hit_to_angle"), 0), _f(r.get("hit_to_length"), 0)
        b = {"r": runs, "d": _dmy(r.get("match_date")), "o": 1 if r.get("over_the_wicket") in _TRUE else 0}
        if r.get("is_legal"):
            b["lg"] = 1
        if tracked:
            b.update({"t": 1, "pl": _f(r.get("pitch_line_m")) or 0, "pn": pn, "sl": _f(r.get("at_stumps_line_m")) or 0, "sh": sh})
        if ln:                                   # a zero length is no placement recorded, not a straight drive
            b.update({"a": int(ang or 0), "ln": int(ln)})
        if out:
            b.update({"w": 1, "k": _kind(r)})
        sw = _SWEEP.get(str(r.get("stroke_id"))) if sweeps else None
        if sw:
            b["sw"] = sw
        ref = None
        if (runs or out or sw) and r.get("fc") != "1":
            ref = c21_source.clip_ref(r, clip_stem(r.get("season"), r.get("gender_id"), r.get("match_length_id"),
                                                   r.get("match_id"), r.get("video_file_name")))
        balls.append(b)
        refs.append(ref)
    return balls, refs


def _dead_clips():
    """Clips that are in storage and cannot play (no video stream in the file), by file name without
    its extension. The probe finds them present, so they are listed by hand in data/dead_clips.json
    (Tom, atq 09-12-2026). viewcopies_topup.py names any new one: it can make no copy of it."""
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "dead_clips.json")
    if not os.path.exists(p):
        return set()
    with open(p, encoding="utf-8") as f:
        return {s.lower() for s in json.load(f).get("clips", [])}


def _attach(balls, refs):
    """Probe every named clip and put the url on the balls whose clip plays. Returns the count."""
    import build_opponent_about as BOA
    from cricket_core.video import resolve_clip
    todo = [(i, ref) for i, ref in enumerate(refs) if ref]
    plays = BOA._playable_first([dict(ref, _i=i) for i, ref in todo], len(todo) + 1)
    dead = _dead_clips()
    n = 0
    for ref in plays:
        url = ref.get("url") or resolve_clip(ref.get("clip_stem"))
        # a file that is in storage and holds no video: the ball stays, drawn as no vision
        if url and os.path.splitext(os.path.basename(url.split("?")[0]))[0].lower() in dead:
            continue
        if url:
            balls[ref["_i"]]["u"] = url
            n += 1
    return n


def _write(path, head, balls):
    for i, b in enumerate(balls):
        b["i"] = i
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(dict(head, balls=balls), f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, path)


def bowler_files(bid, meta, fmt, level, before, odir):
    import profile as PR
    from build_pack_extras import _cut
    from data_loaders import load_bowler_deliveries
    raw = _cut(PR.process_rows(load_bowler_deliveries(bid, fmt=fmt, level=level)), before)
    if not raw:
        raise RuntimeError(f"no deliveries loaded for bowler {bid} in {fmt}")
    said = []
    for h, hand in (("rhb", "vs RHB"), ("lhb", "vs LHB")):
        P = PR.build_profile(bid, hand=hand, raw=raw, fmt=fmt, level=level)
        path = os.path.join(odir, f"bowl_{bid}_{h}.json")
        if not P.get("n_balls"):
            if os.path.exists(path):
                os.remove(path)                 # a card with no balls has no pictures
            continue
        balls, refs = _balls(P["df"])
        n = _attach(balls, refs)
        # `spin`: the pictures draw a spinner on the spin length bands. In the file, not on the page,
        # so every surface that draws this card agrees (Their bowlers and Set Field Plans passed no
        # flag and drew spinners on the pace bands until 15-12-2026)
        _write(path, {"kind": "bowler", "id": str(bid), "name": meta.get("name") or bid, "hand": h, "format": fmt,
                      "fc": bool(P.get("fc")), "spin": bool(P.get("is_spin"))}, balls)
        said.append(f"{h} {len(balls)} balls, {n} clips")
    return " · ".join(said)


def batter_files(bid, meta, groups, fmt, level, before, source, odir):
    from batter_profile import build_batter_profile, process_batting_rows
    from batting_loaders import load_batter_deliveries
    from build_pack_extras import _cut
    raw = _cut(process_batting_rows(load_batter_deliveries(bid, fmt=fmt, level=level, source=source)), before)
    said = []
    for g in groups:
        P = build_batter_profile(bid, raw=raw, group=g, fmt=fmt, level=level, source=source)
        path = os.path.join(odir, f"bat_{bid}_{g}.json")
        rows = P.get("raw") or []
        if not int(P.get("n_balls") or 0):
            if os.path.exists(path):
                os.remove(path)
            continue
        balls, refs = _balls(rows, sweeps=g in _SPIN)
        n = _attach(balls, refs)
        _write(path, {"kind": "batter", "id": str(bid), "name": meta.get("name") or bid, "group": g, "format": fmt,
                      "lhb": bool(P.get("is_lhb")), "fc": bool(P.get("fc"))}, balls)
        said.append(f"{g} {len(balls)}/{n}")
    return " · ".join(said)


def build(slug, only=None, bowlers=True, batters=True, before=None):
    import build_opponent_about as BOA
    from build_coach_site import _series, _fmt_level, _opp_key, _about
    from build_pack_extras import _our_groups
    from domestic_topup import level_for
    entry = _series(slug)
    fmt, level = _fmt_level(entry)
    fmt = {"test": "Test", "odi": "ODI", "t20i": "T20I", "t20": "T20"}.get(str(fmt).lower(), fmt)
    opp = _opp_key(slug)
    their_bowlers, their_batters = _about(slug)
    groups = _our_groups(slug)
    odir = out_dir(opp)
    os.makedirs(odir, exist_ok=True)
    px = os.path.join(DATA, f"pack_extras_{opp}.json")
    # the record's cut: --before, else the pack figures' own (Tom, atq 10-12-2026: during a series the
    # pictures read the record before its first Test, so the game just played does not fill them)
    if not before:
        before = (json.load(open(px, encoding="utf-8")).get("before") if os.path.exists(px) else None)
    # the cut has to reach the loaders before the first-class rule counts Test balls (fc_topup)
    import fc_topup
    fc_topup.cut_before(before)
    print(f"{slug}: {len(their_bowlers)} bowlers, {len(their_batters)} batters, {fmt}, our types {', '.join(groups)}"
          + (f", record before {before}" if before else ""), flush=True)
    BOA._require_fairplay()          # probed with no credential every clip would read as missing
    failed = []
    for kind, people in (("bowler", their_bowlers if bowlers else {}), ("batter", their_batters if batters else {})):
        for bid, meta in people.items():
            if only and bid not in only:
                continue
            t0 = time.time()
            try:
                if kind == "bowler":
                    said = bowler_files(bid, meta, fmt, level_for(opp, bid, "bowl", fmt, level), before, odir)
                else:
                    source = "both" if any(str(v).startswith("C21:") for k, v in meta.items()
                                           if k.startswith("clip_scope_")) else "warehouse"
                    said = batter_files(bid, meta, groups, fmt, level_for(opp, bid, "bat", fmt, level), before, source, odir)
                print(f"  {kind} {str(meta.get('name', bid)):22} {time.time() - t0:5.0f}s  {said}", flush=True)
            except Exception as ex:
                failed.append(bid)
                print(f"  ! {kind} {meta.get('name', bid)}: {type(ex).__name__}: {str(ex)[:140]}", flush=True)
    from cricket_core import video
    errs = video.probe_errors() if hasattr(video, "probe_errors") else 0
    if errs:
        raise SystemExit(f"ABORTING: {errs} clip probe(s) got no answer from storage. Files written so far "
                         f"may be short of clips. Run again.")
    if failed:
        raise SystemExit(f"FAILED for {len(failed)} player(s): {', '.join(failed)}. Their files are as they were.")
    print(f"wrote {os.path.relpath(odir, HERE)}: {len(os.listdir(odir))} files")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--slug", required=True)
    ap.add_argument("--only", nargs="*", help="these player ids only")
    ap.add_argument("--bowlers", action="store_true", help="their bowlers only")
    ap.add_argument("--batters", action="store_true", help="their batters only")
    ap.add_argument("--before", help="ISO date: drop every match on or after it (the series' first Test)")
    a = ap.parse_args(argv)
    if a.before and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", a.before):
        ap.error("--before takes an ISO date, YYYY-MM-DD")
    both = not (a.bowlers or a.batters)
    build(a.slug, only=set(a.only) if a.only else None, bowlers=both or a.bowlers, batters=both or a.batters,
          before=a.before)


if __name__ == "__main__":
    main()
