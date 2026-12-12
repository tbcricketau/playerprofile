/* The scouting reports as web pages (report_web.py). Inlined into each page.

   The page is written whole by the build; this script does only what a page cannot know when it is built:
     - which scope is on show (all batters, one hand, one bowler type), and the toggles inside a section;
     - the jump strip, which goes to the section of the scope on show;
     - the coaches' notes and fields, fetched from the field planner when the page opens (shared ones
       only — the same rule as the packs, hub_pack.js).

   Fields are drawn by the planner's own code (/static/fields.js, window.FieldPlanner.drawField). */
(function () {
  "use strict";
  const HP = window.HP || {};
  const FP = window.FieldPlanner;
  const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  // ── the scope switch ─────────────────────────────────────────────────────────────────────
  const scopes = Array.from(document.querySelectorAll(".scope"));
  let scope = (scopes[0] && scopes[0].dataset.scope) || "all";
  function show(k, keepPlace) {
    if (!scopes.some(s => s.dataset.scope === k)) return;
    // keep the reader on the section they were reading when they change scope
    let at = null;
    if (keepPlace) {
      const cur = document.querySelector(`.scope[data-scope="${scope}"]`);
      const secs = cur ? Array.from(cur.querySelectorAll(".sx")) : [];
      const top = secs.find(s => s.getBoundingClientRect().bottom > 70);
      if (top) at = top.id.split("-").slice(1).join("-");
    }
    scope = k;
    scopes.forEach(s => { s.hidden = s.dataset.scope !== k; });
    mountScope(k);
    document.querySelectorAll(".seg [data-scope]").forEach(b => {
      b.classList.toggle("on", b.dataset.scope === k);
      b.setAttribute("aria-selected", b.dataset.scope === k ? "true" : "false");
    });
    // a chip for a section this scope does not carry is hidden (By bowler type is all bowling only)
    document.querySelectorAll(".jump a[data-to]").forEach(a => {
      a.href = `#${k}-${a.dataset.to}`;
      a.hidden = !document.getElementById(`${k}-${a.dataset.to}`);
    });
    const u = new URL(location.href);
    if (k === scopes[0].dataset.scope) u.searchParams.delete("scope"); else u.searchParams.set("scope", k);
    history.replaceState(null, "", u.pathname + u.search + (at ? `#${k}-${at}` : ""));
    if (at) { const el = document.getElementById(`${k}-${at}`); if (el) el.scrollIntoView(); }
  }
  document.querySelectorAll(".seg [data-scope]").forEach(b => b.addEventListener("click", () => show(b.dataset.scope, true)));
  document.querySelectorAll(".jump a[data-to]").forEach(a => { a.hidden = !document.getElementById(`${scope}-${a.dataset.to}`); });
  const want = decodeURIComponent(location.hash.slice(1));
  const asked = new URLSearchParams(location.search).get("scope");
  if (asked) show(asked, false);
  else if (want) {                                // an old link to a section of another scope
    const m = want.split("-")[0];
    if (m !== scope) show(m, false);
  }

  mountScope(scope);

  /* A link into a section (each figure and scouting line on a Scouting card, Tom atq 11-12-2026).
     Switching scope above drops the hash, so it goes back and the page goes there. A section the tab
     does not carry (a thin tab has a summary and little else) goes to the tab's summary. The pitch
     visuals above it draw when their file arrives, so the section is kept in view while the page
     settles, until the reader scrolls. */
  if (want) {
    let el = document.getElementById(want);
    if (!el || el.closest(".scope[hidden]")) el = document.getElementById(`${scope}-sum`);
    if (el && el.id !== `${scopes[0] && scopes[0].dataset.scope}-sum`) {
      history.replaceState(null, "", location.pathname + location.search + "#" + el.id);
      el.scrollIntoView();
      let moved = false;
      const stop = () => { moved = true; };
      ["wheel", "touchstart", "keydown", "mousedown"].forEach(e => addEventListener(e, stop, { once: true, passive: true }));
      const t0 = Date.now(), main = document.querySelector("main") || document.body;
      if (window.ResizeObserver) {
        const ro = new ResizeObserver(() => { if (moved || Date.now() - t0 > 5000) ro.disconnect(); else el.scrollIntoView(); });
        ro.observe(main);
      }
    }
  }

  /* ── pitch visuals: the cards' own block (hub_cards.js, /coach/cards.js), mounted when its tab is
     first shown, from the page's ball file (Tom, atq 10-12-2026) ── */
  function mountScope(k) {
    const HC = window.HubCards;
    if (!HC) return;
    document.querySelectorAll(`.scope[data-scope="${k}"] .bw[data-src]`).forEach(el => HC.mount(el));
  }

  /* ── a table row's balls, played from the same file (Tom, atq 10-12-2026). Each row carries its
     filter (`data-w`: ball fields, a [low, high] pair a range); the tab adds its own part of the
     record, as its pitch visuals do. The newest balls with vision play, up to the cards' limit. ── */
  const scopeOnly = k => k === "all" ? { all: 1 } : HP.kind === "bowler" ? { h: k } : { g: k };
  const fits = (b, f) => Object.keys(f).every(key => {
    const v = f[key], x = b[key];
    if (key === "all") return !b.na;
    if (Array.isArray(v)) return x != null && x >= v[0] && x <= v[1];
    return String(x == null ? "" : x) === String(v);
  });
  const day = b => { const [d, m, y] = String(b.d || "").split("-").map(Number); return (y || 0) * 10000 + (m || 0) * 100 + (d || 0); };
  const tabWord = k => { const b = document.querySelector(`.seg [data-scope="${k}"]`); return b ? b.textContent.trim() : ""; };
  if (HP.balls && window.HubCards && document.querySelector("[data-w]")) {
    window.HubCards.load(HP.balls).then(D => {
      if (!D || !D.balls) return;
      const MAX = window.HubCards.WATCH_MAX || 40;
      // a table row's mark goes before its label, a Threat card's before its heading
      document.querySelectorAll("tr[data-w], .z[data-w]").forEach(tr => {
        const cell = tr.tagName === "TR" ? tr.cells[0] : tr.querySelector(".k");
        if (!cell) return;
        let f = {};
        try { f = JSON.parse(tr.dataset.w || "{}"); } catch (e) { return; }
        const sc = tr.closest(".scope"), k = sc ? sc.dataset.scope : "all", only = scopeOnly(k);
        const film = D.balls.filter(b => b.u && fits(b, only) && fits(b, f)).sort((p, q) => day(q) - day(p));
        if (!film.length) return;
        const label = tr.tagName === "TR" ? cell.textContent.trim()
          : cell.textContent.trim() + ": " + ((tr.querySelector(".v") || {}).textContent || "").trim();
        const n = Math.min(film.length, MAX), what = label + (k === "all" ? "" : " · " + tabWord(k));
        const btn = document.createElement("button");
        btn.type = "button"; btn.className = "wbtn"; btn.textContent = "▶";
        btn.title = "Watch " + (n < film.length ? `the newest ${n} of ${film.length}` : `${film.length}`) + " with vision";
        btn.setAttribute("aria-label", btn.title + ": " + what);
        btn.addEventListener("click", () => window.HubCards.play(film.slice(0, n), what));
        cell.insertBefore(btn, cell.firstChild);
        tr.classList.add("wr");
      });
      // a grid's cell plays its own balls (shot by length, 12-12-2026): the row's length and the
      // column's shot, named from the row heading and the column heading
      document.querySelectorAll("td[data-w]").forEach(td => {
        let f = {};
        try { f = JSON.parse(td.dataset.w || "{}"); } catch (e) { return; }
        const sc = td.closest(".scope"), k = sc ? sc.dataset.scope : "all", only = scopeOnly(k);
        const film = D.balls.filter(b => b.u && fits(b, only) && fits(b, f)).sort((p, q) => day(q) - day(p));
        if (!film.length) return;
        const tbl = td.closest("table"), row = td.parentElement.cells[0];
        const rl = row && row.firstChild ? String(row.firstChild.textContent || "").trim() : "";
        const hc = tbl && tbl.tHead ? tbl.tHead.rows[0].cells[td.cellIndex] : null;
        const n = Math.min(film.length, MAX);
        const what = [rl, hc ? hc.textContent.trim() : ""].filter(Boolean).join(" · ") + (k === "all" ? "" : " · " + tabWord(k));
        td.classList.add("wc");
        td.tabIndex = 0;
        td.setAttribute("role", "button");
        td.title = "Watch " + (n < film.length ? `the newest ${n} of ${film.length}` : `${film.length}`) + " with vision";
        td.setAttribute("aria-label", td.title + ": " + what);
        const go = () => window.HubCards.play(film.slice(0, n), what);
        td.addEventListener("click", go);
        td.addEventListener("keydown", e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); go(); } });
      });
      // the How out ground: a catch dot, a way out in the bar or in its key (Tom, 12-12-2026)
      document.querySelectorAll("g.pl[data-w], .hbar [data-w], .vkey [data-w]").forEach(el => {
        let f = {};
        try { f = JSON.parse(el.getAttribute("data-w") || "{}"); } catch (e) { return; }
        const sc = el.closest(".scope"), k = sc ? sc.dataset.scope : "all", only = scopeOnly(k);
        const film = D.balls.filter(b => b.u && fits(b, only) && fits(b, f)).sort((p, q) => day(q) - day(p));
        if (!film.length) return;
        const n = Math.min(film.length, MAX), what = (el.getAttribute("data-lab") || "") + (k === "all" ? "" : " · " + tabWord(k));
        const t = "Watch " + (n < film.length ? `the newest ${n} of ${film.length}` : `${film.length}`) + " with vision";
        el.classList.add("wk");
        el.setAttribute("tabindex", "0");
        el.setAttribute("role", "button");
        el.setAttribute("aria-label", t + ": " + what);
        if (el.tagName.toLowerCase() !== "g") el.title = t;
        const go = () => window.HubCards.play(film.slice(0, n), what);
        el.addEventListener("click", go);
        el.addEventListener("keydown", e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); go(); } });
      });
    });
  }

  // By bowler type: the tick box that splits each type by over and round the wicket (12-12-2026)
  document.querySelectorAll(".orwrap .orsw input").forEach(cb => cb.addEventListener("change", () => {
    cb.closest(".orwrap").classList.toggle("split", cb.checked);
  }));

  // ── the toggles inside a section (hands, Dots / Density) ─────────────────────────────────
  document.querySelectorAll("[data-switch]").forEach(box => {
    const bar = box.querySelector(":scope > .bar-row");
    const btns = bar ? Array.from(bar.querySelectorAll("[data-pane]")) : [];
    const ps = Array.from(box.querySelectorAll(":scope > .pane"));
    btns.forEach(b => b.addEventListener("click", () => {
      btns.forEach(x => x.classList.toggle("on", x === b));
      ps.forEach((p, i) => { p.hidden = i !== +b.dataset.pane; });
    }));
  });

  // ── fields ───────────────────────────────────────────────────────────────────────────────
  const state = { packs: {}, pick: {} };
  const EST = "Estimated from the data";
  function dayFirst(iso) {
    if (!iso) return "";
    const d = new Date(iso.endsWith("Z") ? iso : iso + "Z");
    if (isNaN(d)) return "";
    const p = n => String(n).padStart(2, "0");
    return `${p(d.getDate())}-${p(d.getMonth() + 1)}-${d.getFullYear()}`;
  }
  const coachOpt = f => ({ name: f.name, plan: f.plan, set: true,
    cap: ["Set by the coaches"].concat(f.phase ? [f.phase] : [], f.tags || [], dayFirst(f.updated_utc) ? [dayFirst(f.updated_utc)] : []).join(" · ") });
  const autoOpt = c => ({ name: c.name, plan: { fielders: c.fielders, arrows: [] }, cap: EST });   // no build-named spare (09-12-2026)

  /* As the packs: a coaches' field saved in a category replaces the estimate, a category the
     coaches deleted stays gone, any other field they set follows. A batter's fields read the same
     way when they carry planner slots (white-ball, 30-10-2026). A coaches' field saved in a slot
     that is no longer seeded (the ODI most-set alternatives, 10-11-2026) still shows in its place. */
  const SLOTS = ["option1", "c2", "c3", "c4", "c5", "c6", "c7", "c8"];
  function options(box) {
    const bid = box.dataset.fb, auto = JSON.parse(box.dataset.opts || "[]"), st = state.packs[box.dataset.pack];
    const mine = ((st && st.saved) || []).filter(f => f.batter_id === bid && !f.private);
    if (box.dataset.kind === "bowler" || auto.some(c => c.slot)) {
      const slotOf = f => f.seed || (f.option1 ? "option1" : "");
      const gone = s => s === "option1" ? ((st && st.option1Saved) || []).includes(bid) : ((st && st.seededSaved) || []).includes(`${bid}|${s}`);
      const rank = s => { const i = SLOTS.indexOf(s); return i < 0 ? SLOTS.length : i; };
      const slots = [...new Set(auto.map(c => c.slot).concat(mine.map(slotOf).filter(Boolean)))]
        .sort((a, b) => rank(a) - rank(b));
      const out = [];
      slots.forEach(s => {
        const got = mine.find(f => slotOf(f) === s), c = auto.find(a => a.slot === s);
        if (got) out.push(coachOpt(got));
        else if (c && !(st && gone(s))) out.push(autoOpt(c));
      });
      return out.concat(mine.filter(f => !slotOf(f)).map(coachOpt));
    }
    const first = mine.filter(f => f.option1).concat(mine.filter(f => !f.option1));
    return first.map(coachOpt).concat(auto.map(autoOpt));
  }

  function drawFields() {
    document.querySelectorAll(".fb[data-fb]").forEach((box, n) => {
      const body = box.querySelector(".fbody");
      const opts = options(box);
      let row = box.querySelector(".row");
      if (!row) {
        row = document.createElement("div"); row.className = "row";
        const lbl = box.querySelector(".lbl"); box.insertBefore(row, lbl); row.appendChild(lbl);
      }
      const old = row.querySelector(".tg"); if (old) old.remove();
      if (!opts.length) { body.innerHTML = '<p class="fnone">No field yet.</p>'; return; }
      const key = `${box.dataset.pack}|${n}`, i = Math.min(state.pick[key] || 0, opts.length - 1), o = opts[i];
      // the buttons show with one field too: it names the field, and the boxes in a row line up (12-12-2026)
      if (opts.length) {
        const tg = document.createElement("div"); tg.className = "tg";
        tg.innerHTML = opts.map((c, k) => `<button type="button" class="${k === i ? "on" : ""}${c.set ? " set" : ""}" data-k="${k}">${esc(c.name)}</button>`).join("");
        tg.querySelectorAll("button").forEach(b => b.addEventListener("click", () => { state.pick[key] = +b.dataset.k; drawFields(); }));
        row.appendChild(tg);
      }
      body.innerHTML = `<svg viewBox="-1.12 -1.12 2.24 2.24" role="img" aria-label="${esc(o.name)}"></svg><div class="cap${o.set ? " set" : ""}">${esc(o.cap)}</div>`;
      if (FP) FP.drawField(body.querySelector("svg"), o.plan, box.dataset.hand, { labelSize: 0.066 });
      else body.innerHTML = '<p class="fnone">The field could not be drawn.</p>';
    });
  }

  // ── the coaches' notes ───────────────────────────────────────────────────────────────────
  const editHref = (pack, bid) => `/fields/${encodeURIComponent(HP.series)}/?pack=${encodeURIComponent(pack)}#b${encodeURIComponent(bid)}`;
  function notesOf(st, bid) {
    const saved = st && st.notes && st.notes[bid];
    const lines = saved ? saved.notes : (st && st.deck && st.deck[bid]);
    return (lines || []).filter(l => String(l).trim());
  }
  /* A coach sees a dashed box where nothing is written, with a way into the planner; anyone else
     sees the notes only when some are written. The players' copies in the packs carry `readOnly`
     and offer no way into the planner, to a coach either (Tom, 10-11-2026). */
  function drawNotes() {
    document.querySelectorAll("[data-notes]").forEach(el => {
      const st = state.packs[el.dataset.pack], coach = !!(st && st.canEdit) && !HP.readOnly;
      const bid = el.dataset.notes, lines = notesOf(st, bid);
      // an optional box (all bowling, one per type) shows only when written, coach or not
      if (!lines.length && (!coach || el.dataset.optional)) { el.hidden = true; return; }
      el.classList.toggle("empty", !lines.length);
      const edit = coach ? `<a href="${editHref(el.dataset.pack, bid)}">${lines.length ? "Edit in the planner" : "Add in the planner"}</a>` : "";
      el.innerHTML = `<div class="t"><b>${esc(el.dataset.title || "Coaches' notes")}${st && st.notes && st.notes[bid] && st.notes[bid].from ? " · from " + esc(st.notes[bid].from) : ""}</b>${edit}</div>`
        + (lines.length ? lines.map(l => `<p>${esc(l)}</p>`).join("") : "<p>None yet.</p>");
      el.hidden = false;
    });
  }

  /* the key fielders, out fielders and spares the coaches set in Set Field Plans, saved as notes
     under kf_<type> (S:3, K:Gully, O:Deep fine leg, P:Cover), shown read-only under the field */
  function drawKf() {
    document.querySelectorAll("[data-kf]").forEach(el => {
      const st = state.packs[el.dataset.pack], saved = st && st.notes && st.notes[el.dataset.kf];
      const p = { slips: 0, K: [], O: [], P: [] };
      ((saved && saved.notes) || []).forEach(l => { const m = /^([SKOP]):(.+)$/.exec(String(l)); if (!m) return;
        if (m[1] === "S") p.slips = Math.max(0, Math.min(6, parseInt(m[2], 10) || 0)); else p[m[1]].push(m[2].toLowerCase()); });
      const inn = (p.slips ? [p.slips + (p.slips === 1 ? " slip" : " slips")] : []).concat(p.K).join(", ");
      if (!inn && !p.O.length && !p.P.length) { el.hidden = true; return; }
      el.innerHTML = `<span class="lbl">Key fielders</span>` + (inn ? `<p>${esc(inn.charAt(0).toUpperCase() + inn.slice(1))}</p>` : "")
        + (p.O.length ? `<p><b>Out</b> ${esc(p.O.join(", "))}</p>` : "") + (p.P.length ? `<p><b>Spare</b> ${esc(p.P.join(", "))}</p>` : "");
      el.hidden = false;
    });
  }

  async function load(pack) {
    try {
      const r = await fetch(`/fields/${encodeURIComponent(HP.series)}/api/fields?pack=${encodeURIComponent(pack)}${HP.readOnly ? "" : "&carry=shown"}`,
                            { credentials: "same-origin", cache: "no-store" });
      if (r.ok) state.packs[pack] = await r.json();
    } catch (e) { /* the page stands without the planner: estimates and no notes */ }
  }

  drawFields();
  if (HP.series && window.fetch) {
    const packs = new Set();
    document.querySelectorAll("[data-pack]").forEach(el => packs.add(el.dataset.pack));
    Promise.all(Array.from(packs).map(load)).then(() => { drawNotes(); drawFields(); drawKf(); });
  }
})();
