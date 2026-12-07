/* The bowling plan summary (Tom, 07-12-2026): every opposition batter on one page against one
   bowling type, as the meeting slide read. Batter | Bowling plan | Key field placements.

   Written by plan_summary.py into two places, and this one script draws both:
     - the player packs (build_hub_packs.py, <player>-plans-<type>.html), served as /packs/plans.js.
       It reads the planner as at the series' last Publish to players, as the cards beside it do.
     - Scouting (build_coach_site.py, plans/summary.html), served as /coach/plans.js. It reads the
       coaches' saves as they stand, has a switch between the types, and prints.

   Bowling plan is the coaches' notes, word for word. A batter with none shows the plan from the
   data, marked. Key field placements puts a field into words: the ring and the catchers, then
   "Out:" for the fielders on the rope. Every field the coaches saved has a button, the first one
   showing. A batter with no coaches' field shows the estimates, marked. Nothing here is edited.
   Position names are the planner's own (/static/fields.js, FieldPlanner.positionName). */
(function () {
  "use strict";
  const PS = window.PS || {};
  const FP = window.FieldPlanner;
  const root = document.getElementById("psum");
  if (!root) return;
  const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const SLOTS = ["option1", "c2", "c3", "c4", "c5", "c6", "c7", "c8"];   // the planner's seeded slots, in order
  const groups = PS.groups || [];
  const state = { g: PS.start || (groups[0] || {}).key, planner: {}, done: {}, pick: {} };
  const api = g => `/fields/${encodeURIComponent(PS.series)}/api/fields?pack=${encodeURIComponent(g)}`
    + (PS.players ? "&view=players" : "&carry=shown");

  // ── a field in words ────────────────────────────────────────────────────────────────────
  function words(fielders) {
    if (!FP || !fielders || !fielders.length) return ["", ""];
    const named = fielders.map(f => ({ n: FP.positionName(f.angle, f.radius), f }));
    // two catchers in gully's spot: the finer one is the end of the cordon (fields.js names())
    named.filter(x => x.n === "Gully").sort((p, q) => Math.abs(p.f.angle) - Math.abs(q.f.angle)).slice(1)
      .forEach(x => { x.n = "Slip"; });
    // round the ground from the slips: the off side behind square first, then on round to fine leg
    const turn = f => f.angle > 0 ? -f.angle : 400 + f.angle;
    named.sort((p, q) => turn(p.f) - turn(q.f));
    const say = list => {
      const count = {};
      list.forEach(n => { count[n] = (count[n] || 0) + 1; });
      return [...new Set(list)].map(n => {
        const w = n.toLowerCase(), c = count[n];
        return c === 1 ? w : `${c} ${w === "gully" ? "gullies" : w + "s"}`;
      }).join(", ");
    };
    const deep = x => x.f.radius >= 0.8;
    return [say(named.filter(x => !deep(x)).map(x => x.n)), say(named.filter(deep).map(x => x.n))];
  }

  // ── the coaches' notes and fields for one batter ────────────────────────────────────────
  function notesOf(st, bid) {
    const saved = st && st.notes && st.notes[bid];
    const lines = saved ? saved.notes : (st && st.deck && st.deck[bid]);
    return (lines || []).map(l => String(l).replace(/^\s*[-•]\s*/, "").trim()).filter(Boolean);
  }
  /* The fields in the cards' own order (hub_pack.js options): on a card whose estimates were seeded
     into the planner (white-ball), slot by slot, a coaches' field replacing the estimate in its slot
     and a deleted slot staying gone. On a Test card the coaches' fields, Option 1 first. A batter
     with no coaches' field at all shows the estimates. A private draft is never shown. */
  function fieldsOf(st, r) {
    const bid = r.bid, auto = r.est || [];
    const mine = ((st && st.saved) || []).filter(f => f.batter_id === bid && !f.private);
    const coach = f => ({ name: f.name || "Field", fielders: (f.plan || {}).fielders || [], set: true, note: f.notes || "" });
    const est = c => ({ name: c.name, fielders: c.fielders || [], set: false, note: "" });
    if (auto.some(c => c.slot)) {
      const slotOf = f => f.seed || (f.option1 ? "option1" : "");
      const gone = s => s === "option1" ? ((st && st.option1Saved) || []).includes(bid) : ((st && st.seededSaved) || []).includes(`${bid}|${s}`);
      const rank = s => { const i = SLOTS.indexOf(s); return i < 0 ? SLOTS.length : i; };
      const slots = [...new Set(auto.map(c => c.slot).concat(mine.map(slotOf).filter(Boolean)))].sort((a, b) => rank(a) - rank(b));
      const out = [];
      slots.forEach(s => {
        const got = mine.find(f => slotOf(f) === s), c = auto.find(a => a.slot === s);
        if (got) out.push(coach(got));
        else if (c && !(st && gone(s))) out.push(est(c));
      });
      return out.concat(mine.filter(f => !slotOf(f)).map(coach));
    }
    if (mine.length) return mine.filter(f => f.option1).concat(mine.filter(f => !f.option1)).map(coach);
    return auto.map(est);
  }

  // ── drawing ─────────────────────────────────────────────────────────────────────────────
  function who(r) {
    const av = r.img ? `<img class="av" src="${esc(r.img)}" alt="" loading="lazy">` : `<span class="av ini">${esc(r.ini)}</span>`;
    const chip = r.tier === "xi" ? '<span class="xi">XI</span>' : "";
    const inner = `${av}<span class="nm"><b>${esc(r.name)}</b>${chip}<i>${esc(r.sub)}</i></span>`;
    return r.href ? `<a href="${esc(r.href)}">${inner}</a>` : `<span class="a">${inner}</span>`;
  }
  function planCell(st, r) {
    const lines = notesOf(st, r.bid);
    if (lines.length) return `<ul>${lines.map(l => `<li>${esc(l)}</li>`).join("")}</ul>`;
    return `<p class="gen"><span class="tag">From the data</span>${r.plan ? esc(r.plan) : "No plan yet"}</p>`;
  }
  function fieldCell(st, r, g) {
    const list = fieldsOf(st, r);
    if (!list.length) return '<p class="src">No field yet</p>';
    const key = `${g}|${r.bid}`, i = Math.min(state.pick[key] || 0, list.length - 1);
    const btns = list.length > 1
      ? `<div class="fbtn">${list.map((f, k) => `<button type="button" data-key="${esc(key)}" data-k="${k}" class="${k === i ? "on" : ""}${f.set ? " set" : ""}">${esc(f.name)}</button>`).join("")}</div>` : "";
    const views = list.map((f, k) => {
      const [inn, out] = words(f.fielders);
      const first = inn ? inn[0].toUpperCase() + inn.slice(1) : "";
      return `<div class="fv${k === i ? "" : " off"}"><b class="pn">${esc(f.name)}</b>`
        + (first ? `<p>${esc(first)}</p>` : "") + (out ? `<p><b>Out:</b> ${esc(out)}</p>` : "")
        + (f.note ? `<p class="fn">${esc(f.note)}</p>` : "")
        + `<p class="src${f.set ? " set" : ""}">${f.set ? (list.length > 1 ? "Set by the coaches" : esc(f.name) + " · set by the coaches") : "Estimated from the data"}</p></div>`;
    }).join("");
    return btns + views;
  }
  function table(g) {
    const grp = groups.find(x => x.key === g);
    if (!grp) return "";
    if (PS.series && !state.done[g]) return '<p class="wait">Loading the coaches\' plans…</p>';
    const st = state.planner[g];
    const row = r => `<tr><td class="who">${who(r)}</td><td class="plan">${planCell(st, r)}</td><td class="fld">${fieldCell(st, r, g)}</td></tr>`;
    const xi = grp.rows.filter(r => r.tier === "xi"), more = grp.rows.filter(r => r.tier !== "xi");
    const brk = xi.length && more.length ? '<tr class="brk"><td colspan="3">Also in the squad</td></tr>' : "";
    const noted = grp.rows.filter(r => notesOf(st, r.bid).length).length;
    const cap = `${noted} of ${grp.rows.length} batters have coaches' notes against ${esc(grp.long)}.`
      + (noted < grp.rows.length ? " A row with none shows the plan from the data, marked." : "")
      + (PS.players ? " Notes and fields are as the coaches last published them." : "");
    return `<table class="sum"><thead><tr><th>Batter</th><th>Bowling plan</th><th>Key field placements</th></tr></thead>`
      + `<tbody>${xi.map(row).join("")}${brk}${more.map(row).join("")}</tbody></table><p class="cap">${cap}</p>`;
  }
  function draw() {
    const grp = groups.find(x => x.key === state.g) || {};
    const tabs = groups.length > 1
      ? `<div class="types" role="tablist" aria-label="Bowling type">${groups.map(x => `<button type="button" data-g="${esc(x.key)}" class="${x.key === state.g ? "on" : ""}">${esc(x.label)}</button>`).join("")}</div>` : "";
    const print = PS.print ? '<button type="button" class="print" data-print>Print</button>' : "";
    root.innerHTML = `<div class="shead"><h2>Bowling plan summary <span>v ${esc(grp.long || "")}</span></h2><div class="ctl">${tabs}${print}</div></div>`
      + `<p class="phead">${esc(PS.title || "")}</p>` + table(state.g);
  }
  root.addEventListener("click", e => {
    const b = e.target.closest("button");
    if (!b) return;
    if (b.dataset.g) { state.g = b.dataset.g; draw(); load(state.g); }
    else if (b.dataset.key) { state.pick[b.dataset.key] = +b.dataset.k; draw(); }
    else if ("print" in b.dataset) window.print();
  });

  async function load(g) {
    if (!PS.series || state.done[g] || !window.fetch) return;
    try {
      const r = await fetch(api(g), { credentials: "same-origin", cache: "no-store" });
      if (r.ok) state.planner[g] = await r.json();
    } catch (e) { /* the page stands without the planner: the plan and the field from the data */ }
    state.done[g] = true;
    if (g === state.g) draw();
  }
  draw();
  load(state.g);
})();
