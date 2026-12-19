# playerprofile — Claude Guidelines

> Parent guidelines at `C:\Projects\CLAUDE.md` apply (no pandas/numpy, Python via `py -3.12`,
> Opta light theme, progress board). Warehouse guide: `../cricket-core/DATAWAREHOUSE.md` —
> read before any query. Shared code (charts/theme/lookups/warehouse/video) comes from the
> **cricket-core** package — the old local `charts.py`/`theme.py`/`sql_functions.py` copies
> are gone; import `cricket_core.*` instead.

## What this project is

Opposition scouting — player profiles (Test bowling + batting reports, ODI/T20 profiles)
and the published scouting-reports site. The main Streamlit app is bowling-profile centred;
report builders (`report.py`, `t20_report.py`, `odi_report.py`, `batting_report.py`) and
`publish_site.py` generate the hosted site (github.com/tbcricketau/scouting-reports,
refreshed by the "Scouting Reports Refresh" scheduled task via `refresh_site.bat`).
Other fronts have their own plan docs: `WEBAPP_PLAN.md`, `FIELD_PLAN.md`, `VIDEO_PLAN.md`,
`BATTING_PLAN.md`, `PACK_MAINTENANCE_PLAN.md`, `CHANGELOG.md`. Before a report leans on a player's FC/ODI/T20 numbers to
say anything about Tests, read **`CROSSFORMAT_TRANSLATION.md`** — what translates (tempo/rates)
and what must not be projected (averages, wicket rates), with the measured environment ratios.

## ⛔ The coaches' fields and notes — back them up first, prove nothing was lost last (Tom, 09-11-2026)

Every field and note a coach saves in the planner, on the Bowling plans and Batting plans cards
and on a hub pack's top note lives in one place: the `fieldplans` schema of the sign-in database
(`playerpacks/fieldstore.py`). No build can make it again. The database is Basic tier, so Azure's
own backups go back 7 days. Tom: under no circumstances can it be lost. As of 09-11 it holds
James Franklin's 15 England ODI fields and 3 notes, and Tom's own.

- **No build writes to it.** Only the planner app does, and the app never overwrites blind, never
  hard-deletes and keeps every save as a revision. Keep it that way. A script that writes to
  `fieldplans` is a new rule to put to Tom first.
- **Every box build script starts with `playerpacks/fieldbackup.py backup` and ends with
  `fieldbackup.py diff <that copy>`**, which exits 1 if any row or revision is gone or went back a
  version. `box_sq_0911.sh` is the pattern. A cron job on the box also takes a copy every six hours
  (`~/bin/fieldplans_backup.sh`, copies in `~/bak/fieldplans`, never deleted).
- **Hiding is losing, as far as a coach can tell.** A field is keyed (planner series, pack,
  player), so a player taken off a page, a renamed pack key, a changed `planner_series` or a
  re-ordered seed slot leaves the work in the store and off every page. Before removing anyone or
  renaming a key, run `fieldbackup.py who <ids>` and tell Tom what it finds. The seed slots are
  positional (`whiteball_fields.phase_fields`), so the GPS files under the cards and the planner
  must stay the same.
- **The way back**: `fieldbackup.py history <field_id>`, then `restore <field_id> <version>`
  (or `restore-notes <series> <pack> <player> <version>`), with `--from <copy>` for a row gone from
  the store altogether. A restore adds a version on top and never rewrites history. It is a dry run
  until `--apply`. All six paths were tested against the live store on 09-11 under a throwaway
  series, `zz_restore_test`, which no page reads.

## Every series build ends with three reports to Tom (Tom, 19-12-2026)

From the India Tests on, for every series. Collect them as the build runs and put them at the end
of the build report. Tom makes the call on each, so report, do not fix on your own judgement:

1. **Thin samples.** Any player, type tab, plan or picture built on a small sample: who, which
   section, how many balls, and whether it already reads first-class cricket. Tom decides how the
   data is supplemented (a new source such as Cricket-21's Ranji Trophy is his call).
2. **Wrong bowler types in playlists.** A reel must hold only the type it names. Report any clip
   the vision gate or the hand audit flags, and any reel that fell back to a wider family.
3. **Matches that need camera-angle QA.** Multi-camera matches holding the series' players whose
   cameras are not QA'd (`vision.match_cameras`: no human rows, or rows in `review`), front-on
   vision first (`behind_batter`). The QA is done in footageanalysis `qa_angle_index.py`.

**Publish targets are always named (Tom, 19-12-2026).** "Publish to Scouting" (coaches only, the
`coach/` paths and the planner) or "publish to players" (the hub packs, and opening a series on
`/admin/players`). Ask before every publish to players, one at a time: a pack built on a provisional
squad shows who is in contention. Ask before the first publish to Scouting of a series too.

**Setup:** `.\setup.ps1` (venv + requirements incl. `-e ../cricket-core`).
**Run:** `.\venv\Scripts\python.exe run.py` — starts Streamlit on port 8060.

## File structure (core app)

| File | Purpose |
|------|---------|
| `app.py` | Main Streamlit app — team → bowler selector, full profile layout |
| `data_loaders.py` | `@st.cache_data(ttl=3600)` SQL queries (see below) |
| `config.py` | Project config (`DATA_SCHEMA` re-exported from `cricket_core.config`) |
| `run.py` | Launch shim (local port 8060) |
| `photos/` | Drop `{bowler_id}.jpg` here for player photos; placeholder shown otherwise |

Charts come from `cricket_core.charts` (`pitch_scatter_map`, `beehive`, `speed_violin`,
`spell_bar`, `danger_zone`, `spell_summary_df`, …) and the theme from
`cricket_core.theme.apply_theme()`.

## Data loaders

All use `@st.cache_data(ttl=3600)` and return `list[dict]` with **all values as strings** (including `None` → the string `"None"`).

- **Scope = official international Tests only** — all loaders filter on `Matches.series_id → Series.name = "International Tests M"` (via `cricket_core.config.international_series_sql("Test")`), **not** `match_length_id` (which mixes Tests with Sheffield Shield and inflates tallies). Verified to reproduce official Test records.
- **`load_test_teams()`** — teams that appear as bowling side in international Tests
- **`load_team_bowlers(team_id)`** — bowlers with ≥60 legal balls in Tests for that team; returns `bowler_id`, `player_name`, `last_name`, `balls`
- **`load_bowler_deliveries(bowler_id, dev_limit=0)`** — all Test deliveries for the bowler; `dev_limit` caps rows for fast local testing

Key columns returned by `load_bowler_deliveries`:

| Column | Notes |
|--------|-------|
| `bowler_spell` | Spell number within innings (1 = opening spell) |
| `legal_ball` | `"1"` = legal delivery |
| `bowler_dismissal` | `"1"` = wicket on this delivery |
| `batter_missed_id` | Non-`"None"` = batter missed the ball (spin miss-zone analysis) |
| `ball_speed` | Pre-bounce speed in km/h (string → `float`) |
| `pitch_line`, `pitch_length` | Raw coordinates in **mm** — divide by 1000 for metres |
| `at_stumps_line`, `at_stumps_height` | Ball position at stump face in mm |
| `pitch_line_group_pace` | Categorical line zone (lookup_type_id 2823) |
| `pitch_length_group_pace` | Categorical length zone (lookup_type_id 2819) |
| `pitch_length_group_pace_2` | Finer length grouping (lookup_type_id 2820) |
| `pitch_line_group_spin` | Spin line zone (lookup_type_id 2824) |
| `pitch_length_group_spin` | Spin length zone (lookup_type_id 2821) |
| `striker_hand` | Text description — check `.lower()` contains `"left"` for LHB |
| `bowler_type_simple` | Derived CASE expression — `"Right Fast"`, `"Off Spin"`, etc. |

## Critical: string-valued rows

`run_query_to_df` returns everything as strings. Always:
- Boolean columns: `r.get("legal_ball") in ("1", "True", "true")`
- Numeric columns: `float(v)` inside try/except (or use `_safe_float`)
- Null check: `r.get("col") not in (None, "None", "none", "", "nan")`

The `_process_rows()` function in `app.py` handles all this enrichment and adds parsed fields (`is_legal`, `is_wicket`, `is_lhb`, `is_miss`, `ball_speed_n`, `pitch_line_m`, `at_stumps_line_m`, etc.).

## Coordinate conventions

- DB stores `pitch_line` / `at_stumps_line` as **positive = off side**
- `_process_rows()` **negates** line values: `pitch_line_m = -ln / 1000`
- After negation: **negative = off side** (left on chart for RHB, right for LHB)
- For LHB views (`flip_x=True`), zone boundaries are mirrored in the sidebar sliders

## Shot direction: `hit_to_angle` is BATTER-RELATIVE, and half the readers assumed it wasn't (30-09-2026)

Tom asked whether the left-handers' wagon wheels in the Test packs had off and leg the right way
round. They did. **Every right-hander's was inverted**, and had been since the wheel was written.

`hit_to_angle` / `hit_to_length` is batter-relative: 0 = straight down the ground, **positive = the
batter's off side for either hand**. `cricket_core.charts.wagon_wheel_zones` bucketed positive as a
right-hander's *leg* side, and the LHB label set happens to put off-side names on positive x — so
left-handers came out right by accident. Proven on the coded stroke names (a pull must land on the
leg side, a cut on the off) rather than by eye, because a wheel with the sides swapped looks exactly
as plausible as the right one:

| | before | after |
|---|---|---|
| Bavuma (RHB) drives | Mid-Wicket 163 · Mid-On 138 | Cover · Mid-Off |
| Bavuma pulls / glances | Cover 37 · Third Man 25 | Square Leg · Fine Leg |
| de Zorzi (LHB) drives / pulls | Mid-Off 49, Cover 48 / Square Leg 9 | unchanged |

Four other readers made the opposite mistake — treating the angle as absolute and **negating it for
a left-hander**, which inverted the left-handers instead: `batter_profile._hit_side` and
`profile._hit_side` (the off/leg run split in the facts and phase text), `report._off_leg_runs` (the
wagon read line) and `field_engine._br_angle`, which mirrored every left-hander's **run flow**, so
the stock-variant fit and the floating fielder in Suggested Fields were chosen on the wrong side
while the diagram — which mirrors correctly — looked right. All read the angle as-is now.

The one place a mirror IS needed is the absolute physical pair `hit_to_x_physical` (+ve = a
right-hander's off), which `charts.wagon_xy_relative` negates for a left-hand **row** before anything
else sees it. `batter_profile` never fills `hit_y_n`, so batting rows are polar-only; bowling rows
mix both sources per delivery, which is why the normalisation is per row. `charts.wagon_sector(r,
is_lhb)` exposes the bucketing so the stroke cross-tab can be re-run without a figure.

**A zero `hit_to_length` means no placement was recorded**, and the angle is then 0 too — which
reads as a perfect straight drive. It is **~16% of scoring balls**, whole series at a time (Bavuma
259 of 1,631, mostly 2021-22 and 2022-23; de Zorzi 87 of 514), nearly all singles. The wheel, both
`_hit_side`s and `field_engine._br_angle` now skip them; before, they filled Mid-On/Mid-Off
(Bavuma's Mid-On 539 → 243) and every "scores mainly down the ground" fact.
`referencebuilder/scripts/build_field_trigger_norms.py` bucketed the same zeros as `straight`; since
30-09 its shares are of **placed** runs (`placed_runs` in the CSV). It moved real decisions: in Tests
124 batter cells newly trip R3 and 132 stop (de Zorzi and Verreynne vs pace stop; Markram vs spin and
Bosch vs pace start), and the Test straight-share medians fell 2–5 points.

**The build machine had never had `field_trigger_norms.csv`**, and `field_engine._load_csv` read a
missing file as an empty table — so R2, R3 and R6 silently never fired on any Suggested Field the box
rendered, every South Africa Test report since 29-09 included. The file is now in `shared_data.py`'s
`packs` set, and a missing field reference file raises instead.

**Two more wheel rules, found 01-10-2026 when Tom compared de Zorzi's report with
presentationbuilder's individual pack** (which redraws the wheel with the same function from its
own query, on the laptop). The data on both machines was identical ball for ball; the wheels still
differed by four runs.
- **A boundary shot goes to the wedge nearer straight, for either hand** (`charts._sector_for`).
  Angles are whole degrees, so shots sit exactly on a 45° line routinely, and the sin/cos/atan2
  round trip made 45 into 44.999… on Linux and 45.0 on Windows — the box and the laptop disagreed —
  while the half-open test gave a 45° shot to Cover for a left-hander and Mid-Off for a
  right-hander. Same convention as `lookups.field_sector`.
- **A batter's wheel counts their own runs.** The shared wheel adds wide and no-ball runs, which is
  right for a bowler's runs conceded; `batter_profile` now zeroes those two aliases.

**A network blip used to erase clips for a whole build** (fixed 01-10-2026). `cricket_core.video`
read any exception from a clip probe as "not in storage" and cached it, so the 01-10 pack build
silently dropped **47 head-to-head reels** whose clips all resolve — the gates passed, because a
reel that isn't there has nothing wrong with it; the tell was the reel count (1,804 → 1,757). Now
only a 404 is "missing"; anything else is retried, never cached, and counted in
`video.probe_errors()`, and `build_player_site` exits non-zero if that count is not zero. **Compare
the reel count with the last publish** — a drop with no data change is this, or something like it.

**Fixing a LIVE pack mid-series: `--before`, and a fact-only card patch.** The South Africa ODI
cards were built 23-09 and ODIs were played 24-09 and 27-09, so a plain rebuild would have re-pointed
every batter reel at those games (the h2h hazard below, on the card reels) and moved every figure.
`build_batter_profile`, `render_batting_report`, `build_batting_reports` and `build_overview` take
`before` (ISO date): every match on or after it is dropped, deliveries and innings (innings rows
carry no date, so they are kept to the cut's match ids). It keeps the normal filename and stamps
*"record to dd-mm-yyyy"* on the page. Proven before use: de Kock's plan row cut at 24-09 reproduced
the stored balls, dismissals, BPD and false-shot rate exactly; only the scoring area moved. The ODI
**cards** were not rebuilt at all — each card's facts were re-derived as of 24-09, every non-area fact
had to match the stored card, and only the "Scores mainly …" fact was swapped (a four-line diff). An
all-formats fallback card ("Limited ODI record …") states no side and is skipped.

**`build_overview --only` rendered a page of only the rebuilt batters** (fixed 30-09-2026). The
merge with the kept rows ran after the page was built, so the JSON (which the packs read) was whole
while the page (which the coach site and the coach view's `plans/` serve) listed just the players
the run had rebuilt — the South Africa Test coach view showed Ackerman alone in all six plan tables
after his merge. The merge now happens first, and `--html-only` re-renders a page from its JSON.

**The warehouse renamed two players between renders, and the filename follows the name.** On 30-09
the box rendered `david_bedingham_*` and `pieter_mulder_*` where 29-09's renders were
`david_guy_bedingham_*` and `pieter_willem_adriaan_mulder_*` — `Players.name` had been shortened.
The duplicate gate refused the publish. The pack pages linked **both** spellings — some paths take
the newest render, others did not — so the fix had two halves: the new renders were renamed to the
old filenames (self-references rewritten) and the pack pages' 42 new-spelling links rewritten to
match, with the link check proving the result. No published URL moved; the pre-fix renders and 12
orphaned coach-view copies are parked in the session scratchpad. **The next render of either player
will clash again**; the gate will say so, and the fix is the same two halves or a full pack rebuild
onto the new spelling.

**Cricket-21 rows had no placement at all** — `calibrate.py` never fitted `WagonWheelX/Y` (the
warehouse physical pair is empty in the overlap matches), so Ackerman's wheel rendered "no hit
data". `c21_source._wagon_polar` maps C21's 600 px ground image (striker at 300,233, bowler down
the image, right-hander's off on the viewer's left, mirrored for a left-hander) to the batter-relative
polar pair. Verified per stroke across the whole mirror and on Ackerman's own rows.

Everything the South Africa Test packs show was re-rendered after the fix. **Earlier packs and
reports (Bangladesh, Zimbabwe, India A, Australia A) carry the inverted right-hander wheels and stay
as they are** — finished or archived, same rule as the sentinel fix; do not cite their wheels.

## Charts (charts.py)

### `pitch_scatter_map(data, line_zones, length_zones, value, title, min_balls, flip_x)`
- Coordinate-based heatmap using `pitch_line_m` / `pitch_length_m`
- `value` ∈ `{"count", "wickets", "runs", "wkt_rate"}`
- `line_zones` / `length_zones` are lists of `(x0, x1, label)` tuples in metres

### `beehive(data, metric, title, line_zones, flip_x)`
- Stump-face heatmap using `at_stumps_line_m` / `at_stumps_height_m`
- Same `metric` values as pitch map

### `speed_violin(data, speed_col)`
- Violin of `ball_speed_n` split by Spell 1 vs Spell 2+

### `spell_bar(data, y_col, y_title, title, colour)`
- Bar chart of a metric averaged by spell number (≥10 balls per spell required)

### `danger_zone(data, line_col, length_col, line_order, length_order, min_balls)`
- Returns dict `{line, length, wickets, balls, rate}` for zone with highest wicket rate
- Returns `None` if no zone meets `min_balls` threshold

### `spell_summary_df(data, is_pace)`
- Returns `list[dict]` — one row per spell group (Spell 1 / Spell 2 / Spell 3+)
- Includes Balls, Overs, Wkts, Econ, Avg; pace adds Avg Speed, Max Speed, Avg Length, Short %

## App layout (app.py)

1. **Sidebar** — Opposition team → Bowler → Batter handedness (All/LHB/RHB) → Spell (All/Opening/Later) → Pitch line zone sliders
2. **Header** — Photo or placeholder; name + flag; 5 metric cards (Balls / Wickets / Economy / Avg Speed / Avg Length)
3. **Pitch Maps** — Pitch scatter map + Beehive side-by-side; metric radio (All deliveries / Wickets / Wicket rate / Runs)
4. **Spell Analysis** — Speed violin + length/speed bar; spell summary table; pace-by-spell callout
5. **Miss Zones** (spin only) — pitch map of where batter misses; typical line & length callout
6. **Danger Zones Summary** — two danger-box cards (all batters / vs LHB)
7. **Short-ball Profile** (pace only) — frequency %, wickets, economy from short balls

## Bowling type detection

```python
_pace_types = {"Right Fast", "Left Fast", "Right Medium", "Left Medium"}
_spin_types = {"Off Spin", "Left Orthodox", "Leg Break", "Left Unorthodox"}
primary_type = Counter(r["bowler_type_simple"] for r in raw if r["is_legal"]).most_common(1)[0][0]
is_pace = primary_type in _pace_types
is_spin = primary_type in _spin_types
```

## Relationship to livematchdashboard

- Same warehouse via `cricket_core.warehouse`; same shared theme/charts
- `livematchdashboard` is **match-centric** (one match at a time); `playerprofile` is **player-centric** (career data for one player)

## Publishing — the link check is mandatory, not optional

**Never `git push` a pack bundle by hand.** Broken links reached the live packs twice, and neither
was a build failure — the build succeeded and produced a bundle containing dead links, so nothing
complained. The gate therefore sits on the *push*, against the *assembled bundle*, which is what
actually gets served.

```powershell
.\venv\Scripts\python.exe publish_packs.py aus      # assemble -> validate -> push (refuses if broken)
.\venv\Scripts\python.exe publish_packs.py caxi --deep
.\venv\Scripts\python.exe publish_packs.py aus --dry-run   # every gate, nothing committed or pushed
.\venv\Scripts\python.exe check_site.py player_pack_site   # validate on its own
.\venv\Scripts\python.exe squads.py --check south-africa-odi-away-2026   # the roster check alone
```

### Three gates added 24-09-2026, each for a defect that had passed every earlier one

- **Roster** (`squads.roster_check`, first thing the publish runs, offline): the pin, matchup
  store, `opponent_about`, `h2h` and `series.json` must name the same opposition. A bowler swap
  touches all five — Maphaka → Lizaad Williams on 23-09 missed `series.json` and the packs kept a
  card linking a deleted report. It also flags a pinned player with no `opponent_about` entry, who
  otherwise ships as a "Not enough data" card.
- **Duplicate reports**: a player rendered under two spellings (`nishant_sindu_*` 07-09,
  `nishant_sindhu_*` 11-09) gave one key two sidecars, and the maps kept whichever the glob returned
  last — alphabetical, so the Australia A packs served the stale spelling for three of his four plans
  while every link resolved. `_sidecar_map` and `_scouting_urls` now keep the **newest** render and
  print the clash, and the gate refuses a bundle that serves the older one.
- **Hand-audit coverage**: `run_audit` returns a dict and the gate refuses when any page's name
  resolved to no hand (the h1 is HTML-escaped, so `O&#x27;Neill` never matched and was silently
  skipped), when any reel resolved to no delivery (the count was returned and thrown away), when
  the hands dict is empty, or when the squad's format is unknown. The summary line says what was
  tested, not just "clean".

Every override (`--no-assemble`, `--no-hand-audit`, `--allow-combined-plans`, `--no-roster-check`,
`--allow-duplicates`, `--revive`) is printed up front and appended to the commit message, so a push
that skipped a gate can be told from one that passed it.

### The clips live in a SIDECAR, not in the page (24-09-2026)

A pack page used to inline every clip it could play — **over a megabyte of JSON**, at the very end
of the document. The buttons render and are clickable long before that arrives, and until it does a
click follows the anchor's `href` to the standalone vision page, which opens the player and then
leaves the reader on a wall of playlists when they close it. It had behaved for months on GitHub
Pages, which gzips (32 KB against 395 raw); behind our own app, which did not, the window was
**twelve times wider** and Tom hit it immediately.

| | before | after |
|---|---|---|
| pack page | 1,273,809 b | **35,103 b** |
| vision page | ~1.2 MB | **7,803 b** |
| clips | inline, in all three | one `<player>-clips.json`, fetched on the first click |

`cricket_core.video.playlist_payload()` is the shape both players read; `inline_player_snippet()`
and `build_player_html()` take `src=` (the file to fetch) and `write_to=` (where to write it), and
with neither they inline exactly as before. `click_guard()` goes in the page head and holds a click
until the data lands — falling through to the href after six seconds on a page with no player, so a
button is never simply dead. `playerpacks` also gzips now (395 KB → 26 KB).

**Three things had to learn to follow the data, and two of them caught real defects on the first
run.** A sidecar is fetched by script, so *no href points at it* — the link checker could not have
noticed one missing:

- **`check_site`** resolves every `data-pl` key in the sidecar the page names, and errors when the
  file is missing, unreadable, or lacks the key. It caught Rickelton's left-arm orthodox report:
  no playable clips, so no sidecar was written, but its player page still referenced one. Fixed at
  source — a report with nothing playable now references nothing.
- **`audit_pack_hands`** reads the sidecar. Reading only the old inline shape found nothing, which
  it reported as **1,023 unresolved reels** and refused on. That refusal only exists because of the
  coverage check added earlier the same day; before it, the audit would have passed 1,023 reels it
  had never looked at.
- **`assemble_packs`** carries the sidecar into the bundle beside the report.

A new page kind, or a new way of holding the clips, means teaching all three. That is the same
lesson as `KEY_RE` and the `--only` clear: **a gate follows the data, or it quietly stops checking.**

### The audit opens every pack page and checks every button (24-09-2026, later the same day)

Until then `audit_pack_hands` opened only `*-batting.html` and collected only the five reel kinds
it knew. **509 of the 1,123 buttons in the South Africa bundle** — every head-to-head reel, every
scoring/dismissal reel on a bowling pack, the release cells — were never looked at while it printed
"clean". It now collects *every* `-vision.html#key`, classifies it (`_classify`), and **refuses on a
key it does not recognise**, so a new reel kind appears as a refusal rather than as silence. Each
kind is held to what it is about:

| kind | keys | scoped to |
|---|---|---|
| opposition bowler reel, batting pack | `stock/wkt/nb/dth/mid` + hand | that bowler (owner), the pack batter's hand, the pack's red/white format |
| opposition batter reel, bowling pack | `sco/dsm` + type code | that batter (owner), the bowler type the key declares, the format |
| head-to-head | `hbat_`/`hbowl_` | the pack player at one end, the named opponent at the other, the format |
| own | `rel<i>`, `s<i>`, `c<i>p<j>` | the pack player |
| manual / similar | `man_…`, `similar` | no delivery ids — counted as not checkable, never refused |

A button whose text ends in `*` is the builder's **declared** fallback (a wider type or a
neighbouring format, footnoted on the page) and is held to the family it fell back to; an
unstarred reel is held to the exact type, so a pooled reel with no label still fails. Owner and
type come from the warehouse per delivery, or from the Cricket-21 mirror via
`c21_source.delivery_facts`, which now resolves striker, bowler and type through the player map.
Head-to-head clips are indexed from `h2h_<opp>.json` and release cells from `release_detail.json`.

Proven on both live bundles: South Africa 1,023 reels across 32 pages, 0 defects. Australia A
one-day: **9 head-to-head reels carrying first-class clips in a one-day pack** — the h2h format
gap this file had recorded as unaudited, and a live defect until that squad's h2h is rebuilt.
The `data-field` field-map images were the last thing outside every gate, and it cost a live
defect: on 29-09-2026 every plan chip on the South Africa Test packs opened a broken image.
`build_overview` had rendered the PNGs on the build machine (`reports/fields/<opp>/<group>/`), the
folder never came across with the Test renders, `build_player_site` found no source and silently
copied nothing, and `check_site` reported the bundle clean because no href or src names a chip's
image. `_LINK` now matches `data-field` too — proven on the live bundle (**316 dead links, 82
images**) before the fix and clean after. **When Test renders move between machines,
`reports/fields/<opp>/` moves with them**; the handoff's resume block lists it.

`check_site.py` fails the build (exit 1) on: a dead internal href/src, a zero-byte target, a
`#fragment` missing from the page it points at, or a play button whose playlist is absent or empty.
It warns on orphan pages — usually a leftover carrying a stale breadcrumb. `--deep` HEADs a sample
of media URLs, which is how you catch an expired Fairplay SAS before players do.

⚠ **Until 2026-09-11 `--deep` could not pass a Fairplay bundle at all.** Its URL regex left the
`?sas` query string outside the capture group, so it HEADed every clip with the token stripped off,
which storage refuses whether the token is fresh or expired. It refused the Zimbabwe packs twice with a
token that served 200 when probed directly. Fixed and proven both ways: the re-stamped bundle passes,
the page as published on 09-03 fails with six 403s. Error lines now print the status code and never the
token. **To refresh an expired SAS without rebuilding**, re-stamp the bundle with
`archive_series.restamp_sas` and publish with `publish_packs.py <bundle> --no-assemble --deep`. No
builder runs, so no reel can move.

`publish_site.deploy_github()` runs the same check before the coach site goes out.

### The Pages packs play VIEWING COPIES where one exists (01-10-2026)

From South Africa a Fairplay clip took 1.8 s to its first byte and read at 0.3-0.5 MB/s, and it is
1080p with its index at the end. `publish_packs.use_viewing_copies` (github target only, before the
gates) rewrites every clip link that has a 720p copy in our South African store to that copy — under
0.1 s to the first byte, 6-7 MB/s. Store, token, how copies are made and how to extend or withdraw
them: `cricket_core.viewcopies` and cricket-core `docs/HOSTING.md` §Viewing copies.

- **A rebuild brings new clips with no copy.** They stay on Fairplay and still play; the publish
  prints `!! viewing copies: N clip(s) have no copy yet` and writes their list to `%TEMP%`. Make them
  with `provision_viewcopies.py job <list>` + `vm` from the build machine, then publish again with
  `--no-assemble`.
- **Needs `PACKVISION_SAS`** in the publishing machine's user environment. Without it the publish
  warns and every clip goes out on Fairplay — the packs work, slowly.
- **`restamp_sas` leaves copy links alone** (it keys on the `fairplay` container), and the copies'
  token never expires on its own: its life is the store's `pages-read` policy.
- **`--target storage` reverses it** (`viewcopies.to_fairplay`) before its `/vision/` rewrite, since
  a bundle last pushed to Pages carries signed copy links and the upload refuses any signed link.
- **Cricket-21 clips get copies too (02-10-2026)**, under `c21/` — and a C21 clip with no copy is
  re-checked AT PUBLISH and dropped from its reels if the vendor no longer serves it
  (`viewcopies.drop_items`; a reel that would go empty is kept and counted). Needed because the
  vendor took a whole innings of a 2023 match offline within an hour of the build probing it. This
  runs on both targets. **Since 03-10-2026 the hosted app plays the copies too** — it points every
  clip that has one at it as it serves the page (`viewcopies.app_to_copies`; cricket-core HOSTING.md
  §Viewing copies). A clip with no copy still plays through `/vision/` (Fairplay) or from the vendor
  (Cricket-21), so new clips after a rebuild want copies made for both targets' sake.

### Bake only the series you named — `--only` (2026-09-13)

`build()` cleared its whole output and re-baked every series in `series.json`, which is right for
the scheduled refresh and wrong for everything else: producing the nine Zimbabwe report pages the
packs link cost **93.7 minutes**, re-baking five untouched series and re-staging a 102 MB archive
with 5,286 SAS re-stamps.

```powershell
.\venv\Scripts\python.exe publish_site.py --out site --only zimbabwe-odi-away-2026
.\venv\Scripts\python.exe publish_site.py --out site --no-archive        # full bake, skip the archive
```

`--only` clears **just the named series' directories** and leaves every other series, the archive
and their index cards alone; it implies `--no-archive`. Measured on `australia-reference`:
**93.7 min → 18.2**, with every other series byte-identical in file count and mtime, the archive
untouched at 218 files, and Zimbabwe's 57 injected batter reports surviving — which a full bake
destroys. Default behaviour with no flag is unchanged, so the scheduled task is unaffected.

The cost is **~109s per report** with only ~2 min of fixed startup (`_sidecar_map` is 7s of it), so
the saving is proportional to reports skipped, not to overhead avoided. `_existing_card` keeps
un-rebuilt series on the landing page by counting report **stems** — counting `.html` files read
New Zealand as 32 reports when it has 16, because `.html` and `.player.html` both matched.

⚠ **`deploy_scouting.py` cannot reach these flags**: it calls `build(site, sas_hours)`
positionally, so an unflagged run is a full bake. Use `--no-build` to deploy the `site/` you just
baked — safe while the baked SAS is inside its ~6.5-day life, which is the thing to check first.

**The gated coach site needs its check in a different place, and for a while it had none.**
`deploy_scouting.py` stages a copy of `site/`, encrypts every page with `staticgate`, then deploys —
and `staticgate.encrypt_dir` replaces each `.html` with an encrypted shell. So `deploy_github`'s gate
was walking pages that had no links left in them and passing whatever it was handed: the gated site
was ungated against broken links from the day it was gated, while this file claimed it was covered.
Fixed 2026-08-31 — the check now runs on the **staged copy while it is still plaintext**, and
`deploy_github` is called with `check=False` because the same bytes have already been checked. That
is not a bypass, and re-adding a check after encryption would only re-confirm that an encrypted page
has no links. `--no-check` is the deliberate override; `--deep` HEADs a sample of media URLs.

The general shape, now seen three times: **a gate that runs on the wrong artifact reports success
forever.** Check what is actually served, at the last point it is still readable.

**The failure mode to remember:** changing which report a card links (e.g. adding `bowl_groups`, or
re-scoping a group) changes the link *targets*, so the reports must be re-injected before assembling.
Assemble copies only what the packs link, so a stale bake shows up as dead links — which is exactly
what the check catches.

## ⛔ The vision gate — every page that carries vision is checked, at the upload (Tom, 30-11-2026)

**The rule.** A reel is scoped to whatever the page, tab or card around it is about. A Spin card
plays spin. A Left-handers tab plays balls to left-handers. A Death tab plays death overs. A reel
that is anything else says so on its button. Tom, after pace vision turned up in the Spin packs:
"we have done this so many times and this exact error continues to pop up".

**Why it kept coming back.** Every earlier gate opened the page kinds it was written for.
`audit_pack_hands` reads the hub and Pages packs. Nothing read the coach site, so three things
went up unchecked from the day they were built, on all five series then in storage:

| Where | What was wrong | Findings |
|---|---|---|
| Pace and Spin plan packs | one Vision link per batter, to their all-bowling report page, on every technique | 792 reels |
| Web reports, batters | every type tab played the all-bowling reels | 611 reels |
| Web reports, bowlers | every hand tab (Tests) and phase tab (white ball) played the all-scope reels | 753 reels |
| Their bowlers | an other-hand or borrowed-format reel under a plain label (Tickner's "Wickets" to left-handers was nine balls to right-handers) | 15 reels |

2,172 reels and 12,419 clip placements in all (the list: `docs/VISION_AUDIT_2026-11-30.csv`).
A New Zealand Spin card opened on 83% pace clips. The hub player packs were clean.

**Three things make the gate (`vision_gate.py`) different from the ones before it:**

1. **It finds vision by looking for it, not by page name.** Every `.html`, `.json` and `.js` under
   the bundle is scanned for clip links, play buttons and playlist links
   (`cricket_core.visiongate.carries_vision`, one definition shared with the uploader). A file that
   carries any and is not a surface the gate reads is `UNKNOWN-SURFACE`, a refusal. A new page
   kind arrives as a refusal, never as silence.
2. **What a button should show is read from the page around it**: the scope pane it sits in, the
   technique in the card data, the hand in the reel key, the report's file name. Never from what
   the builder says about its own reel.
3. **What a clip is comes from its url**, resolved to the delivery (warehouse by match id and file
   name, the Cricket-21 mirror, the CricViz cache). The url is what plays.

```
venv/bin/python vision_gate.py coach coach_build --slug <slug> [--csv findings.csv]
venv/bin/python vision_gate.py packs ~/hub_nz --slug <slug> --with <folder whose players/ is the Pages build>
```

Rules it holds, per surface: batter's type tab and plan card = that batter, that exact type ·
bowler's hand tab and Their bowlers reel = that bowler, that hand · phase tab = that phase by the
clip's own format bands · A4 report = one player, the hand or type its file name gives · every
reel = the page's red or white ball. `packs` runs `audit_pack_hands` over the hub pages and the
Pages build's own pack pages, and refuses any other file there that carries vision.

**The gate is inside the upload.** On a pass it writes a receipt: the content hash of every file
it read (`~/.cricket/vision_gate_receipts.json`). `playerpacks/upload_packs.py` refuses to send
any file that carries vision and has no receipt, exit 3. A page changed after the gate ran has no
receipt, and a page staged to a temp folder still has one, because the receipt is by content. So a
build script cannot forget the gate. `--vision-override "<reason>"` is for a frozen archive only,
and is printed and logged.

**What the builders do now:**
- `report_web.py` builds each scope tab its own reels from that tab's rows (`scoped_clips`), into
  the page's own `web/<kind>_<pid>.clips.json`, keys `dismissals__off_spin`, `wickets__lhb`,
  `yorkers__death`. It needs to probe clips, so it stops where it cannot (`prime_vision`).
- `build_coach_site._batter_vision` cuts `vision/bat_<pid>_<group>.html` from that file, and each
  technique on a plan card links its own (`groups[g].vision`). **Web reports before the coach view.**
- `_bowler_vision` reads the builder's `clip_hand_*` and `clip_format_*` declarations: the button
  says "Wickets · to right-handers" or "Stock ball · ODI footage", and `reels.notes` tells the gate
  what was declared.
- `rescope_web.py <slug>` repairs a series already built without re-deriving a figure: each tab
  keeps the clips of its own the page already held, a button left with none goes. Used on England
  ODI, England T20I and both South Africa series on 30-11. A normal rebuild replaces its thinner reels.

**A second hole found on the way.** The pack audit read a match's format from its series name, and
"International ICC Champions Trophy M" holds neither "odi" nor "test", so every Champions Trophy
clip had no format and the red-v-white check skipped it. `vision_gate.match_fmt` reads the match's
own length first, and a clip whose format still cannot be told is a refusal in both gates.

**Adding a page that plays footage** means teaching `vision_gate.collect_coach` its rule, or the
upload refuses it. That is the point. It refused three page kinds on its first day (the frozen
copies' group index pages and Bangladesh's attack cards), which is how they got rules: an index
must link only reports the gate reads, and a `batters-to-spin` or `bowlers-vs-lhb` folder only
reports of that scope. An attack card's reels are that batter's, in Tests, pace cells from pace.

**State on 30-11-2026, every series in storage read:** New Zealand rebuilt (1,553 reels, 12,116
clips) · England ODI, England T20I, South Africa Test and South Africa ODI repaired with
`rescope_web.py` and a coach rebuild from the same data files (card data identical apart from
vision, checked field by field) · Bangladesh and Zimbabwe frozen copies clean as they stood
(1,148 reels) · hub and Pages packs of the three active series clean (9,610 reels). 0 findings
on all of it. The laptop's `coach_build` still holds the pages from before the fix for every
series but New Zealand's earlier build: the uploader refuses them, so rebuild or copy from the box
before uploading from there. The England series' tab reels are the thinner re-scoped ones (ODI
550 clips under tabs from 1,945) until their next normal rebuild.

## Vision reels are scoped to the EXACT bowler type — and say when they aren't

A pack's footage must match the bowler whose pack it is. Scoped to the macro pace/spin group, an
off spinner's pack served Jadeja, Abrar Ahmed and Noman Ali — the same pooling error that told Lyon
to turn it away from a right-hander. `batter_clips_best()` (`build_opponent_about.py`) resolves by
exact type (style id + hand) and relaxes in a fixed order, recording how far it went in
`clip_scope_{group}`:

1. this format + exact type · 2. same format, wider pace/spin set · 3. ODI · 4. T20I

Test footage of a near-enough bowler type beats ODI footage of the exact type — Tests are what they
play. Anything but `Test:{group}` stars the button (`Scoring shots*`) and triggers the footnote at
the foot of the section. The star is **per button**: a batter can have real footage scoring against
that type but none of getting out to it. It also fires when the clips exist in the warehouse but no
blob resolves, which is the honest answer — the reel being served is the wider one either way.

**Adding a new bowler type means three places, not one**: `_STYLE`/`_CLIP_GROUPS` in
`build_opponent_about.py`, the `opp_clips` group list and the `_build_vision` kinds list in
`build_player_site.py`. Miss the last and that type silently falls back to the macro group forever.

### Death overs are a reel too (2026-09-13) — and a new reel KIND means FOUR places

Tom asked for footage of who bowls the last ten overs. `bowler_clips_from_profile` takes
`death_from` and selects `over_n >= 41` — **`odi_profile._phase`'s own threshold**, so the pack
button and the report's `death` playlist pick the same balls rather than two definitions of
"death". Hand-scoped `dthL_`/`dthR_` like every other bowler reel: the ball a bowler goes to at the
death against a left-hander is not the one they go to against a right-hander.

- **Passed DOWN, never assumed.** Over 41 cannot occur in a T20 (20-over innings) and is simply
  mid-innings in a Test. Only a 50-over pack sets the threshold; everything else gets `None`.
- **No share gate.** `NEW_BALL_MIN_SHARE = 45` is right for the new ball and would delete every
  death bowler: the real ones sit at 8–17% of their deliveries (Muzarabani 17.3%, Evans 15.7%,
  Raza 13.2% — and Raza bowls the MOST death balls of anyone in that squad, 466). Having playable
  death footage is the gate.
- **`bowler_clips_from_profile` returned FOUR reels as a positional tuple, and no longer does.**
  Every caller unpacked it positionally across four sites — `bowler_clips_best`, the
  `--clips-only` path, the main bowler loop, and `_store_hand_reels`. A capped grep found two of
  them and the run died on `ValueError: too many values to unpack`. ⚠ **Superseded 2026-09-17**:
  it returns a **dict** keyed by reel name (`stock`, `wicket`, `new_ball`, `middle`, `death`),
  because the phase rule below added a fifth reel and would have invited the same failure again.
  A phase has a name, not an index.

### Borrowing is PHASE-MATCHED, not red-vs-white (Tom, 2026-09-17)

The rule was a hard line: a white-ball pack could borrow the other white-ball format for any reel,
a red-ball pack could borrow nothing. Too blunt in both directions. **What has to match is the
bowling context, not the colour of the ball** — T20I middle overs are a different exercise from ODI
middle overs, while Test bowling and ODI middle-overs bowling are close relatives.

`build_opponent_about._BORROW` keys **(pack format, reel) → ((source format, source phase), …)**:

| Pack | Reel | May borrow |
|------|------|-----------|
| Test | stock / wicket | ODI overs 11-40 |
| ODI  | new_ball (powerplay) | T20I overs 1-6 |
| ODI  | middle | Test deliveries (a Test innings has no phases) |
| ODI  | death | T20I overs 16-20 |
| T20I | new_ball | ODI overs 1-10 |
| T20I | death | ODI overs 41-50 |

**A reel missing from that table borrows NOTHING** and is built from the pack's own format alone.
That is the expensive half and it is deliberate: the whole-innings reels — stock, wicket, the
batter reels in `batter_clips_best`, and h2h — no longer borrow at all in a white-ball pack. It
costs real footage. Duan Jansen's 11 wicket clips and Nqobani Mokoena's 14 were T20I and went.

Three things make it work rather than merely restrict:

- **The bands come from `cricket_core.formats.phase_bands`**, not from numbers restated here, so
  one_day is 1-10 / 11-40 / 41-50 and t20 is 1-6 / 7-15 / 16-20 in one place. ⚠ As of 2026-09-20
  that is an **uncommitted** change in cricket-core (another session's, also consumed by
  videobuilder). If it is reverted these builders fail on import, which is the right failure — a
  second local copy of "the death overs" is how two definitions drift apart.
- **Over numbers are 1-BASED** (verified: ODI overs run 1..50, T20I 1..20). The old new-ball reel
  asked for `over_n < 10` and so dropped the 10th over from every powerplay reel it ever built.
- **A phase reel needs no slicing** — the source format's own death reel is already cut to its
  death band. Only a whole-innings borrow (Test stock ← ODI middle) slices, via `_phase_slice`,
  and it slices the ROWS before the stock ball is identified so the ball type is read from
  middle-overs bowling rather than from a whole ODI innings.

**The hand audit honours a declared, table-legal borrow — since 29-09-2026, not before.** Its format
check was a bare red-vs-white test written on 02-09, two weeks before this rule, so the first Test
packs built under it were refused: 14 reels, every one Gerald Coetzee's stock and wicket balls to
left-handers, declared `clip_format_stock_lhb = 'ODI'`, starred and footnoted, and exactly the
`Test stock/wicket ← ODI overs 11-40` row above. `audit_pack_hands._declared_borrow` now reads the
builder's declaration for a **starred** reel and accepts the one format it declares **if `_borrow_for`
lists it** for the pack's format and the reel's kind — read from `build_opponent_about` so there is
one table, failing closed if it cannot be imported. The clips are still held to that declared
format and nothing else, and the summary counts them (`declared cross-colour borrow N`) so an
accepted borrow is on the record rather than invisible. Proven on the table's semantics eight ways
and on the South Africa Test bundle.

**The middle-overs reel is the fifth kind**, keyed `mid`/`midL`/`midR`. It rescued exactly the
bowlers the restriction hurt: Mokoena's own ODI balls are untracked, so no stock ball can be
identified from them, but the footage plays — he has 40 middle-overs clips to right-handers
against 1 wicket clip. Measured on the rebuild: every borrow that survived was a legal one
(`death ← T20I` for Fortuin, Duan and Mokoena, `new_ball ← T20I powerplay` for Marco Jansen) and
no stock or wicket reel borrowed anything.

### h2h does not borrow either — and the gate cannot see it

`build_h2h._FMT_ORDER` kept a comment claiming it followed `build_opponent_about._FMT_ORDER` long
after that stopped being true: the latter was tightened on 09-04 and this table was left behind, so
an ODI pack could still reach a Test meeting. It did, twice. The orders are now one format family
each — `Test: [Test, FC]`, `ODI: [ODI, List A]`, `T20I: [T20I, T20, The Hundred, T10]` — which took
South Africa from 146 pairings to 108. Jack Edwards' 29 balls against that squad are Major League
Cricket and correctly no longer appear.

🔴 **h2h reels are still UNAUDITED.** Their playlist keys are `hbat_`/`hbowl_`, and
`audit_pack_hands.KEY_RE` collects only `stock|wkt|nb|dth|mid`, so they are never checked for hand
or format — the "a gate only checks what it was built to check" failure again, and live: Zimbabwe
carried one first-class h2h row and India A one-day nine, through a gate that reported clean. The
fix was deliberately held because the audit also runs on the `--no-assemble` re-stamp path, and a
stricter gate would have refused the Zimbabwe SAS re-stamp mid-series.

### "No vision" must not be stated as "no meetings" (Tom, 2026-09-20)

`had_meetings` is computed from the h2h file, and a pairing only reaches that file if its clip stem
RESOLVED. So it is a footage test wearing a meetings label: it cannot tell "never met" from "we
hold no vision", and the pack asserted the stronger of the two on 24 pages. Jack Edwards has bowled
28 balls to this South Africa squad and would have been told he had never met them. The message now
says what we know — no vision, which *may* mean no meeting or may mean we do not hold it.

Two smaller things fixed with it: the verb was passed as a gerund into a perfect tense, so 27 pages
read *"You have facing them in ODIs"*, and `_coded_type` now reads the bowler's type from their own
deliveries when the store has no label and no override exists — a footage-only card opened on the
bare word "Bowler" while the warehouse knew all along (Duan Jansen is coded left-arm fast on all
496 of his deliveries, and Ernest Masuku's live Zimbabwe card still says "Bowler").

### One bundle, two squads — and the config is part of the gate

`publish_packs.BUNDLES["aus"]` carried a single `opp`/`slug` pair. A two-squad bundle audited that
way resolves EVERY page against one squad's opposition and hands — the pooling error the gate
exists to catch, committed by the gate, reporting clean. It now takes `squads: [...]` like `ausa`,
and the audit runs once per squad subfolder. **When a bundle gains a squad, that config is the
second thing to change.**

⚠ **Nesting changes every URL.** A single-squad bundle serves `players/<player>.html`; the moment a
second live squad is built into it, each nests under `players/<slug>/` and every previously
published link 404s. That happened to the Zimbabwe packs on 2026-09-19, mid-series.

### Where a render's time went, and what changed on 24-09-2026

An ODI bowling report measured **2 min 5 s** after the changes below, from 8.5 min the same
morning (7–14 min the week before, with PDFs). A stack dump every two minutes showed where the
old time went, and none of it was report work:

- **~5 min: one TLS handshake to `login.microsoftonline.com` that never completed.** The first
  token request of the process sat in the handshake until the Azure SDK's 300 s connect timeout,
  then the retry connected in under a second. Per connection, not per endpoint — a fresh process
  got its token in 2 s while the render was still stuck — and the machine is on GlobalProtect.
  `cricket_core.video` now passes `connection_timeout=20, read_timeout=120` to the credential and
  both blob clients, so a stall costs 20 s and a retry, not five minutes.
- **~1 min: a Chrome launch per figure.** plotly 6 / kaleido 1 starts and tears down a browser for
  every `to_image` unless a server is running (2.5 s vs 0.10 s per figure), and `report.build_html`
  ran every figure twice, once per cut. `report._fig_uri` starts `kaleido.start_sync_server()`
  once per process and the figures are rasterised once per profile.
- **PDFs are off** (`PLAYERPROFILE_PDF=1` to render them) — everyone reads the web version.

Elsewhere in the pipeline, measured the same day:

- `publish_site._refresh_playlists` resolved clips one stem at a time (~1.9 s each, a fresh TLS
  handshake per probe), which is the whole of `inject_reports`' ~70 min for 116 reports. It now
  warms the extension cache with one 16-wide `resolve_playlist` pass first: one report's 44 stems
  in **14 s**, so the same inject projects to ~7 min.
- `resolve_clip` probed `.mp4` before `.MP4`; 4,947 of the baked clips are `.MP4` against 924, so
  84% of stems paid two serial handshakes. `.MP4` is now first.
- `load_bowler_deliveries` is cached on `(id, dev_limit, fmt, level)` only. `dedupe` and `source`
  used to be part of the key, so `build_opponent_about`'s clip pass (`dedupe=False`) re-ran the
  ~300 s career pull the profile had just cached — twice per bowler across a full run.
  `batting_loaders` had no caching at all and `render_batting_report` builds the profile three
  times per report; its loaders are cached the same way now.
- `build_player_site --only` cleared the whole output and then built only the named players; it
  now rewrites those pages in place and keeps the full roster on the index.

**The warehouse pull now sends ids, not words — and the wall-clock win did NOT materialise.**
`_warehouse_bowler_rows` used to resolve ten `Lookups.description` columns and five per-match
columns (`season`, `venue_*`, `competition`, and a `CONCAT` match name ~40 characters long) **on
every delivery**. They are now fetched once — the lookup vocabulary per process, the match columns
once per match — and filled in here, which took the answer from the server to **62% of its size**
(4.04 MB → 2.50 MB on Rabada's 11,839 balls).

⚠ **Record what was measured, not what was hoped for.** The change was made on a projection of
~6 s per text column per 15k rows, which implied minutes. Timed fairly — two comparable bowlers,
each loader going first once — it is a **wash**: Rabada 18.0 s new vs 19.2 s old, Roach 16.1 vs
16.1. The same call measured 304 s, then 37 s, then 16 s across one day, so **this loader's
wall-clock is dominated by the link, not the payload**, and a saving only shows when the link is
bad. The change is kept because it is strictly less data and the rows are identical, not because
anything got faster.

**"Identical" was proven, not assumed:** four bowlers, ~53,000 rows, every key and every value
compared — **zero differences**. The new loader only *adds* five id columns (`bowler_pace_spin_id`,
the four zone-group ids), which is useful: those are the columns the untracked-sentinel rule needs.
A missing lookup reads `"None"`, exactly as a LEFT JOIN miss did.

**The exit hang has a cause, not yet a fix.** A render that wrote every file and then sat for
hours at flat CPU with no sockets and no Chrome was Python's own shutdown joining a **non-daemon
thread** that `logistro.getPipeLogger` starts to read Chrome's stderr (choreographer, under
kaleido). `browser_async.close()` returns early if it loses a lock race with the second close the
read loop posts, and skips `os.close()` on the pipe's write end — so our own process holds it and
the reader never sees EOF. One Chrome per process (the server above) makes that ~20× rarer per
report. Confirm on a wedged process with `py-spy dump`: MainThread in `threading._shutdown`, and
`browser_procThread`s in `os.read`. The pack build's exit code 4 came from outside Python — nothing
in `build_player_site` exits 4.

### Reports take 7-14 MINUTES each here, not ~110 seconds (superseded above, kept for the wedge notes)

The figure quoted elsewhere in this file is from a faster day and it cost an afternoon: a batch run
with a 420-second per-report timeout killed 11 of 18 reports just past the line, and the pattern
(thin records passing, big records "hanging") read exactly like a wedge. Measured 2026-09-19 on the
South Africa set: successes 437-862 s, the slowest being Marco Jansen's bowling report. **Allow 20
minutes per report** in any batch timeout. A real wedge still exists and looks different — one
report sat for 22 hours at 1.8 s of CPU with no Chrome process alive at all. Judge by CPU
accumulating and output-file mtimes, never by a silent log.

**The fourth place is `audit_pack_hands`, and it is the one that matters.** That file has TWO
regexes: `KEY_RE` decides what is **collected**, the classifier decides what each key *is*. A kind
missing from `KEY_RE` is never collected, never audited, and publishes in silence — the "a gate
only checks what it was built to check" failure this project keeps rediscovering. Both were
changed together, and it was proven afterwards rather than assumed: the gate's own `KEY_RE` finds
312 keys on the built packs (120 stock + 120 wkt + 72 dth), matching the 312 it reported.

### The rule behind it: a reel is scoped to whatever the pack is about

Both pack types serve footage, and each has an axis it must be scoped on. Get one right and the
other wrong and the pack looks fine while showing the wrong player entirely. Three separate reports
in one day, all the same defect on a different axis:

| Pack | Reel | Must be scoped to |
|------|------|-------------------|
| Bowling pack (our bowler) | opposition batter's scoring / dismissal clips | the **exact bowler type** the pack's bowler bowls |
| Batting pack (our batter) | opposition bowler's stock / wicket / new-ball clips | **our batter's hand** |
| Either, white-ball | every reel | the pack's **FORMAT** — red-ball footage never belongs in a white-ball pack |

**The format axis, added 2026-09-02, and it was 203 for 203.** `bowler_clips_by_hand` called
`load_bowler_deliveries(bid)` with no `fmt`, so it took the Test default: every hand-scoped reel in
the Zimbabwe ODI packs was red-ball footage, and the packs were published three times that way.
`audit_pack_hands` reported them **clean** each time, because it resolves whose *hand* a clip is
bowled to and format was never something it looked at — the audit now resolves the clip's series
too and `publish_packs` refuses on an off-format reel.

Borrowing the *neighbouring white-ball* format is deliberate and still allowed: `build_opponent_about`
steps ODI → T20I → T20 when a bowler's record in the pack's own format leaves both hands with
nothing, and records `clip_format` so the card can say so. A T20I clip in an ODI pack is worth
watching. A Test one is not.

The batting-pack half went unnoticed from `a067e44` until 2026-08-10: the reels were built from
`build_profile(bid, hand="All")`, so Steve Smith's pack showed Ebadot Hossain bowling to Ben Curran.
`bowler_clips_by_hand()` now builds all three (both hands, to LHB, to RHB) off one delivery load.

**No pooled fallback on the batting packs — but a DECLARED other-hand one (2026-09-11).** Ebadot has
10 wicket clips to left-handers and none of them resolve to a playable blob. Falling back to the
pooled reel served a left-hander's pack 40 wicket balls that were all to right-handers, unlabelled,
and that stays forbidden. What replaced "omit the button" is a stated fallback, which Tom asked for
on the Zimbabwe packs: "even if we have to use RHB vision for LHB, we just need to state it".

### A reel is built from clips that PLAY, and falls back in a fixed, labelled order

A `video_file_name` is not footage. The warehouse names a clip for every coded ball whether or not
Fairplay stored one, and Zimbabwe's record is mostly unclipped — almost nothing before 2022-23, and
two of the three Bangladesh ODIs in July 2026. Taking the newest N named balls filled reels with dead
clips, the bake dropped them, and the buttons vanished: Wellington Masakadza had no vision in any pack
while 127 T20I balls of him bowling to left-handers played. `build_opponent_about._plays` now
HEAD-probes each stem (16 at a time, skipping a match after 3 misses and no hit), and each hand's
stock and wicket reel falls back in this order:

1. the pack's format, clips that play
2. a neighbouring format on the SAME side of red/white (ODI ↔ T20I) — starred and footnoted
3. stock only: **"Recent bowling"**, the latest playable deliveries to that hand, when the footage that
   plays is untracked and no stock ball can be identified (Tanaka Chivanga, Wesley Madhevere)
4. the **other hand's** reel — playlist key `stockXR_` / `wktXL_`, button "… — to right-handers",
   footnoted

`audit_pack_hands` holds an `X` reel to the hand it DECLARES (and fails it if that is the pack's own
hand), and every other reel to the pack's hand as before. The entry keys are
`clip_format_{kind}_{hand}`, `clip_hand_{kind}_{hand}` and `clip_general_{kind}_{hand}`, written by
`_store_hand_reels`. The old whole-bowler `clip_format` stamp is no longer written — it starred every
button whatever format each came from.

Probing means `build_opponent_about` needs a credential that can **tell whether a clip exists** —
which since 28-09-2026 is either a SAS *or* a managed-identity read (`PROBE_CLIPS = False` turns
probing off). The all-formats fallback branch for **batters** now builds clips as well: it wrote
facts only, so Brad Evans had no batting vision in any of the eleven bowling packs.

### A credential that can read but not sign can still probe — the build machine needs no SAS (28-09-2026)

Two credentials can answer "is this clip in storage" and only one of them can sign a link. The
build machine's managed identity reads Fairplay fine and **cannot sign** (container-scoped grant),
and every builder read "cannot sign" as "cannot probe": `resolve_clip` returned None for every
stem, `build_opponent_about` aborted (correctly — a builder that cannot probe rewrites reels
*shorter*), and the six "best-effort" pre-mints in the report and pack builders, each sitting
inside the `try` that builds the playlists, **rendered every report on the box with no vision and
reported success**. A SAS had to be minted by a person at a browser and shuttled over every seven
days, and on 28-09 two device codes went unanswered and the build sat idle.

`cricket_core.video.prime_vision(ttl_hours)` settles the mode once per process — `sas`, `identity`
or `None` — and every builder calls it where it used to mint. In identity mode `resolve_clip`
probes with `exists()` and returns the **unsigned** url with the right extension. Measured on the
box: `exists()` **0.02 s** against ~1.9 s for the signed HEAD it replaces; `build_opponent_about`
for the South Africa Test squad **12 min** (the handoff had it at ~40), reels full (Rabada 30/40
wicket balls, 40/40 new-ball); two Test bowling reports **87 s for both**; combined batting
reports ~28 s each. Only `None` stops a build.

**An unsigned url is what both consumers already want.** The app rewrites it to `/vision/` and
serves the bytes; `restamp_sas` matches an unsigned url and appends a token for a GitHub Pages
copy. So the signing moves from the build, where nobody is at a browser, to the publish, where
someone is. Two consequences:

- **`--target storage` needs no token at all.** The box can run every app-targeted build
  unattended, forever. IT's `Storage Blob Delegator` grant becomes a convenience, not a dependency.
- **`--target github` refuses a bundle carrying an unsigned Fairplay url** — every play button on
  Pages would be dead. `check_site --deep` would catch a *sample*; this catches all of them and
  names the fix: `restamp_sas` with a minted SAS, then push with `--no-assemble`.

The laptop has no identity and only Tom's SSO, which lapses after ~90 days of disuse; when it has,
`prime_vision` drops to a device-code prompt that **times out in ~15 minutes** unanswered. So the
shape that works: the box does the unattended heavy steps (about, h2h, renders, overviews), the
laptop assembles and publishes with **one** sign-in while someone is at the browser. The box
cannot assemble the `aus` bundle itself — it holds no ODI reports and no baked `site/`, and a
bundle built there would carry the Test squad alone and the push would kill the ODI packs.

**Verify the built pages, not the source data — and the publish gate now does.** `audit_pack_hands.py`
follows every play button in every batting pack through to its playlist, maps each clip back to a
delivery and checks the striker's hand. `publish_packs.py` runs it after `check_site` and **refuses
to push** on any mixed, wrong or unscoped reel.

It sits in `publish_packs.py`, **not** `check_site.py`: resolving who a clip is bowled to needs the
warehouse, and the link check is deliberately offline-only — folding it in would make every link
check depend on the VPN. It **fails closed**: an unreachable warehouse refuses the publish rather
than skipping the check, since a silent downgrade is exactly how the wrong-hand reels survived from
`a067e44` to 2026-08-10. `--no-hand-audit` is the deliberate override. Proven both ways — a clean
bundle reports 157 reels across 13 batting packs and pushes; one reel repointed at a pooled key is
named and refused with exit 1.

### Bowlers the feed can't classify — `data/bowler_type_overrides.json`

Every delivery carries the bowler's *registered* style and hand, so a bowler who switches arms is
stamped with one of them for all their balls. **Tharindu Rathnayake** bowls left-arm orthodox and
off spin; all 767 of his deliveries are coded right-arm off spin, and the Players table agrees —
both come from the same feed, so nothing in the warehouse contradicts it. Only the footage does.

Ids listed under `ambidextrous` are dropped from the exact-type reels and profiles and kept in the
macro pace/spin groups (the ball is still spin). It was skewing the plans as well as the video:
Shanto's "off spin" record was 28% Rathnayake, and dropping those balls moved his sample 714 → 516
and changed Mehidy's plan from *good length* to *full*. Add an id when footage disagrees with the
coded type, and say who verified it.

**`per_ball` types a one-arm spinner who bowls both off spin and leg spin by each ball's coded
variation** (Tom, 09-11-2026). Saim Ayub was coded off spin on every match to 20-09-2026 and leg
break on every match from 01-10-2026, so a rebuild moved all 60 of his tri-series balls to England
from off spin to leg spin. His balls are now typed from `ball_movement_id` (lookup 2812): Legbreak,
Googly and Flipper read leg spin, Offbreak and Doosra off spin, and anything else (carrom ball, arm
ball, uncoded) reads `Ambi Spin`, in the spin total and out of the exact types. Applied in
`batting_loaders._BOWLER_TYPE_CASE`, `cricviz_source._type_simple` and the exact-type clip filter in
`build_opponent_about.batter_clips`, which only ever removes a ball (the hand audit reads the style
code, so a ball pulled in by its variation would be refused). Not applied on the bowling side
(`data_loaders`), in matchupmodel or in the reference norms. None of his 60 balls to England was
coded leg spin, so the England ODI leg-spin counts are their 28-10 figures. Sam Curran keeps a
leg-spin tab on 57 balls as a one-off (`report_web.TAB_EXCEPTIONS`).

**`seam_up` takes a spinner's seam-up balls out of spin** (Tom, atq 14-12-2026, after Labuschagne
bowling 122-131 km/h turned up in the New Zealand leg-spin pack). The feed codes some of his seam-up
overs as leg spin. A ball of a listed bowler whose coded variation is in the list (`movement`,
Labuschagne: 'No movement', on 99 of his Test balls, all 109-139 km/h, and none of his leg spin)
reads `Other` in `batting_loaders._BOWLER_TYPE_CASE`: in no pace or spin set, still in the
all-bowling figures. `build_opponent_about.batter_clips` and `_style_ok` and
`build_boundary_reels._type_of` skip it for every spin scope (`config.seam_up_sql`, `is_seam_up`).
Not moved into pace (Tom's call), so it only removes and the gates need no change. **By the coded
variation, not by speed**: speed also catches leg-spin balls with a misread speed (nine at the SCG in
2019 at 104-120 km/h, two coded Legbreak at 100 and 121). Root (34 balls at 100 km/h or more since
2015) and Warner (37) show the same pattern and wait for a footage check before they are listed.
Lyon and Jadeja have fast readings too, but those are tracking errors on spin balls, so a speed rule
for everyone would be wrong. New Zealand: 8 balls to Mitchell and Ravindra (Wellington, 08-03-2024),
rebuilt for those two on 14-12 (`~/tmp/box_nz_labu.sh`), their reels patched in place.

## Mid-series, a h2h refresh silently re-points every reel at the match just played

`build_h2h.py` takes the newest `MAX_BALLS` (20) of the best available format per pairing. The
moment a match is played it becomes the newest footage *and* usually upgrades the chosen format, so
a refresh doesn't add to a reel — it **replaces** it.

Measured on 2026-08-21, after the first BAN Test (13-08) and the CA XI tour match (06-08):

| | reels | from a single day | top dates |
|---|---|---|---|
| before | 26 | 58% | 2017-08-27, 2026-06-11, 2017-09-04 |
| after | 95 | **94%** | **2026-08-13 (592 balls)**, 2026-08-06 (346) |

Smith vs Taijul went from 20 balls across the 2017 tour to 20 balls from one day. Every top pairing
read 20/20 from 13-08. The pack looks identical — same button, same "20 balls" — while the content
has been quietly swapped for the game everyone just watched, which is the one thing a coach does
*not* need footage of. The format upgrades (ODI 20 → Test 20) make it read as an improvement.

**So during a series, freeze it.** Snapshot `data/h2h_{opp}.json` before running `build_h2h.py`,
then restore that file and merge in **only** the new player's rows:

```python
base = {(r["striker_id"], r["bowler_id"]): r for r in old[section]}   # the frozen reels
for r in new[section]:                                                # carry ONE player across
    if str(r[id_field]) == NEW_ID and (r["striker_id"], r["bowler_id"]) not in base:
        base[...] = r
```

Then verify no reel outside that player references the current series' dates. There is no flag for
this yet — see `PACK_MAINTENANCE_PLAN.md`, which argues the real fix (a builder-respected notion of
*frozen*, and a recency policy so a reel keeps its historical spread instead of collapsing).

Freezing has a second payoff: the reports are rendered against whatever h2h existed at render time,
so a refresh that isn't followed by a re-render leaves the reports' "Real meetings with this squad"
line disagreeing with the pack that links it — Hasan Mahmud's report said *7 balls across 4 batters*
while his pack would have said *224 across 19*. Freeze and they agree again.

## Adding one opposition player — merge, don't rebuild

A full `build_opponent_about.py` run costs ~40 minutes and puts every other player's verified data
back through a build that stalls on a VPN drop. Both builders take a merge flag:

```powershell
.\venv\Scripts\python.exe build_opponent_about.py --opp bangladesh --only-batters 2700039
.\venv\Scripts\python.exe build_opponent_about.py --opp bangladesh --only-bowlers 3630141
.\venv\Scripts\python.exe build_overview.py --opp bangladesh --group right_pace --only 2700039
```

Each rebuilds only the named players and merges into the existing file. In merge mode **any** failure
aborts the write — with one player, a failure is the whole run. (That abort was documented here
before it existed: until 2026-08-21 the loops caught the exception, printed it and wrote anyway, so a
dropped connection reported success having merged nothing. It now raises before the write.) Check the
merge was surgical (every other row byte-identical) rather than assuming it — `--only-bowlers` was
verified that way on Shoriful Islam: one bowler added, zero changed, zero removed.

A player also has to exist in the **matchup store** first: the roster comes from its `they_bat` /
`we_bat` rows, so a squad member pinned only as a bowler has no batter card. Add the id to
`matchupmodel/data/opp_squad_{opp}.json` and re-run `export_matchup_store.py`. `--only-batters`
aborts with that instruction if the id isn't there. **Adding a batter adds them to EVERY bowling
pack**, not just one type's — the roster is shared, so build the overview row for each group you
care about or that pack falls back to the macro plan.

## Two files, and a consumer wants the ROSTER — never the registry

This is the distinction the whole squad front turns on, and `squads.py` is the one reader for it.

| | what it is | what it answers |
|---|---|---|
| **`players.json`** | the persistent **registry**, keyed by player id, shared across every series | what is true of the *player* — name, role, packs, prefs, `bowl_types`, `bowl_groups` |
| **`squads.json`** | the **rosters**, keyed by slug | who was picked, for which team, for which series, and whether that series is over |

**Iterating `players.json` builds for every player ever named in any squad.** That is how
`export_matchup_store.py` came to simulate our 31-name registry against the opposition when the Test
squad was 14 — the excess being a CA XI squad archived eleven days earlier, still costing full Monte
Carlo on every pair. Use the registry as a **lookup**; take the roster from `squads.py`:

```python
from squads import roster, live_slugs, resolve
for slug in live_slugs():                 # archived squads skipped by default
    for pid, rec in resolve(roster(slug)):
        ...
```

`python squads.py` prints every squad, its team, its size and its state.

### Archiving a squad

Set `"archived": "<date>"` on the slug in `squads.json`. The roster **stays in the file** so it can
be read, restored and audited — un-archiving is deleting one line — but no builder prepares for it:

- `build_player_site.py` skips archived slugs (`--squad` to name them, `--include-archived` to override)
- `attack_cards.py` builds for live squads only
- `export_matchup_store.py --squad` takes its roster from `squads.json`, and **refuses** when every
  squad is archived rather than falling back to the registry
- `build_squad.py` refuses to write to an archived slug — *before* it spends a warehouse round trip
  per name — because a new series wants a new slug

**Archiving the site is not archiving the squad, and the site went first.** CA XI's packs went
offline 2026-08-10 and its 14 names drove the store for another eleven days. Take both.

Archived so far: **`bangladesh-home-2026`** (2026-08-31) · **`bangladesh-caxi-2026`** (2026-08-10,
folded in from the retired `squads_caxi.json`).

### Adding ONE player to an existing squad — still by hand

`build_squad.py` resolves a *whole* squad from a name list, so it is the tool for a **new** series,
not for adding a name to a live one. To add one player, edit the two files:

- **`squads.json`** — append the id to that slug's `players` list.
- **`players.json`** — only if they are new. A player can already be here from another squad
  (Renshaw was, from the CA XI work) and need nothing but the roster line.

Then re-run the pipeline below from `publish_site.py`. No warehouse rebuild is needed — nothing about
the opposition changed.

**Taking players off a live roster: `not_picked`** (Tom, 09-11-2026). England ODI's roster held 22,
the 14 Australia named on 02-11 plus eight set before the announcement. The eight moved from
`players` to a `not_picked` map (id → why) on the same slug, so bringing one back means moving the
id into `players`. Their rows also came out of the matchup store and h2h (snapshot
`~/bak/sq-2026-11-09` on the box), and their old hub pages were moved, not deleted, to
`hub_stale` there, because `build_hub_packs` never removes a page and the hand audit walks every
page in the folder. A pack page stays in storage once uploaded (`upload_packs` never deletes), just
unlinked.

**One of ours kept in the squad and left off the player packs: `hidden`** (Tom, 01-12-2026: "the
rest can just be hidden for now"). A `hidden` map (id → why) on the slug in `squads.json`. The
player stays in `players`, so the match-up store, the bowler types the opposition cards are built
for (`_our_groups`), Scouting and the planner all keep them, and the type they bowl keeps its plans
and its coaches' notes. Only `squads.pack_roster` drops them, which `build_hub_packs` and
`build_player_site` read: no pack pages, no index line, no clip file. `build_hub_packs` never
removes a page, so their old hub pages are moved aside before the build (`<player-slug>-*.html`).
Bring one back by deleting their line and rebuilding the packs. New Zealand Tests started with 13
of the 20. Swepson came back on 13-12-2026 (Tom) with Kuhnemann added, so the packs carry 16 of
the 22 (below, § Kuhnemann into the squad). Use `not_picked` when a player should leave the roster
altogether.

**An opposition player out of a series is WITHDRAWN, never removed** (Tom, 13-11-2026: "a player can
be in a squad, never play a game, be removed, but will still be part of that squad", as in
selectionplanner). Set their tier to `withdrawn` in series.json (the `tiers` map and their group
`reports` entry) and record them in the entry's `withdrawn` map (`name`, `date`, `why`, `was` = the
tier they had). Nothing else changes: they stay in the pin, the store, the about file, h2h and the
planner, so every builder keeps them and the roster check passes. Scouting shows their card under a
**Withdrawn** heading at the foot of each page, with the coaches' notes and fields on it, and the web
reports' index marks them. The player packs skip them (`build_hub_packs` filters the opposition order,
`build_player_site` the roster its cards come from). Their old card pages in the hub folder are moved
to the snapshot, since `build_hub_packs` never removes a page. Bringing one back is setting the tier
back to `was`. Jacob Bethell (both England series, 13-11, with six fields and two notes of James
Franklin's on him) was the first. Josh Tongue had been removed on 09-11 by deleting his rows, the old
way, and was put back as withdrawn. Run `playerpacks/fieldbackup.py who <id>` first and tell Tom
what it finds.

**`build_squad.py` is now safe to run for a new squad** (it was not before 2026-08-31): it snapshots
both files, **merges** into the registry instead of replacing entries — only `name`/`role`/`packs`
are derived, so `bowl_types`, `bowl_groups`, `new_ball_footage`, `similar_bowler`, `release_detail`
and `prefs` survive and it prints what it kept — and carries `team`/`archived` across a re-resolve.
Verified: re-resolving Renshaw into a new squad keeps his `bowl_groups`, leaves the other 29 registry
entries byte-identical, and leaves both archived flags alone.

⚠ **`role` IS still overwritten**, because it is derived from the warehouse. `packs` was too, and
that is fixed (2026-09-01): a player whose registry entry has hand-set `bowl_types` keeps
`"bowling"` even when the career ratio calls them a batter, and any pack already in the registry is
carried across. Renshaw was the case — derived `["batting"]`, kept `["batting","bowling"]` — and
losing it would have dropped him from `export_matchup_store`'s `our_bowl` while `bowl_types` kept
building his bowling page. The script prints every such `!` note.

**Name resolution matches the FIRST NAME, not just the surname** (fixed 2026-09-01). It used to
take whichever surname match had the most career balls, which on the Zimbabwe ODI squad silently
returned **Shaun** Marsh for Mitch Marsh, **Mitchell** Johnson for Spencer Johnson and **Alex**
Davies for Joel Davies — three of fifteen. Nothing in the output revealed it because only the
*input* name was printed back. It now scores exact > prefix (Mitch→Mitchell, Matt→Matthew), prints
the **warehouse** name in its own column, and flags both surname-only matches (Ollie→Oliver, no
first-name signal) and any alternate it could plausibly have picked. Always read that column.

`--format Test|ODI|T20I` records what the squad was picked for; nothing in `series.json` carries
format, so it cannot be inferred and defaults to Test.

### Opposition tiers — `series.json`, and batters need the `tiers` map (2026-09-30)

A tier (`xi` / `squad` / `fringe`) groups the opposition cards on the packs and the coach view.
It used to live only on each group's `reports` entries, and a group bakes **bowling** reports — so
only bowlers could carry one, and every opposition batter read "In the squad" whatever the coaches
had decided. A series entry now takes a squad-wide `tiers: {id: tier}` map, read by both
`build_player_site._opp_tiers` and `build_coach_site._tiers`. **Keep the group tiers and the map in
step** — the group entries win in the coach view, the map fills everyone else. Never list a batter
in a group's `reports` to tier them: that bakes a bowling report for them. South Africa Test, set by
Tom 30-09: XI Markram, de Zorzi, Stubbs, Bavuma, Bedingham, Mulder, Verreynne, Jansen, Harmer,
Maharaj, Rabada.

### The field that fails silently: `bowl_groups`

`_our_bowl_groups()` types each of our bowlers from the **matchup store's `they_bat` rows**. A
part-time bowler has no sim profile, so they are not in those rows and the store cannot type them.
Without `bowl_groups` in `players.json` their pack still builds — it just links the **combined
overview** batter reports and the macro pace/spin plans instead of their own type's. The page looks
complete while serving plans built mostly from other bowling types, which is the same pooling defect
the reel-scoping rule exists to prevent.

So for any of our bowlers the store can't type, name the group explicitly:

```json
"2480059": {
  "name": "Matt Renshaw", "role": "Batter",
  "packs": ["batting", "bowling"],
  "bowl_types": ["spin"],
  "bowl_groups": {"spin": "off_spin"}
}
```

Verify it on the **built page**, not the config — the link targets are the tell:

```bash
grep -o "_batting_test_[a-z]*_vs_[a-z_]*\.pmode" player_site/matt-renshaw-bowling-spin.html | sort | uniq -c
```

It should match a known-good pack of the same type (Renshaw's off-spin links are identical to Lyon's).
A page with **no** `_vs_` links at all is the silent fallback.

Three smaller things worth knowing:

- **`bowl_types` creates the bowling page, not `role` or `packs`.** `build()` reads only `bowl_types`
  to decide which pages to write. `role` controls the roster grouping heading, `packs` is effectively
  documentation. A specialist bat who bowls a bit can stay `role: "Batter"` and still get both packs.
- **The batter's hand comes from the matchup store's `we_bat` rows**, so a player missing there
  defaults to `rhb` and their batting pack links the wrong hand's bowler reports. Check they're
  present before building. ⚠ The hand audit does **not** catch this on its own: it reads the same
  store, so a player missing there is a page it cannot test. Since 24-09 it counts those pages and
  the gate refuses on any — that is the catch, not the hand test.
- **Their attack card and h2h footage come from the matchup store too**, not from `squads.json`, so
  both are usually already built. `build_h2h.py` reads `we_bat` / `they_bat`, never the roster.

## The pack pipeline, in order — and the step that isn't obvious

```
build_batting_reports.py / build_reports.py   render into reports/
publish_site.py --out site                    bake into the coach-site group folders
inject_reports.py                             bake into site/<series>/batters/   <-- REQUIRED
build_player_site.py --out player_site        the packs
publish_packs.py aus                          assemble -> link check -> hand audit -> push
```

**For a white-ball series, everything upstream takes `--fmt` and the opposition data comes first.**
The full chain, in dependency order (Zimbabwe ODI as the worked example):

```
matchupmodel/scripts/build_batter_response.py  --fmt ODI      profile CSVs, once per format
matchupmodel/scripts/build_bowler_delivery.py  --fmt ODI      (Test keeps unsuffixed filenames)
matchupmodel/data/opp_squad_zimbabwe.json                     pin the opposition XV by hand
matchupmodel/scripts/export_matchup_store.py --opp Zimbabwe --fmt ODI --squad <our slug>
build_opponent_about.py --opp zimbabwe --fmt ODI              ~40 min, the long pole
build_overview.py       --opp zimbabwe --fmt ODI --group …    once per bowler group
build_h2h.py            --opp zimbabwe --fmt ODI              format order follows the PACK
build_shot_matrix.py    --opp zimbabwe --fmt ODI
build_batting_reports.py --fmt ODI --ids <opposition batters>
build_reports.py --format ODI --ids <opposition bowlers>
render_matchups.py --opp zimbabwe
… then publish_site -> inject_reports -> build_player_site -> publish_packs as above
```

`build_conditions.py` is **skipped for white-ball**: it scopes correctly with `--fmt` but still
measures against `REF_CONDITIONS` = NZ/SA/ENG, the SENA-away seam-and-bounce benchmark, which is a
Test idea. Pick a white-ball reference set before using it.

**Suggested Fields are omitted from non-Test packs** and `build_overview` prints why. The ODI stock
fields and out-of-circle limits exist in `cricket_core.fields`, but `field_engine`'s tactics are
red-ball. See `ODI_PACKS_PLAN.md` Layer 3.

`inject_reports.py` exists because `_scouting_urls` links `scouting/<series>/batters/<base>.pmode.html`
and **no series.json group produces that folder**. It had been filled by a script outside the repo,
so a plain `publish_site.py --out site` wiped it and the next assemble produced a bundle full of dead
links (2026-08-10). Same lesson as the scratchpad assemblers: **a pipeline step that isn't in the repo
isn't part of the pipeline.** The scheduled "Scouting Reports Refresh" task runs `publish_site`, so it
wipes that folder every few days — re-run `inject_reports.py` before assembling.

`build_player_site.py` **clears `player_site/` before writing**, so an interrupted build leaves an
empty directory. Never publish a partial build; re-run it.

**A stalled file count is NOT the wedged signal — it's the normal shape of this build.** It writes
the photos and the roster index in the first minute (~154 files), then resolves clips for tens of
minutes writing *nothing*, then emits the ~34 player pages at the end. Measured 2026-08-21: flat at
154 files from 09:17 to 09:35, then complete. Judge it by **CPU accumulating** instead — that run
climbed 20s → 29s → 39s while the file count sat still. A wedged run is CPU flat as well, over tens
of minutes. It has hung with the warehouse perfectly reachable, so a stall is not proof of a VPN drop.

### Run a batch UNBUFFERED, or you cannot tell working from wedged

`python … | grep -v WARNING` block-buffers stdout, so a batch that prints one line per report shows
**nothing at all** until ~8 KB accumulates. Combined with the note above, that is a trap: an empty
log reads as "quiet phase, still working" when it may be a dead process.

It cost 45 minutes on 2026-09-02. A `build_reports` batch hung on a Chrome print — python at 4.1 s
of CPU after 45 minutes, Chrome up and idle, **zero** reports written — while the log showed only
the header line. The tell was file **mtimes**: the newest PDF was still from the previous evening.

- Run batches as `python -u …` **with no pipe**. The harness captures output either way, and `-u`
  plus no pipe means one visible line per report.
- Judge a suspected stall by **CPU accumulating** and **output-file mtimes**, never by log silence.
- Chrome hanging mid-print is a real failure mode with no timeout around it. Killing the task
  cleans up its Chrome processes; a single re-render then works (Raza: 73 s end to end), so a wedge
  is usually transient rather than a code fault — check before you go looking for a bug.
- For a long batch, put a watchdog on it (`Monitor` with a stall check) rather than reading silence
  as progress.

## Archiving a finished series

Two halves, because the two sites fail differently. The **coach portal** rebuilds itself from
nothing every refresh, so a finished series either keeps being rebuilt forever or gets frozen. The
**player-facing pack site** is a normal repo, so archiving it is a tag and a switch.

### The coach half — freeze it into the portal

```powershell
.\venv\Scripts\python.exe archive_series.py freeze bangladesh-home-2026
.\venv\Scripts\python.exe archive_series.py list
.\venv\Scripts\python.exe archive_series.py restore bangladesh-home-2026   # bring it back live
.\venv\Scripts\python.exe deploy_scouting.py --repo https://github.com/tbcricketau/scouting-reports.git
```

`freeze` copies the **built** pages from `site/<slug>` to `archive/<slug>`, stores the series.json
entry inside the copy, and lifts the entry out of `series.json`. `publish_site.build()` then stages
`archive/` into the portal at `archive/<slug>/`, behind the same password, reachable from one
**Archive** card on the index rather than as a peer of the current series. It copies, never moves,
and snapshots `series.json` first.

**Why freezing is necessary at all:** `build()` clears its output directory except `.git` and
re-bakes only what `series.json` lists ([publish_site.py:177]), and `deploy_github` force-pushes,
which discards the repo's history. Nothing survives on its own, and nothing hand-placed in
`scouting-reports` survives the scheduled refresh either — same lesson as `inject_reports.py`.

**Why an archive can't just be left alone:** clip URLs carry a read SAS baked into the HTML with a
~6.5-day life (`DEFAULT_SAS_HOURS`). A frozen page is a page whose vision dies within the week.
`restamp_sas()` rewrites the query string on every blob URL under the staged copy and touches
nothing else — no warehouse, no blob probing, no re-derivation — so the pages stay exactly as baked
while the footage keeps playing. It keys on the **container** (`fairplay` / `hawkeyeupload`), not
the storage account, so it needs no private `cricket_core` constants. Verified on the Bangladesh
archive: 5,286 URLs re-stamped across 127 pages, and every page byte-identical once the SAS is
stripped from both sides.

`restore` puts the entry back in `series.json` and leaves the frozen copy alone. The reports must
still be in `reports/` for the next build to bake them — that is what makes a restore possible, and
it is the thing to check before deleting anything.

Archiving adds **no new link-check findings** — the Bangladesh freeze measured 0 errors and the same
33 pre-existing orphan warnings as the live site (the `.pmode.html` player-mode pages, which only
the packs link). Once the pack site is offline those copies in the archive are the only surviving
player-mode pages, so keep them.

### The pack half — tag, note, Pages off

1. `git -C player_pack_site tag -a archived-<date> -F <msg file>` and push the tag.
2. Add an `archived` note to the bundle's entry in `publish_packs.py` — publishing then exits with
   that message unless given `--revive`.
3. **Tom disables GitHub Pages** on the bundle repo (Settings → Pages → source None). Repo and
   history stay intact.

Say in the note what the archive does *not* carry. Both archived bundles have a dead SAS baked in,
so reviving means rebuilding from source, never re-pushing the tag.

### ⛔ ADDING A REEL MUST NOT TOUCH A COACH'S NOTES OR FIELDS (Tom, 09-11-2026)

**The hard rule for the Coaches Hub scouting site**: when a playlist, reel or any other build
output is added to a bowler or batter card, it is **added beside** what is already there. Nothing
a person typed or set is removed, replaced, reordered or rebuilt as a side effect. If adding the
new thing cannot be done without rewriting something a human owns, **stop and ask** — the same
rule as the root [`../CLAUDE.md`](../CLAUDE.md) § Never destroy human work, stated here because
this is where it is easiest to break without noticing.

What on these pages is human work, and must survive every build:

- **The coaches' notes** on every card (`COACHES' NOTES · vs right-handers`) and the **saved
  fields** — both live in the **planner**, not in this repo, and the page fetches them when it
  opens (`/fields/<planner_series>/api/fields?pack=<group>`). A site rebuild cannot hurt them;
  **a write to the planner's API can.** Never PUT or POST a whole record to replace one — merge.
- **Hand-written content in a data file**: a tactical line, a retyped card, a note in
  `bowler_plans_*.json` or an overview. These sit next to generated fields in the same file, so a
  builder that rewrites the file wholesale takes them with it.
- **Whatever is already in `about`.** `build_opponent_about.py` regenerates
  `data/opponent_about_<key>.json` in full, so a reel written into it is lost on the next build —
  and worse, a hand-edit in it would be too.

The pattern that follows from this, and the one the variations reel uses: **a new reel goes in its
own sidecar** (`data/variations_<key>.json`, written by `videobuilder/scripts/publish_variations.py`),
is read at build time, and is merged into the card's buttons in `_bowler_vision`. Nothing already
on the card is read-modify-written. A sidecar is also what makes the reel safe to rebuild: delete
it and the card goes back to what it was, with every note and field untouched.

⚠ It is a separate file from **`manual_vision_<opp>.json`** for the same reason: that one is
**maintained by hand** for uncapped players (`manual_vision_bangladesh.json` is somebody's work)
and a builder must never write it.

### The Variations reel (09-11-2026)

An analyst hands over a folder of cut variations — `<Player>/<Variation>/<Player> - <Variation>
N.mp4`, plus a loose headline clip per variation. The England ODI set was 11 bowlers, 87 clips,
1.87 GB. The route from that folder to a button on a card:

1. **`videobuilder/scripts/publish_variations.py`** uploads the clips to the media store behind
   the durable policy (a year, revocable), resolves each folder name to a warehouse player id, and
   writes `data/variations_<key>.json`. Re-running **skips what is already uploaded at the same
   size**, so a second batch of bowlers costs only the new files. ⚠ The sidecar holds **signed**
   links, so it is gitignored — data, never source. **A run ADDS to the sidecar** (since
   10-11-2026, videobuilder `5c2b48f`): every bowler it does not cover is kept byte for byte and the
   old file is copied to `data/_history/` (gitignored, signed links too) first. Before that it wrote
   the file from the folder alone, so `--only <one bowler>` would have taken every other reel off
   the cards. A `captions.json` in a player folder adds a note to a clip's caption ("· T20I").
2. **Both surfaces read it and add one button**, keyed `var`, hand-free:
   - the coach scouting card — `build_coach_site._variations` + `_bowler_vision`, drawn by
     `coach_bowlers.js reels()`, tooltip naming the variations it holds;
   - the player packs — `build_player_site` writes `var_<bid>` into the player's clip sidecar and
     `build_hub_packs._bowler_reels` renders it.
3. The **original** clips are uploaded, or a render's **clean** per-ball files
   (`renders/<collection>/balls/<plan>/`, `clean: true` in its playlist.json, since 09-11-2026). A
   burned-in label would read twice under the caption the pack's own player draws. `videobuilder/scripts/plan_from_folder.py` builds the combined per-bowler
   video from the same folder when one is wanted for a meeting — it is not what the packs use.

Decisions on the England ODI set (Tom, atq 09-11-2026): **ODI only** for now, not the T20I series,
and the combined videos stay on disk, unpublished. The reel went **live on 09-11** — eight of the
eleven roster bowlers, 70 clips, on the scouting cards and in the hub packs in one upload.

The three with no folder (Archer, Bethell, Root) are **not** waiting on the analyst any more: Tom's
later call the same day was to **build theirs from the warehouse** through
`videobuilder/scripts/plan_variations.py`, with a QA pass before a coach sees them, because the
eight live reels are a human's selections and an unchecked list beside them would make the button
mean two different things. `videobuilder/docs/VARIATIONS_PLAN.md` § A third round. A set that
lands from the analyst later still goes through `publish_variations.py`, which skips what is
already uploaded.

**Archer's went up on 10-11-2026** after Tom's QA in the editor: the 10 slower balls and the 4
cutters under 131 kph from his reviewed plan, 14 clips, the plan's Wickets section left out (most
of those balls are not variations, Tom) and the three cutters at 131-138 kph too. Nine are T20Is
and say so in the caption. Staged from the render's clean per-ball files into the analyst's folder
shape and published with `--only "Jofra Archer"`. Tom's plan file was read, never written, so it
still shows those cutters included. Bethell and Root wait on his QA.

### Sweeps against spin, ramps against pace (10-11-2026)

Tom asked for them on the batter cards of the hub packs, mocked first and approved as mocked. On a
spin bowling pack: the share of balls a batter plays as a sweep, reverse sweep and slog sweep against
our bowler's type, with runs, strike rate and outs; a **Sweeps** pane on the wagon wheel, one line per
scoring sweep, coloured by the sweep, no dot at the end; and a reel of each. On a pace pack: ramp and
reverse ramp the same way, no wheel, and **False v slower ball** in the figure row (Balls makes way,
the sample line already gives it).

- **`build_shot_types.py --slug <slug>`** on the box writes `data/shot_types_<opp>.json`, a sidecar,
  so nothing in pack_extras or the about file is rewritten. Run it before `build_player_site.py`.
- **Shot codes, as Tom grouped them**: Sweep = sweep (9) + paddle (26) · Reverse sweep (18) · Slog
  sweep (15) · Ramp = ramp (17) + paddle (26) · Reverse ramp = 32 + reverse sweep (18) against pace,
  how older matches code it. Switch hits are left out. Slower ball = coded variation 5, 8, 9, 24, 25
  (lookup 2812), no speed backfill.
- **The reels are a new kind, and went into all four places**: the builder, `build_player_site`
  (added beside the clip file's other reels, keys `swp`/`rsw`/`slg`/`rmp`/`rrm` + the scoring reels'
  type code), `build_hub_packs._batter_reels` (list and card), and `audit_pack_hands`, twice: its
  `_classify` holds them to the batter, the declared type and the format like `sco`/`dsm`, and its
  clip index reads the sidecar, without which the first build was refused on 138 reels it could not
  map to a delivery. A type with no
  clips of a shot falls back to the wider spin or pace set, starred and footnoted.
- **The clips live in the Pages clip files**, so the upload carries `players/<slug>/` as well as
  `packs/<slug>/`. `~/tmp/box_eng_1011_s6.sh` on the box is the pattern.
- **Scouting's Pace and Spin packs carry them too** (Tom, same day): the figures under the scouting
  notes, False v slower ball in the Pace row, and on a Spin card a **Field | Sweeps** switch on the
  field panel, his choice over a wheel beside the field. No ramps wheel anywhere, and no reels in
  Scouting. `build_coach_site._shot_view` feeds `coach_pack.js`. Upload `coach/<slug>/` and
  `coach/*.js` only: the box's Scouting index lists just what the box has built.

### Boundaries off their bowlers, a reel per hand (06-12-2026)

Tom asked for boundaries beside the stock, wicket and head-to-head reels on the opposition bowlers,
left-handers first. A **Boundaries** button on each bowler's row and card in our batting packs: that
bowler's newest 20 fours and sixes off the bat to the pack batter's hand that play, captioned
"Four · dd-mm-yyyy". The pack's own format only, nothing borrowed and no other-hand stand-in, so it
is never starred, and a hand with none has no button (Foxcroft, with no Test record).

- **`build_boundary_reels.py --slug <slug> [--hand lhb|rhb] [--only <ids>]`** on the box writes
  `data/boundaries_<opp>.json`, a sidecar. A run for one hand or named bowlers keeps the rest of
  the file. About 90 seconds for 11 bowlers. Run it before `build_player_site.py`.
- **The four places**: the builder, `build_player_site` (keys `bdyL_<bid>` and `bdyR_<bid>`, added
  beside the clip file's other reels), `build_hub_packs._bowler_reels`, and `audit_pack_hands`,
  twice: `_classify` holds the key to the bowler, the hand and the format as a stock reel, and its
  clip index reads the sidecar.
- New Zealand Tests, both hands, went up on 06-12: 260 new reels (1,488 to 1,748), every gate clean,
  fieldplans 0 lost and 0 changed. `~/tmp/box_nz_bdy.sh <lhb|rhb|batters>` on the box is the whole
  run in three minutes. Not on Scouting's Their bowlers cards, and not on the Pages packs' own pages.

**Their batters too, one reel per bowling type we bowl** (Tom, same day: "be very careful to not mix
up types", and a reel that is not the exact type "very clearly labeled"). `build_boundary_reels.py
--slug <slug> --batters` adds a `batters` block to the same sidecar. A **Boundaries** button on each
batter's row and card in our bowling packs, after Dismissals.

- **Every ball is typed by the coded style and arm** (`_type_of`, the `_STYLE_ROW` tests, which are
  the hand audit's own CASE), and a ball with no type is in no reel. A reel holds one exact type,
  key `bnd<RP|LP|OS|LO|LS|LU>_<bid>`, and the audit holds it to exactly that type.
- **A type with none on film** takes the batter's boundaries against the rest of the same family,
  key `bndp_`/`bnds_`, which the audit holds to the family: pace is never under spin. The sidecar
  records the types in it (`types`), the clip file's title names them, and the button repeats the
  title with a star, "Boundaries v right-arm pace*", over the footnote "* No boundaries on film
  against left-arm pace. This reel is against right-arm pace".
- Test footage only, nothing borrowed from another format. A pack with no exact type (a macro
  pace or spin pack) gets no boundary reel.
- New Zealand, 06-12: 258 more reels (2,006 in all), 138 bowling pack pages carry the button, 10 of
  them the wider "v right-arm pace*" form on a left-arm pace pack (Smith, Duffy, O'Rourke, Rae,
  Foxcroft). Every gate clean.

### Front on, a supplied video per bowler (07-12-2026)

Tom supplied a zip of front-on broadcast footage, one compilation of about three balls per New
Zealand bowler (11 videos, 14 to 26 seconds). His calls (atq): one clip as supplied, a button
called **Front on**, last in the bowler's list, the same video on both hands' batting packs, player
packs only (not Scouting).

- **`videobuilder/scripts/publish_variations.py --kind fronton`** uploads to the media store under
  `vision/fronton/` and writes `data/fronton_<key>.json` (signed links, gitignored), the Variations
  route with its own sidecar. `--ids "Folder=ID"` names the player for a folder that does not
  resolve: two Daryl Mitchells, and the folder spelt "Matthew Fischer".
- Key `fro_<bid>`, hand-free: `build_player_site` adds it, `build_hub_packs._bowler_reels` draws
  it after Variations, `audit_pack_hands` counts it as `fronton` with the hand-supplied reels (no
  delivery behind it, so nothing to check).
- **Publish from the build machine.** The laptop's link dropped every large upload (three tries,
  an SSL write error on the first 58 MB file). The zip went to the box by scp and 376 MB uploaded
  there in 11 seconds. The box has no videobuilder checkout: the publisher and
  `plan_from_folder.py` were copied to `~/projects/videobuilder/scripts/`. `~/tmp/box_nz_fro.sh`.
- Live 07-12: all 11 links answer, 156 pack pages carry the button, gates clean, fieldplans 0 lost.
- **Ajaz Patel's added 15-12-2026** (Tom, one video from his Downloads): `--only "Ajaz Patel"
  --ids "Ajaz Patel=2793870"` into the same sidecar, the other eleven entries proven unchanged, and
  the Pages build's 16 clip files compared before and after with only his `fro_2793870` key new
  (`~/tmp/box_nz_fro_ajaz.sh`, `~/tmp/fro_cmp.py`, snapshots in `~/tmp/before_fro_ajaz`). That
  compare is the pattern for adding one more bowler's video.
- **Matthew Fisher's taken off 17-12-2026** (Tom: the video is of another bowler). His entry came
  out of the sidecar (the file as it was in `data/_history/`), the packs were rebuilt and
  `fro_cmp.py … -fro_4390006` proved his key the only reel gone (`~/tmp/box_nz_fro_fisher.sh`,
  snapshots in `~/tmp/before_fro_fisher`). The video itself is still in the media store, linked from
  no page. A corrected video goes in as Ajaz's did, with `--ids "<folder>=4390006"`.

### The bowling plan summary, every batter on one page per bowling type (07-12-2026)

Tom's old pace meeting slide (Batter, Bowling plan, Key field placements) as a page that reads the
planner. His calls (atq 07-12): one table per bowler type, the first row of every bowling pack and
a tab in Scouting, a batter with no coaches' note shows the plan from the data marked "From the
data", all 16 batters with the XI first, the pack copy as at the last Publish to players, and print
from the Scouting copy.

- **`plan_summary.py` and `plan_summary.js`** hold the page. A build writes who the batters are and
  the plan from the data. The coaches' notes are fetched when the page opens, so none of their work
  is stored in a built file and no build writes to the planner.
- **Key field placements names only the key fielders, and a coach picks them** (Tom, later on
  07-12, his option C. The first build listed every saved field in words behind a button each, and
  he did not want every field listed). On the Scouting page a coach presses Set key fielders on a
  row and taps positions: slips with a count, the key fielders, and Out for the rope. It is not
  read from the saved fields and saving it touches none of them.
- **They are saved through the planner's own notes save**, `POST /fields/<series>/api/notes`, under
  the pack `kf_<type>` (`kf_right_pace`), one line per pick: `S:3`, `K:Gully`, `O:Deep fine leg`.
  So every save is a revision, a clash answers 409 with the other coach's picks, Publish to players
  sends them with the notes and fields, and `fieldbackup.py` covers them. No change to the
  playerpacks app was needed. At most 14 positions (the notes store keeps 15 lines). A row with
  none reads "Not set yet". Tested against a local file store on 07-12, not yet used on the live one.
- **Packs**: `build_hub_packs` writes `<player>-plans-<type>.html` and a green Plan summary row
  above the batter list. The name carries neither "-batting" nor "-bowling-", so the hand audit
  does not read it as a pack page. Script at `/packs/plans.js`, so stage `packs/*.js`.
- **Scouting**: `build_coach_site._summary_page` writes `plans/summary.html`, a Plan summary tab
  under Bowling plans (in `nav.json` too, so the planner shows it), every type with an overview,
  the coaches' saves as they stand, and a Print button, A4 landscape.
- **Print: the table alone, the likely XI on page 1 (Tom, 10-12-2026: the preamble printed and the
  XI ran over two pages).** Before any print (the button or Ctrl+P, `beforeprint`), `plan_summary.js`
  `prepare()` puts `ps-print` on `<html>`, hides everything outside the table's own chain (hub bar,
  crumbs, tabs, heading, lead, publish bar), and lays the table out at the page's width (1062 x 723
  CSS px, A4 landscape less 8 mm margins). It then zooms so the XI fits one page, between 0.75
  (about 6 pt, the floor) and 1.2 (a short XI prints larger). If only shrinking fits it, the notes
  try two columns inside each cell and keep them when that prints larger. "Likely XI" heads the XI
  in print in place of the chips, and "Also in the squad" starts page 2. The photos stay, at 26 px
  (Tom, after printing it on 10-12: there is room across the page). The print rules sit under
  `html.ps-print`, not `@media print`, so the script can measure them on screen first. The pack copy
  has no Print button, so it never gets `ps-print` and prints as before. Measured on New Zealand
  with the live notes: 3 pages became 2, right-arm pace's XI fits at zoom 0.995, left-arm pace's
  prints larger, and doubled notes fit in two columns. The check is a local harness (the real page
  builder, the hub's dressing, the planner's notes read-only, headless Edge `--print-to-pdf`).
  Live 10-12 (`~/tmp/box_nz_psprint.sh`: coach view only, 5 files, vision gate clean, fieldplans
  0 lost and 0 changed).
- **Key fielders are set in Set Field Plans, and the summary is a preview (Tom, 08-12-2026).** The picker moved to the batter's card in the planner, under the notes, batter side only (playerpacks `static/fields.js` `initKf`, same `kf_<type>` lines, same two position lists as `plan_summary.js`: change both together). The Scouting page is the last Bowling plans tab, **Preview plan summary**, view only, with a link on each row to that batter's card in the planner. A change to the picker needs the playerpacks app deployed (`cricket-core/scripts/deploy_container_app.py playerpacks --apply`, from the laptop with playerprofile's venv), not just an upload.
- Tom is showing the coaches the other two options (tick fielders on a saved field, a typed line)
  from the draft in case they prefer one.
- **Spare is the coach's to set, and no build names one (Tom, atq 09-12-2026).** A third row in the
  picker beside Key and Out: several spares allowed, any position from either list, and a position
  may be a spare and a key or out fielder at once. Every pick counts to the 14. Saved as `P:<position>`
  lines in the same `kf_<type>` notes. The picks show on the plan summary, under the field on the
  Bowling plans cards (`coach_pack.js keyFielders`) and under Your field on the pack cards
  (`hub_pack.js drawKeyFielders`, as at the last Publish to players). The card readers parse the
  lines as saved and hold no position list, so the two lists live only in `fields.js` and
  `plan_summary.js`. The spare the build named on an estimated field (`spare`, `spare_name`,
  `option1_spare`) is no longer read by any page, on either side. The builders still write it, to be
  taken out at the next full rebuild. A spare a coach set on a saved field with the editor's
  Spare fielder dropdown still shows under that field.

### Scouting's batter card tidied, and the short ball from 10 m (07-12-2026)

Tom, from a screenshot of a Pace card: mixed font sizes in the figures, scouting notes with no line
breaks, the sample label too prominent, and "vs the short ball" reading "too few" on large samples.

- **`coach_pack.js`**: every figure is one size with a small line under it for its sample. The
  overview's text values are split for it ("leg (56% of runs)" reads 56% over "Runs on the leg
  side", "Caught (62%)" reads 62% over "Out caught"). A figure with no sample reads n/a. Coaches'
  notes lose a typed leading dash. The scouting notes are one fact per line (`scoutLines`), a pace
  card's ramps are the last line, and the row's `note` (what the figures are read from) follows in
  small type as "Sample: …". A Spin card keeps its sweeps figures, which key the Sweeps wheel.
- **The short ball is pace pitched 10 m or further** (`batter_profile.short_ball_rows`), for
  Scouting (`build_overview._short_read`, still 40 balls minimum) and the hub packs
  (`build_pack_extras`). It was the `Short` length band, 12 m and further: 61 of Latham's 6,392
  tracked pace balls against 422, and 13 of 16 New Zealand batters had no figure. Now 13 of 16 have.
- **`refresh_short.py --slug <slug> --apply`** re-reads that figure alone for a series already
  built (about 30 s a batter) and copies the files to `data/_history/` first. Used for New Zealand.
  ⚠ It printed 29 rows whose ball count differs from the stored one: the record has moved since
  01-12 (new Tests, and Nathan Smith is over 300 Test balls so his first-class top-up no longer
  applies: 2,805 stored, 342 now). Those cards' other figures are still as built on 01-12. A normal
  rebuild of the overviews and pack figures puts everything on one date.
### Jake Weatherald into the New Zealand Test squad (07-12-2026)

Tom: in as a batter. `squads.json` roster plus an `added` note, a batting pack only. On the box
(`~/tmp/box_nz_jw.sh`) the store was exported whole and **his ten `we_bat` rows alone** were added
to the store in use, and the same for head-to-head (he has no meetings on film with their
bowlers). Snapshots in `~/tmp/before_jw`. 14 player packs. Scouting's Match-ups page is a baked
copy and does not show him.

### Kuhnemann into the squad, Swepson back on the packs (13-12-2026)

Tom: Matthew Kuhnemann in as a left-arm orthodox spinner, batting and bowling packs, and Swepson's
`hidden` line deleted. 16 player packs (`53331fd`). `fieldbackup.py who` found nothing saved under
either. The same pattern as Weatherald, inside the go-live run (`~/tmp/box_nz_golive2.sh`,
snapshots `~/tmp/before_kuhn`): the store exported whole aside and **his rows alone** added to the
store in use, 10 `we_bat` (no Test batting profile, so the cohort read, left-handed from the
warehouse) and 16 `they_bat` from his own Test record. Head-to-head the same: his 1 batting pairing
(16 clips) and 2 bowling pairings (31 clips). Every other row as it was. 30 hub pages each.

### Ajaz Patel into their squad (14-12-2026)

Tom: added to New Zealand's squad, run on the box with the laptop closed (`~/tmp/box_nz_ajaz.sh`,
snapshots `~/tmp/before_ajaz`). Off `not_named` and into `tiers` and the bowlers group as squad
(coaches move him on Squad order), the pin in matchupmodel (untracked there, so copied to the box).
His rows alone were added to every file, and a comparison that strips his entries proved everyone
else unchanged: store (16 `they_bat`, 22 `we_bat`), head-to-head (+2, +1), the about file (built by
`--only-batters`/`--only-bowlers`, then his summaries alone from a `--facts-only --before` run), all
seven overviews, bowler plans and the planner's bowler side, `build_planner_batters --fill` (a card in
all five packs), pack figures, shot types, boundary reels, card balls. Then the pages, every gate
clean, upload. His headshot is Tom's photo (`cricket-core/headshots/2793870.png`), and it turned
out to be byte for byte the `photos/2793870.png` committed on 06-07 with the hand-collected
opposition photos (a Test-kit studio shot, source not recorded). So every machine shows the same
image. The box's copy, set aside during the run, was put back on 14-12.
1,546 new clips without a viewing copy went to the temporary machine (Tom atq), 1,543 made, the
machine deleted by the box when done.

### Spin bands for their spinners, the estimates switches, players' own fields (15-12-2026)

Three changes for Tom, all live for New Zealand the same day (`~/tmp/box_nz_spinbands.sh` and
`box_nz_ownfields.sh` on the box, every gate clean, fieldplans 0 lost and 0 changed both times).

- **A bowler's ball file says `spin`**, and `hub_cards.js` reads it there. Their bowlers and Set
  Field Plans passed no `data-spin`, so a spinner's pitch map was on the pace bands. For a series
  already built the flag was set in the files in place (header only, balls byte-identical). A new
  `build_card_balls.py` run writes it.
- **The series' switches live in the notes store, pack `cfg`, player "0"**, set on the Publish to
  players bar (`coach_publish.js`) and read by `hub_pack.js` as published. One line a switch:
  `E:bowlers:off` and `E:batters:off` hide the estimated fields on their bowlers' cards (our batting
  packs) and their batters' cards (our bowling packs), `P:own:on` shows players the Add your own
  field button. No line is the default: estimates shown, own fields off. A card with estimates off
  and no coaches' field shows no field panel unless key fielders are set. Scouting always shows the
  estimates. The pack's first field drawing waits for the switches, so nothing hidden flashes up.
- **A player's own fields** (playerpacks `fieldstore.save_player`, `docs/PLAYER_ACCESS.md`). Players
  share one login, so a field belongs to the pack it was made on: pack `pl_<our player>_<card pack>`
  (`pl_350104_vs_lhb`), which no coaches' page uses. A player adds, changes and removes theirs in a
  small editor on the card (`hub_pack.js`: drag the nine fielders, a name). Read live, no publish,
  and not counted by a publish. The server takes a players' write for a players' pack alone, and a
  field being changed must already be in that pack. Coaches see them in Set Field Plans marked
  "· player", and Add field there copies one into a coaches' field. A coach gets no buttons on a pack.
  Eight live fields a card. **`?own=1` on a pack page** shows the buttons for that browser session
  while the switch is off, for trying the editor. Tested on the live store under the throwaway
  series `zz_player_test`. ⚠ The drag had not been tried on a real phone when this went up, which is
  why the switch starts off.

### New Zealand, the full rebuild of the figures (07-12-2026)

Tom, after `refresh_short.py` showed 29 rows on a newer record than the 01-12 build: rebuild all
of it and keep every note and field. `~/tmp/box_nz_rebuild.sh` on the box, one builder at a time,
14:32 to 19:02 UTC, steps `~/build_logs/nz_rebuild.steps`.

- **Order**: fieldplans backup, about file, the seven overviews (left-arm pace with
  `--bucket-floor 30 --odi-plan-for 4090006`), bowler plans and the planner's bowler side, pack
  figures, shot types, swing, shot matrix, then the Pages build, hub packs, coach site, web
  reports, coach site again, every gate, upload, app restart. Head-to-head and the match-up store
  were left as they were.
- **Guards in the script**: it stops before any page is built if a player drops out of the about
  file or the planner's bowler list, and uploads only when every gate and the fieldplans diff are
  clean. The files as they were are in `~/tmp/before_0712`.
- **Result**: the same batters have a plan as before on every type (pace 16, spin 16, right-arm
  pace 16, left-arm pace 13, off spin 14, left-arm orthodox 15, leg spin 9 of 16). The plan line
  changed on 74 of the 112 rows. Hand audit 2,378 reels on 312 pages, vision gate 1,391 reels and
  10,346 clips on 134 coach pages, 0 findings. Fieldplans 0 lost, 0 changed. 576 of 1,674 files
  uploaded.
- **The box's disk filled during this run** (170 MB free of 30 GB). Tom, atq 08-12: the old `up_*` upload staging folders in `~/tmp` went (55 folders, 4.8 GB free after), `up_nz_kf` and every snapshot kept. Check `df -h ~` before a long build there.
- Jacob Duffy's batting role reads Lower order since this rebuild (Top order on 01-12), so he is no longer fourth in the order on our bowling packs.

### Squad order, set once by a coach and followed everywhere (08-12-2026)

Tom asked to order the opposition batters by hand, once, and have the player packs follow. His
calls (atq 08-12): coaches set it in Scouting on its own tab, **Squad order**, the first tab of a
series. Whole squad, with a separate bowling order. Coaches also move a player between Likely XI
and In the squad. Players see it at the next Publish to players. Tom sets the first order.

- **Saved through the planner's notes save**, pack `sq`, one row per opposition player, lines
  `T:xi|squad`, `B:<batting place>`, `W:<bowling place>`. So every save is a revision, a clash
  answers 409, Publish to players carries it and `fieldbackup.py` covers it. No build writes it.
- **`build_coach_site._order_page`** writes `order.html` (script `coach_order.js`, served as
  `/coach/order.js`): two columns, ▲ ▼ and To squad / To XI, Save posts the changed rows.
- **One reader, the app's `/static/squadorder.js`** (`SquadOrder.load`, `tier`, `sort`), used by
  the Pace and Spin packs, Their bowlers, the plan summary, Set Field Plans (playerpacks
  `fields.js`) and the hub packs (`hub_pack.js`, with `view=players`). A player with no saved place
  follows the placed ones in the order the build gave. Withdrawn and fringe are never overridden.
- **A built page still carries the build's order** and is re-ordered when it opens. A hub pack
  page always writes both lists (`data-tier='xi'` and `'squad'`) so a player can move between them.
- Live 08-12 (`~/tmp/box_nz_sq.sh`), gates clean, fieldplans 0 lost and 0 changed. Not yet used on
  the live store. A change to `squadorder.js` or `fields.js` needs the playerpacks app deployed.

### Slow playlists, and viewing copies for the hub (08-12-2026)

Tom reported slow playlists on playerpacks. The clip list was small (36 KB). Each clip was relayed
whole through the app (`video.serve_vision` reads the full clip before the first byte, 19 MB on
average and up to 45), two of twelve Fairplay reads took 8 to 11 seconds, and the app ran on
0.25 vCPU and 0.5 GB with 448 MB of caches allowed. His calls (atq): a bigger app now and 720p
copies next, a store in Australia, and a top-up as the last step of every build.

- **App**: 0.5 vCPU, 1 GB, `PACKS_CACHE_MB=192`, `VISION_CACHE_MB=320`, `PACKVISION_REGION=au`
  (cricket-core `deploy_container_app.py`).
- **Copies**: 5,901 New Zealand clips to 720p in `stcaanalyticsau`, 77.8 GB in and 37.2 GB out,
  none failed, about three hours on the temporary machine (roughly AUD 7.50), which is deleted.
  A copy starts in about 0.3 s. The app's `/diag` line reads "viewing copies: N clips, token set,
  rewrite on" when it is using them.
- **`viewcopies_topup.py --region au <built folders>`** is the last step of a build script: it
  lists the clips a build links that have no copy and converts up to 150 on the box (about 20 s a
  clip). More than that wants the temporary machine. Today's rebuild added one clip.
- **One token per store**: `PACKVISION_SAS_AU` on the laptop, which `viewcopies.token()` and the
  deploy prefer over the plain `PACKVISION_SAS` when the region is `au`. The plain one on the laptop
  is the South African store's.
- ⚠ The store's read policy runs to **08-12-2027** (extended on 10-12-2026, Tom atq, from 90 days).
  Extend it again with `viewcopies.ensure_policy(days)` before then or every copy link stops. The
  links reference the policy and carry no expiry of their own, so extending it changes no page.
- ⚠ The temporary machine runs Ubuntu's unattended upgrades, which restarted the worker once
  mid-run. It resumed with nothing lost, but a watcher that reads "service not active" as
  "finished" is wrong for a few seconds.
- ⚠ **Delete the temporary machine from the build machine, never from a laptop watcher.** On 11-12
  the run finished in 1.5 hours and the machine sat idle for about 15 more (roughly AUD 40), because
  the watcher polling `status` from the laptop stopped overnight. Start it with the deletion queued
  on the box: `nohup bash -c 'until provision_viewcopies.py status | grep -q "finished True"; do sleep
  300; done; provision_viewcopies.py delete-vm'` (with the env and `PACKVISION_REGION` set), and check
  `status` says "encoder: not present" before calling the run done.
- **Every playlist from here gets copies, and ask Tom where the viewers will be each time**
  (cricket-core `docs/HOSTING.md` § Viewing copies).

### Opposition cards round 3 live, and copies for every clip they link (09-12-2026)

The round 3 cards (pitch map, beehive and wheel drawn in the page from `balls/<file>.json` by
`hub_cards.js`, served as `/packs/cards.js`) went live for coaches on 09-12, 298 pages, every gate
clean. `~/tmp/box_nz_v3up.sh` on the box is the build, gates, upload and copies check in one run.

- **The cards link about three times the clips the reels do** (16,605 against 5,902), so a second
  conversion made 12,269 more copies on the temporary machine (129.5 GB in, 67 GB out, about four
  hours, the machine deleted after). The app reports 18,171 copies.
- **Seven Fairplay clips have no video stream** and can have no copy (matches 4353027, 5181434,
  5181439, 5460263). They stay linked and play nothing. `viewcopies_topup.py` lists them each run.
- **A stroke width in CSS is pixels only on a non-scaling stroke.** The hover rule's 2.5 blacked
  out the wheel, whose lines are sized in the wheel's own units. Wheel lines have their own rule.
- **The player's close button** took the pack page's button padding. `_player_template.py` sets
  its own (cricket-core `9bc8568`), so a page built from here on has the cross centred.
- **Round 4 is drafted, not live**: one Display switch (Balls or Heat map), everything else a
  filter, a picked cell filtering the other pictures, ramps in the first row of figures, reels two
  across. And Cricket-21 coordinates and vision for untracked first-class balls, to be built and
  tested before the India Test series, not for New Zealand. Tom's calls are in
  `docs/PLAYER_PACK_REDESIGN.md` § round 4.
- **Length bands differ across surfaces** (audit 09-12, nothing changed): only the card pitch map
  uses Short 10 to 12 m and Bouncer 12 m and further. "Short ball" figures count from 10 m, the plan
  lines use Back of a length 9 to 12 and Short 12 to 15, the bowler "Short balls %" counts from 8 m
  over all balls, and the web report pitch maps use Hard 8 to 10 and Bouncer 10 and further. To be
  put on one set in the Scouting redesign.
- **One picture script, four surfaces (10-12-2026)**: the pack cards, Bowling plans, Their bowlers
  and Set Field Plans all run `hub_cards.js`. The planner loads it from `/packs/cards.js` with
  `/packs/cards.css`, which `build_hub_packs` cuts from `hub_pack.css`'s round 3 section, so a
  change to either reaches the planner only with a hub pack upload. Scouting carries its own copy
  (`/coach/cards.js`, from `build_coach_site`). `docs/SCOUTING_PICTURES_PLAN.md` has the rest.

### The A-team first-class series was renamed in the warehouse (08-12-2026)

`International 1st Class M` became `International First-Class M`, so the 07-12 rebuild read no
A-team first-class cricket. `cricket_core.config.A_TEAM_FC` holds both names. New Zealand was
rebuilt on 08-12 (`~/tmp/box_nz_rebuild2.sh`, snapshot `~/tmp/before_0812`): 25 plan rows moved, 6
in substance (Foxcroft against all spin 1,134 to 1,551 balls, left-arm orthodox 639 to 795, leg
spin 189 to 290, O'Rourke against pace, Duffy against spin). Gates clean, fieldplans 0 lost.
A series name that stops matching returns no rows and no error, so a ball count that falls
between two builds is the tell.

### The coach view's series page: a tab row, two plan packs, the bowlers grid (04-10-2026)

Built by `build_coach_site.py --slug <slug>` into `coach_build/coach/<slug>/`, after Tom's read of
`docs/COACH_VIEW_PLAN.md`:

- **One row of tabs on every page of a series** (`site_render.series_tabs`): Their bowlers · Pace ·
  Spin · Field plans · Match-ups · Unorthodox shots — only the pages the build produced. The field
  planner shows the same row above its bowler-type tabs when its export carries `coach_slug`
  (presentationbuilder's deck config). The hub bar carries the crumb trail only; players reach the
  planner from a Field plans card the app adds to the packs index as it serves it.
- **Plans are two packs, `plans/pace.html` and `plans/spin.html`** (`_pack_page`), written from the
  group overviews (`data/overview_<group>_<opp>.json`): a technique switch (the macro group, then
  every sub-type whose overview exists), a card per batter with headshot, plan, figures, the
  coaches' notes and the field. The page's script is `coach_pack.js` (copied to `coach/pack.js`),
  and the fields are drawn by the planner's own `/static/fields.js`, so an engine field and a
  coach's field share one drawing — which is why `build_overview._field_images` now writes each
  suggested field's `fielders` as angle and radius beside the PNG. The planner's notes and saved
  fields are fetched when the page opens (`/fields/<planner_series>/api/fields?pack=<group>`), from
  the series' `planner_series` in `series.json`; without it the cards show the engine's field only.
- **Fixes after use (04-10-2026)**: the packs show the techniques only — Pace is Right-arm / Left-arm,
  Spin is Off spin / Left-arm orthodox (no All); a field panel reads the same for a coaches' field
  and an auto-generated one (label and tags on top, the options as chips underneath, then the
  spare); of set / move / spare only the spare is shown — `build_overview._field_images` names one
  per auto field (`spare`, `spare_name`; none for the bouncer plan, a set field) and coaches set one
  in the planner; the Spin pack has no short-ball figure; the planner tab is Set Field Plans.
- **Their batters came off the series page**; every batter is a card in the packs with the report
  link. The batting reports are still baked under `reports/` for those links. **Their bowlers** is
  a grid of tiles (`site_render.bowler_tile`), the tile opening the coach cut of the report.
- **Scripts load by content hash** (`fields.js?v=…`, `pack.js?v=…`; `_file_version`). On 04-10-2026
  browsers kept the previous day's `fields.js` under a one-day cache and ran it against the new
  planner page, which drew no field and no Edit button until a Ctrl+F5. The app's `/static/` now
  revalidates too (cricket-core `webserver._static`), but a page that adds a script should version it.
- A coach page can be worked on locally with sign-in off: `FIELDPLANNER_DEV_USER=coach` stands in
  at the coach gate too, and `PACKS_DIR` points the app at a bundle (give it the long path — the
  gate resolves paths, and an 8.3 short path used to 404 every file).

### Batting plans and Bowling plans (built 04-10-2026)

Tom's shape (`docs/COACH_VIEW_PLAN.md` § Batting plans and bowling plans) supersedes the single tab
row above:

- **A series opens on Bowling plans → Pace** (Tom, 04-10-2026, after an overview page with the two
  sides as links proved a click with nothing on it): `coach/<slug>/index.html` is a redirect
  (`_landing`) to the first page of the first side, kept because the Scouting list and older links
  name it, and the crumb's series link goes straight there. Every page carries **two rows of tabs**
  (`site_render.series_nav`, from `_nav`): **Bowling plans** first (Pace · Spin · Set Field Plans ·
  Unorthodox shots), then **Batting plans** (Their bowlers · Set Field Plans · Match-ups), only the
  pages built. `coach/<slug>/nav.json` carries the same rows for the field planner, which renders its
  own page and reads them from the bundle.
- **A card reads name, figures, coaches' notes, then Scouting notes** (Tom, 04-10-2026: the coaches'
  notes matter most) — on the Pace and Spin packs the scouting notes are the generated plan line, on
  Their bowlers the labelled facts (`how_to_play.facts`: Wicket ball, Short ball, Runs, Most
  expensive…). Since 06-10-2026 generated text states facts and never tells a player what to do; a
  `bowler_plans` file built before then still carries Respect / Attack / Watch, which
  `coach_bowlers.js` shows until the file is rebuilt.
- **`check_site` and the coach view**: its links run from the site root (`/coach/...`), so the check
  resolves those against the bundle and skips the app's own routes (`/static/`, `/fields/`, `/vision/`);
  it also checks the report, vision and headshot links in a card's data (`window.PK`, `window.BK`), and
  `--deep` does not HEAD clip links under `coach/`, which the app rewrites as it serves them.
- **Their bowlers** (`batting/index.html`, script `coach_bowlers.js` → `/coach/bowlers.js`): a
  vs right-handers / vs left-handers switch, then a card per bowler — the facts from the bowling
  report's `how_to_play`, the coaches' notes, the figures to that hand
  (km/h average/p99 for every bowler, spin included since 06-11-2026, and short % for pace), their
  reels to that hand and the report, and the field
  they are likely to set **by category**: pace **New ball** (when they take it 10% of the time or
  more), **Old ball**, **Bouncer plan**; spin **New batter**, **Set batter**. Each category shows the
  coaches' version where one is saved in the planner, the auto-generated one otherwise. The reels are
  a vision page per bowler (`vision/<bid>.html`, keys `stockR`, `wktL`, `nbR`…) built from
  `opponent_about`'s per-hand clip lists. Without `data/bowler_plans_<opp>.json` the page falls back
  to the report grid.
- **The data is `build_bowler_plans.py`** — two profiles per bowler, so **run it on the build
  machine**: `venv/bin/python build_bowler_plans.py --slug <slug> --planner-out ~/fp_bowlers`, copy
  `data/bowler_plans_<opp>.json` back (it is committed) and upload `~/fp_bowlers` (the planner's
  bowler side) with `playerpacks/upload_packs.py --bundle <copy> --prefix aus --apply`. The estimated
  fields are Test-only, as `field_engine` is. `--only <id>` rebuilds one bowler into the existing file,
  and with `--planner-out` merges their row into the planner's `bowlers.json` (until 13-11-2026 it
  wrote that file with the named bowlers alone, which would have taken every other bowler and their
  saved fields off Set Field Plans). `build_planner_batters.py --only <id>` merges the same way. The planner export
  draws two wheels per hand, as the batters' cards carry (11-10-2026): runs off them by area, drawn
  and cropped as the decks draw theirs, and the `cricviz` spider; both 560 px WebP.
- **A white-ball series gets a planner too, from our own data (Tom, 29-10-2026)** — the batter side
  was only ever exported from presentationbuilder's decks, and England has none, so neither plan page
  had anywhere to set a field. `build_planner_batters.py --slug <slug> --out ~/fp_eng` writes the
  batter side (a pack per type the coach view shows; each batter's headshot, sample, area wheel and
  spider), and `build_bowler_plans.py --planner-out` the bowler side. Both need `planner_series` and
  `opposition` on the series.json entry (`target_country` is the HOST, so it read "Australia batters"),
  then a coach-view rebuild for the Set Field Plans tab and links. Run on the box, ~90 min for both
  England series. No estimate from the record is made for white-ball.
- **Every auto-generated field is a starting point a coach can edit or delete** (Tom, 30-10-2026).
  A white-ball card's fields are `whiteball_fields.phase_fields`: each phase's GPS-corrected field and
  its most-set alternative, up to six. Both planner sides seed all of them, the first as Option 1 and
  the rest in slots `c2`… (`auto_fields` in the batter manifest, `fields` in `bowlers.json`), and every
  card that shows them (Bowling plans, Their bowlers, hub packs, web reports) reads them slot by slot:
  a field saved in a slot replaces that one, a slot a coach deleted stays gone, the coaches' other
  fields follow. Until 30-10 the batter side seeded the middle-overs field alone, so the other phases
  showed on the cards with no way to edit them, and saving that one field hid them all. The slots are
  positional, so **the cards and the planner must be built from the same GPS files** — rebuild both
  if `field_corrections.csv` or `field_menu.json` changes. `build_planner_batters.py --reseed`
  rewrites a manifest's starting fields in seconds without redrawing its wheels. Test cards carry no
  slots and read as before.
- **An ODI card starts from three fields, Powerplay, Middle overs and Death** (Tom, 10-11-2026).
  `whiteball_fields.ALTERNATIVES` drops the most-set alternatives for ODIs (T20 keeps them), and
  **the remaining fields keep the slot numbers they had**, counted over the full list. Coaches had
  saved fields in the old most-set slots (James Franklin on Root and Duckett, c2/c4/c6), so every
  reader (`fields.js` fieldsFor, `hub_pack.js`, `coach_pack.js`, `coach_bowlers.js`, `report_web.js`)
  now shows a saved field whose slot is no longer seeded, in its slot's place. Never renumber slots.
- **England ODI's pace bowlers start from Gus Atkinson's card** (Tom, 10-11-2026: "I have set Gus
  Atkinson as the default for batting plans to use"). `data/default_fields_england_odi.json` holds a
  copy of the three fields per hand he left on that card (Powerplay the estimate he kept, Middle overs
  and Death the ones he saved), and `whiteball_fields.with_defaults` puts them in each pace bowler's
  Powerplay, Middle overs and Death slots. Spinners keep the estimate per phase. It is a copy, so a
  later edit to his card moves nothing until the file is rewritten. `build_bowler_plans.py --reseed
  --planner-out ~/fp_eng` rewrites the cards' file and the planner's `bowlers.json` in seconds.
- **The fields are `field_engine.bowler_field`** — an estimate, said so on every card: the
  GPS-corrected stock for the type, our batter's hand and the phase (new ball = the first 30 overs,
  the bowling report's own split); the orthodox variant that fits where the runs off them go (pace,
  old ball); a situational catcher where their catches to that hand were taken, on **three catches
  and a tenth of the located ones** (a bowler's catches come from every batter they have bowled to, so
  the batter rule's two is noise there — it posted Jansen a leg gully on 2 of 31); the spare.
  R1–R8 read one batter's strokes and are not run.

### The hub's player packs — `build_hub_packs.py` (06-10-2026; round 2 11-10-2026, the tile's target)

The players' version for the Coaches Hub, redesigned from the Pages packs (`docs/PLAYER_PACK_REDESIGN.md`
holds the audit, Tom's decisions and the build status). The Pages packs are untouched: this writes its
own tree, `hub_pack_site/packs/<slug>/`, which the playerpacks app serves at `/packs/<slug>/`.

```powershell
.\venv\Scripts\python.exe build_pack_extras.py --slug <slug> [--before <first Test>]   # ~17 min, warehouse
.\venv\Scripts\python.exe build_hub_packs.py --slug <slug>                             # seconds, offline
.\venv\Scripts\python.exe check_site.py hub_pack_site --with player_pack_site
.\venv\Scripts\python.exe audit_pack_hands.py --site hub_pack_site --with player_pack_site --opp <opp> --slug <slug> --fmt Test
```

- **A card is two halves** (Tom, 11-10-2026): the plan — the coaches' notes, the field, the vision —
  first on a phone and on the left on a laptop; the numbers — four to six figures, the facts, the
  pictures — after. The header carries the sample ("Tests · 193 wickets to right-handers"). A field
  the coaches set is marked (gold dot, "Set by the
  coaches · tags · date"); an estimate says "Estimated from the data". Since 10-11-2026 each card
  sits on its own page behind its summary row (below). The likely XI first (new-ball bowlers first
  on a batting pack, batting order on a bowling pack), then "Also in the squad", the same rows.
  Fielder labels are drawn a size up (`labelSize` in the planner's
  `fields.js`): the planner's 7 px at 340 px wide was unreadable.
- **Changes after the England ODI packs went live (Tom, 10-11-2026)**: nothing on a pack leads to
  editing, for a coach either (no pencil, no "Add notes in the planner", no in-place top note), and a
  note box with nothing in it is not shown. The squad players read the same as the XI. A
  small sample still shows its figures, wheel and pictures under its "Only N balls" line. The landing
  page is the old packs' list of names, each with its Batting and Bowling links. The hit-stumps
  figure is the bowler's own rate under "Hit stumps %", with no type average, and the facts carry
  no "The numbers" title (Tom, later on 10-11).
- **A short ODI record is read with domestic one-day cricket** (`domestic_topup.py`, Tom 10-11-2026):
  under 300 ODI balls in the role, the packs' figures and reels add the counties' One-Day Cup, said
  first on the card. Scouting stays on ODIs, except for a player with **no ODI balls at all** in the
  role, who reads their domestic one-day cricket there too (`scouting_level`, Tom 13-11-2026, for James
  Coles and Eddie Jack): the Their bowlers and Bowling plans cards, the planner's sample lines and the
  web reports, each labelled "No ODI record. These figures are N balls of domestic one-day cricket".
  The A4 reports have no domestic level, so those two have no ODI A4 report behind their web pages.
- **Coles and Jack read their Cricket-21 one-day cricket as well** (Tom, atq 15-11-2026: vision and
  figures, senior one-day only, "domestic and England Lions one-day cricket"). Neither had any vision
  on the packs, since Fairplay holds no county footage. A `c21_player_map.json` entry with
  `"with_domestic": true` makes `c21_source.source_for` turn a warehouse read at level
  "with-domestic" **for an ODI** into source "both", in both loaders, `batter_clips` and `_test_balls`.
  So every builder takes their county One-Day Cup and England Lions one-dayers with no flag, one copy
  of a match for the numbers and both for the clips. ODI only, so a borrowed phase reel never reaches
  Coles' SA20 or Jack's Lions four-day games. The record counts the C21 balls (`domestic_topup
  --only`), names the A side (`words`, `short_words`: "Domestic and Lions one-day" on a sample line
  and a reel footnote), and stars C21 reels. Built 15-11: Coles 893 bowling balls and 525 batting (was
  760 and none on film), Jack 1,158 (was 975), 228 and 142 clips. The 40 matches were imported one at
  a time into the mirror, which was then copied to the box. Under-19 one-dayers and all T20 left out.
- **…and in the T20I packs their T20 cricket, with Thomas Rew's** (Tom, atq 16-11-2026: vision and
  figures). None of the three had T20I vision. `source_for` also turns a warehouse read in the pooled
  **"T20"** scope into "both" for a with_domestic player. That is the scope the T20I pack figures,
  Scouting cards, planner and web reports read, and it already held their county T20 without
  footage, so a match is counted once. The about file and plan rows read T20Is, so they take it with
  `--only-batters`/`--only-bowlers` and `--source both`. "T20I" reads (an ODI pack's borrowed phase
  reels) never reach county T20. `build_opponent_about.mark_c21_reels` stars every reel that holds
  Cricket-21 domestic or Lions footage, bowlers' reels included (`clip_format_*` = "C21"; a batter's
  through its `C21:` scope), and names the footage (`c21_words`: "Domestic and Lions T20"). The hub and
  Pages footnotes read that, and a Test pack's C21 reel still says "First-class". `c21_only_note` now
  labels a profiled record only, because a thin record's facts come from the warehouse's
  all-formats fallback. The mirror gained 78 matches: the T20 Blast 2023-26, England Lions T20s and
  Coles' SA20. Hong Kong Sixes, T10 and The Hundred were left out. Rew is white-ball 56959, not his
  brother James (24471). Coles 879 batting and 995 bowling balls, Jack 167 bowling, Rew 229 batting.
  `load_batter_innings` now skips its query for a batter with no balls in the scope: for Rew (county
  T20s, no T20Is) it read every T20I innings and timed out at 120 s on every try.
- **Mitch Owen's T20I bowling is simulated on a borrowed shape** (Tom, atq 16-11-2026). matchupmodel's
  T20 profiles read T20Is alone and want 200 tracked balls, and Owen has 30 T20I balls against 666
  tracked in T20 leagues. `build_bowler_delivery.py --fmt T20I --supplement t20 --min-present 20` was
  run aside and his rows alone were added to `bowler_delivery_t20.csv`. Outcomes are never borrowed,
  so he simulates at the right-arm pace average, `shape_source` t20 in the store. Since 18-11-2026
  matchupmodel's `shape_supplements.json` names him, so a plain `--fmt T20I` rebuild keeps him (its
  16 rows matched the hand-added ones), and `export_matchup_store` prints any squad bowler it
  leaves out for having no profile.
- **New-ball swing split on their pace bowlers' cards** (Tom, atq 18-11-2026, to show who swings it
  both ways, as Sonny Baker does). `build_swing_split.py --slug <slug>` on the box writes
  `data/swing_split_<opp>.json`, a sidecar. Of a bowler's new-ball deliveries the coders labelled
  as swinging (lookup 2827, overs 1-20 first-class, 1-10 one-day, 1-6 T20, all formats), the share
  in and away to each hand: "New-ball swing: 72% in, 28% away (147 balls that swung, all formats)".
  No bar for "both ways", the split always shows from 40 swinging balls to that hand. Read by
  `build_hub_packs` (the bowler's summary, our batter's hand) and `build_coach_site._bowlers_page`
  (a fact on Their bowlers). Not the web reports. Over whole innings Baker read 13% away to
  right-handers, which is why it is new ball only and of balls that swung. Only tracked balls carry
  a label, so Crocombe (17) and Jack (0) have no line.
- **The T20I packs carry what the ODI packs carry** (Tom, atq 17-11-2026, his six calls in
  `docs/PLAYER_PACK_REDESIGN.md`). A T20I series' builders run as "T20" (figures from the pooled T20
  scope) while its about file is built at T20I. Five things came across.
  - **Expected overs** (`build_over_split.py`, `RULES`): 4 in a full 20, frontline at 3.2, from the last
    20 T20Is, or the last 20 T20s for a bowler with fewer than 5 T20Is (`MIN_T20I`).
  - **Shot types**: `build_shot_types.py --slug` runs unchanged on the pooled scope.
  - **Variations**: `variations_source.READS_FROM` lets a series read another's file. England T20I
    reads the ODI one, which is never written.
  - **Thin records**: `build_opponent_about.thin_t20i`. Under 300 T20I balls in the role, the entry
    is built from the pooled "T20" scope, says so first ("Short T20I record (74 balls). These figures
    add 2,145 balls of T20 league cricket."), and its reels are starred "T20 league footage". The
    hub treats `T20I:` as a T20I card's own reel scope. Before that every T20I reel was starred.
  - **Starting fields** (`whiteball_fields`): three a card, each phase from Australia's **most-set**
    field, in the PHASE's slot (the first is always `option1`, where the planner files a card's first
    field). ODI and T20 from here on. England ODI is pinned as built (`CORRECTED_START`). Every
    builder calls `whiteball_fields.for_series(opp)` and fields asked for without it raise, which is
    how `report_web` was caught missing it.
  - A previous series' fields and notes as a card's default (same format, shown and not copied):
    built 18-11-2026 in the planner (`fieldstore.carried`, read-only, coaches only, the most recent
    per item). Detail and one open point for the next ODI series in `docs/PLAYER_PACK_REDESIGN.md`.
- **A rate is balls per dismissal or per wicket, never per 100 balls** (Tom, 11-11-2026). The danger
  ball reads "(out every 14 balls)" in the summary point (`batting_report._summary_points`) and "out
  every 14 balls" on the card (`build_pack_extras`). The bowler's wicket ball reads "a wicket every 19
  balls (12 in 230)" (`profile._wicket_every`). That bowler line is still chosen on the adjusted rate
  but states the raw figure its counts give, so a small cell reads sharper than the old shrunk rate
  did. The England ODI files and both Scouting files were patched in place on 11-11. Each line was
  re-derived and had to match the stored text, and five ODI Scouting bowlers were rebuilt on the
  day's record because theirs had grown. Still in the old form, and on no page: the England T20I
  pack extras (13 lines whose records have grown) and the T20I about file, whose batter summaries
  still read the Test record. A `--facts-only` run and a pack-extras build put both right before any
  T20I pack is built.
- **A pack is a list again, as the old packs were (Tom, 10-11-2026, after one round the other way).**
  The landing list opens a pack, which lists the opposition (XI, then the squad), each a row that
  opens in place to the old summary: the coaches' notes for that card when any are written (first,
  Tom 11-11-2026), the about file's facts (bowlers: `facts` plus the over/round split for this hand,
  batters: `facts_<pace|spin>` with the overview's exact-type plan), the reels and the head-to-head.
  ⚠ The `oN` classes (`.o2{order:2}`) set the flex order, so a block that carries one is drawn by
  its class, not where it sits in the HTML. Moving the notes slot first in the HTML changed nothing
  on screen until `.opp .sbody > .cn` set `order:0`. Check a reorder on a screenshot, not a grep. A white-ball bowler's second point is the
  overs they can be expected to bowl per phase in a full 50 ("Expected overs: 4 PP · 4 Mid · 2 Death
  (last 20 ODIs)", `build_over_split.py`, run on the box before the packs). Tom's calls (atq
  10-11-2026): whole overs · no minimum sample, the "(last N ODIs)" label says it · ODI packs only,
  T20 left for later · and later that day, no plain average, which short innings pull down (Archer
  read 4-4-1): a frontline bowler, averaging 8+ overs in the innings that ran the full 50 or named
  in the series' `frontline_bowlers`, gets 10, anyone else their own full-innings average, split by
  their phase shares in those innings. The line
  under a name is the type alone. **View coach notes and fields** on the row opens the full card
  on its own page (`<player>-v<id>-batting.html`, `<player>-bowling-<type>-v<id>.html`, names the
  hand audit reads as pack pages), which goes back to the list and links nowhere else, not to the
  scouting report. For a few hours on 10-11 View report opened copies of the web reports under
  `packs/<slug>/reports/`, and `report_web.js` still honours the `HP.readOnly` those copies carried.
- **Built from**: `pack_extras_<opp>.json` (facts, figures, stumps, zones, pictures — the only new
  data), `bowler_plans_<opp>.json` and `overview_<group>_<opp>.json` (the estimated fields), the
  about file (order, types, clip scopes) and the Pages packs' clip sidecars, fetched at
  `/players/<slug>/<p>-clips.json`. So the Pages packs must be built (and uploaded) for the reels to play.
- **From the planner when the page opens**, shared only and **as at the series' last publish** (since
  10-11-2026, `view=players`: a coach's save shows in Scouting at once and on the packs once someone
  presses Publish to players, `coach_publish.js` + playerpacks `docs/PLAYER_ACCESS.md`): the card notes
  and fields (`vs_rhb`/`vs_lhb` for
  their bowlers, the group key for their batters) and the note at the top (`us_bat`/`us_bowl`, keyed by
  our player). Card notes and fields are written in the planner. The top note's only editor was in
  place on the pack, and it went with the other edit links on 10-11-2026, so none can be written
  until the planner offers one (none had been, as of that day).
- **The page carries `<!--hub-bar-->`**, which `hubstyle.dress` fills with the hub's bar and does
  nothing else to — so it must never carry `<div class="crumb">`, `@page` or the vision gallery's
  background, or the old-page restyle would be laid over it. The players' login gets a bar with no
  links, and any link marked `data-hub-nav` is taken out for it (Tom, 10-11-2026: a player's link
  leads only to its own series). Mark any new link that leaves the series the same way.
- **Reels are full-width rows**, one per reel with the clip count on the right (Tom, 06-10-2026:
  buttons sized by their labels did not line up). A declared fallback reel ends in `*` with a one-line
  footnote ("* ODI footage", "* First-class footage"), the Pages packs' convention, which is how
  `audit_pack_hands` tells it from a pooled reel — so the play mark and the count (`data-n`) are CSS
  and the link text stays plain for that test.
- **Upload**: `playerpacks/upload_packs.py --bundle hub_pack_site --prefix aus --apply` (changed files
  only). The app caches pages in memory, so a re-upload shows after its next restart or deploy.
- **White-ball series (England ODI, 16-10-2026)**: built on the box into their own folders —
  `build_player_site.py --squad <slug> --nest --out player_site_eng`, `build_pack_extras.py`,
  `build_hub_packs.py --out ~/hub_eng --clips player_site_eng` — then the hub folder copied into this
  laptop's `hub_pack_site` and `packs/index.html` rewritten from what is there, so no series drops off
  the list. Upload `packs/<slug>/` and `players/<slug>/` (the vision pages and clip lists the hub pack
  loads). **Check with the Pages build under `players/`**: `check_site` resolves `/players/<slug>/…`, and
  pointing `--with` at the raw `--out` folder reports every vision link dead (948 of them, none real).
  A new series goes up **closed to players** (playerpacks `/admin/players`) and never to GitHub Pages.
- **A T20I series reads the pooled major T20 leagues** (Tom, 16-10-2026): the packs (`T20`, as the
  builders always mapped it) and the Scouting Batting plans cards (`build_bowler_plans`) alike — far more
  balls per England player than T20Is alone. Their pages say "T20", not "T20I".
- **Phone screenshots**: headless Edge will not lay out narrower than 540 px, so a `--window-size=390`
  shot is a cropped 540-px page. Pin the body to 390 px in a same-origin copy instead (the app sends
  `X-Frame-Options: DENY`, so an iframe will not do).

### The web reports — `report_web.py` (12-10-2026 Tests, linked from Scouting 13-10; ODI and T20 13-10)

The A4 scouting reports as web pages in the hub's look, one page per player with a scope switch
(bowling: all / right-handers / left-handers; batting: all / each of our attack's types). Detail and
the open points: `docs/PLAYER_PACK_REDESIGN.md` § "The web reports".

```powershell
.\venv\Scripts\python.exe report_web.py <slug>                    # into coach_build/coach/<slug>/web/
.\venv\Scripts\python.exe report_web.py <slug> --only 2730017     # one player, no index
```

- **Any format**: `report_web.py <slug>` reads the series' format; ODI/T20 bowlers come from
  `report_web_wb.py` with the phase as the scope. An archived series is read from `squads.json`.
  White-ball pages carry no batting fingerprint (its reference is Test only) and no attack cards.
- **A batter's type tabs** (`BAT_GROUPS`, Tom 09-11-2026): right-arm pace, left-arm pace, off spin,
  left-arm orthodox and leg spin, each shown from `MIN_TAB_BALLS` = 60 legal balls (build_overview's
  floor, so every Bowling plans card with a plan has a tab). It was four types at 300 balls, which
  gave Root no leg-spin tab on 570 balls and most of the England ODI XI a right-arm pace tab alone. A
  type tab's summary leads with its ball count. The tabs read today's deliveries, so they can count
  more than an overview built earlier (England ODI overviews predate the CricViz tri-series fill).
- **Into `coach_build`, never `player_pack_site`.** The coach view's home is `coach_build`; a `coach/`
  folder inside the Pages bundle blocks the next Pages publish (`publish_packs.py` refuses it).
- **Numbers from the A4 builders, words written fresh**: the A4 reads say "he" and some still advise.
- **The match-up store is chosen by series** (`matchup_store_<opp>.json`); the A4 builders' "first
  store naming the player" picks the ODI store before the Test one.
- **Scouting links them in place of the A4 reports** (Tom, 13-10): `build_coach_site._report_href` links
  `web/<kind>_<pid>.html` wherever one exists, so **build the web pages before the coach view**. A page's
  way back is into Scouting (Their bowlers for a bowler, Bowling plans for a batter).
- **A re-upload reaches nobody until the app restarts**: playerpacks keeps every page it has served in
  memory. `cricket-core/scripts/app_restart.py playerpacks` on the build machine (seconds, no new image).
- **Upload just the new folder** by staging `coach/<slug>/web/` alone in `%TEMP%` and pointing
  `upload_packs.py --bundle` at that, so nothing else in storage is compared or sent.
- **On the build machine** (how the 13-10 squad was built, when this laptop lost the warehouse): it
  holds the data files but no coach build, so copy `coach/<slug>/img`, `reports/*.clips.json` and
  `web/pics` across first, and run with the project's `venv/bin/python` (not `~/venv`). **It prints
  now (15-10-2026)**: its snap Chromium works once `TMPDIR` is under `$HOME` (the snap has a private
  `/tmp`), and `cricket_core.pdf.find_chromium` finds it on the PATH. The England ODI and T20I
  reports, 160-odd renders, and Breetzke's five were all printed there. A squad takes about four
  minutes there, against 30 here.
- **The box's Scouting index lists only what the box has built** ("2 active, 0 archived" on
  15-10-2026). Upload a series' own folder from the box and rewrite `coach/index.html` with
  `--index-only` on this laptop, whose `coach_build` holds every series.
- **Screenshots wait on the planner**: a page fetches notes and fields as it opens, and when the
  planner's store cannot be reached the fetch hangs headless Edge. Check visuals on a scratch copy
  with `HP.series` blanked.
- **Locally**, serve `coach_build` with `PACKS_DIR`, `PACKS_CACHE_MB=0` and `FIELDPLANNER_DEV_USER=coach`.
  Until 12-10 the app's gzip cache was keyed on the path alone, so a rebuilt page reached a browser
  in its old form while curl saw the new one.
- **The deep dive, parity step (Tom, atq 10-12-2026, built 11-12)**: the coaches' report only, never the
  player packs. Calls and order in `docs/SCOUTING_PICTURES_PLAN.md` § The web report as the deep dive.
  - **One ball file a player**, `web/balls/<bat|bowl>_<pid>.json` (`bat_ball_file`, `bowl_ball_file`),
    written from the page's own profiles, so a picture, a table row and its play mark count the same
    balls. Each ball says which tab holds it (`g` a batter's type, `h` a bowler's hand, `na` not in All:
    a first-class ball the whole record's 300-ball rule leaves out) and carries the tables' buckets
    (`lb`, `lr`, `sd`, `spb`, `sf`, `ho`, `bt`, `fm`, `ov`, `bp`). Proven on Latham and Henry: every
    table count matched the file. Latham's is 2.2 MB, 236 KB gzipped.
  - **Pitch visuals on every tab** (`_pv_sec`): the cards' `hub_cards.js` (served as `/coach/cards.js`),
    `data-only` picking the tab's part. A batter's All tab gets a Pace | Spin switch, a bowler's All tab
    one block a hand side by side. The dismissal and wicket pictures, scoring wheels and over and round
    maps are gone (`_bat_wicket_pics`, `_bat_wheel`, `wicket_pics`, `_angle_block` are no longer called).
  - **A play mark before each table row's label** (`table(w=…)`, `report_web.js`): the row's balls with
    vision, newest 40. In the label, not a column: a last column ran off the narrow tables.
  - `--before` cuts every record inside the loaders (`fc_topup.cutting`). New Zealand builds pass
    `--before 2026-12-09` for the whole series. `--out` writes a draft elsewhere.
  - Tabs follow our squad's types (`build_pack_extras._our_groups`), left-arm wrist spin included.
  - `vision_gate` holds each ball file's clips to the ball's own type or hand, a tab's pitch visuals to
    the tab's part of the page's own file (`PICTURES-SCOPE`), and Front on as hand-supplied.
  - A cell's wrapping text is `<span class='wr'>`. It was `wrap`, the hub's page container, whose padding
    made every Ball types row several lines tall on the live pages.
  - **Tom's review, same day (live 05:51 UTC)**: the block carries `wide`, which hub_pack.css draws with
    the same rules as `.pc.v3 .bw` (the cards' one row of three pictures and one row of filters), so the
    report, Scouting and the packs match in layout and size. A bowler's two hands stack. The coaches'
    notes boxes fill the row (`repeat(auto-fit, minmax(340px, 1fr))`). A ball with no vision scoring 1
    to 3 is ringed grey, on every surface (it was ringed white and vanished).
  - **Line, length and pace drawn as the cards draw (Tom, atq)**: the stumps chart and the BPD map went.
    The report's blocks carry `data-measures`, and in Heat map a row "Each cell shows" switches the
    pitch map and beehive cells between Share, BPD, Average and False shots (legal tracked balls, 20 a
    cell, darker the batter's worse cells). The cards carry no switch. Each ball carries `q`, `fs`, `hs`.
  - `vision_gate` matches the block by its last class word (`bw[^']*\bpvb`) and refuses pitch visuals
    it cannot read: a pattern on the exact class would have stopped matching when `wide` was added.
  - **Three more calls, live 08:30 UTC 11-12 (Tom, atq)**: a ball with no vision is drawn in its colour,
    paler, on every surface (`hub_cards.js` `edge`, fill-opacity .5). The report's ball files carry
    clips for false shots as well as runs and wickets (`_ball_file`), so a row or a picked cell plays
    edges and play-and-misses. A bowler's Ball types rows and Threat cards have play marks (`bty`, `lz`,
    `nz` on each ball). The false-shot clips took the links from 17,318 to 22,611 with 5,293 lacking a
    viewing copy, made on the temporary machine the same day.
  - **The Scouting cards link into the report (consolidation, Tom atq 11-12)**: on Bowling plans each
    figure and scouting line, on Their bowlers each figure and fact, opens the report at its section in
    the card's technique or hand tab (`?scope=<tab>#<tab>-<section>`). The maps are `SEC` and the
    `figures` calls in `coach_pack.js`, `FACT_SEC` in `coach_bowlers.js`. **Move a section in the
    report and change the map with it**: since the new sections the set-up fact points at the set-up
    under Threat (`#<hand>-su`). `report_web.js` puts the hash back after the
    scope switch, falls back to the tab's Summary, and holds the section in view while the pitch visuals
    above it draw. A web report only, an A4 report is linked whole. Headless Edge screenshots a scrolled
    report page blank: check with a copy that records where the section landed (scratch harness).
  - **The new sections went live on 13-12-2026** (uploaded 23:47 UTC): the batter's early against set,
    last two years, every dismissal and shot by length · the bowler's Threat cards with pictures and
    release, split over and round, the set-up, pace by spell and ball age, the ball after a boundary,
    and a Sequences line where the bowler's own record passes the test ("back of a length 2.2x as
    often (28%, usually 13%)", `7617361`). `report-new-sections` merged in both repos (`37e0b88`),
    the series rebuilt at the 09-12 cut. Calls, results and gates: `docs/SCOUTING_PICTURES_PLAN.md`
    § The new sections live. `build_opponent_about --facts-only --before <date>` rebuilds a series'
    summaries at its cut (`5cdc310`).
  - **No A4 reports from the next series** (call 7, Tom atq 12-12-2026). The web report is the coaches'
    report. The A4 reports already in storage stay, for the archive. ⚠ `build_coach_site` still exits 1
    for a pinned player with no A4 report (`! no report for`), so it has to stop asking for one before
    the next series is built, or every player trips it.

### A short Test record reads first-class cricket, section by section (fc_topup, Tom 01-12-2026)

Tom compared Glenn Phillips's 92 balls against left-arm pace with CricViz's first-class count of
420, and his web report had no Left-arm pace tab, so nowhere for a coach's notes. Three causes:

| Where the 420 are | Balls | Read before 01-12 |
|---|---|---|
| Tests (Starc 34, Shoriful 13) | 47 | yes |
| Warehouse first-class: NZ domestic from October 2020, County Championship, A-team | 170 | no. Every loader scopes a Test read to "International Tests M" |
| CricViz only: Plunket Shield before October 2020, England v New Zealand A 2019, one 2023 match | about 200 | no. Not in the warehouse |

(45 of the 170 had been read from Cricket-21 since 25-11, untracked there and tracked in the
warehouse. The CricViz screen's "SM Curran, Eng, 79 balls" is the 2019 tour match, not a Test.)
The earlier note that the warehouse held no New Zealand domestic cricket was about the Cricket-21
mirror. The warehouse was never asked. Its multi-day series are worth listing before any pull:
`NZ Domestic 1st Class M` (147 matches), `England County Championship M` (1,168), `Aus Domestic 1st
Class M` (712), `International 1st Class M` (56).

**Tom's calls (atq 01-12-2026):**
- A **section under 300 Test balls adds first-class cricket and says so first.** A section is a
  batter against one bowler type, a bowler to one hand, or the whole record. Each stands alone:
  Latham against right-arm pace stays Tests only, his leg-spin section (224 Test balls) adds 66.
- **Bowlers too**, by the hand they bowl to.
- **The CricViz-only matches are pulled in the same build.**
- The six never-named players came **off**, not under Withdrawn. That heading is for a player who
  was selected and then pulled out.

**How it is built:**
- `cricket_core.config`: level `with-first-class` (Tests plus the four series above). International
  Tour Matches is left out, it mixes two-day and T20 warm-ups with first-class games.
- `fc_topup.py` holds the rule. It is switched on per series by `"first_class_topup": true` in
  series.json, for every player in that entry. **No builder passes a flag**: the two delivery
  loaders widen the read and apply the rule at the finest grain (`prepare`), and
  `build_batter_profile` and `build_profile` apply it to every coarser section (`section`). Code
  that pools the loader's rows itself (all pace, both hands) must call `fc_topup.section`.
- A profile carries `fc` (`fc_topup.counts`: Test balls, first-class balls, years, competitions) and
  every surface that shows its figures starts with `fc_topup.label`: overview rows (`note`, `fc`),
  pack extras, the about file's three fact lists, Their bowlers ("Record" fact), the hub cards and
  sample lines, the web report summaries and header.
- **Reels stay on Test footage.** `fc_topup.no_footage` takes the clip names off every first-class
  row at the loader, so no reel builder can pick one up. Fairplay holds almost none of the Plunket
  Shield (1 of 25 matches sampled, 0 of 25 county matches, 8 of 11 A-team). A reel of first-class
  footage is a new reel kind with its own label, and would go through the four places.
- `cricviz_source.py pull-fc --players <ids>` caches first-class matches (CricViz class 4, not a
  Test) the warehouse does not hold, in `data/cricviz/fc/`, with an index of who played in each and
  the resolved id maps (`_maps.json`). They are read one player at a time at this level only. The
  feed has no ball-by-ball data for most Plunket Shield matches before 2018 (70 of 270 asked had it).
  Copy `data/cricviz/fc/` to the box before a build there.
- ⚠ **One builder at a time on the box for a series that reads first-class cricket.** The box has
  900 MB of memory. Two builders side by side (overviews in one lane, plans and pack figures in the
  other) went to swap on 01-12: load average 10 on two cores, the pace overview used 37 s of CPU in
  47 minutes, the plans step lost its database connection and four pack pictures timed out in
  Chromium. `build_pack_extras` aborts on three failures and leaves the old file, so the whole
  step is lost. Check `free -m` and `vmstat` before reading a slow step as a database problem.
- `fc_topup.one_copy` drops a pulled match within a day of one of the player's warehouse matches,
  for a match the warehouse holds without its CricViz id.
- ⚠ **A record cut (`--before`) must reach the loader, through `fc_topup.cut_before`** (10-12-2026).
  The rule runs in the loader on whatever the warehouse holds, so cutting the rows afterwards is too
  late: Perth's Test balls took Ravindra to 311 Test balls to left-handers, his first-class balls
  were dropped, and a cut after the load left 237 and nothing else. `build_card_balls` sets it for
  the process. `build_batter_profile` (so `build_overview`), `render_batting_report` and
  `build_pack_extras`' entries load inside `fc_topup.cutting(before)` (Tom, atq 10-12-2026: fixed
  before any rebuild). Checked: Ravindra to left-handers 311 Test balls uncut, 237 Test and 1,188
  first-class cut at 09-12. A new builder that cuts loads inside `cutting` too. `report_web` takes
  no cut yet: the report parity build adds one. The cut stays at 09-12 for the whole New Zealand
  series (Tom, atq 10-12).

**Not read with first-class cricket:** the match-up store (matchupmodel's Test profiles), head-to-
head, the shot matrix, attack cards, batter role, and the A4 reports (not re-rendered).
⚠ One hand or type just over the line reads oddly beside its neighbour: Michael Rae has 302 Test
balls to right-handers (Tests only, 5 wickets) and 90 to left-handers (read with 2,230 first-class).

### Every batter has a section against every bowler type (Tom, 01-12-2026)

"Every opposition player will need a section for every bowler type that we have in our squad,
otherwise we can't put in any coach notes." Three surfaces had gaps:
- **Web reports**: a type tab needed 60 balls. Now all five types always. Under 60 (or none) it is a
  short tab: the count, the figures as they stand, the coaches' notes and the field
  (`report_web._batter_thin_scope`). Your field shows a box per type even with no estimate.
- **The planner**, where notes and fields are written: a Test series' batter side is read out of the
  decks, which carried 12 batters a pack. `build_planner_batters.py --slug <slug> --out <dir> --fill
  [--drop <ids>]` adds a card for every pinned batter a pack lacks and rewrites nothing the decks
  exported. **Run it after every deck export**, or the cards it added are gone.
- **Bowling plans cards** already showed every batter on every technique.

### India Tests 2027 in India, Scouting with no Australian squad (19-12-2026)

Slug `india-test-away-2027`, opp key `india_test`, planner series `india_away_test`. Five Tests from
21-01-2027 (Nagpur, Chennai, Guwahati, Ranchi, Ahmedabad). Neither side had named a squad.

- **Their squad is our provisional 24** (`docs/INDIA_TEST_2027_SQUAD.md`, Tom 19-12-2026), pinned in
  `matchupmodel/data/opp_squad_india_test.json` (on the box and the mini). Tiers: XI = Jaiswal,
  Rahul, Padikkal, Gill, Pant, Jurel, Jadeja, Sundar, Akash Deep, Bumrah, Siraj (our reading, Tom put
  Akash Deep in and Kuldeep in the squad tier) · squad = Sudharsan, Reddy, Kuldeep, Prasidh, Kamboj,
  Brar · fringe = Sarfaraz, Kishan, Axar, Suthar, Saransh Jain, Harsh Dubey, Arshdeep.
- **Our attack is five types, no names**: `our_types` on the slug in squads.json (right-arm pace,
  left-arm pace, left-arm orthodox, off spin, leg spin), read by `build_pack_extras._our_groups`
  while `players` is empty. The store has no pairings and head-to-head is empty, so there is no
  Match-ups page. When Australia's squad is named, its ids go in `players` and the roster sets the
  types again.
- **No A4 reports** (call 7): `"a4_reports": false` on the series. `build_coach_site` bakes none and
  counts a player as covered once their web report exists.
- **The planner starts with no decks**: `build_planner_batters.py --fill --start` writes a pack per
  type with the decks' stock field (`planner_stock_fields.json`, from presentationbuilder's
  `export_field_planner.stock_field`) and a card for every batter, with the overview's estimated field
  where there is one. `--start` refuses when a manifest is already there.
- Built on the box with `~/tmp/box_ind_1912a.sh` (store, about, overviews, h2h, shot matrix) and
  `box_ind_1912b.sh` (plans, planner, figures, card balls, shot types, swing, boundary reels, Scouting,
  web reports, gates), staged in `~/tmp/up_ind_scouting`, not uploaded.
- **Cricket-21 first-class for five thin players** (Tom approved, 19-12-2026). The warehouse holds no
  Indian domestic cricket, so the first-class top-up (`fc_topup`) found only A-team matches. A map
  entry with `"first_class": true` (`c21_source.reads_first_class`) makes a Test read at level
  `with-first-class` read source "both": Ranji, Duleep, Irani and the A-team Tests from the mirror.
  Switched on for Dubey, Brar, Kamboj, Saransh Jain and Suthar (Suthar added to the map, and the
  per-database ids split for Dubey, Brar and Jain). Legal balls in the whole record, before and after:

  | | faced | bowled |
  |---|---|---|
  | Harsh Dubey | 178 → 477 | 522 → 1,426 |
  | Gurnoor Brar | 70 → 121 | 707 → 1,244 |
  | Anshul Kamboj | 297 → 509 | 576 (Tests), to right-handers 255 Test + first-class 571 → 1,065 |
  | Saransh Jain | 157 → 712 | 346 (Tests), by hand first-class 450 → 1,316 |
  | Manav Suthar | 465 → 657 | 842 (Tests, unchanged) |

  The cards name the competitions (`fc_topup._comp_word` learned Ranji Trophy, Duleep Trophy and
  Irani Cup). First-class rows carry no footage, as for every topped-up player.
- ⚠ **`merge_with_warehouse` matched dates exactly, and a first-class match can be a day apart in the
  two sources.** India A in New Zealand (Oct 2026) is 30-10 in Cricket-21 and 31-10 in the warehouse,
  and counted twice: Suthar 46 balls faced, Kamboj 49 faced and 203 bowled. A Cricket-21 first-class date now takes a warehouse
  match one day either side. One-day cricket keeps the exact date. No published build read
  first-class from both sources before this, so nothing earlier carries the double count.
- The mirror on the mini held these players' matches from the September India A pull. Ranji 2024,
  2024/25 and the 2026/27 season are not in it. A pull needs the Cricket-21 session, which was open
  elsewhere on 19-12, and a forced login logs that session out.
- Rebuilt on the mini with `~/tmp/mini_ind_c21.sh` and `mini_ind_c21b.sh` (every step `--only` the
  five, merged, 50 minutes of steps), the 19-12 outputs kept in `~/tmp/mini_1912_snapshot`. Gates
  clean: roster, coach links, vision (354 files), fields 0 lost. Staged in `~/tmp/up_ind_scouting_mini`
  (694 files, 79 MB), not uploaded. Plans of 24 batters: all pace 20, all spin 20, right-arm pace 20,
  off spin 16, left-arm orthodox 16, left-arm pace 5, leg spin 1. Dubey's batting card now has facts.
- **Mini against box, 19-12 build**: every data file identical but two (the about file's tied
  scoring shot and the empty head-to-head, both fixed in `4e15bf4` after the box's code). The card-ball
  files and pages differ only in clip links: signed on the mini (Tom's sign-in can sign), bare on the
  box (the managed identity can only read). The playerpacks app rewrites both to `/vision/` when it
  serves them, so nothing expires. Pages identical once links and `?v=` stamps are set aside.
- ⚠ **The figures step lost three players to the gateway on 19-12** (400 "Bad request syntax"): the
  warehouse mirror's sync was being refused at the same time and its refusals crossed into this
  build's requests. Fixed in cricket-core `bad61a6` (live once dwgate is redeployed). A step that
  aborts with `IncompleteRead` or `HTTP 400` from the gateway is worth one retry before any digging.

### New Zealand home Tests, the named 16 and the 13-player packs (01-12-2026)

Built on the box and uploaded the same day, closed to players. Scripts `box_nz_0112a.sh`, `0112b`
and `0112c` in `~/tmp` there, steps `~/build_logs/nz_0112a.steps`, 05:08 to 12:18 UTC.

- **Their squad is New Zealand's named 16.** Santner, Ajaz Patel, Bracewell, Foulkes, Tickner and
  Sears came off (`fieldbackup.py who` found nothing saved for them). Their 210 hub pages are in
  `~/hub_stale_0112` and 42 Scouting pages in `~/tmp/web_stale_0112`, moved and not deleted. Dean
  Foxcroft (4353579) is new: no Test record, so every figure of his is first-class and says so.
- **Plans, of 16 batters per type** (in brackets, what the same players had before the first-class
  rule): right-arm pace 16 (12), left-arm pace 13 (8), off spin 14 (10), left-arm orthodox 15 (10),
  leg spin 9 (3), all pace 16, all spin 16. Phillips against left-arm pace reads 393 balls, 47 Test
  and 346 first-class, and has a plan from them, so his ODI plan is no longer shown.
- **The CricViz pull**: 70 of the 270 first-class matches asked for had ball data. The sixteen
  faced 17,419 and bowled 15,657 balls in them.
- **Planner**: all five packs hold all 16 batters (20 cards added by `--fill`), 11 bowlers.
- **Our packs are 13 players** (`hidden`, above): 309 hub pack pages, and the seven hidden players'
  173 old pages are in `~/hub_stale_0112_hidden`.
- **Gates**: hand audit 1,488 reels on 300 pages, vision gate 1,383 reels and 10,297 clips on 134
  coach pages and 618 reels on 22 Pages pack pages, 0 findings. Fieldplans 0 lost, 0 changed.
  688 of 1,639 files uploaded.
- ⚠ **`build_coach_site` exits 1 when a pinned player has no A4 report**, having written every
  page. Foxcroft has none (no Test record, as Coles and Jack in the England ODI series), and a
  script that stops on that exit stops a clean build. Check that the `! no report for` lines name
  only the players expected, as `box_nz_0112c.sh` does.
- **Open**: Foxcroft has no bowling match-ups (no Test delivery profile). Jacob Duffy's batting
  role reads "Top order" in the about file, as it did before this build, which puts a number ten
  fourth in the batting order on our bowling packs.
- **The individual-opposition decks were retired on 02-12-2026** (Tom, in presentationbuilder: "we
  no longer need the individual opposition packs"). The five decks were moved, not deleted, to
  `presentationbuilder/output/new_zealand_home/archive/individual_opposition_retired_02-12-2026/`
  and their config carries `frozen`, so `build_individual_packs.py` refuses to build them. Nothing
  in this project reads a deck by path. The planner's batter side stays as uploaded on 01-12 (the
  decks' last export plus the `--fill` cards), and with no further export the fill does not need
  rerunning. The deck covers and the decks' v1.2, listed as still to do in the first-build section
  below, are closed by this.
- **Foxcroft's headshot is from Tom (03-12-2026)**, saved by hand: cricket.com.au has a page for
  him (CA:3708) with no photo, only a placeholder. It is `cricket-core/headshots/4353579.png`,
  where a hand-supplied photo goes (as Coles's and Jack's), copied to the box by hand. His planner
  cards were given it in place (`box_nz_0312.sh`: the headshot set on his five batter cards and
  his bowler card, nothing else in either file touched), and the packs, the coach view and his
  web report were rebuilt. A headshot found after a `--fill` is not picked up by a later fill,
  which leaves an existing card as it is.

### New Zealand home Tests, first build (24-11-2026)

Slug `new-zealand-home-2026-27`, opp key `new_zealand_test`, planner series
`new_zealand_home_test`. Both squads are provisional (ours the selection planner's wider 21, theirs
the India XI plus the old squad). Built on the box in two stages and uploaded closed to players.
The scripts are `box_nz_2411a.sh` (data) and `box_nz_2411b.sh` (pages) in `~/tmp` there. What the
build turned up, each fixed in code:

- **The box had no Test profile CSVs**, so the store export failed. Stage A builds them, and copies
  the Test effect files in from `matchupmodel/data/_test_effects/` for the export only.
- **The hand audit refused 48 declared borrows.** A batter's scoring and dismissal reels may borrow
  ODI middle overs in a Test pack (`batter_clips_best` steps where a stock reel may), and an
  other-hand bowler reel can be a borrow too. The audit allowed neither. It now reads
  `clip_scope_<type>` for a starred `sco`/`dsm` reel and the pack hand's `clip_format_*` for an `X`
  reel, and `build_hub_packs` stars an other-hand reel that is also a borrow.
- **A bowler coded under two types took the type read last** in matchupmodel (`7547792`). Michael
  Bracewell, 1,606 off-spin balls and 286 coded left-arm orthodox, was labelled and simulated as
  left-arm orthodox. The label and the simulated type are now the type bowled most.
- **The swing split is pace bowlers only.** A spinner's arm ball is coded as swing (Ajaz Patel read
  "100% in").
- **`build_overview` can hang on a database read** with no CPU and no log line (leg spin, 25
  minutes). Kill it and rerun. A stage that waits on another needs a longer wait than two hours.
- **A Test series' planner batter side comes from the decks**: presentationbuilder's
  `export_field_planner.py` writes under the config's `planner_series`, and the folder is merged
  into the box's `~/fp_nz` before staging.
- `check_site coach_build` reports the web reports' `${editHref(...)}` template as a dead link on
  every page. It is script text, not a link.

Open: Connolly, Rocchiccioli and Fisher have no Test delivery profile and so no
match-ups. One refresh is due before 09-12 with head-to-head frozen. Devon Conway's headshot was
added 25-11 (CA:3692, one-day kit, cricket-core `0b212d0`).

**Tom's calls, atq 30-11-2026. Built and uploaded the same day** (box runs `box_nz_3011b.sh` and
`box_nz_3011c.sh`, steps `~/build_logs/nz_3011b.steps` and `nz_3011c.steps`, every gate clean, fieldplans
0 lost and 0 changed). What each one turned out to be:
- **The 30-ball floor is two thresholds, not one.** `batting_report._worst` wanted 40 balls, but
  `batter_profile.dimension_split` had already dropped every length and line group under 40, so
  lowering `_worst` alone changed nothing. `build_overview --bucket-floor 30` now lowers both
  (`batting_report.BUCKET_FLOOR` and `batter_profile.LENLINE_MIN`) for a row that has no plan at 40,
  reads the plan while they are lowered, and restores 40. A row that already has a plan is untouched
  (19 of 21 rows byte-equal). Ravindra (38-ball line group) and Santner (32) gained plans, each with a
  "Thin sample" line in its note. Phillips did not: 92 balls, of which 49 have a measured length
  (Full 14, Good length 19, Back of a length 12, Short 4) and 45 are Otago Plunket Shield balls
  (24-02-2023 v Wellington, 05-03-2023 v Canterbury) that Cricket-21 did not track (length at its
  −1810 mm untracked placeholder). Left-arm pace plans are 8 of 21. The earlier note that the added
  balls "spread thin across buckets" was half the cause, the 40-ball group minimum was the other half.
- **Phillips's plan is from his ODI record** (Tom, atq 30-11-2026, "can we get some ODI data to use").
  `build_overview --odi-plan-for 4090006` gives a named batter with no Test plan one from ODIs
  (158 balls, 6 dismissals), the plan text leading "ODI record, not Test (…)" so no page can show it
  as a Test plan, and the note saying 49 of 92 balls have a measured length. Never for a batter who
  has a plan. CricViz was checked first and does hold both Otago matches with all 45 balls, but it
  carries a coder's length label ("length ball", "full") and no measured length or line. Against
  1,718 measured balls on three ODIs both sources hold, the labels run in order (median 4.0 m full,
  6.1 length ball, 8.1 back of a length) with wide overlap. Using them would give groups of about 30
  balls with one dismissal each, so it was not built. Box run `box_nz_3011d.sh`, gates clean, 3 files
  uploaded (Starc's pack, the players page, the coach Pace plans).
- **Borrowed shapes** are named in `matchupmodel/shape_supplements.json` under `Test:international`,
  now with an optional `type` so a bowler with no balls in the scope can still be asked
  (Rocchiccioli has none): Connolly left orthodox from his own 108 Tests, Rocchiccioli off spin from
  1,427 tracked first-class balls, Fisher right pace from 239 ODI balls (his 71 Tests are untracked).
  Their 50 rows were merged onto the existing bowler profile and the other 8,215 rows left as they
  were, so no other bowler's shape moved. Outcomes are not borrowed.
- **Bartlett** left the packs, planner and hub (20 players on the squad index). His 39 old hub pages
  were moved to `~/hub_stale_3011`, not deleted. Uploaded pages stay in storage, unlinked.
- **Leg spin**: `leg_spin_individual_opposition_v1.0.pptx` (12 batters), planner pack added to the
  manifest and uploaded (25 files). The other four packs in the manifest were identical to the box's.
  `build_individual_packs.py --packs leg_spin` builds it, a bare run still builds the four.
- **Still to do**: the deck covers (fixtures needed from Tom) and the decks' v1.2.

Original calls:
- **Xavier Bartlett is out injured** and came off our roster the same day (`not_picked` in
  `squads.json`, 20 left). `fieldbackup.py who 2840029` found nothing saved against him. His pages
  leave the packs, planner and decks at the next rebuild.
- **Thin left-arm pace plans:** the bucket floor drops from 40 to 30 balls for this series' left-arm
  pace overview rows only, through a per-build setting so no other series or plan type moves. A plan
  resting on fewer than 40 per bucket says so on its card. Check Ravindra, Santner and Phillips
  before anything goes up.
- **Mitchell Hay is not added.** Our side stays the selection planner's wider squad.
- **Connolly, Rocchiccioli and Fisher get a borrowed shape** for match-ups, as Mitch Owen did: where
  the ball pitches comes from the nearest cricket held, outcomes are never borrowed, the card says so.
- **Deck covers carry every Test's dates and venue.** The fixtures need confirming first.
- **A leg-spin deck and a leg-spin planner pack are built**, beside what exists, nothing regenerated.

**First-class cricket from Cricket-21 for the left-arm pace plans (Tom, 25-11-2026).** Left-arm pace
against the 20 New Zealand batters with a Test record was 2,316 Test balls. The portal had no NZ
domestic cricket in the mirror, so 13 competitions were imported (`bulk_import.py --comps
1456,1501,1561,1641,1705,1796,1562,1677,1496,1668,1735,1536,1792`: six Plunket Shield seasons, six NZ A
unofficial Test series and India A in New Zealand 2026). 50 matches and 69,950 balls came in, which
adds 449 left-arm pace balls (2,765 in all). Plunket Shield 2025/26 and 2026/27 and NZ A in India 2022
and Sri Lanka 2026 are on the portal with **no coded balls**, so they add nothing until the vendor codes
them. A re-import then picks them up (`bulk_import.py` skips matches already present).

- `c21_source.SERVED_COMPETITIONS` gained "Plunket Shield", "New Zealand A in" and "New Zealand A v"
  (side named, so NZ A Women are not matched). `c21_player_map.json` gained the 20 batters, matched on
  name and team in the mirror's NZ matches (the mirror holds no date of birth, so the usual
  DOB check was not possible), multi-day ids only, `c21_ids_white` empty so no one-day read is attributed.
  `build_c21_player_map.py` is India-only and rewrites the whole file, so these were merged by a script
  that proved every existing entry unchanged. Not mapped: O'Rourke (no C21 record).
- **Left-arm pace only.** `build_overview.py --group left_pace --source both --only <13 ids>` rebuilt
  those rows and nothing else. Pack figures, the about file and every other plan type still read Tests
  alone. A row whose balls include first-class cricket says so (`_c21_domestic_note`): "49 of the 720
  balls here are first-class cricket (Plunket Shield), from Cricket-21." The hub shows it first in the
  batter's facts when the row has a plan, Scouting's Pace pack shows it before the plan.
- **Result: one new plan, not three.** The plan needs a length bucket and a line bucket of 40 balls
  each (`plan_facts`), and the added balls spread thin across buckets. Mitchell (171 to 183 balls) now
  has one. Ravindra (66 to 158), Santner (89 to 169) and Phillips (47 to 92) have more balls and still
  no plan. Left-arm pace plans: 6 of 21, from 5. The gate was not lowered.
- Smith, Foulkes, Sears, O'Rourke and Fisher have no left-arm pace balls in either source, Conway,
  Young and Bracewell no first-class ones. The `!! suspect a failed build` line on Smith is real data.
- The mirror on the box was replaced from the laptop's (204 MB, the old one is `~/tmp/cricket21_mirror_before_nz2511.sqlite`).
  Steps file `~/build_logs/nz_3011.steps`.

### The hub half — the Scouting page's Archive (04-10-2026)

The hub's Scouting index (`coach/index.html`, written by `build_coach_site._write_index`) lists the
series being played or coming up under **Active** and every finished one under an **Archive** that
is collapsed until opened. A series is archived when its squad is (`squads.json`), and the archive
list is sorted newest first with the date. Two kinds of page sit behind it:

- a series that had a hub coach view stays at `coach/<slug>/` as built (South Africa ODI);
- an older series with only a frozen portal copy is served from the same place with
  `build_coach_site.py --frozen <slug>` — it copies `archive/<slug>` in under `coach/<slug>/`,
  relabels the breadcrumb, and rewrites the index. Nothing is re-derived; the app dresses the pages
  and relays their Fairplay links through `/vision/`, so the baked SAS does not matter there.

`--index-only` rewrites the list from what is built. Upload with
`playerpacks/upload_packs.py --bundle coach_build --prefix aus --apply` (it sends only changed
files and never deletes). Bangladesh and Zimbabwe went up this way (541 files, 221 MB). The CA XI
series has no scouting pages anywhere, so it is not listed.

### Archived so far

- **England ODI and England T20I — 2026-12-03** (Tom, atq: close both to players, archive the squads,
  an Archive on the Player Packs list). Both squads archived in `squads.json`, so Scouting lists
  them under Archive and no builder prepares for them. Both closed to players on the hub (they were
  the only two open, so none is open until New Zealand is opened), `check_access.py` clean. Neither
  ever went to GitHub Pages. Every page, coach note and field is kept and coaches still open them.
  The open England jobs (web reports rebuild, the Variations QA for Root and Bethell) lapse with it.
  **The Player Packs list has an Archive from this date**: `build_hub_packs.write_series_index`
  puts a series whose squad is archived in a closed-until-opened section, newest first, and
  `--index-only` rewrites the list without building. The tiles keep the anchor shape the app filters
  for the players' login, and the section hides itself when the app has taken every tile out.
- **South Africa Test — 2026-11-09** (Tom: "available for coaches to see but not players"). Squad
  archived in `squads.json`, so Scouting lists it under Archive. Closed to players on the hub
  (`/admin/players`), where coaches still see it. GitHub Pages off on `tbcricketau/player-packs`
  (tag `archived-2026-11-09`), and the `aus` bundle in `publish_packs.py` is marked archived. **From
  here players reach packs only through the hub**: the link opens to a password box for the shared
  players' login (playerpacks `docs/PLAYER_ACCESS.md`), and England ODI is the one series open to them.
- **AUS player packs — 2026-08-31.** Bangladesh home Tests. Pages off on `tbcricketau/player-packs`,
  tag `archived-2026-08-31`. Coach-side copy frozen at `archive/bangladesh-home-2026` and still
  served, gated, with live vision. The bundle's own SAS expired 2026-08-27.
- **South Africa ODI packs — 2026-10-02.** Taken off the `aus` bundle, which now carries the Test
  squad alone (still nested, so no Test link moved); the last two-squad state is tagged
  `archived-south-africa-odi-2026-10-02` on `tbcricketau/player-packs`. Coach copy frozen at
  `archive/south-africa-odi-away-2026` after re-injecting the 117 batter reports (596 files); squad
  archived in `squads.json`. Its Fairplay links expire 05-10-2026, so a revival means rebuilding.
  The app container keeps its old ODI blobs (`upload_packs.py` never deletes), unlinked.
- **CA XI packs — 2026-08-10.** Pages off on `tbcricketau/caxi-player-packs`, tag
  `archived-2026-08-10`. **These predate the 2026-08-10 fixes** — wrong-hand bowler reels and
  pooled-spin batter reels — so reviving means rebuilding from source.

**Archiving the site is not archiving the squad.** It never has been: CA XI went offline on
2026-08-10 and its 14 names were still driving `export_matchup_store.py` eleven days later, at 217
simulated pairings for a 98-pairing squad. `freeze` removes the series from `series.json` only —
`players.json`, `squads.json` and the matchup store still carry the squad. Front 1 of
`PACK_MAINTENANCE_PLAN.md` is the real fix; until then, check those three by hand before building a
new opposition.

## `pitch_length` is NOT NULL even when nothing was tracked — it carries `-20000`

This is the most dangerous data fact in the project, because the obvious guard does nothing.
`r.get("pitch_length_m") is not None` reads like a coverage check and **passes every ball**: an
untracked delivery is stamped with the sentinel `-20000` mm (`-20.0` m), not NULL.

Coverage is not a rounding error, and it varies by **where the match was played**:

| venue | usable pitch_length | ball speed |
|---|---|---|
| Australia | 99.9% | 17.8% |
| Sri Lanka / South Africa / NZ / WI | 99.5–100% | varies |
| England · India · Bangladesh | 95–97% | — |
| **Zimbabwe** | **46% ODI · 33% Test** | **4.8%** |
| Ireland · Netherlands · Scotland | 40.6% · 0.1% · 0% | 0% |

**A median does not fence out a sentinel.** That was the defence in both `profile.py` and
`odi_profile.py` ("bad lengths wreck the mean") and it only holds while the bad values are a
minority. Sentinels sort first, so the median lands at roughly the *(50 − untracked%) / tracked%*
percentile of the real lengths — biased low in proportion to the untracked share, and outright
`-20.00 m` past 50%. Measured: Raza (55.5% tracked) printed **3.50 m** when the truth was 6.50 m,
Ngarava (44.4%) printed **-20.00 m**, Bosch (45.8%) printed **-20.00 m on a live Test report**,
Henry (94.3%) was quietly 0.14 m low, Lyon (100%) was correct. The visibly broken ones were the
lucky cases — the plausible-looking wrong numbers are the problem.

**Use `cricket_core.charts.is_tracked_length` (one definition, estate-wide) before averaging.**
`profile.tracked_lengths(rows)` is the list helper. Both `avg_len_m` builders now also return
`tracked_len_pct`, and `report_style._length_sub` prints "tracked on N% of balls" under the Avg
length card below 80% — a length built on 46% of deliveries has to say so.

**Charts that bin into zones were already safe** (`pitch_scatter_map`, `danger_length/line/cell`,
`zone_concentration`, `pitch_heatmap`): a sentinel falls outside every zone and is dropped by the
`if ez is None: continue`. Anything that **averages, medians or thresholds** was not.

**The threshold case is the one that reached a coach.** `build_odi_playlists` selected yorkers with
`pitch_length_m is not None and < 2.0` — and `-20.0 < 2.0`. Ngarava's pack served **eight
"yorkers", all eight confirmed `-20000`**, six of them bowled in overs 1.1–5.6. With the fix he has
*no* yorker reel, which is the honest answer. When auditing, grep for comparisons against a length,
not just for `is not None`.

### 🔴 And the warehouse's own length GROUPS carry it too — this one reaches the simulation

The worst instance, because it defeats the defence above. `pitch_length_group_pace_2_id` /
`..._spin_2_id` are the warehouse's pre-bucketed zones, so code that bins by them looks safe from a
bad coordinate. **It isn't: an untracked ball still gets a group, and it is always the fullest
one** — pace `12999` "full/yorker", spin `10999` "full toss". Every other bucket is 0.0% untracked;
these are 47.5% (Test pace), 56.2% (ODI pace), 79.6% (Test spin) and **90.6% (ODI spin)**.

matchupmodel's zone grids bin on exactly those columns, so its fullest zone was mostly deliveries
nobody measured — a "danger: full toss" plan largely fabricated. Fixed by `config.ZONE_TRACKED_SQL`
in both `build_batter_response.py` and `build_bowler_delivery.py`.

### And this project carried it independently, on the `_1_` columns (fixed 27-09-2026)

`attack_cards.py` was the last raw reader — its plan cells bin on
`pitch_length_group_pace_1_id` / `..._spin_1_id` (lookups 2819 / 2821), a **different, coarser**
set from the `_2_` columns matchupmodel uses, and the contamination lands differently:

| Test bucket | balls | untracked |
|---|---|---|
| pace `<1 m` (2819) | 49,921 | **82.4%** |
| spin `<4 m` (2821) | 211,512 | **19.4%** |
| every other bucket | — | 0.0% |

Same ~41,000 phantom balls in each; the spin share is lower only because that bucket is wider. Do
not assume a figure measured on `_2_` transfers to `_1_`.

**What it did to a card.** Wiaan Mulder's `<1 m` bucket held **322 balls of which 4 were real**, so
his card said *a quarter of the balls at him were pitched up* when the truth is 0.5%. Corbin Bosch:
42 balls, 1 real.

**The fix has three parts, and the second is the one that is easy to get wrong:**
1. Filter — `_mark_tracked` stamps `_tracked` per ball from `charts.is_tracked_length_mm`.
2. **Use the tracked balls as the DENOMINATOR too.** Filtering only the numerator deflates every
   other zone instead, which is the same bug wearing a different hat. `odi_profile`'s `short%` had
   exactly that form: an untracked ball is never short, but it was counted in the total.
3. Drop a cell below `attack_cards.MIN_TRACKED` (30) measured balls rather than showing it thin.

**Coverage decides who this hits, and it is wildly uneven.** Of the 2026 Test squads, every
Australian is **99.7%+ tracked** and barely moves; four South Africans sit at Brevis 41%, Bosch 48%,
Mulder 73%, Bedingham 88%. So a fix like this changes the *opposition* pages and leaves our own
almost untouched — check coverage per player before assuming a rebuild is cosmetic.

🔴 **Work shipped before these fixes still carries it, and stays as it is** (Tom, 27-09-2026): the
Bangladesh packs (matchup store built 21-08, before matchupmodel's 01-09 fix) and the SA/NZ reports
were produced from contaminated grids. They are archived or finished, so they are left alone rather
than rebuilt — **but do not rebuild anything on those numbers, and do not cite them as a baseline.**
The live South Africa ODI packs are not being reissued either; the code is fixed, so the next build
of anything is clean. The South Africa matchup store was rebuilt 23-09, after the fix, so it is
sound.

⚠ **"The store was rebuilt after the fix" is only half the check — the CSVs underneath it have
their own date.** A store is exported from `batter_response.csv` / `bowler_delivery.csv`, so a
rebuild on contaminated CSVs carries the contamination forward while looking current. Verified
28-09 for the Test set: the fix is matchupmodel `0f2a2be` (**01-09**) and the live Test CSVs are
dated **02-09**, so both the CSVs and every store exported from them since are clean. Check the
CSV mtimes against that commit date, not just the store's.

**The general rule:** a pre-bucketed category is not evidence that a measurement exists. Filter on
the underlying coordinate before trusting any zone, group or band derived from it.

## Hitting the stumps — a bowler against their type, venue-matched (04-10-2026)

Tom asked for how often an opposition bowler hits the stumps, and whether that is more or less
than the average for their type. `report.stumps_read(rows, fmt)` writes one line under the Test
report's Threat Profile cards and at the head of the ODI report's Where They Bowl:

> 7.9% of tracked balls were on course to hit the stumps (263 of 3,320) — less often than an
> average left-arm pace bowler in Tests in the same countries (10.7%).

- **The definition lives in `cricket_core.stumps`**, and so does the comparison
  (`bowler_vs_type`). A ball hits when its centre is within a ball radius of the stumps or bails.
  The norms are referencebuilder's `stumps_norms.csv` (`build_stumps_norms.py`, built from the same
  `sql_hit()`), pulled with `shared_data.py pull packs`. Without the file the line is omitted.
- **Venue-matched, because venue moves it as much as type.** All Test bowlers since 2017:
  Australia 12%, England 15%, South Africa 13–16%, against India 28%, Pakistan 27%, Bangladesh 27%.
  Each tracked ball is scored at the type's rate for that host country and batter's hand, and the
  expectation is the sum. "More / less often" needs twice the sampling spread, else "about as
  often as". Omitted below 300 tracked balls (Bosch, 520 legal at ~48% tracked).
- **The ODI line reads ODI balls only**, never the T20 mechanics supplement. **The T20 report is
  not wired**: it reads league cricket and the norms are T20 internationals.
- South Africa Test attack, career: Paterson 16.0% against 9.7% (above). Below: Rabada 8.5 against
  10.3, Jansen 7.9 / 10.7, Maharaj 32.2 / 34.3, Harmer 27.6 / 30.3, Muthusamy 31.1 / 35.5. In line:
  Mulder, Nortje, Coetzee and Markram.

The same day, three readers were found taking the untracked `(line 0, height -1 mm)` sentinel as a
ball at middle stump — the ball-type "passing …" medians, the beehive read and the ODI bouncer
line. All filter on height > 0 now. The beehive chart itself was safe (−1 mm is outside every zone).

## White-ball reports, and the format-aware publish path

`build_reports.py --format Test|ODI|T20I` is the one batch driver for all three (it dispatches to
`render_report` / `render_odi_report` / `render_t20_report`). `--hand` applies to **Test only** —
the ODI and T20 reports carry both hands in their match-ups table and render one PDF per bowler.
Failed ids are printed at the end for a straight retry, which matters because a VPN drop kills a
whole batch.

```powershell
.\venv\Scripts\python.exe build_reports.py --format ODI --target-country Zimbabwe --ids 1310087 4352462
```

**A series.json group carries `"format"`, defaulting to Test**, so every pre-existing entry
resolves exactly as before. `publish_site._sidecar_map()` keys on
`(player_id, hand, kind, bowl_group, fmt)` and scans `reports/`, `reports/odi/` and `reports/t20/`
— white-ball builders write to their own subfolders, so a scan of `reports/` alone could not see
them, and their filenames have no `_(all|lhb|rhb)` suffix for the old regex to match.

⚠ **Format comes from the DIRECTORY, never from `meta.format`.** `t20_report` shares
`build_odi_playlists`, which hardcoded `"format": "ODI"` — so every T20 sidecar claimed to be an
ODI one. Keying off that field filed Starc's *T20* report as his *ODI* one and silently overwrote
the real entry. The stamp is now a parameter and is correct, but the directory is what the builder
actually chose and is the only thing that cannot lie.

**The attack section is skipped for a non-Test squad.** `attack_cards.py` derives "how bowlers have
attacked our squad" from **Test** deliveries. Rendering it under an ODI series would put Test plans
on an ODI page for whatever fraction of the roster happens to have a card — the pooling defect
again — so `publish_site` skips it with a printed reason when the squad's `format` isn't Test.

### The batting half is format-aware too (2026-09-02)

`batting_loaders`, `batter_profile`, `build_opponent_about`, `build_overview` and
`build_shot_matrix` all take `fmt`. `build_h2h.py` picks the best available format per pairing and
the clip resolver walks the pack's format first. Still Test-pinned: **`field_engine`** (`_FMT =
"test"`, so Suggested Fields are omitted from non-Test packs) and **`build_conditions.py`** (it
measures against `REF_CONDITIONS` = NZ/SA/ENG, a SENA-away Test idea).

ODI phases (powerplay / middle / death) and ODI field norms are new work, not a parameter.

## LEVEL is a second axis, and it is not FORMAT (2026-09-04)

A four-day Australia A match is **Test-format cricket at a-team level**. Format is the shape of the
game — four innings, red ball, the report layout and kit. Level is its standard — which series
count as a player's record. Everything scoped by format alone until now because the two always
moved together: an "International Tests M" match is Test-format *and* senior.

```python
from cricket_core.config import series_sql          # series_sql(fmt, level)
series_sql("Test")                # ('International Tests M')
series_sql("Test", "a-team")      # ('International 1st Class M', 'International Tour Matches M')
series_sql("ODI",  "a-team")      # ('International List A ODI M')
```

`level="international"` is the default in every signature, so **every pre-existing series resolves
byte for byte as before** — verified against the shipped CSVs and the Zimbabwe pack's links.
`international_series_sql(fmt)` is retained as the senior case. There is no men's A-team T20 bucket
in the warehouse, so `series_sql("T20I", "a-team")` **raises** rather than serving the women's
`International List A T20 F`.

Threaded through: `data_loaders._scope`, `batting_loaders`, `profile`, `odi_profile`,
`batter_profile`, `build_opponent_about`, `build_overview`, `build_shot_matrix`, `build_h2h`,
`build_reports`, `build_batting_reports`, `publish_site`, `build_player_site`, `audit_pack_hands`,
and matchupmodel's `format_filter` / `profile_csv` / both profile builders / `export_matchup_store`.

Design, measurements and what is still open: **`A_TEAM_LEVEL_PLAN.md`**.

## SOURCE is a third axis — where the ball record comes from (2026-09-07)

```
format   the shape of the game        Test / ODI / T20I / T20
level    the standard of the game     international / a-team
source   where the record comes from  warehouse / c21 / both
```

All three are orthogonal and all three default to the old behaviour, so nothing existing moves.

`source` exists because **the warehouse holds no Indian domestic cricket at all** — no Ranji, no
Duleep, no Vijay Hazare, only the IPL. An India A bowler's record there is a few hundred balls at
38% tracking; Cricket-21 has thousands at 98% with video on every one. `c21_source.py` reads the
C21 mirror and returns rows in the **warehouse row shape** — same column names, same string
conventions, `"None"` for what C21 lacks — so no consumer can tell where a row came from.

```powershell
.\venv\Scripts\python.exe build_c21_player_map.py            # warehouse ids <-> C21 ids, once
.\venv\Scripts\python.exe build_opponent_about.py --opp india_a_4day --fmt Test --level a-team --source both
.\venv\Scripts\python.exe build_overview.py --opp india_a_4day --fmt Test --level a-team --source both --group right_pace
```

Measured on the four-day pack: batters with a plan went **3 of 6 to 5 of 6**, Mokhade 64 → 538
balls, Rasheed 202 → 523, Nabi's bowling 30 tracked balls → 1,132. Survey and limits:
`cricket21/docs/INDIA_DOMESTIC.md`, design in `A_TEAM_LEVEL_PLAN.md`.

**The coordinates are safe to pool, and that was checked rather than assumed.** C21's raw line axis
correlates with the warehouse at r = −0.14 because the two mirror left-handers differently — the
classic way to publish a plan that is right for one hand and backwards for the other.
`cricket21/calibrate.py` fits the transform per hand (opposite slopes, which IS the mirroring) and
an independent check on 2026-09-07 found the distributions agree: RHB median 344 (warehouse) vs 337
(C21), LHB 172 vs 188.

**A gate must count the SAME source it builds from.** `_test_balls` decides full profile against the
thin all-formats fallback. Counting the warehouse while building from `both` sent every player whose
record is only in C21 down the fallback — which is warehouse-only too, found nothing, and skipped
them silently. Aman Mokhade and Ayush Pandey have no warehouse record at all.

**Four things that break a C21 join — all found 2026-09-12, re-pinning India A:**

- **A C21 player id belongs to ONE database.** Multi-day and white-ball number players
  independently: 6314 is Devdutt Padikkal in white-ball and Imran Qayyum in multi-day.
  `c21_player_map.json` carries `c21_ids_multiday` / `c21_ids_white`, and `c21_source._rows` takes
  the list for the database the format's matches come from. The old mixed `c21_ids` is only a
  fallback for entries not yet split. Resolve per database, on date of birth, never on name alone.
- **C21 holds duplicate records of one person** (Ayush Pandey three, Yash Rathod two, V Vyshak two,
  same date of birth). Map all of them.
- **A match can be in BOTH sources.** India A's unofficial Tests in Sri Lanka are in the warehouse
  (0% tracked) and the mirror (98%), and `source="both"` simply concatenated them — eight players'
  balls counted twice in the four-day pack published 2026-09-07 (Sudharsan 484 → 968).
  `c21_source.merge_with_warehouse` keys on the player's match date and keeps the fuller copy,
  C21 on a tie. Outcome numbers (runs, dismissals, BPD) moved when it landed. Lengths and lines did
  not, because the duplicate warehouse copy was untracked.
- **A player with no warehouse record at all gets a RESERVED id**, `99` + their C21 multi-day id —
  Yash Rathod `990010366`, Nachiket Bhute `990020028` — mapped by hand in `c21_player_map.json`.
  Warehouse queries return nothing for it and every C21 path works. `load_batter_info` /
  `load_bowler_info` fall back to the map for the name. Without that the report was titled
  "Batter 990010366".

**What C21 does not give:** ball speed in Ranji (0.2% — pace cards get lengths and lines but no
speed), seam/swing movement, bowler spell. The zone GROUP columns are deliberately left `None`
rather than synthesised: those are the columns that stamp an untracked ball "full toss".

### A flag that is accepted and discarded is worse than one that is missing (2026-09-13)

`build_reports` has taken `--source` since the axis landed and **passed it only on the Test
branch**. The ODI branch called `render_odi_report(...)` without it, which took no such parameter,
so every white-ball report has been warehouse-only while reporting success. Ernest Masuku rendered
on 66 warehouse balls with 7 clips while 196 Cricket-21 balls with video on 190 sat unused; with
the fix, 180 legal balls and 34 clips, and he gains death, yorker and bouncer reels he had none of.

Threaded `render_odi_report` → `build_odi_profile` → the loaders **and `_supplement_rows`**. Fixing
only the first leaves the mechanics supplement warehouse-only, so a bowler thin in the warehouse
would read C21 for his ODI rows and then silently fall back to warehouse-only T20I to map his
lengths. 🔴 **`render_t20_report` still has this gap** and takes neither `source` nor `level`.

**A bowler with nothing to say can still have something to show.** `allfmt_bowler_facts` reads the
warehouse alone and needs 150 rows, so a bowler under `TEST_FLOOR` whose cricket is only in C21 was
dropped from the packs entirely. The batter branch was fixed for exactly this (Shams Mulani); the
bowler branch never was. It now keeps a **footage-only** entry and deletes it, with a log line, only
when nothing plays either. Masuku went from absent in all 15 packs to a card with 45 hand-scoped
reels including 30 death clips, carrying *"Limited ODI record — not enough balls to profile"*
instead of a fabricated plan: he genuinely fails the 300-ball floor at 262.

**`c21_source.SERVED_COMPETITIONS` is an allow-list, and a player whose cricket is not on it reads
as having none (widened for South Africa 2026-09-29).** Marques Ackerman was in the SA Test squad
with no Test record: the warehouse holds his SA A tours **untracked** (0 of 258 balls) and none of
his domestic cricket, while C21 has every SA A tour since 2025 with coordinates and a real clip on
every ball (12 of 12 sampled, 8.8–26 MB). None of it was served because the list carried only
"South Africa A in India". It now carries `"South Africa A in"`, `"CSA "` (trailing space — the
competition prefix, not a substring) and `"SA20"`. The mirror gained SA A's 2025 West Indies and
2026 England A tours (`bulk_import.py --comps 1748,1676`) and the SA white-ball competitions
(`--white`); CSA 4-Day 2025/26 and 2026/27 are **still uncoded** on the portal, so his last two
domestic seasons are in neither source. Survey figures: `cricket21/docs/SA_DOMESTIC.md`.

**A senior pack must SAY when a player's record is not senior cricket (2026-09-30).** Built with
`--source both --only-batters`, Ackerman's first card and report presented 1,291 runs of CSA 4-Day
and South Africa A cricket under *"Batting profile (Test)"* — team "None", clips scoped
`Test:right_pace` and so unstarred. Nothing was wrong with the data; everything was wrong with what
it claimed to be. Now, at `level="international"` only (first-class *is* an a-team pack's level):

- `c21_source.domestic_rows(rows)` picks the C21 rows that are domestic or A-team — each row carries
  the mirror's own `c21_format`, because C21 also holds genuine internationals (Zimbabwe's ODIs),
  which need no label. `record_phrase(rows)` names them: *first-class cricket (CSA 4-Day, South
  Africa A tours)*.
- **Card** — `build_opponent_about.c21_only_note` fires when the player has **no warehouse balls at
  the pack's level** and domestic C21 rows exist. `mark_c21_only` puts the note first on every fact
  list and rescopes each clip `C21:<group>`, which stars the buttons; the pack footnote gains a
  clause when any card on the page is starred that way.
- **Report** — `batting_report._record_label` prints a second sub-line: *"No Test record — every
  figure here is …, from Cricket-21"*, or *"N of M balls here are …"* when mixed.

**A thin Test record outweighed by first-class balls is labelled too (15-10-2026).** Matthew
Breetzke came into the SA Test squad with two Tests (55 balls) and 698 Cricket-21 first-class balls.
`c21_only_note` used to stay silent once a player had any Test ball; it now reads *"Limited Test
record (55 balls) — most of these figures and clips are first-class cricket (…), from Cricket-21"*
whenever the C21 domestic rows outnumber the player's own, and stars the reels as before. The report
already said "698 of 753 balls here are …". `SERVED_COMPETITIONS` gained `" A in South Africa"` and
the touring warm-up, and `competition_names` calls an A side touring South Africa *"A-team series in
South Africa"* (it said "Sri Lanka A tours" of a South African's home cricket).

**A pinned batter outside the matchup store had no card on any pack.** `roster_check` passes a
pinned player the store lacks, but `build_player_site._opp_roster` read the store plus series.json's
batter groups, and a Test series lists bowler groups only. It unions the pin now. Breetzke's store
rows were merged in by hand (exported aside, his ten `they_bat` rows added, the live store kept).

⚠ **Never run a whole squad with `--source both` at senior level.** `SERVED_COMPETITIONS` now serves
CSA and SA A cricket, so a squad-wide run would fold every South African's domestic four-day balls
into their Test figures. Use `--only-batters <id>` for the uncapped player, and say so in the
series `_note` (the South Africa Test entry does).

**C21 rows no longer claim to be in India.** `_to_warehouse` stamped `venue_country: "India"` on
every row — true when the mirror held only Indian domestic cricket, false since Zimbabwe and South
Africa joined, and wrong even for India A's tours of England and Sri Lanka. `venue_country()` reads
the host from the competition name ("X in Y …", or a domestic prefix: CSA/SA20, Ranji/Duleep/Irani/
Vijay Hazare, BCL/NCL) and returns `"None"` rather than guessing for a tri-series or world event.
It feeds the clip labels in `playlists.py`.

**A window report is a different file, not the career one with fewer rows (`--since`, 2026-09-29).**
`build_batting_reports.py --since YYYY-MM-DD` cuts the record to matches on or after that day.
Three things keep it from being mistaken for the full record: the sub-line reads *since
dd-mm-yyyy*, the filename carries `_since<yyyymmdd>` (which breaks `_sidecar_map`'s
`_(all|lhb|rhb)(_vs_group)?$` match), and it is written under `<out>/since-<date>/`, a folder the
sidecar glob never reads. The 3-year change overlay is skipped when the window sits inside it — it
would restate the whole report. Built for Ackerman's last two years; it applies to any batter.

**So a squad pin whose players are C21-only must say `--source both` in its note.** Tripurana Vijay
has 12 warehouse bowling balls and 348 in C21; without the flag he is a footage-only card, with it
he is a full profile. `opp_squad_india_a_4day.json` records that requirement where the next person
will look.

### A clip is a STEM or a URL — never assume the stem

Fairplay clips are stored extension-less and resolved with a fresh read SAS at bake time, so they
travel as a `clip_stem`. **Cricket-21 serves its own footage** from a complete, unauthenticated
`hdvod.cricket-21.com` URL: nothing to resolve, no SAS to mint, and re-stamping it would corrupt it.
A playlist entry therefore carries **one or the other** — `c21_source.clip_ref(row, stem)` decides,
and a Fairplay stem always wins where both exist, so a warehouse delivery is never displaced.

Anything that reads a clip must accept both. Four places assumed the stem, and three of them threw
the footage away without a word:

- `cricket_core.resolve_playlist` overwrote `url` from the stem and DROPPED whatever would not
  resolve — a source with a clip on every ball produced empty reels.
- `build_player_site` filtered six call sites on `clip_stem` (now `_clip_item` / `_playable`).
- `build_opponent_about._has_vid` asked only about `video_file_name`.
- **Two more, found 2026-09-12.** `batter_clips` queried the warehouse alone, so Ayush Pandey,
  Yash Rathod and Kumar Kushagra had no scoring or dismissal vision in any pack despite 500–700
  C21 first-class balls each. It now takes `source` and merges C21 rows by match date, at the
  pack's own format step only. And `playlists.py` filtered on `clip_stem` in three places, so the
  REPORTS' watch buttons carried no C21 footage either — Aman Mokhade's four-day batting report had
  one playlist clip, 32 after `_has_clip` / `_with_url`.
- 🔴 **`audit_pack_hands` could not see them at all.** An unresolvable clip is dropped from the
  reel's id list, so a reel made entirely of C21 footage would have looked **empty and passed as
  clean without ever being checked** — the "gate that only checks what it was built to check"
  failure once more. It now indexes url-bearing entries and resolves hand + red/white format from
  the mirror via `c21_source.delivery_facts`, selecting them **by provenance, never by id shape**
  (C21 ids are 6 digits, warehouse 16 — they cannot collide today, but that is an observation about
  two independent id spaces, not a guarantee).

**Probe before trusting a C21 clip URL — and since 02-10-2026 the builders do.** The vendor path is
*constructed*, not confirmed, and the host answers a missing clip with a ~1.5 KB stub (sometimes
behind a redirect) or a 404. Every builder probed a Fairplay stem and took a C21 url on trust, so
Ackerman's reels in the South Africa Test packs carried **16 dead clips across 83 reels** — five of
twelve in some dismissal reels — until Tom clicked through them. `c21_source.url_plays` asks for two
bytes, follows redirects and reads the total size (under 5 KB or 404 = dead, cached; any other
failure retried, then raised — never read as missing); `probe_urls` warms many in parallel (114 in
20 s from South Africa). It sits in `build_opponent_about._plays` (reels refill from clips that
play), `playlists._has_clip` (report playlists) and `build_player_site._playable`. The live clips
were slow too — 0.38 MB/s, index at the end — and now get viewing copies like Fairplay's
(`cricket_core.viewcopies`, under `c21/`).

**C21 has its own sentinel.** An untracked ball has LengthY at or near 0, which the calibration
maps to a CLUSTER around its per-hand intercept — about **−1810 mm for a right-hander, −2195 for a
left-hander** (RHB −1810.2/−1798.0/−1785.9, LHB −2195.4/−2182.9/−2145.5), on **14.9% of right-hand
and 15.4% of left-hand deliveries**. Same trap as the warehouse's −20000, with no single value to
match on: use the RANGE. Never `is not None`, never an equality test.

**C21 counts overs from 0, the warehouse from 1** (fixed 15-11-2026). 1,007 of the mirror's 1,009
innings start at over 0. `_to_warehouse` passed the number through, so every C21 ball sat one over
early: over_n 0 is in no phase, so a C21 first over fell out of the powerplay and new-ball reels, and
the 40th over read as the death. It adds 1 now. `c21_source.innings_lengths` gives
`build_over_split` the length of a C21 innings, which has no warehouse match id to look up.

### Where level has to be CARRIED, not just passed

- **`reports/ateam/`** — level lives in the PATH, like format. A player can hold both records
  (Anshul Kamboj: 366 A-team first-class balls, 108 Test) and the filename carries neither, so one
  render would silently overwrite the other. `_sidecar_map` keys on `(id, hand, kind, group, fmt,
  level)`.
- **A stepping fallback must skip what does not exist at the level.** `bowler_clips_best` /
  `batter_clips_best` step Test → ODI → T20I; at a-team the T20I step *raises*, and the raise killed
  the whole bowler rather than moving on — Saransh Jain and Anshul Kamboj vanished from the four-day
  file with only a `! bowler` line to show it.
- **…and it must not cross the red/white line to do it.** The first repair made the a-team order
  Test → ODI → **T20**, reasoning that the pooled league scope is where an uncapped Indian player's
  footage actually lives. It is — and T20 footage in a four-day pack is off-format, which is the
  thing the reel rule forbids. **The publish gate refused the bundle with 58 off-format reels across
  15 batting packs**, every one Kamboj or Ansari. The gate was right and the chain was wrong.
  `_fmt_order` now returns **(format, level) pairs**: a red-ball pack falls back on LEVEL — A-team
  first-class, then senior Tests — and never leaves red-ball; a white-ball pack moves among
  white-ball formats only. The international table keeps its historical chain, whose cross-colour
  steps have never fired in a shipped pack; if one ever does, this same gate stops it.
- **`build_h2h`'s format preference inverts.** An Australia A v India A four-day meeting classifies
  as `FC`, which the senior orders rank dead last — the pack for that very fixture would have
  preferred a senior Test meeting between two of the players over the game they played against each
  other.
- **`audit_pack_hands._series_fmt`** is a red-vs-white check, so A-team first-class cricket has to
  read as `Test`. It matched none of the tests and returned `''`, which the caller skips — a
  four-day pack could have carried a List A reel and passed as clean.
- **`inject_reports` bakes from the level's directory.** It resolves report NAMES through
  `_scouting_urls`, which is level-aware, but `_bake_report` defaults to `reports/` — so for an
  A-team squad every name resolved and every source was missing, and it injected **zero of 61**
  reports while printing a wall of "no source in reports/". The names being right is what makes this
  one look like a data problem rather than a path one.

### A-team first-class cricket is barely tracked — borrow the SHAPE, never the outcome

2026 A-team first-class cricket is **38.5% tracked**. Two of the seven India A bowlers have *zero*
tracked deliveries against 366 and 138 bowled, and no `--min-balls` threshold rescues a bowler with
nothing to threshold — they are simply absent from `bowler_delivery_*.csv`, and
`export_matchup_store` drops any bowler missing from it, so the pack shows an attack that is mostly
blank without anything failing.

```powershell
.\venv\Scripts\python.exe scripts\build_bowler_delivery.py --fmt Test --level a-team `
    --min-balls 100 --supplement test,t20
```

- **WHERE a bowler pitches it** may be read from another body of cricket, nearest format first.
- **OUTCOMES ARE NEVER SUPPLEMENTED.** `bowler_effectiveness` stays on the pack's own scope, so an
  IPL economy can never become an A-team wicket rate; a supplemented bowler simulates at the type
  baseline. Every row records its `source`, carried into the store as `shape_source`.
- `q_present()` asks who **bowls** in the scope at all, tracking not required — the zone grid can
  only see tracked bowlers, so a bowler with 366 untracked balls looked like one who does not exist.

Result: **6 of 7 profiled, up from 2.** Auqib Nabi (30 tracked A-team, 52 IPL) stays under
threshold and carries no plan, which is the honest answer.

### Two live squads against one opponent — three things that assumed there was only ever one

- **Opposition data keyed off `slug.split("-")[0]`.** `india-a-4day-2026` and `india-a-od-2026`
  both reduce to `india` and would have shared and overwritten one `matchup_store`, `h2h`,
  `opponent_about` and set of overviews. Use **`squads.opp_key(slug)`** — an explicit `opp_key` in
  squads.json, defaulting to the old derivation. `export_matchup_store --key` separates the data key
  from the warehouse team name and **refuses** when it does not match what playerprofile will read.
- **Batting reports carry their format in the FILENAME, not the folder** (`_batting_test_` /
  `_batting_odi_`, all in `reports/`). `_sidecar_map` took format from the directory — right for
  bowling reports, wrong for these — so a player's Test and ODI batting reports collided and the
  Test one won. It had never bitten because no two squads had shared a player across formats; these
  two share four (Gaikwad, Thakur, Kamboj, Badoni).
- **…and the BOWLING side had the same hole, found 28-09-2026 the first time a senior player was in
  two live squads.** `_scouting_urls` walked every format's report directory and gated bowling
  reports only on "is this player in the series' groups"; the batting loop filtered on
  `_batting_{fmt}_`, the bowling loop never did, and the 24-09 duplicate detector keyed on
  `(id, hand)` without format. Markram, Bosch, Coetzee, Maharaj and Jansen are in both the ODI and
  the Test squad, so each one's Test report and ODI report claimed one key and **the ODI packs were
  built linking Test bowling reports**. No gate refused it — the link resolves, it is not a reel,
  it is not a batter plan — it surfaced only because the detector prints its choice. The loop now
  skips any directory whose format is not the squad's, and `publish_packs.report_format_check`
  refuses a pack page linking a bowling report of another format — and refuses when it finds no
  links at all, because its first version mangled the format key, matched nothing and said "clean".
- **A multi-squad build nests packs under `players/<slug>/`, so `../scouting/` is one level short.**
  `_scouting_urls` takes `up=`. It also means adding a live squad silently re-homes every *other*
  live squad's packs — which is why Australia A builds into its own bundle (`ausa_player_site` →
  `ausa_player_pack_site` → `tbcricketau/australia-a-packs`) and Zimbabwe keeps naming its squad.

## When the warehouse is behind — CricViz for the balls, Cricket-21 for the video (28-10-2026)

Tom's rule: if a build needs cricket the warehouse has not loaded, pull the ball data from the CricViz
Data API first and the video from the Cricket-21 portal, before offering to build on old data. It came
up when England's ODI tri-series with Sri Lanka and Pakistan (20, 22, 25-10) was in neither the
warehouse nor the mirror, a week before the England series.

```powershell
.\venv\Scripts\python.exe cricviz_source.py pull --country ENG --from 2026-09-28   # balls the warehouse lacks
..\cricket21\venv\Scripts\python.exe ..\cricket21\bulk_import.py --comps 3785 --white   # takes the C21 session: ask Tom
.\venv\Scripts\python.exe cricviz_source.py clips                                  # each ball -> its C21 clip
.\venv\Scripts\python.exe cricviz_source.py status
```

- **It is not a fourth `source`.** The cached matches (`data/cricviz/`, gitignored, licensed) are added
  inside `_warehouse_bowler_rows`, `_warehouse_batter_rows`, `load_batter_innings` and
  `load_batter_catch_positions`, so every builder that reads deliveries takes them with no flag, and a
  match drops out by itself once `MatchExternalIds` (type 40) shows the warehouse holds it.
- **The warehouse is coded from the same feed**, and it shows: on three England v Sri Lanka ODIs held by
  both, all 1,622 balls agree on every column filled (`batting_connection_id` is `shot_quality_id`).
  The wagon pair is a fitted transform (median 1.8°). Calibration and the maps are in the module.
- **No tracking.** A pulled ball looks like an untracked warehouse ball, so plans, lengths and speeds
  are unchanged by a pull; figures, scoring areas, false shots and dismissals do move.
- **Not reached:** queries with SQL of their own — the all-formats fallback facts and batting role in
  `build_opponent_about`, `build_shot_matrix`, `build_h2h`, `attack_cards`, matchupmodel's CSVs.
- **The clips** are Cricket-21 urls written into the cache, so the box needs only the three small
  files. `audit_pack_hands` resolves them through `cricviz_source.delivery_facts` (the mirror's player
  map has no England players). Copy `data/cricviz/` to the box before a build there.

## Known gaps / pending work

- Zone label ordering (`PACE_LINE_ORDER`, `SPIN_LINE_ORDER`) uses assumed strings — verify against actual DB lookup values if cells appear out of order
- The warehouse spells Blessing **Muzarabani** as "Muzaurabani", and report titles use the feed's
  name — a name-override store would be new machinery, so it is currently just wrong on the page
- Opposition headshots fall back to initials (the shared store sources cricket.com.au, which has no
  Zimbabwe players) — 5 of 9 Zimbabwe bowlers resolved, the rest show initials by design

## Player photos (2026-07-15 — shared `cricket_core.headshots`)

Headshots live in the **estate-wide store** `cricket-core/headshots/` via `cricket_core.headshots`
(cricket.com.au source, format-aware kit variants, auto-resolve by name, page-scan for the newest
ids — full pipeline in that module's docstring; the old SharePoint/Graph backend is retired).
This project's `photos.py` wraps it, checking the local `photos/` folder FIRST (hand-collected
opposition photos + per-player overrides — Marques Ackerman's is from Tom, 29-09-2026, since
cricket.com.au has no South Africa A players).

⚠ **A report rendered on the build box has no photo unless the store was pulled there first.** The
PNGs are gitignored and the box cannot reach cricket.com.au, so every render there fell back to the
🏏 placeholder without an error — 195 pages across 21 players on 29-09, every South African among
them. `cricket-core/scripts/shared_data.py pull headshots` before a box render; `push headshots`
from the laptop after resolving a new squad. The pages already shipped were filled in place (the
placeholder span swapped for the `<img>` the template writes, with the same `fmt` each builder
passes), across `reports/`, `site/` and `coach_build/`, then republished. **Report builders pass `name=` so a brand-new player's
headshot fetches itself at render time.** Bulk tooling for a new squad: `fetch_photos.py`
(`--resolve` · `--scan-new` · `--force`).
