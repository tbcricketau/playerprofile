# Player pack redesign — audit and proposal (05-10-2026)

**Scope.** The packs the hub serves (`playerpacks`, "Player Packs" tile). The GitHub Pages copy on
tbcricketau stays exactly as it is until the South Africa Test series ends, then goes. Nothing here is
built yet: this is the audit and the mockups, for Tom's read.

**Mockups:** https://claude.ai/artifact/RTHK25zNNR2x51GV62UMky (private — squad index, Steve Smith's
batting pack and Pat Cummins' bowling pack at phone width, Smith's pack again at laptop width).

## What a player gets today

A pack page is a list. Every section is a closed `<details>`, so "The South Africa attack" opens as
eleven rows of name, type and a **View report** button, and "Your vision" is a closed bar. A tap on a
bowler opens six bullets of generated prose ("Right pace — averages 137 km/h, tops 147", "By angle —
over the wicket, a good length outside off; round the wicket …"), two or three small reel pills and a
"20 balls of you facing them" line. Nothing on the page is a picture except the headshots. The
bowling pack adds two coach tables (release point, the opposition overview with SET / MOVE / SPARE text
and PNG field chips in a lightbox) above the same list. **View report** opens the full 1.4 MB coach
report with the "Vs Our Squad" block removed.

The coach view built this week is the better player page: a card per opponent with the coaches'
notes, the scouting notes, the figures to that hand, the reels and the field drawn live. The pack has
none of that and the coach view has all of it, which is why the pack now reads as a coaching document
that players find hard to follow.

## Audit — what to change

1. **Everything is hidden.** Two taps before any content; the page as served is a roster. Open the
   cards. The only thing behind a link should be the full report.
2. **No coaching voice.** The coaches' notes and saved fields (the planner, `fieldplans.*`) never
   reach the packs. They are the thing a player wants first. **The store holds none yet** (checked
   05-10: zero fields, zero notes across every pack), so the page must read well on the generated
   scouting notes alone and show the coaches' block only when one exists — never "none yet, add them
   in the planner" on a player's page.
3. **Prose where a picture belongs.** "Stock ball: a good length outside off (28%)", "by angle …",
   "takes most wickets yorker/full, around 4th stump" are three sentences describing one pitch map.
   `cricket_core.cricviz` draws it; the planner's `fields.js` draws the field. Use them.
4. **The figures are in the sentences.** "Vs pace: averages 56 at a strike rate of 86, false-shot
   14%" buries three numbers a player scans for. Three or four tiles per card, chosen for the reader:
   a batter wants the bowler's pace, balls per wicket and short-ball share; a bowler wants BPD,
   false-shot rate and where the batter scores.
5. **Size mismatches.** Body text runs 10–13.5 px against a 22 px h1 and 72 px headshots; buttons
   are 11 px pills next to 14 px filled "View report" blocks; the overview tables are 560 px wide
   on a 390 px phone and scroll sideways. One scale: 15–16 px body, 13 px labels, 24–30 px names,
   44 px touch targets.
6. **Two visual systems.** The pages are built Opta (navy, Inter) and `hubstyle.py` repaints them
   green at serve time with literal colour overrides. Build them in Baggy green natively from
   `cricket_core.webcharts` tokens; `hubstyle` keeps dressing the reports.
7. **Coach material on a player page.** The release-point table, the overview tables, the "by
   angle" fact and SET / MOVE text are field-setting and selection reads. They belong to the coach
   view, which already has them.
8. **The field is a PNG.** 149 field PNGs (11 MB) rendered on the build box, served through a
   lightbox, and the planner's saved fields never replace them. Draw the field in the page from the
   `fielders` angle/radius the overviews and `bowler_plans_<opp>.json` already carry, and swap in the
   coaches' field from the API when one is saved — the coach view does exactly this.
9. **The roster index asks the reader to choose twice.** Every row has Batting and Bowling chips.
   One tile per player; the pack opens on Batting with Bowling as a tab.
10. **Footnotes do the explaining.** Starred reels, "(first-class, not Test)", C21-only notes, the
    other-hand fallback. Keep every caveat, but say it where it applies (on the button or the card)
    rather than at the foot of the page.
11. **The report link is the wrong size.** "View report" is the most prominent control on the page
    and opens the heaviest thing. Make it a quiet "Full report ›" at the card foot.
12. **The order is by balls bowled.** Group by the likely XI as now, but within the XI put the new-ball
    bowlers first on a batting pack and the batting order on a bowling pack (the overview already
    sorts by order band).

## The proposed player report

**One scrolling page per player and discipline, phone first.** Header (photo, name, hand or type,
series), a tab per discipline, a row of jump chips (one per opponent), then:

1. **From the coach** — a green band with the batting (or bowling) coach's note to this player, when
   one is written. New store row: `fieldplans.notes` with `pack = "us-bat" | "us-bowl"` and our
   player's id. Shown only when present.
2. **Their attack / Their batters · most likely XI** — a full card per opponent in the XI, then the
   rest of the squad as one-line rows that expand.
3. A footer with the format and hand the figures are for.

**Card anatomy, in reading order** (same shape on both packs):

| | Batting pack (their bowler, to my hand) | Bowling pack (their batter, against my type) |
|---|---|---|
| Who | photo · name · XI chip · type, pace, new ball | photo · name · XI chip · hand, order, one-line character |
| **Coaches' notes** | planner note for this bowler vs my hand (`vs_rhb` / `vs_lhb`) | planner note for this batter (`<group>` pack) |
| What the numbers say | Respect / Attack / Watch from `bowler_plans_<opp>.json` `how_to_play` | the plan sentence + "gets out most often to …" + "most often out …" from the overview row |
| Figures (3) | km/h and top · balls per wicket · short % (spin: economy, round-the-wicket %) | BPD · false-shot % · false v short ball (or off-side share) |
| The field | "The field they'll set you": New ball / Old ball / Bouncer (spin: New batter / Set batter), coaches' field when saved, else the estimate, spare named | "Your field to them": First 30 balls / Once set / Bouncer, Option 1 when saved |
| Picture | cricviz pitch map of their wicket balls to my hand + one line of band shares | cricviz wagon wheel vs my type + one line on the off/leg split |
| Watch | Stock ball · Wicket balls · New ball (when they take it) · **You v them · N balls** (filled) | How they score · How they get out · **You to them · N balls** |
| | Full report › | Full report › |

Everything on the card already exists in a file the build reads: `bowler_plans_<opp>.json` (per hand:
figures, how_to_play, fields with `fielders` and `spare_name`), `overview_<group>_<opp>.json` (plan,
threat, fields with `fielders`), `opponent_about_<opp>.json` (reels, clip scopes), `h2h_<opp>.json`.
The two new things are the pictures (two cricviz renders per card at build time) and the coaches'
notes and fields, fetched live from `/fields/<series>/api/fields?pack=…` the way the coach view does.

**Dropped from the player page:** the release-point table, the two overview tables, the "by angle"
and "usually takes the new ball" bullets (the latter becomes the New ball reel and the field tag),
SET / MOVE text, the lightbox and its PNGs, the whole-page footnotes.

## What has to be built

- **A new page builder** in `build_player_site.py` (or beside it) that emits the card markup above in
  Baggy green from `webcharts` tokens, with the Barlow fonts, and no Opta shell. `hubstyle.dress`
  must leave these pages alone (it classifies by sniffing; give the new pages a marker).
- **`fields.js` in the packs**, copied into the bundle by content hash as the coach view does, with
  a label-size option: at 330 px wide the planner's `.05` labels are 7 px; the mockups use `.068`.
- **The API for players.** `/fields/<s>/api/fields?pack=vs_rhb|vs_lhb` answers 403 to a viewer today
  (COACH_VIEW_PLAN: bowler-side fields "coach-only until used"). A batting pack needs a read of the
  notes and shared fields for the player's own hand. Decision for Tom, below.
- **Two cricviz renders per card** at build time: `pitch_map` of the bowler's wicket balls to the
  pack's hand (batting pack) and `wagon_wheel` of the batter against the pack's type (bowling pack).
  One Chromium per process (`cricviz.to_png`), ~2 s a picture — about 50 pictures a squad.
- **A per-player coach note**: one more `pack` value in `fieldstore` and a place to write it (the
  planner, or the coach view's series page).
- **Gates.** `check_site` must follow the new cards' `data-*` links (it learned the coach view's this
  week); `audit_pack_hands` is unchanged as long as the reel keys are (`stock*`, `wkt*`, `nb*`,
  `sco_*`, `dsm_*`, `hbat_`/`hbowl_`); `publish_packs.report_format_check` needs the "Full report ›"
  link to stay a bowling-report link.
- **The old pack page stays the GitHub Pages page** until the series ends; the new one is served only
  by the app. So the builder writes both for now (`--style hub|pages`), and the Pages one is retired
  with the site.

## Decisions (Tom, 06-10-2026)

1. **Players see the coaches' shared notes and fields on their batting pack** (their bowlers, to the
   player's hand). Private drafts never. The `vs_rhb` / `vs_lhb` side of the planner opens to viewers
   for reading.
2. **Phone first**, with a two-column layout on a laptop or iPad.
3. **Four to six figures per card.** Batting pack, pace: km/h and top · average · Bowl SR · economy ·
   short % · hit the stumps (with the type's rate). Spin: km/h and range · average · Bowl SR · economy
   · wickets · hit the stumps. Bowling pack: balls · average · balls per dismissal · false-shot % ·
   share of runs on the off side · false-shot % v the short ball (pace only).
4. **Build the per-player coach note** (the green band at the top of each pack), shown only when
   written.
5. **No report link on the player cards.** The reports stay coach documents.
6. **Order within the XI as mocked**: new-ball bowlers first on a batting pack, batting order on a
   bowling pack.
7. **Generated text states facts, everywhere it is generated** — reports, coach view and packs.
   Instructions ("Respect…", "Cash in…", "use your feet…", "Plan: bowl…", "get at them hard…",
   "watch the ball in the air") come only from coaches, in their notes. Each line keeps its number
   and loses the instruction: "Wicket ball: yorker / full on the stumps · 4.9 per 100 balls (4 in 45)",
   "Most expensive: full outside off · 4.0 an over, beats the bat 22%", "Length: more consistent than
   91% of Test spinners", "Lowest average: good length 24.8 · pitching outside off 23.5 (overall
   33.0)", "Movement: seaming in 18.8 · away 20.8 · straight 73.2", "First 30 balls: out every 39
   balls, then every 57".

**Tom's notes on round 1, all taken into round 2:** a wagon wheel switches between the spider and a
zones wheel with the run totals, drawn large enough to read; beehives sit beside the pitch maps;
captions are short ("Estimated from the data", "No available footage."); no explanatory footers
("Updated by the coaches…", "in batting order", "Drawn for a left-hander…").

## Build order

1. **Facts-only text at source** — `profile._how_to_play`, `batting_report.plan_sentence` /
   `_summary_points`, `build_opponent_about.distil_*`. The output becomes labelled facts
   (`[{label, text}]`) rather than Respect / Attack / Watch prose, so `report.py`, `coach_bowlers.js`
   and `build_coach_site.py` change with it. **The coach view is another session's live work —
   agree the shape with it before changing `coach_bowlers.js`.**
2. **The planner opens shared `vs_*` notes and fields to viewers**, and gains a per-player note
   (`pack = "us-bat" | "us-bowl"`, our player's id) with a place to write it.
3. **The new pack page** (`pack_page.py`), built from the existing JSON — `bowler_plans_<opp>.json`,
   `overview_<group>_<opp>.json`, `opponent_about_<opp>.json`, `h2h_<opp>.json` — in Baggy green from
   `cricket_core.webcharts` tokens, `fields.js` for the fields, the zones wheel drawn as inline SVG
   from `charts.wagon_sector`.
4. **Pictures at build time** — cricviz `pitch_map(metrics=False)` and `beehive` of a bowler's wicket
   balls to each hand, and of a batter's dismissals against each type; `wagon_wheel` for the spider.
   About 4 renders per opponent per hand or type.
5. **Gates** — `check_site` on the new pages (sidecars, `data-*` links), `audit_pack_hands` on the reel
   keys (unchanged if the keys are), `report_format_check` taught that hub pages carry no report
   link. The GitHub Pages pages stay as they are until the series ends.

## Build status (06-10-2026, first build — uploaded to `/packs/`, unlinked; not committed)

Tom's first note on the live look (06-10): the reel buttons were sized by their labels and did not line
up. They are now one full-width row per reel, the clip count on the right, the head-to-head row green.

1. **Facts-only text** — done in `profile`, `batting_report`, `build_opponent_about`, `build_overview`,
   `build_bowler_plans`, `report`, `coach_bowlers.js`. The live coach view and reports still carry the
   old wording until `bowler_plans_<opp>.json`, the overviews and the coach view are rebuilt.
2. **Planner** — viewers read shared notes and fields on every pack, `vs_*` included, and the API says
   `canEdit`. The per-player note is `pack = us_bat | us_bowl`, keyed by our player's id, written in
   place on the pack page by a coach (no planner page for it).
3. **The page** — `build_hub_packs.py` (not `pack_page.py`), writing `hub_pack_site/packs/<slug>/`,
   served by the playerpacks app at `/packs/<slug>/`. Cards are static HTML; `hub_pack.js` (served as
   `/packs/pack.js`) draws the fields with `fields.js`, switches Zones / Spider, and fetches the
   coaches' notes, fields and the note at the top. Styles in `hub_pack.css` over `webcharts.CSS`. The
   app's `hubstyle.dress` fills the page's `<!--hub-bar-->` slot with the hub bar and changes nothing
   else. Clips are the Pages packs' own sidecars, fetched from `/players/<slug>/<p>-clips.json`.
4. **Pictures and numbers** — `build_pack_extras.py` → `data/pack_extras_<opp>.json` and
   `reports/pics/<opp>/` (127 PNGs, 32 MB for South Africa). Full squad 06-10: 11 bowlers, 12 batters,
   ~17 min. During the series pass `--before 2026-10-09`.
5. **Gates** — `check_site.py hub_pack_site --with player_pack_site` (root-absolute links resolve in
   either bundle) and `audit_pack_hands.py --site hub_pack_site --with player_pack_site …`. Both run
   on the 06-10 build: 2,131 links clean; 817 reels on 31 pages, 0 defects, all resolved (16 declared
   ODI borrows, 28 declared wider-type reels). Proven both ways: a deleted picture and a repointed
   button fail the link check. `report_format_check` does not apply — no hub card links a report.

Uploaded 06-10 with `playerpacks/upload_packs.py --bundle hub_pack_site --prefix aus --apply`, which
now lists only the folders the bundle carries (`packs/`) — listing all of `aus/` failed every time
on a weak connection. Still to do: deploy the playerpacks app in both regions (the hub bar slot and
players reading `vs_*` notes) — blocked on Tom's Azure admin sign-in, which expired on the 14-day
rule; point the hub's Player Packs tile at `/packs/` when the players move over; wire the two gates
into a publish step rather than running them by hand.

## Round 2 — audit of the 06-10 build and the next layout (11-10-2026)

Tom opened the live packs (the `/players/` series list with its Field plans card) and asked for the
packs to carry the scouting into the player's page. The 06-10 build already does; it had not been looked
at. The audit of that build, the second-round layout drawn with its real cards, and the shared bar and
menu for every hub app: https://claude.ai/artifact/XHNL4ZjJZsxUdbtuWorZXq (private). Nothing is built
from it yet. In short:

- **Layout**: the squad is the landing page (series behind a switcher); each card is two halves, the
  plan (coaches' notes, field, vision) before the numbers (figures, facts, pictures); a coaches' field is
  marked with a gold dot and "Set by the coaches · tags · date"; the sample moves into the card header;
  the opposition chips stay pinned while the cards scroll; empty notes show to coaches only, as a dashed
  box and a pencil; "Hit the stumps · type 11.0" becomes a value with the type's rate inside it; fielder
  labels a size up (a label-size option in `fields.js`); the back link stays on a laptop and goes to the
  squad.
- **Navigation** (the hub and the packs app): one bar on every page with a menu of the sections the
  account holds (the hub's catalogue filtered by grant and role, served per session), Sign out in it; an
  app's second row never links to another app; the bar's app name follows the tile the person came
  through; the Field plans card comes off the players' index; `/packs/` becomes the tile's target;
  reports and galleries get the bar. The dead ends found: Scouting's home crumb reads "← Player packs",
  the planner names its bar by role, two Player Packs homes, no bar on reports and galleries, sign out
  on the hub and planner only.
- **Order**: the round-2 pack in `build_hub_packs.py`; the shared bar and menu in `cricket_core.webcharts`
  with the hub serving the menu; the crumb and tab clean-up; then the tile switch and a redeploy of the
  packs app in both regions.

### Decisions (Tom, 11-10-2026)

1. **The tile keeps opening the series list**, minus the Field plans card; the squad is one tap in. The
   series switcher in the mockup's squad header is dropped.
2. **Plan first on every card**: coaches' notes, the field, vision; then figures, facts, pictures. Left
   half and right half on a laptop.
3. **A pack carries only its own coach's note** (batting coach on the batting pack, bowling coach on the
   bowling pack), as built.
4. **The A4 scouting reports are in the redesign too**: Baggy green with the cricviz pictures, all four
   kinds. Supersedes the 06-10 line that the reports stay Opta coach documents. The GitHub Pages copy is
   still untouched.
5. **Build order**: the round-2 pack and the navigation (shared bar and menu, crumb clean-up, tile
   switch) first; the report mockup follows once those are live, and the reports are built after it is
   agreed.
7. **The A4 reports become web pages** (Tom, 11-10-2026, later the same day): phone first, two columns
   on a laptop, the packs' card language, a print stylesheet for Ctrl+P. The first mockup covers the
   Test bowling report and the Test batting report (Rabada to right-handers, Markram v right-arm pace);
   ODI and T20 follow the agreed pattern. Reports stay coach documents (no player card links one).
   **Mockup** (11-10): https://claude.ai/artifact/459wknQN5a2NP7XMZbFgRb (private). Tom's calls on it:
   - **One page per player with a scope switch** at the top (All / right-handers / left-handers on a
     bowling report; All / one bowler type on a batting report) that narrows every figure and table.
     Markram's five batting files become one page; Rabada's gains a hand switch. The four narrowed
     files stop being built once the GitHub Pages packs retire.
   - **Sections**: keep the release point, restyled to sit with the cricviz pictures; over and round
     the wicket as cricviz pitch maps, with the heat maps kept as the fallback if they read better;
     keep the play-and-miss grid, restyled; Current form and the ball 1-6 table lose their own
     sections but keep more than a one-line summary.
   - **The planner's shared coaches' notes at the top of each report**, as on the packs.
   - **Round 2 agreed (12-10):** over and round the wicket show the cricviz pitch map with a Density
     toggle beside it (the restyled heat map), as the wheels switch Zones / Spider. **Build go-ahead:**
     the Test bowling and batting reports first, served beside the current ones at a new address for
     Tom's look before Scouting links them; then ODI and T20.
   - **The planner's bowler list stays on the 04-10 figures until the series ends** (Tom, 12-10); the
     regenerated list from the wheel fix is held, not uploaded.
8. **Field plans: all six on Player Packs already hold the coach role** (set on People and access
   10-10): McDonald, Vettori, Wade and Franklin (coaches), Bailey and Dodemaide (national selectors,
   who keep the coach role and its editing, Tom's call). Five have never signed in. Account creation
   keeps no welcome email (Tom).
6. **The planner's bar says Scouting for a coach wherever they came from** (a pack card's pencil
   included), Player Packs for anyone else; the menu is the way between sections. The origin is not
   carried. Deploys run from the build machine on Tom's word, no browser sign-in needed from him.

### Built and live (11-10-2026) — deployed from the build machine, both regions

- **The round-2 pack**: `build_hub_packs.py`, `hub_pack.css`, `hub_pack.js` as decided (two halves,
  the sample in the header, the pencil, the marked coaches' field, the pinned chips, "Hit the stumps"
  with the type's rate inside the value, the back link on every width); `labelSize` in the planner's
  `fields.js`. Rebuilt and uploaded to `/packs/` (34 files). `check_site`: 33 pages, 2,131 links
  clean. `audit_pack_hands`: 0 defects (mixed, wrong, owner, type), but 780 of 817 reels unresolved —
  the untouched Pages bundle gives the same 779 from this laptop, so it is the warehouse's answer here,
  not the pages; rerun on the box before the next publish.
- **The bar and menu**: `cricket_core.webcharts.top_bar` grew the menu button, the panel and
  `MENU_JS`; `BAR_CSS` stands alone so the dressed Opta pages can carry it. The hub answers
  `/menu.json` and inlines the menu on its own pages. `hubstyle.dress` puts the bar on every kind —
  site pages get their column moved from `<body>` to a wrapper so the bar runs full width; reports and
  galleries get it after `<body>`; the planner card is gone. Scouting's index lost its crumb (rebuilt,
  copied into `player_pack_site/coach/`, not yet uploaded). The planner's viewer crumb and the
  "Coaches only" page point at `/packs/`. The tile points at `/packs/index.html`.
- **Live**: coachhub and playerpacks deployed in both regions from the build machine
  (`~/deploy_on_box.py`, its cached admin sign-in; ~1.5 min each), the Scouting index uploaded on
  its own (`mediastore.put_file`, since the Pages bundle on this laptop differs from storage in 158
  other files that are not this session's to publish). Checked live as the test account in both
  regions (`~/check_bar.py` on the box, 18 of 18): the hub's bar and inline menu, `/menu.json`
  answering the packs origin and refusing a foreign one, the bar with the menu on `/packs/`, a
  round-2 pack page, the players' index without the planner card, a report, a gallery, and a
  viewer at Scouting sent to `/packs/`.

### The web reports, Tests (12-10-2026) — live at `coach/<slug>/web/`, linked from Scouting 13-10

**Live 13-10-2026**: the South Africa squad's 23 pages and the index, uploaded to `aus/coach/
south-africa-test-away-2026/web/` (53 new files, nothing else sent). Checked in both regions as the
test account: refused as a viewer, and with the coach role for the check, the index, all 23 pages and
every picture and clip list answer 200 (`check_web.py`, kept on the box).

**Tom's calls, 13-10-2026 (atq):**
1. **Scouting links the web pages in place of the A4 reports, now.** The A4 stays at its address, unlinked.
2. **ODI and T20 get web pages too, starting now**, same layout and scope switch, live unlinked for his look.
3. **The playerpacks gzip-cache fix deploys now**, both regions.
4. **The A4 builders choose the match-up store by series**; the South Africa Test A4s are not re-rendered.
5. **The coach copy inside the Pages bundle moves to a dated snapshot** in `%TEMP%`, so the next Pages
   publish runs.

**Done 13-10:** (1) the three Scouting pages carrying report links rewritten in place to the web pages
(35 links; a full rebuild stopped at an interactive sign-in this laptop cannot give), the web pages' way
back pointed into Scouting, 26 files uploaded, playerpacks restarted; checked live in both regions, no A4
link left. (3) deployed both regions, live checks clean. (4) `report.matchup_stores(fmt)`. (5) moved to
`%TEMP%\pages_coach_snapshot_20261013` (773 files). (2) built, see below.

### The web reports, ODI and T20 (13-10-2026) — South Africa ODI live at `coach/south-africa-odi-away-2026/web/`, unlinked

`report_web.py <slug>` now builds any format; `report_web_wb.py` holds the white-ball bowling page.

- **A white-ball bowler's scope is the phase** (all overs, powerplay, middle, death; 60 balls a phase),
  because `build_odi_profile` / `build_t20_profile` are built around it and do not split by hand. The
  hand is a toggle inside the pictures. Sections: Summary (figures, facts, fingerprint), Phases (with the
  phase percentiles where the norms exist), Length and variations, Match-ups by hand, Where they bowl
  (wicket balls; every ball on and off pace, over and round), Vision.
- **Batters keep the bowler-type scopes**, with the format's words. Two things left off white-ball
  pages: the attack cards (Test deliveries only, as before) and the **batting fingerprint, whose
  reference (`batter_vulnerability_profile.csv`) is Test only** — the A4 ODI batting report prints it
  as "percentile vs Test batters".
- **No picture files**: every ball is drawn as SVG on the all-overs view where a slice has 700 balls
  or fewer, Density everywhere else, so the build runs on the build machine (no browser there).
- **An archived series is read from `squads.json`** (name, format), so the South Africa ODI series,
  out of `series.json`, built as the test case: 9 bowlers, 10 batters, checked live both regions. T20
  ran on the box for one bowler and one batter (no T20 series has a coach view yet). Page sizes before
  compression: ODI up to 644 KB, a T20 bowler 491 KB.
- **The box had no ODI phase norms** (`referencebuilder/data/bowler_phase_profile_odi.csv`, gitignored),
  so the first build's phase percentiles were blank; copied across 13-10 and the bowlers rebuilt. A page
  drops those columns whenever the norms are missing. Copy referencebuilder outputs to the box before a
  white-ball build there.

`report_web.py` (with `report_web.css` and `report_web.js`) writes a page per player into the coach
build: `python report_web.py south-africa-test-away-2026` gives `coach/<slug>/web/bowling_<id>.html`,
`batting_<id>.html`, an `index.html` listing them, and the over/round pictures in `web/pics/`. Coach
only, because it sits under `coach/`. Scouting does not link it yet.

- **Numbers** come from the A4 builders (`profile.build_profile`, `batter_profile.build_batter_profile`
  and report.py's row helpers), so the two never disagree. The words are new: the A4 reads say "he" and
  "his" and some still advise, so the page writes its own lines from the figures.
- **Scope switch**: a pane per scope, all written by the build. Bowling: all batters, right-handers,
  left-handers. Batting: all bowling, then each type our attack carries (right-arm pace, left-arm pace,
  off spin, left-arm orthodox; a type needs 300 balls). `?scope=lhb` opens a scope; the jump strip goes
  to the open scope and hides chips for sections that scope lacks. Career-wide figures inside a hand
  scope (current form, the fingerprint, the crease, the release point) say "all batters".
- **Pictures**: wicket pitch maps and beehives, the batter's dismissal maps and spider are CricViz SVG
  in the page. Over/round maps: the dots are a WebP per hand and angle (every ball is too many dots
  for SVG), Density is `density_svg` (a 10 cm grid, blurred, as a tiny PNG inside the SVG, 9 KB). The
  release point and the play-and-miss grid are drawn in the CricViz flat look. A drawing shared by
  several scopes is defined once (`Defs`), which took Rabada's page from 661 KB to 358 KB.
- **Planner**: notes and fields fetched as the packs do. A bowler's packs are `vs_rhb` / `vs_lhb`; a
  batter's are the bowler-type groups. On all bowling, a type's notes box shows only when written.
- **Match-ups**: the store is chosen by the series (`matchup_store_<opp>.json`). The A4 builders take
  the first store that names the player, and `matchup_store_south_africa.json` (ODI) sorts before
  `_test`, so an A4 Test report built where both exist can show white-ball match-ups. Not changed in
  the A4 builders.
- **Batting uses BPD** (balls per dismissal) where the A4 report has dismissals per 100 balls.
- **Timing** on this laptop: ~50 s a bowler, ~2 min a batter (the attack card's query is most of it).

## Checked, for the record

- Store contents 05-10: `fieldstore.list_fields` / `list_notes` return nothing for every pack of
  `south_africa_away_test`; the coach view's "Coaches' notes — none yet" is the live state.
- The notes in the mockups marked **Example** are illustrative text in a coach's voice, not data.
  Every figure, plan sentence, Respect / Attack / Watch line and field is from the built 04-10 pages
  and `bowler_plans_south_africa_test.json`; the pitch map and wheel are cricviz renders from the
  warehouse (Rabada's 192 wickets to right-handers; Markram's 2,973 balls against right-arm pace).

## T20I packs to parity with the ODI packs (Tom, atq 17-11-2026)

Tom: "bring them up to parity with the ODI packs (i.e. bowling distribution on the opposition
player notes)". Compared on the box on 17-11, the T20I packs lacked five things. His calls:

1. **Expected overs** on every bowler card, in a full 20. Read from their last 20 T20Is. A bowler
   with fewer than 5 T20Is reads their last 20 T20s in any major competition, and the line says
   which. The ODI rule scaled: 4 overs for a bowler averaging 3.2 or more in innings that ran the
   full 20, anyone else their own average.
2. **Sweeps, ramps and False v slower ball**, same as ODI: figures, the Sweeps pane, the reels and
   the Scouting cards, read from all T20 cricket as the card figures are.
3. **Variations reel**: the six T20I bowlers who have one on the ODI cards (Rashid, Curran, Overton,
   Dawson, Jacks, Crocombe) carry the same reels. The ODI file is read, never rewritten.
4. **Thin T20I records** (under 300 T20I balls in the role) read the player's T20 league cricket,
   facts and reels, said first on the card. League reels are starred.
5. **Starting fields**: three per card (Powerplay, Middle overs, Death). His first answer was the
   estimate. Later the same day: "the default field should be the most set field, as that one was
   generally more correct". So each phase starts from Australia's most-set field, and the corrected
   field only where a phase has none. That holds for ODI and T20 from here on, with **no change to
   the current England ODI packs** (`whiteball_fields.CORRECTED_START`). A phase's field sits in the
   phase's own slot, so a saved field still shows.
6. **A previous series' fields and notes are the default** for the same player (Tom, 17-11). Same
   format only: a T20I card starts from the player's last T20I series, an ODI card from their last
   ODI series. Shown, not copied: the card shows them marked "From <series>", nothing is written
   until a coach saves, the old series' record is never changed and no build writes to the store.
   No earlier T20 series holds saved fields, so the England T20I cards get nothing from it yet.

To look at later (Tom, 17-11): some generated fields do not make sense, such as a point and a deep
point on nearly the same angle.

Build status (17-11): items 1 to 5 are live on the T20I packs, Scouting and the planner
(playerprofile `77c81a9` `c22e989` `9812498` `7206100`). 1,638 reels clean, 959 files match storage,
coaches' work 0 lost. Six batters and four bowlers were thin and read all T20 cricket. Seven T20I
bowlers carry Variations (Coles is in the ODI file too).

**Item 6 built 18-11-2026** (playerpacks `b2a323f`, deployed. playerprofile `b7c3605`). Tom's four
further calls (atq 18-11): the most recent series **per item**, so a card can draw on two ·
**coaches only**, the players' packs show nothing carried until a coach saves and publishes · a
carried field **takes the place of** the generated starting field in its slot · build it now.

- `fieldstore.carried(series, pack)` reads, for each seeded slot (Option 1, c2 to c8) and each
  batter's notes, what was last saved for that player in an earlier series of the same format (the
  key's suffix). Earlier is by each series' first save. `zz_*` series never carry. It only reads.
- The planner page draws a carried field as the slot's starting field, with "From England home ODI
  · James Franklin · 09-11-2026" as its first tag, and carried notes with the same line under them.
  Saving is an ordinary first save in this series, and deleting leaves the slot gone here.
- Scouting's cards (`coach_pack.js`, `coach_bowlers.js`, `report_web.js`) ask with `carry=shown`
  and get carried items where a coaches' field goes, tagged "From <series>". They pick this up at a
  series' next coach build. The players' packs (`view=players`) never carry.
- Not carried: a coach's extra fields beyond the seeded slots, private drafts, deleted fields.
- Nothing shows today: no series has an earlier one of its format. Read against the live store, a
  new ODI series would carry 24 fields and 9 batters' notes on right-arm pace, and 8 fields on 3
  bowlers to right-handers.
- **England ODI's c2, c4 and c6 carry onto the phase slots** (Tom, atq 11-12-2026). England ODI's
  cards were seeded with the corrected field in option1/c3/c5 and the most-set one in c2/c4/c6, and
  coaches saved in both. A new ODI card seeds option1/c3/c5 only, so a field saved in c4 ("Middle
  overs") would have carried as an extra option beside the generated Middle overs. Now
  `fieldstore.carried` fills option1 from c2, c3 from c4 and c5 from c6 where the phase slot carries
  nothing of its own (`_ALT_SEEDED`, `_PHASE_OF_ALT`), into ODI series only. Tested on a throwaway
  store: a batter's own option1 wins over his c2, c4 fills c3, c6 fills c5, T20 carry unchanged.
  playerpacks commit of 11-12, live at the next app deploy. England T20 may carry the same layout:
  check before the next T20 series.

## Opposition cards, round 3: the pictures as a switch, clickable balls (draft, 06-12-2026)

**A draft only. Nothing here is built, and Tom pushes it when he is ready.** The draft is
`docs/mockups/opposition_cards_draft3.html` (one page, real balls: Jacob Duffy to left-handers and
Tom Latham against right-arm pace, the field and reel counts placeholders).

Tom's ask: a wagon wheel beside the pitch maps on the opposition bowler cards, the distribution of
balls in each region as well as the dismissals, a switch between the views, and a click on a ball
to watch it. Redrafted with coach notes present and absent in mind, and aligned with the bowling packs.

His calls (first draft, then atq, 06-12-2026):
- **Layout**: the coach note runs the full width of the card under the name. The field is the left
  half, with figures, facts and Vision in the right half. The three pictures (pitch map, beehive,
  wagon wheel) are a full-width row under both halves.
- **One switch for all three pictures**: All balls · Boundaries · Wickets (Dismissals on a batter
  card). A card opens on All balls.
- **Pitch map**: the current picture's length and bands, with the short region split at 12 m:
  Full toss, Yorker, Full, Good, Hard, **Short (10 to 12 m)**, **Bouncer (12 m and shorter)**.
- **Wickets view**: the wheel shows where the catches were taken. Bowled and lbw have no mark and
  the caption counts them.
- **Click a ball**: the first click marks it on all three pictures and shows its details in a box,
  with a Watch this ball button. A ball with no vision is still clickable and the box says
  "No vision for this ball".
- **Several balls can be selected** (Tom, later on 06-12): each click adds or removes a ball, the
  box lists the selection and says which have no vision, one button watches the ones with vision
  together, and a **Clear selection** button empties it.
- **An over or round the wicket filter** beside the view switch (Over and round · Over the wicket ·
  Round the wicket, each with its ball count), on all three pictures and both card types.
- **The phone view is drafted beside the laptop view**: the draft's Screen switch shows the same
  page in a 390 px frame. On a phone the order is note, field, figures, facts, pictures (pitch map
  and beehive side by side, the wheel under them), then Vision.
- **Both card types in one build**: the batter cards in our bowling packs take the same layout,
  switch and clickable balls.
- **Record**: the pictures count the same record as the card's figures, first-class balls included
  where the section reads them, said in the caption. Those balls show as no vision.
- **Stumps**: a wood colour, and a region's figure is drawn on top of the stumps, never under them.

To do, not started:
- **Check every Scouting surface against the Short and Bouncer split** (Tom, 06-12-2026): the plan
  text, facts ("short ball", "Short balls" figure, "False v short ball"), the web reports and the
  A4 builders name lengths from their own bands, and they must agree with the pictures before this
  is built.
- Open points from the draft: a batter with hundreds of boundaries (Latham has 349 against
  right-arm pace) fills the pictures, two catches at one position draw as one mark, and the spin
  packs' Sweeps wheel needs a place in the switch.
### Draft 7, Tom's calls (atq 07-12-2026)

The draft page is `docs/mockups/opposition_cards_draft3.html` (draft 7). Still a draft, nothing built.

- **A period filter** for a player with many balls in a view (Latham has 349 boundaries): Last 2
  years · Last 5 years · All, opening on All so the pictures match the card's figures.
- **Sweeps is a fourth view on a spin pack's batter cards**: All balls · Boundaries · Dismissals ·
  Sweeps. The pitch map and beehive show each sweep, coloured as the Sweeps wheel is now, and the
  wheel shows the sweeps that scored. Each can be clicked.
- **On a phone the view stays on show** and over or round and the period sit behind one Filters
  button that says what is set. Tom: every row of buttons must line up. "Over and round", "Over"
  and "Round" fit on one row, and no mix of centred and left-justified buttons. Each row is one
  control the full width of the card with equal-width buttons.
- **Balls at one spot are one mark with a count.** A click takes every ball there, and the
  selection box lists them.
- **A selection stays until cleared**, through a change of view, angle or period. The box says how
  many selected balls are outside the filters now set.
- Draft data for the spin card: Latham against off spin, 1,895 Test balls, 106 sweeps.
### Draft 8 (Tom, 07-12-2026)

- **A full wagon wheel.** In the All balls view the wheel has its own switch, Runs by area · Every
  scoring shot. Every scoring shot is a line coloured by its runs, and a line can be clicked.
- **Dismissals are coloured by type**: bowled, LBW, caught behind, caught in the cordon, caught in
  the field, stumped, other. The legend lists the types present with their counts. The draft
  splits a catch by where it was taken. The build should read the coded catch position.
### Draft 9 and the wheel audit (Tom, 07-12-2026)

The wheel's second mode is called **Wagon wheel**. Tom: there are two versions of the spider in
use and no reason for more than one, the CricViz one preferred, with its own legend and colours
where needed. What is drawn where today:

| Surface | Runs by area | Every scoring shot | Sweeps |
|---|---|---|---|
| Hub packs, batter card | own SVG, white (`build_hub_packs._zones_svg`) | CricViz picture (`pack_extras`) | own SVG, white (`_sweeps_svg`) |
| Scouting, Spin pack | none | none | own SVG, white (`coach_pack.js sweepsPanel`) |
| Planner cards | deck-style picture (`_zones_png`) | CricViz picture | none |
| Web reports | the packs' zones wheel | CricViz SVG | none |
| A4 reports | plotly (`wagon_wheel_zones`) | none | none |

So one hub card switches between three looks. `cricket_core.cricviz.wagon_wheel` already takes a
colour per line (`colour_of`), a group, a delivery id on every line and a sector heat mode, so it
can draw every one of these. Conclusion: no reason for more than one. Draft 9 draws all four wheel
views (runs by area, wagon wheel, boundaries, sweeps, catches) on the CricViz field with its
colours: 1 to 3 white, four cyan, six purple, wicket red.

### "Vs the short ball" reads too few (07-12-2026)

The figure counts balls in the `Short` band of `cricket_core.charts.LENGTH_ZONES_PACE`, which is
12 m and shorter, and needs 40 of them (`build_overview._MIN_SHORT_BALLS`). Latham has 6,392
tracked pace balls, 61 of them at 12 m+ and 422 at 10 m+. 13 of the 16 New Zealand batters have no
figure against right-arm pace. Reading 10 m and shorter would match the redesign's Short and
Bouncer bands.

## Opposition cards, round 3: Tom's calls to build (atq 08-12-2026)

- **Build and ship now**, before the first Test, the draft 9 cards and the one CricViz-style wagon wheel on every surface.
- **Built as drafted.** The dismissal and wheel colours, the catch split by position and the control row stay as draft 9. The control row is checked on pace and spin cards at laptop and phone width.
- **Screenshots of real cards go to Tom before the upload**, and the upload waits for his OK.
- To do first: every Scouting surface against the Short (10 to 12 m) and Bouncer (12 m+) bands.
- **Held behind a data fix (08-12).** The warehouse renamed `International 1st Class M` to `International First-Class M`, so `cricket_core.config` no longer reads A-team first-class cricket (Foxcroft lost 550 balls against pace in the 07-12 rebuild). The per-ball data for the new cards is built after that is put right.

## Squad order: the coaches order the opposition and tag the likely XI (Tom, atq 08-12-2026)

Tom: order the opposition batters by hand, set once, and have the player packs follow (Nathan Smith eighth above Duffy, Conway second). His calls:

- **Coaches set it in Scouting**, saved in the planner's store as key fielders are, so it has revisions and backups and a change needs no rebuild.
- **Order within Likely XI and within In the squad, and coaches set that tag too.** It starts from the tiers in series.json, which Tom sets before a series. Withdrawn stays a config change.
- **The whole squad, with two orders**: a batting order (their batters on our bowling packs, Bowling plans, the plan summary, the planner) and a separate bowling order (their bowlers on our batting packs, Their bowlers, the planner's bowler side).
- **Players see a change at the next Publish to players.** Scouting shows it at once.
- **Its own tab, Squad order**, first on the series. View only for anyone who is not a coach.

Store: pack `sq`, one row per opposition player, lines `T:xi` or `T:squad`, `B:<batting position>`, `W:<bowling position>`. A player with no row keeps the config tier and the built order, after the players who have one.

## Opposition cards, round 4: one display switch, everything else a filter (draft, 09-12-2026)

Feedback on round 3 once it was live: it was not clear when a picture would be a heat map and
when it would be balls, because the result buttons chose both the balls and the drawing.

Tom's calls (atq 09-12-2026):

- **A Display switch, Balls or Heat map**, for the pitch map, beehive and wheel together. It is the
  only control that changes how they are drawn. A card opens on Balls.
- **Result, over or round and period are filters** and work in either display. The wheel's own
  "Runs by area / Wagon wheel" switch goes: it is the wheel's half of the Display switch.
- **A cell picked in Heat map filters the other pictures** (a pitch map cell, a beehive cell or a
  wheel area), holds when the display is switched to Balls, and carries Watch (newest 40 with
  vision) and Clear.
- **A picked wagon wheel line** is the same line in its own colour, drawn bold. Not black.
- **All filters on one row** on a laptop. **Ramps sit in the first row of figures**, with no row
  of their own. **The reels are two across** on a laptop, one per row on a phone.

State on 09-12: drafted in `hub_cards.js`, `hub_pack.css` and `build_hub_packs.py` (`_ramp_figs`),
shown to Tom on local pages, not built on the box and not live.

### Balls with no ball tracking: Cricket-21, before the India Test series (Tom, atq 09-12-2026)

55 of the 102 New Zealand ball files have tracking on under half their balls and 26 have none
(Fisher, Foxcroft, most of Rae, Duffy and Nathan Smith): first-class balls the warehouse holds
untracked. Cricket-21 has pitch coordinates on roughly half of them and vision on nearly all
(rough name match on Plunket Shield and New Zealand A: Fisher 364 of 692 with coordinates, 692 with
vision. Foxcroft 1,223 of 2,730 and 2,479). CricViz's coder labels are no substitute: a length on
91% of balls, 65% of them "length ball", and a line on 23%, 85% of them "middle stump".

Tom's calls:

- **Same matches only.** Where a match is in both sources the pictures take Cricket-21's copy of
  the same balls. No match is added, so no figure, plan or count on a card moves.
- **First-class vision on the pictures only.** A first-class ball on the pitch map, beehive or
  wheel can be picked and watched, captioned as first-class with its competition. The named reels
  stay on Test footage.
- **Viewing copies in Australia by default, asked per series.**
- **Not for the New Zealand series in play.** Build it and test it before the India Test series.

To build: `build_card_balls.py` reads the first-class rows with Cricket-21's copy where the match
date matches (`c21_source.merge_with_warehouse` is the pattern), the vision gate learns the
first-class clips on a card's ball file, `viewcopies_topup.py` covers them. Start with a per-player
count on the build machine: balls today, tracked today, tracked with Cricket-21.
### Round 4 live, and four more calls (Tom, atq 09-12-2026)

- **Round 4 went live for coaches on 09-12** (`473299d`, then `41c3b71`), every gate clean, coaches'
  fields and notes 0 lost and 0 changed. Clicking was not tested before the upload: Tom checks it
  on the live pages.
- **Sweeps join the first row of figures on a spin card**, as ramps on a pace card, picked from
  two mock-ups. Small print is balls and runs alone. The swatch is the Sweeps filter's colour.
- **Cricket-21 for untracked first-class balls: all of it waits for the India Test series.**
  Nothing changes on the New Zealand cards.
- **A clip with no video stream is drawn as no vision.** `data/dead_clips.json` lists the seven
  found by the conversion, and `build_card_balls.py` reads it. It takes effect at the next build of
  the ball files, which has not been run.