"""vision_gate.py — is every clip on every served page the clip its button says it is?

The rule (Tom, 30-11-2026): a reel is scoped to whatever the page, tab or card around it is about.
A Spin card shows spin. A left-handers tab shows balls to left-handers. A death-overs tab shows
death overs. The same defect has shipped on a different page each time, because every earlier gate
opened only the page kinds it was written for and reported the rest as clean. `audit_pack_hands`
covers the hub and Pages packs. Nothing covered the coach site: on 30-11 its Pace and Spin packs
and every scope tab of the web reports were found serving one all-types playlist per batter.

So this gate does three things the earlier ones did not:

1. **It finds vision by looking for it, not by page name.** Every .html, .json and .js file under
   the bundle is scanned for clip urls, play buttons and playlist links. A file that carries any
   and is not a surface this gate knows how to read is a refusal, so a new page kind arrives as
   "unknown vision surface" and never as silence.
2. **What a button should show is read from the page around it** (the scope pane, the technique,
   the hand switch, the report's file name), never from what the builder says about its own reel.
3. **What a clip is comes from its url**, resolved to the delivery in the warehouse (or the
   Cricket-21 mirror, or the CricViz cache). The url is what plays, so the url is what is checked.

    venv/bin/python vision_gate.py coach coach_build --slug new-zealand-home-2026-27
    venv/bin/python vision_gate.py packs ~/hub_nz --slug new-zealand-home-2026-27 --with player_site_nz

Exit 0 only when every reel resolved and none broke a rule. On a pass it records a receipt (the
content hash of every file it read) which `playerpacks/upload_packs.py` requires before it sends a
page that carries vision. Needs the warehouse, and fails closed without it.
"""
import argparse
import csv
import hashlib
import html
import json
import os
import re
import sys
from urllib.parse import unquote

HERE = os.path.dirname(os.path.abspath(__file__))

# ── what counts as "this file carries vision" ────────────────────────────────────────────────────
try:
    from cricket_core.visiongate import carries_vision          # the one definition, shared with the uploader
except ImportError:                                             # an older cricket-core: audit only
    _H = re.compile(r'data-pl=|-vision\.html|\bvision/[\w\-]+\.html|"vision"\s*:|"reels"\s*:|\.player\.html|'
                    r'clips\.json|blob\.core\.windows\.net|hdvod\.cricket-21|VM_SRC|PL_SRC|PLAYLISTS|'
                    r'https?:[^"\'\s<>]+?\.(?:mp4|MP4)')

    def carries_vision(text, name=""):
        return bool(_H.search(text))

FAMILY = {"right_pace": "pace", "left_pace": "pace", "off_spin": "spin", "leg_spin": "spin",
          "left_orthodox": "spin", "left_unorthodox": "spin"}
GROUPS = set(FAMILY)
RED, WHITE = {"Test"}, {"ODI", "T20"}


# ── clip url -> the delivery it shows ────────────────────────────────────────────────────────────
def _norm(u):
    return unquote(str(u).replace("\\/", "/").split("?")[0]).strip()


_FAIRPLAY = re.compile(r'/fairplay/[^/]+/[^/]+/[^/]+/(\d+)/(?:.*/)?([^/]+)\.[A-Za-z0-9]+$')


_ML_FMT = {"1": "ODI", "2": "Test", "3": "Test", "4": "Test", "5": "Test", "6": "Test", "7": "T20"}


def match_fmt(match_length_id, series_name):
    """'Test' | 'ODI' | 'T20' for a match: red ball, one-day or T20. From the match's own length
    first, and the series name only when the length is one this table does not hold.

    The series name alone is not enough. `audit_pack_hands._series_fmt` reads "odi", "t20" and
    "test" out of it, and "International ICC Champions Trophy M" holds none of them, so every
    Champions Trophy clip came back with no format and the red-v-white check skipped it: Michael
    Bracewell's Test wicket reel carried five and Joe Root's ODI death reel two, unseen until
    30-11-2026. A clip whose format still cannot be told is a finding here, never a skip."""
    f = _ML_FMT.get(str(match_length_id).strip())
    if f:
        return f
    from audit_pack_hands import _series_fmt
    return _series_fmt(series_name)


def resolve(urls, quiet=False):
    """{normalised url: facts | None}. facts = {striker, bowler, hand, group, fmt, over, src}.
    A hand-cut clip in our own media store has no delivery behind it: facts {'src': 'handcut'}."""
    out, fair, c21 = {}, {}, set()
    for u in {_norm(x) for x in urls}:
        m = _FAIRPLAY.search(u)
        if m and ("fairplay" in u):
            fair[u] = (m.group(1), m.group(2).upper())
        elif "cricket-21.com" in u:
            c21.add(u)
        elif "packvision" in u or "/variations/" in u or "/fronton/" in u or "cricketmedia" in u:
            out[u] = {"src": "handcut"}
        else:
            out[u] = None
    if fair:
        from cricket_core.warehouse import set_conn_cursor, run_query
        from config import DATA_SCHEMA
        conn, cur = set_conn_cursor()
        keys = sorted(set(fair.values()))
        got = {}
        for i in range(0, len(keys), 400):
            ch = keys[i:i + 400]
            vals = ", ".join(f"('{mid}', '%{base}')" for mid, base in ch)
            q = (f"SELECT V.mid mid, V.pat pat, D.delivery_id did, D.striker_id sid, D.bowler_id bid, "
                 f"D.[over] ov, PL.batting_hand_id bh, SR.name series, M.match_length_id ml, "
                 f"CASE WHEN D.bowler_style_id IN ('1','2','3') AND D.bowler_hand_id='1' THEN 'right_pace' "
                 f"     WHEN D.bowler_style_id IN ('1','2','3') AND D.bowler_hand_id='2' THEN 'left_pace' "
                 f"     WHEN D.bowler_style_id='4' AND D.bowler_hand_id='1' THEN 'off_spin' "
                 f"     WHEN D.bowler_style_id='4' AND D.bowler_hand_id='2' THEN 'left_orthodox' "
                 f"     WHEN D.bowler_style_id='5' AND D.bowler_hand_id='1' THEN 'leg_spin' "
                 f"     WHEN D.bowler_style_id='5' AND D.bowler_hand_id='2' THEN 'left_unorthodox' "
                 f"     ELSE NULL END grp "
                 f"FROM (VALUES {vals}) V(mid, pat) "
                 f"JOIN [{DATA_SCHEMA}].[Deliveries] D ON D.match_id = V.mid AND D.video_file_name LIKE V.pat "
                 f"LEFT JOIN [{DATA_SCHEMA}].[Players] PL ON PL.player_id = D.striker_id "
                 f"LEFT JOIN [{DATA_SCHEMA}].[Matches] M ON M.match_id = D.match_id "
                 f"LEFT JOIN [{DATA_SCHEMA}].[Series] SR ON SR.series_id = M.series_id")
            for r in run_query(q, conn, cur):
                try:
                    ov = int(float(r["ov"]))
                except (TypeError, ValueError):
                    ov = None
                got[(str(r["mid"]), str(r["pat"])[1:].upper())] = {
                    "striker": str(r["sid"]), "bowler": str(r["bid"]),
                    "hand": "lhb" if r["bh"] == "2" else "rhb",
                    "group": r.get("grp") if r.get("grp") not in (None, "None") else None,
                    "fmt": match_fmt(r.get("ml"), r.get("series")), "over": ov, "src": "warehouse",
                    "did": str(r["did"])}
            if not quiet:
                print(f"    resolved {min(i + 400, len(keys)):,} of {len(keys):,} Fairplay clips", flush=True)
        for u, k in fair.items():
            out[u] = got.get(k)
    if c21:
        import sqlite3
        import c21_source
        import cricviz_source
        # a ball pulled from CricViz plays a Cricket-21 clip, and its own record names the players
        try:
            for fmt, rows in cricviz_source._all_rows().items():
                for r in rows:
                    u = _norm(r.get("c21_video_url") or "")
                    if u in c21:
                        try:
                            ov = int(float(r.get("over")))
                        except (TypeError, ValueError):
                            ov = None
                        out[u] = {"striker": str(r["striker_id"]), "bowler": str(r["bowler_id"]),
                                  "hand": "lhb" if r["striker_hand_id"] == "2" else "rhb",
                                  "group": cricviz_source._GROUP_OF.get(r["bowler_type_simple"]),
                                  "fmt": cricviz_source._COARSE[fmt], "over": ov, "src": "cricviz",
                                  "did": str(r["delivery_id"])}
        except Exception as e:                                      # noqa: BLE001
            print(f"    (CricViz cache not read: {type(e).__name__})")
        rest = sorted(u for u in c21 if u not in out)
        if rest:
            if not c21_source.available():
                raise SystemExit(f"vision gate: {len(rest)} Cricket-21 clip(s) and no mirror to resolve them. "
                                 "Refusing, an unchecked reel is what this gate exists to prevent.")
            con = sqlite3.connect(f"file:{c21_source.MIRROR}?mode=ro", uri=True)
            by_url = {}
            try:
                for i in range(0, len(rest), 500):
                    ch = rest[i:i + 500]
                    for did, url, ov in con.execute(
                            f"SELECT delivery_id, video_url, over FROM deliveries WHERE video_url IN ({','.join('?' * len(ch))})", ch):
                        by_url[_norm(url)] = (str(did), ov)
                miss = [u for u in rest if u not in by_url]
                if miss:        # the page may carry the url percent-encoded differently: match on the tail
                    tails = {u.rsplit("/", 1)[-1].upper(): u for u in miss}
                    for did, url, ov in con.execute("SELECT delivery_id, video_url, over FROM deliveries WHERE video_url IS NOT NULL"):
                        t = _norm(url).rsplit("/", 1)[-1].upper()
                        if t in tails:
                            by_url[tails[t]] = (str(did), ov)
            finally:
                con.close()
            facts = c21_source.delivery_facts([d for d, _o in by_url.values()])
            for u in rest:
                if u in by_url and by_url[u][0] in facts:
                    did, ov = by_url[u]
                    f = dict(facts[did])
                    try:
                        f["over"] = int(ov) + 1            # Cricket-21 counts overs from 0
                    except (TypeError, ValueError):
                        f["over"] = None
                    f["src"], f["did"] = "c21", did
                    out[u] = f
                else:
                    out[u] = None
    return out


def _phase(f):
    """'powerplay' | 'middle' | 'death' for a white-ball clip, from its own format's bands."""
    if not f or f.get("over") is None or f.get("fmt") not in WHITE:
        return None
    from cricket_core.formats import match_phase
    try:
        return match_phase(f["over"], "ODI" if f["fmt"] == "ODI" else "T20I")
    except Exception:                                               # noqa: BLE001
        return None


# ── reading a page ───────────────────────────────────────────────────────────────────────────────
def _read(p):
    with open(p, encoding="utf-8", errors="replace") as fh:
        return fh.read()


def _payload(path):
    """{key: {title, items}} from a clips file, whichever of the two shapes it is."""
    d = json.loads(_read(path))
    if isinstance(d.get("playlists"), dict):
        d = d["playlists"]
    out = {}
    for k, v in d.items():
        items = v.get("items") if isinstance(v, dict) else v
        if isinstance(items, list):
            out[k] = {"title": (v.get("title") if isinstance(v, dict) else "") or k,
                      "items": [it for it in items if isinstance(it, dict) and it.get("url")]}
    return out


def _page_playlists(path, text=None):
    """(playlists, source file) for a page that plays clips: a fetched sidecar or the inline block."""
    text = text if text is not None else _read(path)
    m = re.search(r'const (?:VM_SRC|PL_SRC) = "([^"]+)"', text)
    if m:
        side = os.path.normpath(os.path.join(os.path.dirname(path), m.group(1)))
        if not os.path.exists(side):
            return None, side
        return _payload(side), side
    m = re.search(r'(?:VM_PLAYLISTS|PLAYLISTS)\s*=\s*(\{.*?\});', text, re.S)
    if m and m.group(1).strip() not in ("{}",):
        d = json.loads(m.group(1))
        return {k: {"title": v.get("title") or k, "items": [i for i in v.get("items", []) if i.get("url")]}
                for k, v in d.items()}, path
    return {}, path


def _panes(text):
    """[(scope key, html)] for a web report: each `<div class='scope' data-scope='k'>` up to the next."""
    marks = [(m.start(), m.group(1)) for m in re.finditer(r"<div class='scope' data-scope='([^']+)'", text)]
    end = text.find("</main>")
    end = end if end > 0 else len(text)
    out = []
    for i, (pos, k) in enumerate(marks):
        out.append((k, text[pos:(marks[i + 1][0] if i + 1 < len(marks) else end)]))
    head = text[:marks[0][0]] if marks else text
    return out, head


def _window_json(text, name):
    m = re.search(r'window\.' + name + r'=(\{.*?\});</script>', text, re.S)
    return json.loads(m.group(1)) if m else None


# ── the checks ───────────────────────────────────────────────────────────────────────────────────
class Run:
    def __init__(self, slug, want_fmt):
        self.slug, self.want_fmt = slug, want_fmt
        self.reels = []            # (surface, page, context words, key, title, items, want dict)
        self.findings = []         # dict rows
        self.read = set()          # every file the gate opened and accounted for
        self.unknown = []
        self.index_links = []      # (index page, its folder, the page it links)

    def reel(self, surface, page, ctx, key, title, items, want):
        self.reels.append((surface, page, ctx, key, title, items, want))

    def fail(self, surface, page, ctx, key, rule, n_bad, n, detail):
        self.findings.append({"series": self.slug, "surface": surface, "page": page, "context": ctx,
                              "reel": key, "rule": rule, "wrong": n_bad, "clips": n, "detail": detail})


def _ptype(p):
    return {"pace": "pace", "spin": "spin"}.get(p)


def _ball_file(text, fn):
    """(clips, what they must be) for a pictures' ball file, or None when its name is not one the
    gate reads or does not agree with what the file says it holds. A file with no clips returns an
    empty list: nothing to check, and nothing wrong."""
    m = re.match(r"^(bowl|bat)_(\d+)_([a-z_]+)\.json$", fn)
    if not m:
        return None
    try:
        d = json.loads(text)
    except ValueError:
        return None
    items = [{"url": b["u"]} for b in d.get("balls") or [] if b.get("u")]
    if m.group(1) == "bowl":
        want = {"bowler": m.group(2), "hand": m.group(3)}
        ok = m.group(3) in ("lhb", "rhb") and str(d.get("id")) == m.group(2) and d.get("hand") == m.group(3)
    else:
        g = m.group(3)
        want = {"striker": m.group(2), **({"family": g} if g in ("pace", "spin") else {"type": g})}
        ok = (g in FAMILY or g in ("pace", "spin")) and str(d.get("id")) == m.group(2) and d.get("group") == g
    return (items, want) if ok else None


def collect_coach(root, slug, run):
    """Walk coach/<slug>/ and register every reel with what its place on the page says it must be."""
    base = os.path.join(root, "coach", slug)
    if not os.path.isdir(base):
        raise SystemExit(f"vision gate: no coach build at {base}")
    files = []
    for dp, _dn, fs in os.walk(base):
        for fn in fs:
            if fn.endswith((".html", ".json", ".js")):
                files.append(os.path.join(dp, fn))
    rel = lambda p: os.path.relpath(p, base).replace(os.sep, "/")
    containers = set()          # sidecars and gallery pages reached through a button

    for p in sorted(files):
        r = rel(p)
        text = _read(p)
        d, fn = os.path.dirname(r), os.path.basename(r)
        if not carries_vision(text, fn):
            continue

        # ── balls/<kind>_<id>_<scope>.json: the pictures' ball files (09-12-2026). A plan card opens
        #    bat_<batter>_<technique>.json for the technique it is showing, so the file is held to
        #    its own name: that batter against that exact type, or that bowler to that hand ──
        if d == "balls" and fn.endswith(".json"):
            run.read.add(p)
            got = _ball_file(text, fn)
            if got is None:
                run.fail("card balls", r, "", fn, "NAME", 0, 0, "a ball file under a name no rule reads, or its name and what it says it holds do not agree")
            elif got[0]:
                run.reels.append(("card balls", r, "", fn, fn, got[0], got[1]))
            continue

        # ── web/<kind>_<pid>.html: scope panes ──
        m = re.match(r"^(batting|bowling)_(\d+)\.html$", fn) if d == "web" else None
        if m:
            kind, pid = m.groups()
            run.read.add(p)
            pls, src = _page_playlists(p, text)
            if pls is None:
                run.fail("web report", r, "", "", "MISSING", 0, 0, f"the page names a clips file that is not there: {rel(src)}")
                continue
            if src != p:
                containers.add(src)
            panes, head = _panes(text)
            for k in re.findall(r"data-pl=['\"]([^'\"]+)['\"]", head):
                run.fail("web report", r, "page header", k, "UNSCOPED", 0, 0, "a play button outside every scope tab")
            for scope, html_ in panes:
                want = {"striker" if kind == "batting" else "bowler": pid}
                s = scope.lower()
                if s == "all":
                    pass
                elif kind == "batting" and s in GROUPS:
                    want["type"] = s
                elif kind == "bowling" and s in ("rhb", "lhb"):
                    want["hand"] = s
                elif kind == "bowling" and s in ("powerplay", "middle", "death"):
                    want["phase"] = s
                else:
                    run.fail("web report", r, f"tab {scope}", "", "UNKNOWN-SCOPE", 0, 0, "a scope tab this gate has no rule for")
                    continue
                for k in sorted(set(re.findall(r"data-pl=['\"]([^'\"]+)['\"]", html_))):
                    pl = pls.get(k)
                    if not pl:
                        run.fail("web report", r, f"tab {scope}", k, "MISSING", 0, 0, "the button's reel is not in the page's clips file")
                        continue
                    if kind == "bowling" and s == "all" and k in ("variations", "fronton"):
                        # hand-free and hand-supplied (the analyst's set, the supplied front-on video), on
                        # the All tab only: every clip must be one of ours, with no delivery behind it
                        run.reel("web report", r, f"tab {scope}", k, pl["title"], pl["items"], {"handcut": True})
                        continue
                    run.reel("web report", r, f"tab {scope}", k, pl["title"], pl["items"], want)
                # the tab's pitch visuals (11-12-2026): drawn from the page's own ball file, the tab's part
                # of it and no wider. A type tab shows that type, a hand tab that hand, the All tab the
                # whole record (a bowler's as one block per hand)
                # the class carries the layout too (`bw wide pvb`), so it is matched by its last word: a
                # pattern on the exact class would stop matching and check nothing
                blocks_ = re.findall(r"<div class='bw[^']*\bpvb' data-src='([^']+)' data-only='([^']+)'", html_)
                if "pvb" in html_ and not blocks_:
                    run.fail("web report", r, f"tab {scope}", "", "PICTURES-SCOPE", 0, 0, "pitch visuals this gate could not read")
                for bsrc, only in blocks_:
                    own = f"balls/{'bat' if kind == 'batting' else 'bowl'}_{pid}.json"
                    try:
                        o = json.loads(html.unescape(only))
                    except ValueError:
                        o = None
                    ok = (bsrc.split("?")[0] == own and isinstance(o, dict)
                          and (o.get("g") == s if kind == "batting" and s != "all" else
                               o.get("h") == s if kind == "bowling" and s != "all" else
                               o.get("all") == 1 and set(o) <= {"all", "h"}))
                    if not ok:
                        run.fail("web report", r, f"tab {scope}", bsrc, "PICTURES-SCOPE", 0, 0,
                                 f"pitch visuals showing {html.unescape(only)} from {bsrc} on the {scope} tab")
            continue

        # ── web/balls/<bat|bowl>_<pid>.json: a report's ball file (11-12-2026). One file a player, each
        #    ball saying which tab holds it, so each clip is held to its own ball: a batter's to that
        #    batter and the ball's type, a bowler's to that bowler and the ball's hand ──
        if d == "web/balls" and fn.endswith(".json"):
            run.read.add(p)
            m2 = re.match(r"^(bat|bowl)_(\d+)\.json$", fn)
            try:
                bd = json.loads(text) if m2 else None
            except ValueError:
                bd = None
            if not bd or str(bd.get("id")) != m2.group(2) or bd.get("kind") != ("batter" if m2.group(1) == "bat" else "bowler"):
                run.fail("report balls", r, "", fn, "NAME", 0, 0, "a report ball file under a name no rule reads, or its name and what it says it holds do not agree")
                continue
            groups_ = {}
            for b in bd.get("balls") or []:
                if not b.get("u"):
                    continue
                if m2.group(1) == "bat":
                    g = b.get("g")
                    if g and g not in GROUPS:
                        run.fail("report balls", r, "", fn, "UNKNOWN-SCOPE", 0, 0, f"a ball under type {g}")
                        continue
                    key = g or ""
                else:
                    key = b.get("h") or ""
                groups_.setdefault(key, []).append({"url": b["u"]})
            for key, items in sorted(groups_.items()):
                if m2.group(1) == "bat":
                    want = {"striker": m2.group(2), **({"type": key} if key else {})}
                else:
                    if key not in ("rhb", "lhb"):
                        run.fail("report balls", r, "", fn, "UNKNOWN-SCOPE", 0, len(items), "balls with no hand")
                        continue
                    want = {"bowler": m2.group(2), "hand": key}
                run.reels.append(("report balls", r, key or "untyped", fn, fn, items, want))
            continue
        if d == "web" and fn.endswith(".clips.json"):
            containers.add(p)
            continue

        # ── plans/<pack>.html: one card per batter, one technique at a time ──
        if d == "plans" and fn.endswith(".html"):
            run.read.add(p)
            pk = _window_json(text, "PK")
            if pk is None:
                run.unknown.append(r)
                continue
            fam = _ptype(pk.get("pack"))
            # the pictures a card can open: one ball file per batter and technique, each a technique
            # of this pack, each a file the gate reads under balls/ (09-12-2026)
            ids = {str(b.get("id")) for b in pk.get("batters", [])}
            for key in (pk.get("balls") or {}):
                pid, _s, g = key.partition("|")
                bf = os.path.join(base, "balls", f"bat_{pid}_{g}.json")
                if pid not in ids or g not in GROUPS or FAMILY[g] != fam:
                    run.fail("plan pack", r, key, "", "UNKNOWN-SCOPE", 0, 0, f"pictures for {key} on the {pk.get('pack')} pack")
                elif not os.path.exists(bf):
                    run.fail("plan pack", r, key, "", "MISSING", 0, 0, f"ball file not built: balls/bat_{pid}_{g}.json")
            for b in pk.get("batters", []):
                for g, row in (b.get("groups") or {}).items():
                    link = row.get("vision") if "vision" in row else b.get("vision")
                    if not link or not row.get("balls"):
                        continue
                    ctx = f"{b.get('name')} · {g}"
                    if g not in GROUPS or FAMILY[g] != fam:
                        run.fail("plan pack", r, ctx, "", "UNKNOWN-SCOPE", 0, 0, f"technique {g} on the {pk.get('pack')} pack")
                        continue
                    href, _h, frag = link.partition("#")
                    tgt = os.path.normpath(os.path.join(os.path.dirname(p), href))
                    if not os.path.exists(tgt):
                        run.fail("plan pack", r, ctx, "", "MISSING", 0, 0, f"vision page not built: {href}")
                        continue
                    pls, src = _page_playlists(tgt)
                    containers.update({tgt, src})
                    if not pls:
                        run.fail("plan pack", r, ctx, "", "MISSING", 0, 0, f"vision page has no clips: {href}")
                        continue
                    # a gallery shows every reel it holds, whichever one the link opens on
                    for k, pl in sorted(pls.items()):
                        run.reel("plan pack", r, ctx, k, pl["title"], pl["items"], {"striker": str(b["id"]), "type": g})
            continue

        # ── batting/index.html: their bowlers, a hand at a time ──
        if d == "batting" and fn == "index.html":
            run.read.add(p)
            bk = _window_json(text, "BK")
            if bk is None:
                run.unknown.append(r)
                continue
            # the pictures a card can open: one ball file per bowler and hand, each a bowler on
            # this page, each a file the gate reads under balls/ (10-12-2026)
            ids = {str(b.get("id")) for b in bk.get("bowlers", [])}
            for key in (bk.get("balls") or {}):
                bid, _s, h = key.partition("|")
                bf = os.path.join(base, "balls", f"bowl_{bid}_{h}.json")
                if bid not in ids or h not in ("rhb", "lhb"):
                    run.fail("their bowlers", r, key, "", "UNKNOWN-SCOPE", 0, 0, f"pictures for {key} on Their bowlers")
                elif not os.path.exists(bf):
                    run.fail("their bowlers", r, key, "", "MISSING", 0, 0, f"ball file not built: balls/bowl_{bid}_{h}.json")
            for b in bk.get("bowlers", []):
                if not b.get("vision"):
                    continue
                tgt = os.path.normpath(os.path.join(os.path.dirname(p), b["vision"]))
                if not os.path.exists(tgt):
                    run.fail("their bowlers", r, b.get("name"), "", "MISSING", 0, 0, f"vision page not built: {b['vision']}")
                    continue
                pls, src = _page_playlists(tgt)
                containers.update({tgt, src})
                reels = b.get("reels") or {}
                shown = set()
                for h in ("RHB", "LHB"):
                    for kind, key in (("stock", "stock"), ("wicket", "wkt"), ("new_ball", "nb")):
                        if (reels.get(h) or {}).get(kind):
                            shown.add(key + h[0])
                if reels.get("var"):
                    shown.add("var")
                for k in sorted(shown - set(pls or {})):
                    run.fail("their bowlers", r, b.get("name"), k, "MISSING", 0, 0, "the card's button has no reel on the vision page")
                notes = reels.get("notes") or {}
                for k, pl in sorted((pls or {}).items()):
                    m2 = re.match(r"^(stock|wkt|nb)([RL])$", k)
                    if k == "var":
                        run.reel("their bowlers", r, f"{b.get('name')} · variations", k, pl["title"], pl["items"],
                                 {"handcut": True})
                    elif m2:
                        want = {"bowler": str(b["id"]), "hand": "rhb" if m2.group(2) == "R" else "lhb"}
                        n = notes.get(k) or {}
                        if n.get("hand"):                  # a declared other-hand reel, said on the button
                            want["hand"] = n["hand"]
                        if n.get("fmt"):                   # a declared borrow from another format, said too
                            want["fmt_ok"] = n["fmt"]
                        run.reel("their bowlers", r, f"{b.get('name')} · to {'right' if m2.group(2) == 'R' else 'left'}-handers",
                                 k, pl["title"], pl["items"], want)
                    else:
                        run.fail("their bowlers", r, b.get("name"), k, "UNKNOWN-REEL", 0, len(pl["items"]), "a reel key this gate has no rule for")
            continue
        if d == "vision" and fn.endswith((".html", ".json")):
            containers.add(p)
            continue

        # ── the A4 reports, their print and gallery pages: reports/ in a coach build, and a group
        # folder (pace/, spin/, batters/) in a frozen portal copy. Told by the file name. ──
        if d == "reports" or re.search(r"_(batting|bowling)_", fn):
            if fn.endswith(".clips.json"):
                containers.add(p)
                continue
            stem = fn[:-len(".player.html")] if fn.endswith(".player.html") else \
                fn[:-len(".pmode.html")] if fn.endswith(".pmode.html") else fn[:-len(".html")]
            mb = re.match(r"^(.+?)_batting_(test|odi|t20)_(lhb|rhb)(?:_vs_([a-z_]+))?$", stem)
            mw = re.match(r"^(.+?)_bowling_(pace|spin)_(test|odi|t20)(?:_(all|lhb|rhb))?$", stem)
            if not (mb or mw):
                run.unknown.append(r)
                continue
            run.read.add(p)
            pls, src = _page_playlists(p, text)
            if pls is None:
                run.fail("A4 report", r, "", "", "MISSING", 0, 0, f"the page names a clips file that is not there: {rel(src)}")
                continue
            if src != p:
                containers.add(src)
            want = {"one_striker": True, "striker_hand": mb.group(3)} if mb else {"one_bowler": True, "family": mw.group(2)}
            if mb and mb.group(4):
                g = mb.group(4)
                want["type" if g in GROUPS else "family"] = g
            if mw and mw.group(4) in ("lhb", "rhb"):
                want["hand"] = mw.group(4)
            want["page_fmt"] = {"test": "Test", "odi": "ODI", "t20": "T20"}[(mb or mw).group(2 if mb else 3)]
            keys = sorted(set(re.findall(r'data-pl=[\'"]([^\'"]+)[\'"]', text))) if not fn.endswith(".player.html") else sorted(pls)
            for k in keys:
                pl = pls.get(k)
                if not pl:
                    run.fail("A4 report", r, "", k, "MISSING", 0, 0, "the button's reel is not in the page's clips file")
                    continue
                w = dict(want)
                if k in ("powerplay", "death"):
                    w["phase"] = k
                run.reel("A4 report", r, stem, k, pl["title"], pl["items"], w)
            continue

        # ── a frozen portal copy's attack cards: how bowlers have gone at one of our batters ──
        if d == "attacked-our-squad" and fn.endswith(".html"):
            if fn.endswith("-vision.html"):
                containers.add(p)
                continue
            run.read.add(p)
            h1 = re.search(r"<h1[^>]*>(.*?)</h1>", text, re.S)
            import html as _html
            nm = _html.unescape(re.sub(r"<[^>]+>", "", h1.group(1))).strip().lower() if h1 else ""
            players = json.load(open(os.path.join(HERE, "players.json"), encoding="utf-8"))
            pid = next((i for i, rec in players.items() if (rec.get("name") or "").lower() == nm), None)
            if pid is None:
                run.fail("attack card", r, nm, "", "BLIND", 0, 0, "the page's player resolves to no id, so no reel on it can be checked")
                continue
            vp = p[:-len(".html")] + "-vision.html"
            pls, src = _page_playlists(vp) if os.path.exists(vp) else (None, vp)
            if pls is None:
                pls, src = _page_playlists(p, text)
            containers.add(src)
            keys = set(re.findall(r'-vision\.html#([A-Za-z0-9_]+)', text)) | set(re.findall(r'data-pl=[\'"]([^\'"]+)[\'"]', text))
            for k in sorted(keys):
                pl = (pls or {}).get(k)
                if not pl:
                    run.fail("attack card", r, nm, k, "MISSING", 0, 0, "the button's reel is not on the vision page")
                    continue
                want = {"striker": str(pid), "page_fmt": "Test"}      # attack cards read Tests
                m3 = re.match(r"^c\d+([ps])\d+$", k)
                if m3:                                               # a plan cell of the pace or the spin table
                    want["family"] = "pace" if m3.group(1) == "p" else "spin"
                elif not re.match(r"^s\d+$", k):
                    run.fail("attack card", r, nm, k, "UNKNOWN-REEL", 0, len(pl["items"]), "a reel key this gate has no rule for")
                    continue
                run.reel("attack card", r, nm, k, pl["title"], pl["items"], want)
            continue

        # ── an index of reports: it plays nothing itself, so every report it links must be one this
        # gate reads, and a folder that names a scope must link reports of that scope ──
        if fn == "index.html":
            run.read.add(p)
            for href in sorted(set(re.findall(r'href="([^"#?]+\.html)', text))):
                if href.startswith(("http", "/")):
                    continue
                tgt = os.path.normpath(os.path.join(os.path.dirname(p), href))
                run.index_links.append((r, d, tgt))
            continue

        # ── anything else that carries vision is a surface nobody taught this gate ──
        if fn in ("nav.json",):
            continue
        run.unknown.append(r)

    for r, d, tgt in run.index_links:
        if not os.path.exists(tgt):
            continue                                    # a dead link is check_site's to report
        if tgt not in run.read and tgt not in containers and carries_vision(_read(tgt), os.path.basename(tgt)):
            run.fail("report index", r, "", "", "UNKNOWN-SURFACE", 0, 0, f"links a page that carries vision and no rule reads: {rel(tgt)}")
        stem = re.sub(r"\.(pmode|player)$", "", os.path.basename(tgt)[:-len(".html")])
        top = d.split("/")[0]
        if top.startswith("batters-to-") and "_batting_" in stem:
            fam = top.rsplit("-", 1)[-1]
            m4 = re.search(r"_vs_([a-z_]+)$", stem)
            if not m4 or (m4.group(1) != fam and FAMILY.get(m4.group(1)) != fam):
                run.fail("report index", r, top, "", "INDEX-SCOPE", 0, 0, f"a {fam} folder links a report that is not against {fam}: {os.path.basename(tgt)}")
        if top.startswith("bowlers-vs-") and "_bowling_" in stem:
            hand = top.rsplit("-", 1)[-1]
            if not stem.endswith("_" + hand):
                run.fail("report index", r, top, "", "INDEX-SCOPE", 0, 0, f"a {hand} folder links a report that is not to {hand}: {os.path.basename(tgt)}")

    # a sidecar nothing links is not served to anyone through a button, but it is still uploaded
    for p in sorted(files):
        if p in run.read:
            continue
        r = rel(p)
        if p in containers:
            run.read.add(p)
    return files


def check(run, quiet=False):
    urls = [it["url"] for *_x, items, _w in run.reels for it in items]
    facts = resolve(urls, quiet=quiet)
    for surface, page, ctx, key, title, items, want in run.reels:
        n = len(items)
        fs = [facts.get(_norm(it["url"])) for it in items]
        if not items:
            run.fail(surface, page, ctx, key, "EMPTY", 0, 0, "a button with no clips behind it")
            continue
        if want.get("handcut"):
            bad = [f for f in fs if not f or f.get("src") != "handcut"]
            if bad:
                run.fail(surface, page, ctx, key, "HANDCUT", len(bad), n, "a variations reel holding clips that are not from the analyst's set")
            continue
        unres = [it["url"] for it, f in zip(items, fs) if not f or f.get("src") == "handcut"]
        if unres:
            run.fail(surface, page, ctx, key, "UNRESOLVED", len(unres), n,
                     "clip(s) that map to no delivery, e.g. " + unres[0].rsplit("/", 1)[-1][:60])
        fs = [f for f in fs if f and f.get("src") != "handcut"]
        if not fs:
            continue

        def tally(vals):
            c = {}
            for v in vals:
                c[v] = c.get(v, 0) + 1
            return " · ".join(f"{k} {v}" for k, v in sorted(c.items(), key=lambda kv: -kv[1]))

        if want.get("type"):
            bad = [f for f in fs if f.get("group") != want["type"]]
            if bad:
                fam = {FAMILY.get(f.get("group")) for f in bad}
                rule = "TYPE-FAMILY" if fam - {FAMILY[want["type"]]} else "TYPE"
                run.fail(surface, page, ctx, key, rule, len(bad), n,
                         f"should be all {want['type']}, holds {tally(f.get('group') or 'uncoded' for f in fs)}")
        if want.get("family"):
            bad = [f for f in fs if FAMILY.get(f.get("group")) != want["family"]]
            if bad:
                run.fail(surface, page, ctx, key, "TYPE-FAMILY", len(bad), n,
                         f"should be all {want['family']}, holds {tally(f.get('group') or 'uncoded' for f in fs)}")
        if want.get("hand"):
            bad = [f for f in fs if f.get("hand") != want["hand"]]
            if bad:
                run.fail(surface, page, ctx, key, "HAND", len(bad), n,
                         f"should be all to {want['hand']}, holds {tally(f.get('hand') for f in fs)}")
        if want.get("striker_hand"):
            bad = [f for f in fs if f.get("hand") != want["striker_hand"]]
            if bad:
                run.fail(surface, page, ctx, key, "HAND", len(bad), n,
                         f"the report is of a {want['striker_hand']}, holds {tally(f.get('hand') for f in fs)}")
        for side in ("striker", "bowler"):
            if want.get(side):
                bad = [f for f in fs if f.get(side) and f[side] != want[side]]
                if bad:
                    run.fail(surface, page, ctx, key, "OWNER", len(bad), n,
                             f"{side} should be {want[side]}, holds {tally(f.get(side) for f in fs)}")
            if want.get("one_" + side):
                got = {f.get(side) for f in fs if f.get(side)}
                if len(got) > 1:
                    run.fail(surface, page, ctx, key, "OWNER", 0, n, f"one {side}'s report, holds {tally(f.get(side) for f in fs)}")
        if want.get("phase"):
            bad = [f for f in fs if _phase(f) != want["phase"]]
            if bad:
                run.fail(surface, page, ctx, key, "PHASE", len(bad), n,
                         f"should be all {want['phase']}, holds {tally(_phase(f) or 'none' for f in fs)}")
        # red v white: against the page's own format when its name gives one, else the series'
        pf = want.get("page_fmt") or run.want_fmt
        if pf:
            ok = (WHITE if pf in WHITE else RED) | ({want["fmt_ok"]} if want.get("fmt_ok") else set())
            bad = [f for f in fs if f.get("fmt") and f["fmt"] not in ok]
            if bad:
                run.fail(surface, page, ctx, key, "FORMAT", len(bad), n,
                         f"a {pf} page, holds {tally(f.get('fmt') or 'unknown' for f in fs)}")
            blind = [f for f in fs if not f.get("fmt")]
            if blind:
                run.fail(surface, page, ctx, key, "FORMAT-UNKNOWN", len(blind), n,
                         "clip(s) from a match whose format cannot be told, so red v white was not checked")


# ── receipts ─────────────────────────────────────────────────────────────────────────────────────
def _md5(p):
    h = hashlib.md5()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_receipt(files, slug, what):
    from cricket_core import visiongate
    visiongate.record({_md5(p): os.path.basename(p) for p in files}, slug, what)


def _fmt_of(slug):
    sq = json.load(open(os.path.join(HERE, "squads.json"), encoding="utf-8")).get(slug) or {}
    f = str(sq.get("format") or "").lower()
    if not f:
        from build_coach_site import _series, _fmt_level
        f = _fmt_level(_series(slug))[0]
    return {"test": "Test", "odi": "ODI"}.get(f, "T20")


def gate_coach(root, slug, out_csv=None, receipt=True, quiet=False):
    run = Run(slug, _fmt_of(slug))
    files = collect_coach(root, slug, run)
    for r in run.unknown:
        run.fail("unknown", r, "", "", "UNKNOWN-SURFACE", 0, 0, "this file carries vision and no rule reads it")
    check(run, quiet=quiet)
    n_clips = sum(len(i) for *_x, i, _w in run.reels)
    by = {}
    for f in run.findings:
        by[(f["surface"], f["rule"])] = by.get((f["surface"], f["rule"]), 0) + 1
    print(f"  {slug}: {len(run.reels):,} reels, {n_clips:,} clips on {len({r[1] for r in run.reels}):,} pages "
          f"({run.want_fmt}) · {len(run.findings):,} finding(s)")
    seen = {}
    for r in run.reels:
        seen[r[0]] = seen.get(r[0], 0) + 1
    print("     reels read: " + " · ".join(f"{k} {v:,}" for k, v in sorted(seen.items())))
    for (s, rule), n in sorted(by.items()):
        print(f"     {s:<14} {rule:<16} {n:,}")
    if out_csv:
        new = not os.path.exists(out_csv)
        with open(out_csv, "a", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=["series", "surface", "page", "context", "reel", "rule", "wrong", "clips", "detail"])
            if new:
                w.writeheader()
            w.writerows(run.findings)
    if not run.findings and receipt:
        write_receipt(files, slug, "coach")
        print(f"     clean. Receipt written for {len(files):,} files.")
    return run


def gate_packs(site, slug, also=(), receipt=True):
    """The hub or Pages packs: `audit_pack_hands` reads every pack page and button. Anything else in
    the folder that carries vision and is not a pack page, a vision page or a clips file is refused."""
    from audit_pack_hands import run_audit, _pack_pages
    from squads import opp_key
    fmt = _fmt_of(slug)
    site = os.path.abspath(site)
    also = tuple(os.path.abspath(a) for a in also)
    bad, known = 0, set()
    # the hub's pages, then the pack pages of every bundle served beside it: the Pages build goes up
    # under players/ with pack pages of its own, and a receipt is only for a page that was read
    for tree, others in [(site, also)] + [(a, ()) for a in also]:
        pages = {os.path.join(root, fn) for root, fn, _k, _s in _pack_pages(tree)
                 if slug in root.replace(os.sep, "/").split("/") or tree == site}
        if not pages:
            continue
        sub = next((os.path.join(tree, d) for d in (slug, os.path.join("packs", slug)) if os.path.isdir(os.path.join(tree, d))), tree)
        print(f"  pack pages under {sub}")
        r = run_audit(sub, opp_key(slug), slug, fmt={"T20": "T20I"}.get(fmt, fmt), also=(tree,) + tuple(others))
        bad += bool(r["mixed"] or r["wrong"] or r["pooled"] or r["offfmt"] or r["owner"] or r["type"] or r["unres"]
                    or r["blind"] or r["hands_empty"] or r["unknown"])
        known |= {os.path.join(root, fn) for root, fn, _k, _s in _pack_pages(sub)}
    # The round 3 cards' ball files (build_card_balls.py, 08-12-2026): every ball that can be clicked
    # carries its clip. bowl_<bid>_<hand>.json is that bowler to that hand, bat_<bid>_<group>.json
    # that batter against that exact type (a macro pace or spin file is held to the family), and
    # every clip is the pack's red or white ball. A ball file under any other name is a stray.
    brun = Run(slug, fmt)
    for base in (site,) + also:
        for dp, _dn, fs in os.walk(base, followlinks=True):
            parts = dp.replace(os.sep, "/").split("/")
            if slug not in parts or parts[-1] != "balls":
                continue
            for fn in fs:
                m = re.match(r"^(bowl|bat)_(\d+)_([a-z_]+)\.json$", fn)
                if not m:
                    continue
                p = os.path.join(dp, fn)
                try:
                    d = json.loads(_read(p))
                except ValueError:
                    brun.fail("card balls", os.path.relpath(p, base), "", fn, "UNREADABLE", 0, 0, "not JSON")
                    known.add(p)
                    continue
                items = [{"url": b["u"]} for b in d.get("balls") or [] if b.get("u")]
                if m.group(1) == "bowl":
                    want = {"bowler": m.group(2), "hand": m.group(3)}
                    ok = m.group(3) in ("lhb", "rhb") and str(d.get("id")) == m.group(2) and d.get("hand") == m.group(3)
                else:
                    g = m.group(3)
                    want = {"striker": m.group(2), **({"family": g} if g in ("pace", "spin") else {"type": g})}
                    ok = (g in FAMILY or g in ("pace", "spin")) and str(d.get("id")) == m.group(2) and d.get("group") == g
                if not ok:
                    brun.fail("card balls", os.path.relpath(p, base), "", fn, "NAME", 0, len(items),
                              "the file's name and what it says it holds do not agree")
                if items:
                    brun.reels.append(("card balls", os.path.relpath(p, base), "", fn, fn, items, want))
                known.add(p)
    if brun.reels or brun.findings:
        check(brun, quiet=True)
        n_clips = sum(len(i) for *_x, i, _w in brun.reels)
        print(f"  card balls: {len(brun.reels):,} files, {n_clips:,} clips · {len(brun.findings):,} finding(s)")
        for f in brun.findings[:40]:
            print(f"     {f['rule']:<14} {f['page']}: {f['wrong']} of {f['clips']} · {f['detail']}")
        bad += bool(brun.findings)
    files, strays = [], []
    for base in (site,) + also:
        for dp, _dn, fs in os.walk(base, followlinks=True):
            if slug not in dp.replace(os.sep, "/").split("/"):
                continue
            for fn in fs:
                if not fn.endswith((".html", ".json", ".js")):
                    continue
                p = os.path.join(dp, fn)
                files.append(p)
                if p in known or fn.endswith(("-vision.html", "-clips.json")):
                    continue
                if carries_vision(_read(p), fn):
                    strays.append(os.path.relpath(p, base))
    for s in strays:
        print(f"  UNKNOWN-SURFACE {s}: carries vision and is not a pack page")
    if bad or strays:
        return 1
    if receipt:
        write_receipt(files, slug, "packs")
        print(f"     clean. Receipt written for {len(files):,} files.")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=("coach", "packs"))
    ap.add_argument("root", help="coach: the folder holding coach/. packs: the bundle holding packs/ or the pack pages")
    ap.add_argument("--slug", action="append", required=True)
    ap.add_argument("--with", dest="also", nargs="*", default=[], help="packs: bundles served beside it (the Pages build)")
    ap.add_argument("--csv", help="append every finding to this file")
    ap.add_argument("--no-receipt", action="store_true", help="audit only")
    a = ap.parse_args()
    root = a.root if os.path.isabs(a.root) else os.path.join(os.getcwd(), a.root)
    rc = 0
    for slug in a.slug:
        if a.what == "coach":
            run = gate_coach(root, slug, out_csv=a.csv, receipt=not a.no_receipt)
            rc |= 1 if run.findings else 0
        else:
            rc |= gate_packs(root, slug, also=a.also, receipt=not a.no_receipt)
    print("VISION GATE: " + ("REFUSED" if rc else "clean"))
    return rc


if __name__ == "__main__":
    sys.exit(main())
