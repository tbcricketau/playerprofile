/* The hub's player packs (build_hub_packs.py). Served by the playerpacks app as /packs/pack.js.

   The cards are written by the build; this script only does what a page cannot know when it is built:
     - the coaches' notes on each card, their fields, and the note to this player at the top, fetched
       from the field planner when the page opens (shared ones only — a coach's private drafts never
       show on a player's pack, even to the coach who wrote them);
     - the field and wheel toggles.
   Nothing on a pack leads to editing, for a coach either (Tom, 10-11-2026): notes and fields are set
   in the planner, and a note box with nothing in it is not shown.

   Fields are drawn by the planner's own code (/static/fields.js, window.FieldPlanner.drawField), so an
   estimated field and a coaches' one share one drawing. */
(function () {
  "use strict";
  const HP = window.HP || {};
  const FP = window.FieldPlanner;
  const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  // view=players: the series as at its last publish, for a coach looking at a pack too (Tom, 10-11-2026)
  const api = p => `/fields/${encodeURIComponent(HP.series)}/api/fields?pack=${encodeURIComponent(p)}&view=players`;
  const state = { cards: null, band: null, kf: null, cfg: null, cfgDone: false, pick: {} };
  // the planner's seeded slots, in order (playerpacks fieldstore.SEED_SLOTS)
  const SLOTS = ["option1", "c2", "c3", "c4", "c5", "c6", "c7", "c8"];

  // ── the wheel: Zones / Spider ────────────────────────────────────────────────────────────
  document.querySelectorAll("[data-switch]").forEach(box => {
    box.querySelectorAll("[data-pane]").forEach(b => b.addEventListener("click", () => {
      box.querySelectorAll("[data-pane]").forEach(x => x.classList.toggle("on", x === b));
      box.querySelectorAll(".pane").forEach((p, i) => { p.hidden = i !== +b.dataset.pane; });
    }));
  });

  // ── fields ───────────────────────────────────────────────────────────────────────────────
  const EST = "Estimated from the data";
  function shared(bid) {
    const st = state.cards || {};
    return (st.saved || []).filter(f => f.batter_id === bid && !f.private);
  }
  function dayFirst(iso) {
    if (!iso) return "";
    const d = new Date(iso.endsWith("Z") ? iso : iso + "Z");
    if (isNaN(d)) return "";
    const p = n => String(n).padStart(2, "0");
    return `${p(d.getDate())}-${p(d.getMonth() + 1)}-${d.getFullYear()}`;
  }
  // a field the coaches set is marked as theirs: on its toggle and under the drawing (11-10-2026)
  const coachOpt = f => ({ name: f.name, plan: f.plan, set: true,
    cap: ["Set by the coaches"].concat(f.phase ? [f.phase] : [], f.tags || [], dayFirst(f.updated_utc) ? [dayFirst(f.updated_utc)] : []).join(" · ") });
  const autoOpt = c => ({ name: c.name, plan: { fielders: c.fielders, arrows: [] }, cap: EST });   // no build-named spare (09-12-2026)

  /* Their bowlers' fields come in categories (new ball, old ball, bouncer…): a coaches' field saved
     in a category replaces the estimate, a category the coaches deleted stays gone, and any other
     field they set follows — the planner's own order. Our bowlers' fields read the same way when
     their estimates were seeded into the planner too (white-ball, 30-10-2026: each carries its
     slot); a Test pack's carry none, so there the coaches' come first, then the estimates.
     A coaches' field saved in a slot that is no longer seeded (the ODI most-set alternatives, taken
     out 10-11-2026) still shows, in its slot's place: hiding it would lose it, as far as a coach can tell. */
  /* The coaches can turn the estimated fields off for the players, their bowlers' and their batters'
     apart (Tom, atq 15-12-2026): two switches on Scouting's Publish to players bar, saved through the
     planner's notes save under the pack `cfg` (player "0", lines "E:bowlers:off" / "E:batters:off"),
     so they arrive with a publish like every note and field. Off: a card shows the coaches' fields
     alone, and no field panel when there are none. */
  function estimatesOff(kind) {
    const saved = ((state.cfg || {}).notes || {})["0"];
    return ((saved && saved.notes) || []).includes(`E:${kind === "bowler" ? "bowlers" : "batters"}:off`);
  }
  function options(box) {
    const all = allOptions(box);
    return estimatesOff(box.dataset.kind) ? all.filter(o => o.set) : all;
  }
  function allOptions(box) {
    const bid = box.dataset.fb, auto = JSON.parse(box.dataset.opts || "[]"), mine = shared(bid);
    if (box.dataset.kind === "bowler" || auto.some(c => c.slot)) {
      const st = state.cards || {};
      const slotOf = f => f.seed || (f.option1 ? "option1" : "");
      const gone = s => s === "option1" ? (st.option1Saved || []).includes(bid) : (st.seededSaved || []).includes(`${bid}|${s}`);
      const rank = s => { const i = SLOTS.indexOf(s); return i < 0 ? SLOTS.length : i; };
      const slots = [...new Set(auto.map(c => c.slot).concat(mine.map(slotOf).filter(Boolean)))]
        .sort((a, b) => rank(a) - rank(b));
      const out = [];
      slots.forEach(s => {
        const got = mine.find(f => slotOf(f) === s), c = auto.find(a => a.slot === s);
        if (got) out.push(coachOpt(got));
        else if (c && !(state.cards && gone(s))) out.push(autoOpt(c));
      });
      return out.concat(mine.filter(f => !slotOf(f)).map(coachOpt));
    }
    const first = mine.filter(f => f.option1).concat(mine.filter(f => !f.option1));
    return first.map(coachOpt).concat(auto.map(autoOpt));
  }

  function drawFields() {
    if (HP.series && window.fetch && !state.cfgDone) return;
    document.querySelectorAll(".fb[data-fb]").forEach(box => {
      const body = box.querySelector(".fbody") || box;
      const opts = options(box);
      let row = box.querySelector(".row");
      if (!row) {                                       // the label, then the toggles beside it
        row = document.createElement("div"); row.className = "row";
        const lbl = box.querySelector(".lbl"); box.insertBefore(row, lbl); row.appendChild(lbl);
      }
      const old = row.querySelector(".tg"); if (old) old.remove();
      // estimates switched off and no coaches' field: no panel, unless key fielders are set under it
      const none = !opts.length && estimatesOff(box.dataset.kind);
      box.dataset.none = none ? "1" : "";
      box.hidden = none && !box.querySelector(".kfl");
      if (none) { body.innerHTML = ""; return; }
      if (!opts.length) { body.innerHTML = '<p class="fnone">No field yet.</p>'; return; }
      const key = box.dataset.fb, i = Math.min(state.pick[key] || 0, opts.length - 1), o = opts[i];
      if (opts.length > 1) {
        const tg = document.createElement("div"); tg.className = "tg";
        tg.innerHTML = opts.map((c, k) => `<button type="button" class="${k === i ? "on" : ""}${c.set ? " set" : ""}" data-k="${k}">${esc(c.name)}</button>`).join("");
        tg.querySelectorAll("button").forEach(b => b.addEventListener("click", () => { state.pick[key] = +b.dataset.k; drawFields(); }));
        row.appendChild(tg);
      }
      body.innerHTML = `<svg viewBox="-1.12 -1.12 2.24 2.24" role="img" aria-label="${esc(o.name)}"></svg><div class="cap${o.set ? " set" : ""}">${esc(o.cap)}</div>`;
      // labels a size up from the planner's: at 340 px wide its .05 is 7 px
      if (FP) FP.drawField(body.querySelector("svg"), o.plan, box.dataset.hand, { labelSize: 0.066 });
      else body.innerHTML = '<p class="fnone">The field could not be drawn.</p>';
    });
  }

  // ── the coaches' notes on each card ──────────────────────────────────────────────────────
  function notesOf(st, bid) {
    const saved = st && st.notes && st.notes[bid];
    const lines = saved ? saved.notes : (st && st.deck && st.deck[bid]);
    return (lines || []).filter(l => String(l).trim());
  }
  // shown only when some are written, to coaches and players alike (Tom, 10-11-2026)
  function drawNotes() {
    document.querySelectorAll("[data-notes]").forEach(el => {
      const lines = notesOf(state.cards, el.dataset.notes);
      el.hidden = !lines.length;
      el.innerHTML = lines.length ? `<div class="t"><b>Coaches' notes</b></div>` + lines.map(l => `<p>${esc(l)}</p>`).join("") : "";
    });
  }

  // ── the note to this player, at the top: shown only when one is written ─────────────────
  function drawBand() {
    const el = document.querySelector(".band-note");
    if (!el) return;
    const st = state.band, saved = st && st.notes && st.notes[HP.pid];
    const lines = ((saved && saved.notes) || []).filter(l => String(l).trim());
    el.hidden = !lines.length;
    el.innerHTML = lines.length ? `<div class="t"><b>${esc(HP.bandTitle)}</b></div>` + lines.map(l => `<p>${esc(l)}</p>`).join("") : "";
  }

  /* The key fielders the coaches picked for a batter against this bowling type (Set Field Plans, the
     notes store's pack `kf_<type>`: "S:3" slips, "K:" key, "O:" out, "P:" spare, Tom atq 09-12-2026),
     as at the last Publish to players. Under that batter's field, and nothing when none are set. */
  function drawKeyFielders() {
    document.querySelectorAll('.fb[data-fb][data-kind="batter"]').forEach(box => {
      const old = box.querySelector(".kfl"); if (old) old.remove();
      const saved = ((state.kf || {}).notes || {})[box.dataset.fb], p = { slips: 0, K: [], O: [], P: [] };
      ((saved && saved.notes) || []).forEach(l => { const m = /^([SKOP]):(.+)$/.exec(String(l)); if (!m) return;
        if (m[1] === "S") p.slips = Math.max(0, Math.min(6, parseInt(m[2], 10) || 0)); else p[m[1]].push(m[2].toLowerCase()); });
      const inn = (p.slips ? [p.slips + (p.slips === 1 ? " slip" : " slips")] : []).concat(p.K).join(", ");
      if (!inn && !p.O.length && !p.P.length) { box.hidden = box.dataset.none === "1"; return; }
      box.hidden = false;
      box.insertAdjacentHTML("beforeend", `<div class="kfl"><div class="lbl">Key fielders</div>`
        + (inn ? `<p>${esc(inn.charAt(0).toUpperCase() + inn.slice(1))}</p>` : "")
        + (p.O.length ? `<p><b>Out</b>${esc(p.O.join(", "))}</p>` : "") + (p.P.length ? `<p><b>Spare</b>${esc(p.P.join(", "))}</p>` : "") + `</div>`);
    });
  }

  // ── load ─────────────────────────────────────────────────────────────────────────────────
  async function load(pack, put) {
    try {
      const r = await fetch(api(pack), { credentials: "same-origin", cache: "no-store" });
      if (r.ok) put(await r.json());
    } catch (e) { /* the page stands without the planner: estimates and no notes */ }
  }

  /* The coaches' squad order (Scouting's Squad order tab), as at the last Publish to players: a
     batting pack lists their bowlers in the bowling order, a bowling pack their batters in the
     batting order, and a player moves between the likely XI and the rest of the squad with their tag. */
  function squadOrder() {
    const SO = window.SquadOrder, boxes = document.querySelectorAll(".opps[data-tier]");
    if (!SO || boxes.length < 2 || !HP.series) return;
    SO.load(HP.series, true).then(st => {
      if (!st.ok || !Object.keys(st.rows).length) return;
      const xi = boxes[0], sq = boxes[1], by = {}, ids = [];
      const idOf = e => String(e.id || "").replace(/^b/, "");
      [[xi, "xi"], [sq, "squad"]].forEach(([box, t]) => Array.from(box.children).forEach(e => { by[idOf(e)] = [e, t]; ids.push(idOf(e)); }));
      SO.sort(st, ids, HP.kind === "bat" ? "bowl" : "bat").forEach(id => {
        const [e, built] = by[id], t = SO.tier(st, id, built);
        (t === "xi" ? xi : sq).appendChild(e);
        if (t !== built) { const nm = e.querySelector(".nm"), chip = nm && nm.querySelector(".chip");
          if (chip) chip.remove();
          if (nm) nm.insertAdjacentHTML("beforeend", t === "xi" ? '<span class="chip xi">XI</span>' : '<span class="chip squad">Squad</span>'); }
      });
      const also = document.getElementById("also");
      sq.hidden = !sq.children.length;
      if (also) also.hidden = sq.hidden;
    });
  }

  // with a planner to ask, the first drawing waits for the switches, so an estimate the coaches
  // turned off never flashes up (the load settles either way, and the page stands without it)
  if (!(HP.series && window.fetch)) drawFields();
  squadOrder();
  if (HP.series && window.fetch) {
    load(HP.cardPack, d => { state.cards = d; }).then(() => { drawNotes(); drawFields(); });
    load(HP.bandPack, d => { state.band = d; }).then(drawBand);
    load("cfg", d => { state.cfg = d; }).then(() => { state.cfgDone = true; drawFields(); });
    if (document.querySelector('.fb[data-fb][data-kind="batter"]')) load("kf_" + HP.cardPack, d => { state.kf = d; }).then(drawKeyFielders);
  }
})();
