/* Scouting's Squad order tab (Tom, atq 08-12-2026): the coaches put the opposition in batting order
   and in bowling order, and tag each player Likely XI or In the squad. Set once here, and every
   page that lists them follows: Bowling plans, Their bowlers, the plan summary, Set Field Plans,
   and the player packs at the next Publish to players.

   Served as /coach/order.js. The page carries window.SQ = {series, players: [{id, name, sub, img,
   ini, tier, bat, bowl}]} with `bat` and `bowl` the built positions (null when the player is not in
   that list). Saved through the planner's notes save under the pack "sq", a row per player
   (/static/squadorder.js reads it for every other page). View only for anyone who is not a coach. */
(function () {
  "use strict";
  const SQ = window.SQ || {}, SO = window.SquadOrder, root = document.getElementById("sqo");
  if (!root || !SO) return;
  const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const P = Object.fromEntries((SQ.players || []).map(p => [String(p.id), p]));
  const built = k => (SQ.players || []).filter(p => p[k] != null).sort((a, b) => a[k] - b[k]).map(p => String(p.id));
  const st = { store: null, tier: {}, bat: [], bowl: [], dirty: false, busy: false, msg: "", err: false };

  function fromStore(store) {
    st.store = store;
    (SQ.players || []).forEach(p => { st.tier[p.id] = SO.tier(store, p.id, p.tier) || "squad"; });
    st.bat = SO.sort(store, built("bat"), "bat");
    st.bowl = SO.sort(store, built("bowl"), "bowl");
    st.dirty = false;
  }
  const fixed = id => ["withdrawn", "fringe"].includes(P[id].tier);
  const groupOf = id => fixed(id) ? P[id].tier : st.tier[id];
  const GROUPS = [["xi", "Likely XI"], ["squad", "In the squad"], ["fringe", "Fringe"], ["withdrawn", "Withdrawn"]];

  function column(kind, title, lead) {
    const ids = st[kind], edit = st.store && st.store.canEdit;
    let n = 0;
    const rows = GROUPS.map(([g, label]) => {
      const mine = ids.filter(id => groupOf(id) === g);
      if (!mine.length) return "";
      return `<h3>${label}<span>${mine.length}</span></h3>` + mine.map((id, i) => {
        const p = P[id]; n += 1;
        const av = p.img ? `<img class="av" src="${esc(p.img)}" alt="" loading="lazy">` : `<span class="av ini">${esc(p.ini)}</span>`;
        const move = edit && !fixed(id)
          ? `<button type="button" data-mv="-1" data-k="${kind}" data-id="${esc(id)}"${i === 0 ? " disabled" : ""} aria-label="Move ${esc(p.name)} up">▲</button>`
            + `<button type="button" data-mv="1" data-k="${kind}" data-id="${esc(id)}"${i === mine.length - 1 ? " disabled" : ""} aria-label="Move ${esc(p.name)} down">▼</button>`
            + `<button type="button" class="tag" data-tag="${esc(id)}">${g === "xi" ? "To squad" : "To XI"}</button>` : "";
        return `<div class="r"><span class="n">${n}</span>${av}<span class="nm"><b>${esc(p.name)}</b><i>${esc(p.sub || "")}</i></span><span class="act">${move}</span></div>`;
      }).join("");
    }).join("");
    return `<section class="col"><h2>${title}</h2><p class="cap">${lead}</p>${rows}</section>`;
  }

  function draw() {
    if (!st.store) { root.innerHTML = '<p class="cap">Loading the squad order…</p>'; return; }
    const edit = st.store.canEdit;
    const bar = edit ? `<div class="bar"><button type="button" class="on" data-save${st.dirty && !st.busy ? "" : " disabled"}>Save squad order</button>`
        + `<button type="button" data-undo${st.dirty && !st.busy ? "" : " disabled"}>Undo changes</button>`
        + `<span class="${st.err ? "err" : ""}">${esc(st.msg || (st.dirty ? "Not saved yet." : "Scouting follows a save at once. Players see it at the next Publish to players."))}</span></div>`
      : '<p class="cap">Set by the coaches. View only.</p>';
    root.innerHTML = bar + `<div class="cols">`
      + column("bat", "Batting order", "Their batters, on our bowling packs, Bowling plans and the plan summary.")
      + column("bowl", "Bowling order", "Their bowlers, on our batting packs and Their bowlers.") + `</div>`;
  }

  function move(kind, id, d) {
    const ids = st[kind], g = groupOf(id), mine = ids.filter(x => groupOf(x) === g), i = mine.indexOf(id), j = i + d;
    if (i < 0 || j < 0 || j >= mine.length) return;
    const a = ids.indexOf(id), b = ids.indexOf(mine[j]);
    ids[a] = mine[j]; ids[b] = id;
    st.dirty = true; st.msg = ""; draw();
  }
  function retag(id) {
    st.tier[id] = st.tier[id] === "xi" ? "squad" : "xi";
    // a player who joins a group goes to the end of it in both orders
    ["bat", "bowl"].forEach(k => { const ids = st[k], i = ids.indexOf(id); if (i >= 0) { ids.splice(i, 1); ids.push(id); } });
    st.dirty = true; st.msg = ""; draw();
  }
  // positions are counted through the groups in the order shown, so a saved order reads the same everywhere
  const shown = kind => GROUPS.flatMap(([g]) => st[kind].filter(id => groupOf(id) === g));

  async function save() {
    if (st.busy) return;
    st.busy = true; st.msg = "Saving…"; st.err = false; draw();
    const bat = shown("bat"), bowl = shown("bowl");
    let clash = false, failed = "";
    for (const p of (SQ.players || [])) {
      const id = String(p.id), row = st.store.rows[id] || { tier: "", bat: 0, bowl: 0, version: 0 };
      const want = { tier: fixed(id) ? "" : st.tier[id], bat: bat.indexOf(id) + 1, bowl: bowl.indexOf(id) + 1 };
      if (row.tier === want.tier && row.bat === want.bat && row.bowl === want.bowl) continue;
      let r, body = {};
      try {
        r = await fetch(`/fields/${encodeURIComponent(SQ.series)}/api/notes`, { method: "POST", credentials: "same-origin",
          headers: { "Content-Type": "application/json", "X-Requested-With": "fieldplanner" },
          body: JSON.stringify({ pack: SO.PACK, batter_id: id, version: row.version || 0, notes: SO.lines(want.tier, want.bat, want.bowl) }) });
        body = await r.json();
      } catch (e) { r = null; }
      if (r && r.ok) st.store.rows[id] = Object.assign({}, want, { version: body.version });
      else if (r && r.status === 409) { clash = true; break; }
      else { failed = (body && body.error) || "Not saved. Check the connection and try again."; break; }
    }
    st.busy = false;
    if (clash) {
      fromStore(await SO.load(SQ.series, false));
      st.msg = "Another coach saved the squad order first. Theirs is shown. Make your changes again and save."; st.err = true;
    } else if (failed) { st.msg = failed; st.err = true; }
    else { st.dirty = false; st.msg = "Saved."; }
    draw();
  }

  root.addEventListener("click", ev => {
    const b = ev.target.closest("button");
    if (!b || st.busy) return;
    if (b.dataset.mv) move(b.dataset.k, b.dataset.id, +b.dataset.mv);
    else if (b.dataset.tag) retag(b.dataset.tag);
    else if ("save" in b.dataset) save();
    else if ("undo" in b.dataset) { fromStore(st.store); st.msg = ""; draw(); }
  });
  window.addEventListener("beforeunload", ev => { if (st.dirty) { ev.preventDefault(); ev.returnValue = ""; } });

  draw();
  SO.load(SQ.series, false).then(store => { fromStore(store); draw(); });
})();
