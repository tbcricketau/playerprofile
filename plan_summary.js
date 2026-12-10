/* The bowling plan summary (Tom, 07-12-2026): every opposition batter on one page against one
   bowling type, as the meeting slide read. Batter | Bowling plan | Key field placements.

   Written by plan_summary.py into two places, and this one script draws both:
     - the player packs (build_hub_packs.py, <player>-plans-<type>.html), served as /packs/plans.js.
       It reads the planner as at the series' last Publish to players, as the cards beside it do.
     - Scouting (build_coach_site.py, plans/summary.html), served as /coach/plans.js. It reads the
       coaches' saves as they stand, has a switch between the types, prints, and is where a coach
       sets the key fielders.

   Bowling plan is the coaches' notes, word for word. A batter with none shows the plan from the
   data, marked.

   Key field placements names only the key fielders, and a coach picks them (Tom, 07-12-2026, his
   option C): the key fielders, slips with a count, and the fielders out on the rope, per batter and
   bowling type. They are not read from the saved fields and saving them touches no field. They are
   kept in the planner's notes store under the pack `kf_<type>`, one line per pick ("S:3",
   "K:Gully", "O:Deep fine leg"), so every save is a revision there, a publish sends them to the
   players with everything else, and the field backup covers them. */
(function () {
  "use strict";
  const PS = window.PS || {};
  const root = document.getElementById("psum");
  if (!root) return;
  const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const groups = PS.groups || [];
  const state = { g: PS.start || (groups[0] || {}).key, planner: {}, kf: {}, done: {}, edit: null, msg: "" };
  const KEYP = ["Gully", "Leg gully", "Leg slip", "Short leg", "Silly point", "Fly slip", "Backward point", "Point", "Cover", "Extra cover",
    "Short cover", "Mid-off", "Mid-on", "Short midwicket", "Midwicket", "Catching midwicket", "Square leg"];
  const OUTP = ["Third man", "Deep backward point", "Deep point", "Deep cover", "Long-off", "Long-on", "Deep midwicket", "Deep square leg",
    "Deep backward square leg", "Deep fine leg"];
  const SPAREP = KEYP.concat(OUTP);                     // a spare may be any of them, several allowed (Tom, atq 09-12-2026)
  const MAX_PICKS = 14;                                 // the notes store keeps fifteen lines, one is the slips
  const api = p => `/fields/${encodeURIComponent(PS.series)}/api/fields?pack=${encodeURIComponent(p)}` + (PS.players ? "&view=players" : "");
  const kfPack = g => "kf_" + g;

  // ── the coaches' notes for one batter ───────────────────────────────────────────────────
  function notesOf(st, bid) {
    const saved = st && st.notes && st.notes[bid];
    const lines = saved ? saved.notes : (st && st.deck && st.deck[bid]);
    return (lines || []).map(l => String(l).replace(/^\s*[-•]\s*/, "").trim()).filter(Boolean);
  }

  // ── key fielders ────────────────────────────────────────────────────────────────────────
  function picksOf(g, bid) {
    const st = state.kf[g], saved = st && st.notes && st.notes[bid];
    const p = { slips: 0, key: [], out: [], spare: [], version: saved ? saved.version : 0 };
    ((saved && saved.notes) || []).forEach(l => {
      const m = /^([SKOP]):(.+)$/.exec(String(l));
      if (!m) return;
      if (m[1] === "S") p.slips = Math.max(0, Math.min(6, parseInt(m[2], 10) || 0));
      else if (m[1] === "K" && KEYP.includes(m[2])) p.key.push(m[2]);
      else if (m[1] === "O" && OUTP.includes(m[2])) p.out.push(m[2]);
      else if (m[1] === "P" && SPAREP.includes(m[2])) p.spare.push(m[2]);
    });
    return p;
  }
  const linesOf = p => (p.slips ? ["S:" + p.slips] : []).concat(KEYP.filter(k => p.key.includes(k)).map(k => "K:" + k), OUTP.filter(k => p.out.includes(k)).map(k => "O:" + k),
    SPAREP.filter(k => (p.spare || []).includes(k)).map(k => "P:" + k));
  function words(p) {
    const inn = (p.slips ? [p.slips + (p.slips === 1 ? " slip" : " slips")] : []).concat(KEYP.filter(k => p.key.includes(k)).map(k => k.toLowerCase())).join(", ");
    return [inn ? inn[0].toUpperCase() + inn.slice(1) : "", OUTP.filter(k => p.out.includes(k)).map(k => k.toLowerCase()).join(", "),
      SPAREP.filter(k => p.spare.includes(k)).map(k => k.toLowerCase()).join(", ")];
  }
  const canEdit = g => !PS.players && !!(state.kf[g] && state.kf[g].canEdit);

  // ── drawing ─────────────────────────────────────────────────────────────────────────────
  function who(r) {
    const av = r.img ? `<img class="av" src="${esc(r.img)}" alt="" loading="lazy">` : `<span class="av ini">${esc(r.ini)}</span>`;
    const SO = window.SquadOrder, t = (SO && state.order) ? SO.tier(state.order, r.bid, r.tier) : r.tier;
    const chip = t === "xi" ? '<span class="xi">XI</span>' : "";
    const inner = `${av}<span class="nm"><b>${esc(r.name)}</b>${chip}<i>${esc(r.sub)}</i></span>`;
    return r.href ? `<a href="${esc(r.href)}">${inner}</a>` : `<span class="a">${inner}</span>`;
  }
  function planCell(st, r) {
    const lines = notesOf(st, r.bid);
    if (lines.length) return `<ul>${lines.map(l => `<li>${esc(l)}</li>`).join("")}</ul>`;
    return `<p class="gen"><span class="tag">From the data</span>${r.plan ? esc(r.plan) : "No plan yet"}</p>`;
  }
  function editor(r) {
    const e = state.edit, n = e.key.length + e.out.length;
    const chip = (k, on, kind) => `<button type="button" class="${on ? "on" : ""}" data-pick="${kind}" data-v="${esc(k)}">${esc(k)}</button>`;
    return `<div class="kfe"><div class="kl">Key fielders</div><div class="chips">`
      + `<span class="step${e.slips ? " on" : ""}"><button type="button" data-slip="-1" aria-label="One slip fewer">−</button><span>${e.slips} ${e.slips === 1 ? "slip" : "slips"}</span><button type="button" data-slip="1" aria-label="One more slip">+</button></span>`
      + KEYP.map(k => chip(k, e.key.includes(k), "key")).join("") + `</div>`
      + `<div class="kl">Out</div><div class="chips">${OUTP.map(k => chip(k, e.out.includes(k), "out")).join("")}</div>`
      + (state.msg ? `<p class="kmsg">${esc(state.msg)}</p>` : "")
      + `<div class="kact"><button type="button" class="on" data-kf="save"${n > MAX_PICKS ? " disabled" : ""}>Save</button><button type="button" data-kf="cancel">Cancel</button>`
      + `<span>${n > MAX_PICKS ? "At most " + MAX_PICKS + " positions" : "Seen by the players at the next Publish to players"}</span></div></div>`;
  }
  function fieldCell(r, g) {
    if (state.edit && state.edit.g === g && state.edit.bid === r.bid) return editor(r);
    const p = picksOf(g, r.bid), [inn, out, spare] = words(p), edit = canEdit(g);
    // view only since 08-12-2026: a coach sets them on the batter's card in Set Field Plans
    const btn = label => edit ? `<a class="kset" href="/fields/${encodeURIComponent(PS.series)}/?pack=${encodeURIComponent(g)}#b${esc(r.bid)}">${label}</a>` : "";
    if (!inn && !out && !spare) return `<p class="src">Not set yet</p>${btn("Set in Set Field Plans")}`;
    return (inn ? `<p>${esc(inn)}</p>` : "") + (out ? `<p><b>Out:</b> ${esc(out)}</p>` : "") + (spare ? `<p><b>Spare:</b> ${esc(spare)}</p>` : "") + btn("Change in Set Field Plans");
  }
  function table(g) {
    const grp = groups.find(x => x.key === g);
    if (!grp) return "";
    if (PS.series && !state.done[g]) return '<p class="wait">Loading the coaches\' plans…</p>';
    const st = state.planner[g];
    const row = (r, cls) => `<tr${cls ? ` class="${cls}"` : ""}><td class="who">${who(r)}</td><td class="plan">${planCell(st, r)}</td><td class="fld">${fieldCell(r, g)}</td></tr>`;
    // the coaches' order and Likely XI tags, where they have set them (Squad order tab)
    const SO = window.SquadOrder, so = state.order;
    const tierOf = r => (SO && so) ? SO.tier(so, r.bid, r.tier) : r.tier;
    const inOrder = (SO && so) ? (by => SO.sort(so, grp.rows.map(r => String(r.bid)), "bat").map(id => by[id]))(Object.fromEntries(grp.rows.map(r => [String(r.bid), r]))) : grp.rows;
    const xi = inOrder.filter(r => tierOf(r) === "xi"), more = inOrder.filter(r => tierOf(r) !== "xi");
    const both = xi.length && more.length;
    // "Likely XI" heads the XI in print only, where the rows carry no XI chip; the squad starts a page
    const xih = both ? '<tr class="brk xih"><td colspan="3">Likely XI</td></tr>' : "";
    const brk = both ? '<tr class="brk more"><td colspan="3">Also in the squad</td></tr>' : "";
    const noted = grp.rows.filter(r => notesOf(st, r.bid).length).length;
    const set = grp.rows.filter(r => { const p = picksOf(g, r.bid); return p.slips || p.key.length || p.out.length; }).length;
    const cap = `${noted} of ${grp.rows.length} batters have coaches' notes against ${esc(grp.long)}, ${set} have key fielders set.`
      + (noted < grp.rows.length ? " A row with no notes shows the plan from the data, marked." : "")
      + (PS.players ? " Notes and key fielders are as the coaches last published them." : "");
    return `<table class="sum"><thead><tr><th>Batter</th><th>Bowling plan</th><th>Key field placements</th></tr></thead>`
      + `<tbody>${xih}${xi.map(r => row(r, "xirow")).join("")}${brk}${more.map(r => row(r, "")).join("")}</tbody></table><p class="cap">${cap}</p>`;
  }
  function draw() {
    const grp = groups.find(x => x.key === state.g) || {};
    const tabs = groups.length > 1
      ? `<div class="types" role="tablist" aria-label="Bowling type">${groups.map(x => `<button type="button" data-g="${esc(x.key)}" class="${x.key === state.g ? "on" : ""}">${esc(x.label)}</button>`).join("")}</div>` : "";
    const print = PS.print ? '<button type="button" class="print" data-print>Print</button>' : "";
    root.innerHTML = `<div class="shead"><h2>Bowling plan summary <span>v ${esc(grp.long || "")}</span></h2>`
      + `<p class="phead">${esc(PS.title || "")}</p><div class="ctl">${tabs}${print}</div></div>` + table(state.g);
  }

  // ── print (Tom, 10-12-2026): the table alone, the likely XI on one A4 landscape page ─────────────
  // Only where the page prints (Scouting): its CSS carries the `html.ps-print` rules this relies on.
  const PAGE_W = 1062, PAGE_H = 733 - 10;   // 297 x 210 mm less 8 mm margins, in CSS px, less a little
  const MIN_ZOOM = 0.75;                    // about 6 pt: below this the notes are too small to read on paper
  const MAX_ZOOM = 1.2;                     // a short XI prints larger rather than leaving the page half empty
  // the zoom at which everything down to `last` fits the page: lay it out at the page's width for a
  // trial zoom, measure, and repeat, since a wider layout wraps less
  function fit(last) {
    let z = 1;
    for (let i = 0; i < 5; i++) {
      root.style.width = Math.round(PAGE_W / z) + "px";
      const h = last.getBoundingClientRect().bottom - root.getBoundingClientRect().top;
      const next = Math.max(MIN_ZOOM, Math.min(MAX_ZOOM, PAGE_H / h));
      const done = Math.abs(next - z) < 0.005;
      z = next;
      if (done) break;
    }
    return z;
  }
  function prepare() {
    if (!PS.print) return;
    const doc = document.documentElement;
    doc.classList.add("ps-print");
    // everything outside the table's own chain goes: the hub bar, crumbs, tabs, the heading and lead
    for (let el = root; el && el !== document.body; el = el.parentElement) {
      const up = el.parentElement;
      if (!up) break;
      if (up !== document.body) up.classList.add("ps-anc");
      for (const sib of up.children) if (sib !== el) sib.classList.add("ps-hide");
    }
    // scale so the XI (or, with no XI tagged, the whole table) fits one page
    root.style.zoom = "";
    root.classList.remove("ps-cols");
    const rows = root.querySelectorAll("table.sum tbody tr.xirow");
    const last = rows.length ? rows[rows.length - 1] : root.querySelector("table.sum tbody tr:last-child");
    if (!last) return;
    let z = fit(last);
    // Only shrinking makes it fit: try the notes in two columns inside each cell (the plan column is
    // mostly white space at the page's width), and keep that only if it prints larger
    if (z < 0.98) {
      root.classList.add("ps-cols");
      const z2 = fit(last);
      if (z2 > z + 0.02) z = z2;
      else { root.classList.remove("ps-cols"); z = fit(last); }
    }
    root.style.width = Math.round(PAGE_W / z) + "px";
    root.style.zoom = String(Math.floor(z * 1000) / 1000);
  }
  function reset() {
    document.documentElement.classList.remove("ps-print");
    root.classList.remove("ps-cols");
    root.style.zoom = "";
    root.style.width = "";
  }
  window.addEventListener("beforeprint", prepare);
  window.addEventListener("afterprint", reset);
  window.psumPrint = { prepare, reset };     // the print check (a local harness) calls these

  async function save() {
    const e = state.edit;
    if (!e || e.busy) return;
    e.busy = true; state.msg = "Saving…"; draw();
    let r, body = {};
    try {
      r = await fetch(`/fields/${encodeURIComponent(PS.series)}/api/notes`, { method: "POST", credentials: "same-origin",
        headers: { "Content-Type": "application/json", "X-Requested-With": "fieldplanner" },
        body: JSON.stringify({ pack: kfPack(e.g), batter_id: e.bid, version: e.version, notes: linesOf(e) }) });
      body = await r.json();
    } catch (err) { r = null; }
    e.busy = false;
    if (r && r.ok) {
      const st = state.kf[e.g] = state.kf[e.g] || {};
      st.notes = st.notes || {};
      st.notes[e.bid] = { notes: body.notes || linesOf(e), version: body.version };
      state.edit = null; state.msg = "";
    } else if (r && r.status === 409) {
      // someone else saved first: show theirs, and the coach picks again from it
      const st = state.kf[e.g] = state.kf[e.g] || {};
      st.notes = st.notes || {};
      st.notes[e.bid] = { notes: body.notes || [], version: body.version || 0 };
      const p = picksOf(e.g, e.bid);
      state.edit = { g: e.g, bid: e.bid, slips: p.slips, key: p.key, out: p.out, version: p.version };
      state.msg = (body.error || "Someone else saved these first.") + " Their picks are shown. Change them and save again.";
    } else {
      state.msg = (body && body.error) || "Not saved. Check the connection and try again.";
    }
    draw();
  }

  root.addEventListener("click", ev => {
    const b = ev.target.closest("button");
    if (!b) return;
    const e = state.edit;
    if (b.dataset.g) { state.g = b.dataset.g; state.edit = null; state.msg = ""; draw(); load(state.g); }
    else if ("print" in b.dataset) { prepare(); window.print(); }
    else if (b.dataset.kf === "open") { const p = picksOf(state.g, b.dataset.bid);
      state.edit = { g: state.g, bid: b.dataset.bid, slips: p.slips, key: p.key, out: p.out, spare: p.spare, version: p.version }; state.msg = ""; draw(); }
    else if (b.dataset.kf === "cancel") { state.edit = null; state.msg = ""; draw(); }
    else if (b.dataset.kf === "save") save();
    else if (e && b.dataset.slip) { e.slips = Math.max(0, Math.min(6, e.slips + (+b.dataset.slip))); draw(); }
    else if (e && b.dataset.pick) { const list = e[b.dataset.pick], v = b.dataset.v, i = list.indexOf(v); i < 0 ? list.push(v) : list.splice(i, 1); draw(); }
  });

  async function get(pack) {
    try {
      const r = await fetch(api(pack), { credentials: "same-origin", cache: "no-store" });
      return r.ok ? await r.json() : null;
    } catch (e) { return null; }       // the page stands without the planner: the plan from the data, nothing set
  }
  async function load(g) {
    if (!PS.series || state.done[g] || !window.fetch) return;
    const [notes, kf] = await Promise.all([get(g), get(kfPack(g))]);
    if (notes) state.planner[g] = notes;
    if (kf) state.kf[g] = kf;
    state.done[g] = true;
    if (g === state.g) draw();
  }
  draw();
  load(state.g);
  if (window.SquadOrder && PS.series) window.SquadOrder.load(PS.series, !!PS.players).then(st => { if (st.ok) { state.order = st; draw(); } });
})();
