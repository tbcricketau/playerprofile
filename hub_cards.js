/* The pictures on an opposition card (round 3, Tom atq 08-12-2026; docs/PLAYER_PACK_REDESIGN.md):
   the pitch map, the beehive and the wagon wheel drawn in the page from the balls themselves
   (build_card_balls.py), with one switch for all three (All balls · Boundaries · Wickets or
   Dismissals · Sweeps on a spin pack), an over or round the wicket filter, a period filter, and
   balls that can be clicked, several at a time, and watched together.

   Served as /packs/cards.js. A card page carries one <div class="bw" id="bw" data-src="balls/…json">
   and this fills it. The clips play in the page's own player (cricket_core.video's inline snippet).
   Colours are the CricViz wheel's: 1 to 3 white, four cyan, six purple, wicket red. */
(function () {
  "use strict";
  const root = document.getElementById("bw");
  if (!root || !root.dataset.src) return;
  const C = { title: root.dataset.title || "", wk: root.dataset.wk || "Wickets", of: root.dataset.of || "", runs: root.dataset.runs || "Where the runs go",
    sweeps: root.dataset.sweeps === "1" };
  const NS = "http://www.w3.org/2000/svg";
  const el = (t, a, txt) => { const e = document.createElementNS(NS, t); for (const k in a) e.setAttribute(k, a[k]); if (txt != null) e.textContent = txt; return e; };
  const $ = id => document.getElementById(id);
  const K = 2.6;
  const COL = { w: "#ee4b4b", 4: "#31c1f2", 6: "#8f2fe0" }, SWC = { sweep: "#31c1f2", reverse: "#f0a830", slog: "#8f2fe0" },
    SWN = { sweep: "Sweep", reverse: "Reverse sweep", slog: "Slog sweep" };
  // how they got out, a colour each. A catch is split by the coded catch position (build_card_balls._kind)
  const DK = [["bowled", "Bowled", "#ee4b4b"], ["lbw", "LBW", "#8f2fe0"], ["behind", "Caught behind", "#f0a830"], ["cordon", "Caught in the cordon", "#2456c9"],
    ["field", "Caught in the field", "#31c1f2"], ["caught", "Caught (Pos Unkwn)", "#1b8a5a"], ["stumped", "Stumped", "#e0489b"], ["other", "Other", "#5f6b64"]];
  const DC = Object.fromEntries(DK.map(([k, , c]) => [k, c])), DN = Object.fromEntries(DK.map(([k, n]) => [k, n]));
  const kind = b => DC[b.k] ? b.k : "other";
  const RUNC = { 1: "#f4f4f4", 2: "#f4f4f4", 3: "#f4f4f4", 4: "#31c1f2", 5: "#31c1f2", 6: "#8f2fe0" }, ROPE = .87, WOOD = "#b8894f", WOOD_D = "#8a6332";
  const mix = t => { const a = [238, 244, 238], c = [13, 91, 59]; return "rgb(" + a.map((v, i) => Math.round(v + (c[i] - v) * t)).join(",") + ")"; };
  const LEN = [[-1.6, 0, "Full toss"], [0, 2, "Yorker"], [2, 6, "Full"], [6, 8, "Good"], [8, 10, "Hard"], [10, 12, "Short"], [12, 14.1, "Bouncer"]];
  const HGT = [[0, .36], [.36, .71], [.71, 1.1], [1.1, 1.9]];
  const SECT = [[0, 45, "Mid-off"], [45, 90, "Cover"], [90, 135, "Point"], [135, 180, "Third man"], [-45, 0, "Mid-on"], [-90, -45, "Midwicket"], [-135, -90, "Square leg"], [-180, -135, "Fine leg"]];
  const lenName = pn => (LEN.find(([a, b]) => pn >= a && pn < b) || LEN[LEN.length - 1])[2].toLowerCase();

  root.innerHTML = '<p class="cap">Loading the balls…</p>';
  fetch(root.dataset.src, { credentials: "same-origin" }).then(r => r.ok ? r.json() : null).then(d => {
    if (!d || !(d.balls || []).length) { root.innerHTML = ""; root.hidden = true; return; }
    start(d);
  }).catch(() => { root.innerHTML = ""; root.hidden = true; });

  function start(D) {
    const B = D.balls, lhb = D.kind === "bowler" ? D.hand === "lhb" : !!D.lhb;
    // tracked lines are negative on the off side for either hand. Off side on the right for a
    // left-hander and on the left for a right-hander, as every picture on these cards is drawn
    const M = lhb ? 1 : -1, X = b => -b.pl * K * M, SX = b => -b.sl * M;
    const L0 = [[-1.1, -.15, "Leg side"], [-.15, .15, "Stumps"], [.15, .5, "Channel"], [.5, 1.1, "Wide"]];
    const LINE = (lhb ? L0 : L0.map(([a, b, n]) => [-b, -a, n]).reverse()), LINEK = LINE.map(([a, b, n]) => [a * K, b * K, n]);
    const offSide = lhb ? "Off side on the right." : "Off side on the left.";
    const TODAY = new Date();
    let ang = "any", per = "all", open = false, wmode = "area", view = "all", legal, trk, wk, bd, sw;
    const sel = new Set();      // several balls can be picked and watched together
    const since = y => new Date(TODAY.getFullYear() - y, TODAY.getMonth(), TODAY.getDate());
    const when = b => { const [d, m, y] = String(b.d || "").split("-").map(Number); return new Date(y || 1900, (m || 1) - 1, d || 1); };
    const inAng = (b, a) => a === "any" || (a === "over") === !!b.o, inPer = (b, p) => p === "all" || when(b) >= since(+p);
    const scope = () => { const S = B.filter(b => inAng(b, ang) && inPer(b, per));
      legal = S.filter(b => b.lg); trk = legal.filter(b => b.t); wk = S.filter(b => b.w); bd = S.filter(b => b.r === 4 || b.r === 6); sw = S.filter(b => b.sw); };
    scope();
    root.innerHTML = `<div class="row"><div class="lbl">${C.title}</div></div>
      <div class="ctl"><div class="sg" id="views"></div><button type="button" class="fbtn" id="fbtn"></button><div class="more" id="more"><div class="sg" id="angles"></div><div class="sg" id="periods"></div></div></div>
      <div class="gr"><div class="pm"><p class="ttl">Where it pitches</p><svg id="pm" viewBox="-4.1 -1.9 9.4 16.3"></svg></div>
        <div class="bh"><p class="ttl">At the stumps</p><svg id="bh" viewBox="-1.5 -2.05 3 2.3"></svg></div>
        <div class="ww"><p class="ttl" id="wwt"></p><div class="sg" id="wsw"></div><svg id="ww" viewBox="-1.08 -1.08 2.16 2.16"></svg></div></div>
      <div class="leg" id="leg"></div><div class="now" id="now" hidden></div><div class="cap" id="cap"></div>`;
    const many = () => (view === "bdy" ? bd : view === "swp" ? sw : wk).length > 120;
    // balls that share a spot are one mark with a count: a click takes every ball there, or lets them all go
    const pickAll = list => { const all = list.every(b => sel.has(b.i)); list.forEach(b => all ? sel.delete(b.i) : sel.add(b.i)); draw(); };
    const pick = b => pickAll([b]);
    const colourOf = b => view === "wkt" ? DC[kind(b)] : view === "swp" ? SWC[b.sw] : COL[b.r];
    const what = b => b.w ? DN[kind(b)] : b.r === 6 ? "Six" : b.r === 4 ? "Four" : b.sw ? SWN[b.sw] + " · " + b.r + (b.r === 1 ? " run" : " runs") : b.r + (b.r === 1 ? " run" : " runs");
    function dot(svg, x, y, r, b, colour) {
      const c = el("circle", { cx: x, cy: y, r: many() ? r * .62 : r, fill: b.u ? colour : "#fff", stroke: b.u ? "#fff" : colour, "stroke-width": b.u ? 1 : 2,
        "vector-effect": "non-scaling-stroke", class: "ball" + (sel.has(b.i) ? " sel" : "") });
      c.appendChild(el("title", {}, what(b) + " · " + b.d + (b.u ? "" : " · no vision")));
      c.addEventListener("click", () => pick(b)); svg.appendChild(c);
    }
    function marks(svg, list, fx, fy, r, cell) {
      const g = new Map();
      list.forEach(b => { const k = Math.round(fx(b) / cell) + "|" + Math.round(fy(b) / cell); g.has(k) ? g.get(k).push(b) : g.set(k, [b]); });
      g.forEach(bs => { const x = bs.reduce((t, b) => t + fx(b), 0) / bs.length, y = bs.reduce((t, b) => t + fy(b), 0) / bs.length;
        if (bs.length === 1) return dot(svg, x, y, r, bs[0], colourOf(bs[0]));
        const film = bs.some(b => b.u), R = (many() ? r * .62 : r) * 1.45, col = colourOf(bs[0]);
        const c = el("circle", { cx: x, cy: y, r: R, fill: film ? col : "#fff", stroke: film ? "#fff" : col, "stroke-width": film ? 1 : 2, "vector-effect": "non-scaling-stroke",
          class: "ball" + (bs.every(b => sel.has(b.i)) ? " sel" : "") });
        c.appendChild(el("title", {}, bs.length + " balls at this spot"));
        c.addEventListener("click", () => pickAll(bs)); svg.appendChild(c);
        svg.appendChild(el("text", { x, y: y + R * .38, "font-size": R * 1.15, "text-anchor": "middle", class: "mk", fill: film ? "#fff" : col }, bs.length)); });
    }
    // the cells are drawn first and their figures returned, so the caller can put the stumps under the figures
    function cells(svg, list, xs, ys, fx, fy, flipY, fs) {
      const n = list.length || 1; let mx = 0; const g = [], txt = [];
      ys.forEach(([y0, y1]) => xs.forEach(([x0, x1]) => { const c = list.filter(b => fx(b) >= x0 && fx(b) < x1 && fy(b) >= y0 && fy(b) < y1).length; mx = Math.max(mx, c); g.push([x0, x1, y0, y1, c]); }));
      g.forEach(([x0, x1, y0, y1, c]) => { const t = c / (mx || 1), Y = flipY ? -y1 : y0;
        svg.appendChild(el("rect", { x: x0, y: Y, width: x1 - x0, height: y1 - y0, fill: mix(.06 + .94 * t), stroke: "#fff", "stroke-width": 1.5, "vector-effect": "non-scaling-stroke" }));
        if (c) txt.push(el("text", { x: (x0 + x1) / 2, y: Y + (y1 - y0) / 2 + fs * .35, "font-size": fs, "text-anchor": "middle", "font-weight": 700, fill: t > .55 ? "#fff" : "#122219",
          stroke: t > .55 ? "none" : "rgba(255,255,255,.75)", "stroke-width": fs * .18, "paint-order": "stroke" }, Math.round(100 * c / n) + "%")); });
      return txt;
    }
    const shown = () => (view === "wkt" ? wk : view === "bdy" ? bd : view === "swp" ? sw : []).filter(b => b.t);
    function pitch() {
      const s = $("pm"); s.innerHTML = "";
      const PN = b => Math.max(-1.5, Math.min(14, b.pn)), W = 1.1 * K;
      s.appendChild(el("rect", { x: -4.1, y: -1.9, width: 9.4, height: 16.3, fill: "#b9d39a" }));
      s.appendChild(el("rect", { x: -W, y: -1.6, width: 2 * W, height: 15.7, fill: "#efecc0" }));
      const txt = view === "all" ? cells(s, trk, LINEK, LEN, X, PN, false, .4) : [];
      LEN.forEach(([y0, y1, n]) => { s.appendChild(el("line", { x1: -4.1, x2: 5.3, y1: y0, y2: y0, stroke: "rgba(255,255,255,.7)", "stroke-width": 1, "vector-effect": "non-scaling-stroke" }));
        s.appendChild(el("text", { x: W + .25, y: (y0 + y1) / 2 + .15, "font-size": .44, "font-weight": 700, fill: "#fff" }, n)); });
      [0, 2, 4, 6, 8, 10, 12, 14].forEach(m => s.appendChild(el("text", { x: -W - .2, y: m + .14, "font-size": .36, "text-anchor": "end", fill: "#fff", "font-weight": 600 }, m === 10 ? "Half" : m + "m")));
      s.appendChild(el("line", { x1: -W - .2, x2: W + .2, y1: 1.22, y2: 1.22, stroke: "#fff", "stroke-width": 2, "vector-effect": "non-scaling-stroke" }));
      [-.114 * K, 0, .114 * K].forEach(x => s.appendChild(el("rect", { x: x - .05, y: -.32, width: .1, height: .32, fill: WOOD, stroke: WOOD_D, "stroke-width": .5, "vector-effect": "non-scaling-stroke" })));
      txt.forEach(t => s.appendChild(t));
      if (view === "all") LINEK.forEach(([x0, x1, n]) => s.appendChild(el("text", { x: (x0 + x1) / 2, y: -1.68, "font-size": .26, "text-anchor": "middle", "font-weight": 700, fill: "#3d4d44" }, n === "Channel" ? "Chan." : n)));
      marks(s, shown(), X, PN, .22, .1);
    }
    function hive() {
      const s = $("bh"); s.innerHTML = "";
      s.appendChild(el("rect", { x: -1.5, y: -2.05, width: 3, height: 2.3, fill: "#b9d39a" }));
      s.appendChild(el("path", { d: "M-1.5 .25 L-.7 0 L.7 0 L1.5 .25 Z", fill: "#efecc0" }));
      const txt = view === "all" ? cells(s, trk, LINE, HGT, SX, b => b.sh, true, .13) : [];
      [-.114, 0, .114].forEach(x => s.appendChild(el("rect", { x: x - .019, y: -.71, width: .038, height: .71, rx: .012, fill: WOOD, stroke: WOOD_D, "stroke-width": .6, "vector-effect": "non-scaling-stroke" })));
      s.appendChild(el("rect", { x: -.133, y: -.725, width: .266, height: .022, rx: .01, fill: WOOD_D }));
      txt.forEach(t => s.appendChild(t));
      marks(s, shown(), SX, b => -Math.min(1.95, b.sh), .045, .02);
    }
    function wheel() {
      const s = $("ww"); s.innerHTML = "";
      const defs = el("defs", {}), gr = el("radialGradient", { id: "fld" });
      gr.appendChild(el("stop", { offset: "0%", "stop-color": "#bad39a" })); gr.appendChild(el("stop", { offset: "100%", "stop-color": "#a3c47f" }));
      defs.appendChild(gr); s.appendChild(defs);
      s.appendChild(el("circle", { r: 1, fill: "url(#fld)" }));
      const rings = () => { s.appendChild(el("ellipse", { rx: ROPE * .42, ry: ROPE * .46, fill: "none", stroke: "#fff", "stroke-width": .006, opacity: .9 }));
        s.appendChild(el("circle", { r: ROPE, fill: "none", stroke: "#fff", "stroke-width": .006, "stroke-dasharray": ".018 .018", opacity: .95 })); };
      // the angle is the batter's own: 0 straight, positive the off side. Bowler at the bottom
      const P = (a, r) => [Math.sin(a * Math.PI / 180) * r * M, Math.cos(a * Math.PI / 180) * r];
      const spokes = () => { rings();
        s.appendChild(el("text", { x: .98, y: -.95, "font-size": .075, "text-anchor": "end", "font-weight": 700, fill: "#5a6b61" }, lhb ? "OFF" : "LEG"));
        s.appendChild(el("text", { x: -.98, y: -.95, "font-size": .075, "font-weight": 700, fill: "#5a6b61" }, lhb ? "LEG" : "OFF")); };
      const line = (b, colour, width, opacity, far) => { const [x, y] = P(b.a, Math.min(1.13, (b.ln || far) / 100) * ROPE), on = sel.has(b.i);
        const l = el("line", { x1: 0, y1: 0, x2: x, y2: y, stroke: on ? "#111" : colour, "stroke-width": on ? .03 : width, "stroke-linecap": "round", opacity, class: "ball" });
        l.appendChild(el("title", {}, what(b) + " · " + b.d + (b.u ? "" : " · no vision")));
        l.addEventListener("click", () => pick(b)); s.appendChild(l); };
      const placed = legal.filter(b => b.a != null && b.r > 0), tot = placed.reduce((t, b) => t + b.r, 0) || 1;
      let ttl = C.runs + " · runs by area";
      const wsw = $("wsw"); wsw.innerHTML = ""; wsw.style.display = view === "all" ? "" : "none";
      if (view === "all") [["area", "Runs by area"], ["shots", "Wagon wheel"]].forEach(([k, n]) => { const b = document.createElement("button"); b.type = "button";
        b.className = wmode === k ? "on" : ""; b.textContent = n; b.onclick = () => { wmode = k; draw(); }; wsw.appendChild(b); });
      if (view === "all" && wmode === "shots") {
        spokes(); ttl = C.runs + " · " + placed.length.toLocaleString() + " scoring shots";
        const thin = placed.length > 400;
        // singles first, so the boundaries are drawn on top
        placed.slice().sort((p, q) => p.r - q.r).forEach(b => { const big = b.r >= 4;
          line(b, RUNC[b.r] || RUNC[1], big ? (thin ? .008 : .011) : (thin ? .004 : .0065), b.u ? (big ? 1 : .8) : .35, 60); });
      } else if (view === "all") {
        const runs = SECT.map(([lo, hi]) => placed.filter(b => b.a >= lo && b.a < hi || (hi === 180 && b.a === 180)).reduce((t, b) => t + b.r, 0)), mx = Math.max(...runs, 1);
        SECT.forEach(([lo, hi, n], k) => { const t = .12 + .88 * runs[k] / mx, [x1, y1] = P(lo, ROPE), [x2, y2] = P(hi, ROPE), [lx, ly] = P((lo + hi) / 2, .58);
          s.appendChild(el("path", { d: `M0 0 L${x1} ${y1} A${ROPE} ${ROPE} 0 0 ${M > 0 ? 0 : 1} ${x2} ${y2} Z`, fill: mix(t), opacity: .94, stroke: "#fff", "stroke-width": .012 }));
          const ink = t > .55 ? "#fff" : "#122219", sub = t > .55 ? "rgba(255,255,255,.85)" : "#5a6b61";
          s.appendChild(el("text", { x: lx, y: ly - .05, "font-size": .078, "text-anchor": "middle", "font-weight": 600, fill: sub }, n));
          s.appendChild(el("text", { x: lx, y: ly + .085, "font-size": .15, "text-anchor": "middle", "font-weight": 700, fill: ink, "font-family": "Barlow Condensed, Barlow, sans-serif" }, runs[k].toLocaleString()));
          s.appendChild(el("text", { x: lx, y: ly + .17, "font-size": .066, "text-anchor": "middle", "font-weight": 600, fill: sub }, Math.round(100 * runs[k] / tot) + "%")); });
      } else if (view === "bdy") {
        spokes(); ttl = "Where the boundaries went";
        bd.filter(b => b.a != null).forEach(b => line(b, COL[b.r], many() ? .007 : .011, b.u ? (many() ? .6 : 1) : .3, 100));
      } else if (view === "swp") {
        spokes(); ttl = "Where the sweeps went · scoring sweeps";
        sw.filter(b => b.a != null && b.r > 0).forEach(b => line(b, SWC[b.sw], .011, b.u ? 1 : .3, 60));
      } else {
        spokes(); ttl = "Where the catches were taken";
        const at = b => P(b.a, Math.min(1.1, Math.max(.16, (b.ln || 20) / 100)) * ROPE);
        marks(s, wk.filter(b => ["behind", "cordon", "field", "caught"].includes(b.k) && b.a != null), b => at(b)[0], b => at(b)[1], .04, .035);
      }
      if (view === "all" && wmode === "area") rings();
      s.appendChild(el("rect", { x: -ROPE * .05, y: -ROPE * .016, width: ROPE * .1, height: ROPE * .2, rx: .004, fill: "#f2efbf", stroke: "#e8e4a8", "stroke-width": .005 }));
      $("wwt").textContent = ttl;
    }
    function watch(picked) {
      const items = picked.filter(b => b.u).map(b => ({ caption: what(b) + " · " + b.d, url: b.u, angles: null }));
      if (!items.length) return;
      /* the page's own player (cricket_core.video inline snippet): its playlists are a page-level
         binding, so a selection is put in beside the reels and opened as one of them */
      try {
        if (typeof vmData === "function" && typeof vmOpen === "function") {
          vmData(function () { VM_PLAYLISTS.__picked = { title: items.length === 1 ? "Selected ball" : "Selected balls", items }; vmOpen("__picked", 0); });
          return;
        }
      } catch (e) { /* no player on this page: open the first clip */ }
      window.open(items[0].url, "_blank", "noopener");
    }
    function draw() {
      const V = [["all", "All balls", legal.length], ["bdy", "Boundaries", bd.length], ["wkt", C.wk, wk.length]].concat(C.sweeps ? [["swp", "Sweeps", sw.length]] : []);
      const row = (id, list, cur, set) => { const g = $(id); g.innerHTML = "";
        list.forEach(([k, n, c]) => { const b = document.createElement("button"); b.type = "button"; b.className = cur === k ? "on" : ""; b.innerHTML = n + "<span>" + c.toLocaleString() + "</span>";
          b.onclick = () => { set(k); scope(); draw(); }; g.appendChild(b); }); };
      row("views", V, view, k => { view = k; });
      const A = [["any", "Over and round"], ["over", "Over"], ["round", "Round"]], PR = [["2", "Last 2 years"], ["5", "Last 5 years"], ["all", "All"]];
      row("angles", A.map(([k, n]) => [k, n, B.filter(b => b.lg && inAng(b, k) && inPer(b, per)).length]), ang, k => { ang = k; });
      row("periods", PR.map(([k, n]) => [k, n, B.filter(b => b.lg && inAng(b, ang) && inPer(b, k)).length]), per, k => { per = k; });
      // a phone shows the view and one Filters button that says what is set
      const setNow = [ang === "any" ? "" : A.find(a => a[0] === ang)[1] + " the wicket", per === "all" ? "" : PR.find(a => a[0] === per)[1]].filter(Boolean).join(" · ");
      const fb = $("fbtn"); fb.innerHTML = `<span>Filters</span><b>${setNow || "Over and round · all years"}</b><span>${open ? "▴" : "▾"}</span>`;
      fb.onclick = () => { open = !open; draw(); };
      $("more").classList.toggle("shut", !open);
      pitch(); hive(); wheel();
      const leg = $("leg"), cap = $("cap"), now = $("now");
      const set = view === "wkt" ? wk : view === "swp" ? sw : bd, n = set.length, film = set.filter(b => b.u).length;
      const scopeWords = [ang === "any" ? "" : ang + " the wicket", per === "all" ? "" : "the last " + per + " years"].filter(Boolean).join(", ");
      const present = DK.filter(([k]) => wk.some(b => kind(b) === k));
      const tail = '<span><i class="h"></i>No vision</span><span>A number is that many balls at one spot</span><span>Click balls to select them, then watch them together</span>';
      leg.innerHTML = view === "all" ? (wmode === "shots" ? [[1, "1 to 3"], [4, "Four"], [6, "Six"]].map(([r, n]) => `<span><i style="background:${RUNC[r]};${r === 1 ? "border:1.5px solid #9a9a9a;box-sizing:border-box" : ""}"></i>${n}</span>`).join("")
          + "<span>Click a shot to select it</span>" : "")
        : view === "wkt" ? present.map(([k, n, c]) => `<span><i style="background:${c}"></i>${n} ${wk.filter(b => kind(b) === k).length}</span>`).join("") + tail
        : (view === "bdy" ? `<span><i style="background:${COL[4]}"></i>Four</span><span><i style="background:${COL[6]}"></i>Six</span>`
          : Object.keys(SWN).filter(k => sw.some(b => b.sw === k)).map(k => `<span><i style="background:${SWC[k]}"></i>${SWN[k]}</span>`).join("")) + tail;
      const fcNote = D.fc ? " First-class balls are counted and have no vision." : "";
      cap.textContent = view === "all" ? `Share of the ${trk.length.toLocaleString()} balls with ball tracking, of ${legal.length.toLocaleString()} ${C.of}${scopeWords ? ", " + scopeWords : ""}. ${offSide}${fcNote}`
        : view === "bdy" ? `${n.toLocaleString()} boundaries${scopeWords ? ", " + scopeWords : ""}, ${set.filter(b => b.t).length.toLocaleString()} with ball tracking, ${film.toLocaleString()} with vision. ${offSide}${fcNote}`
        : view === "swp" ? `${n.toLocaleString()} sweeps${scopeWords ? ", " + scopeWords : ""}: ${Object.keys(SWN).map(k => [k, sw.filter(b => b.sw === k)]).filter(([, l]) => l.length).map(([k, l]) => l.length + " " + SWN[k].toLowerCase() + " for " + l.reduce((t, b) => t + b.r, 0) + " runs").join(", ")}. ${film.toLocaleString()} with vision. The wheel shows the sweeps that scored.${fcNote}`
        : `${n} ${C.wk.toLowerCase()}${scopeWords ? ", " + scopeWords : ""}. ${film} with vision. Bowled and LBW have no mark on the wheel. ${offSide}${fcNote}`;
      const picked = B.filter(x => sel.has(x.i)), seen = picked.filter(x => x.u).length, none = picked.length - seen;
      now.hidden = !picked.length;
      if (picked.length) {
        const li = b => `<li><b>${what(b)}</b> · ${b.d}${b.t ? " · " + lenName(b.pn) + ", pitched " + b.pn.toFixed(1) + " m" : " · no ball tracking"}${b.u ? "" : ' · <span class="nv">no vision for this ball</span>'}</li>`;
        const off = picked.filter(b => !(inAng(b, ang) && inPer(b, per))).length;
        const head = (picked.length === 1 ? "1 ball selected" : picked.length + " balls selected") + (off ? " · " + off + " outside the filters now set" : "");
        const play = !seen ? `<span class="nov">No vision for ${picked.length === 1 ? "this ball" : "these balls"}</span>`
          : `<button type="button" class="play" id="bwplay">▶ Watch ${seen === 1 ? (picked.length === 1 ? "this ball" : "1 ball") : seen + " balls"}</button>`;
        now.innerHTML = `<div class="nb"><div class="nh"><b>${head}</b>${none && seen ? `<span class="nv">${none} with no vision</span>` : ""}</div><ul>${picked.slice(0, 6).map(li).join("")}${picked.length > 6 ? `<li>and ${picked.length - 6} more</li>` : ""}</ul></div>`
          + `<div class="na">${play}<button type="button" class="clr" id="clr">Clear selection</button></div>`;
        $("clr").onclick = () => { sel.clear(); draw(); };
        if ($("bwplay")) $("bwplay").onclick = () => watch(picked);
      }
    }
    // for a screenshot: #view,open,shots
    const h = location.hash.slice(1).split(",");
    if (["all", "bdy", "wkt", "swp"].includes(h[0])) view = h[0];
    if (h.includes("open")) open = true;
    if (h.includes("shots")) wmode = "shots";
    draw();
  }
})();
