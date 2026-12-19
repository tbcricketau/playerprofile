"""
batting_loaders.py — warehouse queries for the batting profile, in any format.

Mirrors data_loaders.py (bowling) but keyed on striker_id.  Everything is returned
as strings (run_query stringifies) — parse in batter_profile.process_batting_rows.

Scope = one FORMAT at one LEVEL, via Matches.series_id -> Series.name, same as the bowling
loaders. `level` is "international" (default) or "a-team" — format is the shape of the game,
level is its standard, and pooling the two is how an Australia A pack ends up quoting senior
Test numbers.  match_length_id is NOT used for scope (it mixes Tests with domestic
first-class).  `fmt` defaults to "Test" everywhere, so every existing caller is unchanged.

The format scope helpers are IMPORTED from data_loaders rather than redefined — the bowling side
already owns the T20 pooling rule (all major leagues, neutralised by league strength), and a second
copy here would drift the moment that list changes.
"""
import streamlit as st

from cricket_core.warehouse import set_conn_cursor, run_query
from config import DATA_SCHEMA, AMBIDEXTROUS_BOWLERS, PER_BALL_TYPE_BOWLERS, seam_up_sql
from data_loaders import _scope


def _intl_test(alias: str = "M", fmt: str = "Test", level: str = "international") -> str:
    """Retained name, now format- and level-aware. Prefer passing both at the call site."""
    return _scope(fmt, alias, level)

# Derived bowler-type CASE (who the batter is facing) — reused from the bowling side.
# Arm-switchers are caught FIRST: the feed codes every one of their balls with one registered
# style+hand, so they'd otherwise land wholesale in an exact type they only bowl half the time.
# 'Ambi Spin' keeps them in the macro spin group and out of the four exact spin types.
# A per-ball bowler (config.PER_BALL_TYPE_BOWLERS) is typed by each ball's coded variation first,
# and whatever is left of theirs reads 'Ambi Spin' the same way.
_AMBI_IDS = ", ".join(f"'{i}'" for i in AMBIDEXTROUS_BOWLERS) or "''"


def _per_ball_case() -> str:
    out = []
    for bid, rule in PER_BALL_TYPE_BOWLERS.items():
        for kind, right, left in (("leg", "Leg Break", "Left Unorthodox"), ("off", "Off Spin", "Left Orthodox")):
            ids = ", ".join(f"'{i}'" for i in rule.get(kind) or [])
            if ids:
                for hand, name in (("1", right), ("2", left)):
                    out.append(f"WHEN D.[bowler_id]='{bid}' AND D.[bowler_style_id] IN ('4','5') AND "
                               f"D.[bowler_hand_id]='{hand}' AND D.[ball_movement_id] IN ({ids}) THEN '{name}'")
        out.append(f"WHEN D.[bowler_id]='{bid}' AND D.[bowler_style_id] IN ('4','5') THEN 'Ambi Spin'")
    return "\n        ".join(out)


# A spinner's seam-up ball coded as spin (config.SEAM_UP_SPINNERS, Labuschagne) reads 'Other' first:
# in no pace or spin set, still in the all-bowling figures.
_BOWLER_TYPE_CASE = f"""
    CASE
        WHEN {seam_up_sql('D')} AND D.[bowler_style_id] IN ('4','5') THEN 'Other'
        {_per_ball_case()}
        WHEN D.[bowler_id] IN ({_AMBI_IDS}) AND D.[bowler_style_id] IN ('4','5') THEN 'Ambi Spin'
        WHEN D.[bowler_style_id] IN ('1','2') AND D.[bowler_hand_id]='1' THEN 'Right Fast'
        WHEN D.[bowler_style_id] IN ('1','2') AND D.[bowler_hand_id]='2' THEN 'Left Fast'
        WHEN D.[bowler_style_id]='3' AND D.[bowler_hand_id]='1' THEN 'Right Medium'
        WHEN D.[bowler_style_id]='3' AND D.[bowler_hand_id]='2' THEN 'Left Medium'
        WHEN D.[bowler_style_id]='4' AND D.[bowler_hand_id]='1' THEN 'Off Spin'
        WHEN D.[bowler_style_id]='4' AND D.[bowler_hand_id]='2' THEN 'Left Orthodox'
        WHEN D.[bowler_style_id]='5' AND D.[bowler_hand_id]='1' THEN 'Leg Break'
        WHEN D.[bowler_style_id]='5' AND D.[bowler_hand_id]='2' THEN 'Left Unorthodox'
        ELSE 'Other' END
"""


def load_batters(min_runs: int = 500, fmt: str = "Test",
                 level: str = "international") -> list:
    """Batters with >= min_runs off the bat in that format's internationals."""
    conn, cur = set_conn_cursor()
    q = f"""
    SELECT D.[striker_id]                              AS batter_id,
           MAX(P.[name])                               AS player_name,
           MAX(P.[surname])                            AS last_name,
           COUNT(*)                                    AS balls,
           SUM(CAST(D.[bat_score] AS int))             AS runs
    FROM [{DATA_SCHEMA}].[Deliveries] AS D
    JOIN [{DATA_SCHEMA}].[Matches] AS M ON D.[match_id] = M.[match_id]
    LEFT JOIN [{DATA_SCHEMA}].[Players] AS P ON D.[striker_id] = P.[player_id]
    WHERE {_scope(fmt, 'M', level)} AND D.[striker_id] IS NOT NULL
    GROUP BY D.[striker_id]
    HAVING SUM(CAST(D.[bat_score] AS int)) >= {min_runs}
    ORDER BY SUM(CAST(D.[bat_score] AS int)) DESC
    """
    rows = run_query(q, conn, cur)
    conn.close()
    return rows


def search_batters(term: str, fmt: str = "Test", level: str = "international") -> list:
    """Fuzzy name search over that format's batters (>=200 runs)."""
    conn, cur = set_conn_cursor()
    safe = term.replace("'", "''")
    q = f"""
    SELECT D.[striker_id] AS batter_id,
           MAX(P.[name]) AS player_name,
           COUNT(*) AS balls, SUM(CAST(D.[bat_score] AS int)) AS runs
    FROM [{DATA_SCHEMA}].[Deliveries] AS D
    JOIN [{DATA_SCHEMA}].[Matches] AS M ON D.[match_id] = M.[match_id]
    LEFT JOIN [{DATA_SCHEMA}].[Players] AS P ON D.[striker_id] = P.[player_id]
    WHERE {_scope(fmt, 'M', level)}
      AND (P.[surname] LIKE '%{safe}%' OR P.[name] LIKE '%{safe}%')
    GROUP BY D.[striker_id]
    HAVING SUM(CAST(D.[bat_score] AS int)) >= 200
    ORDER BY SUM(CAST(D.[bat_score] AS int)) DESC
    """
    rows = run_query(q, conn, cur)
    conn.close()
    return rows


@st.cache_data(ttl=3600)
def load_batter_info(batter_id: str, fmt: str = "Test",
                     level: str = "international") -> dict:
    """Name + primary team (most-faced batting team IN THIS FORMAT) for the header.

    The team subquery is format-scoped like every other loader here. Unscoped it answered "across
    all cricket", which is usually the same national side but is a franchise for a player whose
    domestic volume outweighs their international — and an `fmt` argument that changed nothing
    would be worse than no argument at all."""
    conn, cur = set_conn_cursor()
    q = f"""
    SELECT TOP 1 P.[name] AS player_name,
        (SELECT TOP 1 T.[team_name]
         FROM [{DATA_SCHEMA}].[Deliveries] D2
         JOIN [{DATA_SCHEMA}].[Matches] M2 ON D2.[match_id] = M2.[match_id]
         JOIN [{DATA_SCHEMA}].[Teams] T ON D2.[team_batting_id] = T.[team_id]
         WHERE D2.[striker_id] = '{batter_id}' AND {_scope(fmt, 'M2', level)}
         GROUP BY T.[team_name] ORDER BY COUNT(*) DESC) AS team_name
    FROM [{DATA_SCHEMA}].[Players] P
    WHERE P.[player_id] = '{batter_id}'
    """
    rows = run_query(q, conn, cur)
    conn.close()
    if not rows:
        # No warehouse record at all — a reserved 99xxxxxxx id for a player only Cricket-21 has
        # (Yash Rathod, Nachiket Bhute). Without this the report was titled "Batter 990010366".
        # Warehouse style is "Surname, Other names", which the report filename is built from.
        import c21_source
        nm = (c21_source.player_map().get(str(batter_id)) or {}).get("name") or ""
        if nm:
            first, _sep, last = nm.rpartition(" ")
            return {"player_name": f"{last}, {first}" if first else last, "team_name": ""}
    return rows[0] if rows else {}


def load_batter_deliveries(batter_id: str, fmt: str = "Test",
                           level: str = "international",
                           source: str = "warehouse", dedupe: bool = True) -> list:
    """`source` is the third axis beside format and level: 'warehouse' | 'c21' | 'both'.
    The warehouse holds no Indian domestic cricket, so an India A batter can have nothing
    there and hundreds of tracked balls in Cricket-21 (see c21_source)."""
    if source not in ("warehouse", "c21", "both"):
        raise ValueError(f"unknown source {source!r} — warehouse | c21 | both")
    # A player whose short Test sections read first-class cricket (fc_topup, Tom 01-12-2026): the
    # read is widened to their first-class cricket and the under-300 rule is applied here, by the
    # bowler's exact type, so no builder has to ask for it.
    import fc_topup
    if fc_topup.reads(batter_id, fmt, level):
        rows = _load_batter_deliveries(batter_id, fmt, fc_topup.LEVEL, source, dedupe)
        return fc_topup.prepare(rows, "bat")
    return _load_batter_deliveries(batter_id, fmt, level, source, dedupe)


def _load_batter_deliveries(batter_id, fmt, level, source, dedupe):
    # a player read with domestic cricket whose Cricket-21 cricket joins it, whatever the builder
    # asked for (c21_source.source_for): their one-day cricket (James Coles, Tom 15-11-2026) and, in
    # the pooled T20 scope, their T20 Blast and Lions T20s (16-11-2026), and in a Test read topped up
    # with first-class, their Ranji and Duleep cricket (19-12-2026)
    if source == "warehouse" and (level in ("with-domestic", "with-first-class") or str(fmt).upper() == "T20"):
        import c21_source
        source = c21_source.source_for(batter_id, level, source, fmt)
    if source != "warehouse":
        import c21_source
        extra = c21_source.load_batter_deliveries(batter_id, fmt=fmt)
        if source == "c21":
            return extra
        base = _warehouse_batter_rows(batter_id, fmt, level)
        # STATISTICS dedupe, CLIPS do not — see the same note in data_loaders. A match in both
        # sources counts once for the numbers, but its footage exists twice over and both copies
        # are worth showing, so clip builders pass dedupe=False.
        rows = c21_source.merge_with_warehouse(base, extra) if dedupe else base + extra
        return sorted(rows, key=lambda r: str(r.get("match_date") or ""))
    return _warehouse_batter_rows(batter_id, fmt, level)


@st.cache_data(ttl=3600)
def _warehouse_batter_rows(batter_id: str, fmt: str, level: str) -> list:
    """Every delivery faced by the batter in that format, with the fields the profile needs.
    Cached per process like the bowling loader — batting_loaders had no caching at all, and
    render_batting_report builds the profile three times per report."""
    conn, cur = set_conn_cursor()
    q = f"""
    SELECT
        D.[match_id], D.[match_innings], D.[over], D.[ball_in_over],
        D.[team_batting_id], D.[team_bowling_id],
        D.[striker_batting_position],
        D.[legal_ball], D.[bat_score], D.[wide_runs], D.[noball_runs],
        D.[striker_dismissed], D.[batter_dismissal], D.[how_out_id], D.[batter_out_id],
        D.[stroke_id], L_str.[description] AS stroke,
        D.[shot_quality_id],
        D.[off_bat_angle], D.[off_bat_speed],
        D.[hit_to_angle], D.[hit_to_x_physical], D.[hit_to_length],
        D.[striker_movement_id], L_sm.[description] AS striker_movement,
        D.[ball_speed], D.[ball_movement_id],
        D.[pitch_line], D.[pitch_length], D.[at_stumps_line], D.[at_stumps_height],
        D.[movement_in_air], D.[movement_off_pitch],
        D.[movement_in_air_group_swing_id], D.[movement_off_pitch_group_seam_id],
        D.[over_the_wicket],
        D.[striker_hand_id], L_sh.[description] AS striker_hand,
        D.[bowler_id], D.[bowler_hand_id], D.[bowler_style_id],
        D.[bowler_pace_spin_id], L_bps.[description] AS bowler_pace_spin,
        {_BOWLER_TYPE_CASE} AS bowler_type_simple,
        D.[delivery_id], D.[video_file_name], M.[match_length_id],
        S.[name] AS season, SR.[gender_id], SR.[name] AS competition,
        CONVERT(VARCHAR(10), M.[match_date], 120) AS match_date
    FROM [{DATA_SCHEMA}].[Deliveries] AS D
    JOIN [{DATA_SCHEMA}].[Matches] AS M ON D.[match_id] = M.[match_id]
    LEFT JOIN [{DATA_SCHEMA}].[Seasons] AS S ON M.[season_id] = S.[season_id]
    LEFT JOIN [{DATA_SCHEMA}].[Series] AS SR ON M.[series_id] = SR.[series_id]
    LEFT JOIN [{DATA_SCHEMA}].[Lookups] AS L_str ON L_str.[lookup_type_id]=24 AND L_str.[id]=D.[stroke_id]
    LEFT JOIN [{DATA_SCHEMA}].[Lookups] AS L_sh  ON L_sh.[lookup_type_id]=10 AND L_sh.[id]=D.[striker_hand_id]
    LEFT JOIN [{DATA_SCHEMA}].[Lookups] AS L_bps ON L_bps.[lookup_type_id]=2805 AND L_bps.[id]=D.[bowler_pace_spin_id]
    LEFT JOIN [{DATA_SCHEMA}].[Lookups] AS L_sm  ON L_sm.[lookup_type_id]=2812 AND L_sm.[id]=D.[striker_movement_id]
    WHERE D.[striker_id] = '{batter_id}' AND {_scope(fmt, 'M', level)}
    ORDER BY M.[match_date], D.[match_innings], D.[over], D.[ball_in_over]
    """
    rows = run_query(q, conn, cur)
    conn.close()
    # five Tests whose lengths read about 4 m short: their length is untracked (cricket-core
    # config.OFFSET_LENGTH_MATCHES, 13-12-2026)
    from cricket_core.charts import untrack_offset_lengths
    untrack_offset_lengths(rows)
    # plus matches the warehouse has not loaded yet (cricviz_source; see data_loaders)
    import cricviz_source
    return cricviz_source.merge(rows, cricviz_source.batter_rows(batter_id, fmt, level))


@st.cache_data(ttl=3600)
def load_batter_innings(batter_id: str, fmt: str = "Test",
                        level: str = "international") -> list:
    """Per-innings aggregation for the share-of-runs metric: the batter's off-bat runs
    and balls in each innings, the team's off-bat innings total, and the match total
    (both teams) — computed in SQL so we don't pull every ball twice.

    For a player whose short Test sections read first-class cricket (fc_topup) these are the innings
    of both. `build_batter_profile` keeps the ones its own rows come from."""
    import cricviz_source
    import fc_topup
    level = fc_topup.level_for(batter_id, fmt, level)
    conn, cur = set_conn_cursor()
    # A batter with no balls in this scope gets no innings, and the query below is not asked. Thomas
    # Rew has county T20s in the warehouse and no T20Is, and for him it scanned every T20I innings
    # and hit the 120 s timeout on every try (16-11-2026). Everyone else runs the query unchanged.
    has = run_query(f"""
    SELECT TOP 1 D.[match_id] FROM [{DATA_SCHEMA}].[Deliveries] D
    JOIN [{DATA_SCHEMA}].[Matches] M ON D.[match_id] = M.[match_id]
    WHERE D.[striker_id] = '{batter_id}' AND {_scope(fmt, 'M', level)}""", conn, cur)
    if not has:
        conn.close()
        return cricviz_source.batter_innings(batter_id, fmt, level)
    q = f"""
    WITH inn AS (
        SELECT D.[match_id], D.[match_innings],
               SUM(CAST(D.[bat_score] AS int)) AS team_bat,
               SUM(CASE WHEN D.[striker_id] = '{batter_id}' THEN CAST(D.[bat_score] AS int) ELSE 0 END) AS his_runs,
               SUM(CASE WHEN D.[striker_id] = '{batter_id}' AND D.[legal_ball]='1' THEN 1 ELSE 0 END) AS his_balls,
               MAX(CASE WHEN D.[striker_id] = '{batter_id}' AND D.[striker_dismissed]='1' THEN 1 ELSE 0 END) AS his_out
        FROM [{DATA_SCHEMA}].[Deliveries] D
        JOIN [{DATA_SCHEMA}].[Matches] M ON D.[match_id] = M.[match_id]
        WHERE {_scope(fmt, 'M', level)}
          AND D.[match_id] IN (SELECT DISTINCT match_id FROM [{DATA_SCHEMA}].[Deliveries] WHERE striker_id='{batter_id}')
        GROUP BY D.[match_id], D.[match_innings]
    ),
    match_tot AS (
        SELECT match_id, SUM(team_bat) AS match_bat FROM inn GROUP BY match_id
    )
    SELECT i.[match_id], i.[match_innings], i.[team_bat], i.[his_runs], i.[his_balls], i.[his_out],
           mt.[match_bat]
    FROM inn i JOIN match_tot mt ON i.match_id = mt.match_id
    WHERE i.his_balls > 0
    ORDER BY i.[match_id], i.[match_innings]
    """
    rows = run_query(q, conn, cur)
    conn.close()
    return rows + cricviz_source.batter_innings(batter_id, fmt, level)


@st.cache_data(ttl=3600)
def load_batter_catch_positions(batter_id: str, fmt: str = "Test",
                                level: str = "international") -> dict:
    """Where THIS batter's caught dismissals in that format were taken: {delivery_id: fielding_position_id}.
    The catcher is the DeliveryFielders row with fielder_catch = 1; unrecorded (0/28/NULL) -> None.
    Mirror of data_loaders.load_bowler_catch_positions, keyed on the striker being out caught."""
    import fc_topup
    level = fc_topup.level_for(batter_id, fmt, level)       # first-class catches too, for those rows
    conn, cur = set_conn_cursor()
    q = f"""
    SELECT D.[delivery_id] AS delivery_id, DF.[fielder_event_position_id] AS pos_id
    FROM [{DATA_SCHEMA}].[Deliveries] AS D
    JOIN [{DATA_SCHEMA}].[Matches] AS M ON D.match_id = M.match_id
    JOIN [{DATA_SCHEMA}].[DeliveryFielders] AS DF
        ON DF.delivery_id = D.delivery_id AND DF.fielder_catch = 1
    WHERE D.[striker_id] = '{batter_id}' AND {_scope(fmt, 'M', level)}
      AND D.[striker_dismissed] = '1' AND D.[how_out_id] = '5'
    """
    rows = run_query(q, conn, cur)
    conn.close()
    import cricviz_source
    out = {r["delivery_id"]: (None if r["pos_id"] in (None, "None", "0", "28") else r["pos_id"])
           for r in rows}
    out.update(cricviz_source.batter_catch_positions(batter_id, fmt, level))
    return out


# Back-compat: the Test-only name every existing caller used. New code should call load_batters.
def load_test_batters(min_runs: int = 500) -> list:
    return load_batters(min_runs, fmt="Test")
