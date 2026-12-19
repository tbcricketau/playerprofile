"""fc_topup.py — a short Test record read with the player's first-class cricket, section by section
(Tom, 01-12-2026, the New Zealand home Tests).

Glenn Phillips had 47 Test balls against left-arm pace, so his card had no plan and his web report
no Left-arm pace tab, while CricViz counted 420 first-class balls. The warehouse held 170 of the
missing ones all along (NZ domestic since October 2020, the County Championship, the A-team
unofficial Tests): every loader scopes a Test read to "International Tests M" and never asked. The
other 200 are the Plunket Shield before the warehouse's coverage starts and an England v New
Zealand A match, which `cricviz_source.py pull-fc` caches from the CricViz Data API, untracked.

Tom's calls that day (atq):

- **A section under 300 Test balls adds first-class cricket, and says so first.** A section is what
  one card, tab or reel is about: a batter against one bowler type, a bowler to one hand, or the
  whole record ("All"). Each stands alone. Tom Latham against right-arm pace (5,950 Test balls) is
  Tests only while his leg-spin section (224) adds his first-class balls.
- **Bowlers as well as batters**, by the hand they are bowling to.
- **The CricViz-only matches are part of the same build.**

It is switched on per series: `"first_class_topup": true` on the series.json entry, and every player
in that entry's tiers, reports and pin is read this way by the two delivery loaders
(`batting_loaders.load_batter_deliveries`, `data_loaders.load_bowler_deliveries`) whenever a builder
asks for their Tests at level "international". No builder passes a flag, so none can forget one.

Two steps, because sections nest:

1. `fine(rows, role)`, in the loader. At the finest grain (a batter's exact bowler type, a bowler's
   striker hand) a section with 300 or more Test balls loses its first-class rows there and then.
   Any code that filters the loader's rows to one type or one hand has the rule already.
2. `section(rows)`, wherever a coarser section is formed (All, all pace, all spin, both hands):
   Tests alone from 300 Test balls, everything otherwise. `batter_profile.build_batter_profile` and
   `profile.build_profile` call it, so every profile is right. Code that pools the loader's rows
   itself must call it too.

A first-class row carries `fc == "1"` (`mark`). `counts` and `label` say what a section is built on.
Outcomes and lengths from first-class cricket are the player's own, so unlike a borrowed bowling
shape nothing here is a stand-in for somebody else.
"""
import json
import os
from collections import Counter
from contextlib import contextmanager

HERE = os.path.dirname(os.path.abspath(__file__))
FLOOR = 300                      # domestic_topup.FLOOR, build_opponent_about.TEST_FLOOR: the full-profile floor
LEVEL = "with-first-class"       # cricket_core.config.SERIES_LEVELS
TEST_SERIES = "International Tests M"

_GROUP = {"Right Fast": "right_pace", "Right Medium": "right_pace", "Left Fast": "left_pace",
          "Left Medium": "left_pace", "Off Spin": "off_spin", "Left Orthodox": "left_orthodox",
          "Leg Break": "leg_spin", "Left Unorthodox": "left_unorthodox"}
_players = None


def players() -> frozenset:
    """Every opposition player of a series switched on in series.json, as string ids."""
    global _players
    if _players is None:
        ids = set()
        try:
            doc = json.load(open(os.path.join(HERE, "series.json"), encoding="utf-8"))
        except (OSError, ValueError):
            doc = []
        entries = doc if isinstance(doc, list) else (doc.get("series") or list(doc.values()))
        for e in entries:
            if not isinstance(e, dict) or not e.get("first_class_topup"):
                continue
            ids |= {str(k) for k in (e.get("tiers") or {})}
            ids |= {str(r.get("id")) for g in (e.get("groups") or []) for r in (g.get("reports") or []) if r.get("id")}
            ids |= {str(k) for k in (e.get("withdrawn") or {})}
        _players = frozenset(ids)
    return _players


def reads(player_id, fmt="Test", level="international") -> bool:
    """Is this read one the rule applies to: a switched-on player's Tests at the senior level."""
    return str(fmt) == "Test" and level == "international" and str(player_id) in players()


def level_for(player_id, fmt="Test", level="international") -> str:
    """The level a loader should query for this read."""
    return LEVEL if reads(player_id, fmt, level) else level


def is_fc(r) -> bool:
    return r.get("fc") == "1"


def mark(rows):
    """Stamp every row `fc` "1" (first-class, not a Test) or "0". A warehouse row is told by its
    series name, a Cricket-21 row by the mirror's format, a pulled CricViz row arrives stamped."""
    for r in rows:
        if r.get("fc") in ("0", "1"):
            continue
        if r.get("source") == "c21":
            r["fc"] = "0" if str(r.get("c21_format") or "") in ("Test",) else "1"
        else:
            comp = str(r.get("competition") or "")
            r["fc"] = "1" if comp not in ("", "None", TEST_SERIES) else "0"
    return rows


def _day(r):
    import datetime
    try:
        return datetime.date.fromisoformat(str(r.get("match_date"))[:10]).toordinal()
    except ValueError:
        return None


def one_copy(rows):
    """Drop a pulled first-class match the warehouse also holds. `cricviz_source` skips a match the
    warehouse lists under its CricViz id, and this covers one it holds without that id: nobody
    starts two first-class matches within a day of each other, so a pulled match whose date is
    within a day of one of the player's warehouse matches is the same match."""
    held = {_day(r) for r in rows if r.get("source") != "cricviz"} - {None}
    if not held:
        return rows
    near = held | {d - 1 for d in held} | {d + 1 for d in held}
    return [r for r in rows if not (r.get("source") == "cricviz" and is_fc(r) and _day(r) in near)]


def no_footage(rows):
    """Take the clip names off every first-class row, keeping them under `fc_video_file_name` and
    `fc_c21_video_url`. Reels stay on Test footage (01-12-2026): a first-class clip under a button
    that says "Wickets" or "Scoring shots" would not say what it is, and every reel builder makes
    its clip from these two columns, so this one step fences all of them. Fairplay holds almost
    none of the Plunket Shield in any case (1 of 25 matches sampled, none of 25 county matches).
    A reel of first-class footage is a new reel kind with its own label, to be built as one."""
    for r in rows:
        if is_fc(r):
            for k in ("video_file_name", "c21_video_url"):
                if k in r and r[k] not in (None, "None"):
                    r["fc_" + k] = r[k]
                    r[k] = "None"
    return rows


_BEFORE = None


def cut_before(date):
    """Cut every read in this process at `date` (ISO, every match on or after it dropped) BEFORE
    the under-FLOOR rule counts Test balls. A builder that cuts its record (`--before`) must call
    this: cutting after the load is too late, since the rule has already chosen Tests alone or
    Tests with first-class on the uncut count. Found 10-12-2026: Perth's Test balls took Rachin
    Ravindra to 311 Test balls to left-handers, the loader dropped his first-class balls, and the
    cut then left 237 Test balls and nothing else, where the rule gives 237 plus first-class."""
    global _BEFORE
    _BEFORE = date or None


@contextmanager
def cutting(date):
    """`cut_before` for the loads inside a with-block, then back to what it was. For a builder that
    takes `before` per call (build_batter_profile, render_batting_report, build_pack_extras' entries)
    rather than once per process. No date leaves the process's cut as it is."""
    global _BEFORE
    prev = _BEFORE
    if date:
        _BEFORE = date
    try:
        yield
    finally:
        _BEFORE = prev


def prepare(rows, role):
    """What a loader does to the rows it read at LEVEL: cut at the process's date if one is set,
    stamp, keep one copy of a match, take the footage off the first-class rows, apply the
    under-FLOOR rule at the finest grain."""
    if _BEFORE:
        rows = [r for r in rows if (r.get("match_date") or "") < _BEFORE]
    return fine(no_footage(one_copy(mark(rows))), role)


def _legal(r) -> bool:
    if "is_legal" in r:
        return bool(r["is_legal"])
    return r.get("legal_ball") in ("1", "True", "true")


def _bat_key(r):
    return _GROUP.get(str(r.get("bowler_type_simple") or ""), "other")


def _bowl_key(r):
    if "is_lhb" in r:
        return "lhb" if r["is_lhb"] else "rhb"
    return "lhb" if (str(r.get("striker_hand_id")) == "2" or "left" in str(r.get("striker_hand") or "").lower()) else "rhb"


def fine(rows, role):
    """The rule at the finest grain, applied where the rows are loaded. `role` is "bat" (sections
    by the bowler's exact type) or "bowl" (sections by the striker's hand)."""
    key = _bat_key if role == "bat" else _bowl_key
    tests = Counter(key(r) for r in rows if not is_fc(r) and _legal(r))
    return [r for r in rows if not is_fc(r) or tests[key(r)] < FLOOR]


def section(rows):
    """The rule for one section's rows: Tests alone from FLOOR Test balls, everything otherwise.
    Rows with no first-class cricket in them come back as they are."""
    if not any(is_fc(r) for r in rows):
        return rows
    if sum(1 for r in rows if not is_fc(r) and _legal(r)) >= FLOOR:
        return [r for r in rows if not is_fc(r)]
    return rows


def _comp_word(r):
    n = str(r.get("competition") or "")
    if n == "NZ Domestic 1st Class M" or "Plunket" in n:
        return "Plunket Shield"
    if "County Championship" in n:
        return "County Championship"
    if n == "Aus Domestic 1st Class M" or "Sheffield" in n:
        return "Sheffield Shield"
    # India's first-class cricket, read from Cricket-21 (c21_source.reads_first_class, 19-12-2026)
    for word in ("Ranji Trophy", "Duleep Trophy", "Irani Cup"):
        if word.split()[0] in n:
            return word
    return "A-team and tour matches"


def counts(rows):
    """What a section is built on, or None when it holds no first-class cricket:
    {"test", "fc", "first", "last", "comps"} in legal balls, the first-class years and the
    competitions by size."""
    fc = [r for r in rows if is_fc(r) and _legal(r)]
    if not fc:
        return None
    years = [int(str(r.get("match_date"))[:4]) for r in fc if str(r.get("match_date") or "")[:4].isdigit()]
    comps = [c for c, _n in Counter(_comp_word(r) for r in fc).most_common()]
    return {"test": sum(1 for r in rows if not is_fc(r) and _legal(r)), "fc": len(fc),
            "first": min(years) if years else None, "last": max(years) if years else None, "comps": comps}


def label(rec, against=""):
    """The first line of a topped-up section, from `counts`. `against` names the section: "against
    left-arm pace", "to left-handers", or nothing for the whole record.

    "Short Test record against left-arm pace (47 balls). These figures add 170 balls of first-class
    cricket (Plunket Shield, County Championship), 2020 to 2026."
    "No Test balls against leg spin. These figures are 271 balls of first-class cricket (Plunket
    Shield), 2021 to 2026." """
    if not rec:
        return ""
    ag = f" {against}" if against else ""
    span = ""
    if rec.get("first"):
        span = f", {rec['first']}" if rec["first"] == rec["last"] else f", {rec['first']} to {rec['last']}"
    what = f"first-class cricket ({', '.join(rec['comps'][:3])})" if rec.get("comps") else "first-class cricket"
    b = lambda n: f"{n:,} ball{'' if n == 1 else 's'}"
    if not rec["test"]:
        return f"No Test balls{ag}. These figures are {b(rec['fc'])} of {what}{span}."
    return f"Short Test record{ag} ({b(rec['test'])}). These figures add {b(rec['fc'])} of {what}{span}."


def plan_label(rec, against):
    """The same, for a list of points where only the plan line is this section's: "The plan against
    left-arm pace reads 47 Test balls and 170 balls of first-class cricket (Plunket Shield)." """
    if not rec:
        return ""
    what = f"first-class cricket ({', '.join(rec['comps'][:3])})" if rec.get("comps") else "first-class cricket"
    b = lambda n: f"{n:,} ball{'' if n == 1 else 's'}"
    if not rec["test"]:
        return f"The plan {against} reads {b(rec['fc'])} of {what}, no Test balls."
    return f"The plan {against} reads {b(rec['test']).replace(' ball', ' Test ball')} and {b(rec['fc'])} of {what}."


def sample_words(rec, plural="Tests"):
    """How a sample line names the cricket: "Tests", "Tests and first-class", "First-class"."""
    if not rec:
        return plural
    return "First-class" if not rec["test"] else f"{plural} and first-class"
