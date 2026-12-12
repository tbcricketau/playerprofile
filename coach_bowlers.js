/* The coach view's Their bowlers page (Batting plans, Tom 04-10-2026): a switch for our batter's hand,
   then a card per opposition bowler with how to play them, the coaches' notes, the figures to that
   hand, their reels and report, and the field they are likely to set by category — or the coaches'
   own fields from the planner's bowler side, once any is saved.

   Served by the playerpacks app as /coach/bowlers.js, beside the page build_coach_site.py writes
   from data/bowler_plans_<opp>.json. Fields are drawn by the planner's own code (/static/fields.js),
   and the planner's notes and fields are fetched when the page opens, as on the Pace and Spin packs. */
(function () {
  "use strict";
  const BK = window.BK || {};
  const FPd = window.FieldPlanner;
  const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  // the how-to-play lines carry <b> for the length and line they name, and nothing else
  const rich = s => esc(s).replace(/&lt;(\/?)b&gt;/g, "<$1b>");
  const n = v => v == null ? "—" : Number(v).toLocaleString("en-AU");
  const PLAY = "&#9654;";
  const state = { h: (BK.hands && BK.hands[0] || {}).key || "RHB", chip: {}, planner: {}, pics: {} };   // planner: page -> {saved, notes}
  const handOf = h => (BK.hands || []).find(x => x.key === h) || {};
  const word = h => h === "LHB" ? "left-handers" : "right-handers";

  function dayFirst(iso) {
    if (!iso) return "";
    const d = new Date(iso.endsWith("Z") ? iso : iso + "Z");
    if (isNaN(d)) return iso;
    const p = x => String(x).padStart(2, "0");
    return `${p(d.getDate())}-${p(d.getMonth() + 1)}-${d.getFullYear()}`;
  }

  // ── the coaches' notes and fields, from the planner's page for this hand ────────────────
  const plannerState = () => state.planner[handOf(state.h).page];
  /* The options in the planner's own order: each category as the coaches saved it, else as
     generated (a category a coach deleted stays gone), then the coaches' other fields. A field
     saved in a slot that is no longer seeded (the ODI most-set alternatives, 10-11-2026) still
     shows in its slot's place. */
  const SLOTS = ["option1", "c2", "c3", "c4", "c5", "c6", "c7", "c8"];
  function optionsFor(b, x) {
    const st = plannerState() || {}, mine = (st.saved || []).filter(f => f.batter_id === b.id);
    const slotOf = f => f.seed || (f.option1 ? "option1" : "");
    const gone = s => s === "option1" ? (st.option1Saved || []).includes(b.id) : (st.seededSaved || []).includes(`${b.id}|${s}`);
    const rank = s => { const i = SLOTS.indexOf(s); return i < 0 ? SLOTS.length : i; };
    const fields = x.fields || [];
    const slots = [...new Set(fields.map(c => c.slot).concat(mine.map(slotOf).filter(Boolean)))]
      .sort((p, q) => rank(p) - rank(q));
    const coach = f => ({ name: f.name, plan: f.plan, tags: f.tags || [], spare: spareOf(f.plan), notes: [], coach: true,
      title: `Set by ${f.updated_by || f.owner_name || ""} · ${dayFirst(f.updated_utc)}${f.private ? " · private draft" : ""}` });
    // the build names no spare (Tom, atq 09-12-2026): only one a coach set on a saved field shows
    const auto = c => ({ name: c.label, plan: { fielders: c.fielders, arrows: [] }, tags: [],
      spare: "", notes: c.notes || [], adjusted: c.adjusted,
      basis: c.basis || "", title: "" });
    const out = [];
    slots.forEach(s => {
      const got = mine.find(f => slotOf(f) === s), c = fields.find(a => a.slot === s);
      if (got) out.push(coach(got));
      else if (c && !gone(s) && c.fielders && c.fielders.length) out.push(auto(c));
    });
    return out.concat(mine.filter(f => !slotOf(f)).map(coach));
  }
  // notes carried from an earlier series of this format (18-11-2026) say where they came from
  function notesFrom(bid) {
    const st = plannerState(), saved = st && st.notes && st.notes[bid];
    return saved && saved.from ? ` · from ${esc(saved.from)}` : "";
  }
  function notesFor(bid) {
    const st = plannerState(), saved = st && st.notes && st.notes[bid];
    return saved && saved.notes.length ? saved.notes : null;
  }
  function plannerHref(bid) {
    const page = handOf(state.h).page;
    return BK.planner && page ? `/fields/${encodeURIComponent(BK.planner)}/?pack=${encodeURIComponent(page)}#b${bid}` : "";
  }
  function spareOf(plan) {
    const i = plan && plan.spare;
    return (typeof i === "number" && plan.fielders && plan.fielders[i] && FPd) ? FPd.names(plan.fielders)[i] : "";
  }

  // ── the cards ───────────────────────────────────────────────────────────────────────────
  /* Each figure and fact opens the bowler's report at its section, in the tab of the hand on show
     (Tom, atq 11-12-2026: the card stays, and links into the report for the detail). Only a web
     report has sections; an A4 report is linked whole from the card's button. */
  const WEB = /(^|\/)web\/bowling_\d+\.html$/;
  const SEC = { sum: "Summary", thr: "Threat", su: "The set-up", bt: "Ball types", sc: "Scoring", pace: "Pace",
    ang: "Angle and release", mv: "Movement" };
  // the section holding the detail behind each fact (the Summary repeats every one of them): the
  // wicket ball set-up is The set-up under Threat since the new sections (call 4 of 11-12-2026)
  const FACT_SEC = { "Record": "sum", "Wicket ball": "thr", "Set-up": "su", "Most expensive": "bt", "Short ball": "bt",
    "Runs": "sc", "New-ball swing": "sum" };
  const secHref = (b, s) => {
    const k = String(state.h).toLowerCase();
    return b.report && WEB.test(b.report) && SEC[s] ? `${b.report}?scope=${k}#${k}-${s}` : "";
  };
  function fig(v, k, href, s) {
    const inner = `<div class="v">${v}</div><span class="k">${k}</span>`;
    return href && v !== "—" ? `<a class="fig go" href="${esc(href)}" title="${esc(SEC[s])}, in the report">${inner}</a>` : `<div class="fig">${inner}</div>`;
  }
  function figures(b, x) {
    const one = v => v == null ? "—" : Number(v).toFixed(1);
    const f = (v, k, s) => fig(v, k, secHref(b, s), s);
    const parts = [f(n(x.n_balls), "balls", "sum"), f(n(x.n_wkts), "wickets", "sum"), f(one(x.bowl_avg), "average", "sum"),
      f(x.economy == null ? "—" : Number(x.economy).toFixed(2), "economy", "sum"), f(one(x.strike_rate), "Bowl SR", "sum")];
    // speed for every bowler, spin included (Tom, 06-11-2026); a file built before then has none for spin
    if (b.pace || x.avg_spd != null)
      parts.push(f(x.avg_spd == null ? "—" : `${Math.round(x.avg_spd)}<small>/${Math.round(x.max_spd_99)}</small>`, "km/h · top", "pace"));
    if (b.pace) parts.push(f(x.short_pct == null ? "—" : Math.round(x.short_pct) + "%", "short", "bt"));
    parts.push(f(x.round_pct == null ? "—" : Math.round(x.round_pct) + "%", "round the wicket", "ang"));
    return `<div class="figs fn" style="--n:${parts.length}">${parts.join("")}</div>`;
  }
  function htp(b, x) {
    // labelled facts since 06-10-2026 ("Wicket ball", "Runs", "Most expensive" …); a file built
    // before then carries the old Respect / Attack / Watch groups instead
    const facts = (x.how_to_play || {}).facts || [];
    if (facts.length)
      return `<div class="htp">${facts.map(f => { const s = FACT_SEC[f.label], h = s ? secHref(b, s) : "";
        return `<div class="row"><span class="k">${esc(f.label)}</span>`
          + `<span class="v">${h ? `<a class="go" href="${esc(h)}" title="${esc(SEC[s])}, in the report">${rich(f.text)}</a>` : rich(f.text)}</span></div>`; }).join("")}</div>`;
    const rows = [["respect", "Respect"], ["attack", "Attack"], ["watch", "Watch"]].filter(([k]) => ((x.how_to_play || {})[k] || []).length);
    return rows.length ? `<div class="htp">${rows.map(([k, lab]) => `<div class="row"><span class="k">${lab}</span><ul>`
      + x.how_to_play[k].map(l => `<li>${rich(l)}</li>`).join("") + "</ul></div>").join("")}</div>` : "";
  }

  /* One panel, the same as the Pace and Spin cards: the label and any tags on top, the field, the
     options underneath, then the spare. The label says whose field is on show. */
  function fieldPanel(b, x) {
    const link = plannerHref(b.id), key = b.id + "|" + state.h, options = optionsFor(b, x);
    const linkText = "Open in the planner";
    if (!options.length)
      return `<div class="fhead"><span class="lbl">Field</span>${link ? `<a href="${link}">${linkText}</a>` : ""}</div><p class="fnone">No field for this hand yet${BK.fmt && BK.fmt !== "Test" ? " — fields are generated for Tests only" : ""}.</p>`;
    const i = Math.min(state.chip[key] || 0, options.length - 1), o = options[i];
    const label = o.coach ? "Coaches' field" : "Auto-generated field";
    const est = !o.coach ? `<ul class="est">${o.notes.map(t => `<li>${esc(t)}</li>`).join("")}<li>${o.basis ? esc(o.basis) : o.adjusted
      ? `Our estimate: the stock field for their type to ${word(state.h)}, adjusted to their record.`
      : `The stock field for their type to ${word(state.h)}${o.name === "Bouncer plan" ? "" : " — too few balls to adjust it to them"}.`} Not yet checked against vision.</li></ul>` : "";
    return `<div class="fhead"><span class="lbl">${label}</span>`
      + `<span class="ftags">${o.tags.map(t => `<span class="tag">${esc(t)}</span>`).join("")}</span>`
      + (link ? `<a href="${link}">${linkText}</a>` : "") + `</div>`
      + `<svg viewBox="-1.12 -1.12 2.24 2.24" data-plan='${esc(JSON.stringify(o.plan))}' data-hand="${state.h}" role="img" aria-label="${esc(o.name)} for ${esc(b.name)}"></svg>`
      + `<div class="chips">${options.map((c, k) => `<button type="button" class="${k === i ? "on" : ""}" data-chip="${k}"${c.title ? ` title="${esc(c.title)}"` : ""}>${esc(c.name)}</button>`).join("")}</div>`
      + (o.spare ? `<div class="setline"><span><b>Spare</b>${esc(o.spare)}</span></div>` : "") + est;
  }

  function reels(b) {
    const r = (b.reels || {})[state.h] || {}, s = state.h[0], said = (b.reels || {}).notes || {};
    // a reel that is not this hand's own, or not this format's, says so on the button (30-11-2026):
    // "Wickets · to right-handers", "Stock ball · ODI footage"
    const byHand = [["stock", "stock", "Stock ball"], ["wicket", "wkt", "Wickets"], ["new_ball", "nb", "New ball"]]
      .filter(([k]) => r[k]).map(([, key, lab]) => `<a href="${esc(b.vision)}#${key}${s}">${PLAY} ${lab}${said[key + s] ? " · " + esc(said[key + s].label) : ""}</a>`).join("");
    // A variation is not a property of the batter's hand, so this one button shows on both sides
    // of the segment (Tom, 09-11-2026). Its tooltip names what is in it.
    const nv = (b.reels || {}).var || 0;
    const kinds = ((b.reels || {}).var_kinds || []).join(" · ");
    const vbtn = nv ? `<a href="${esc(b.vision)}#var" title="${esc(kinds || "Variations")}">${PLAY} Variations</a>` : "";
    return byHand + vbtn;
  }

  /* The pitch map, beehive and wheel of their bowling to the hand on show (Tom, atq 10-12-2026), the
     Bowling plans cards' block (hub_cards.js). BK.balls names the ball files the build copied to
     ../balls/ ("<bowler>|rhb": the file's hash). The page redraws every card on any switch, so a
     block is made once per bowler and hand and the same element is put back after each redraw. */
  const PICS = new Map(), BALLS = BK.balls || {};
  let opening = null;            // the block a click has just asked to open, which opens smoothly
  const pkey = (id, h) => id + "|" + String(h).toLowerCase();
  const hasPics = (id, h) => !!BALLS[pkey(id, h)];
  const picsOpen = (id, h) => hasPics(id, h) && !!(state.pics && state.pics[pkey(id, h)]);
  function picsBlock(b, h) {
    const k = pkey(b.id, h);
    if (!PICS.has(k)) {
      const d = document.createElement("div"), w = word(h);
      d.className = "bw";
      d.dataset.src = `../balls/bowl_${b.id}_${String(h).toLowerCase()}.json?v=${BALLS[k]}`;
      d.dataset.title = "Their bowling to " + w; d.dataset.wk = "Wickets";
      d.dataset.of = "bowled to " + w; d.dataset.runs = "Where the runs go";
      if (!b.pace) d.dataset.spin = "1";
      PICS.set(k, d);
    }
    return PICS.get(k);
  }
  // for a screenshot: #pics=<bowler id> opens that bowler's pictures for the first hand
  { const m = /pics=(\d+)/.exec(location.hash); if (m) state.pics = { [pkey(m[1], state.h)]: true }; }

  function card(b) {
    const x = (b.hands || {})[state.h] || {}, balls = x.n_balls || 0, notes = notesFor(b.id);
    const head = b.head ? `<img src="${esc(b.head)}" alt="" loading="lazy">` : `<span class="rav">${esc(b.initials)}</span>`;
    let read;
    if (!balls) read = `<p class="plan"><span class="thin">No ${esc(BK.fmt || "Test")} balls to ${word(state.h)}.</span></p>`;
    else read = (balls < BK.minBalls ? `<p class="plan"><span class="thin">Only ${n(balls)} balls to ${word(state.h)} — read the figures with care.</span></p>` : "") + htp(b, x);
    if (!read) read = '<p class="none">Nothing in their record to this hand stands out.</p>';
    // name, the figures, the coaches' notes, then the scouting notes the build writes - the same order
    // as the Pace and Spin cards (Tom, 04-10-2026)
    return `<article class="pcard" data-b="${esc(b.id)}" id="b${esc(b.id)}">
      <div>
        <div class="who">${head}<div><h3>${esc(b.name)}${b.tier ? `<span class="tier ${esc(b.tier)}">${esc(b.chip)}</span>` : ""}</h3><div class="t">${esc(b.type)}</div></div></div>
        ${balls ? figures(b, x) : ""}
        <div class="notes"><span class="lbl">Coaches' notes · vs ${word(state.h)}${notesFrom(b.id)}</span>${notes ? `<ul>${notes.map(l => `<li>${esc(l)}</li>`).join("")}</ul>` : `<p class="none">None yet${BK.planner ? " — add them in the planner." : "."}</p>`}</div>
        <div class="scout"><span class="lbl">Scouting notes</span>${read}</div>
        <div class="acts">${balls && hasPics(b.id, state.h) ? `<button type="button" class="pbtn${picsOpen(b.id, state.h) ? " on" : ""}" data-pics="1">${picsOpen(b.id, state.h) ? "Hide pitch visuals" : "Pitch visuals"}</button>` : ""}${reels(b)}${b.report ? `<a class="solid" href="${esc(b.report)}">View report</a>` : ""}</div>
      </div>
      <div class="fieldp">${fieldPanel(b, x)}</div>
      ${balls && picsOpen(b.id, state.h) ? `<div class="pband hp" data-pband="${esc(b.id)}"></div>` : ""}
    </article>`;
  }

  function render() {
    const box = document.getElementById("bk-cards");
    // Withdrawn last: out of the squad, kept here for the coaches' notes on them (Tom, 13-11-2026)
    const tiers = [["xi", "Most likely XI"], ["squad", "In the squad"], ["fringe", "Fringe / outside chance"], ["", "Their bowlers"],
                   ["withdrawn", "Withdrawn"]];
    box.innerHTML = tiers.map(([t, h]) => { const bs = (BK.bowlers || []).filter(b => (b.tier || "") === t);
      return bs.length ? `<h2 class="tier ${t || "squad"}">${h}<span>${bs.length}</span></h2>` + bs.map(card).join("") : ""; }).join("");
    box.querySelectorAll("svg[data-plan]").forEach(s => {
      if (FPd) FPd.drawField(s, JSON.parse(s.dataset.plan), s.dataset.hand);
      else s.outerHTML = '<p class="fnone">The field could not be drawn (the planner script did not load).</p>';
    });
    box.querySelectorAll("[data-chip]").forEach(x => x.addEventListener("click", () => {
      state.chip[x.closest(".pcard").dataset.b + "|" + state.h] = +x.dataset.chip; render(); }));
    box.querySelectorAll("[data-pband]").forEach(el => { const b = (BK.bowlers || []).find(y => String(y.id) === el.dataset.pband), d = b && picsBlock(b, state.h);
      if (!d) return;
      const fresh = opening === pkey(b.id, state.h);
      el.appendChild(d);
      if (!window.HubCards) { el.innerHTML = '<p class="fnone">The pitch visuals could not be drawn (their script did not load).</p>'; return; }
      if (!d.dataset.mounted) HubCards.mount(d, { reveal: fresh });
      else if (!d.dataset.empty) { d.hidden = false; if (fresh && HubCards.reveal) HubCards.reveal(d); } });
    opening = null;
    // the block opens and closes smoothly on its button (Tom, 10-12-2026)
    box.querySelectorAll("[data-pics]").forEach(x => x.addEventListener("click", () => {
      const k = pkey(x.closest(".pcard").dataset.b, state.h), d = PICS.get(k); state.pics = state.pics || {};
      if (!state.pics[k]) { state.pics[k] = true; opening = k; render(); return; }
      const shut = () => { state.pics[k] = false; render(); };
      if (d && window.HubCards && HubCards.conceal) { x.disabled = true; HubCards.conceal(d, shut); } else shut(); }));
    document.querySelectorAll(".seg button").forEach(x => x.classList.toggle("on", x.dataset.h === state.h));
  }

  // the coaches' squad order and Likely XI tags (Scouting's Squad order tab, /static/squadorder.js)
  function squadOrder(list, series, kind) {
    const SO = window.SquadOrder;
    if (!SO || !series || !list) return;
    SO.load(series, false).then(st => {
      if (!st.ok) return;
      const CHIP = { xi: "XI", squad: "Squad" };
      list.forEach(b => { const t = SO.tier(st, b.id, b.tier); if (t !== b.tier) { b.tier = t; b.chip = CHIP[t] || b.chip; } });
      const by = Object.fromEntries(list.map(b => [String(b.id), b]));
      const ordered = SO.sort(st, list.map(b => String(b.id)), kind).map(id => by[id]);
      list.splice(0, list.length, ...ordered);
      render();
    });
  }
  document.querySelectorAll(".seg button").forEach(x => x.addEventListener("click", () => { state.h = x.dataset.h; render(); }));
  render();
  squadOrder(BK.bowlers, BK.planner, "bowl");

  // the planner's current notes and fields for both hands
  if (BK.planner && window.fetch) {
    (BK.hands || []).forEach(h => {
      fetch(`/fields/${encodeURIComponent(BK.planner)}/api/fields?pack=${encodeURIComponent(h.page)}&carry=shown`, { credentials: "same-origin", cache: "no-store" })
        .then(r => r.ok ? r.json() : null)
        .then(d => { if (d) { state.planner[h.page] = d; render(); } })
        .catch(() => {});
    });
  }
})();
