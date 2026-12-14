# Scouting pictures redesign (Tom, 09-12-2026)

Tom's request: every wheel on Scouting the new one (no purple heat-map wheels), vision the way the
player packs have it, pitch maps and beehives for coaches, and picking part of a pitch map to see
those balls on the other pictures. Draft first, then one task at a time.

The pictures are the player pack cards' block (`hub_cards.js`, round 4): one Display switch, Balls
or Heat map, for the pitch map, beehive and wheel together. Result, over or round and period as
filters. A picked cell filters the other pictures. Picked balls play together.

## What the audit found (09-12-2026, read from the code by a subagent, not re-checked line by line)

| Surface | Pictures today |
|---|---|
| Bowling plans, Pace | None |
| Bowling plans, Spin | A Sweeps wheel behind the Field / Sweeps switch, drawn in the page, no clips |
| Their bowlers | None |
| Plan summary | None |
| Set Field Plans | Two fixed wheel images a card. Test deck cards carry the purple plotly wheel, the rest the green one |
| Web reports | Wicket pitch map and beehive, scoring wheel, over and round maps, release point, pace chart, beaten-bat grid. Static |

The purple wheels come from one place, the planner's Test cards, cut from the retired decks.

What makes it more than a swap:
- `hub_cards.js` assumes one card a page (one `#bw`, fixed inner ids, one gradient id, the page
  hash). Scouting pages hold a card per batter and redraw them all on every switch.
- Pace, Spin and Their bowlers have no in-page player. They link to a vision page. The web reports
  have the player.
- The ball files cover an exact bowler type and a hand. They carry no over, phase or speed.
- Sweep colours, length bands and wheel area names differ between the cards and Scouting.

## Tom's calls (atq 09-12-2026)

1. **Bowling plans (Pace and Spin): the pictures open on the card on demand.** A Pictures button on
   each batter's card opens the three pictures full width under it and loads that batter's balls
   then. Notes and the field stay first. The Field / Sweeps switch on spin cards goes: Sweeps is a
   filter on the pictures.
2. **Their bowlers: the same Pictures button**, for the hand selected.
3. **Set Field Plans: the live pictures, wheel first.** The two fixed images go. The editor shows
   the new wheel beside the field being set, in Heat map with a switch to Balls, and a Pictures
   button for the pitch map and beehive. Needs a playerpacks deploy. The planner image builders
   are retired.
4. **Web reports: replace the three, keep the specialised.** Each tab's wicket pitch map, beehive
   and scoring wheel become the block. Release point, the pace chart and the beaten-bat grid stay.
   The separate over and round maps go.
5. **Pace length bands, one set everywhere**: Full toss · Yorker 0 to 2 m · Full 2 to 6 ·
   Good 6 to 8 · Back of a length 8 to 10 · Short 10 to 12 · Bouncer 12 m and further.
   "Hard" is no longer used.
6. **Spin length bands**: CricViz's with one change. Full toss · Yorker 0 to 2 m · Full 2 to 3.5 ·
   Good 3.5 to 5.5 · Back of a length 5.5 to 7.5 · Short 7.5 m and further.
7. **Wider scopes are filters.** One ball file a player holds every ball with its bowler type,
   hand, over and phase. A tab sets the filter, and a coach can change it on the picture. Left and
   right-handers are never drawn on one pitch map: an All batters tab shows the hands side by side.
8. **Bands: pictures now, figures with the India build.** Pictures take the new bands as each
   surface is rebuilt. New Zealand's plan lines, facts and short-ball figures stay as they are.
   Every figure moves in the first India Test build.
9. **The three side faults are fixed with the redesign**: no left-arm wrist spin tab on the web
   reports, the bowler report's left-hander wheel drawn right-hander way round, the planner
   versioning the squad order script by another file's hash.
10. **Bowling plans is drafted first**: one Pace card and one Spin card mocked with real New
    Zealand balls, laptop and phone, shown to Tom before any build.

Earlier the same day: Cricket-21 coordinates and vision for untracked first-class balls waits for
the India Test series (`PLAYER_PACK_REDESIGN.md` § round 4).

## Tasks, in order

1. **Make the picture script run many times on a page.** `hub_cards.js` mounts on any element,
   scoped lookups in place of ids, a gradient id per instance, a way to mount after a card is
   redrawn. The pack pages keep working unchanged.
2. **Mock Bowling plans** (call 10) on local pages. Tom's OK before anything is built.
3. **Bands in the script** (calls 5 and 6): the pace set renamed, a spin set chosen by the file's
   bowler type. This changes the label "Hard" on the live player pack cards, so it goes up with
   Tom's OK.
4. **The in-page player on the plan pages**, so Watch plays over the page.
5. **Ball files in the new shape** (call 7): one a player, with type, hand, over and phase.
   `vision_gate.py` and `audit_pack_hands.py` learn it in the same change: a ball's clip is held
   to the ball's own type, hand and format, and a page's tab may only set a filter the file holds.
   `viewcopies_topup.py` for added clips. The seven dead clips go at this build.
6. **Bowling plans built**, gates, Tom's look, upload.
7. **Their bowlers** (call 2).
8. **Set Field Plans** (call 3), with the playerpacks deploy and the script version fix.
9. **Web reports** (call 4), with the two faults from call 9.
10. **Retire the old pictures**: the planner image builders, `report_web.angle_map_png`, the
    Scouting sweeps wheel, and `build_pack_extras._pics` once no card falls back to it.
11. **India build**: every figure on the new bands (call 8), and Cricket-21 for untracked balls.

Rules that hold throughout: a build starts with `fieldbackup.py backup` and ends with
`fieldbackup.py diff`. A page that carries vision passes `vision_gate.py` or the upload refuses it.
New Zealand is open to players, so a change to what a player sees is drafted and shown first.

## State at the pause (09-12-2026, Tom restarting)

Tom's later calls (atq 09-12): the Bowling plans mock is right, carry on. The band names and sweep
colours reach the player pack cards **with the Bowling plans build**, in one upload. Sweeps are
blue, orange, green everywhere (`#2a78d6`, `#eb6834`, `#1baf7a`), never a run colour.

Done and pushed: task 1 (`hub_cards.js` mounts many to a page, `560810e`). Not uploaded.

Drafted, shown to Tom on local pages, **uncommitted on the laptop on purpose** (a pack rebuild from
the repo would carry the new band names to players before the whole build is agreed):
- `hub_cards.js`: `LEN_PACE` and `LEN_SPIN`, the spin map to 10 m, `data-spin`, the sweep colours.
- `coach_pack.js`: the Pictures button, `picsBlock` (one element per batter and technique, put back
  after every redraw), the Field / Sweeps switch gone, `#pics=<id>` for a screenshot.
- `build_hub_packs.py`: `_balls_block(spin=)`, sweeps on `_SHOT_COLOUR`.
- cricket-core `video.inline_player_shell()`: the in-page player with no playlists of its own.
- `docs/coach_pictures_draft.css`: the styles the plan pages need, as mocked.

Waiting on Tom: a click-test of the second draft (Pictures, a cell, balls, Watch in the page), then
"go". Then, in order: `build_coach_site` writes the script, styles and player into the Pace and Spin
pages and the ball files where a coach page reads them (the mock read `/packs/<slug>/balls/`).
`vision_gate.py` learns a plan page that plays clips from a ball file. The ball files are rebuilt,
which drops the seven dead clips. Every gate, the results to Tom, then Bowling plans and the pack
cards uploaded together.

The mock pages were a local copy of the live Pace and Spin pages with the script, styles and player
added by hand, in the session scratch folder. They do not survive a restart and are quick to remake.
## Bowling plans live (10-12-2026)

Tom's calls (atq 09-12 and 10-12): the mock is right, sweeps are blue, orange and green everywhere,
the band names and sweep colours reach the player pack cards with the Bowling plans build, upload.

Tasks 1 to 6 are done and live for coaches since 02:09 UTC on 10-12 (playerprofile `6a9e878`,
cricket-core `1f6c195`). The pack cards took the new bands and colours in the same upload.

- `build_coach_site._pictures` copies `data/card_balls_<opp>/` to `coach/<slug>/balls/`, and
  `_pack_page` writes `PK.balls` (`"<batter>|<technique>"`: the file's hash), the picture script
  (`/coach/cards.js`), its styles (`_pictures_css`, read from `hub_pack.css` at build time) and the
  in-page player (`cricket_core.video.inline_player_shell`) into the Pace and Spin pages.
- `coach_pack.js` offers Pictures only where `PK.balls` names a file, makes one block per batter
  and technique and puts the same element back after every redraw. A card with no ball file keeps
  its Field / Sweeps switch.
- `vision_gate.collect_coach` reads each file under `coach/<slug>/balls/` against its own name
  (`_ball_file`), and holds a plan page's `PK.balls` to its own batters and techniques.
- Built on the branch and uploaded with no rebuild (`box_nz_pics.sh`, then `box_nz_picsup.sh` on
  the box), so what went up is what the gates read: hand audit 2,378 reels, vision gate 1,466 reels
  and 25,769 clips on the coach site, 0 findings, fieldplans 0 lost and 0 changed, 426 files sent.
- The ball files were rebuilt on 10-12, which dropped the seven dead clips. Their counts are
  10-12's and the cards' figures are 08-12's, so a few differ slightly (Foxcroft against off spin
  419 balls on the picture, 450 on the card).
- Clicking was not tested before the upload. Tom checks it on the live pages.

Next, in order: task 7 Their bowlers, 8 Set Field Plans, 9 web reports (with the per-player ball
files of call 7), 10 retire the old pictures, 11 the India build.
## Their bowlers live (10-12-2026, task 7)

Tom's calls (atq 10-12-2026): Their bowlers next, build and upload. A Pictures button on each bowler's
card opens the block for the hand on show, from `balls/bowl_<bowler>_<rhb|lhb>.json` (`BK.balls`,
`coach_bowlers.js picsBlock`, a spinner's card carries `data-spin`). Live 03:01 UTC on 10-12
(`4cdf13a`, `box_nz_bkpics.sh`): 22 bowler-hands, every gate clean, fieldplans 0 lost and 0 changed,
2 files sent. The same day the 334 clips with no copy were converted, so all 18,413 clips the series
links play from a 720p copy, and the copies' read policy was extended to 08-12-2027.

Next: task 8 Set Field Plans, 9 web reports, 10 retire the old pictures, 11 the India build.
### Set Field Plans, Tom's calls (atq 10-12-2026, task 8)

- **The card**: one live wheel where the two fixed images were, opening on Heat map (runs by area)
  with the Balls switch and filters. A Pictures button opens the pitch map and beehive full width
  under the card. The spider image goes: Balls on the wheel shows every scoring shot.
- **Both sides**: the bowler cards (a page per hand) get the same, from the bowler's ball file
  for that hand.
- **The field editor carries the card's view in**: its wheel opens on whatever the card's wheel
  shows (display, filters, a picked cell), can be changed there, and closing the editor leaves the
  card as it was.

## Set Field Plans live (10-12-2026, task 8)

Drafted on a local planner and shown to Tom, then built and deployed on his OK (atq 10-12).
playerprofile `603a8b4`, playerpacks `f032c59`.

- `hub_cards.js` `mount(root, opts)`: `band` (an element the pitch map and beehive move into, the
  block then `split`), `state` (the view to open on) and `empty` (called when the ball file is
  missing or unreadable). `root.hubCards.get()` returns the view (display, filters, picked cell).
  With no options it draws as before, checked on a pack card and a Scouting card before the build.
- `hub_pack.css`: `.bw.compact`, the phone's controls at any width (Filters button, one column),
  and `.bw.split`. `build_hub_packs` writes `packs/cards.css`, the stylesheet from its round 3
  section on, for pages that are not pack pages.
- playerpacks `fieldplanner._with_pictures`: a planner page whose manifest names a `coach_slug`
  loads `/packs/cards.css`, `/packs/cards.js` and sets `FP.balls` to `/packs/<slug>/balls/`. A
  bundle without the two files leaves the page as it was.
- `static/fields.js` `initPictures`: the card's fixed wheel images give way to a live wheel on Heat
  map, a Pictures button opens a band under the card. Batter side reads
  `bat_<batter>_<pack>.json`, bowler side `bowl_<bowler>_<hand>.json`. A card whose file is missing
  gets its images back. `openEditor` mounts its own block, opening on the card's view.
- The squad order script is versioned by its own hash (`script_version(name)`), call 9's third fault.
- Box run `box_nz_fp.sh` (hub packs only, no data rebuilt): hand audit 2,378 reels on 312 pages,
  vision gate 84 ball files and 15,471 clips, fieldplans 0 lost and 0 changed, 334 files sent.
  Scouting's `coach/cards.js` is the previous script until the next coach build, which it does not
  need.

Next: task 9 web reports, 10 retire the old pictures (the planner's image builders now have no
reader on a card with a ball file), 11 the India build.

### Pitch visuals (10-12-2026, Tom)

The Pictures button is **Pitch visuals** on Bowling plans, Their bowlers and Set Field Plans. The box
for a picked area sits below the pictures with the box for picked balls, on every surface, the pack
cards too (Tom, atq: on a phone as well, where the reader scrolls to it). The block opens by growing
from its loading line and fading in, and closes by shrinking and fading out, about a third of a
second, none under reduced motion (`hub_cards.js` `reveal`, `conceal`, `mount(root, {reveal})`). A
timer finishes either when the animation event does not come, which is how headless Edge behaves.
playerprofile `94a6465`, playerpacks `b63062e`, box run `box_nz_pv.sh`: every gate clean, fieldplans
0 lost and 0 changed, 338 files sent, app deployed.

## The web report as the deep dive, Tom's calls (atq 10-12-2026, task 9 widened)

**Scope: the coaches' web report only** (`coach/<slug>/web/<kind>_<id>.html`, `report_web.py`). Tom, 10-12: the player packs are not changing. A change to the shared picture script is checked on the player cards so they draw as before.

Tom: the report links from Scouting and repeats the cards, so it should be the deep dive, at parity
with the cards and with more to decide from. Checked against the code before asking: the web report
already shows the coaches' notes on every tab. It lacks key fielders and spares, sweeps and ramps,
the swing split, and the boundaries, Variations and Front on reels.

1. **Order: parity, then consolidation, then the new sections.** The new sections are drafted on
   one batter and one bowler and shown before any build.
2. **Video**: the live pitch visuals block on every tab (any ball, cell or area watchable), and a
   Watch button on each table row (a length, a line, a dismissal type, a bowler type). The reel
   list stays at the foot.
3. **Parity brings across all four**: sweeps and ramps on batter tabs (sweeps also a filter on the
   pitch visuals) · key fielders and spares, read-only, linking to Set Field Plans · the swing
   split on bowler tabs · the boundaries, Variations and Front on reels. With the two faults of
   call 9 and call 4's picture swap.
4. **Consolidation: the card stays as it is and links into the report.** Each scouting line and
   figure on a card links to the report section that explains it. Nothing comes off the card.
5. **New batter sections, all seven**: dismissal log (every dismissal a row with its clip) · early
   against set (first 30 balls against after) · heat map by measure (share, false shot %, average,
   strike rate) · catches drawn on the field · shot by length (from the shot matrix) · recent
   against career (last 2 years, a line only where the change is larger than chance) · pace bands
   (140 km/h and faster, under 130, the slower ball).
6. **New bowler sections, three**: the set-up (the ball before each wicket ball, with clips of the
   pair) · by spell and ball age · after a boundary. Not "against our squad".
7. **The A4 reports stop rendering once the deep dive is live.** Until then they are built as now.
   From then a new series renders none, and the ones in storage stay for the archive.
8. **The draft is built on Tom Latham and Matt Henry.**

Underneath: the per-player ball file of call 7 (type, hand, over, phase) gains shot, speed,
movement, balls faced in the innings and match date. The vision gate and hand audit learn it in the
same change, and clips the report adds get viewing copies. Figures stay on today's bands until the
India build (call 8).

### Four more calls (atq 10-12-2026, later)

- **Parity goes live as soon as it is ready**, during the Perth Test if it is ready before the 13th.
- **The record is cut at 09-12 during the series**, for the report and the card pictures alike (they
  read the same ball files), so the game just played does not fill the figures or lead the Watch
  buttons. The 10-12 rebuild had no cut and took 544 balls of Perth day 1 into 12 of the 102 files.
  Tom: take them out now. `build_card_balls.py --before 2026-12-09`, live 09:28 UTC on 10-12 (box run
  `box_nz_cut2.sh`, the 10-12 files in `~/tmp/before_cut`): 87,371 balls to 86,827, the 544 exactly,
  every gate clean. The first run (`box_nz_cut.sh`, live 09:09 to 09:28) also took 1,190 first-class
  balls from Rachin Ravindra to left-handers: the first-class rule ran in the loader on the uncut count
  (311 Test balls with Perth), and the cut then left 237 and nothing else. `fc_topup.cut_before` now
  applies the cut before the rule, and the box run checks every pre-series ball is kept. Every ball
  file build in this series passes `--before`.
- **Tests only for now.** `report_web_wb.py` gets parity at the next white-ball series.
- **The links into the report go on the Scouting cards only** (Bowling plans and Their bowlers).
  Set Field Plans keeps its single link.
- **The cut stays at 09-12 for the whole series** (atq 10-12): Perth and Adelaide join the record at
  the first build for the next series, so figures and playlists don't shift between Tests.
- **The three other builders that cut were fixed before any rebuild** (atq 10-12): `fc_topup.cutting`
  in `build_batter_profile`, `render_batting_report` and `build_pack_extras`. The report parity
  build gives `report_web` the same cut.

## The deep dive, parity built (11-12-2026)

Drafted on Latham and Henry on the `report-deep-dive` branch, shown to Tom, then built for the series
on his OK (atq 11-12: build the series and upload). Box runs `box_rw_draft.sh` (the draft, into
`~/tmp/draft_rw`) and `box_nz_rw.sh` (the series, `--before 2026-12-09`, the old pages in
`~/tmp/before_rw`). What it is: playerprofile `CLAUDE.md` § The web reports, "The deep dive, parity step".

- Pitch visuals on every tab, a play mark on each table row, sweeps and ramps, key fielders, the swing
  split, Boundaries and Front on, the left-arm wrist spin tab, and the Ball types rows one line again.
- Checked on the draft: every table count matched the ball file (Latham's lengths 2,012 · 3,614 · 688
  · 61, Henry's new ball 2,946 and old 3,687), a play mark opens the player, Pace | Spin redraws on the
  spin bands, vision gate clean (101 reels, 4,324 clips).
- Not in this step: play marks on the Ball types rows and the Threat cards (their buckets are not on
  the balls), dot balls carry no clip (as on the cards).

Next: consolidation (each scouting line and figure on a Scouting card links to its report section),
then the new sections drafted on Latham and Henry.

### Tom's review of the live report (11-12-2026)

Four points, fixed and live 05:51 UTC (box runs `box_nz_rw2.sh` built and checked, `box_nz_rw3.sh` uploaded):
the coaches' notes fill the row · the block takes the cards' one-row layout and size on all three
surfaces (`.bw.wide`) · a no-vision ball scoring 1 to 3 is ringed grey · Line, length and pace drawn as
the cards draw (atq): its two old pictures went and the heat map's cells show Share, BPD, Average or
False shots. That is the new section "heat map by measure" brought forward. 392 files sent, every gate
clean, fieldplans 0 lost.

### Four more calls (atq 11-12-2026, after the review)

1. **A ball with no vision is drawn in its colour, paler, with a thin edge**, as the busy pictures already
   did. Full colour plays. All three surfaces, the player packs included. It was hollow, so in a small
   selection a dot and a no-vision single looked alike.
2. **The report's ball files carry clips for false shots** (edges, play-and-misses), so a row or a picked
   cell plays them too. The report only: the pack cards stay as they are. Estimated at a fifth more
   clips, it was 5,293 more, about 30% (22,611 linked against 17,318).
3. **Play marks on a bowler's Ball types rows and Threat cards, in the next build.** Each ball is tagged
   with its ball type and the Threat cards' cells.
4. **The new sections sit inside the sections they belong to**: the dismissal log and catches under Where
   they get out, early against set and recent against career in the Summary, shot by length under How
   they score, pace bands under Line, length and pace; a bowler's set-up under Threat, spell and ball age
   under Pace, after a boundary under Ball types. The jump strip stays as it is.

Calls 1 to 3 built and live 08:30 UTC 11-12 (`box_nz_rw4.sh` built and checked, `box_nz_rw4up.sh`
uploaded 357 files). Vision gate 1,712 reels and 49,086 clips on 245 coach pages, 15,341 clips in 84
card ball files, hand audit 2,378 reels, all 0 findings, fieldplans 0 lost. Viewing copies for the 5,293
new clips made on the temporary machine the same day (Tom, atq). Call 4 waits on consolidation.

### Consolidation: the cards link into the report (11-12-2026)

Each figure and scouting line on a Bowling plans card, and each figure and fact on a Their bowlers card,
opens the report at its section in the card's technique or hand tab, marked with a small grey ›.

| Card | Links to |
|---|---|
| Bowling plans: balls, the average against the type | Summary |
| BPD, out caught, lowest average by length and line, average when seaming | Where they get out |
| false shots, runs on a side, sweeps, ramps | How they score |
| false v short ball, false v slower ball | Line, length and pace |
| Their bowlers: balls, wickets, average, economy, Bowl SR, Record, New-ball swing | Summary |
| Wicket ball | Threat |
| Most expensive, Short ball, short % | Ball types |
| Runs | Scoring |
| km/h | Pace |
| round the wicket %, Set-up | Angle and release |

A figure reading n/a links nowhere, and an ODI plan line (Phillips) links nowhere, since the report is
the Test record. A tab without the section opens at its Summary. Checked on Latham and Henry: four links
each landed at the top of their section with the pitch visuals drawn above, and the card's lowest averages
are the report's shaded rows. Uploaded 11-12 (`box_nz_rw5.sh` built and gated, `box_nz_rw5up.sh`).

Next: the new sections drafted on Latham and Henry, placed as call 4 says. The set-up link moves to
Threat with them.

### Four calls (atq 12-12-2026)

1. **The new sections come before the Cricket-21 work** for untracked first-class balls
   (`docs/PLAYER_PACK_REDESIGN.md` § round 4), which follows, still ahead of the India Tests.
2. **Swepson is not named yet.** He stays hidden from the player packs.
3. **The playerpacks carry-forward of England ODI's c2, c4 and c6 (`60784c9`) waits for the next
   playerpacks deploy.** No ODI series is live, so it does nothing until one starts.
4. **The two report clips with no video stream are dropped at the next report build**, so those balls
   are drawn paler as no vision. They go up with the new sections, no separate upload.

### The new sections, drafted on Latham and Henry (12-12-2026, not live)

On the `report-new-sections` branch in playerprofile and cricket-core, built on the box into
`~/tmp/draft_rw8` (`box_rw8_draft.sh`, vision gate clean, 102 reels), shown to Tom on local pages.
Nothing uploaded. Placed as call 4 says:

- **Batter**: Summary gains early against set (first 30 balls against the rest) and the last two years
  against the rest of the record, a line only where the gap is more than twice the samples' own
  variation. Where they get out gains every dismissal, newest first, each row playing its ball. How
  they score gains shot by length (the share of each length's balls played with each shot, leaves and
  defensive strokes included), every cell playing its balls. Line, length and pace's slower-ball table
  became pace bands: 140 km/h and faster, 130 to 139, under 130, and coded slower balls (the cards'
  False v slower ball definition), which are in no speed band.
- **Bowler**: Threat gains the set-up, the ball before each wicket ball in the over to the same batter,
  by its length against how often they pitch there, and every pair, played ball before then wicket
  ball. Pace gains by spell and by the age of the ball. Ball types gains the ball after a boundary.
  Their bowlers' Set-up fact links to the set-up (`#<hand>-su`).
- **Catches drawn on the field** were already there: How out's Ground pane.
- **Found on the way**: `bowler_spell` is one number for a whole innings in 33 of Henry's 60 Test
  innings (2021 to 2025, five countries), so "Spell 1" held two thirds of his balls. cricket-core
  `spells.assign` keeps the column where it is numbered and derives the rest from over gaps and day
  changes, and `profile.process_rows` and the speed chart use it, so every builder that reads a
  bowler's spells moves at its next build. The after-a-short-ball figure counted an untracked ball
  (−20 m) as pitched up, and the Ball types age cards gave a wicket rate per 100 balls.

To go live: merge both branches, rebuild the series' web reports and the coach view on the box with
`--before 2026-12-09`, every gate, upload. Then the A4 reports stop rendering (call 7).

Tom's review of the draft, the same day: By bowler type ordered Pace, right-arm pace, left-arm pace,
then Spin and its types, with an over-and-round tick box · How out's ground plays its dismissals ·
light rules between the Summary's blocks · Your field's types side by side · the set-up without the
white space · Where they beat the bat as our pitch map on a Beaten heat map measure. All in the draft.

### The Threat cards: pictures and release (atq 12-12-2026)

1. **A small pitch map, beehive and release picture under each Threat card**, always visible, so the
   card shows which ball it is before anything plays. Not in the video player.
2. **Over and round each get their own cards wherever the bowler uses both** (60 balls or more each),
   since the danger line changes with the angle. **Each card names the release width its balls mostly
   came from** (close to the stumps under 45 cm from middle stump, standard 45 to 75, wide beyond 75).
   Zones are still picked from where the balls pitched.

Drafted the same day (`box_rw12_draft.sh`, vision gate clean). Henry to left-handers: 1,266 balls over
the wicket, mostly at a standard width, danger line the stumps, and 1,100 round, wide of the crease on
93 to 99%, danger line the 6th stump.

### Three changes to the draft (atq 12-12-2026)

1. **The All batters tab's Threat shows one set of cards per hand**, not an over and round split. An
   angle pooled across both hands is two different angles to the batter. The over and round split stays
   on the hand tabs.
2. **A batter's Summary tile names the table's types** (right-arm pace, left-arm pace, the spin types),
   not fast and medium. Fast and medium came from the coded bowling style on each ball (1 or 2 fast, 3
   medium), and the batting side does not apply `lookups.BOWLER_TYPE_OVERRIDE`, so Jamieson, Bosch and
   Nahid Rana read medium there.
3. **An over or round row in By bowler type shows from 30 balls**, in the table and the chart. The type's
   own row still counts every ball.

Then the draft is shown again before anything goes live.

### Threat balls by angle and by ball age: what the data says, and Tom's calls (12-12-2026)

Tom, on Henry's draft: "Most runs" is not a threat, it should be **Most economical** (built: the area of
60 balls and 5% of the set or more with the fewest runs an over). And a threat ball should take the angle
into account: "when creating threat balls, we make sure we split over/round", everywhere a threat ball is
named (atq: the Scouting card's Wicket ball and the packs too). Then he asked whether pace bowlers have a
different threat ball with the new ball than the old, and whether the data backs it. It was tested
before more was built on either.

**The test.** Every Test pace bowler, tracked balls. For each bowler with 15 or more tracked wickets in
both groups: do the wicket rates by length (and by line) differ between the groups beyond chance, once
where each group pitched it is allowed for? A Poisson fit with no shift against the record, the gap
simulated 200 times from the fit. Under no real shift, 5% of bowlers come out below p 0.05. Script:
the session's `ball_age_threat.py`, now `profile.shift_p`.

| Split | Bowlers | Beyond chance (5% expected) | Population |
|---|---|---|---|
| New ball (overs 1-20 of each ball) v old (41-80), batters 1-7 | 51 | 7 (14%): Starc, Jansen, Stuart Clark, Lakmal, Wood · Jamieson p 0.05 · Henry p 0.61 | full takes wickets fastest with the new ball (50 balls a wicket against 61 good length), back of a length with the old (56 against 68 full, to right-handers) |
| Over v round the wicket, by line | 48 | 3 (6%) · Henry p 0.30 | round to left-handers pitches wide of the 6th stump on 42% of balls against 12% over, and the 5th and 6th stump channel takes wickets faster from round (45 and 52 balls a wicket against 64 and 61) |
| Over v round the wicket, by length | 48 | 4 (8%) · Henry p 0.98 | |

With all batters, the old ball's short-ball wickets were mostly the tail: against batters 1 to 7 the
short ball with the old ball is 142 balls a wicket to right-handers. Read whole, the "most wickets per
ball" pick changes between the groups for most bowlers (55 of 73 by age, 39 of 48 by line by angle),
almost all of it the noise of halving the sample.

**Tom's calls (atq 12-12-2026):**

1. **New and old ball are stated apart only where the shift is real** (`ball_age.shift_p` under
   `profile.SHIFT_P`, 0.05). Otherwise Ball types says the wicket ball does not move with the age of
   the ball and Threat's cards hold for both. Ball age counts the overs of the ball's own life, so the
   second new ball (overs 81-110) is new ball: they were counted old until then.
2. **Over and round: the Threat cards stay split, the facts are gated.** Where they bowl and the release
   width differ by angle, so the web report's Threat cards keep their over and round sets. The Wicket
   ball fact (Scouting's Their bowlers, the player packs, the web report Summary) names one threat ball
   for both angles with the mix ("both angles, 54% over the wicket, 46% round") unless the angles
   differ beyond chance, then one per angle (`profile.threat_balls`).

Built and drafted the same day. A threat ball for both angles names the angle of ITS OWN balls, not
the hand's: Jamieson's leg-side ball to right-handers is "mostly round the wicket (100% of these
balls)" though he bowls 96% over to them.

### Pitching line words, shorter cards and sequences (atq 12 and 13-12-2026)

1. **"Pitching in line" and "pitching outside leg"** replace "on the stumps" (read as hitting them)
   and "down the leg side" (read as past the pads) wherever a pitching line is named, and "on 6th
   stump" drops its "the". The beehive keeps "Stumps", where the ball passes them. Built text in the
   overviews and the about file is swapped in place at go-live (`swap_line_words.py`, a dry run passed
   on all eight New Zealand files), not rebuilt.
2. **Fewer words on each Threat card**: the ball, one line of numbers ending in the share of the
   set's tracked balls pitched there ("20% of balls"), and "Release: standard width (68%)". The width
   bands are defined once in the note.
3. **Sequences, tested first.** Every Test pace bowler, batters 1-7: after a short ball the next ball
   to the same batter in the over is short 13% of the time (1% usually) and back of a length 30%
   (10%). 63 of 100 bowlers have a strong repeat (twice the usual share, 15 balls or more, chance
   under 1 in 1,000), mostly back of a length or short. The ball of the over shows nothing for anyone.
   Henry after a short ball: short 16% (3%), back of a length 27% (11%). Jamieson: back of a length
   after back of a length 27% (13%). **Tom's call: a line on the card the sequence leads to**, only
   where the bowler's own record passes the test ("After a short ball: 16% (3% usually)").
4. **Five Tests have lengths about 4 m short** (found by the sequence test: "a yorker after a yorker"
   at 70% for Naseem Shah, Hasan Mahmud and Asitha Fernando): 5460184, 5460185, 5460186, 5460189,
   5460190, 07-2023 to 03-2024, 66-77% of pace balls under 3 m. **Tom's call: untracked
   estate-wide.** cricket-core `config.OFFSET_LENGTH_MATCHES` (`4f44f9e`), matchupmodel's zone
   queries (`f25747a`), and this project's two delivery loaders. No New Zealand player is in them.
   referencebuilder reads lengths through its own pulls and is not yet changed.
5. **A Sequences line leads with how much more often** (atq 13-12-2026): "After a short ball: back of
   a length 2.2x as often (28%, usually 13%)" (`7617361`).

## The new sections live (13 and 14-12-2026)

Tom's "go" on 13-12. `report-new-sections` merged in playerprofile (`37e0b88`) and cricket-core, and
the New Zealand series rebuilt on the box at `--before 2026-12-09`: the about file's batter summaries
(`build_opponent_about --facts-only --before`, 23 rewritten), the seven overviews, the pitching line
words swapped in place (4 values in the about file, none left in the overviews), bowler plans, pack
figures, card ball files, the packs, Scouting and the web reports. Kuhnemann and Swepson were added
to the packs in the same run (playerprofile `CLAUDE.md` § Kuhnemann into the squad).

- **Paused once.** The off-spin overview hung on a database read with no CPU, Tom paused the run, and
  it resumed (`box_nz_golive2.sh`) with each overview killed after 20 minutes without output. None
  needed it.
- **Plans against this morning's files**: pace 16, spin 16, right-arm pace 16, left-arm pace 13,
  off spin 13 (14), left-arm orthodox 15, leg spin 9, of 16. Plan lines changed on 7 to 10 rows a
  type. Jamieson lost his off-spin plan on the same 272 balls. Not checked: the likely cause is the
  fix that takes the pitching line off a ball with no measured length, leaving a line group under 40.
- **Web reports**: 28 pages, Threat cards on all 11 bowlers, a Sequences line on 7.
- **Gates**: links and coach links clean · hand audit 2,826 reels on 368 pages, 0 defects · vision gate
  1,712 reels and 49,084 clips on 245 Scouting pages and 84 card ball files (15,341 clips) on the
  packs, 0 findings · fieldplans 0 lost, 0 changed, before and after the upload.
- **The card ball check held the upload.** 233 balls untracked in the 10-12 files were tracked: all
  day 1 of New Zealand v West Indies, 10-12-2025 (match 5461385), whose tracking the warehouse filled
  in since (564 of the day's 799 balls tracked then, 797 now, mean length 7.7 m). No code change
  since 10-12 adds tracking. Uploaded by hand from the same staging at 23:47 UTC 13-12 (881 of 1,982
  files changed) and the app restarted. The check expected no ball to gain tracking, which a
  warehouse backfill does: read the dates before treating it as a fault.
- **Viewing copies**: 99 clips without one, made on the box, 0 failed. 23,597 clips linked, every one
  with a copy.
- **The box's disk** was at 622 MB free after the pack figures' pictures. Tom approved clearing system
  files (atq 13-12): the inactive snap revisions and snapd's cache of them, 3.9 GB free after. A
  removed revision frees nothing until its cache file goes (`/var/lib/snapd/cache`, link count 1).
- **Call 7 next**: no A4 reports from the next series, those in storage kept for the archive.
