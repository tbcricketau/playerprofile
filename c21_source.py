"""
c21_source.py — read deliveries from the Cricket-21 local mirror in the WAREHOUSE row shape.

The warehouse holds no Indian domestic cricket at all — no Ranji, no Duleep, no Vijay Hazare — so
India A's measurable record there is 25 A-team first-class matches at 38.5% ball-tracking, and eight
of the players we scout have effectively nothing. Cricket-21 has that cricket, tracked at 98-99%
with video on every ball (`cricket21/docs/INDIA_DOMESTIC.md`).

This module is the third **source**, alongside format and level:

    format  the shape of the game        Test / ODI / T20I
    level   the standard of the game     international / a-team
    source  where the ball record is     warehouse / c21 / both

They are orthogonal. A four-day Australia A pack wants Test format, a-team level, and — for an India
A opponent — both sources, because the two are the same cricket recorded by different vendors.

## Why the coordinates can be trusted

`cricket21/docs/VERIFICATION.md` measured C21's raw line axis against the warehouse at r = -0.14:
the two systems mirror left-handers differently, which is the classic way to publish a plan that is
correct for one hand and backwards for the other. `cricket21/calibrate.py` fits the transform
**per hand** (RHB slope -7.54, LHB +8.51 — opposite signs, which IS the mirroring) and reaches
|r| ~ 0.92 for both.

Checked independently on 2026-09-07, warehouse A-team first-class vs the imported Indian domestic:

    RHB  median  warehouse 344   C21 337      LHB  median  warehouse 172   C21 188
         p90               648       662           p90               625       605

Same convention, same distribution, two unrelated sources. Line and length are safe to pool.

## What C21 does NOT carry

`ball_speed` is present on ~78% of the international-standard fixtures and **0.2% of Ranji**, so a
pace card built off Indian domestic cricket has lengths and lines but no speed. Seam/swing movement,
bowler spell and the batter-missed flag are absent entirely and come back None — the consumers all
treat those as optional. Nothing here invents a value it does not have.

## The sentinel, again

An untracked C21 ball has LengthY at or near 0, which the calibration maps to a CLUSTER around its
per-hand intercept: about **-1810 mm for a right-hander, -2195 for a left-hander** (measured
2026-09-07: RHB -1810.2 / -1798.0 / -1785.9, LHB -2195.4 / -2182.9 / -2145.5 — a spread, not one
magic number, so an equality test would miss most of it). It is **14.9% of right-hand and 15.4% of
left-hand deliveries** in the mirror.

Same trap as the warehouse's -20000, different number and no single value to match on.
`is_tracked_length` excludes the lot because it falls outside (-1000, 16000) — which is why every
consumer must use the RANGE, never `is not None` and never an equality check. Nor trust
`c21_adv_length`, which stamps those balls "Full toss" exactly as the warehouse stamps them 10999.
"""
import json
import math
import os
import re
import sqlite3

from cricket_core.config import project_path

HERE = os.path.dirname(os.path.abspath(__file__))
MIRROR = os.path.join(str(project_path("cricket21")), "data", "cricket21_mirror.sqlite")
PLAYER_MAP = os.path.join(HERE, "data", "c21_player_map.json")

# Competitions this module will serve. Deliberately a list, not "everything in the mirror": the
# mirror also holds Bangladesh and South African domestic cricket pulled for other series, and a
# player's record must not silently acquire it.
#
# "South Africa A in India" added 2026-09-12: India A's two unofficial Tests against South Africa A
# (Oct-Nov 2025) are not in the warehouse at all, and their competition name does not contain
# "India A". Australia A in India 2025 is deliberately NOT added — the warehouse holds it fully
# tracked with video, and C21 has it barely coded.
# Zimbabwe added 2026-09-13. Innocent Kaia had 42 balls against leg spin in the warehouse and not
# one of them in Fairplay storage, so his card carried no playable footage at all — and he was not
# alone. C21 holds Zimbabwe's last 18 months coded with video on every ball, so 59 matches were
# pulled for the VISION (the published numbers were deliberately left alone). These patterns cover
# the 22 competitions that came with them: home series ("... in Zimbabwe"), tours ("Zimbabwe in
# ..."), the A-team fixtures, the domestic tri-series and the T20 World Cup legs they played.
# South Africa widened 2026-09-29 for Marques Ackerman (SA Test squad, no Test record): every
# "South Africa A in ..." tour (India, West Indies, England — unofficial Tests and ODIs), the CSA
# domestic competitions ("CSA " with the trailing space, so it is the competition prefix and not a
# substring of another word) and the SA20. The warehouse holds his SA A tours untracked and none
# of his domestic cricket; C21 has coordinates on nearly every ball.
SERVED_COMPETITIONS = ("Ranji", "Duleep", "Hazare", "Irani", "India A", "South Africa A in",
                       "CSA ", "SA20",
                       # A teams touring South Africa, and a touring side's warm-up there: the
                       # South African batter's first-class cricket at home (Matthew Breetzke,
                       # 15-10-2026: 216 of his 857 balls are Sri Lanka A in 2024)
                       " A in South Africa", "South Africa 4-day Warm-up",
                       "in Zimbabwe", "Zimbabwe in", "Zimbabwe A", "Zimbabwe Twenty20",
                       # "ICC Mens ...", not "T20 World Cup" and not "Mens T20 World Cup": a bare
                       # "T20 World Cup" matched the ICC Womens T20 World Cup 2024 match pulled for
                       # other work, and so does "Mens" — "Womens" contains it. These are substring
                       # tests, so the pattern has to carry the distinguishing prefix. Nothing leaks
                       # today (the reels select by player id), but a loose pattern here is how a
                       # record quietly acquires cricket that is not its own.
                       "ICC Mens T20 World Cup", "T20I Tri-Series",
                       # England's one-day cricket, for James Coles and Eddie Jack (Tom,
                       # 15-11-2026): the counties' Royal London / One-Day Cup and the England Lions
                       # one-dayers. "One-Day Cup 2024" and "2026" carry no other word, so they are
                       # prefixes (SERVED_PREFIXES): as a substring "One-Day Cup 20" would take the
                       # ECB Womens One-Day Cup as well. South Africa A in England is served above.
                       "Royal London One-Day Cup", "One Day Cup (England)", "England Lions",
                       # New Zealand's first-class cricket, for the New Zealand home Test packs (Tom,
                       # 25-11-2026): the Plunket Shield and the NZ A unofficial Tests. The names
                       # carry the side ("New Zealand A in", "New Zealand A v") so the NZ A WOMEN's
                       # series are not matched. "India A in New Zealand" is served by "India A".
                       "Plunket Shield", "New Zealand A in", "New Zealand A v")
# Matched at the START of the competition name (LIKE 'x%'), for names too generic for a substring.
# The T20 Blast names (Coles, Jack and Thomas Rew in the England T20I packs, Tom 16-11-2026) are
# prefixes for the same reason as the One-Day Cup: "Vitality Blast" as a substring also matches
# "Vitality Blast Women". C21 calls it "Vitality Blast 2023"/"2024", "T20 Blast 2025" and
# "Vitality Blast Men 2026". The England Lions T20 series are served by "England Lions" above.
SERVED_PREFIXES = ("One-Day Cup 20", "Vitality Blast 20", "Vitality Blast Men", "T20 Blast 20")

# The old name, kept so nothing that imports it breaks. It was only ever India by accident of what
# had been pulled, and a list called INDIA_DOMESTIC is the last place anyone would look when a
# Zimbabwe reel comes back empty.
INDIA_DOMESTIC = SERVED_COMPETITIONS


def merge_with_warehouse(base, extra):
    """Union ONE player's warehouse rows (`base`) and Cricket-21 rows (`extra`) without counting a
    match twice.

    Some matches are in both. India A's two unofficial Tests in Sri Lanka (June-July 2026) are in
    the warehouse at 0% tracking and in the mirror at 98%, and the loaders simply concatenated the
    two, so Sai Sudharsan's 484 balls there counted as 968 in the four-day pack published
    2026-09-07 — and seven more players the same way (found 2026-09-12). A player plays one match
    on a given start date, so the date is the key. Where both sources hold it, keep the copy with
    more balls for this player, and Cricket-21 on a tie (the tracked copy with video): a match C21
    has barely coded never displaces a fully tracked warehouse one.

    A first-class match can carry a different start date in each source. India A in New Zealand
    (October 2026) is 30-10 in Cricket-21 and 31-10 in the warehouse, the local date against the
    UTC one, and the exact-date key counted Manav Suthar's 46 balls there twice (found 19-12-2026).
    Nobody starts two first-class matches a day apart, so a Cricket-21 first-class date with no
    warehouse match that day takes the warehouse's date one day either side. One-day cricket keeps
    the exact date: a player can play on consecutive days."""
    import datetime
    from collections import Counter
    day = lambda r: str(r.get("match_date") or "")[:10]
    wd = Counter(day(r) for r in base)

    def _near(d):
        try:
            o = datetime.date.fromisoformat(d)
        except ValueError:
            return d
        for n in (o - datetime.timedelta(days=1), o + datetime.timedelta(days=1)):
            if n.isoformat() in wd:
                return n.isoformat()
        return d
    alias = {day(r): _near(day(r)) for r in extra
             if str(r.get("c21_format") or "") in ("First Class", "Test") and day(r) not in wd}
    key = lambda r: alias.get(day(r), day(r))
    cd = Counter(key(r) for r in extra)
    shared = (set(wd) & set(cd)) - {""}
    to_c21 = {d for d in shared if cd[d] >= wd[d]}
    return ([r for r in base if day(r) not in to_c21]
            + [r for r in extra if key(r) not in (shared - to_c21)])

# C21 bowler_type -> the project's bowler_type_simple vocabulary (cricket_core PACE_TYPES/SPIN_TYPES)
_BOWLER_TYPE = {
    "RAF": "Right Fast", "RAFM": "Right Fast",
    "RAM": "Right Medium", "RAMF": "Right Medium",
    "LAF": "Left Fast", "LAFM": "Left Fast",
    "LAM": "Left Medium", "LAMF": "Left Medium",
    "RAO": "Off Spin", "RALB": "Leg Break",
    "SLAO": "Left Orthodox", "LAC": "Left Unorthodox", "SLAW": "Left Unorthodox",
}
# (bowler_style_id, bowler_hand_id) so the batting side's derived CASE agrees with ours
_STYLE_HAND = {
    "Right Fast": ("1", "1"), "Left Fast": ("1", "2"),
    "Right Medium": ("3", "1"), "Left Medium": ("3", "2"),
    "Off Spin": ("4", "1"), "Left Orthodox": ("4", "2"),
    "Leg Break": ("5", "1"), "Left Unorthodox": ("5", "2"),
}
# C21 how_out -> warehouse how_out_id (lookup 2806)
_HOW_OUT = {"Bowled": "4", "Caught": "5", "LBW": "6", "HitWicket": "7", "Hit Wicket": "7",
            "Stump": "8", "Stumped": "8", "RunOut": "9", "Run Out": "9"}
_BOWLER_OUT = {"4", "5", "6", "7", "8"}          # run-out is not the bowler's
# C21 shot_connection -> warehouse shot_quality_id (lookup 2811). Only the ones that carry meaning
# for the false-shot definition are mapped; the rest stay None rather than guess an id.
_SHOT_Q = {"Good contact": "1", "Outside edge": "3", "Inside edge": "4",
           "Hit pad": "6", "Bottom edge": "10", "Top edge": "14", "Shoulder of bat": "17"}

# C21 stroke -> the warehouse stroke NAME, which cricket_core.STROKE_FAMILY then groups.
#
# The two vocabularies barely overlap: of 32 C21 stroke names only five ("Worked", "Flick",
# "Steer", "Slog", "Glance") are warehouse spellings. Passed through raw, every other C21 ball
# produced stroke_family=None, so a batter with 500 C21 balls and 60 warehouse ones would have had
# their "go-to shot" — a headline card fact — derived from the 60, silently. C21 is also FINER than
# the warehouse (Cover/Off/On/Straight/Square Drive all collapse to "Drive"), so this loses detail
# by design rather than inventing a category the warehouse does not have.
_STROKE = {
    "Cover Drive": "Drive", "Off Drive": "Drive", "On drive": "Drive",
    "Straight Drive": "Drive", "Square drive": "Drive", "Inside out": "Drive",
    "Square Cut": "Cut or dab", "Late Cut": "Late cut",
    "Upper Cut": "Cut or dab", "UpperCut": "Cut or dab",
    "Pull shot": "Pull", "Hook Shot": "Hook",
    "Sweep Shot": "Sweep", "Slog Sweep": "Slog sweep", "Reverse Sweep": "Reverse sweep",
    "Paddle Sweep": "Paddle", "Paddle Scoop": "Ramp", "Reverse Paddle Scoop": "Ramp",
    "Switch": "Switch hit",
    "Push": "Pushed", "Leg Glance": "Glance", "PickUp": "Flick",
    "Frontfoot defensive": "Forward defence", "Backfoot defensive": "Backward defence",
    "Defense": "Forward defence", "Intentional Padding": "Padded",
    # already warehouse spellings, listed so the map is the whole vocabulary in one place
    "Worked": "Worked", "Flick": "Flick", "Steer": "Steer", "Slog": "Slog", "Glance": "Glance",
}


def _s(v):
    """Warehouse rows arrive as strings, including the literal 'None'. Match that exactly, or the
    consumers' `not in (None, 'None', ...)` guards behave differently for C21 rows."""
    return "None" if v is None else str(v)


def available() -> bool:
    return os.path.exists(MIRROR)


def _connect():
    if not available():
        raise FileNotFoundError(
            f"no Cricket-21 mirror at {MIRROR} — run cricket21/bulk_import.py (or the India pull "
            f"in cricket21/docs/INDIA_DOMESTIC.md) before asking for source='c21'")
    return sqlite3.connect(f"file:{MIRROR}?mode=ro", uri=True)


def player_map() -> dict:
    """{warehouse_player_id: {"c21_ids": [...], "name": str}} — built by build_c21_player_map.py.

    C21 ids are its own namespace, so nothing joins without this. It is a FILE, not a name match at
    query time, because a name match that silently misses returns zero rows and reads as "this
    player has no data" — which is exactly how Saransh Jain was reported as having none when he has
    2,535 first-class deliveries."""
    if not os.path.exists(PLAYER_MAP):
        return {}
    with open(PLAYER_MAP, encoding="utf-8") as fh:
        return json.load(fh)


_FMT_MATCH = {                       # our format -> C21 mirror `format` values
    "Test": ("First Class",),
    "ODI": ("List A", "ODI", "One Day"),
    "T20I": ("T20", "T20I"),
    "T20": ("T20", "T20I"),
}


def _rows(pid, role, fmt):
    """Raw mirror rows for one player in one format. `role` is 'bowler' or 'striker'."""
    pm = player_map().get(str(pid))
    if not pm:
        return []
    fmts = _FMT_MATCH.get(fmt, ("First Class",))
    # A Cricket-21 player id belongs to ONE of its two databases, multi-day or white-ball, and the
    # same number is a different person in the other: 6314 is Devdutt Padikkal in white-ball and
    # Imran Qayyum in multi-day, 3330 is Hardik Pandya and Ashar Zaidi (found 2026-09-12). The
    # mirror holds matches from both, so an id list with no database attached attributes another
    # player's balls as soon as both men appear in it. Take the list for the database this
    # format's matches came from; the old mixed list is only a fallback for entries not yet split.
    key = "c21_ids_multiday" if any(f in ("First Class", "Test") for f in fmts) else "c21_ids_white"
    idl = pm[key] if key in pm else pm.get("c21_ids")
    if not idl:
        return []
    ids = ",".join(str(int(i)) for i in idl)
    comps = " OR ".join([f"m.competition_name LIKE '%{k}%'" for k in INDIA_DOMESTIC]
                        + [f"m.competition_name LIKE '{k}%'" for k in SERVED_PREFIXES])
    fl = " OR ".join(f"m.format = '{f}'" for f in fmts)
    col = "bowler_id" if role == "bowler" else "striker_id"
    q = f"""
    SELECT d.*, m.match_date, m.competition_name, m.format AS m_format,
           m.team_a, m.team_b, m.venue AS m_venue
    FROM deliveries d JOIN matches m ON m.match_id = d.match_id
    WHERE d.{col} IN ({ids}) AND ({comps}) AND ({fl})
    ORDER BY m.match_date, d.match_innings, d.over, d.ball_in_over
    """
    con = _connect()
    con.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in con.execute(q)]
    finally:
        con.close()


# Where a Cricket-21 match was played, from its competition name. The mirror carries a ground
# but no country, and every row used to be stamped "India" — true when the mirror held only Indian
# domestic cricket, false since it gained Zimbabwe (09-13) and South Africa (09-29): Ackerman's CSA
# clips were labelled as played in India. A tour reads "X in Y …" (Y is the host; "England A" is
# played in England); a domestic competition is recognised by its prefix. Anything else is left
# unknown rather than guessed — a tri-series or a world event names no host.
_DOMESTIC_COUNTRY = (("CSA ", "South Africa"), ("SA20", "South Africa"),
                     ("Ranji", "India"), ("Duleep", "India"), ("Irani", "India"),
                     ("Vijay Hazare", "India"),
                     ("Royal London One-Day Cup", "England"), ("One-Day Cup 20", "England"),
                     ("One Day Cup (England)", "England"),
                     ("Vitality Blast", "England"), ("T20 Blast", "England"),
                     ("Bangladesh Cricket League", "Bangladesh"),
                     ("National Cricket League", "Bangladesh"),
                     ("Zimbabwe Twenty20", "Zimbabwe"), ("Plunket Shield", "New Zealand"))
_TOUR_HOST = re.compile(r"\bin ([A-Z][A-Za-z]*(?: [A-Z][A-Za-z]*)*?)(?: A)?"
                        r"(?= unofficial| Test| ODI| T20I| T20| Series| \d|$)")


def venue_country(competition_name):
    """The host country of a Cricket-21 competition, or 'None' when the name does not say."""
    n = str(competition_name or "").strip()
    for prefix, country in _DOMESTIC_COUNTRY:
        if n.startswith(prefix):
            return country
    m = _TOUR_HOST.search(n)
    return m.group(1) if m else "None"


def competition_names(rows):
    """Short reader-facing names for the competitions a player's C21 rows come from, most balls
    first: "CSA 4-Day", "South Africa A tours", "Ranji Trophy"."""
    from collections import Counter
    c = Counter()
    for r in rows:
        n = str(r.get("competition") or "")
        if " A in South Africa" in n:
            n = "A-team series in South Africa"     # not "Sri Lanka A tours": the batter is at home
        elif " A in New Zealand" in n:
            n = "A-team series in New Zealand"      # India A at New Zealand's home, not "India A tours"
        elif n.startswith("New Zealand A v "):
            n = "New Zealand A series"              # "New Zealand A v Australia A Unofficial Test Series"
        elif " A in " in n:
            n = n.split(" in ", 1)[0] + " tours"
        elif n.startswith("CSA ") and "Day" in n:
            n = "CSA 4-Day"
        elif "Blast" in n:
            n = "T20 Blast"                         # three names over four seasons, one competition
        elif "Lions" in n:
            n = "England Lions"
        else:
            n = re.sub(r"\s+(Division\s+\w+\s+)?\d{4}(/\d{2})?$", "", n).strip()
        c[n] += 1
    return [n for n, _ in c.most_common() if n]


def record_phrase(rows):
    """'first-class cricket (CSA 4-Day, South Africa A tours)' — what a body of C21 rows IS, for a
    card or report that has to say so because the pack's own level holds nothing for the player."""
    from collections import Counter
    fm = Counter(str(r.get("c21_format") or "") for r in rows).most_common(1)
    kind = {"First Class": "first-class", "List A": "List A", "T20": "domestic T20"}.get(
        fm[0][0] if fm else "", "domestic")
    comps = competition_names(rows)
    if kind.startswith("domestic") and "England Lions" in comps:
        # "domestic and England Lions T20 cricket (T20 Blast, SA20)", the wording Tom chose for the
        # one-day packs (15-11-2026), with the Lions named once
        kind = kind.replace("domestic", "domestic and England Lions", 1)
        comps = [c for c in comps if c != "England Lions"]
    return f"{kind} cricket" + (f" ({', '.join(comps[:3])})" if comps else "")


def footage_words(rows):
    """How a pack footnote names a body of Cricket-21 domestic footage: "Domestic T20", "Domestic
    and Lions T20", "First-class" — short, capitalised, before the word "footage"."""
    from collections import Counter
    fm = Counter(str(r.get("c21_format") or "") for r in rows).most_common(1)
    f = fm[0][0] if fm else ""
    if f == "First Class":
        return "First-class"
    kind = {"List A": "one-day", "T20": "T20"}.get(f, "")
    lions = any("Lions" in str(r.get("competition") or "") for r in rows)
    return ("Domestic and Lions" if lions else "Domestic") + (f" {kind}" if kind else "")


# Cricket-21's wagon wheel is a 600 px ground image with the striker at (300, 233) and the bowler
# down the image — straight drives land at y ≈ 584, square shots at y ≈ 233 (median of 1,960
# and 13,030 coded strokes), and a right-hander's cuts and cover drives sit at x < 300 while
# pulls and glances sit at x > 300, mirrored for a left-hander. (0, 0) is "no shot plotted"
# (9,087 scoring balls). `calibrate.py` never fitted these against the warehouse (the physical
# pair is empty in the overlapping matches), so every C21 row shipped with no placement and
# Ackerman's wagon wheel rendered "no hit data". Mapped here to the warehouse's BATTER-RELATIVE
# polar pair instead: 0° toward the bowler, +ve = the batter's off side, length as a share of
# the ground radius. Verified per stroke on the whole mirror, 30-09-2026.
_WW_CX, _WW_CY, _WW_R = 300.0, 233.0, 300.0


def _wagon_polar(r, lhb):
    x, y = r.get("c21_wagonwheel_x"), r.get("c21_wagonwheel_y")
    if x is None or y is None or (x == 0 and y == 0):
        return None, None
    dx, dy = float(x) - _WW_CX, float(y) - _WW_CY
    img = math.degrees(math.atan2(dx, dy))          # 0 = down the image = toward the bowler
    ang = img if lhb else -img                        # viewer's left is a right-hander's off side
    if ang <= -180:
        ang += 360
    return round(ang, 1), round(min(110.0, math.hypot(dx, dy) / _WW_R * 100), 1)


def _over_from_1(v):
    """A mirror over number (0 = the first over) as the warehouse writes it (1 = the first over)."""
    try:
        return int(v) + 1
    except (TypeError, ValueError):
        return None


def _to_warehouse(r):
    """One mirror row -> the warehouse row shape the loaders return (all values strings).

    Only fields C21 actually holds are populated. Everything else is 'None' — the same literal the
    warehouse driver produces — so a consumer cannot tell a missing C21 field from a missing
    warehouse one, and no downstream guard needs to know where the row came from."""
    bt = _BOWLER_TYPE.get(str(r.get("bowler_type") or "").strip())
    style, hand = _STYLE_HAND.get(bt, (None, None))
    wide = r.get("wide_runs") or 0
    nb = r.get("noball_runs") or 0
    how = _HOW_OUT.get(str(r.get("how_out") or "").strip())
    dismissed = str(r.get("dismissal") or "") == "1"
    lhb = str(r.get("striker_hand") or "").strip().upper().startswith("L")
    otw = str(r.get("over_or_round") or "")
    ww_ang, ww_len = _wagon_polar(r, lhb)
    return {
        "match_id": _s(r.get("match_id")), "delivery_id": _s(r.get("delivery_id")),
        "striker_id": _s(r.get("striker_id")), "bowler_id": _s(r.get("bowler_id")),
        "match_date": _s(r.get("match_date"))[:10],
        "season": _s(r.get("match_date"))[:4], "gender_id": "1",
        "match_length_id": "None", "match_name": _s(r.get("competition_name")),
        "match_innings": _s(r.get("match_innings")),
        # Cricket-21 counts overs from 0 (its "Overs" field reads 0.1 for the first ball: 1,007 of
        # the mirror's 1,009 innings start at over 0) and the warehouse from 1. Passed through as it
        # was until 15-11-2026, every C21 ball sat one over early: the first over fell out of the
        # powerplay reel (over_n 0 is in no phase) and the 40th was read as the death.
        "over": _s(_over_from_1(r.get("over"))), "ball_in_over": _s(r.get("ball_in_over")),
        "bowler_spell": "None", "match_day": _s(r.get("match_day")),
        "striker_batting_position": "None",
        "over_the_wicket": ("True" if otw.startswith("Over") else
                            ("False" if otw.startswith("Round") else "None")),
        "bowler_variation": "None",
        "legal_ball": "0" if (wide or nb) else "1",
        "wide_runs": _s(wide), "noball_runs": _s(nb), "bat_score": _s(r.get("bat_score") or 0),
        "hit_to_x_physical": _s(r.get("hit_to_x")), "hit_to_y_physical": _s(r.get("hit_to_y")),
        "hit_to_length": _s(ww_len), "hit_to_angle": _s(ww_ang),
        "bowler_dismissal": "1" if (dismissed and how in _BOWLER_OUT) else "0",
        "striker_dismissed": "1" if dismissed else "0",
        "how_out_id": _s(how),
        "shot_quality_id": _s(_SHOT_Q.get(str(r.get("shot_connection") or "").strip())),
        "stroke_id": "None", "stroke": _s(_STROKE.get(str(r.get("stroke") or "").strip())),
        "batter_missed_id": "None",
        "ball_speed": _s(r.get("ball_speed")),
        "pitch_line": _s(r.get("pitch_line")), "pitch_length": _s(r.get("pitch_length")),
        "pitch_line_coded": "None", "pitch_length_coded": "None",
        "at_stumps_line": _s(r.get("at_stumps_line")),
        "at_stumps_height": _s(r.get("at_stumps_height")),
        "movement_in_air": "None", "movement_off_pitch": "None",
        "movement_in_air_group_swing_id": "None", "movement_off_pitch_group_seam_id": "None",
        "ball_movement_id": "None", "ball_movement": "None",
        "release_line_unmirrored": "None", "release_height": "None", "bounce_angle_delta": "None",
        "striker_hand_id": "2" if lhb else "1",
        "striker_hand": "Left hand" if lhb else "Right hand",
        "bowler_style_id": _s(style), "bowler_hand_id": _s(hand),
        "bowler_type_simple": _s(bt),
        "bowler_pace_spin": "Spin" if str(r.get("pace_spin")) == "2" else "Pace",
        "bowler_pace_spin_id": _s(r.get("pace_spin")),
        # The warehouse's pre-bucketed zone groups are deliberately NOT synthesised. They are a
        # lookup id space we do not own, and an untracked ball is assigned the fullest bucket in
        # them — the defect documented in CLAUDE.md. Consumers that bin by coordinate work as-is;
        # anything reading a group column gets None and falls through its own gate.
        "pitch_length_group_pace": "None", "pitch_length_group_pace_2": "None",
        "pitch_line_group_pace": "None", "pitch_length_group_spin": "None",
        "pitch_line_group_spin": "None", "pitch_length_group_pace_1_id": "None",
        "pitch_length_group_pace_2_id": "None", "pitch_line_group_pace_id": "None",
        "pitch_length_group_spin_1_id": "None", "pitch_line_group_spin_id": "None",
        "venue_country": venue_country(r.get("competition_name")), "venue_city": _s(r.get("m_venue")),
        "competition": _s(r.get("competition_name")),
        # C21 serves its own clips directly; there is no Fairplay blob for this cricket, so the
        # clip_stem path must not be given something that looks resolvable.
        "video_file_name": "None", "c21_video_url": _s(r.get("video_url")),
        "source": "c21",
        # the mirror's own format — "First Class" / "List A" / "T20" are domestic or A-team, while
        # "Test" / "ODI" / "T20I" are internationals C21 happens to hold (Zimbabwe's). A senior
        # pack must say so only for the former (see domestic_rows).
        "c21_format": _s(r.get("m_format")),
    }


_INTERNATIONAL = ("Test", "ODI", "T20I", "WODI", "WT20I")


def domestic_rows(rows):
    """The C21 rows that are NOT international cricket — the ones a senior pack has to label."""
    return [r for r in rows if r.get("source") == "c21"
            and str(r.get("c21_format") or "") not in _INTERNATIONAL]


def load_bowler_deliveries(bowler_id, fmt="Test"):
    """C21 deliveries bowled by this player, in the warehouse row shape."""
    return [_to_warehouse(r) for r in _rows(bowler_id, "bowler", fmt)]


def load_batter_deliveries(batter_id, fmt="Test"):
    """C21 deliveries faced by this player, in the warehouse row shape."""
    return [_to_warehouse(r) for r in _rows(batter_id, "striker", fmt)]


# ── Is a Cricket-21 clip actually there? ──────────────────────────────────────────
# The vendor path is CONSTRUCTED from the mirror, never confirmed, and the host answers a missing
# clip with a valid ~1.5 KB stub (sometimes behind a redirect) or a 404 rather than an error a
# browser would explain. Every builder took a C21 url on trust until 02-10-2026: Marques Ackerman's
# reels in the South Africa Test packs carried 16 dead clips across 83 reels — five of twelve in
# some dismissal reels — and Tom found them by clicking. A Fairplay stem was always probed; a C21
# url never was.
STUB_BYTES = 5000          # the stub is ~1.5 KB; the smallest real clip seen is ~1 MB (11 s, 720p)
_URL_PLAYS: dict = {}


def url_plays(url, tries=3):
    """Does this Cricket-21 clip url serve footage? Asks for two bytes, follows redirects, and reads
    the total size. A 404/410 or a body under STUB_BYTES is a definite no and is remembered. Any
    other failure is retried and then RAISED — a network blip must not quietly erase footage from
    a build (the same rule `cricket_core.video` follows for Fairplay since 01-10-2026)."""
    if url in _URL_PLAYS:
        return _URL_PLAYS[url]
    import time
    import urllib.error
    import urllib.request
    err = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"Range": "bytes=0-1",
                                                       "User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=40) as r:
                total = (r.headers.get("Content-Range") or "").rsplit("/", 1)[-1]
                size = int(total) if total.isdigit() else int(r.headers.get("Content-Length") or 0)
            _URL_PLAYS[url] = size >= STUB_BYTES
            return _URL_PLAYS[url]
        except urllib.error.HTTPError as e:
            if e.code in (404, 410):
                _URL_PLAYS[url] = False
                return False
            err = e
        except Exception as e:
            err = e
        time.sleep(2 * (i + 1))
    raise RuntimeError(f"Cricket-21 gave no answer for a clip after {tries} tries "
                       f"({type(err).__name__}: {str(err)[:80]}) — not read as missing")


def probe_urls(urls, workers=16):
    """Answer `url_plays` for many urls at once, so a filter over hundreds of rows costs seconds,
    not one round trip each. Non-C21 urls are ignored."""
    todo = [u for u in dict.fromkeys(urls) if u and "cricket-21.com" in u and u not in _URL_PLAYS]
    if todo:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(workers) as ex:
            list(ex.map(url_plays, todo))
    return len(todo)


def clip_ref(row, stem=None):
    """What a playlist item should carry for this delivery: {"clip_stem": …} or {"url": …} or {}.

    Fairplay clips are stored extension-less and resolved with a fresh read SAS at bake time, so
    they travel as a STEM. C21 serves its own clips from hdvod.cricket-21.com at a complete,
    unauthenticated URL — there is nothing to resolve and no SAS to mint — so they travel as a
    finished `url`. `publish_site._refresh_playlists` only touches items that have a `clip_stem`,
    so a direct url passes through every refresh untouched, which is what we want: re-stamping it
    would corrupt it.

    Pass the already-computed Fairplay `stem` if you have one; this only reaches for C21 when there
    is no Fairplay clip, so a warehouse delivery is never displaced by a mirror one."""
    if stem:
        return {"clip_stem": stem}
    u = row.get("c21_video_url")
    if u and u not in (None, "None", "none", ""):
        return {"url": u}
    return {}


# bowler_type_simple -> the pack's bowler GROUP vocabulary (build_opponent_about._CLIP_GROUPS)
_GROUP_OF = {"Right Fast": "right_pace", "Right Medium": "right_pace",
             "Left Fast": "left_pace", "Left Medium": "left_pace",
             "Off Spin": "off_spin", "Leg Break": "leg_spin",
             "Left Orthodox": "left_orthodox", "Left Unorthodox": "left_unorthodox"}


def _reverse_player_map():
    """{('multiday'|'white', c21_id): warehouse_id}. A C21 id names a different person in each of
    its two databases, so the reverse map is keyed by database as well as id."""
    rev = {}
    for wid, pm in player_map().items():
        for key, db in (("c21_ids_multiday", "multiday"), ("c21_ids_white", "white")):
            for cid in pm.get(key) or []:
                rev[(db, str(int(cid)))] = str(wid)
        for cid in pm.get("c21_ids") or []:          # unsplit legacy entries: either database
            for db in ("multiday", "white"):
                rev.setdefault((db, str(int(cid))), str(wid))
    return rev


def delivery_facts(delivery_ids):
    """{delivery_id: {hand, fmt, striker, bowler, group}} for C21 deliveries — everything
    audit_pack_hands needs to check a reel it cannot look up in the warehouse. `striker` and
    `bowler` are WAREHOUSE ids resolved through the player map (None when unmapped), `fmt` is the
    coarse red/white word `audit_pack_hands._series_fmt` speaks, `group` the pack's bowler-group
    vocabulary.

    Without this the hand audit sees a C21 clip, fails to resolve it, and either drops the reel
    (making an unscoped reel look clean) or refuses the publish. A gate that cannot see half the
    footage is the "gate that only checks what it was built to check" failure again."""
    ids = [str(i) for i in delivery_ids if str(i).strip()]
    if not ids or not available():
        return {}
    out, rev = {}, _reverse_player_map()
    con = _connect()
    try:
        for i in range(0, len(ids), 800):
            chunk = ids[i:i + 800]
            marks = ",".join("?" * len(chunk))
            q = (f"SELECT d.delivery_id, d.striker_hand, m.format, d.striker_id, d.bowler_id, "
                 f"d.bowler_type FROM deliveries d JOIN matches m ON m.match_id = d.match_id "
                 f"WHERE d.delivery_id IN ({marks})")
            for did, hand, fmt, sid, bid, btype in con.execute(q, chunk):
                lhb = str(hand or "").strip().upper().startswith("L")
                f = str(fmt or "")
                coarse = ("Test" if "class" in f.lower() or "Test" in f
                          else "ODI" if ("list a" in f.lower() or "ODI" in f or "One Day" in f)
                          else "T20" if "T20" in f else "")
                db = "multiday" if coarse == "Test" else "white"
                simple = _BOWLER_TYPE.get(str(btype or "").strip())
                out[str(did)] = {
                    "hand": "lhb" if lhb else "rhb", "fmt": coarse,
                    "striker": rev.get((db, str(sid))) if sid is not None else None,
                    "bowler": rev.get((db, str(bid))) if bid is not None else None,
                    "group": _GROUP_OF.get(simple),
                }
    finally:
        con.close()
    return out


def coverage(pid, fmt="Test"):
    """(bowling balls, batting balls) available for a player — for a gate to decide whether to
    reach for C21 at all, without loading the rows."""
    return len(_rows(pid, "bowler", fmt)), len(_rows(pid, "striker", fmt))


# ── A short ODI record read with domestic cricket, and Cricket-21 beside it ─────────
# domestic_topup.py reads a player with a short ODI record at level "with-domestic": their ODIs plus
# the warehouse's domestic one-day series. James Coles and Eddie Jack came into the England ODI squad
# on 13-11-2026 with no ODIs and no vision at all, and Cricket-21 holds their county one-day cricket
# and their England Lions one-dayers with a clip on nearly every ball. Tom, 15-11-2026: their
# figures and reels read both. A map entry with "with_domestic": true is that switch: wherever such a
# player is read with domestic cricket and asked for the warehouse alone, the loaders read
# source "both" instead (one copy of a match for the numbers, both for the clips). It is per player
# and explicit because the warehouse-only default is what every other card was built on.
_WITH_DOMESTIC = "with-domestic"


def reads_with_domestic(pid):
    """Does this player's Cricket-21 cricket join their record whenever it is read with domestic?"""
    return bool((player_map().get(str(pid)) or {}).get("with_domestic"))


# ── A short Test record read with first-class cricket, and Cricket-21 beside it ─────
# fc_topup reads a short Test section with the player's first-class cricket at level
# "with-first-class", and the warehouse holds no Indian domestic cricket. Harsh Dubey had 0 Test
# balls and 522 first-class in the warehouse, and his batting card was empty (about 190 balls in all
# cricket), while the mirror holds 453 balls faced and 1,240 bowled in the Ranji Trophy, Duleep
# Trophy, Irani Cup and the A-team unofficial Tests. Tom, 19-12-2026, India Tests 2027: Cricket-21's
# first-class cricket joins the top-up for the thin players named. A map entry with
# "first_class": true is that switch, per player for the same reason as with_domestic.
_WITH_FIRST_CLASS = "with-first-class"          # fc_topup.LEVEL


def reads_first_class(pid):
    """Does this player's Cricket-21 first-class cricket join a Test read topped up with first-class?"""
    return bool((player_map().get(str(pid)) or {}).get("first_class"))


def source_for(pid, level, source="warehouse", fmt="ODI"):
    """The source a loader should read: "both" for a switched-on player read from the warehouse
    alone in one of three bodies of cricket, otherwise the source it was given.

    - ODI at the with-domestic level: their senior one-day cricket (Tom, 15-11-2026).
    - The pooled "T20" scope, which already holds the counties' T20 cricket in the warehouse
      without footage: their T20 Blast, England Lions T20s and SA20 (Tom, 16-11-2026, for the
      England T20I packs). A match the warehouse holds is counted once (merge_with_warehouse).
    - Test at the with-first-class level, for a "first_class" player: their Ranji, Duleep and Irani
      cricket and the A-team Tests the warehouse lacks (Tom, 19-12-2026). Counted once the same way.

    Nothing else: "T20I" (internationals) is what an ODI pack's powerplay and death reels borrow,
    and a Test middle-overs borrow is red-ball, so neither reaches county cricket through this."""
    if source != "warehouse":
        return source
    if level == _WITH_FIRST_CLASS and str(fmt) == "Test" and reads_first_class(pid):
        return "both"
    if not reads_with_domestic(pid):
        return source
    if level == _WITH_DOMESTIC and str(fmt) == "ODI":
        return "both"
    if str(fmt).upper() == "T20":
        return "both"
    return source


def is_a_team(competition_name):
    """Is this C21 competition an A-team's (England Lions, South Africa A touring)?"""
    n = str(competition_name or "")
    return "Lions" in n or " A in " in n or n.startswith(("England A ", "South Africa A "))


def a_team_rows(rows):
    """The C21 rows of A-team cricket, for a card that has to name it ("… England Lions one-day")."""
    return [r for r in rows if r.get("source") == "c21" and is_a_team(r.get("competition"))]


def non_international_ids(delivery_ids):
    """The C21 delivery ids among these whose match is not an international in the mirror (county,
    domestic or A-team cricket), as strings."""
    ids = [str(i) for i in delivery_ids if i not in (None, "", "None")]
    if not ids or not available():
        return set()
    out = set()
    con = _connect()
    try:
        for i in range(0, len(ids), 800):
            chunk = ids[i:i + 800]
            q = (f"SELECT d.delivery_id, m.format FROM deliveries d JOIN matches m ON m.match_id = d.match_id "
                 f"WHERE d.delivery_id IN ({','.join('?' * len(chunk))})")
            for did, fmt in con.execute(q, chunk):
                if str(fmt or "") not in _INTERNATIONAL:
                    out.add(str(did))
    finally:
        con.close()
    return out


def innings_lengths(keys):
    """{(match_id, innings): the last over reached, 1-based} for C21 innings, whoever bowled it —
    what build_over_split asks the warehouse for its own matches."""
    keys = [(str(m), str(i)) for m, i in keys]
    if not keys or not available():
        return {}
    mids = sorted({m for m, _i in keys})
    out = {}
    con = _connect()
    try:
        for i in range(0, len(mids), 500):
            chunk = mids[i:i + 500]
            q = (f"SELECT match_id, match_innings, MAX([over]) FROM deliveries "
                 f"WHERE match_id IN ({','.join('?' * len(chunk))}) GROUP BY match_id, match_innings")
            for m, inn, o in con.execute(q, chunk):
                if o is not None:
                    out[(str(m), str(inn))] = int(o) + 1
    finally:
        con.close()
    return {k: v for k, v in out.items() if k in set(keys)}
