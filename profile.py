"""
profile.py — shared analytics core for the bowler dashboard AND the PDF reports.

`build_profile(bowler_id, hand, ...)` loads a bowler's Test deliveries, applies
the requested filters, and returns a dict of every metric, danger zone and the
filtered delivery lists.  Both app.py (Streamlit) and build_reports.py import
this so the report is guaranteed to match the dashboard — single source of truth.

No pandas / numpy — stdlib only.  This module deliberately does not import
streamlit, so the report generator stays lightweight.
"""
import csv
import os
import re
import math
import statistics
from collections import Counter, defaultdict

from data_loaders import (
    load_bowler_deliveries, load_bowler_info,
    load_bowler_catch_positions, load_fielding_positions,
)
from cricket_core.charts import (
    zone_concentration, danger_length, danger_line, danger_cell, is_tracked_length,
    LENGTH_ZONES_PACE, LENGTH_ZONES_SPIN, LENGTH_ZONES_1M, LENGTH_ZONES_05M, PITCH_HW,
)
from cricket_core.video import clip_stem as _clip_stem, resolve_clip as _resolve_clip
from cricket_core.lookups import (
    SHOT_QUALITY_MAP as _SHOT_QUALITY_MAP,
    BEATEN_QUALITIES as _BEATEN_QUALITIES,
    FALSE_SHOT_QUALITIES as _FALSE_SHOT_QUALITIES,
    HOW_OUT_MAP as _HOW_OUT_MAP,
    STROKE_FAMILY as _STROKE_FAMILY,
    BATTING_HAND_OVERRIDE as _HAND_OVERRIDE,
    BOWLER_TYPE_OVERRIDE as _BOWLER_TYPE_OVERRIDE,
    CAUGHT_BEHIND_POS as _CAUGHT_BEHIND_POS,
    PACE_TYPES as _PACE_TYPES,
    SPIN_TYPES as _SPIN_TYPES,
    team_flag,
)

from cricket_core.config import project_path as _pp

# referencebuilder's CSVs, by sibling-project path rather than a hard-coded `c:\Projects\…` — the
# same location on a laptop, and the only form that resolves on the build machine (Linux).
_REF_DATA = _pp("referencebuilder", "data")

_SPEED_PROFILE_CSV = str(_REF_DATA / "bowler_speed_profile.csv")

_SHORT_BUCKETS = {"8-9m", "9-10m", "10-11m", "11-12m", "12-13m", "13-14m", "14m+"}

# ── ball-tracking validity ────────────────────────────────────────────────────────────────────
# The predicate lives in cricket_core.charts (imported above) — pitch_length is NOT NULL on every
# delivery, so `is not None` reads like a coverage check and passes everything; untracked balls
# carry the sentinel -20000 mm.
#
# A median was the defence here ("bad lengths wreck the mean") and it holds only while the bad
# values are a minority. They are not: matches played in Zimbabwe are 46% tracked. So the median
# landed in real data or in the sentinel depending on which side of 50% a bowler fell — Raza
# (55.5% tracked) reported 3.50 m, Ngarava (44.4%) reported -20.00 m, off the same code, and
# every bowler in between was biased low in proportion to their untracked share. Range-filter
# FIRST, then average; a median does not fence out a sentinel.


def tracked_lengths(rows, key: str = "pitch_length_m") -> list:
    """The real measured lengths (metres) among `rows`, sentinels dropped."""
    return [r[key] for r in rows if is_tracked_length(r.get(key))]

# Coder swing/seam group labels (batter-relative). Pace and spin share the same three
# directions under different codes: swing/drift 100/400 = INTO batter, 200/500 = none,
# 300/600 = AWAY from batter; seam/turn likewise. Map to a common vocabulary.
_SWING_DIR = {"100": "in", "400": "in", "200": "straight", "500": "straight", "300": "out", "600": "out"}
_SEAM_DIR  = {"100": "in", "400": "in", "200": "straight", "500": "straight", "300": "away", "600": "away"}

_POS_MAX = {"Openers (1-2)": 2, "Top 3": 3, "Top 4": 4}
_LATER_SPELLS = {"Spell 2", "Spell 3", "Spell 4", "Spell 5+"}

_FIELD_POS = None


def _field_positions() -> dict:
    global _FIELD_POS
    if _FIELD_POS is None:
        _FIELD_POS = load_fielding_positions()
    return _FIELD_POS


def _annotate_catches(rows: list, bowler_id: str) -> None:
    """Attach catch fielding position + behind/field/unknown group to each row.
    Idempotent — only runs once per raw list."""
    if not rows or "catch_group" in rows[0]:
        return
    catch_map = load_bowler_catch_positions(str(bowler_id))
    posmap = _field_positions()
    for r in rows:
        pid = catch_map.get(r.get("delivery_id"))
        r["catch_position_id"] = pid
        r["catch_position"] = posmap.get(pid) if pid else None
        if r.get("is_wicket") and r.get("how_out") == "Caught":
            r["catch_group"] = ("behind" if pid in _CAUGHT_BEHIND_POS else "field") if pid else "unknown"
        else:
            r["catch_group"] = None


_CAUGHT_LABEL = {"behind": "Caught behind", "field": "Caught in field", "unknown": "Caught (Pos Unkwn)"}

# Filter option labels (shared with the app so both speak the same language).
HAND_OPTIONS  = ["All", "vs LHB", "vs RHB"]
POS_OPTIONS   = ["All positions", "Openers (1-2)", "Top 3", "Top 4"]
SPELL_OPTIONS = ["All", "Opening (Spell 1)", "Later (Spell 2+)"]
LEN_OPTIONS   = ["Zones", "1m bands", "0.5m bands"]


def _safe_float(v):
    try:
        return float(v)
    except (ValueError, TypeError):
        return None


def _quantile(data: list, q: float):
    if not data:
        return None
    s = sorted(data)
    idx = q * (len(s) - 1)
    lo = int(idx)
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (idx - lo)


def fmt(v, spec=".1f", unit="", fallback="—"):
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return fallback
    return f"{v:{spec}}{unit}"


# Peer-norm CSVs are memoised per (path, format). Test reads the base file; ODI reads the
# *_odi.csv sibling (built by referencebuilder/scripts/build_odi_norms.py) so the fingerprint
# benchmarks each bowler against his OWN format's population.
_PROFILE_CACHE: dict = {}


def _load_profile_csv(path: str, fmt: str) -> dict:
    key = (path, fmt)
    if key not in _PROFILE_CACHE:
        p = path if fmt == "Test" else path[:-4] + f"_{fmt.lower()}.csv"
        d = {}
        if os.path.exists(p):
            with open(p, encoding="utf-8", newline="") as f:
                d = {row["bowler_id"]: row for row in csv.DictReader(f)}
        _PROFILE_CACHE[key] = d
    return _PROFILE_CACHE[key]


def load_speed_profiles(fmt: str = "Test") -> dict:
    """Bowler speed-profile CSV keyed by bowler_id (memoised per format)."""
    return _load_profile_csv(_SPEED_PROFILE_CSV, fmt)


_MOVEMENT_PROFILE_CSV = str(_REF_DATA / "bowler_movement_profile.csv")
_REPEAT_PROFILE_CSV = str(_REF_DATA / "bowler_repeatability_profile.csv")
_CREASE_PROFILE_CSV = str(_REF_DATA / "bowler_crease_profile.csv")
_DISMISSAL_BASELINE_CSV = str(_REF_DATA / "dismissal_baseline.csv")
_DISMISSAL_BASELINE = None


def load_movement_profiles(fmt: str = "Test") -> dict:
    """Bowler movement-profile CSV (swing/seam/bounce + percentiles), memoised per format."""
    return _load_profile_csv(_MOVEMENT_PROFILE_CSV, fmt)


def load_repeatability_profiles(fmt: str = "Test") -> dict:
    """Bowler repeatability-profile CSV (length/line spread + within-type percentile),
    memoised per format.  Absent CSV -> empty dict (report simply omits the peer line)."""
    return _load_profile_csv(_REPEAT_PROFILE_CSV, fmt)


def load_crease_profiles(fmt: str = "Test") -> dict:
    """Bowler crease-usage profile CSV (release width + variation + within-type
    percentile), memoised per format.  Absent CSV -> empty dict."""
    return _load_profile_csv(_CREASE_PROFILE_CSV, fmt)


_PHASE_PROFILE_CSV = str(_REF_DATA / "bowler_phase_profile.csv")
_PHASE_PROFILES: dict = {}


def load_phase_profiles(fmt: str = "ODI") -> list:
    """Per-bowler, per-phase economy / wicket-rate norm ROWS (a list of dicts — many rows per
    bowler), memoised per format.  ODI reads the *_odi.csv sibling (modern two-ball era);
    Tests have no phases so the base file is absent -> empty list."""
    if fmt not in _PHASE_PROFILES:
        p = _PHASE_PROFILE_CSV if fmt == "Test" else _PHASE_PROFILE_CSV[:-4] + "_odi.csv"
        rows = []
        if os.path.exists(p):
            with open(p, encoding="utf-8", newline="") as f:
                rows = list(csv.DictReader(f))
        _PHASE_PROFILES[fmt] = rows
    return _PHASE_PROFILES[fmt]


def load_dismissal_baseline() -> dict:
    """Population dismissal base rates, memoised. Keyed by (pace_spin, batter_hand)
    -> {how_out: base_share_pct}. Absent CSV -> empty dict (report omits the index)."""
    global _DISMISSAL_BASELINE
    if _DISMISSAL_BASELINE is None:
        _DISMISSAL_BASELINE = {}
        if os.path.exists(_DISMISSAL_BASELINE_CSV):
            with open(_DISMISSAL_BASELINE_CSV, encoding="utf-8", newline="") as f:
                for row in csv.DictReader(f):
                    key = (row["pace_spin"], row["batter_hand"])
                    _DISMISSAL_BASELINE.setdefault(key, {})[row["how_out"]] = _safe_float(row["share"])
    return _DISMISSAL_BASELINE


def _dir_split(rows: list, col: str, thresh: float = 0.2) -> dict | None:
    """In/out split for a signed movement column (drift_n = swing, turn_n = seam).
    Movement is stored *absolute* (physical side), so a ball moves INTO the batter
    when (mov>0 & RHB) or (mov<0 & LHB) — calibrated against the real lateral shift.
    Ignores negligible movement (|mov| < thresh degrees)."""
    inn = out = 0
    for r in rows:
        v = r.get(col)
        if v is None or abs(v) < thresh:
            continue
        is_in = (v > 0) != r["is_lhb"]
        inn += is_in
        out += not is_in
    tot = inn + out
    if not tot:
        return None
    return {"in_pct": inn / tot * 100, "out_pct": out / tot * 100, "n": tot}


def _label_dir_split(rows: list, key: str) -> dict | None:
    """In/out(away) split from a batter-relative direction LABEL field (`swing_dir` or
    `seam_dir`, each 'in' / 'out'|'away' / 'straight' / None). Preferred over `_dir_split`:
    the coder's label already excludes non-moving balls and handles handedness, so the split
    isn't diluted or mis-signed. Returns in_pct/out_pct over balls that actually moved."""
    inn = sum(1 for r in rows if r.get(key) == "in")
    out = sum(1 for r in rows if r.get(key) in ("out", "away"))
    tot = inn + out
    if not tot:
        return None
    return {"in_pct": inn / tot * 100, "out_pct": out / tot * 100, "n": tot}


def _turn_physical_split(rows: list) -> dict | None:
    """PHYSICAL turn split (off-break vs leg-break), hand-independent. Off-spin turns 'in' to
    a RHB but 'away' from a LHB — the same physical off-break — so a batter-relative split reads
    a false 'both ways' across hands. off-break = in-to-RHB / away-from-LHB. Returns off_pct/
    leg_pct over balls that actually turned; 'genuine two-way' only if both are materially high."""
    off = leg = 0
    for r in rows:
        sd, lhb = r.get("seam_dir"), r.get("is_lhb")
        if sd == "in":
            leg += 1 if lhb else 0
            off += 0 if lhb else 1
        elif sd in ("out", "away"):
            off += 1 if lhb else 0
            leg += 0 if lhb else 1
    tot = off + leg
    if not tot:
        return None
    return {"off_pct": off / tot * 100, "leg_pct": leg / tot * 100, "n": tot}


def _swing_age_split(rows: list, new_max: int = 25, old_min: int = 40) -> dict:
    """Swing direction by ball age, from the coder swing label (`swing_dir`, batter-relative),
    using simple over bands: new ball = overs <= new_max, old ball = overs >= old_min. The
    label (In/No/Out Swing) is cleaner than a raw-degree gate — the coder has already excluded
    non-swinging balls, so the phase directions aren't diluted by near-straight deliveries.
    Purpose: a bowler whose direction flips with ball age (new-ball out-swing that reverses in
    when old) reads as 'both ways' in aggregate — this separates the phases so the report can
    say so. (Simple bands: overs after a 2nd new ball still count as 'old' — a known approx.)"""
    def tally(sel):
        inn = sum(1 for r in sel if r.get("swing_dir") == "in")
        out = sum(1 for r in sel if r.get("swing_dir") == "out")
        tot = inn + out
        return {"in_pct": inn / tot * 100, "out_pct": out / tot * 100, "n": tot} if tot else None
    new = [r for r in rows if r.get("over_n") is not None and r["over_n"] <= new_max]
    old = [r for r in rows if r.get("over_n") is not None and r["over_n"] >= old_min]
    return {"new": tally(new), "old": tally(old)}


def process_rows(rows: list) -> list:
    """Enrich raw string-valued rows with parsed numeric and boolean fields."""
    for r in rows:
        r["is_legal"]  = r.get("legal_ball") in ("1", "True", "true")
        r["is_wicket"] = r.get("bowler_dismissal") in ("1", "True", "true")
        r["is_lhb"]    = "left" in (r.get("striker_hand") or "").lower()
        _hov = _HAND_OVERRIDE.get(str(r.get("striker_id", "")))   # correct known warehouse hand errors
        if _hov:
            r["is_lhb"] = (_hov == "Left")
        _spd = _safe_float(r.get("ball_speed"))
        r["ball_speed_n"]   = _spd if (_spd is not None and 60.0 <= _spd <= 170.0) else None
        r["pitch_length_n"] = _safe_float(r.get("pitch_length"))
        r["pitch_line_n"]   = _safe_float(r.get("pitch_line"))
        r["bat_score_n"]    = _safe_float(r.get("bat_score")) or 0.0
        r["wide_runs_n"]    = _safe_float(r.get("wide_runs")) or 0.0
        r["noball_runs_n"]  = _safe_float(r.get("noball_runs")) or 0.0
        _sp = str(r.get("bowler_spell", "")).strip()
        r["spell_group"] = (
            "Spell 1" if _sp == "1" else
            "Spell 2" if _sp == "2" else
            "Spell 3" if _sp == "3" else
            "Spell 4" if _sp == "4" else "Spell 5+"
        )
        _inn = str(r.get("match_innings", "")).strip()
        r["innings_group"] = "1st Innings" if _inn in ("1", "2") else "2nd Innings" if _inn in ("3", "4") else None
        r["match_day_n"] = int(r["match_day"]) if str(r.get("match_day", "")).strip().isdigit() else None
        r["bat_pos_n"]   = int(r["striker_batting_position"]) if str(r.get("striker_batting_position", "")).strip().isdigit() else None
        _otw = r.get("over_the_wicket")
        r["is_round"] = (False if _otw in ("True", "1", "true") else True) if _otw in ("True", "1", "true", "False", "0", "false") else None
        r["is_variation"] = r.get("bowler_variation") in ("1", "True", "true")
        _sq = _SHOT_QUALITY_MAP.get(str(r.get("shot_quality_id", "")).strip())
        r["shot_quality"]  = _sq
        r["has_shot_q"]    = _sq is not None
        r["is_beaten"]     = _sq in _BEATEN_QUALITIES
        r["is_false_shot"] = _sq in _FALSE_SHOT_QUALITIES
        r["turn_n"]  = _safe_float(r.get("movement_off_pitch"))
        r["drift_n"] = _safe_float(r.get("movement_in_air"))
        # Coder swing/seam group labels (lookups 2827/2828) — already BATTER-RELATIVE
        # (verified: In Swing = into the batter for both hands), so no sign flip needed.
        # Pace: swing 100 In/200 No/300 Out, seam 100 In/200 No/300 Away.
        # Spin: drift 400 In/500 No/600 Away, turn 400 In/500 No/600 Away.
        r["swing_dir"] = _SWING_DIR.get(str(r.get("movement_in_air_group_swing_id", "")).strip())
        r["seam_dir"]  = _SEAM_DIR.get(str(r.get("movement_off_pitch_group_seam_id", "")).strip())
        r["release_line_n"] = _safe_float(r.get("release_line_unmirrored"))  # mm, absolute (over/round flip sign)
        _rh = _safe_float(r.get("release_height"))                            # mm above ground; clip garbage
        r["release_height_n"] = _rh if (_rh is not None and 1500 <= _rh <= 2400) else None
        r["bounce_n"] = _safe_float(r.get("bounce_angle_delta"))              # bounce angle change
        r["how_out"] = _HOW_OUT_MAP.get(str(r.get("how_out_id", "")).strip()) if r.get("bowler_dismissal") in ("1", "True", "true") else None
        # Fairplay video: extension-less blob stem for this delivery (cheap, pure string).
        # Resolve to a playable URL lazily (HEAD probe) only when a playlist is built.
        r["clip_stem"] = _clip_stem(r.get("season"), r.get("gender_id"),
                                    r.get("match_length_id"), r.get("match_id"),
                                    r.get("video_file_name"))
        ln = r["pitch_line_n"]
        r["pitch_line_m"] = -ln / 1000 if ln is not None else None
        asl = _safe_float(r.get("at_stumps_line"))
        r["at_stumps_line_m"] = -asl / 1000 if asl is not None else None
        ash = _safe_float(r.get("at_stumps_height"))
        r["at_stumps_height_m"] = ash / 1000 if ash is not None else None
        mm = r["pitch_length_n"]
        r["pitch_length_m"] = mm / 1000 if mm is not None else None
        if mm is None:
            r["pitch_length_group_m"] = None
        else:
            m = mm / 1000
            if m < 0:
                r["pitch_length_group_m"] = "<0m"
            elif m >= 14:
                r["pitch_length_group_m"] = "14m+"
            else:
                b = int(m)
                r["pitch_length_group_m"] = f"{b}-{b+1}m"
        r["hit_x_n"]   = _safe_float(r.get("hit_to_x_physical"))
        r["hit_y_n"]   = _safe_float(r.get("hit_to_y_physical"))
        r["hit_len_n"] = _safe_float(r.get("hit_to_length"))
        r["hit_ang_n"] = _safe_float(r.get("hit_to_angle"))
        r["over_n"] = int(r["over"]) if str(r.get("over", "")).strip().isdigit() else None
        _stroke = r.get("stroke")
        _stroke = _stroke.strip() if isinstance(_stroke, str) and _stroke not in ("None", "") else None
        r["stroke_txt"]    = _stroke if _stroke and _stroke != "Unknown" else None
        r["has_stroke"]    = r["stroke_txt"] is not None
        r["stroke_family"] = _STROKE_FAMILY.get(_stroke) if _stroke else None
    # the spell from cricket_core.spells.assign: the column where it is numbered, derived from the
    # over gaps where an innings carries one number throughout (12-12-2026: 33 of Matt Henry's 60
    # Test innings, 2021 to 2025, put two thirds of his balls in "Spell 1")
    from cricket_core import spells
    spells.assign(rows)
    for r in rows:
        n = r.get("spell_n")
        if n:
            r["spell_group"] = f"Spell {n}" if n <= 4 else "Spell 5+"
    return rows


def _len_stats(rows: list) -> dict | None:
    """Length approach for a subset: median length + full% / short% (and n).
    Clamps to plausible metres to dodge the negative-length garbage."""
    ls = [r["pitch_length_m"] for r in rows
          if r.get("is_legal") and r.get("pitch_length_m") is not None and -1.0 <= r["pitch_length_m"] <= 16.0]
    if len(ls) < 20:
        return None
    n = len(ls)
    return {
        "n": n,
        "median": statistics.median(ls),
        "full_pct": sum(1 for x in ls if x < 4.0) / n * 100,     # pitched up (yorker/full)
        "short_pct": sum(1 for x in ls if x >= 10.0) / n * 100,  # banged in (short/bouncer)
    }


def build_line_zones(hand: str = "All") -> list:
    """Stump-based line zones (each off-side band ≈ one stump width): 4th / 5th /
    6th / wide-of-6th stump.  Coordinate boundaries in metres from middle stump.

    The DB line is *batter-relative* (off side is the same sign for LHB and RHB —
    verified against caught-behind edges), so the SAME zones apply to both hands:
    off side is negative, leg side positive.  No LHB mirroring.
    """
    s = 0.1143  # ≈ half the wicket width — one "stump" out from middle
    return [
        (-PITCH_HW, -4 * s,   "Wide of 6th"),
        (-4 * s,    -3 * s,   "6th stump"),
        (-3 * s,    -2 * s,   "5th stump"),
        (-2 * s,    -s,       "4th stump"),
        (-s,         s,       "Stumps"),
        ( s,      PITCH_HW,   "Down leg"),
    ]


def _mean(vals):
    return statistics.mean(vals) if vals else None


def _hit_side(r) -> str | None:
    """Where a scoring shot went: 'off' / 'leg' / 'straight' (down-ground V).
    hit_to_angle is BATTER-RELATIVE (0 = straight, +ve = the batter's off side for either
    hand — DATAWAREHOUSE.md, verified on coded strokes 30-09-2026), so it is read as-is.
    Only the fallback, hit_x (absolute: +ve = a RHB's off), is mirrored for a left-hander.
    'straight' = the down-the-ground V only (|angle| ≤ 22.5°); balls behind square keep
    their off/leg side. A zero length is "no placement recorded" (angle 0 too) and is
    skipped, not read as straight."""
    ha = r.get("hit_ang_n")
    if ha is not None and r.get("hit_len_n") == 0:
        ha = None
    if ha is not None:
        if abs(ha) <= 22.5:
            return "straight"
        return "off" if ha > 0 else "leg"
    hx = r.get("hit_x_n")
    if hx is not None:
        return "off" if ((hx > 0) != r["is_lhb"]) else "leg"
    return None


def _scoring_profile(rows: list) -> dict | None:
    """Runs breakdown for a set of legal deliveries — how the batter scores off this
    bowler: put away (boundaries) vs milked (1s/2s), off/leg/straight direction, and
    a shot-type family table (tracked subset only).  Returns None on thin data."""
    legal = [r for r in rows if r.get("is_legal")]
    n_legal = len(legal)
    runs_total = sum((r.get("bat_score_n") or 0.0) for r in legal)
    if n_legal < 50 or runs_total <= 0:
        return None

    scoring = [r for r in legal if (r.get("bat_score_n") or 0.0) > 0]
    bdry = [r for r in scoring if r["bat_score_n"] in (4.0, 6.0)]
    bdry_runs = sum(r["bat_score_n"] for r in bdry)
    n_bdry = len(bdry)

    # Direction of runs (off / leg / straight) + boundary counts by direction
    dir_runs = {"off": 0.0, "leg": 0.0, "straight": 0.0}
    dir_bdry = {"off": 0, "leg": 0, "straight": 0}
    dir_known = 0.0
    for r in scoring:
        side = _hit_side(r)
        if side is None:
            continue
        dir_runs[side] += r["bat_score_n"]
        dir_known += r["bat_score_n"]
        if r["bat_score_n"] in (4.0, 6.0):
            dir_bdry[side] += 1
    dir_pct = ({k: v / dir_known * 100 for k, v in dir_runs.items()} if dir_known else None)

    # Shot-type families (tracked subset)
    fam = defaultdict(lambda: {"balls": 0, "runs": 0.0, "bdry": 0})
    for r in scoring:
        f = r.get("stroke_family")
        if not f:
            continue
        fam[f]["balls"] += 1
        fam[f]["runs"] += r["bat_score_n"]
        if r["bat_score_n"] in (4.0, 6.0):
            fam[f]["bdry"] += 1
    fam_runs_tot = sum(v["runs"] for v in fam.values()) or 1.0
    families = sorted(
        ({"name": k, "balls": v["balls"], "runs": v["runs"], "bdry": v["bdry"],
          "rpb": v["runs"] / v["balls"], "runs_pct": v["runs"] / fam_runs_tot * 100}
         for k, v in fam.items() if v["balls"] >= 5),
        key=lambda d: -d["runs"],
    )
    n_stroke = sum(1 for r in scoring if r.get("has_stroke"))

    return {
        "n_legal": n_legal,
        "runs_total": runs_total,
        "n_scoring": len(scoring),
        "n_bdry": n_bdry,
        "bdry_runs": bdry_runs,
        "bdry_pct": bdry_runs / runs_total * 100,          # % of runs in boundaries (put away)
        "milked_pct": (runs_total - bdry_runs) / runs_total * 100,  # % in 1s/2s (milked)
        "balls_per_bdry": (n_legal / n_bdry) if n_bdry else None,
        "dir_pct": dir_pct,                                 # {off, leg, straight} % of runs
        "dir_bdry": dir_bdry,                               # boundary counts by direction
        "dir_n": dir_known,
        "families": families,
        "stroke_cov": n_stroke / len(scoring) * 100 if scoring else 0.0,
        "n_stroke": n_stroke,
    }


def _mode_stats(rows: list, line_zones: list) -> dict | None:
    """Line / length / threat summary for one delivery mode (over or round)."""
    n = len(rows)
    if n == 0:
        return None
    runs = sum((r.get("bat_score_n") or 0.0) + (r.get("wide_runs_n") or 0.0)
               + (r.get("noball_runs_n") or 0.0) for r in rows)
    wkts = sum(1 for r in rows if r.get("is_wicket"))
    lines = [r["pitch_line_m"] for r in rows if r.get("pitch_line_m") is not None]
    med_line = statistics.median(lines) if lines else None
    zc = Counter()
    for r in rows:
        x = r.get("pitch_line_m")
        if x is None:
            continue
        z = next((lbl for a, b, lbl in line_zones if a <= x < b), None)
        if z:
            zc[z] += 1
    modal_zone = zc.most_common(1)[0][0] if zc else None
    ls = _len_stats(rows)
    bat_runs = sum((r.get("bat_score_n") or 0.0) for r in rows)
    bdry_runs = sum(r["bat_score_n"] for r in rows if (r.get("bat_score_n") or 0.0) in (4.0, 6.0))
    return {
        "balls": n, "runs": runs, "wkts": wkts,
        "econ": runs / (n / 6) if n else None,
        "sr": n / wkts if wkts else None,
        "med_line": med_line, "modal_zone": modal_zone,
        "med_len": ls["median"] if ls else None,
        "short_pct": ls["short_pct"] if ls else None,
        "bdry_pct": bdry_runs / bat_runs * 100 if bat_runs else None,
    }


_OR_MIN_STATS = 30    # balls needed before an angle's map/stats are worth reading
_OR_TACTIC_PCT = 15.0  # minority share above which the split is a genuine two-way tactic


def _over_round(df: list, line_zones: list) -> dict | None:
    """How the bowler changes between over and round the wicket for the current hand.
    The section is always shown (for layout consistency), but per-angle flags say
    whether each side has enough of a sample to read into, and `show` marks a genuine
    two-way tactic (both angles ≥15% & ≥50 balls) worth the full comparative narrative."""
    legal = [r for r in df if r.get("is_legal")]
    n = len(legal)
    if n < 100:
        return None
    over = [r for r in legal if r.get("is_round") is False]
    rnd  = [r for r in legal if r.get("is_round") is True]
    o_n, r_n = len(over), len(rnd)
    o_share = o_n / n * 100
    r_share = r_n / n * 100
    over_enough  = o_n >= _OR_MIN_STATS
    round_enough = r_n >= _OR_MIN_STATS
    show = min(o_n, r_n) >= 50 and min(o_share, r_share) >= _OR_TACTIC_PCT
    os_, rs_ = _mode_stats(over, line_zones), _mode_stats(rnd, line_zones)

    def _delta(key):
        if os_ and rs_ and os_[key] is not None and rs_[key] is not None:
            return rs_[key] - os_[key]   # round minus over
        return None

    return {
        "show": show,
        "over_n": o_n, "round_n": r_n,
        "over_share": o_share, "round_share": r_share,
        "over_enough": over_enough, "round_enough": round_enough,
        "over": os_, "round": rs_,
        "line_delta": _delta("med_line"),   # <0 = round is more to the off side
        "len_delta": _delta("med_len"),     # <0 = round is fuller
    }


# ── Ball classification (Plan A) ────────────────────────────────────────────────
# Collapse the 5 length zones → 4 natural bands and the 6 stump-line zones → 5
# regions, so a (band × region) 'ball type' has low enough cardinality that the
# modal type is a genuine stock ball.
_LEN_BAND = {
    "Yorker/Full": "Full", "Full": "Full",
    "Good Length": "Good length",
    "Back of Length": "Back of a length",
    "Short": "Short",
}
_LEN_ADJ = {
    "Full": "full", "Good length": "a good length",
    "Back of a length": "back of a length", "Short": "short",
}
# PITCHING line words. "On the stumps" read as hitting them and "down the leg side" as a ball going
# past the pads, so the two zones a ball pitches in line or outside leg say so (Tom, atq 12-12-2026)
_LINE_REGION = {
    "Wide of 6th": "wide outside off", "6th stump": "outside off",
    "5th stump": "outside off", "4th stump": "in the channel",
    "Stumps": "pitching in line", "Down leg": "pitching outside leg",
}
_STUMP_HALF = 0.1143   # half the wicket width (m)
_BAIL_H = 0.71         # top of the stumps (m)


def _zone_lbl(x: float, zones: list):
    return next((lbl for a, b, lbl in zones if a <= x < b), None)


def _at_stumps_desc(asl_list: list, ash_list: list) -> dict | None:
    """Where a group of balls ends up at the stump face (batter-relative line +
    height).  Line: off = negative."""
    if not asl_list:
        return None
    masl = statistics.median(asl_list)
    if masl < -0.16:
        line = "outside off"
    elif masl < -0.03:
        line = "off stump"
    elif masl <= _STUMP_HALF:
        line = "the stumps"
    else:
        line = "leg"
    mash = statistics.median(ash_list) if ash_list else None
    if mash is None:
        height = None
    elif mash > _BAIL_H + 0.15:
        height = "over"
    elif mash >= 0.40:
        height = "top"
    else:
        height = "base"
    return {"line": line, "height": height, "masl": masl, "mash": mash}


def classify_balls(df: list, is_pace: bool, is_spin: bool) -> dict | None:
    """Bucket each delivery into a (length band × line region) 'ball type', enriched
    with where it ends up at the stumps and which way it moves off the pitch.  Returns
    a frequency-ranked list so the modal type is the genuine stock ball."""
    style_len = LENGTH_ZONES_PACE if is_pace else LENGTH_ZONES_SPIN
    line_zones = build_line_zones("All")   # zone boundaries are hand-agnostic
    legal = [r for r in df if r.get("is_legal")]
    if len(legal) < 100:
        return None

    agg: dict = {}
    for r in legal:
        L, X = r.get("pitch_length_m"), r.get("pitch_line_m")
        if L is None or X is None:
            continue
        band = _LEN_BAND.get(_zone_lbl(L, style_len) or "")
        region = _LINE_REGION.get(_zone_lbl(X, line_zones) or "")
        if not band or not region:
            continue
        r["ball_type"] = (band, region)   # tag the row so playlists can pull the stock ball
        a = agg.setdefault((band, region), {
            "balls": 0, "runs": 0.0, "wkts": 0, "false": 0, "shot_n": 0,
            "asl": [], "ash": [], "mv_in": 0, "mv_out": 0, "mv_n": 0,
            "mv_off": 0, "mv_leg": 0,   # PHYSICAL turn (off-break/leg-break), hand-independent
            "sm_sum": 0.0, "sm_cnt": 0, "sw_in": 0, "sw_out": 0, "sw_n": 0,
            "sw_sum": 0.0, "sw_cnt": 0,
        })
        a["balls"] += 1
        a["runs"] += ((r.get("bat_score_n") or 0.0) + (r.get("wide_runs_n") or 0.0)
                      + (r.get("noball_runs_n") or 0.0))
        if r.get("is_wicket"):
            a["wkts"] += 1
        if r.get("has_shot_q"):
            a["shot_n"] += 1
            if r.get("is_false_shot"):
                a["false"] += 1
        # Untracked at the stumps is (line 0, height -1 mm), not None — without the height test every
        # untracked ball joined the medians as a ball at the base of middle stump.
        asl, ash = r.get("at_stumps_line_m"), r.get("at_stumps_height_m")
        if asl is not None and ash is not None and ash > 0:
            a["asl"].append(asl)
            a["ash"].append(ash)
        # Magnitude from the raw degrees; DIRECTION from the coder label (batter-relative,
        # already hand-adjusted) — cleaner than a raw-sign + 0.3° gate.
        seam = r.get("turn_n")   # movement_off_pitch = seam (pace) / turn (spin)
        if seam is not None:
            a["sm_sum"] += abs(seam)
            a["sm_cnt"] += 1
        # batter-relative (in/away) for per-hand views; PHYSICAL break for the combined view —
        # off-spin turns "in" to a RHB but "away" from a LHB (same physical off-break), so the
        # batter-relative count reads "both ways" across hands. off-break = in-to-RHB / away-from-LHB.
        _lhb = r.get("is_lhb")
        if r.get("seam_dir") == "in":
            a["mv_in"] += 1; a["mv_n"] += 1
            a["mv_leg" if _lhb else "mv_off"] += 1
        elif r.get("seam_dir") == "away":
            a["mv_out"] += 1; a["mv_n"] += 1
            a["mv_off" if _lhb else "mv_leg"] += 1
        swing = r.get("drift_n")   # movement_in_air = swing (pace) / drift (spin)
        if swing is not None:
            a["sw_sum"] += abs(swing)
            a["sw_cnt"] += 1
        if r.get("swing_dir") == "in":
            a["sw_in"] += 1; a["sw_n"] += 1
        elif r.get("swing_dir") == "out":
            a["sw_out"] += 1; a["sw_n"] += 1

    classified = sum(a["balls"] for a in agg.values())
    if classified < 100:
        return None

    types = []
    for (band, region), a in agg.items():
        b = a["balls"]
        types.append({
            "band": band, "region": region,
            "phrase": f"{_LEN_ADJ.get(band, band.lower())} {region}",
            "balls": b, "pct": b / classified * 100,
            "econ": a["runs"] / (b / 6) if b else None,
            "wkts": a["wkts"],
            "wkt_rate": a["wkts"] / b * 100 if b else 0.0,
            "beaten_pct": a["false"] / a["shot_n"] * 100 if a["shot_n"] >= 15 else None,
            "at_stumps": _at_stumps_desc(a["asl"], a["ash"]),
            "mv_in_pct": a["mv_in"] / a["mv_n"] * 100 if a["mv_n"] else None,
            "mv_n": a["mv_n"],
            # physical off-break share (hand-independent) — for describing spin turn in a
            # combined view without the batter-relative "both ways" artefact.
            "mv_offbreak_pct": (a["mv_off"] / (a["mv_off"] + a["mv_leg"]) * 100
                                if (a["mv_off"] + a["mv_leg"]) else None),
            # swing (in-air) vs seam (off-pitch): mean |magnitude| + in%/n for each, so
            # the report can name whichever is material (a swing bowler reads "swinging").
            "seam_mag": a["sm_sum"] / a["sm_cnt"] if a["sm_cnt"] else None,
            "swing_mag": a["sw_sum"] / a["sw_cnt"] if a["sw_cnt"] else None,
            "sw_in_pct": a["sw_in"] / a["sw_n"] * 100 if a["sw_n"] else None,
            "sw_n": a["sw_n"],
        })
    types.sort(key=lambda t: -t["balls"])
    return {"types": types, "n": classified, "stock": types[0] if types else None}


# ── Sequencing (Plan B, stages B1–B2) ───────────────────────────────────────────
def _sequencing(df: list) -> dict | None:
    """B1 repeatability (how tightly he lands the ball) + B2 over-shape (how length
    changes across the six balls of an over)."""
    legal = [r for r in df if r.get("is_legal")]
    if len(legal) < 200:
        return None

    lens = [r["pitch_length_m"] for r in legal
            if r.get("pitch_length_m") is not None and 0.0 <= r["pitch_length_m"] <= 15.0]
    lines = [r["pitch_line_m"] for r in legal
             if r.get("pitch_line_m") is not None and abs(r["pitch_line_m"]) <= 2.0]
    length_sd = statistics.pstdev(lens) if len(lens) > 20 else None
    line_sd = statistics.pstdev(lines) if len(lines) > 20 else None

    # B2 — aggregate by ball-in-over position (1..6)
    pos_agg: dict = defaultdict(lambda: {"balls": 0, "lens": [], "short": 0, "wkts": 0,
                                         "runs": 0.0, "crease": []})
    for r in legal:
        p = str(r.get("ball_in_over", "")).strip()
        if not p.isdigit():
            continue
        pp = int(p)
        if pp < 1 or pp > 6:
            continue
        b = pos_agg[pp]
        b["balls"] += 1
        L = r.get("pitch_length_m")
        if L is not None and 0.0 <= L <= 15.0:
            b["lens"].append(L)
            if L >= 10.0:
                b["short"] += 1
        if r.get("is_wicket"):
            b["wkts"] += 1
        b["runs"] += ((r.get("bat_score_n") or 0.0) + (r.get("wide_runs_n") or 0.0)
                      + (r.get("noball_runs_n") or 0.0))
        rl = r.get("release_line_n")
        if rl is not None and abs(rl) <= 1500:
            b["crease"].append(abs(rl) / 10.0)
    over_shape = []
    for pp in range(1, 7):
        b = pos_agg.get(pp)
        if not b or b["balls"] < 30:
            continue
        over_shape.append({
            "pos": pp, "balls": b["balls"],
            "med_len": statistics.median(b["lens"]) if b["lens"] else None,
            "short_pct": b["short"] / b["balls"] * 100,
            "econ": b["runs"] / (b["balls"] / 6),
            "wkt_rate": b["wkts"] / b["balls"] * 100,
            "crease_cm": statistics.mean(b["crease"]) if len(b["crease"]) >= 20 else None,
        })

    return {"length_sd": length_sd, "line_sd": line_sd, "n": len(legal), "over_shape": over_shape}


def _crease_usage(raw: list) -> dict | None:
    """How the bowler uses the crease at release, from release_line_unmirrored (mm,
    absolute — over/round the wicket sit on opposite sides).  Within each angle the
    magnitude = distance from the middle stump (wide vs tight) and the SD = how much
    he moves around on the crease.  Career-wide (all batters)."""
    legal = [r for r in raw if r.get("is_legal") and r.get("release_line_n") is not None
             and r.get("is_round") is not None and abs(r["release_line_n"]) <= 1500]
    if len(legal) < 80:
        return None

    def _stats(rows):
        if len(rows) < 50:
            return None
        vals = [r["release_line_n"] for r in rows]
        dist = [abs(v) / 10.0 for v in vals]   # cm from middle stump, per ball
        n = len(rows)
        return {
            "n": n,
            "width_cm": abs(statistics.mean(vals)) / 10.0,   # avg distance from middle stump
            "sd_cm": statistics.pstdev(vals) / 10.0,          # spread on the crease
            # usage mix: how often he releases tight / standard / wide
            "tight_pct": sum(1 for d in dist if d < 45) / n * 100,
            "std_pct":   sum(1 for d in dist if 45 <= d <= 75) / n * 100,
            "wide_pct":  sum(1 for d in dist if d > 75) / n * 100,
        }

    over = _stats([r for r in legal if r["is_round"] is False])
    rnd = _stats([r for r in legal if r["is_round"] is True])
    if not over and not rnd:
        return None
    n_over = over["n"] if over else 0
    n_rnd = rnd["n"] if rnd else 0
    dominant = "over" if n_over >= n_rnd else "round"
    heights = [r["release_height_n"] for r in legal if r.get("release_height_n") is not None]

    # outcomes by crease band — how he goes when tight / standard / wide
    def _band(d):
        return "tight" if d < 45 else "standard" if d <= 75 else "wide"
    agg = {b: {"balls": 0, "runs": 0.0, "wkts": 0} for b in ("tight", "standard", "wide")}
    for r in legal:
        a = agg[_band(abs(r["release_line_n"]) / 10.0)]
        a["balls"] += 1
        a["runs"] += ((r.get("bat_score_n") or 0.0) + (r.get("wide_runs_n") or 0.0)
                      + (r.get("noball_runs_n") or 0.0))
        if r.get("is_wicket"):
            a["wkts"] += 1
    bands = {}
    for b, a in agg.items():
        if a["balls"] < 30:
            continue
        bands[b] = {
            "balls": a["balls"], "share": a["balls"] / len(legal) * 100,
            "econ": a["runs"] / (a["balls"] / 6),
            "wkts": a["wkts"],
            "avg": a["runs"] / a["wkts"] if a["wkts"] else None,
            "sr": a["balls"] / a["wkts"] if a["wkts"] else None,
        }

    return {"over": over, "round": rnd, "dominant": dominant, "n": len(legal),
            "over_share": n_over / len(legal) * 100, "round_share": n_rnd / len(legal) * 100,
            "height_cm": statistics.mean(heights) / 10.0 if heights else None,
            "n_height": len(heights), "bands": bands}


_FP_PEER = {"Right pace": "right-arm pace", "Left pace": "left-arm pace",
            "Right spin": "right-arm spin", "Left spin": "left-arm spin"}


def _pctl_of(value, pop) -> float | None:
    pop = [p for p in pop if p is not None]
    if not pop or value is None:
        return None
    return sum(1 for p in pop if p <= value) / len(pop) * 100


def _fingerprint(bowler_id: str, is_pace: bool, is_spin: bool, fmt: str = "Test",
                 recent_vals: dict = None) -> list:
    """Percentile 'fingerprint' — release/crease + movement + speed metrics, each with the
    peer distribution (its correctly-scoped group) and where this bowler sits.  Returns a
    list of card dicts: label, value (for the strip), values (peer distribution), pctl,
    invert (True -> lower value plots to the right), disp (formatted), peer (human label).
    `recent_vals` {label: last-3yr value} adds a `recent` value + `pctl_recent` to matching
    cards for the recency overlay."""
    bid = str(bowler_id)
    recent_vals = dict(recent_vals or {})          # local copy — we add the crease recents below
    cards = []

    def _num(r, k):
        try:
            return float(r.get(k))
        except (TypeError, ValueError):
            return None

    # ── speed (pace only) — no precomputed pctl, so rank mean_kph among pace bowlers ──
    if is_pace:
        sp = load_speed_profiles(fmt); srow = sp.get(bid)
        if srow:
            v = _num(srow, "mean_kph")
            peers = [_num(r, "mean_kph") for r in sp.values()
                     if (r.get("bowler_type_simple") in _PACE_TYPES)]
            peers = [x for x in peers if x]
            if v is not None and len(peers) >= 8:
                cards.append({"label": "Pace", "value": v, "values": peers,
                              "pctl": _pctl_of(v, peers), "invert": False,
                              "disp": f"{v:.0f} kph", "peer": "pace bowlers"})

    # ── crease / release (hand × pace/spin peer group) ──
    cr = load_crease_profiles(fmt); crow = cr.get(bid)
    if crow:
        # crease recency comes from the reference CSV (referencebuilder computes it in the career
        # dominant angle, confound-free + on the same cm scale) — not from recent_fingerprint_vals.
        for _lbl, _c3 in (("Crease width", "width_cm_3y"), ("Crease variation", "var_cm_3y")):
            _rv = _num(crow, _c3)
            if _rv is not None:
                recent_vals[_lbl] = _rv
        pg = crow.get("peer_group")
        peers_rows = [r for r in cr.values() if r.get("peer_group") == pg]
        plabel = _FP_PEER.get(pg, pg or "")
        for col, pcol, label, invert, disp in [
            ("release_height_cm", "height_pctl", "Release height", False, lambda v: f"{v / 100:.2f} m"),
            ("width_cm", "width_pctl", "Crease width", False, lambda v: f"{v:.0f} cm"),
            ("var_cm", "var_pctl", "Crease variation", False, lambda v: f"±{v:.0f} cm"),
        ]:
            v = _num(crow, col)
            vals = [_num(r, col) for r in peers_rows]
            vals = [x for x in vals if x is not None]
            pc = _num(crow, pcol)
            if v is not None and len(vals) >= 8:
                cards.append({"label": label, "value": v, "values": vals, "pctl": pc,
                              "invert": invert, "disp": disp(v), "peer": plabel})

    # ── movement (pace/spin peer group) ──
    mv = load_movement_profiles(fmt); mrow = mv.get(bid)
    if mrow:
        ps = mrow.get("pace_spin")
        peers_rows = [r for r in mv.values() if r.get("pace_spin") == ps]
        # Bounce = height at the stumps above the usual for the length the ball pitched, in cm
        # (negative = keeps lower than usual). Higher = bouncier, so no invert.
        for col, pcol, ncol, pace_lbl, spin_lbl, disp in [
            ("avg_seam", "seam_pctl", "n_seam", "Seam", "Turn", lambda v: f"{v:.1f}°"),
            ("avg_swing", "swing_pctl", "n_swing", "Swing", "Drift", lambda v: f"{v:.1f}°"),
            ("bounce_above_cm", "bounce_above_pctl", "n_bounce_above", "Bounce", "Bounce",
             lambda v: f"{v:+.1f} cm"),
        ]:
            v = _num(mrow, col)
            if v is None or (_num(mrow, ncol) or 0) < 40:
                continue
            vals = [_num(r, col) for r in peers_rows]
            vals = [x for x in vals if x is not None]
            if len(vals) >= 8:
                cards.append({"label": spin_lbl if is_spin else pace_lbl, "value": v, "values": vals,
                              "pctl": _num(mrow, pcol), "invert": False,
                              "disp": disp(v), "peer": f"{ps} bowlers"})

    # ── length repeatability (pace/spin) — lower SD = tighter, so invert ──
    rp = load_repeatability_profiles(fmt); rrow = rp.get(bid)
    if rrow:
        ps = rrow.get("pace_spin")
        v = _num(rrow, "length_sd")
        vals = [_num(r, "length_sd") for r in rp.values() if r.get("pace_spin") == ps]
        vals = [x for x in vals if x is not None]
        pc = _num(rrow, "length_sd_pctl")
        if v is not None and len(vals) >= 8:
            cards.append({"label": "Repeatability", "value": v, "values": vals,
                          "pctl": (100 - pc) if pc is not None else None, "invert": True,
                          "disp": f"±{v:.1f} m", "peer": f"{ps} bowlers"})

    # recency overlay: attach a recent value + its percentile, on the SAME convention as the card's
    # career pctl (invert cards read lower raw value = higher percentile, e.g. repeatability).
    for c in cards:
        rv = recent_vals.get(c["label"])
        if rv is not None:
            raw_p = _pctl_of(rv, c["values"])
            c["recent"] = rv
            c["pctl_recent"] = (100 - raw_p) if c.get("invert") and raw_p is not None else raw_p
    return cards


def recent_fingerprint_vals(raw: list, is_spin: bool, years: int = 3) -> dict:
    """{fingerprint-card-label: last-`years`-year value} computed over ALL deliveries with the SAME
    rule referencebuilder uses for the career column, so career vs recent compare on one axis. Keys
    match `_fingerprint` card labels. Crease width/variation are deliberately excluded — their
    `release_line_unmirrored` source flips sign for round-the-wicket, so an over/round mix change
    fakes a shift; bounce/movement/speed/length/height are angle-safe."""
    import datetime as _dt
    import statistics as _st
    cut = (_dt.date.today() - _dt.timedelta(days=int(365.25 * years))).isoformat()
    rec = [r for r in raw if r.get("is_legal") and (r.get("match_date") or "") >= cut]

    def rmean(vals, floor):
        vals = [v for v in vals if v is not None]
        return _mean(vals) if len(vals) >= floor else None

    length = [r["pitch_length_m"] for r in rec
              if r.get("pitch_length_m") is not None and 2.0 <= r["pitch_length_m"] <= 11.0]
    height = [r["release_height_n"] for r in rec if r.get("release_height_n") is not None]
    return {
        "Pace": rmean([r.get("ball_speed_n") for r in rec], 60),
        ("Turn" if is_spin else "Seam"): rmean([abs(r["turn_n"]) for r in rec if r.get("turn_n") is not None], 40),
        ("Drift" if is_spin else "Swing"): rmean([abs(r["drift_n"]) for r in rec if r.get("drift_n") is not None], 40),
        # No recent "Bounce": the career card is height above the usual for the length (cm), and
        # that needs referencebuilder's per-length baseline. A mean of bounce_angle_delta (degrees,
        # opposite direction) on the same strip would mark the wrong place.
        "Repeatability": (_st.pstdev(length) if len(length) >= 40 else None),
        "Release height": (_mean(height) / 10.0) if len(height) >= 40 else None,
    }


def _build_overs(rows: list) -> list:
    """Group legal deliveries into overs (match × innings × over), each sorted by
    ball-in-over, so consecutive balls in a sequence are genuinely consecutive."""
    overs: dict = defaultdict(list)
    for r in rows:
        if not r.get("is_legal"):
            continue
        bio = str(r.get("ball_in_over", "")).strip()
        if not bio.isdigit():
            continue
        overs[(r.get("match_id"), r.get("match_innings"), r.get("over"))].append((int(bio), r))
    seqs = []
    for balls in overs.values():
        balls.sort(key=lambda x: x[0])
        seqs.append([r for _, r in balls])
    return seqs


def _sequencing_patterns(raw: list, is_pace: bool, is_spin: bool) -> dict | None:
    """B3 ball-to-ball setups + B4 wicket set-ups, over consecutive deliveries within
    an over (career-wide, all batters — an over is bowled to whoever is on strike)."""
    overs = _build_overs(raw)
    if not overs:
        return None
    SHORT, FULL = 10.0, 7.0   # metres: banged in vs pitched up
    DL = 1.0                  # length delta (m) to count 'fuller'/'shorter'
    DX = 0.10                 # line delta (m) to count 'straighter'/'wider'

    n_pairs = after_short_n = after_short_fuller = 0
    after_bdry_n = after_bdry_shorter = after_bdry_straighter = 0
    wk_total = wk_with_prev = wk_fuller = wk_shorter = wk_straighter = wk_wider = wk_first = 0

    for seq in overs:
        for i, cur in enumerate(seq):
            prev = seq[i - 1] if i > 0 else None
            pL = prev.get("pitch_length_m") if prev else None
            pX = prev.get("pitch_line_m") if prev else None
            cL = cur.get("pitch_length_m")
            cX = cur.get("pitch_line_m")

            # both lengths measured: an untracked ball carries -20 m, which read as "pitched up" after
            # a short ball and as "fuller" on a wicket ball until 12-12-2026
            if prev is not None and is_tracked_length(pL) and is_tracked_length(cL):
                n_pairs += 1
                if pL >= SHORT:
                    after_short_n += 1
                    if cL < FULL:
                        after_short_fuller += 1
                if (prev.get("bat_score_n") or 0.0) in (4.0, 6.0):
                    after_bdry_n += 1
                    if cL - pL >= DL:
                        after_bdry_shorter += 1
                    if pX is not None and cX is not None and abs(cX) <= abs(pX) - DX:
                        after_bdry_straighter += 1

            if cur.get("is_wicket"):
                wk_total += 1
                if prev is None:
                    wk_first += 1
                elif is_tracked_length(pL) and is_tracked_length(cL):
                    wk_with_prev += 1
                    if cL - pL <= -DL:
                        wk_fuller += 1
                    elif cL - pL >= DL:
                        wk_shorter += 1
                    if pX is not None and cX is not None:
                        if abs(cX) <= abs(pX) - DX:
                            wk_straighter += 1
                        elif abs(cX) >= abs(pX) + DX:
                            wk_wider += 1

    def _pct(a, b):
        return a / b * 100 if b else None

    return {
        "n_pairs": n_pairs,
        "after_short_n": after_short_n,
        "after_short_fuller_pct": _pct(after_short_fuller, after_short_n),
        "after_bdry_n": after_bdry_n,
        "after_bdry_shorter_pct": _pct(after_bdry_shorter, after_bdry_n),
        "after_bdry_straighter_pct": _pct(after_bdry_straighter, after_bdry_n),
        "wk_total": wk_total, "wk_with_prev": wk_with_prev, "wk_first": wk_first,
        "wk_fuller_pct": _pct(wk_fuller, wk_with_prev),
        "wk_shorter_pct": _pct(wk_shorter, wk_with_prev),
        "wk_straighter_pct": _pct(wk_straighter, wk_with_prev),
        "wk_wider_pct": _pct(wk_wider, wk_with_prev),
    }


def _form_stats(rows: list) -> dict:
    """Comparable headline block for a subset of deliveries (used by recent-form and
    match-ups): balls, wkts, econ, bowling avg, SR, false-shot %, median length, speed."""
    legal = [r for r in rows if r.get("is_legal")]
    nb = len(legal)
    wk = sum(1 for r in rows if r.get("is_wicket"))
    runs = int(sum((r.get("bat_score_n") or 0) + (r.get("wide_runs_n") or 0)
                   + (r.get("noball_runs_n") or 0) for r in legal))
    spd = [r["ball_speed_n"] for r in legal if r.get("ball_speed_n") is not None]
    lens = [r["pitch_length_m"] for r in legal
            if r.get("pitch_length_m") is not None and -1.0 <= r["pitch_length_m"] <= 16.0]
    tracked = [r for r in legal if r.get("has_shot_q")]
    false = sum(1 for r in tracked if r.get("is_false_shot"))
    return {
        "balls": nb, "wkts": wk, "runs": runs,
        "econ": runs / (nb / 6) if nb else None,
        "avg": runs / wk if wk else None,
        "sr": nb / wk if wk else None,
        "false_pct": false / len(tracked) * 100 if tracked else None,
        "length": statistics.median(lens) if lens else None,
        "speed": _mean(spd),
    }


def _recent_form(raw: list, n_matches: int = 5) -> dict | None:
    """Last `n_matches` Tests vs whole career — is he bowling better/worse right now than
    his baseline? Keyed on distinct match dates (recent-first). None if too few matches."""
    by_match = {}
    for r in raw:
        mid, d = r.get("match_id"), r.get("match_date")
        if mid and d:
            by_match[mid] = d
    if len(by_match) < 4:
        return None
    recent_ids = set(sorted(by_match, key=lambda m: by_match[m], reverse=True)[:n_matches])
    recent = [r for r in raw if r.get("match_id") in recent_ids]
    rec = _form_stats(recent)
    if rec["balls"] < 60:
        return None
    return {
        "recent": rec, "career": _form_stats(raw),
        "n_matches": len(recent_ids), "n_career_matches": len(by_match),
        "date_from": min(by_match[m] for m in recent_ids),
        "date_to": max(by_match[m] for m in recent_ids),
    }


def _matchups(rows: list, min_balls: int = 120) -> dict:
    """Match-up splits within the report's hand context (rows are the hand-filtered set):
    new vs old ball, and by batting position. Each entry is a _form_stats block (carries median
    length too, so this subsumes the old length-by-match-up section). Splits below `min_balls`
    are dropped. No LHB/RHB split — a report is already for a specific hand."""
    def block(sub):
        s = _form_stats(sub)
        return s if s["balls"] >= min_balls else None

    def _phase(lo, hi):
        return [r for r in rows if (r.get("bat_pos_n") or 0) >= lo and (r.get("bat_pos_n") or 0) <= hi]

    # Same 30-over new/old split used by the ball-age section, for one consistent definition.
    ball = {"New ball (≤30 ov)": block([r for r in rows if (r.get("over_n") or 999) <= 30]),
            "Old ball (31+ ov)": block([r for r in rows if (r.get("over_n") or 0) > 30])}
    pos = {"Top order (1–3)": block(_phase(1, 3)),
           "Middle (4–7)": block(_phase(4, 7)),
           "Tail (8–11)": block(_phase(8, 11))}
    return {
        "ball": {k: v for k, v in ball.items() if v},
        "position": {k: v for k, v in pos.items() if v},
    }


def _wicket_setup(raw: list) -> dict | None:
    """Concrete 'ball before the wicket' read: median length/line/speed of the wicket ball
    vs the delivery that preceded it in the same over. Complements _sequencing_patterns
    (which gives the % deltas) with the actual numbers a batter can picture."""
    overs = _build_overs(raw)
    if not overs:
        return None
    wl, wx, ws, pl, px, ps = [], [], [], [], [], []
    for seq in overs:
        for i, cur in enumerate(seq):
            if not cur.get("is_wicket") or i == 0:
                continue
            prev = seq[i - 1]
            cL, cX, cS = cur.get("pitch_length_m"), cur.get("pitch_line_m"), cur.get("ball_speed_n")
            pL, pX, pS = prev.get("pitch_length_m"), prev.get("pitch_line_m"), prev.get("ball_speed_n")
            if cL is not None and pL is not None and -1 <= cL <= 16 and -1 <= pL <= 16:
                wl.append(cL); pl.append(pL)
            if cX is not None and pX is not None:
                wx.append(cX); px.append(pX)
            if cS is not None and pS is not None:
                ws.append(cS); ps.append(pS)
    if len(wl) < 12:
        return None
    med = statistics.median
    return {
        "n": len(wl),
        "wk_len": med(wl), "prev_len": med(pl),
        "wk_line": med(wx) if wx else None, "prev_line": med(px) if px else None,
        "wk_spd": med(ws) if ws else None, "prev_spd": med(ps) if ps else None,
    }


# Natural cricket phrasing for a (length-zone, line-zone) pair — "a good length in the 4th-stump
# channel", not "Good Length / 4th stump". Shared by the report and the facts below.
_LEN_PHRASE = {
    "Yorker/Full": "full", "Full": "full", "Good Length": "a good length",
    "Back of Length": "back of a length", "Short": "short",
}
_LINE_PHRASE = {
    "Wide of 6th": "wide outside off", "6th stump": "on 6th stump",          # no "the" (Tom, 13-12-2026)
    "5th stump": "on 5th stump", "4th stump": "in the 4th-stump channel",
    "Stumps": "pitching in line", "Down leg": "pitching outside leg",   # _LINE_REGION, Tom 12-12-2026
}


def pitching(phrase: str) -> str:
    """'pitching in the channel' for a line phrase a caller prefixes with 'pitching', without doubling
    the word on the two that already carry it ('pitching in line', 'pitching outside leg')."""
    p = str(phrase or "")
    return p if p.startswith("pitching ") else f"pitching {p}"


def ball_phrase(length: str | None, line: str | None) -> str:
    """e.g. ('Good Length', '4th stump') -> 'a good length in the 4th-stump channel',
    ('Full', 'Stumps') -> 'full pitching in line'."""
    lp = _LEN_PHRASE.get(length, (length or "").lower()) if length else ""
    lnp = _LINE_PHRASE.get(line, (f"on a {line.lower()} line" if line else "")) if line else ""
    return f"{lp} {lnp}".strip()


def _wicket_every(cell: dict) -> str:
    """'a wicket every 19 balls (12 in 230)': a danger cell or length as balls per wicket."""
    return f"a wicket every {cell['balls'] / cell['wickets']:.0f} balls ({cell['wickets']} in {cell['balls']})"


# A threat ball is picked within one angle to one hand (Tom, 12-12-2026: "when creating threat
# balls, we make sure we split over/round"). The danger line moves with the angle: Henry to
# left-handers is the stumps over the wicket and the 6th stump round it. An angle needs this many
# legal balls to name a threat ball of its own.
ANGLE_MIN = 60


def angle_sets(df: list, hand: str = "All") -> list:
    """The balls as a threat ball is picked from them: by over and round the wicket, and where the
    scope holds both hands, by hand as well. [(words, hand_key, angle_key, rows)] for each set with
    ANGLE_MIN legal balls or more, the most bowled first. hand_key is 'rhb' or 'lhb' across both
    hands and None within one; angle_key is 'o' or 'r' (the ball file's `ow`)."""
    one = hand in ("vs LHB", "vs RHB")
    hands = ([(None, "", df)] if one
             else [("rhb", " to right-handers", [r for r in df if not r.get("is_lhb")]),
                   ("lhb", " to left-handers", [r for r in df if r.get("is_lhb")])])
    out = []
    for hk, hw, rows in hands:
        for ak, aw, flag in (("o", "over the wicket", False), ("r", "round the wicket", True)):
            rs = [r for r in rows if r.get("is_round") is flag]
            n = sum(1 for r in rs if r.get("is_legal"))
            if n >= ANGLE_MIN:
                out.append((n, aw + hw, hk, ak, rs))
    out.sort(key=lambda t: -t[0])
    return [t[1:] for t in out]


def danger_sets(df: list, hand: str, line_zones: list, length_zones: list) -> list | None:
    """Each angle set's threat ball: its danger cell, else its danger length.
    [(words, hand_key, angle_key, kind, d)], kind 'cell' or 'length'. None when no angle has
    ANGLE_MIN balls (a thin record, read whole), [] when the angles have the balls and no threat."""
    sets = angle_sets(df, hand)
    if not sets:
        return None
    out = []
    for words, hk, ak, rs in sets:
        dc = danger_cell(rs, line_zones, length_zones)
        if dc and dc.get("adj_rate"):
            out.append((words, hk, ak, "cell", dc))
            continue
        dl = danger_length(rs, length_zones)
        if dl and dl.get("adj_rate"):
            out.append((words, hk, ak, "length", dl))
    return out


def threat_phrase(kind: str, d: dict) -> str:
    """'full pitching in line' for a danger cell, 'full' for a danger length."""
    return (ball_phrase(d["length"], d["line"]) if kind == "cell"
            else _LEN_PHRASE.get(d["length"], d["length"].lower()))


# ── is a threat ball's shift real? (Tom, atq 12-12-2026) ─────────────────────────────────────────
# Measured on every Test pace bowler, batters 1 to 7: a bowler's wicket ball shifts between the new
# ball and the old beyond chance for 7 of 51 (chance gives 5%: Starc, Jansen, Lakmal), and between
# over and round the wicket for 3 of 48 by line and 4 of 48 by length. Read whole, every pick of
# "most wickets per ball" changes with the split, most of it noise. So a threat ball is stated
# apart for the new and old ball, or for over and round, only where this test says the shift is
# more than chance. Where they BOWL does differ by angle, so the web report's Threat cards stay split.
SHIFT_P = 0.05


def _shift_table(ga, gb, zones, field, strata):
    cells = defaultdict(lambda: [0, 0])
    for g, rows in (("a", ga), ("b", gb)):
        for r in rows:
            if not r.get("is_legal"):
                continue
            v = r.get(field)
            z = None if v is None else next((lbl for lo, hi, lbl in zones if lo <= v < hi), None)
            if z is None:                                 # untracked (-20 m) or off the zones
                continue
            c = cells[(strata(r) if strata else "", z, g)]
            c[0] += 1
            c[1] += 1 if r.get("is_wicket") else 0
    out = []
    for s in {k[0] for k in cells}:
        zs = [lbl for _lo, _hi, lbl in zones if any(cells.get((s, lbl, g), [0, 0])[0] for g in "ab")]
        b = {z: {g: cells.get((s, z, g), [0, 0])[0] for g in "ab"} for z in zs}
        w = {z: {g: cells.get((s, z, g), [0, 0])[1] for g in "ab"} for z in zs}
        if (sum(b[z]["a"] for z in zs) and sum(b[z]["b"] for z in zs)
                and sum(w[z]["a"] + w[z]["b"] for z in zs)):
            out.append((b, w, zs))
    return out


def _shift_fit(b, w, zs):
    """Wickets ~ balls x a rate per zone x a rate per group: the fit with no shift."""
    r = {z: (w[z]["a"] + w[z]["b"]) / max(1, b[z]["a"] + b[z]["b"]) for z in zs}
    m = {"a": 1.0, "b": 1.0}
    for _ in range(20):
        for g in m:
            den = sum(b[z][g] * r[z] for z in zs)
            m[g] = sum(w[z][g] for z in zs) / den if den else 1.0
        for z in zs:
            den = sum(b[z][g] * m[g] for g in m)
            r[z] = (w[z]["a"] + w[z]["b"]) / den if den else 0.0
    return {z: {g: b[z][g] * r[z] * m[g] for g in m} for z in zs}


def _shift_dev(w, mu, zs):
    d = 0.0
    for z in zs:
        for g in "ab":
            x, u = w[z][g], mu[z][g]
            if x > 0 and u > 0:
                d += 2 * (x * math.log(x / u) - (x - u))
            elif u > 0:
                d += 2 * u
    return d


def _poisson(rng, lam):
    if lam <= 0:
        return 0
    if lam > 30:
        return max(0, int(round(rng.gauss(lam, math.sqrt(lam)))))
    lim, k, p = math.exp(-lam), 0, 1.0
    while True:
        p *= rng.random()
        if p <= lim:
            return k
        k += 1


def _shift_p_one(tables, rng, sims):
    obs, nulls = 0.0, []
    for b, w, zs in tables:
        mu = _shift_fit(b, w, zs)
        obs += _shift_dev(w, mu, zs)
        nulls.append((b, mu, zs))
    if not nulls:
        return 1.0
    ge = 0
    for _ in range(sims):
        d = 0.0
        for b, mu, zs in nulls:
            ws = {z: {g: _poisson(rng, mu[z][g]) for g in "ab"} for z in zs}
            d += _shift_dev(ws, _shift_fit(b, ws, zs), zs)
        ge += d >= obs - 1e-9
    return (ge + 1) / (sims + 1)


def shift_p(ga: list, gb: list, line_zones: list, length_zones: list, strata=None, sims: int = 200) -> float:
    """How likely chance alone gives a shift this large in where the wickets come from, between two
    groups of balls (new ball and old, or over and round the wicket), allowing for where each group
    pitched it. Tested by length and by line, the smaller p doubled for the two looks. Simulated
    from the no-shift fit, seeded so a rebuild gives the same answer. `strata(row)` keeps balls to
    different hands (or angles) apart."""
    import random
    rng = random.Random(12122026)
    ps = [_shift_p_one(_shift_table(ga, gb, zones, field, strata), rng, sims)
          for zones, field in ((length_zones, "pitch_length_m"), (line_zones, "pitch_line_m"))]
    return min(1.0, 2 * min(ps))


def _angle_mix(rows: list, kind: str, d: dict, line_zones: list, length_zones: list) -> str:
    """The angle of the threat ball's OWN balls, not the hand's: Jamieson to right-handers is 96% over
    the wicket, and his 38-ball leg-side cell is his round-the-wicket plan. 'mostly round the wicket
    (95% of these balls)' past 80%, else 'both angles (60% of these balls over the wicket, 40% round)'."""
    zl = lambda v, zs: None if v is None else next((lbl for lo, hi, lbl in zs if lo <= v < hi), None)
    zone = [r for r in rows if r.get("is_legal") and r.get("is_round") is not None
            and zl(r.get("pitch_length_m"), length_zones) == d["length"]
            and (kind != "cell" or zl(r.get("pitch_line_m"), line_zones) == d["line"])]
    if not zone:
        return ""
    rp = sum(1 for r in zone if r["is_round"]) / len(zone) * 100
    if rp >= 80:
        return f"mostly round the wicket ({rp:.0f}% of these balls)"
    if rp <= 20:
        return f"mostly over the wicket ({100 - rp:.0f}% of these balls)"
    return f"both angles ({100 - rp:.0f}% of these balls over the wicket, {rp:.0f}% round)"


def threat_balls(df: list, hand: str, line_zones: list, length_zones: list, dsets=None) -> list | None:
    """The threat ball(s) a fact or a card states (Tom, atq 12-12-2026: "facts gated"). Per hand
    (across both, a hand each): where both angles have ANGLE_MIN balls and the shift between them
    is beyond chance, one per angle as danger_sets gives it, else one for both angles with the mix
    named. [{words, tail, hand, angle, kind, d}]: `words` (the hand, across both) goes before the
    ball, `tail` (the angle) after it. None for a record too thin for any angle (read whole by the
    caller)."""
    if dsets is None:
        dsets = danger_sets(df, hand, line_zones, length_zones)
    if dsets is None:
        return None
    one = hand in ("vs LHB", "vs RHB")
    out = []
    for hk, hw in ([(None, "")] if one else [("rhb", "to right-handers"), ("lhb", "to left-handers")]):
        rows = df if one else [r for r in df if bool(r.get("is_lhb")) == (hk == "lhb")]
        mine = [x for x in dsets if x[1] == hk]
        over = [r for r in rows if r.get("is_round") is False]
        rnd = [r for r in rows if r.get("is_round") is True]
        nl = lambda rs: sum(1 for r in rs if r.get("is_legal"))
        if nl(over) >= ANGLE_MIN and nl(rnd) >= ANGLE_MIN and shift_p(over, rnd, line_zones, length_zones) >= SHIFT_P:
            dc = danger_cell(rows, line_zones, length_zones)
            dl = None if (dc and dc.get("adj_rate")) else danger_length(rows, length_zones)
            pick = ("cell", dc) if (dc and dc.get("adj_rate")) else ("length", dl) if (dl and dl.get("adj_rate")) else None
            if pick:
                out.append({"words": hw, "tail": _angle_mix(rows, pick[0], pick[1], line_zones, length_zones),
                            "hand": hk, "angle": None, "kind": pick[0], "d": pick[1]})
            continue
        for _words, h, a, kind, d in mine:               # the angle after the ball, as for both angles
            out.append({"words": hw, "tail": "over the wicket" if a == "o" else "round the wicket",
                        "hand": h, "angle": a, "kind": kind, "d": d})
    return out


def threat_text(t: dict) -> str:
    """'<b>a good length on the 6th stump</b> · a wicket every 41 balls (4 in 163) · round the wicket',
    or for both angles '<b>…</b> · … · mostly over the wicket (90% of these balls)'. Across both hands
    the hand leads: 'to left-handers, <b>…</b> · …'."""
    lead = f"{t['words']}, " if t.get("words") else ""
    tail = f" · {t['tail']}" if t.get("tail") else ""
    return f"{lead}<b>{threat_phrase(t['kind'], t['d'])}</b> · {_wicket_every(t['d'])}{tail}"


def _how_to_play(*, is_pace, is_spin, danger_cell, danger_length, scoring, matchups,
                 seq_patterns, wicket_setup, ball_types, sb_econ, sb_wkts, sb_n,
                 repeatability, common_len_band, n_wkts=None, danger_by_angle=None) -> dict:
    """What the record says about facing them, as labelled FACTS: `facts` is [{label, text}], each
    line a computed number and what it is of. It never tells a player what to do — instructions come
    from the coaches, in their notes (Tom, 06-10-2026: "our job is to be factual"). Only asserts
    when the data supports it.

    The old keys stay for the readers that group lines: `respect` (where the wickets come from),
    `attack` (where the runs come from) and `watch` (how a wicket is set up, length control), each
    holding the same factual text as the matching facts."""
    facts, respect, attack, watch = [], [], [], []

    def add(group, label, text):
        facts.append({"label": label, "text": text})
        group.append(f"{label}: {text}")

    # where the wickets come from — the danger cell, else the danger length. Chosen on the adjusted
    # rate, stated as the balls per wicket its own counts give (Tom, 11-11-2026: not per 100 balls).
    # One per angle (and hand, across both) where the angles' threat balls differ beyond chance, else
    # one for both angles with the mix named (threat_balls, Tom atq 12-12-2026). A record too thin
    # for any angle to hold ANGLE_MIN balls is read whole, as before
    if danger_by_angle is not None:                   # threat_balls: per angle only where it is real
        for t in danger_by_angle:
            add(respect, "Wicket ball", threat_text(t))
    elif danger_cell and danger_cell.get("adj_rate"):
        add(respect, "Wicket ball",
            f"<b>{ball_phrase(danger_cell['length'], danger_cell['line'])}</b> · {_wicket_every(danger_cell)}")
    elif danger_length and danger_length.get("adj_rate"):
        add(respect, "Wicket ball", f"<b>{_LEN_PHRASE.get(danger_length['length'], danger_length['length'].lower())}</b> · "
                                    f"{_wicket_every(danger_length)}")
    # short ball (pace)
    if is_pace and sb_n and sb_n >= 40 and sb_econ is not None:
        if sb_econ >= 4.0 and sb_wkts <= max(1, sb_n // 60):
            add(attack, "Short ball", f"{sb_econ:.1f} an over, {sb_wkts} wickets in {sb_n} balls")
        elif sb_wkts and sb_wkts >= 3:
            add(respect, "Short ball", f"{sb_wkts} of {n_wkts} wickets" if n_wkts else f"{sb_wkts} wickets")

    # where the runs come from — scoring direction, then their most expensive common ball
    if scoring and scoring.get("dir_pct"):
        d = scoring["dir_pct"]
        top = max(d, key=lambda k: d[k]) if d else None
        side = {"off": "through the off side", "leg": "through the leg side",
                "straight": "straight down the ground"}.get(top)
        if side and d.get(top):
            add(attack, "Runs", f"{d[top]:.0f}% {side}")
    if ball_types and ball_types.get("types"):
        cand = [t for t in ball_types["types"]
                if t.get("econ") is not None and (t.get("pct") or 0) >= 8]
        if cand:
            loose = max(cand, key=lambda t: t["econ"])
            if loose["econ"] and loose["econ"] >= 3.3:
                beat = (f", beats the bat {loose['beaten_pct']:.0f}%" if loose.get("beaten_pct") is not None else "")
                add(attack, "Most expensive", f"<b>{loose['band'].lower()} {loose['region']}</b> · "
                                              f"{loose['econ']:.1f} an over{beat}")

    # how a wicket is set up (sequencing + the ball-before-the-wicket numbers)
    sp = seq_patterns or {}
    if sp.get("wk_with_prev", 0) >= 15:
        if sp.get("wk_fuller_pct") and sp["wk_fuller_pct"] >= 45:
            add(watch, "Set-up", f"the wicket ball is <b>fuller</b> than the one before {sp['wk_fuller_pct']:.0f}% of the time")
        elif sp.get("wk_shorter_pct") and sp["wk_shorter_pct"] >= 45:
            add(watch, "Set-up", f"the wicket ball is <b>shorter</b> than the one before {sp['wk_shorter_pct']:.0f}% of the time")
        if sp.get("wk_straighter_pct") and sp["wk_straighter_pct"] >= 45:
            add(watch, "Line", f"the wicket ball is <b>straighter</b> than the one before {sp['wk_straighter_pct']:.0f}% of the time")
    if wicket_setup and wicket_setup.get("wk_spd") and wicket_setup.get("prev_spd"):
        dv = wicket_setup["wk_spd"] - wicket_setup["prev_spd"]
        if abs(dv) >= 3:
            add(watch, "Pace", f"the wicket ball is {abs(dv):.0f} km/h {'quicker' if dv > 0 else 'slower'} than the one before")

    # spin: length control. length_sd_pctl is the percentile of their length standard deviation
    # among peers, so LOW = tight / metronomic.
    if is_spin and isinstance(repeatability, dict):
        try:
            rp = float(repeatability.get("length_sd_pctl"))
        except (TypeError, ValueError):
            rp = None
        if rp is not None and rp <= 35:
            add(watch, "Length", f"more consistent than {100 - rp:.0f}% of spinners")

    # by hand — only when one hand's average is clearly higher
    mh = (matchups or {}).get("hand", {})
    if "vs LHB" in mh and "vs RHB" in mh:
        l, r = mh["vs LHB"], mh["vs RHB"]
        if l.get("avg") and r.get("avg") and (l["avg"] >= r["avg"] * 1.3 or r["avg"] >= l["avg"] * 1.3):
            add(attack, "By hand", f"left-handers average {l['avg']:.0f}, right-handers {r['avg']:.0f}")

    return {"facts": facts, "respect": respect, "attack": attack, "watch": watch, "summary": None}


def build_profile(
    bowler_id: str,
    hand: str = "All",
    position: str = "All positions",
    spell: str = "All",
    length_mode: str = "Zones",
    raw=None,
    fmt: str = "Test",
    level: str = "international",
    source: str = "warehouse",
) -> dict:
    """Compute the full bowler profile for the given filters.

    Returns a dict of metrics, danger zones and the filtered delivery lists.
    `raw` may be passed pre-loaded/processed to avoid re-querying (the app does
    this so filter changes don't re-hit the DB).

    `fmt` scopes the warehouse reads to that format (Test / ODI / T20) and `level` to that
    standard of cricket ("international" or "a-team"). When `raw` is supplied the caller has
    scoped it — pass the SAME fmt and level so the info lookup agrees with the deliveries.
    """
    if raw is None:
        raw = process_rows(load_bowler_deliveries(bowler_id, fmt=fmt, level=level,
                                                  source=source))
    _annotate_catches(raw, bowler_id)
    # A bowler whose short Test sections read first-class cricket (fc_topup). `fine_rows` is what
    # the loader gave: Tests, plus the first-class balls to each hand that is under 300 Test balls.
    # The whole record and each hand are held to the same rule here.
    import fc_topup
    fine_rows = raw
    if any(fc_topup.is_fc(r) for r in raw):
        raw = fc_topup.section(fine_rows)

    # Bowler-type override for warehouse mis-codes (e.g. an express quick coded Medium).
    _bt_fix = _BOWLER_TYPE_OVERRIDE.get(str(bowler_id))
    if _bt_fix:
        for r in raw:
            r["bowler_type_simple"] = _bt_fix

    info = load_bowler_info(str(bowler_id), fmt=fmt, level=level) or {}
    name = (info.get("player_name") or "").strip() or f"Bowler {bowler_id}"
    team = (info.get("team_name") or "").strip()
    flag, _ = team_flag(team)

    sp = load_speed_profiles().get(str(bowler_id), {})
    speed_p95 = _safe_float(sp.get("p95_kph")) if sp else None
    speed_p05 = _safe_float(sp.get("off_pace_kph")) if sp else None

    type_counts = Counter(r["bowler_type_simple"] for r in raw if r["is_legal"])
    primary_type = type_counts.most_common(1)[0][0] if type_counts else "Unknown"
    is_pace = primary_type in _PACE_TYPES
    is_spin = primary_type in _SPIN_TYPES

    # ── Filters ────────────────────────────────────────────────────────────────
    df = list(raw)
    if hand == "vs LHB":
        df = fc_topup.section([r for r in fine_rows if r["is_lhb"]])
    elif hand == "vs RHB":
        df = fc_topup.section([r for r in fine_rows if not r["is_lhb"]])
    hand_df = list(df)   # hand-filtered only — basis for the length match-ups below
    if position in _POS_MAX:
        pm = _POS_MAX[position]
        df = [r for r in df if r.get("bat_pos_n") is not None and r["bat_pos_n"] <= pm]
    if spell == "Opening (Spell 1)":
        df = [r for r in df if r["spell_group"] == "Spell 1"]
    elif spell == "Later (Spell 2+)":
        df = [r for r in df if r["spell_group"] in _LATER_SPELLS]

    legal = [r for r in df if r["is_legal"]]
    n_balls = len(legal)
    n_wkts  = sum(1 for r in df if r["is_wicket"])
    runs_tot = int(sum(r["bat_score_n"] + r["wide_runs_n"] + r["noball_runs_n"] for r in legal))

    speeds = [r["ball_speed_n"] for r in legal if r["ball_speed_n"] is not None]
    avg_spd = _mean(speeds)
    max_spd_99 = _quantile(speeds, 0.99)

    # recent (last 3 years) mean speed — the recency overlay on the fingerprint. Needs a floor of
    # tracked balls so a thin recent window isn't read as a real change.
    _recent_fp = recent_fingerprint_vals(raw, is_spin)   # last-3yr values for the fingerprint overlay

    def _speeds(pred):
        return [r["ball_speed_n"] for r in raw if r["is_legal"] and pred(r) and r["ball_speed_n"] is not None]

    spd_spell1  = _mean(_speeds(lambda r: r["spell_group"] == "Spell 1"))
    spd_spell2  = _mean(_speeds(lambda r: r["spell_group"] == "Spell 2"))
    spd_spell3p = _mean(_speeds(lambda r: r["spell_group"] not in ("Spell 1", "Spell 2")))
    spd_inn1    = _mean(_speeds(lambda r: r["innings_group"] == "1st Innings"))
    spd_inn2    = _mean(_speeds(lambda r: r["innings_group"] == "2nd Innings"))

    def _lengths(pred):
        return tracked_lengths([r for r in raw if r["is_legal"] and pred(r)])

    len_spell1  = _mean(_lengths(lambda r: r["spell_group"] == "Spell 1"))
    len_spell2  = _mean(_lengths(lambda r: r["spell_group"] == "Spell 2"))
    len_spell3p = _mean(_lengths(lambda r: r["spell_group"] not in ("Spell 1", "Spell 2")))

    # Sentinels dropped BEFORE the median — see is_tracked_length. `tracked_len_pct` is the share
    # of legal balls this number is actually built on, so a thin sample can be shown rather than
    # inferred from a length that happens to look plausible.
    lengths = tracked_lengths(legal)
    avg_len_m = statistics.median(lengths) if lengths else None
    tracked_len_pct = 100.0 * len(lengths) / len(legal) if legal else None
    # Most common 1 m length band (their "good length" in metres)
    _len_bands = Counter(
        r["pitch_length_group_m"] for r in legal
        if r.get("pitch_length_group_m") and r["pitch_length_group_m"] != "<0m"
    )
    common_len_band = _len_bands.most_common(1)[0][0] if _len_bands else None

    short_balls = [r for r in legal if r.get("pitch_length_group_m") in _SHORT_BUCKETS]
    short_pct   = len(short_balls) / n_balls * 100 if n_balls else 0.0
    sb_wkts = sum(1 for r in short_balls if r["is_wicket"])
    sb_runs = int(sum(r["bat_score_n"] + r["wide_runs_n"] + r["noball_runs_n"] for r in short_balls))
    sb_econ = sb_runs / (len(short_balls) / 6) if short_balls else None

    known_round = [r for r in legal if r.get("is_round") is not None]
    round_pct = sum(1 for r in known_round if r["is_round"]) / len(known_round) * 100 if known_round else None
    career_round = [r for r in raw if r["is_legal"] and r.get("is_round") is not None]
    _rl = [r for r in career_round if r["is_lhb"]]
    _rr = [r for r in career_round if not r["is_lhb"]]
    round_lhb = sum(1 for r in _rl if r["is_round"]) / len(_rl) * 100 if _rl else None
    round_rhb = sum(1 for r in _rr if r["is_round"]) / len(_rr) * 100 if _rr else None

    # Slower-ball usage, defined off the bowler's own speed profile: a delivery below
    # off_pace_kph (mean − 2σ ≈ 7% below stock) is a genuine change-up. A raw low
    # percentile (p10/p20) is both too shallow and tautological, so we don't use it.
    slower_ball_pct = slower_ball_kph = None
    if is_pace and speed_p05 is not None:
        _spd = [r["ball_speed_n"] for r in legal if r["ball_speed_n"] is not None]
        _slow = [v for v in _spd if v < speed_p05]
        if _spd:
            slower_ball_pct = len(_slow) / len(_spd) * 100
            slower_ball_kph = statistics.median(_slow) if _slow else None

    tracked = [r for r in legal if r.get("has_shot_q")]
    n_tracked = len(tracked)
    beaten_pct = sum(1 for r in tracked if r["is_beaten"]) / n_tracked * 100 if n_tracked else None
    false_pct  = sum(1 for r in tracked if r["is_false_shot"]) / n_tracked * 100 if n_tracked else None

    wkts = [r for r in df if r["is_wicket"] and r.get("how_out")]

    def _dlabel(r):
        if r["how_out"] == "Caught":
            return _CAUGHT_LABEL.get(r.get("catch_group"), "Caught")
        return r["how_out"]

    dismissal_counts = Counter(_dlabel(r) for r in wkts)   # detailed (caught split by position)
    n_dismissals = sum(dismissal_counts.values())
    # Headline uses the BROAD mode (Caught/Bowled/LBW/Stumped) — avoids surfacing
    # "Caught (posn?)" when catch positions are poorly recorded (e.g. spinners).
    _broad = Counter(r["how_out"] for r in wkts)
    top_dismissal = _broad.most_common(1)[0] if _broad else None
    # Normalised dismissal mix: his share of each type vs the population base rate for
    # his own peer group (pace/spin × batter hand). Caught dominates for everyone, so the
    # signal is where he *over-indexes* (index = his share / base share).
    _ps = "pace" if is_pace else ("spin" if is_spin else None)
    _hand_key = {"All": "All", "vs LHB": "LHB", "vs RHB": "RHB"}.get(hand, "All")
    _base = load_dismissal_baseline().get((_ps, _hand_key), {}) if _ps else {}
    dismissal_index = []
    if n_dismissals:
        for how, cnt in _broad.most_common():
            share = cnt / n_dismissals * 100
            bshare = _base.get(how)
            dismissal_index.append({
                "type": how, "count": cnt, "share": share,
                "base_share": bshare,
                "index": (share / bshare) if bshare else None,
            })
    # Specific catching positions (edges to the cordon etc.)
    catch_pos_counts = Counter(
        r["catch_position"] for r in wkts if r["how_out"] == "Caught" and r.get("catch_position")
    )
    n_caught = sum(1 for r in wkts if r["how_out"] == "Caught")
    caught_behind = sum(1 for r in wkts if r.get("catch_group") == "behind")
    caught_field  = sum(1 for r in wkts if r.get("catch_group") == "field")
    # Threat dismissal = the type he OVER-INDEXES on (his signature), not the raw mode — caught is
    # the mode for nearly everyone, so we lead with where he beats the base rate. Caught is refined
    # to behind / in the field for the read; falls back to the detailed mode when no baseline.
    threat_dismissal = None
    _cand = [d for d in dismissal_index if d["count"] >= 2]
    _over = [d for d in _cand if d.get("index") and d["index"] >= 1.15 and d["share"] >= 12]
    if _over:                                    # a genuine over-indexed signature
        _best, _sig = max(_over, key=lambda d: d["index"]), True
    elif _cand:                                  # else the dominant type (still refined, not "caught")
        _best, _sig = max(_cand, key=lambda d: d["share"]), False
    else:
        _best = None
    if _best:
        _lab = _best["type"]
        if _lab == "Caught":
            _lab = "caught behind" if caught_behind >= caught_field else "caught in the field"
        elif _lab != "LBW":
            _lab = _lab.lower()
        threat_dismissal = {"label": _lab, "share": _best["share"], "signature": _sig,
                            "index": _best.get("index"), "count": _best["count"]}

    turn_vals  = [abs(r["turn_n"])  for r in legal if r.get("turn_n")  is not None]
    drift_vals = [abs(r["drift_n"]) for r in legal if r.get("drift_n") is not None]
    avg_turn  = _mean(turn_vals)
    avg_drift = _mean(drift_vals)
    big_turn_pct = sum(1 for t in turn_vals if t >= 5.0) / len(turn_vals) * 100 if turn_vals else None

    # ── Zones & danger ───────────────────────────────────────────────────────────
    line_zones = build_line_zones(hand)
    length_zones = {
        "Zones":      LENGTH_ZONES_PACE if is_pace else LENGTH_ZONES_SPIN,
        "1m bands":   LENGTH_ZONES_1M,
        "0.5m bands": LENGTH_ZONES_05M,
    }[length_mode]

    beaten_df = [r for r in df if r.get("is_beaten")]

    # ── New ball vs old ball (ball-type mix + danger shift by ball age) ───────────
    # Split at 30 overs: hard/new-ball phase vs old/soft-ball phase (Test-relevant; still
    # informative in ODI, less so in T20). Guarded by min balls so a thin phase is dropped.
    # The overs are of the ball's own life: the second new ball, assumed at over 81, starts again,
    # so overs 81-110 are new ball (Tom, atq 12-12-2026: they were counted old until then).
    NEW_MAX_OVER = 30
    _ball_over = lambda o: o if o <= 80 else o - 80
    _new_df = [r for r in df if r.get("over_n") is not None and _ball_over(r["over_n"]) <= NEW_MAX_OVER]
    _old_df = [r for r in df if r.get("over_n") is not None and _ball_over(r["over_n"]) > NEW_MAX_OVER]

    def _age_block(rows):
        legal_n = sum(1 for r in rows if r["is_legal"])
        if legal_n < 120:
            return None
        bt = classify_balls(rows, is_pace, is_spin)
        runs = int(sum(r["bat_score_n"] + r["wide_runs_n"] + r["noball_runs_n"] for r in rows if r["is_legal"]))
        return {
            "n_balls": legal_n, "wkts": sum(1 for r in rows if r["is_wicket"]),
            "econ": runs / (legal_n / 6) if legal_n else None,
            "types": (bt or {}).get("types", [])[:4],
            "danger_cell": danger_cell(rows, line_zones, length_zones),
            "danger_length": danger_length(rows, length_zones),
            # the threat ball(s) for this age, per angle where that shift is real (threat_balls)
            "threats": threat_balls(rows, hand, line_zones, length_zones),
        }
    ball_age = {"new": _age_block(_new_df), "old": _age_block(_old_df), "split_over": NEW_MAX_OVER}
    if not (ball_age["new"] or ball_age["old"]):
        ball_age = None
    else:
        # is the new ball's threat ball a different one from the old ball's, beyond chance? Kept
        # apart by angle (and hand, across both), where the wicket ball moves anyway (Tom, atq
        # 12-12-2026: the new and old ball are stated apart only where the shift is real)
        _strata = ((lambda r: r.get("is_round")) if hand in ("vs LHB", "vs RHB")
                   else (lambda r: (bool(r.get("is_lhb")), r.get("is_round"))))
        ball_age["shift_p"] = (shift_p(_new_df, _old_df, line_zones, length_zones, _strata)
                               if ball_age["new"] and ball_age["old"] else None)

    # ── Length match-ups (on the hand-filtered set, all positions/overs) ─────────
    new_ball = _len_stats([r for r in hand_df if r.get("over_n") is not None and r["over_n"] < 10])
    old_ball = _len_stats([r for r in hand_df if r.get("over_n") is not None and r["over_n"] >= 40])
    # new-ball share: % of innings the bowler bowled in the first two overs (i.e. opens). Career-wide
    # (raw, all hands) — a squad-level trait, not hand-scoped.
    _first_ov = {}
    for r in raw:
        if not r.get("is_legal") or r.get("over_n") is None:
            continue
        key = (r.get("match_id"), r.get("match_innings"))
        if key not in _first_ov or r["over_n"] < _first_ov[key]:
            _first_ov[key] = r["over_n"]
    new_ball_share = (sum(1 for v in _first_ov.values() if v <= 1) / len(_first_ov) * 100
                      if _first_ov else None)
    pos_groups = {
        "Top 3": _len_stats([r for r in hand_df if (r.get("bat_pos_n") or 0) in (1, 2, 3)]),
        "4–7":   _len_stats([r for r in hand_df if (r.get("bat_pos_n") or 0) in (4, 5, 6, 7)]),
        "Tail":  _len_stats([r for r in hand_df if (r.get("bat_pos_n") or 0) >= 8]),
    }

    # ── Movement: percentile vs same-type bowlers + in/out direction ─────────────
    mp = load_movement_profiles().get(str(bowler_id), {})
    movement = None
    if mp:
        movement = {
            "pace_spin": mp.get("pace_spin"),
            "avg_swing": _safe_float(mp.get("avg_swing")),   "swing_pctl": _safe_float(mp.get("swing_pctl")),
            "avg_seam": _safe_float(mp.get("avg_seam")),     "seam_pctl": _safe_float(mp.get("seam_pctl")),
            "bounce_above_cm": _safe_float(mp.get("bounce_above_cm")),
            "bounce_above_pctl": _safe_float(mp.get("bounce_above_pctl")),
            "swing_dir": _label_dir_split(legal, "swing_dir"),   # coder swing label (batter-relative)
            # swing_age needs the hand-filtered set (legal already is, when a vs-LHB/vs-RHB
            # filter is active): the new->old direction flip is opposite for LHB vs RHB, so
            # it only shows per hand — across all batters it washes out to "both ways".
            "swing_age": _swing_age_split(legal),
            "seam_dir":  _label_dir_split(legal, "seam_dir"),    # coder seam label (batter-relative)
            "turn_physical": _turn_physical_split(legal),        # off/leg break (hand-independent)
        }

    # ── Player-facing additions: recent form, match-ups, wicket setup, how-to-play ──
    _scoring = _scoring_profile(df)
    _ball_types = classify_balls(df, is_pace, is_spin)
    _seq_patterns = _sequencing_patterns(raw, is_pace, is_spin)
    _repeat = load_repeatability_profiles().get(str(bowler_id))
    _danger_length = danger_length(df, length_zones)
    _danger_cell = danger_cell(df, line_zones, length_zones)
    _danger_sets = danger_sets(df, hand, line_zones, length_zones)
    _threats = threat_balls(df, hand, line_zones, length_zones, _danger_sets)
    if ball_age:
        ball_age["both"] = _threats              # the threat ball(s) when new and old do not differ
    recent_form = _recent_form(raw)
    matchups = _matchups(df)   # within the report's hand context
    wicket_setup = _wicket_setup(raw)
    how_to_play = _how_to_play(
        is_pace=is_pace, is_spin=is_spin, danger_cell=_danger_cell, danger_length=_danger_length,
        scoring=_scoring, matchups=matchups, seq_patterns=_seq_patterns, wicket_setup=wicket_setup,
        ball_types=_ball_types, sb_econ=sb_econ, sb_wkts=sb_wkts, sb_n=len(short_balls),
        repeatability=_repeat, common_len_band=common_len_band, n_wkts=n_wkts,
        danger_by_angle=_threats)

    return {
        # identity
        "bowler_id": str(bowler_id), "name": name, "team": team, "flag": flag,
        "primary_type": primary_type, "is_pace": is_pace, "is_spin": is_spin,
        # player-facing additions
        "recent_form": recent_form, "matchups": matchups,
        "wicket_setup": wicket_setup, "how_to_play": how_to_play,
        # delivery lists + zones (for figures)
        "raw": raw, "df": df, "legal": legal, "beaten_df": beaten_df,
        "line_zones": line_zones, "length_zones": length_zones,
        "speed_p05": speed_p05, "speed_p95": speed_p95,
        "filters": {"hand": hand, "position": position, "spell": spell, "length_mode": length_mode},
        # what this section is built on when it reads first-class cricket beside Tests, else None
        "fc": fc_topup.counts(df),
        # headline
        "n_balls": n_balls, "n_wkts": n_wkts, "runs": runs_tot,
        "economy": runs_tot / (n_balls / 6) if n_balls else None,
        "bowl_avg": runs_tot / n_wkts if n_wkts else None,
        "strike_rate": n_balls / n_wkts if n_wkts else None,
        "avg_spd": avg_spd, "max_spd_99": max_spd_99,
        "avg_len_m": avg_len_m, "tracked_len_pct": tracked_len_pct,
        "short_pct": short_pct, "common_len_band": common_len_band,
        "new_ball": new_ball, "old_ball": old_ball, "pos_groups": pos_groups,
        "new_ball_share": new_ball_share,
        "movement": movement,
        "round_pct": round_pct, "round_lhb": round_lhb, "round_rhb": round_rhb,
        "slower_ball_pct": slower_ball_pct, "slower_ball_kph": slower_ball_kph,
        "scoring": _scoring,
        "over_round": _over_round(df, line_zones),
        "ball_types": _ball_types,
        "ball_age": ball_age,
        "sequencing": _sequencing(df),
        "seq_patterns": _seq_patterns,
        "repeatability": _repeat,
        "crease": _crease_usage(raw),
        "crease_ref": load_crease_profiles().get(str(bowler_id)),
        "fingerprint": _fingerprint(bowler_id, is_pace, is_spin, recent_vals=_recent_fp),
        # threat
        "beaten_pct": beaten_pct, "false_pct": false_pct, "n_tracked": n_tracked,
        "dismissal_counts": dismissal_counts, "n_dismissals": n_dismissals, "top_dismissal": top_dismissal,
        "dismissal_index": dismissal_index, "threat_dismissal": threat_dismissal,
        "catch_pos_counts": catch_pos_counts, "n_caught": n_caught,
        "caught_behind": caught_behind, "caught_field": caught_field,
        "avg_turn": avg_turn, "avg_drift": avg_drift, "big_turn_pct": big_turn_pct,
        "stock": zone_concentration(legal, line_zones, length_zones, "count"),
        # trends
        "spd_spell1": spd_spell1, "spd_spell2": spd_spell2, "spd_spell3p": spd_spell3p,
        "spd_inn1": spd_inn1, "spd_inn2": spd_inn2,
        "len_spell1": len_spell1, "len_spell2": len_spell2, "len_spell3p": len_spell3p,
        # danger
        "wkt_zone": zone_concentration(df, line_zones, length_zones, "wickets"),
        "run_zone": zone_concentration(df, line_zones, length_zones, "runs"),
        "danger_line": danger_line(df, line_zones),
        "danger_length": _danger_length,
        "danger_cell": _danger_cell,
        "danger_sets": _danger_sets,       # the threat ball per angle (and hand), Tom 12-12-2026
        "threat_balls": _threats,          # the ones stated: per angle only where that is real
        # short ball (pace)
        "sb_wkts": sb_wkts, "sb_runs": sb_runs, "sb_econ": sb_econ, "sb_n": len(short_balls),
    }
