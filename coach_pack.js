/* The coach view's plan packs (Pace, Spin): a technique switch, then a card per opposition batter with
   the plan, the figures, the coaches' notes and the field — the coaches' own from the field planner
   where one is saved, else the engine's suggested field.

   Served by the playerpacks app as /coach/pack.js, beside the pages build_coach_site.py writes. The
   fields are drawn by the planner's own code (/static/fields.js, window.FieldPlanner.drawField), so
   an engine field and a coach's field never disagree about geometry. The planner's notes and saved
   fields are fetched when the page opens, so an edit there shows here without a rebuild. */
(function () {
  "use strict";
  const PK = window.PK || {};
  const FPd = window.FieldPlanner;
  const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const n = v => v == null ? "" : Number(v).toLocaleString("en-AU");
  const PLAY = "&#9654;";
  const state = { g: (PK.groups && PK.groups[0] || {}).key, chip: {}, view: {}, planner: {}, kf: {} };   // planner: group -> {saved, notes}
  // for a screenshot: #pics=<batter id> opens that batter's pictures on the first technique
  { const m = /pics=(\d+)/.exec(location.hash); if (m) state.pics = { [m[1] + "|" + state.g]: true }; }
  const labelOf = g => ((PK.groups || []).find(x => x.key === g) || {}).long || g;
  const subs = () => (PK.groups || []).map(x => x.key);
  const SLOTS = ["option1", "c2", "c3", "c4", "c5", "c6", "c7", "c8"];   // the planner's seeded slots, in order

  function dayFirst(iso) {
    if (!iso) return "";
    const d = new Date(iso.endsWith("Z") ? iso : iso + "Z");
    if (isNaN(d)) return iso;
    const p = x => String(x).padStart(2, "0");
    return `${p(d.getDate())}-${p(d.getMonth() + 1)}-${d.getFullYear()}`;
  }

  // ── the coaches' notes and fields, from the planner ─────────────────────────────────────
  // Every option the coaches have saved for this batter against this type: Option 1 first, then
  // the rest as they were made (the planner's own order).
  function savedFor(bid, g) {
    const st = state.planner[g];
    if (!st) return [];
    const mine = (st.saved || []).filter(f => f.batter_id === bid);
    return mine.filter(f => f.option1).concat(mine.filter(f => !f.option1));
  }
  // notes carried from an earlier series of this format (18-11-2026) say where they came from
  function notesFrom(bid, g) {
    const st = state.planner[g], saved = st && st.notes && st.notes[bid];
    return saved && saved.from ? ` · from ${esc(saved.from)}` : "";
  }
  function notesFor(bid, g) {
    const st = state.planner[g];
    const saved = st && st.notes && st.notes[bid];
    const lines = saved ? saved.notes : (st && st.deck && st.deck[bid]);
    return lines && lines.length ? lines : null;
  }
  function plannerHref(bid, g) {
    return PK.planner ? `/fields/${encodeURIComponent(PK.planner)}/?pack=${encodeURIComponent(g)}#b${bid}` : "";
  }
  function spareOf(plan) {
    const i = plan && plan.spare;
    return (typeof i === "number" && plan.fielders && plan.fielders[i] && FPd) ? FPd.names(plan.fielders)[i] : "";
  }

  // ── the cards ───────────────────────────────────────────────────────────────────────────
  // The short ball is a pace question, so the Spin pack has five figures, not six.
  const shortBall = () => PK.pack !== "spin";
  // every figure one size, with a small line under it for its sample (Tom, 07-12-2026)
  const NA = '<span class="na">n/a</span>';
  /* Each figure and scouting line opens the report at its section, in this technique's tab (Tom, atq
     11-12-2026: the card stays, and links into the report for the detail). Only a web report has
     sections; an A4 report is linked whole from the card's button. */
  const WEB = /(^|\/)web\/batting_\d+\.html$/;
  const SEC = { sum: "Summary", vul: "Where they get out", score: "How they score", llp: "Line, length and pace" };
  const secHref = (b, g, s) => b.report && WEB.test(b.report) && SEC[s] ? `${b.report}?scope=${encodeURIComponent(g)}#${g}-${s}` : "";
  const goTitle = s => `${SEC[s]}, in the report`;
  function fig(v, k, s, href, sec) {
    const inner = `<div class="v">${v}</div><span class="k">${k}</span>${s ? `<span class="s">${s}</span>` : ""}`;
    return href ? `<a class="fig go" href="${esc(href)}" title="${esc(goTitle(sec))}">${inner}</a>` : `<div class="fig">${inner}</div>`;
  }
  const SIDE = { leg: "Runs on the leg side", off: "Runs on the off side", straight: "Runs straight", v: "Runs in the V" };
  const SLOW_MIN = 10;      // slower balls a false-shot rate needs before it is shown as a figure
  // Drawn however few the balls (Tom, 10-11-2026): the balls figure states the sample. Only the plan
  // line, a claim, still needs PK.minBalls.
  // False v slower ball sits beside the short ball on the Pace pack (Tom, 10-11-2026), from
  // build_shot_types.py: coded slower balls, the count under the rate.
  function figures(t, sh, to) {
    if (!t) return "";
    const slow = shortBall() && sh && sh.slow;
    const cls = !shortBall() ? "figs f5" : slow ? "figs fn" : "figs";
    const outs = `${n(t.n_out)} dismissal${t.n_out === 1 ? "" : "s"}`;
    // a figure with a value links to the section it is read from; an n/a links nowhere
    const f = (v, k, s, sec) => fig(v, k, s, v === NA ? "" : to(sec), sec);
    // the overview states these three as text ("leg (56% of runs)", "13% false (73 balls) — vs all
    // pace", "Caught (62%)"): the number is the figure, the rest its label and sample
    const area = /^(\S+) \((\d+)% of runs\)/.exec(t.area || "");
    const short = /^(\d+)% false \((\d+) balls\)(.*)$/.exec(t.short || "");
    const top = /^(.+) \((\d+)%\)$/.exec(t.top_out || "");
    return `<div class="${cls}"${slow ? ' style="--n:7"' : ""}>${f(n(t.balls), "balls", "", "sum")}`
      + f(t.bpd ? Math.round(t.bpd) : NA, "balls per dismissal", outs, "vul")
      + f(t.false_pct != null ? Number(t.false_pct).toFixed(1) + "%" : NA, "false shots", "", "score")
      + (area ? f(area[2] + "%", SIDE[area[1].toLowerCase()] || "Runs " + esc(area[1]), "", "score") : fig(NA, "scores mostly"))
      + (shortBall() ? (short ? f(short[1] + "%", "false v short ball", `${n(+short[2])} balls${/all pace/.test(short[3]) ? " · all pace" : ""}`, "llp")
        : fig(NA, "false v short ball", "under 40 balls")) : "")
      + (slow ? f(slow[0] >= SLOW_MIN ? Math.round(slow[1]) + "%" : NA, "false v slower ball", `${n(slow[0])} ball${slow[0] === 1 ? "" : "s"}`, "llp") : "")
      + (top ? f(top[2] + "%", "out " + esc(/^lbw$/i.test(top[1]) ? "LBW" : top[1].toLowerCase()), "of " + outs, "vul") : fig(NA, "most often out")) + `</div>`;
  }

  // ── sweeps against spin, ramps against pace (build_shot_types.py, Tom 10-11-2026) ─────────
  // The sweep colours are the hub packs' own, so a coach sees the same key in both places.
  const SHOT = { sweep: ["Sweep", "#2a78d6"], reverse: ["Reverse sweep", "#eb6834"], slog: ["Slog sweep", "#1baf7a"],
    ramp: ["Ramp", ""], reverse_ramp: ["Reverse ramp", ""] };
  const TYPE = { right_pace: "right-arm pace", left_pace: "left-arm pace", off_spin: "off spin", leg_spin: "leg spin",
    left_orthodox: "left-arm orthodox", left_unorthodox: "left-arm wrist spin" };
  const many = (v, w) => `${n(v)} ${w}${v === 1 ? "" : "s"}`;
  function shotsBlock(sh, g, href) {
    if (!sh || PK.pack !== "spin") return "";       // ramps are a line in the scouting notes (Tom, 07-12-2026)
    const kinds = Object.entries(sh.kinds || {});
    const cells = kinds.map(([k, [c, runs, outs]]) => {
      const sr = c ? ` · SR ${Math.round(100 * runs / c)}` : "";
      const sw = SHOT[k][1] ? `<i style="background:${SHOT[k][1]}"></i>` : "";
      return fig(`${(100 * c / sh.balls).toFixed(1)}%<small class="ln">${many(c, "ball")} · ${many(runs, "run")}${sr} · ${outs} out</small>`,
        `${sw}${esc(SHOT[k][0])}`, "", href, "score");
    }).join("");
    return `<div class="shots"><span class="lbl">${PK.pack === "spin" ? "Sweeps" : "Ramps"} v ${esc(TYPE[g] || labelOf(g))}</span>`
      + `<div class="figs fn" style="--n:${kinds.length}">${cells}</div></div>`;   // no caption (Tom, 10-11-2026)
  }
  // Every scoring sweep as one line from the striker, coloured by the sweep, no dot at the end.
  // Drawn as the hub's wheel: the bowler at the bottom, a right-hander's off side on the left. The
  // angle is batter-relative, positive to the off side for either hand.
  function sweepsPanel(b, sh, g) {
    const lhb = /^l/i.test(b.hand || "");
    const p = ['<circle cx="0" cy="0" r="1.005" fill="#fcfcfb" stroke="#0d5b3b" stroke-width=".012"/>',
      '<circle cx="0" cy="0" r=".42" fill="none" stroke="#c9d6cd" stroke-width=".008" stroke-dasharray=".03 .025"/>',
      '<rect x="-.035" y="-.09" width=".07" height=".18" fill="#d8c08a" stroke="#b89a5c" stroke-width=".006"/>'];
    const count = {};
    sh.lines.forEach(([k, a, l, r]) => {
      count[k] = (count[k] || 0) + 1;
      const rad = Math.min(l, 103) / 100, t = a * Math.PI / 180;
      const x = ((lhb ? 1 : -1) * Math.sin(t) * rad).toFixed(4), y = (Math.cos(t) * rad).toFixed(4);
      p.push(`<g><title>${esc(SHOT[k][0])} · ${many(r, "run")}</title><line x1="0" y1="0" x2="${x}" y2="${y}" stroke="${SHOT[k][1]}" stroke-width=".013" stroke-linecap="round" opacity=".9"/>`
        + `<line x1="0" y1="0" x2="${x}" y2="${y}" stroke="transparent" stroke-width=".05"/></g>`);
    });
    const [left, right] = lhb ? ["LEG", "OFF"] : ["OFF", "LEG"];
    p.push(`<text x="-.98" y="-.93" font-size=".07" fill="#5a6b61" font-weight="600">${left}</text>`
      + `<text x=".98" y="-.93" font-size=".07" fill="#5a6b61" font-weight="600" text-anchor="end">${right}</text>`);
    const leg = Object.keys(SHOT).filter(k => count[k]).map(k =>
      `<span><i style="background:${SHOT[k][1]}"></i>${esc(SHOT[k][0])} <b>${count[k]}</b></span>`).join("");
    // the field drawing's own frame, so the ground is the same size whichever view is showing
    return `<svg class="sweeps" viewBox="-1.12 -1.12 2.24 2.24" role="img" aria-label="Every scoring sweep by ${esc(b.name)}, coloured by the sweep">${p.join("")}</svg>`
      + `<div class="sleg">${leg}</div><p class="cap">Every scoring sweep v ${esc(TYPE[g] || labelOf(g))}, one line each</p>`;
  }

  /* One panel for both kinds of field (Tom, 04-10-2026): the label and any tags across the top, the
     field, the options to switch between underneath, then the spare. A coaches' field takes the
     place of the auto-generated one once any is saved; its chips are the saved options. */
  function fieldPanel(b, g, row) {
    const link = plannerHref(b.id, g), key = b.id + "|" + g;
    const saved = savedFor(b.id, g);
    let label, linkText, options;                      // options: [{name, plan, tags, spare, title}]
    const autos = (row && row.fields || []).filter(c => c.fielders && c.fielders.length);
    const coachOpt = f => ({ name: f.name, plan: f.plan, tags: (f.phase ? [f.phase] : []).concat(f.tags || []),
      spare: spareOf(f.plan), coach: true,
      title: `Set by ${f.updated_by || f.owner_name || ""} · ${dayFirst(f.updated_utc)}${f.private ? " · private draft" : ""}` });
    // the build names no spare (Tom, atq 09-12-2026): a spare is the coach's, on a saved field or in the key fielders
    const autoOpt = c => ({ name: c.label, plan: { fielders: c.fielders, arrows: [] }, tags: [], spare: "", title: c.basis || "" });
    if (autos.some(c => c.slot)) {
      /* White-ball (30-10-2026): every auto field was seeded into the planner in its own slot, so it
         reads as the planner does. A field saved in a slot replaces that one, a slot a coach deleted
         stays gone, the coaches' other fields follow. A field saved in a slot that is no longer
         seeded (the ODI most-set alternatives, 10-11-2026) still shows in its slot's place. */
      const st = state.planner[g] || {};
      const slotOf = f => f.seed || (f.option1 ? "option1" : "");
      const gone = s => s === "option1" ? (st.option1Saved || []).includes(b.id) : (st.seededSaved || []).includes(`${b.id}|${s}`);
      const rank = s => { const i = SLOTS.indexOf(s); return i < 0 ? SLOTS.length : i; };
      const slots = [...new Set(autos.map(c => c.slot).concat(saved.map(slotOf).filter(Boolean)))]
        .sort((p, q) => rank(p) - rank(q));
      options = [];
      slots.forEach(s => {
        const got = saved.find(f => slotOf(f) === s), c = autos.find(a => a.slot === s);
        if (got) options.push(coachOpt(got));
        else if (c && !gone(s)) options.push(autoOpt(c));
      });
      options = options.concat(saved.filter(f => !slotOf(f)).map(coachOpt));
      linkText = saved.length ? "Open in the planner" : "Set a field in the planner";
    } else if (saved.length) {
      label = "Coaches' field"; linkText = "Open in the planner";
      options = saved.map(coachOpt);
    } else {
      label = "Auto-generated field"; linkText = "Set a field in the planner";
      options = autos.map(autoOpt);
    }
    if (!options.length)
      return `<div class="fhead"><span class="lbl">Field</span>${link ? `<a href="${link}">${linkText}</a>` : ""}</div>`
        + `<p class="fnone">No field yet — ${PK.autoFields === false ? "fields are generated for Tests only"
          : row && row.balls ? "too few balls vs " + esc(labelOf(g)) + " to generate one" : "no record vs " + esc(labelOf(g))}, and none set by the coaches.</p>`;
    const i = Math.min(state.chip[key] || 0, options.length - 1), o = options[i];
    if (!label) label = o.coach ? "Coaches' field" : "Auto-generated field";
    return `<div class="fhead"><span class="lbl">${label}</span>`
      + `<span class="ftags">${o.tags.map(t => `<span class="tag">${esc(t)}</span>`).join("")}</span>`
      + (link ? `<a href="${link}">${linkText}</a>` : "") + `</div>`
      + `<svg viewBox="-1.12 -1.12 2.24 2.24" data-plan='${esc(JSON.stringify(o.plan))}' data-hand="${esc(b.hand)}" role="img" aria-label="${esc(o.name)} for ${esc(b.name)}"></svg>`
      + `<div class="chips">${options.map((c, k) => `<button type="button" class="${k === i ? "on" : ""}" data-chip="${k}"${c.title ? ` title="${esc(c.title)}"` : ""}>${esc(c.name)}</button>`).join("")}</div>`
      + (o.spare ? `<div class="setline"><span><b>Spare</b>${esc(o.spare)}</span></div>` : "");
  }

  /* The scouting notes, one fact per line (Tom, 07-12-2026). The build writes the plan as one
     sentence, "Lowest average: <b>full</b> 20.0 · <b>pitching on the stumps</b> 45.7 (overall 37.9) ·
     …": each part is a line here, the overall average its own, and a pace card's ramps the last. */
  // Each line comes back with the report section it is read from: [line, section].
  function scoutLines(row, g) {
    let p = String(row.plan || "").trim().replace(/\.$/, "");
    const out = [];
    const lead = /^(ODI record, not Test \([^)]*\))\.\s*/.exec(p);
    if (lead) { out.push([lead[1], ""]); p = p.slice(lead[0].length); }   // the ODI plan is not in the Test report
    const low = /^Lowest average: /.test(p);
    if (low) p = p.replace(/^Lowest average: /, "");
    let overall = "";
    p = p.replace(/ \(overall ([\d.]+)\)/, (m, v) => { overall = v; return ""; });
    // the length and line tables, with the lowest average shaded, are in Where they get out
    const at = lead ? "" : "vul";
    p.split(" · ").map(s => s.trim()).filter(Boolean).forEach((s, i) => {
      const fact = s.replace(/^(<b>.*?<\/b>) ([\d.]+)/, "$1, $2");
      if (low && i === 0) out.push(["Lowest average by length: " + fact, at]);
      else if (low && /^<b>pitching /.test(s)) out.push(["Lowest average by line: " + fact, at]);
      else out.push([low ? "Average when " + fact : fact.charAt(0).toUpperCase() + fact.slice(1), at]);
    });
    if (overall) out.push([`Average against ${esc(TYPE[g] || labelOf(g))}: ${overall}`, lead ? "" : "sum"]);
    const sh = row.shots;
    if (sh && PK.pack !== "spin" && sh.kinds) {
      const part = (k, word) => { const x = sh.kinds[k]; if (!x) return "";
        return x[0] ? `${word}: ${many(x[0], "ball")} in ${n(sh.balls)}, ${x[1] ? many(x[1], "run") : "no runs"}${x[2] ? ", " + x[2] + " out" : ""}` : `No ${word.toLowerCase()}`; };
      const ramps = [part("ramp", "Ramps"), part("reverse_ramp", "Reverse ramps")].filter(Boolean).join(". ");
      if (ramps) out.push([ramps, "score"]);
    }
    return out;
  }

  /* The key fielders a coach picked for this batter and technique in Set Field Plans (the planner's
     notes store, pack `kf_<type>`: "S:3" slips, "K:" a key fielder, "O:" one out, "P:" a spare, several
     allowed, Tom atq 09-12-2026). Read as saved, in the order the planner wrote them. */
  function keyFielders(id, g) {
    const saved = ((state.kf[g] || {}).notes || {})[id], p = { slips: 0, K: [], O: [], P: [] };
    ((saved && saved.notes) || []).forEach(l => { const m = /^([SKOP]):(.+)$/.exec(String(l)); if (!m) return;
      if (m[1] === "S") p.slips = Math.max(0, Math.min(6, parseInt(m[2], 10) || 0)); else p[m[1]].push(m[2].toLowerCase()); });
    const inn = (p.slips ? [p.slips + (p.slips === 1 ? " slip" : " slips")] : []).concat(p.K).join(", ");
    if (!inn && !p.O.length && !p.P.length) return "";
    return `<div class="kfl"><span class="lbl">Key fielders</span>`
      + (inn ? `<p>${esc(inn.charAt(0).toUpperCase() + inn.slice(1))}</p>` : "")
      + (p.O.length ? `<p><b>Out</b>${esc(p.O.join(", "))}</p>` : "") + (p.P.length ? `<p><b>Spare</b>${esc(p.P.join(", "))}</p>` : "") + `</div>`;
  }

  /* The pitch map, beehive and wheel (hub_cards.js, the player pack cards' own), opened on a card on
     demand (Tom, atq 09-12-2026). The page redraws every card on any switch, so a block is made once
     per batter and technique and the same element is put back after each redraw: the display, the
     filters, a picked cell and picked balls all survive. Sweeps are a filter on it for a spin type. */
  // PK.balls names the ball files the build copied to ../balls/, by batter and technique, with each file's hash
  const PICS = new Map(), BALLS = PK.balls || {};
  let opening = null;            // the block a click has just asked to open, which opens smoothly
  const hasPics = (id, g) => !!BALLS[id + "|" + g];
  const SPIN = { off_spin: 1, leg_spin: 1, left_orthodox: 1, left_unorthodox: 1 };
  const picsOpen = (id, g) => hasPics(id, g) && !!(state.pics && state.pics[id + "|" + g]);
  function picsBlock(id, g) {
    const k = id + "|" + g;
    if (!PICS.has(k)) {
      const type = TYPE[g] || labelOf(g), d = document.createElement("div");
      d.className = "bw";
      d.dataset.src = `../balls/bat_${id}_${g}.json?v=${BALLS[k]}`;
      d.dataset.title = "Their batting against " + type; d.dataset.wk = "Dismissals";
      d.dataset.of = "faced from " + type; d.dataset.runs = "Where they score";
      if (SPIN[g]) d.dataset.sweeps = "1";
      PICS.set(k, d);
    }
    return PICS.get(k);
  }
  function card(b) {
    const g = state.g, row = b.groups[g] || {}, thin = (row.balls || 0) < PK.minBalls;
    const notes = (notesFor(b.id, g) || []).map(x => String(x).replace(/^\s*[-•]\s*/, "").trim()).filter(Boolean);
    let plan;
    if (row.error) plan = `<p class="plan"><span class="thin">Profile could not be built — a pipeline failure, not a gap in their record.</span></p>`;
    else if (!row.balls) plan = `<p class="plan"><span class="thin">No record vs ${esc(labelOf(g))}.</span></p>`;
    else if (thin) plan = `<p class="plan"><span class="thin">Only ${n(row.balls)} balls faced vs ${esc(labelOf(g))} — too little to set a plan from.</span></p>`;
    else { const lines = scoutLines(row, g);
      plan = lines.length ? `<ul class="sl">${lines.map(([l, s]) => { const h = secHref(b, g, s);
        return `<li>${h ? `<a class="go" href="${esc(h)}" title="${esc(goTitle(s))}">${l}</a>` : l}</li>`; }).join("")}</ul>`
        : `<p class="plan"><span class="thin">No clear length or line target.</span></p>`; }
    // what the figures are read from, after the notes and small (Tom, 07-12-2026): a short Test record
    // read with first-class cricket, a batter read from their domestic one-day cricket
    const foot = row.note && row.balls ? `<p class="foot">Sample: ${esc(row.note)}</p>` : "";
    const head =b.head ? `<img src="${esc(b.head)}" alt="" loading="lazy">` : `<span class="rav">${esc(b.initials)}</span>`;
    // name, the figures, the coaches' notes, then the scouting notes the build writes (Tom, 04-10-2026:
    // the coaches' notes matter most, so they sit above the generated ones)
    return `<article class="pcard" data-b="${esc(b.id)}" id="b${esc(b.id)}">
      <div>
        <div class="who">${head}<div><h3>${esc(b.name)}${b.tier ? `<span class="tier ${esc(b.tier)}">${esc(b.chip)}</span>` : ""}</h3><div class="hand">${esc(b.hand)}${b.role ? " · " + esc(b.role) : ""}</div></div></div>
        ${figures(row.threat, row.shots, s => secHref(b, g, s))}
        <div class="notes"><span class="lbl">Coaches' notes${notesFrom(b.id, g)}</span>${notes.length ? `<ul>${notes.map(x => `<li>${esc(x)}</li>`).join("")}</ul>` : `<p class="none">None yet${PK.planner ? " — add them in the planner." : "."}</p>`}</div>
        <div class="scout"><span class="lbl">Scouting notes</span>${plan}${foot}</div>
        ${shotsBlock(row.shots, g, secHref(b, g, "score"))}
        <div class="acts">${row.balls && hasPics(b.id, g) ? `<button type="button" class="pbtn${picsOpen(b.id, g) ? " on" : ""}" data-pics="1">${picsOpen(b.id, g) ? "Hide pitch visuals" : "Pitch visuals"}</button>` : ""}${row.vision && row.balls && !thin ? `<a href="${esc(row.vision)}">${PLAY} Vision</a>` : ""}${b.report ? `<a class="solid" href="${esc(b.report)}">View report</a>` : ""}</div>
      </div>
      <div class="fieldp">${hasPics(b.id, g) ? fieldPanel(b, g, row) : rightPanel(b, g, row)}${keyFielders(b.id, g)}</div>
      ${row.balls && picsOpen(b.id, g) ? `<div class="pband hp" data-pband="${esc(b.id + "|" + g)}"></div>` : ""}
    </article>`;
  }

  // The field panel, with a Field | Sweeps switch on a Spin card that has a sweep to draw (Tom,
  // 10-11-2026): the card keeps its height, the wheel takes the field's place while it is shown.
  function rightPanel(b, g, row) {
    const sh = row.shots;
    if (PK.pack !== "spin" || !sh || !sh.lines || !sh.lines.length) return fieldPanel(b, g, row);
    const view = state.view[b.id + "|" + g] === "sweeps" ? "sweeps" : "field";
    const btn = (v, t) => `<button type="button" class="${view === v ? "on" : ""}" data-view="${v}">${t}</button>`;
    return `<div class="chips pview">${btn("field", "Field")}${btn("sweeps", "Sweeps")}</div>`
      + (view === "sweeps" ? sweepsPanel(b, sh, g) : fieldPanel(b, g, row));
  }

  function render() {
    const box = document.getElementById("pk-cards");
    // Withdrawn last: out of the squad, kept here for the coaches' notes on them (Tom, 13-11-2026)
    const tiers = [["xi", "Most likely XI"], ["squad", "In the squad"], ["fringe", "Fringe / outside chance"], ["", "Batters"],
                   ["withdrawn", "Withdrawn"]];
    box.innerHTML = tiers.map(([t, h]) => { const bs = PK.batters.filter(b => (b.tier || "") === t);
      return bs.length ? `<h2 class="tier ${t || "squad"}">${h}<span>${bs.length}</span></h2>` + bs.map(card).join("") : ""; }).join("");
    box.querySelectorAll("svg[data-plan]").forEach(s => {
      if (FPd) FPd.drawField(s, JSON.parse(s.dataset.plan), s.dataset.hand);
      else s.outerHTML = '<p class="fnone">The field could not be drawn (the planner script did not load).</p>';
    });
    box.querySelectorAll("[data-chip]").forEach(x => x.addEventListener("click", () => {
      state.chip[x.closest(".pcard").dataset.b + "|" + state.g] = +x.dataset.chip; render(); }));
    // the block opens and closes smoothly on its button (Tom, 10-12-2026), and is kept as it was
    // through a redraw of the cards
    box.querySelectorAll("[data-pband]").forEach(h => { const [id, g] = h.dataset.pband.split("|"), d = picsBlock(id, g), fresh = opening === id + "|" + g;
      h.appendChild(d);
      if (!window.HubCards) { h.innerHTML = '<p class="fnone">The pitch visuals could not be drawn (their script did not load).</p>'; return; }
      if (!d.dataset.mounted) HubCards.mount(d, { reveal: fresh });
      else if (!d.dataset.empty) { d.hidden = false; if (fresh && HubCards.reveal) HubCards.reveal(d); } });
    opening = null;
    box.querySelectorAll("[data-pics]").forEach(x => x.addEventListener("click", () => {
      const k = x.closest(".pcard").dataset.b + "|" + state.g, d = PICS.get(k); state.pics = state.pics || {};
      if (!state.pics[k]) { state.pics[k] = true; opening = k; render(); return; }
      const shut = () => { state.pics[k] = false; render(); };
      if (d && window.HubCards && HubCards.conceal) { x.disabled = true; HubCards.conceal(d, shut); } else shut(); }));
    document.querySelectorAll(".seg button").forEach(x => x.classList.toggle("on", x.dataset.g === state.g));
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
  document.querySelectorAll(".seg button").forEach(x => x.addEventListener("click", () => { state.g = x.dataset.g; render(); }));
  render();
  squadOrder(PK.batters, PK.planner, "bat");

  // the planner's current notes and fields for every sub-type this pack covers
  if (PK.planner && window.fetch) {
    subs().forEach(g => {
      fetch(`/fields/${encodeURIComponent(PK.planner)}/api/fields?pack=${encodeURIComponent(g)}&carry=shown`, { credentials: "same-origin", cache: "no-store" })
        .then(r => r.ok ? r.json() : null)
        .then(d => { if (d) { state.planner[g] = d; render(); } })
        .catch(() => {});
      fetch(`/fields/${encodeURIComponent(PK.planner)}/api/fields?pack=${encodeURIComponent("kf_" + g)}`, { credentials: "same-origin", cache: "no-store" })
        .then(r => r.ok ? r.json() : null)
        .then(d => { if (d) { state.kf[g] = d; render(); } })
        .catch(() => {});
    });
  }
})();
