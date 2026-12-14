from cricket_core.config import DATA_SCHEMA  # re-export — single source of truth


def _type_overrides() -> dict:
    import json as _json
    import os as _os
    p = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "data",
                      "bowler_type_overrides.json")
    try:
        return _json.load(open(p, encoding="utf-8"))
    except Exception:
        return {}


_OVERRIDES = _type_overrides()

# {bowler_id: why} — bowlers who switch arms, so one style+hand code can't describe them.
# The warehouse stamps every delivery with the player's registered style and hand, so Tharindu
# Rathnayake's left-arm orthodox balls come through as right-arm off spin. They stay in the macro
# pace/spin groups (the ball is still spin) and drop out of the exact-type reels and profiles,
# which is where showing the wrong bowler actually misleads.
AMBIDEXTROUS_BOWLERS = _OVERRIDES.get("ambidextrous") or {}

# {bowler_id: {"why", "leg": [ids], "off": [ids]}} — spinners who bowl both off spin and leg spin
# with one arm (Saim Ayub, Tom 09-11-2026). Each ball is typed by its coded variation
# (Deliveries.ball_movement_id, lookup 2812): a leg id reads as leg spin, an off id as off spin, and
# any other ball of theirs goes the arm-switchers' way, out of the exact types and into the macro
# spin group. Their registered style is not used, because it is what the feed changed.
PER_BALL_TYPE_BOWLERS = {k: v for k, v in (_OVERRIDES.get("per_ball") or {}).items() if not k.startswith("_")}

# {bowler_id: [ball_movement_id, ...]} — spinners who also bowl seam-up, coded as spin on those balls
# (Labuschagne, Tom 14-12-2026). A ball with one of the listed variations is not spin: it leaves
# every spin set, exact and macro, and stays in the all-bowling figures. It is not moved into pace.
SEAM_UP_SPINNERS = {k: [str(m) for m in (v.get("movement") or [])]
                    for k, v in (_OVERRIDES.get("seam_up") or {}).items() if not k.startswith("_")}


def seam_up_sql(alias: str = "D") -> str:
    """SQL true for a seam-up ball of a SEAM_UP_SPINNERS bowler (false, as 1=0, when there are none)."""
    parts = [f"({alias}.[bowler_id]='{b}' AND {alias}.[ball_movement_id] IN ({', '.join(repr(m) for m in ms)}))"
             for b, ms in SEAM_UP_SPINNERS.items() if ms]
    return "(" + " OR ".join(parts) + ")" if parts else "(1=0)"


def is_seam_up(r) -> bool:
    """The same test on a loaded row (values may be strings)."""
    ms = SEAM_UP_SPINNERS.get(str(r.get("bowler_id")))
    return bool(ms) and str(r.get("ball_movement_id")) in ms

# Player photos come from photos/ (filled by fetch_photos.py off cricket.com.au's static
# host, mapped via photos/ca_ids.csv). The old SharePoint/Graph backend was retired
# 2026-07-15 — no photo config needed any more; see photos.py.
