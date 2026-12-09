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