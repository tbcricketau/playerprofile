/* The pictures on an opposition card (round 3, Tom atq 08-12-2026; round 4, 09-12-2026;
   docs/PLAYER_PACK_REDESIGN.md): the pitch map, the beehive and the wagon wheel drawn in the page
   from the balls themselves (build_card_balls.py).

   ONE switch says how all three are drawn, Balls or Heat map. Everything else is a filter and
   never changes the drawing: the result (All balls · Boundaries · Wickets or Dismissals · Sweeps on
   a spin pack), over or round the wicket, the period. In Heat map a cell or a wheel area can be
   clicked: the other pictures then show that cell's balls, in either display, until it is cleared.
   In Balls a ball can be clicked, several at a time, and watched together.

   Served as /packs/cards.js. A card page carries one <div class="bw" id="bw" data-src="balls/…json">
   and this fills it. The clips play in the page's own player (cricket_core.video's inline snippet).
   Colours are the CricViz wheel's: 1 to 3 white, four cyan, six purple, wicket red. */
(function () {
  "use strict";
  const NS = "http://www.w3.org/2000/svg";
  const el = (t, a, txt) => { const e = document.createElementNS(NS, t); for (const k in a) e.setAttribute(k, a[k]); if (txt != null) e.textContent = txt; return e; };
  let SEQ = 0;
  const K = 2.6, DENSE = 250, WATCH_MAX = 40;
  const COL = { w: "#ee4b4b", 4: "#31c1f2", 6: "#8f2fe0", run: "#ffffff", dot: "#7d8a82" }, SWC = { sweep: "#2a78d6", reverse: "#eb6834", slog: "#1baf7a" },
    SWN = { sweep: "Sweep", reverse: "Reverse sweep", slog: "Slog sweep" };
  // how they got out, a colour each. A catch is split by the coded catch position (build_card_balls._kind)
  const DK = [["bowled", "Bowled", "#ee4b4b"], ["lbw", "LBW", "#8f2fe0"], ["behind", "Caught behind", "#f0a830"], ["cordon", "Caught in the cordon", "#2456c9"],
    ["field", "Caught in the field", "#31c1f2"], ["caught", "Caught (Pos Unkwn)", "#1b8a5a"], ["stumped", "Stumped", "#e0489b"], ["other", "Other", "#5f6b64"]];
  const DC = Object.fromEntries(DK.map(([k, , c]) => [k, c])), DN = Object.fromEntries(DK.map(([k, n]) => [k, n]));
  const kind = b => DC[b.k] ? b.k : "other";
  const CAUGHT = ["behind", "cordon", "field", "caught"];
  const ROPE = .87, WOOD = "#b8894f", WOOD_D = "#8a6332", GOLD = "#f5b800";
  const mix = t => { const a = [238, 244, 238], c = [13, 91, 59]; return "rgb(" + a.map((v, i) => Math.round(v + (c[i] - v) * t)).join(",") + ")"; };
  const LEN_PACE = [[-1.6, 0, "Full toss"], [0, 2, "Yorker"], [2, 6, "Full"], [6, 8, "Good"], [8, 10, "Back of a length"], [10, 12, "Short"], [12, 14.1, "Bouncer"]];
  // spin is CricViz's set with a good length of 3.5 to 5.5 m, and the map stops at 10 m
  const LEN_SPIN = [[-1.6, 0, "Full toss"], [0, 2, "Yorker"], [2, 3.5, "Full"], [3.5, 5.5, "Good"], [5.5, 7.5, "Back of a length"], [7.5, 10.1, "Short"]];
  const SPIN_GROUPS = { off_spin: 1, leg_spin: 1, left_orthodox: 1, left_unorthodox: 1, spin: 1 };
  const HGT = [[0, .36], [.36, .71], [.71, 1.1], [1.1, 1.9]];
  const SECT = [[0, 45, "Mid-off"], [45, 90, "Cover"], [90, 135, "Point"], [135, 180, "Third man"], [-45, 0, "Mid-on"], [-90, -45, "Midwicket"], [-135, -90, "Square leg"], [-180, -135, "Fine leg"]];
  const inSect = (a, lo, hi) => a >= lo && a < hi || (hi === 180 && a === 180);

  /* A page may hold many of these (a card per batter on Scouting), and a card may be redrawn and
     mounted again, so nothing here is looked up by id: every part is found inside its own root.
     A pack card page carries one, id="bw", mounted when the script loads. Files are fetched once. */
  const FILES = new Map();
  const load = src => { if (!FILES.has(src)) FILES.set(src, fetch(src, { credentials: "same-origin" }).then(r => r.ok ? r.json() : null).catch(() => null)); return FILES.get(src); };
  /* opts (Set Field Plans, Tom atq 10-12-2026), all optional:
       band   an element elsewhere on the page that takes the pitch map and beehive, so the wheel
              stays where the block is. The page shows or hides it. Give it the class "bw".
       state  the view to open on: {disp, view, ang, per, zone}, as another block's root.hubCards.get()
              returns it. The field editor opens on what the card shows.
       empty  called when the file holds no balls or cannot be read, so the page can show what it
              had before.
       reveal open the block smoothly once it is drawn (a page that opens it on a click).
     A mounted root carries root.hubCards.get(), the view it is showing now. */
  function mount(root, opts) {
    if (!root || !root.dataset.src || root.dataset.mounted) return;
    root.dataset.mounted = "1";
    opts = opts || {};
    root.innerHTML = '<p class="cap">Loading the balls…</p>';
    load(root.dataset.src).then(d => {
      if (!d || !(d.balls || []).length) { root.innerHTML = ""; root.hidden = true; root.dataset.empty = "1"; if (opts.empty) opts.empty(); return; }
      const h0 = opts.reveal ? root.offsetHeight : 0;
      start(root, d, opts);
      if (opts.reveal) reveal(root, h0);
    });
  }

  /* Open and close a block smoothly (Tom, 10-12-2026: the pictures opened too abruptly): its height
     and a fade over about a third of a second, and none for a reader whose system asks for less
     motion. reveal(el, from) opens from `from` px (the loading line it replaces), conceal(el, done)
     closes and then hides it. */
  const CALM = () => !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
  const BOX = ["paddingTop", "paddingBottom", "marginTop", "marginBottom", "borderTopWidth"];
  function frames(el, h) {
    const cs = getComputedStyle(el), full = { height: h + "px", opacity: 1 }, none = { height: "0px", opacity: 0 };
    BOX.forEach(k => { full[k] = cs[k]; none[k] = "0px"; });
    return [none, full];
  }
  function reveal(el, from) {
    if (!el) return;
    el.hidden = false;
    if (CALM() || !el.animate) return;
    const to = el.offsetHeight;
    const [none, full] = frames(el, to);
    if (from) { none.height = from + "px"; BOX.forEach(k => { none[k] = full[k]; }); none.opacity = .3; }
    if (to <= (from || 0)) return;
    const box = el.style.boxSizing, flow = el.style.overflow;
    el.style.boxSizing = "border-box"; el.style.overflow = "hidden";
    const a = el.animate([none, full], { duration: 360, easing: "cubic-bezier(.2,.7,.2,1)" });
    // a timer as well as the event: a page drawing no frames (a background tab) never sends the event
    let over = false;
    const tidy = () => { if (over) return; over = true; a.cancel(); el.style.boxSizing = box; el.style.overflow = flow; };
    a.onfinish = tidy; setTimeout(tidy, 360 + 150);
  }
  function conceal(el, done) {
    const end = () => { if (el) el.hidden = true; if (done) done(); };
    if (!el || el.hidden || CALM() || !el.animate) return end();
    const [none, full] = frames(el, el.offsetHeight);
    const box = el.style.boxSizing, flow = el.style.overflow;
    el.style.boxSizing = "border-box"; el.style.overflow = "hidden";
    // held at nothing until it is hidden, so the full block never shows for a frame in between
    const a = el.animate([full, none], { duration: 240, easing: "cubic-bezier(.4,0,.6,1)", fill: "forwards" });
    let over = false;
    const tidy = () => { if (over) return; over = true; el.hidden = true; a.cancel(); el.style.boxSizing = box; el.style.overflow = flow; if (done) done(); };
    a.onfinish = tidy; setTimeout(tidy, 240 + 150);
  }
  /* What a ball is, and playing a list of balls in the page's own player (cricket_core.video's
     inline snippet): its playlists are a page-level binding, so a list is put in beside the reels
     and opened as one of them. Exported for the web report's table rows (10-12-2026), which play a
     row's balls from the same file as the pictures. */
  const ballWhat = b => b.w ? DN[kind(b)] : b.r === 6 ? "Six" : b.r === 4 ? "Four" : b.sw ? SWN[b.sw] + " · " + b.r + (b.r === 1 ? " run" : " runs")
    : b.r ? b.r + (b.r === 1 ? " run" : " runs") : "No run";
  function play(picked, title) {
    const items = picked.filter(b => b.u).map(b => ({ caption: ballWhat(b) + " · " + b.d, url: b.u, angles: null }));
    if (!items.length) return;
    try {
      if (typeof vmData === "function" && typeof vmOpen === "function") {
        vmData(function () { VM_PLAYLISTS.__picked = { title: title || (items.length === 1 ? "Selected ball" : "Selected balls"), items }; vmOpen("__picked", 0); });
        return;
      }
    } catch (e) { /* no player on this page: open the first clip */ }
    window.open(items[0].url, "_blank", "noopener");
  }
  window.HubCards = { mount, reveal, conceal, load, play, what: ballWhat, WATCH_MAX };
  mount(document.getElementById("bw"));

  function start(root, D, opts) {
    opts = opts || {};
    const C = { title: root.dataset.title || "", wk: root.dataset.wk || "Wickets", of: root.dataset.of || "", runs: root.dataset.runs || "Where the runs go",
      sweeps: root.dataset.sweeps === "1" };
    // the parts are found once, after they are drawn, so a part moved elsewhere on the page (opts.band)
    // is still this block's. Buttons drawn later are found inside the block.
    const R = {}, $ = k => R[k] || root.querySelector('[data-k="' + k + '"]'), FLD = "fld" + (++SEQ);
    /* A web report's file holds a player's whole record (Tom, atq 10-12-2026), and each ball says
       which tab holds it. data-only picks the tab's part: {"g": "off_spin"} a batter's type,
       {"h": "lhb"} a bowler's hand, {"all": 1} the whole record (a first-class ball the whole
       record's 300-ball rule leaves out carries `na`). A batter's whole record holds pace and spin,
       which are drawn on different length bands, so it gets a Pace | Spin switch. */
    let ONLY = null;
    try { ONLY = root.dataset.only ? JSON.parse(root.dataset.only) : null; } catch (e) { ONLY = null; }
    let B = D.balls;
    if (ONLY) B = B.filter(b => (!ONLY.g || b.g === ONLY.g) && (!ONLY.h || b.h === ONLY.h) && (!ONLY.all || !b.na));
    const famN = { p: B.filter(b => b.fm === "p" && b.lg).length, s: B.filter(b => b.fm === "s" && b.lg).length }, nFam = f => famN[f];
    const fams = ONLY && ONLY.all && D.kind === "batter" ? ["p", "s"].filter(f => nFam(f)) : [];
    const fam = fams.length ? (fams.includes(opts.fam) ? opts.fam : fams.length > 1 && nFam("s") > nFam("p") ? "s" : fams[0]) : null;
    if (fam) B = B.filter(b => b.fm === fam);
    // the bands follow the bowling: a batter's file names its type, a bowler's file says so (`spin`,
    // 15-12-2026), and a block may still say so itself (data-spin)
    const spin = root.dataset.spin === "1" || D.spin === true || !!SPIN_GROUPS[D.group] || !!(ONLY && SPIN_GROUPS[ONLY.g]) || fam === "s";
    const LEN = spin ? LEN_SPIN : LEN_PACE, FAR = spin ? 10 : 14;
    if (fam || (ONLY && ONLY.g)) C.sweeps = C.sweeps && spin;      // sweeps are a spin view
    const lenName = pn => (LEN.find(([a, b]) => pn >= a && pn < b) || LEN[LEN.length - 1])[2].toLowerCase();
    const lhb = D.kind === "bowler" ? (ONLY && ONLY.h ? ONLY.h === "lhb" : D.hand === "lhb") : !!D.lhb;
    const byI = new Map(B.map(b => [String(b.i), b]));
    // tracked lines are negative on the off side for either hand. Off side on the right for a
    // left-hander and on the left for a right-hander, as every picture on these cards is drawn
    const M = lhb ? 1 : -1, X = b => -b.pl * K * M, SX = b => -b.sl * M, PN = b => Math.max(-1.5, Math.min(FAR, b.pn)), SH = b => b.sh;
    const L0 = [[-1.1, -.15, "Leg side"], [-.15, .15, "Stumps"], [.15, .5, "Channel"], [.5, 1.1, "Wide"]];
    const LINE = (lhb ? L0 : L0.map(([a, b, n]) => [-b, -a, n]).reverse()), LINEK = LINE.map(([a, b, n]) => [a * K, b * K, n]);
    const offSide = lhb ? "Off side on the right." : "Off side on the left.";
    const TODAY = new Date();
    let disp = "balls", view = "all", ang = "any", per = "all", open = false, zone = null, legal, wk, bd, sw, F;
    // a block can say what it opens on (data-state, the web report's "Where they beat the bat")
    let S0 = opts.state || {};
    if (!opts.state && root.dataset.state) { try { S0 = JSON.parse(root.dataset.state); } catch (e) { S0 = {}; } }
    if (S0.disp === "heat" || S0.disp === "balls") disp = S0.disp;
    if (["all", "bdy", "wkt", "swp"].includes(S0.view) && (S0.view !== "swp" || C.sweeps)) view = S0.view;
    if (["any", "over", "round"].includes(S0.ang)) ang = S0.ang;
    if (["all", "2", "5"].includes(S0.per)) per = S0.per;
    if (S0.zone && S0.zone.pic) zone = Object.assign({}, S0.zone);
    /* What a heat-map cell shows, on a block that asks for it (data-measures, the web report: Tom, atq
       11-12-2026). Share of the balls, as on the cards, or a batting measure of the legal balls pitched
       there: BPD, average, false shots. The cards carry no switch and show the share. */
    const MEAS = root.dataset.measures === "1";
    // Beaten (play and miss, `bn`) only where the ball file carries it: a bowler's web report (12-12-2026)
    const MEAS_NAME = Object.assign({ share: "Share", bpd: "BPD", avg: "Average", fs: "False shots" },
      B.some(b => b.bn) ? { bn: "Beaten" } : {}), MINC = 20;
    let meas = MEAS && S0.meas in MEAS_NAME ? S0.meas : "share";
    const sel = new Set();      // several balls can be picked and watched together
    const since = y => new Date(TODAY.getFullYear() - y, TODAY.getMonth(), TODAY.getDate());
    const when = b => { const [d, m, y] = String(b.d || "").split("-").map(Number); return new Date(y || 1900, (m || 1) - 1, d || 1); };
    const inAng = (b, a) => a === "any" || (a === "over") === !!b.o, inPer = (b, p) => p === "all" || when(b) >= since(+p);
    const scope = () => { const S = B.filter(b => inAng(b, ang) && inPer(b, per));
      legal = S.filter(b => b.lg); wk = S.filter(b => b.w); bd = S.filter(b => b.r === 4 || b.r === 6); sw = S.filter(b => b.sw);
      F = view === "wkt" ? wk : view === "bdy" ? bd : view === "swp" ? sw : legal; };
    scope();
    /* a picked cell: the picture it was picked on keeps its whole heat map, with the cell outlined,
       so another can be picked. Every other drawing shows that cell's balls alone */
    const zoneTest = z => z.pic === "pm" ? (b => b.t && X(b) >= z.x0 && X(b) < z.x1 && PN(b) >= z.y0 && PN(b) < z.y1)
      : z.pic === "bh" ? (b => b.t && SX(b) >= z.x0 && SX(b) < z.x1 && SH(b) >= z.y0 && SH(b) < z.y1)
      : (b => b.a != null && inSect(b.a, z.x0, z.x1));
    const inZone = () => zone ? F.filter(zoneTest(zone)) : F;
    const For = pic => zone && !(disp === "heat" && zone.pic === pic) ? inZone() : F;
    const setZone = z => { zone = zone && zone.key === z.key ? null : z; draw(); };

    root.innerHTML = `<div class="row"><div class="lbl">${C.title}</div></div>
      <div class="ctl">${fams.length > 1 ? '<div class="sg fam" data-k="fam"></div>' : ""}<div class="sg disp" data-k="disp"></div><button type="button" class="fbtn" data-k="fbtn"></button>
        <div class="more" data-k="more"><div class="sg" data-k="views"></div><div class="sg" data-k="angles"></div><div class="sg" data-k="periods"></div></div></div>
      ${MEAS ? '<div class="mrow" data-k="mrow" hidden><span class="mlbl">Each cell shows</span><div class="sg meas" data-k="meas"></div></div>' : ""}
      <div class="gr"><div class="pm"><p class="ttl">Where it pitches</p><svg data-k="pm" viewBox="-4.1 -1.9 9.4 ${FAR + 2.3}"></svg></div>
        <div class="bh"><p class="ttl">At the stumps</p><svg data-k="bh" viewBox="-1.5 -2.05 3 2.3"></svg></div>
        <div class="ww"><p class="ttl" data-k="wwt"></p><svg data-k="ww" viewBox="-1.08 -1.08 2.16 2.16"></svg></div></div>
      <div class="leg" data-k="leg"></div><div class="now zone" data-k="zone" hidden></div><div class="now" data-k="now" hidden></div><div class="cap" data-k="cap"></div>`;
    root.querySelectorAll("[data-k]").forEach(e => { R[e.dataset.k] = e; });
    if (opts.band) {
      // the wheel stays here, the pitch map and beehive go to the band (Set Field Plans' card and editor)
      const g = document.createElement("div"); g.className = "gr";
      g.appendChild(root.querySelector(".gr .pm")); g.appendChild(root.querySelector(".gr .bh"));
      opts.band.innerHTML = ""; opts.band.appendChild(g);
      root.classList.add("split");
    }
    root.hubCards = { get: () => ({ disp, view, ang, per, meas, zone: zone ? Object.assign({}, zone) : null }) };
    // balls that share a spot are one mark with a count: a click takes every ball there, or lets them all go
    const pickAll = list => { const all = list.every(b => sel.has(b.i)); list.forEach(b => all ? sel.delete(b.i) : sel.add(b.i)); draw(); };
    const pick = b => pickAll([b]);
    const rank = b => b.w ? 4 : b.r >= 6 ? 3 : b.r >= 4 ? 2 : b.r > 0 ? 1 : 0;
    const colourOf = b => view === "wkt" ? DC[kind(b)] : view === "swp" ? SWC[b.sw] : b.w ? COL.w : b.r >= 6 ? COL[6] : b.r >= 4 ? COL[4] : b.r > 0 ? COL.run : COL.dot;
    const what = ballWhat;
    ["pm", "bh"].forEach(id => $(id).addEventListener("click", e => { const t = e.target.closest && e.target.closest("[data-i]"); if (t && byI.has(t.dataset.i)) pick(byI.get(t.dataset.i)); }));
    /* a ball with no vision is drawn in its own colour, paler, with a thin dark edge, as the busy pictures
       draw it (Tom, atq 11-12-2026). Hollow, a dot and a no-vision single looked alike, and a white one
       ringed in white vanished on the pitch. Full colour plays */
    const edge = (c, film) => c === COL.run ? "#6f7d75" : film ? "#fff" : "rgba(18,34,25,.5)";
    function dot(svg, x, y, r, b, colour) {
      const c = el("circle", { cx: x, cy: y, r, fill: colour, "fill-opacity": b.u ? 1 : .5, stroke: edge(colour, b.u), "stroke-width": 1,
        "vector-effect": "non-scaling-stroke", class: "ball" + (sel.has(b.i) ? " sel" : "") });
      c.appendChild(el("title", {}, what(b) + " · " + b.d + (b.u ? "" : " · no vision")));
      c.addEventListener("click", () => pick(b)); svg.appendChild(c);
    }
    /* few balls: a mark each, hollow with no vision, a number where several share a spot.
       many balls: one small dot each, no run faintest, then runs, boundaries, wickets on top */
    function marks(svg, list, fx, fy, r, cell) {
      if (list.length > DENSE) {
        const rr = r * (list.length > 2000 ? .3 : list.length > 800 ? .4 : .5);
        list.slice().sort((p, q) => (sel.has(p.i) - sel.has(q.i)) || rank(p) - rank(q)).forEach(b => { const on = sel.has(b.i), col = colourOf(b);
          svg.appendChild(el("circle", { cx: fx(b), cy: fy(b), r: on ? rr * 1.5 : rr, fill: col, opacity: on ? 1 : (rank(b) || view !== "all" ? .92 : .5) * (b.u ? 1 : .55),
            stroke: "rgba(18,34,25,.45)", "stroke-width": .5, "vector-effect": "non-scaling-stroke", class: "ball" + (on ? " sel" : ""), "data-i": b.i })); });
        return;
      }
      const g = new Map(), small = list.length > 120 ? r * .62 : r;
      list.forEach(b => { const k = Math.round(fx(b) / cell) + "|" + Math.round(fy(b) / cell); g.has(k) ? g.get(k).push(b) : g.set(k, [b]); });
      g.forEach(bs => { const x = bs.reduce((t, b) => t + fx(b), 0) / bs.length, y = bs.reduce((t, b) => t + fy(b), 0) / bs.length;
        if (bs.length === 1) return dot(svg, x, y, small, bs[0], colourOf(bs[0]));
        const top = bs.slice().sort((p, q) => rank(q) - rank(p))[0], film = bs.some(b => b.u), R = small * 1.45, col = colourOf(top), pale = col === COL.run;
        const c = el("circle", { cx: x, cy: y, r: R, fill: col, "fill-opacity": film ? 1 : .5, stroke: edge(col, film), "stroke-width": 1, "vector-effect": "non-scaling-stroke",
          class: "ball" + (bs.every(b => sel.has(b.i)) ? " sel" : "") });
        c.appendChild(el("title", {}, bs.length + " balls at this spot"));
        c.addEventListener("click", () => pickAll(bs)); svg.appendChild(c);
        svg.appendChild(el("text", { x, y: y + R * .38, "font-size": R * 1.15, "text-anchor": "middle", class: "mk", fill: film && !pale ? "#fff" : "#122219" }, bs.length)); });
    }
    const outline = (svg, x, y, w, h) => svg.appendChild(el("rect", { x, y, width: w, height: h, fill: "none", stroke: GOLD, "stroke-width": 3.5, "vector-effect": "non-scaling-stroke", "pointer-events": "none" }));
    // the cells are drawn first and their figures returned, so the caller can put the stumps under the figures
    // a cell's measure from its legal balls: null under MINC balls, or with nothing to divide by
    function measure(bs) {
      if (bs.length < MINC) return null;
      const outs = bs.filter(b => b.w).length, runs = bs.reduce((t, b) => t + b.r, 0), q = bs.filter(b => b.q).length;
      if (meas === "bpd") return outs ? bs.length / outs : null;
      if (meas === "avg") return outs ? runs / outs : null;
      return q >= MINC ? 100 * bs.filter(b => (meas === "bn" ? b.bn : b.fs)).length / q : null;
    }
    const measText = v => meas === "fs" || meas === "bn" ? Math.round(v) + "%" : String(Math.round(v));
    function cells(svg, pic, list, xs, ys, fx, fy, flipY, fs, name) {
      // with a measure: the legal tracked balls, through the over or round and period filters, and a
      // cell picked on another picture. The view switch is a share's, not a measure's
      const byMeas = meas !== "share";
      const src = byMeas ? (zone && zone.pic !== pic ? legal.filter(zoneTest(zone)) : legal).filter(b => b.t) : list;
      const n = src.length || 1; let mx = 0; const g = [], txt = [];
      ys.forEach((yr, j) => xs.forEach((xr, i) => { const [x0, x1] = xr, [y0, y1] = yr;
        const bs = src.filter(b => fx(b) >= x0 && fx(b) < x1 && fy(b) >= y0 && fy(b) < y1), c = bs.length;
        mx = Math.max(mx, c); g.push([x0, x1, y0, y1, c, i, j, byMeas ? measure(bs) : null, bs]); }));
      // a measure's shade runs from the batter's best cell to their worst: darker is lower BPD or
      // average, or more false shots
      const vals = g.map(c => c[7]).filter(v => v != null), lo = Math.min(...vals), hi = Math.max(...vals);
      const shade = v => v == null ? 0 : hi === lo ? .6 : meas === "fs" || meas === "bn" ? (v - lo) / (hi - lo) : (hi - v) / (hi - lo);
      g.forEach(([x0, x1, y0, y1, c, i, j, v, bs]) => { const t = byMeas ? shade(v) : c / (mx || 1), Y = flipY ? -y1 : y0, key = pic + i + "-" + j;
        const r = el("rect", { x: x0, y: Y, width: x1 - x0, height: y1 - y0, fill: byMeas && v == null ? mix(.02) : mix(.06 + .94 * t), stroke: "#fff", "stroke-width": 1.5, "vector-effect": "non-scaling-stroke", class: "cell" });
        const tip = byMeas ? `${c.toLocaleString()} ${c === 1 ? "ball" : "balls"}, ${bs.filter(b => b.w).length} out` + (v == null ? (c < MINC ? `, under ${MINC} balls` : "") : `, ${MEAS_NAME[meas]} ${measText(v)}`)
          : c.toLocaleString() + (c === 1 ? " ball" : " balls");
        r.appendChild(el("title", {}, name(i, j) + " · " + tip));
        r.addEventListener("click", () => setZone({ pic, key, x0, x1, y0, y1, label: name(i, j) })); svg.appendChild(r);
        const label = byMeas ? (v == null ? null : measText(v)) : (c ? Math.round(100 * c / n) + "%" : null);
        if (label) txt.push(el("text", { x: (x0 + x1) / 2, y: Y + (y1 - y0) / 2 + fs * .35, "font-size": fs, "text-anchor": "middle", "font-weight": 700, fill: t > .55 ? "#fff" : "#122219",
          stroke: t > .55 ? "none" : "rgba(255,255,255,.75)", "stroke-width": fs * .18, "paint-order": "stroke", "pointer-events": "none" }, label)); });
      return txt;
    }
    // a pitch map cell names where the ball PITCHED: "in line", not "stumps", which reads as hitting
    // them (Tom, 12-12-2026). The beehive keeps "Stumps", where the ball passed them
    const PITCHW = { "Stumps": "pitching in line", "Leg side": "pitching outside leg" };
    const pmName = (i, j) => LEN[j][2] + ", " + (PITCHW[LINEK[i][2]] || LINEK[i][2].toLowerCase());
    const bhName = (i, j) => LINE[i][2] + ", " + HGT[j][0] + " to " + HGT[j][1] + " m high";
    function pitch() {
      const s = $("pm"); s.innerHTML = "";
      const W = 1.1 * K, heat = disp === "heat", list = For("pm").filter(b => b.t);
      s.appendChild(el("rect", { x: -4.1, y: -1.9, width: 9.4, height: FAR + 2.3, fill: "#b9d39a" }));
      s.appendChild(el("rect", { x: -W, y: -1.6, width: 2 * W, height: FAR + 1.7, fill: "#efecc0" }));
      const txt = heat ? cells(s, "pm", list, LINEK, LEN, X, PN, false, .4, pmName) : [];
      LEN.forEach(([y0, y1, n]) => { s.appendChild(el("line", { x1: -4.1, x2: 5.3, y1: y0, y2: y0, stroke: "rgba(255,255,255,.7)", "stroke-width": 1, "vector-effect": "non-scaling-stroke", "pointer-events": "none" }));
        const two = / of a /.test(n) ? n.split(" of a ") : null, ty = (y0 + y1) / 2 + .15, ta = { x: W + .25, "font-size": .44, "font-weight": 700, fill: "#fff" };
        if (two) { s.appendChild(el("text", Object.assign({ y: ty - .26 }, ta), two[0] + " of a")); s.appendChild(el("text", Object.assign({ y: ty + .26 }, ta), two[1])); }
        else s.appendChild(el("text", Object.assign({ y: ty }, ta), n)); });
      [0, 2, 4, 6, 8, 10, 12, 14].filter(m => m <= FAR).forEach(m => s.appendChild(el("text", { x: -W - .2, y: m + .14, "font-size": .36, "text-anchor": "end", fill: "#fff", "font-weight": 600 }, m === 10 && !spin ? "Half" : m + "m")));
      s.appendChild(el("line", { x1: -W - .2, x2: W + .2, y1: 1.22, y2: 1.22, stroke: "#fff", "stroke-width": 2, "vector-effect": "non-scaling-stroke", "pointer-events": "none" }));
      [-.114 * K, 0, .114 * K].forEach(x => s.appendChild(el("rect", { x: x - .05, y: -.32, width: .1, height: .32, fill: WOOD, stroke: WOOD_D, "stroke-width": .5, "vector-effect": "non-scaling-stroke", "pointer-events": "none" })));
      txt.forEach(t => s.appendChild(t));
      LINEK.forEach(([x0, x1, n]) => s.appendChild(el("text", { x: (x0 + x1) / 2, y: -1.68, "font-size": .26, "text-anchor": "middle", "font-weight": 700, fill: "#3d4d44" }, n === "Channel" ? "Chan." : n)));
      if (!heat) marks(s, list, X, PN, .22, .1);
      if (!list.length) s.appendChild(el("text", { x: 0, y: 7, "font-size": .42, "text-anchor": "middle", "font-weight": 600, fill: "#5a6b61" }, "No ball tracking"));
      if (zone && zone.pic === "pm") outline(s, zone.x0, zone.y0, zone.x1 - zone.x0, zone.y1 - zone.y0);
    }
    function hive() {
      const s = $("bh"); s.innerHTML = "";
      const heat = disp === "heat", list = For("bh").filter(b => b.t);
      s.appendChild(el("rect", { x: -1.5, y: -2.05, width: 3, height: 2.3, fill: "#b9d39a" }));
      s.appendChild(el("path", { d: "M-1.5 .25 L-.7 0 L.7 0 L1.5 .25 Z", fill: "#efecc0" }));
      const txt = heat ? cells(s, "bh", list, LINE, HGT, SX, SH, true, .13, bhName) : [];
      [-.114, 0, .114].forEach(x => s.appendChild(el("rect", { x: x - .019, y: -.71, width: .038, height: .71, rx: .012, fill: WOOD, stroke: WOOD_D, "stroke-width": .6, "vector-effect": "non-scaling-stroke", "pointer-events": "none" })));
      s.appendChild(el("rect", { x: -.133, y: -.725, width: .266, height: .022, rx: .01, fill: WOOD_D, "pointer-events": "none" }));
      txt.forEach(t => s.appendChild(t));
      if (!heat) marks(s, list, SX, b => -Math.min(1.95, b.sh), .045, .02);
      if (!list.length) s.appendChild(el("text", { x: 0, y: -1.3, "font-size": .13, "text-anchor": "middle", "font-weight": 600, fill: "#5a6b61" }, "No ball tracking"));
      if (zone && zone.pic === "bh") outline(s, zone.x0, -zone.y1, zone.x1 - zone.x0, zone.y1 - zone.y0);
    }
    function wheel() {
      const s = $("ww"); s.innerHTML = "";
      const defs = el("defs", {}), gr = el("radialGradient", { id: FLD });
      gr.appendChild(el("stop", { offset: "0%", "stop-color": "#bad39a" })); gr.appendChild(el("stop", { offset: "100%", "stop-color": "#a3c47f" }));
      defs.appendChild(gr); s.appendChild(defs);
      s.appendChild(el("circle", { r: 1, fill: "url(#" + FLD + ")" }));
      const rings = () => { s.appendChild(el("ellipse", { rx: ROPE * .42, ry: ROPE * .46, fill: "none", stroke: "#fff", "stroke-width": .006, opacity: .9, "pointer-events": "none" }));
        s.appendChild(el("circle", { r: ROPE, fill: "none", stroke: "#fff", "stroke-width": .006, "stroke-dasharray": ".018 .018", opacity: .95, "pointer-events": "none" })); };
      // the angle is the batter's own: 0 straight, positive the off side. Bowler at the bottom
      const P = (a, r) => [Math.sin(a * Math.PI / 180) * r * M, Math.cos(a * Math.PI / 180) * r];
      const sides = () => {
        s.appendChild(el("text", { x: .98, y: -.95, "font-size": .075, "text-anchor": "end", "font-weight": 700, fill: "#5a6b61" }, lhb ? "OFF" : "LEG"));
        s.appendChild(el("text", { x: -.98, y: -.95, "font-size": .075, "font-weight": 700, fill: "#5a6b61" }, lhb ? "LEG" : "OFF")); };
      const sector = (lo, hi) => { const [x1, y1] = P(lo, ROPE), [x2, y2] = P(hi, ROPE); return `M0 0 L${x1} ${y1} A${ROPE} ${ROPE} 0 0 ${M > 0 ? 0 : 1} ${x2} ${y2} Z`; };
      const src = For("ww"), catches = view === "wkt", placed = src.filter(b => b.a != null && (catches ? CAUGHT.includes(b.k) : b.r > 0));
      let ttl;
      if (disp === "heat") {
        // runs by area, or the catches taken in each area
        const val = SECT.map(([lo, hi]) => placed.filter(b => inSect(b.a, lo, hi)).reduce((t, b) => t + (catches ? 1 : b.r), 0)), mx = Math.max(...val, 1), tot = val.reduce((t, v) => t + v, 0) || 1;
        SECT.forEach(([lo, hi, n], k) => { const t = .12 + .88 * val[k] / mx, [lx, ly] = P((lo + hi) / 2, .58);
          const p = el("path", { d: sector(lo, hi), fill: mix(t), opacity: .94, stroke: "#fff", "stroke-width": .012, class: "cell" });
          p.addEventListener("click", () => setZone({ pic: "ww", key: "ww" + k, x0: lo, x1: hi, label: n })); s.appendChild(p);
          const ink = t > .55 ? "#fff" : "#122219", sub = t > .55 ? "rgba(255,255,255,.85)" : "#5a6b61", np = { "text-anchor": "middle", "pointer-events": "none" };
          s.appendChild(el("text", Object.assign({ x: lx, y: ly - .05, "font-size": .078, "font-weight": 600, fill: sub }, np), n));
          s.appendChild(el("text", Object.assign({ x: lx, y: ly + .085, "font-size": .15, "font-weight": 700, fill: ink, "font-family": "Barlow Condensed, Barlow, sans-serif" }, np), val[k].toLocaleString()));
          s.appendChild(el("text", Object.assign({ x: lx, y: ly + .17, "font-size": .066, "font-weight": 600, fill: sub }, np), Math.round(100 * val[k] / tot) + "%")); });
        rings();
        ttl = catches ? "Where the catches were taken · by area" : C.runs + " · runs by area";
      } else if (catches) {
        rings(); sides(); ttl = "Where the catches were taken";
        const at = b => P(b.a, Math.min(1.1, Math.max(.16, (b.ln || 20) / 100)) * ROPE);
        marks(s, placed.slice(0, DENSE), b => at(b)[0], b => at(b)[1], .04, .035);
      } else {
        rings(); sides();
        const thin = placed.length > 400, far = view === "bdy" ? 100 : 60;
        ttl = view === "bdy" ? "Where the boundaries went" : (view === "swp" ? "Where the sweeps went" : C.runs) + " · " + placed.length.toLocaleString() + (placed.length === 1 ? " scoring shot" : " scoring shots");
        // singles first, so the boundaries are drawn on top, and a picked shot last of all
        placed.slice().sort((p, q) => (sel.has(p.i) - sel.has(q.i)) || p.r - q.r).forEach(b => { const big = b.r >= 4, on = sel.has(b.i);
          const [x, y] = P(b.a, Math.min(1.13, (b.ln || far) / 100) * ROPE), w = big ? (thin ? .008 : .011) : (thin ? .004 : .0065);
          // a picked shot is the same line drawn bold, in its own colour
          const l = el("line", { x1: 0, y1: 0, x2: x, y2: y, stroke: colourOf(b), "stroke-width": on ? .02 : w, "stroke-linecap": "round", opacity: on ? 1 : b.u ? (big ? 1 : .8) : .35, class: "ball" + (on ? " on" : "") });
          l.appendChild(el("title", {}, what(b) + " · " + b.d + (b.u ? "" : " · no vision")));
          l.addEventListener("click", () => pick(b)); s.appendChild(l); });
      }
      if (zone && zone.pic === "ww") s.appendChild(el("path", { d: sector(zone.x0, zone.x1), fill: "none", stroke: GOLD, "stroke-width": .022, "pointer-events": "none" }));
      s.appendChild(el("rect", { x: -ROPE * .05, y: -ROPE * .016, width: ROPE * .1, height: ROPE * .2, rx: .004, fill: "#f2efbf", stroke: "#e8e4a8", "stroke-width": .005, "pointer-events": "none" }));
      $("wwt").textContent = ttl;
    }
    const watch = play;
    function draw() {
      const row = (id, list, cur, set) => { const g = $(id); g.innerHTML = "";
        list.forEach(([k, n, c]) => { const b = document.createElement("button"); b.type = "button"; b.className = cur === k ? "on" : ""; b.innerHTML = n + (c == null ? "" : "<span>" + c.toLocaleString() + "</span>");
          b.onclick = () => { set(k); scope(); draw(); }; g.appendChild(b); }); };
      if (fams.length > 1) {
        // pace or spin: drawn on their own bands, so the block starts again on the other set, keeping
        // its display, view and filters (not a picked cell, which belongs to the other set's pictures)
        const g = $("fam"); g.innerHTML = "";
        [["p", "Pace"], ["s", "Spin"]].forEach(([k, n]) => { const b = document.createElement("button"); b.type = "button";
          b.className = fam === k ? "on" : ""; b.innerHTML = n + "<span>" + nFam(k).toLocaleString() + "</span>";
          b.onclick = () => { if (k === fam) return; const st = root.hubCards.get(); st.zone = null; if (st.view === "swp") st.view = "all";
            start(root, D, Object.assign({}, opts, { fam: k, state: st })); };
          g.appendChild(b); });
      }
      row("disp", [["balls", "Balls"], ["heat", "Heat map"]], disp, k => { disp = k; });
      if (MEAS) {
        row("meas", Object.keys(MEAS_NAME).map(k => [k, MEAS_NAME[k]]), meas, k => { meas = k; });
        $("mrow").hidden = disp !== "heat";
      }
      const V = [["all", "All balls", legal.length], ["bdy", "Boundaries", bd.length], ["wkt", C.wk, wk.length]].concat(C.sweeps ? [["swp", "Sweeps", sw.length]] : []);
      row("views", V, view, k => { view = k; });
      const A = [["any", "Over and round"], ["over", "Over"], ["round", "Round"]], PR = [["2", "Last 2 years"], ["5", "Last 5 years"], ["all", "All"]];
      row("angles", A.map(([k, n]) => [k, n, B.filter(b => b.lg && inAng(b, k) && inPer(b, per)).length]), ang, k => { ang = k; });
      row("periods", PR.map(([k, n]) => [k, n, B.filter(b => b.lg && inAng(b, ang) && inPer(b, k)).length]), per, k => { per = k; });
      // a phone shows the display switch and one Filters button that says what is set
      const vName = V.find(v => v[0] === view)[1];
      const setNow = [vName, ang === "any" ? "over and round" : A.find(a => a[0] === ang)[1].toLowerCase() + " the wicket", per === "all" ? "all years" : PR.find(a => a[0] === per)[1].toLowerCase()].join(" · ");
      const fb = $("fbtn"); fb.innerHTML = `<span>Filters</span><b>${setNow}</b><span>${open ? "▴" : "▾"}</span>`;
      fb.onclick = () => { open = !open; draw(); };
      $("more").classList.toggle("shut", !open);
      pitch(); hive(); wheel();

      const heat = disp === "heat", shown = inZone(), trk = shown.filter(b => b.t).length, film = shown.filter(b => b.u).length;
      const zb = $("zone"); zb.hidden = !zone;
      if (zone) {
        const pic = { pm: "pitch map", bh: "beehive", ww: "wheel" }[zone.pic], seen = Math.min(film, WATCH_MAX);
        zb.innerHTML = `<div class="nb"><div class="nh"><b>${zone.label}</b><span class="nv">picked on the ${pic}</span></div>
            <ul><li>${shown.length.toLocaleString()} of the ${F.length.toLocaleString()} ${view === "all" ? "balls" : vName.toLowerCase()} · ${heat ? "the other pictures show these balls alone" : "every picture shows these balls alone"}</li></ul></div>
          <div class="na">${film ? `<button type="button" class="play" data-k="zplay">▶ Watch ${film > WATCH_MAX ? "the newest " + seen : seen === 1 ? "1 ball" : seen + " balls"}</button>` : '<span class="nov">No vision for these balls</span>'}
            <button type="button" class="clr" data-k="zclr">Clear</button></div>`;
        $("zclr").onclick = () => { zone = null; draw(); };
        if ($("zplay")) $("zplay").onclick = () => watch(shown.filter(b => b.u).sort((p, q) => when(q) - when(p)).slice(0, WATCH_MAX), zone.label);
      }
      const leg = $("leg"), cap = $("cap"), now = $("now");
      const sw1 = (c, n, ring) => `<span><i style="background:${c};${ring ? "border:1.5px solid #9a9a9a;box-sizing:border-box" : ""}"></i>${n}</span>`;
      const dense = shown.filter(b => b.t).length > DENSE;
      const tail = "<span>Paler is no vision</span>" + (dense ? "" : "<span>A number is that many balls at one spot</span>") + "<span>Click balls to select them, then watch them together</span>";
      const present = DK.filter(([k]) => shown.some(b => kind(b) === k));
      const measWords = { bpd: "Darker is out more often (fewer balls per dismissal)", avg: "Darker is a lower average", fs: "Darker is more false shots", bn: "Darker is beaten more often" };
      leg.innerHTML = heat ? `<span>${meas === "share" ? "Darker is more" : measWords[meas] + ". A blank cell has under " + MINC + (meas === "fs" || meas === "bn" ? " balls with a recorded shot" : " balls or no dismissal")}</span><span>Click a cell or a wheel area to see its balls in the other pictures</span>`
        : (view === "wkt" ? present.map(([k, n, c]) => sw1(c, n + " " + shown.filter(b => kind(b) === k).length)).join("")
          : view === "swp" ? Object.keys(SWN).filter(k => shown.some(b => b.sw === k)).map(k => sw1(SWC[k], SWN[k])).join("")
          : view === "bdy" ? sw1(COL[4], "Four") + sw1(COL[6], "Six")
          : sw1(COL.dot, "No run") + sw1(COL.run, "1 to 3", true) + sw1(COL[4], "Four") + sw1(COL[6], "Six") + sw1(COL.w, "Wicket")) + tail;
      const scopeWords = [ang === "any" ? "" : ang + " the wicket", per === "all" ? "" : "the last " + per + " years"].filter(Boolean).join(", ");
      const fcNote = D.fc ? " First-class balls are counted and have no vision." : "";
      const whatSet = view === "all" ? `${F.length.toLocaleString()} ${C.of}` : view === "swp"
        ? `${F.length.toLocaleString()} sweeps: ${Object.keys(SWN).map(k => [k, F.filter(b => b.sw === k)]).filter(([, l]) => l.length).map(([k, l]) => l.length + " " + SWN[k].toLowerCase() + " for " + l.reduce((t, b) => t + b.r, 0) + " runs").join(", ")}`
        : `${F.length.toLocaleString()} ${vName.toLowerCase()}`;
      cap.textContent = `${whatSet}${scopeWords ? ", " + scopeWords : ""}. ${zone ? shown.length.toLocaleString() + " in " + zone.label + ". " : ""}`
        + `${trk.toLocaleString()} with ball tracking are on the pitch map and beehive, ${film.toLocaleString()} have vision. `
        + (heat ? (meas === "share" ? "Each cell is its share of the tracked balls shown. "
          : `Each cell on the pitch map and beehive is the ${meas === "bpd" ? "BPD (balls per dismissal)" : meas === "avg" ? "batting average" : meas === "bn" ? "share beaten (played and missed, of the balls with a recorded shot)" : "false-shot rate"} of the legal tracked balls there, over or round and period as set. The wheel shows runs by area. `) : "") + (view === "wkt" && !heat ? "Bowled and LBW have no mark on the wheel. " : "") + offSide + fcNote;
      const picked = B.filter(x => sel.has(x.i)), seen = picked.filter(x => x.u).length, none = picked.length - seen;
      now.hidden = !picked.length;
      if (picked.length) {
        const li = b => `<li><b>${what(b)}</b> · ${b.d}${b.t ? " · " + lenName(b.pn) + ", pitched " + b.pn.toFixed(1) + " m" : " · no ball tracking"}${b.u ? "" : ' · <span class="nv">no vision for this ball</span>'}</li>`;
        const off = picked.filter(b => !shown.includes(b)).length;
        const head = (picked.length === 1 ? "1 ball selected" : picked.length + " balls selected") + (off ? " · " + off + " outside the filters now set" : "");
        const play = !seen ? `<span class="nov">No vision for ${picked.length === 1 ? "this ball" : "these balls"}</span>`
          : `<button type="button" class="play" data-k="bwplay">▶ Watch ${seen === 1 ? (picked.length === 1 ? "this ball" : "1 ball") : seen + " balls"}</button>`;
        now.innerHTML = `<div class="nb"><div class="nh"><b>${head}</b>${none && seen ? `<span class="nv">${none} with no vision</span>` : ""}</div><ul>${picked.slice(0, 6).map(li).join("")}${picked.length > 6 ? `<li>and ${picked.length - 6} more</li>` : ""}</ul></div>`
          + `<div class="na">${play}<button type="button" class="clr" data-k="clr">Clear selection</button></div>`;
        $("clr").onclick = () => { sel.clear(); draw(); };
        if ($("bwplay")) $("bwplay").onclick = () => watch(picked);
      }
    }
    // for a screenshot: #bdy,heat,open,pm2-3 (a cell: column then row) or ww1 (a wheel area), pick5 (the first 5 scoring shots)
    const h = root.id === "bw" ? location.hash.slice(1).split(",") : [];
    h.forEach(t => {
      if (["all", "bdy", "wkt", "swp"].includes(t)) view = t;
      if (t === "heat") disp = "heat";
      if (t === "open") open = true;
      let m = /^(pm|bh)(\d)-(\d)$/.exec(t);
      if (m) { const xs = m[1] === "pm" ? LINEK : LINE, ys = m[1] === "pm" ? LEN : HGT, i = +m[2], j = +m[3];
        if (xs[i] && ys[j]) zone = { pic: m[1], key: m[1] + i + "-" + j, x0: xs[i][0], x1: xs[i][1], y0: ys[j][0], y1: ys[j][1], label: (m[1] === "pm" ? pmName : bhName)(i, j) }; }
      m = /^ww(\d)$/.exec(t);
      if (m && SECT[+m[1]]) zone = { pic: "ww", key: "ww" + m[1], x0: SECT[+m[1]][0], x1: SECT[+m[1]][1], label: SECT[+m[1]][2] };
      m = /^pick(\d+)$/.exec(t);
      if (m) B.filter(b => b.lg && b.a != null && b.r > 0 && b.u).slice(0, +m[1]).forEach(b => sel.add(b.i));
    });
    scope(); draw();
  }
})();
