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
  const state = { cards: null, band: null, kf: null, cfg: null, cfgDone: false, mine: null, pick: {} };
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
    return (estimatesOff(box.dataset.kind) ? all.filter(o => o.set) : all).concat(mineFor(box.dataset.fb).map(mineOpt));
  }

  /* A player's own fields (Tom, atq 15-12-2026). Players share one login, so a field belongs to the
     pack it was made on: it is filed under `pl_<this pack's player>_<the card's pack>` and shows on
     this pack alone, after the coaches' fields and the estimates, marked as the player's. A player
     adds, changes and removes their own. The coaches' fields and the estimates cannot be changed
     from a pack: the server takes a player's write for a players' pack and nothing else. Read as
     they stand, with no publish. A coach looking at a pack sees them and gets no buttons. */
  const myPack = () => `pl_${HP.pid}_${HP.cardPack}`;
  const mineFor = bid => (((state.mine || {}).saved) || []).filter(f => f.batter_id === bid);
  const mineOpt = f => ({ name: f.name, plan: f.plan, mine: f,
    cap: ["Your own field"].concat(dayFirst(f.updated_utc) ? [dayFirst(f.updated_utc)] : []).join(" · ") });
  /* The buttons show once the coaches switch them on for the series (the Publish to players bar,
     the settings line "P:own:on", arriving with a publish like the estimates switches), off to
     start. Before that, `?own=1` on a pack page shows them to whoever holds the link, for the rest
     of that browser session, so the editor can be tried on a phone first (Tom, atq 15-12-2026).
     A field already made always shows. The server's rule does not depend on the switch. */
  const TRIAL = (() => { try {
    if (new URLSearchParams(location.search).get("own") === "1") sessionStorage.setItem("pfeTrial", "1");
    return sessionStorage.getItem("pfeTrial") === "1"; } catch (e) { return false; } })();
  const ownOn = () => { const saved = ((state.cfg || {}).notes || {})["0"]; return ((saved && saved.notes) || []).includes("P:own:on"); };
  const canAdd = () => !!(state.mine && !state.mine.canEdit && HP.pid && HP.cardPack && (TRIAL || ownOn()));
  const BLANK = [[162, .3], [143, .34], [105, .52], [55, .5], [24, .5], [-24, .5], [-58, .5], [-145, .5], [150, .5]]
    .map(([angle, radius]) => ({ angle, radius }));
  const clone = o => JSON.parse(JSON.stringify(o));
  const newId = () => (window.crypto && crypto.randomUUID) ? crypto.randomUUID() : "";
  async function post(action, body) {
    try {
      const r = await fetch(`/fields/${encodeURIComponent(HP.series)}/api/${action}`, { method: "POST", credentials: "same-origin",
        headers: { "Content-Type": "application/json", "X-Requested-With": "fieldplanner" },
        body: JSON.stringify(Object.assign({ pack: myPack(), by: HP.name || HP.first || "" }, body)) });
      return { status: r.status, data: await r.json().catch(() => ({})) };
    } catch (e) { return { status: 0, data: { error: "Could not reach the app. Check the connection and try again." } }; }
  }
  const loadMine = () => load(myPack(), d => { state.mine = d; }, true);

  let ed = null;
  function myCss() {
    if (document.getElementById("pfe-css")) return;
    const st = document.createElement("style");
    st.id = "pfe-css";
    st.textContent = ".pfe{position:fixed;inset:0;z-index:60;background:rgba(10,30,20,.55);display:flex;align-items:flex-start;justify-content:center;overflow:auto;padding:12px}"
      + ".pfe[hidden]{display:none}.pfe .bx{background:#fff;border-radius:8px;padding:14px;width:100%;max-width:460px;display:flex;flex-direction:column;gap:10px}"
      + ".pfe h2{margin:0;font-size:18px}.pfe label{font-size:13px;font-weight:600;display:block;margin-bottom:3px}"
      + ".pfe input{width:100%;box-sizing:border-box;font:16px inherit;padding:7px 9px;border:1px solid #c9d3cd;border-radius:4px}"
      + ".pfe svg{width:100%;aspect-ratio:1;display:block;touch-action:none;user-select:none;-webkit-user-select:none}"
      + ".pfe .hint,.pfe .laws{margin:0;font-size:13px;color:#5a6b62}.pfe .laws{color:#a3261c}.pfe .m{margin:0;font-size:14px;color:#a3261c}"
      + ".pfe .rw{display:flex;gap:8px;flex-wrap:wrap}.pfe .rw .sp{flex:1}"
      + ".hp .pfe button,.hp .myf button{font:600 14px inherit;letter-spacing:0;text-transform:none;border-radius:4px;padding:7px 14px;cursor:pointer;border:1px solid #0d5b3b;background:#0d5b3b;color:#fff}"
      + ".hp .pfe button.gh,.hp .myf button.gh{background:#fff;color:#0d5b3b}.hp .pfe button.dg,.hp .myf button.dg{background:#fff;color:#a3261c;border-color:#a3261c}"
      + ".hp .pfe button[disabled]{opacity:.55;cursor:default}"
      + ".myf{display:flex;gap:8px;flex-wrap:wrap;justify-content:center;margin-top:4px}"
      + ".hp .tg button.mine::before{content:'';display:inline-block;width:7px;height:7px;border-radius:50%;background:#1f6fb5;margin-right:5px;vertical-align:middle}";
    document.head.appendChild(st);
  }
  function editorBox() {
    let d = document.querySelector(".pfe");
    if (d) return d;
    myCss();
    d = document.createElement("div"); d.className = "pfe hp"; d.hidden = true;
    d.innerHTML = `<div class="bx" role="dialog" aria-modal="true" aria-label="Your own field">
      <h2></h2>
      <div><label for="pfe-name">Name</label><input id="pfe-name" type="text" maxlength="60" autocomplete="off"></div>
      <p class="hint">Drag a fielder to move them. The name follows the position.</p>
      <svg viewBox="-1.12 -1.12 2.24 2.24" aria-label="Field being edited"></svg>
      <p class="laws" hidden></p><p class="m" hidden></p>
      <div class="rw"><button type="button" class="dg" data-a="remove">Remove</button><span class="sp"></span>
        <button type="button" class="gh" data-a="cancel">Cancel</button><button type="button" data-a="save">Save</button></div></div>`;
    document.body.appendChild(d);
    d.querySelector('[data-a="cancel"]').addEventListener("click", closeEditor);
    d.querySelector('[data-a="save"]').addEventListener("click", saveMine);
    d.querySelector('[data-a="remove"]').addEventListener("click", () => removeMine(ed.box, ed.field));
    return d;
  }
  function say(t) { const m = editorBox().querySelector(".m"); m.textContent = t || ""; m.hidden = !t; }
  function drawEditor(active) {
    const d = editorBox(), svg = d.querySelector("svg");
    const c = FP.drawField(svg, ed.plan, ed.box.dataset.hand, { active, labelSize: 0.06, onFielder: (e, i) => drag(e, i) });
    const law = d.querySelector(".laws"); law.textContent = (c && c.text) || ""; law.hidden = !(c && c.illegal);
  }
  function drag(e, i) {
    const svg = editorBox().querySelector("svg"), lhb = (ed.box.dataset.hand || "").toUpperCase() === "LHB";
    e.preventDefault(); e.stopPropagation();
    svg.setPointerCapture(e.pointerId);
    const move = ev => {
      const p = svg.createSVGPoint(); p.x = ev.clientX; p.y = ev.clientY;
      const q = p.matrixTransform(svg.getScreenCTM().inverse()), at = FP.fromXY(q.x, q.y, lhb);
      ed.plan.fielders[i] = { angle: Math.round(at.angle * 10) / 10, radius: Math.round(Math.min(Math.max(at.radius, 0.03), 1) * 1000) / 1000 };
      drawEditor(i);
    };
    const up = () => { ["pointermove", "pointerup", "pointercancel"].forEach((n, k) => svg.removeEventListener(n, k ? up : move)); drawEditor(); };
    svg.addEventListener("pointermove", move); svg.addEventListener("pointerup", up); svg.addEventListener("pointercancel", up);
  }
  // a new field starts as a copy of the one on show (the fielders alone), or a standard field
  function openEditor(box, field) {
    if (!FP || !FP.fromXY) return;
    const shown = options(box)[Math.min(state.pick[box.dataset.fb] || 0, Math.max(0, options(box).length - 1))];
    const from = field ? field.plan : (shown && shown.plan);
    const fielders = from && (from.fielders || []).length === 9 ? clone(from.fielders) : clone(BLANK);
    ed = { box, field: field || null, plan: { fielders, arrows: [] }, newId: newId() };
    const d = editorBox(), n = mineFor(box.dataset.fb).length;
    d.querySelector("h2").textContent = field ? "Change your field" : "Your own field";
    d.querySelector("#pfe-name").value = field ? field.name : `My field${n ? " " + (n + 1) : ""}`;
    d.querySelector('[data-a="remove"]').hidden = !field;
    say(""); d.hidden = false; document.body.style.overflow = "hidden";
    drawEditor();
  }
  function closeEditor() { const d = document.querySelector(".pfe"); if (d) d.hidden = true; document.body.style.overflow = ""; ed = null; }
  async function saveMine() {
    const d = editorBox(), name = d.querySelector("#pfe-name").value.trim(), btn = d.querySelector('[data-a="save"]');
    if (!name) { say("Give the field a name."); return; }
    const body = { batter_id: ed.box.dataset.fb, name, plan: ed.plan };
    if (ed.field) { body.field_id = ed.field.field_id; body.version = ed.field.version; } else body.new_id = ed.newId;
    btn.disabled = true; say("");
    const r = await post("save", body);
    btn.disabled = false;
    if (r.status === 200) {
      const box = ed.box, id = r.data.field_id;
      closeEditor();
      await loadMine();
      const k = options(box).findIndex(o => o.mine && o.mine.field_id === id);
      if (k >= 0) state.pick[box.dataset.fb] = k;
      drawFields();
      return;
    }
    say(r.status === 409 ? "This field was changed or removed since you opened it. Cancel and open it again."
      : (r.data.error || `Could not save (${r.status}).`));
  }
  async function removeMine(box, field) {
    if (!field || !window.confirm(`Remove "${field.name}"?`)) return;
    const r = await post("delete", { field_id: field.field_id, version: field.version });
    if (r.status !== 200 && r.status !== 409) { window.alert(r.data.error || `Could not remove (${r.status}).`); return; }
    closeEditor();
    state.pick[box.dataset.fb] = 0;
    await loadMine();
    drawFields();
  }
  // under the field: Add your own, and on one of the player's own, Change and Remove
  function myButtons(box, o) {
    const old = box.querySelector(".myf"); if (old) old.remove();
    if (!canAdd() || !FP || !FP.fromXY) return;
    const row = document.createElement("div"); row.className = "myf";
    row.innerHTML = (o && o.mine ? '<button type="button" class="gh" data-a="edit">Change</button><button type="button" class="dg" data-a="remove">Remove</button>' : "")
      + '<button type="button" class="gh" data-a="add">Add your own field</button>';
    const fb = box.querySelector(".fbody");
    if (fb) fb.insertAdjacentElement("afterend", row); else box.appendChild(row);
    row.querySelector('[data-a="add"]').addEventListener("click", () => openEditor(box, null));
    if (o && o.mine) {
      row.querySelector('[data-a="edit"]').addEventListener("click", () => openEditor(box, o.mine));
      row.querySelector('[data-a="remove"]').addEventListener("click", () => removeMine(box, o.mine));
    }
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
      // (a player can still add their own there, so for them the panel stays, with that button alone)
      const none = !opts.length && estimatesOff(box.dataset.kind);
      box.dataset.none = none && !canAdd() ? "1" : "";
      box.hidden = box.dataset.none === "1" && !box.querySelector(".kfl");
      if (none) { body.innerHTML = ""; myButtons(box, null); return; }
      if (!opts.length) { body.innerHTML = '<p class="fnone">No field yet.</p>'; myButtons(box, null); return; }
      const key = box.dataset.fb, i = Math.min(state.pick[key] || 0, opts.length - 1), o = opts[i];
      if (opts.length > 1) {
        const tg = document.createElement("div"); tg.className = "tg";
        tg.innerHTML = opts.map((c, k) => `<button type="button" class="${k === i ? "on" : ""}${c.set ? " set" : ""}${c.mine ? " mine" : ""}" data-k="${k}">${esc(c.name)}</button>`).join("");
        tg.querySelectorAll("button").forEach(b => b.addEventListener("click", () => { state.pick[key] = +b.dataset.k; drawFields(); }));
        row.appendChild(tg);
      }
      body.innerHTML = `<svg viewBox="-1.12 -1.12 2.24 2.24" role="img" aria-label="${esc(o.name)}"></svg><div class="cap${o.set ? " set" : ""}">${esc(o.cap)}</div>`;
      // labels a size up from the planner's: at 340 px wide its .05 is 7 px
      if (FP) FP.drawField(body.querySelector("svg"), o.plan, box.dataset.hand, { labelSize: 0.066 });
      else body.innerHTML = '<p class="fnone">The field could not be drawn.</p>';
      myButtons(box, o);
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
    if (HP.pid && HP.cardPack && document.querySelector(".fb[data-fb]")) { myCss(); loadMine().then(drawFields); }
    if (document.querySelector('.fb[data-fb][data-kind="batter"]')) load("kf_" + HP.cardPack, d => { state.kf = d; }).then(drawKeyFielders);
  }
})();
