"""refresh_short.py — re-read "vs the short ball" for a series already built, and nothing else.

    venv/bin/python refresh_short.py --slug new-zealand-home-2026-27 [--apply]

The short ball moved from the `Short` length band (12 m and further) to 10 m and further on
07-12-2026 (batter_profile.short_ball_rows). A normal rebuild of the overviews and the pack figures
picks that up. This is for a series whose files should not otherwise move: it rebuilds each
batter's profile against the pace groups, and rewrites only

    data/overview_<pace group>_<opp>.json    rows[].threat.short
    data/pack_extras_<opp>.json              batters[].groups[<pace group>].short_false / short_balls

Every other value is left as it was. Each profile's ball count is compared with the stored one
and a difference is printed, since it means the record has grown since the file was built and the
short-ball figure is then read from more cricket than the figures beside it. A dry run until --apply.
Each file is copied to data/_history/ first.
"""
import argparse
import json
import os
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
sys.path.insert(0, HERE)
PACE = ("pace", "right_pace", "left_pace")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--slug", required=True)
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args(argv)
    from build_coach_site import _series, _fmt_level, _opp_key
    from batter_profile import build_batter_profile, process_batting_rows, short_ball_rows
    from batting_loaders import load_batter_deliveries
    import build_overview as BO
    entry = _series(a.slug)
    fmt, level = _fmt_level(entry)
    fmt = {"test": "Test", "odi": "ODI", "t20i": "T20I", "t20": "T20"}.get(str(fmt).lower(), fmt)
    opp = _opp_key(a.slug)
    ov = {}
    for g in PACE:
        p = os.path.join(DATA, f"overview_{g}_{opp}.json")
        if os.path.exists(p):
            ov[g] = (p, json.load(open(p, encoding="utf-8")))
    xp = os.path.join(DATA, f"pack_extras_{opp}.json")
    extras = json.load(open(xp, encoding="utf-8")) if os.path.exists(xp) else None
    bids = sorted({str(r["bid"]) for _p, d in ov.values() for r in d["rows"]}
                  | set((extras or {}).get("batters") or {}))
    changed = grown = 0
    for bid in bids:
        t0 = time.time()
        xb = ((extras or {}).get("batters") or {}).get(bid) or {}
        source = xb.get("source") or "warehouse"
        raws = {}

        def profile(g, src):
            if src not in raws:
                for attempt in range(4):           # the warehouse read times out now and then
                    try:
                        raws[src] = process_batting_rows(load_batter_deliveries(bid, fmt=fmt, level=level, source=src))
                        break
                    except Exception as e:         # noqa: BLE001
                        if attempt == 3:
                            raise
                        print(f"    read failed ({type(e).__name__}), trying again", flush=True)
                        time.sleep(20)
            return build_batter_profile(bid, raw=raws[src], group=g, fmt=fmt, level=level, source=src)
        name, notes = bid, []
        whole = None                                 # the all-pace read, for a sub-type with too few
        for g in PACE:
            row = next((r for r in ov[g][1]["rows"] if str(r["bid"]) == bid), None) if g in ov else None
            if row and row.get("threat"):
                name = row.get("name") or name
                P = profile(g, "warehouse")
                if int(P.get("n_balls") or 0) != int(row.get("balls") or 0):
                    grown += 1
                    notes.append(f"{g}: {row.get('balls')} balls stored, {P.get('n_balls')} now")
                s = BO._short_read(P)
                if g == "pace":
                    whole = s
                elif not s and whole:
                    s = f"{whole} — vs all pace"
                if s != row["threat"].get("short"):
                    notes.append(f"{g}: {row['threat'].get('short')} -> {s}")
                    row["threat"]["short"] = s
                    changed += 1
            x = (xb.get("groups") or {}).get(g)
            if x is not None and x.get("balls"):
                P = profile(g, source)
                short = short_ball_rows(P.get("raw"))
                sq = [r for r in short if r.get("has_shot_q")]
                new = ((100 * sum(1 for r in sq if r.get("is_false_shot")) / len(sq)) if sq else None,
                       sum(1 for r in short if r.get("is_legal")))
                if new != (x.get("short_false"), x.get("short_balls")):
                    notes.append(f"packs {g}: {x.get('short_balls')} balls -> {new[1]}")
                    x["short_false"], x["short_balls"] = new
                    changed += 1
        print(f"  {name:22} {time.time() - t0:4.0f}s  " + (" · ".join(notes) if notes else "no change"), flush=True)
    print(f"{changed} value(s) to change · {grown} row(s) whose record has grown since the file was built")
    if not a.apply:
        print("dry run, nothing written (--apply to write)")
        return 0
    hist = os.path.join(DATA, "_history")
    os.makedirs(hist, exist_ok=True)
    stamp = time.strftime("%Y%m%dT%H%M%S")
    for p, d in list(ov.values()) + ([(xp, extras)] if extras else []):
        shutil.copy2(p, os.path.join(hist, f"{os.path.basename(p)}.{stamp}"))
        json.dump(d, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"written, the files as they were are in {os.path.relpath(hist, HERE)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
