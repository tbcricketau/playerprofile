"""
publish_site.py — build a static, shareable, SERIES-organised bundle of scouting reports with
FRESH video links. The "Option 3" pipeline: static hosting + a periodic refresh, no backend and
no new IT grant. It uses your SSO to mint a long (near-7-day) read SAS, bakes it into a
self-contained `site/` folder you upload to any static host (or `--deploy-repo` to GitHub Pages).

Navigation (driven by `series.json`): **Series → Report type → Reports**, e.g.
    Bangladesh Home Test Series 2026 → Opposition Bowlers to LHB → Taijul / Mehidy / Nahid.
Each series has a `target_country` that conditions the video precedence — but that is baked at
RENDER time (`build_reports.py --target-country …`), so render a series' reports with its country
first; this script only refreshes the SAS and assembles the site.

Because a user-delegation SAS can't outlive 7 days, **re-run this every few days** and re-upload.
Offline copies go stale after the SAS window; the bundled PDF is the offline fallback.

Run:
    .\\venv\\Scripts\\python.exe publish_site.py                         # build site/ from series.json
    .\\venv\\Scripts\\python.exe publish_site.py --deploy-repo https://github.com/tbcricketau/scouting-reports.git
"""
import argparse
import datetime
import glob
import html
import json
import os
import re
import shutil
import stat
import subprocess
import sys


def _rmtree(path):
    """shutil.rmtree that survives Windows read-only files (git objects are read-only)."""
    def _onexc(func, p, exc):
        try:
            os.chmod(p, stat.S_IWRITE)
            func(p)
        except Exception:
            pass
    if os.path.isdir(path):
        try:
            shutil.rmtree(path, onexc=_onexc)          # Python 3.12+
        except TypeError:
            shutil.rmtree(path, onerror=lambda f, p, e: (_onexc(f, p, e)))


from cricket_core.video import (get_fairplay_sas, prime_vision, get_hawkeye_sas, resolve_clip,
                                  inline_player_snippet, build_player_html, playlist_payload)

HERE = os.path.dirname(os.path.abspath(__file__))
REPORTS_DIR = os.path.join(HERE, "reports")
SERIES_JSON = os.path.join(HERE, "series.json")
DEFAULT_SAS_HOURS = 156          # ~6.5 days; a user-delegation SAS can't exceed 7 days
_SNIPPET_RE = re.compile(r"<!--PLAYER_SNIPPET_START-->.*?<!--PLAYER_SNIPPET_END-->", re.S)
_FILE_URL_RE = re.compile(r"file:///[^\"#]*?([A-Za-z0-9_.\-]+\.player\.html)")
# Card + page shell are shared with the local audit app (webapp) so the two stay identical.
from site_render import (page as _page, report_card, TIER_META as _TIER_META,
                         TIER_CHIP as _TIER_CHIP, TYPE_RE as _TYPE_RE)
from photos import get_photo_path


def _initials(name):
    parts = [p for p in re.split(r"\s+", (name or "").strip()) if p]
    return (parts[0][0] + parts[-1][0]).upper() if len(parts) >= 2 else (parts[0][:2].upper() if parts else "?")


def _row_photo(pid, name, g_dir, fmt="Test"):
    """Copy the player's headshot into <group>/img/<pid>.png and return the relative href
    (or None). Keeps the index page light — no inlined base64, matching the player packs.

    `fmt` picks the kit: the store holds separate test/odi/t20i shots from cricket.com.au, and
    this was pinned to "test", so an ODI page showed players in Test whites."""
    if not pid:
        return None
    p = get_photo_path(pid, fmt=fmt, name=name)
    if not p:
        return None
    img_dir = os.path.join(g_dir, "img")
    os.makedirs(img_dir, exist_ok=True)
    dst = os.path.join(img_dir, f"{pid}.png")
    if not os.path.exists(dst):
        shutil.copy(p, dst)
    return f"img/{pid}.png"


def _natural_name(nm):
    """'Rana, Nahid' -> 'Nahid Rana'."""
    if "," in nm:
        surname, first = (x.strip() for x in nm.split(",", 1))
        return f"{first} {surname}".strip()
    return nm


# ── SAS refresh ─────────────────────────────────────────────────────────────────
def _refresh_playlists(pls, hk_sas):
    # Warm the extension cache for every stem in one parallel pass first. This loop called
    # resolve_clip one stem at a time — a fresh TLS handshake each, ~1.9 s on this network — so
    # injecting 116 reports (1,226 distinct stems) took ~70 minutes. resolve_playlist probes
    # 16-wide; after it every resolve_clip below is a dictionary lookup.
    from cricket_core.video import resolve_playlist
    stems = {it.get("clip_stem") for items in pls.values() if isinstance(items, list)
             for it in items if isinstance(it, dict) and it.get("clip_stem")}
    if len(stems) > 1:
        resolve_playlist([{"clip_stem": s} for s in stems], drop_missing=False)
    for items in pls.values():
        if not isinstance(items, list):
            continue
        for it in items:
            stem = it.get("clip_stem")
            if stem:
                fresh = resolve_clip(stem)
                if fresh:
                    it["url"] = fresh
            for a in (it.get("angles") or []):
                base = (a.get("url") or "").split("?", 1)[0]
                if base:
                    a["url"] = base + hk_sas
    return pls


# ── Report → file resolution (manifest references bowlers by id + hand) ─────────
# Where each format's reports are rendered. The white-ball builders write to their own
# subfolders (odi_report.py -> reports/odi, t20_report.py -> reports/t20), so a scan of
# REPORTS_DIR alone could not see them at all.
_FMT_DIRS = {"test": REPORTS_DIR,
             "odi": os.path.join(REPORTS_DIR, "odi"),
             "t20": os.path.join(REPORTS_DIR, "t20")}

# A-team reports render to a parallel tree. LEVEL, like format, is carried by the DIRECTORY:
# the filename holds only id, hand and group, so a player with both an A-team and a senior
# record (Anshul Kamboj: 366 A-team first-class balls, 108 Test) would otherwise resolve to one
# entry and the second bake would win silently.
_ATEAM_ROOT = os.path.join(REPORTS_DIR, "ateam")
_ATEAM_DIRS = {"test": _ATEAM_ROOT,
               "odi": os.path.join(_ATEAM_ROOT, "odi"),
               "t20": os.path.join(_ATEAM_ROOT, "t20")}
_LEVEL_DIRS = {"international": _FMT_DIRS, "a-team": _ATEAM_DIRS}


def _level_key(v) -> str:
    """Normalise a level label from series.json / squads.json. Anything unknown reads as the
    senior case, which is what every pre-existing series means."""
    v = (v or "international").strip().lower()
    return "a-team" if v in ("a-team", "a_team", "ateam", "a") else "international"


def _fmt_key(v) -> str:
    """Normalise a format label from series.json or a sidecar ('ODI', 'T20I', 'Test') to a key."""
    v = (v or "Test").strip().lower()
    return "t20" if v.startswith("t20") else ("odi" if v == "odi" else "test")


def _opp_key_for(series):
    """Which opposition data files this series' built pages come from.

    The slug's first token was the key everywhere; it stops working the moment two live squads
    face the same opponent in different formats, which is what india-a-4day-2026 and
    india-a-od-2026 do — both reduce to "india" and would share one set of overviews and shot
    matrices. squads.json carries the real key; the old derivation is the fallback so every
    pre-existing series resolves unchanged. See squads.opp_key."""
    try:
        import build_player_site as bps
        from squads import opp_key
        return opp_key(series["slug"], bps.SQUADS)
    except Exception:
        return str(series["slug"]).split("-")[0]


# Report keys claimed by two different filenames in one scan — filled by _sidecar_map, read by the
# publish gate. A player rendered under two spellings (nishant_sindu_* on 07-09, nishant_sindhu_* on
# 11-09) produced two sidecars for one key, and the map kept whichever the glob returned last, which
# is alphabetical: the Australia A packs served the four-day-stale spelling for three of his four
# plans while every gate passed, because each link resolved. The map now keeps the NEWEST render and
# records the collision, and publish_packs refuses a bundle that serves either half of one.
_SIDECAR_COLLISIONS = []


def sidecar_collisions():
    """[(key, kept_name, dropped_name)] from the last _sidecar_map() scan (runs one if none has)."""
    if not _SIDECAR_COLLISIONS:
        _sidecar_map()
    return list(_SIDECAR_COLLISIONS)


def _sidecar_map():
    """{(player_id, hand_tag, kind, bowl_group, fmt, level): (src_dir, report_base_name)} from the
    rendered sidecars — bowling sidecars carry meta.bowler_id, batting sidecars meta.batter_id.
    `bowl_group` is the ''`_vs_<group>`'' suffix ('' for the combined report; 'pace'/'spin' for the
    macro batter reports; 'right_pace'/… for atomic ones).

    The hand tag comes from the Test filename suffix. The ODI and T20 reports have no such suffix
    — they split by hand INSIDE the report — so they key as hand 'all'.

    Format comes from the DIRECTORY, which is the only authority: the builder chose where to
    write. meta.format is not trusted, because t20_report shares build_odi_playlists and every
    T20 sidecar was stamped "ODI" — keying off it silently filed Starc's T20 report as his ODI
    one and overwrote the real entry."""
    out, mtimes = {}, {}
    _SIDECAR_COLLISIONS.clear()
    scopes = [(lvl, fmt, d) for lvl, dirs in _LEVEL_DIRS.items() for fmt, d in dirs.items()]
    for level, fmt, d in scopes:
        for sc in sorted(glob.glob(os.path.join(d, "*.playlists.json"))):
            name = os.path.basename(sc)[: -len(".playlists.json")]
            mtime = os.path.getmtime(sc)
            try:
                meta = json.load(open(sc, encoding="utf-8")).get("meta", {})
                bid = str(meta.get("bowler_id") or meta.get("batter_id"))
            except Exception:
                continue
            if not bid or bid == "None":
                continue
            m = re.search(r"_(all|lhb|rhb)(?:_vs_(\w+))?$", name)
            if m:
                hand, group = m.group(1), (m.group(2) or "")
            elif fmt != "test":
                hand, group = "all", ""
            else:
                continue                       # a Test report with no hand suffix is not one of ours
            kind = "batting" if "_batting_" in name else "bowling"    # a player can have BOTH
            # BATTING reports put the format in the FILENAME, not the folder — every one of them
            # renders into reports/ (or reports/ateam/), tagged `_batting_test_` / `_batting_odi_`.
            # Keyed off the folder they would all read as "test", so one player's ODI and Test
            # batting reports collide on (id, hand, kind, group) and the Test one wins the sort.
            # No two squads had overlapped a player across formats until now; the India A four-day
            # and one-day squads share Gaikwad, Thakur, Kamboj and Badoni, which would have served
            # the one-day packs their four-day reports. The rule is unchanged — take the format the
            # BUILDER chose, never meta.format — it is just that for these it chose a filename.
            rfmt = fmt
            if kind == "batting":
                fm = re.search(r"_batting_(test|odi|t20i|t20)_", name)
                if fm:
                    rfmt = _fmt_key(fm.group(1))
            key = (bid, hand, kind, group, rfmt, level)
            if key in out and out[key][1] != name:
                # Two renders of one report under different names. Keep the newer file, and say
                # so — silence here is how a stale spelling reached the Australia A packs.
                old_name, old_mtime = out[key][1], mtimes[key]
                keep, drop = (name, old_name) if mtime > old_mtime else (old_name, name)
                _SIDECAR_COLLISIONS.append((key, keep, drop))
                print(f"  !! DUPLICATE REPORT {key}: keeping {keep} (newer), ignoring {drop}")
                if keep == old_name:
                    continue
            out[key] = (d, name)
            mtimes[key] = mtime
    return out


def _bake_report(name, dest_dir, hk_sas, src_dir=None):
    """Refresh a report's video (SAS) and write html + player + pdf into dest_dir.
    `src_dir` is where the report was rendered (REPORTS_DIR for Test, reports/odi | reports/t20
    for white-ball). Returns (natural_name, bowler_type, has_pdf, pid) or None if it isn't there."""
    src_dir = src_dir or REPORTS_DIR
    html_path = os.path.join(src_dir, name + ".html")
    sc_path = os.path.join(src_dir, name + ".playlists.json")
    if not (os.path.exists(html_path) and os.path.exists(sc_path)):
        return None
    d = json.load(open(sc_path, encoding="utf-8"))
    pls = _refresh_playlists(d.get("playlists", d), hk_sas)
    meta = d.get("meta", {})

    ptitles = meta.get("titles")            # per-bowler ball-type playlist names (bt_0..)
    page = open(html_path, encoding="utf-8").read()
    btype = (_TYPE_RE.search(page).group(1) if _TYPE_RE.search(page) else "")
    # One sidecar of clips per report, shared by the coach cut, the player-mode cut and the
    # standalone player — so a report page carries its charts and none of its video JSON.
    # A report with nothing playable gets NO sidecar and must not reference one: Rickelton's
    # left-arm orthodox report has no clips at all, and pointing its player page at a file that
    # was never written is a page of dead buttons (caught by check_site on the first real run).
    clips_file = (name + ".clips.json") if playlist_payload(pls, ptitles) else None
    snippet = ("<!--PLAYER_SNIPPET_START-->"
               + inline_player_snippet(pls, titles=ptitles, src=clips_file,
                                       write_to=(os.path.join(dest_dir, clips_file)
                                                 if clips_file else None))
               + "<!--PLAYER_SNIPPET_END-->")
    page = _SNIPPET_RE.sub(lambda m: snippet, page) if _SNIPPET_RE.search(page) \
        else page.replace("</body>", snippet + "</body>")
    page = _FILE_URL_RE.sub(lambda m: m.group(1), page)      # player href → relative (same folder)
    open(os.path.join(dest_dir, name + ".html"), "w", encoding="utf-8").write(page)

    # reduced PLAYER-MODE cut (Vs Our Squad stripped) — same video refresh, linked from player packs
    pm_path = os.path.join(src_dir, name + ".pmode.html")
    if os.path.exists(pm_path):
        pm = open(pm_path, encoding="utf-8").read()
        pm = _SNIPPET_RE.sub(lambda m: snippet, pm) if _SNIPPET_RE.search(pm) \
            else pm.replace("</body>", snippet + "</body>")
        pm = _FILE_URL_RE.sub(lambda m: m.group(1), pm)
        open(os.path.join(dest_dir, name + ".pmode.html"), "w", encoding="utf-8").write(pm)

    build_player_html(pls, os.path.join(dest_dir, name + ".player.html"),
                      title=meta.get("bowler") or meta.get("batter") or name,
                      subtitle="bowling scout" if "_bowling_" in name else "batting scout",
                      titles=ptitles, src=clips_file)
    has_pdf = os.path.exists(os.path.join(src_dir, name + ".pdf"))
    if has_pdf:
        shutil.copy(os.path.join(src_dir, name + ".pdf"), os.path.join(dest_dir, name + ".pdf"))
    pid = str(meta.get("bowler_id") or meta.get("batter_id") or "")
    return (_natural_name(meta.get("bowler") or meta.get("batter") or name.replace("_", " ").title()), btype, has_pdf, pid)


# ── Site build (Series → Group → Reports) ───────────────────────────────────────
def build(out_dir, sas_hours, only=None, stage_archive=True):
    """Bake the coach site. `only` = series.json slugs to rebuild; every other series is LEFT ALONE.

    Clearing the whole output and re-baking every series is right for the scheduled refresh and
    wrong for everything else. Measured 2026-09-13: producing the nine Zimbabwe report pages the
    player packs link cost 90 minutes, because it re-baked five series nobody had touched and
    re-staged a 102 MB archive with 5,286 SAS re-stamps. With `only` we clear just those series'
    directories — clear only what you rebuild.

    `stage_archive=False` skips the archive copy and its SAS re-stamp. The archive still needs a
    re-stamp inside the SAS lifetime (~6.5 days) or its vision dies, so a FULL run keeps doing it;
    this is for the targeted runs in between.
    """
    cfg = json.load(open(SERIES_JSON, encoding="utf-8"))
    smap = _sidecar_map()
    only = set(only or ())
    if os.path.isdir(out_dir):
        for f in os.listdir(out_dir):
            if f == ".git":
                continue
            # A targeted run touches only the series it names. Every other series, the archive and
            # the index stay exactly as they were — which is the whole point of the flag.
            if only and f not in only:
                continue
            p = os.path.join(out_dir, f)
            _rmtree(p) if os.path.isdir(p) else os.remove(p)
    os.makedirs(out_dir, exist_ok=True)
    if only:
        print(f"targeted bake: {', '.join(sorted(only))} "
              f"(every other series left as it was)")

    print(f"Priming a {sas_hours}h (~{sas_hours/24:.1f}-day) read SAS…")
    _mode = prime_vision(ttl_hours=sas_hours)
    if not _mode:
        raise SystemExit("no credential can probe a Fairplay clip — a bake that cannot resolve "
                         "vision would write every play button dead. Nothing was changed.")
    if _mode == "identity":
        print("  vision: identity mode — clips resolve UNSIGNED. Fine for the app (rewritten to "
              "/vision/); a GitHub Pages copy must be restamped with a minted SAS first.")
    try:
        hk_sas = get_hawkeye_sas(ttl_hours=sas_hours)
    except Exception:
        hk_sas = ""

    series_cards = []
    for s in cfg.get("series", []):
        if only and s.get("slug") not in only:
            # Not rebuilt. Keep its existing landing-page card, counted off what is already on
            # disk — otherwise a targeted run silently drops every other series from the index,
            # which reads as data loss even though the pages are untouched.
            _kept = _existing_card(out_dir, s)
            if _kept:
                series_cards.append(_kept)
            continue
        s_dir = os.path.join(out_dir, s["slug"])
        os.makedirs(s_dir, exist_ok=True)
        # series-level Match-ups matrix (render_matchups.py) — the ONE full simulated grid.
        # Both builders name their page by the series' DATA key (squads.opp_key: "england_odi"),
        # not the slug's first word ("england"), which the England ODI and T20I series share. Looking
        # for the first word found nothing, and neither England coach view had a Match-ups or an
        # Unorthodox shots tab from 28-10 to 09-11-2026. The first word stays as the fallback for
        # series built before opp_key existed.
        from squads import opp_key
        key, word = opp_key(s["slug"]), s["slug"].split("-")[0]
        mx_src = next((os.path.join(REPORTS_DIR, f"matchups_{k}.html") for k in (key, word)
                       if os.path.exists(os.path.join(REPORTS_DIR, f"matchups_{k}.html"))), "")
        has_mx = bool(mx_src)
        if has_mx:
            shutil.copy(mx_src, os.path.join(s_dir, "matchups.html"))
        # series-level unorthodox-shot matrix (build_shot_matrix.py)
        # build_shot_matrix puts the format in the filename ("_odi", "_t20i") so one format
        # cannot overwrite another's; builds from before it have none. Take this series' own
        # format first, then the older names, so neither generation loses its link.
        sfx = "" if (s.get("format") or "Test") == "Test" else f"_{s['format'].lower()}"
        sm_names = [f"shot_matrix_{key}{sfx}.html"] + [f"shot_matrix_{word}{x}.html" for x in ("_odi", "_t20i", "")]
        sm_src = next((os.path.join(REPORTS_DIR, n) for n in sm_names
                       if os.path.exists(os.path.join(REPORTS_DIR, n))), None)
        has_sm = bool(sm_src)
        if has_sm:
            shutil.copy(sm_src, os.path.join(s_dir, "shot-matrix.html"))
        # series-level meeting overviews, one per bowler type (build_overview.py) — plan + field
        # placements, a row per batter. Whatever groups have been built get linked.
        opp0 = _opp_key_for(s)
        # seam-and-bounce conditions read (build_conditions.py)
        cd_src = os.path.join(REPORTS_DIR, f"conditions_{opp0}.html")
        has_cd = os.path.exists(cd_src)
        if has_cd:
            shutil.copy(cd_src, os.path.join(s_dir, "conditions.html"))
        overviews = []
        for ov in sorted(glob.glob(os.path.join(REPORTS_DIR, f"overview_*_{opp0}.html"))):
            grp = os.path.basename(ov)[len("overview_"):-len(f"_{opp0}.html")]
            shutil.copy(ov, os.path.join(s_dir, f"overview-{grp.replace('_', '-')}.html"))
            overviews.append(grp)
        group_cards, s_total = [], 0
        for g in s.get("groups", []):
            g_dir = os.path.join(s_dir, g["slug"])
            os.makedirs(g_dir, exist_ok=True)
            report_cards = []
            # Format is per-group and defaults to Test, so every existing series.json entry
            # resolves exactly as before. An ODI/T20 group sets "format": "ODI" | "T20I".
            gfmt = _fmt_key(g.get("format") or s.get("format"))
            # Level is per-group too, and defaults to the senior case — so every series.json
            # entry written before A-team packs existed resolves exactly as it did.
            glvl = _level_key(g.get("level") or s.get("level"))
            for r in g.get("reports", []):
                kind = g.get("kind", "bowling")
                hand = r.get("hand", "all") if gfmt == "test" else "all"
                hit = smap.get((str(r["id"]), hand, kind, g.get("bowl_group", ""), gfmt, glvl))
                if not hit:
                    print(f"  ! {s['slug']}/{g['slug']}: report id {r['id']} "
                          f"({hand}, {gfmt}, {glvl}) not rendered — skipped"); continue
                src_dir, name = hit
                res = _bake_report(name, g_dir, hk_sas, src_dir=src_dir)
                if res:
                    title, btype, has_pdf, pid = res
                    report_cards.append((name, title, btype, has_pdf, r.get("tier", "squad"), pid))
                    s_total += 1
                    print(f"  [ok] {s['slug']}/{g['slug']}/{title} ({btype})")
            _write_group_index(g_dir, cfg, s, g, report_cards)
            group_cards.append((g["slug"], g["name"], len(report_cards)))
        # 'How bowlers have attacked our squad' — coach-side section (attack_cards + squads.json)
        has_attacks = False
        try:
            import build_player_site as bps
            squads_all = json.load(open(bps.SQUADS, encoding="utf-8"))
            sq = squads_all.get(s["slug"])
            sq_fmt = _fmt_key(sq.get("format")) if sq else None
            sq_lvl = _level_key(sq.get("level")) if sq else None
            if sq is None:
                pass
            elif sq_fmt != "test" or sq_lvl != "international":
                # attack_cards.py derives these from SENIOR TEST deliveries. Rendering them under a
                # white-ball series would put Test plans on an ODI page, for whichever fraction
                # of the roster happens to have a card — the same pooling defect the reel-scoping
                # rule exists to prevent. Level is the same argument on the other axis: an
                # Australia A squad is mostly uncapped, so the section would cover the handful with
                # Test caps and silently speak for the rest. Skip loudly until attack_cards is
                # format- and level-aware.
                why = (f"squad is {sq.get('format')}" if sq_fmt != "test"
                       else f"squad is {sq.get('level')} level")
                print(f"  - {s['slug']}/attacked-our-squad skipped: {why} "
                      f"and the attack cards are built from senior Test data")
            else:
                nap = bps.render_attack_section(os.path.join(s_dir, "attacked-our-squad"), slug=s["slug"])
                has_attacks = nap > 0
                print(f"  [ok] {s['slug']}/attacked-our-squad ({nap} players)")
        except Exception as e:
            print(f"  ! attack section {s['slug']}: {type(e).__name__}: {e}")
        _write_series_index(s_dir, cfg, s, group_cards, has_matchups=has_mx, has_attacks=has_attacks,
                             has_shots=has_sm, overviews=overviews, has_conditions=has_cd)
        series_cards.append((s["slug"], s["name"], s.get("subtitle", ""), s_total))
    if stage_archive:
        archived = _stage_archive(out_dir, cfg, hk_sas, sas_hours)
    else:
        # Not re-staged — but the index must still carry the Archive card when the staged copy is
        # already there, or the archive vanishes from the portal's navigation.
        import archive_series as arch
        archived = arch.manifests() if os.path.isdir(os.path.join(out_dir, "archive")) else []
        print("  - archive: not re-staged. Its clip SAS expires ~6.5 days after the last full run, "
              "so a full run has to happen inside that window.")
    _write_top_index(out_dir, cfg, series_cards, archived)
    open(os.path.join(out_dir, ".nojekyll"), "w").close()
    print(f"\nBuilt {sum(c[3] for c in series_cards)} report(s) across "
          f"{len(series_cards)} series -> {out_dir}"
          + (f" (+{len(archived)} archived series staged)" if archived else ""))


# ── Archived series ──────────────────────────────────────────────────────────────
def _stage_archive(out_dir, cfg, hk_sas, sas_hours=DEFAULT_SAS_HOURS):
    """Copy the frozen series in `archive/` into the portal and re-stamp their clip SAS.

    Archived pages are never re-baked — they are the series exactly as it was published, which is
    the point of freezing it. The one thing that must change is the SAS on the blob URLs: it lasts
    ~6.5 days, so a coach opening a season-old archive would otherwise find every play button dead.
    See archive_series.py for the freeze/restore side."""
    import archive_series as arch
    ms = arch.manifests()
    if not ms:
        return []
    dest_root = os.path.join(out_dir, "archive")
    os.makedirs(dest_root, exist_ok=True)
    for m in ms:
        shutil.copytree(os.path.join(arch.ARCHIVE, m["slug"]), os.path.join(dest_root, m["slug"]),
                        ignore=shutil.ignore_patterns(".git", arch.MANIFEST))
    # Ask for the same lifetime the live pages got. A bare get_fairplay_sas() would return the
    # cached token in practice and a 6-hour one if the cache ever missed, quietly giving the
    # archive a shorter life than the site it sits in.
    sas = {"fairplay": get_fairplay_sas(ttl_hours=sas_hours)}
    if hk_sas:
        sas["hawkeyeupload"] = hk_sas
    n_f, n_u = arch.restamp_sas(dest_root, sas)
    print(f"  [ok] archive: {len(ms)} series staged, SAS re-stamped on {n_u} clip url(s) "
          f"in {n_f} page(s)")
    _write_archive_index(dest_root, cfg, ms)
    return ms


def _write_archive_index(dest_root, cfg, ms):
    def _dmy(d):
        return f"{d[8:10]}-{d[5:7]}-{d[:4]}" if len(d) == 10 else d
    items = "\n".join(
        f'<li><a href="{m["slug"]}/index.html"><b>{html.escape(m.get("name", m["slug"]))}</b>'
        f'<span class="sub">{html.escape(m.get("subtitle", ""))}</span></a>'
        f'<span class="n">archived {_dmy(m.get("archived", ""))}</span></li>' for m in ms)
    body = ('<h1>Archive</h1><p class="lead">Series that are over. The pages and numbers are frozen '
            'as they were published — only the vision links are kept current.</p>'
            f'<ul class="cards">{items}</ul>')
    open(os.path.join(dest_root, "index.html"), "w", encoding="utf-8").write(
        _page("Archive", body, up=("../index.html", cfg.get("title", "Series"))))


# ── Navigation pages (page shell + report card come from site_render) ────────────


def _existing_card(out_dir, s):
    """The landing-page card for a series this run did NOT rebuild, counted off what is on disk.

    Counts distinct report STEMS, because one baked report leaves several files: x.html, x.pdf
    and x.player.html, sometimes x.pmode.html. Counting .html files reported New Zealand as 32
    reports when it has 16, since .html and .player.html both matched. Counting .pdf alone would
    undercount any report whose PDF failed to render, so key on the stem.

    Returns None when the series has never been baked, so a brand-new slug added to series.json
    is simply absent from a targeted run's index rather than showing as an empty card."""
    s_dir = os.path.join(out_dir, s["slug"])
    if not os.path.isdir(s_dir):
        return None
    tot = 0
    for g in s.get("groups", []):
        g_dir = os.path.join(s_dir, g.get("slug", ""))
        if not os.path.isdir(g_dir):
            continue
        stems = set()
        for f in os.listdir(g_dir):
            # longest suffixes first: ".player.html" must not be stripped as ".html"
            for suf in (".pmode.html", ".player.html", ".pdf", ".html"):
                if f.endswith(suf):
                    stem = f[: -len(suf)]
                    if stem and stem != "index":
                        stems.add(stem)
                    break
        tot += len(stems)
    return (s["slug"], s["name"], s.get("subtitle", ""), tot)


def _write_top_index(out_dir, cfg, series_cards, archived=()):
    items = "\n".join(
        f'<li><a href="{sl}/index.html"><b>{html.escape(nm)}</b>'
        f'<span class="sub">{html.escape(sub)}</span></a>'
        f'<span class="n">{tot} report{"s" if tot != 1 else ""}</span></li>'
        for sl, nm, sub, tot in series_cards)
    # One card, not a second list of series — an archive that reads as a peer of the current work
    # is how a coach ends up preparing off a finished series.
    arch = (f'<li><a href="archive/index.html"><b>Archive</b>'
            f'<span class="sub">{", ".join(html.escape(m.get("name", m["slug"])) for m in archived)}'
            f'</span></a><span class="n">{len(archived)} series</span></li>' if archived else "")
    body = (f'<h1>{html.escape(cfg.get("title","Scouting"))}</h1>'
            f'<p class="lead">Select a series.</p><ul class="cards">{items}{arch}</ul>')
    open(os.path.join(out_dir, "index.html"), "w", encoding="utf-8").write(_page(cfg.get("title", "Scouting"), body))


_OV_LABEL = {"pace": "Pace", "spin": "Spin", "left_pace": "Left-arm pace",
             "right_pace": "Right-arm pace", "off_spin": "Off spin", "leg_spin": "Leg spin",
             "left_orthodox": "Left-arm orthodox", "left_unorthodox": "Left-arm wrist spin"}


def _write_series_index(s_dir, cfg, s, group_cards, has_matchups=False, has_attacks=False,
                        has_shots=False, overviews=None, has_conditions=False):
    mx = ('<li><a href="matchups.html"><b>Match-ups</b>'
          '<span class="sub">the full simulated grid — every pairing, both directions</span></a>'
          '<span class="n">matrix</span></li>' if has_matchups else "")
    at = ('<li><a href="attacked-our-squad/index.html"><b>How bowlers have attacked our squad</b>'
          '<span class="sub">our squad · how the last few attacks came at each of them (last 3 series)</span></a>'
          '<span class="n">squad</span></li>' if has_attacks else "")
    sm = ('<li><a href="shot-matrix.html"><b>Unorthodox shot options</b>'
          '<span class="sub">sweeps, ramps, reverses — how often each batter plays them, vs pace and spin</span></a>'
          '<span class="n">matrix</span></li>' if has_shots else "")
    ov = "".join(
        f'<li><a href="overview-{g.replace("_", "-")}.html">'
        f'<b>{html.escape(_OV_LABEL.get(g, g.replace("_", " ").capitalize()))} meeting overview</b>'
        f'<span class="sub">every batter — the plan against {html.escape(_OV_LABEL.get(g, g).lower())} '
        f'and the field placements it implies</span></a>'
        f'<span class="n">table</span></li>' for g in (overviews or []))
    cd = ('<li><a href="conditions.html"><b>Seam-and-bounce conditions</b>'
          '<span class="sub">how their batters have gone in NZ, SA and England — the closest '
          'benchmark to Australia</span></a><span class="n">table</span></li>' if has_conditions else "")
    if group_cards or mx or at or sm or ov or cd:
        items = mx + at + sm + cd + ov + "\n".join(
            f'<li><a href="{gl}/index.html"><b>{html.escape(gn)}</b></a>'
            f'<span class="n">{c} report{"s" if c != 1 else ""}</span></li>'
            for gl, gn, c in group_cards)
        inner = f'<ul class="cards">{items}</ul>'
    else:
        inner = '<p class="empty">Reports for this series are coming soon.</p>'
    body = (f'<h1>{html.escape(s["name"])}</h1>'
            f'<p class="lead">{html.escape(s.get("subtitle",""))}</p>{inner}')
    open(os.path.join(s_dir, "index.html"), "w", encoding="utf-8").write(
        _page(s["name"], body, up=("../index.html", cfg.get("title", "Series"))))


def _report_li(card, g_dir, fmt="Test"):
    n, t, bt, pdf, tier, pid = card
    return report_card(t, bt, f"{n}.html", pdf_href=(f"{n}.pdf" if pdf else None),
                       vision_href=f"{n}.player.html", badge=_TIER_CHIP.get(tier), badge_class=tier,
                       photo=_row_photo(pid, t, g_dir, fmt), initials=_initials(t))


def _write_group_index(g_dir, cfg, s, g, report_cards):
    # Kit for the headshots on this index — an ODI group shows the ODI shot, not Test whites.
    photo_fmt = g.get("format") or s.get("format") or "Test"
    tiered = False
    if report_cards:
        by_tier = {}
        for card in report_cards:
            by_tier.setdefault(card[4], []).append(card)
        if len(by_tier) <= 1:                       # single tier (e.g. reference) → flat list
            inner = f'<ul class="reports">{chr(10).join(_report_li(c, g_dir, photo_fmt) for c in report_cards)}</ul>'
        else:                                        # opposition → XI / Squad / Fringe sections
            tiered = True
            sections = []
            for tier, heading, _chip in _TIER_META:
                cards = by_tier.get(tier)
                if not cards:
                    continue
                items = "\n".join(_report_li(c, g_dir, photo_fmt) for c in cards)
                sections.append(f'<h2 class="tierhead {tier}">{heading}'
                                f'<span>{len(cards)}</span></h2><ul class="reports">{items}</ul>')
            inner = "".join(sections)
    else:
        inner = '<p class="empty">No reports yet.</p>'
    lead = html.escape(s["name"]) + (" · sorted by how likely each bowler is to play" if tiered else "")
    body = (f'<h1>{html.escape(g["name"])}</h1>'
            f'<p class="lead">{lead}</p>{inner}'
            '<p class="note">Open a report and tap ▶ to watch clips. If a clip doesn\'t load the '
            'link may be due a refresh — the PDF always works offline.</p>')
    open(os.path.join(g_dir, "index.html"), "w", encoding="utf-8").write(
        _page(g["name"], body, up=("../index.html", s["name"])))


def deploy_github(out_dir, repo_url, branch="main", check=True):
    # Gate: broken links have reached the live site twice, and neither was a build failure — the
    # build succeeded and produced a bundle with dead links in it. Validate what we're about to
    # serve, and refuse to push if it's broken.
    #
    # `check=False` has exactly two legitimate callers: a deliberate override, and a caller that
    # has ALREADY checked the same bytes. deploy_scouting.py is the second — it must check before
    # staticgate encrypts each page, because an encrypted page has no links left in it and this
    # gate would pass it unconditionally. Don't "restore" the check there.
    if check:
        from check_site import check as _check_site
        print(f"validating {out_dir} before publish…")
        errors, warnings = _check_site(out_dir)
        for w in warnings[:10]:
            print(f"  WARN  {w}")
        for e in errors:
            print(f"  FAIL  {e}")
        if errors:
            raise SystemExit(f"REFUSING TO PUBLISH: {len(errors)} broken link(s)/asset(s) in {out_dir}. "
                             f"Fix them, or re-run with check=False if this is deliberate.")
        print("  validation clean")
    _rmtree(os.path.join(out_dir, ".git"))

    def run(*a):
        # Git's own message goes to the log before the raise. The 06-12-2026 scheduled refresh
        # failed at the push with only "returned non-zero exit status 1" in refresh.log, because
        # the output was captured and dropped.
        r = subprocess.run(a, cwd=out_dir, capture_output=True, text=True)
        if r.returncode:
            print(f"  `{' '.join(a[:3])}` failed (exit {r.returncode}):")
            for line in ((r.stderr or "") + (r.stdout or "")).strip().splitlines()[-20:]:
                print(f"    {line}")
            r.check_returncode()
    run("git", "init", "-q", "-b", branch)
    run("git", "add", "-A")
    run("git", "-c", "user.name=scouting-bot", "-c", "user.email=bot@local",
        "commit", "-q", "-m", f"publish {datetime.datetime.now():%Y-%m-%d %H:%M}")
    run("git", "push", "-f", repo_url, branch)
    # The force-push replaces history each deploy; GitHub Pages often does NOT rebuild off such a
    # disconnected push (it keeps serving the old commit). A follow-up empty commit is a normal
    # fast-forward that reliably triggers the Pages build. Without this, scheduled refreshes go stale.
    run("git", "-c", "user.name=scouting-bot", "-c", "user.email=bot@local",
        "commit", "-q", "--allow-empty", "-m", "trigger pages rebuild")
    run("git", "push", repo_url, branch)
    print(f"Deployed to {repo_url} ({branch}). "
          f"If Pages isn't on: repo Settings > Pages > Deploy from branch > {branch} / root.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default="site")
    ap.add_argument("--sas-hours", type=int, default=DEFAULT_SAS_HOURS)
    ap.add_argument("--deploy-repo", help="GitHub repo URL to publish site/ to")
    ap.add_argument("--branch", default="main")
    ap.add_argument("--only", nargs="+", default=None, metavar="SLUG",
                    help="rebuild ONLY these series.json slugs, leaving every other series, the "
                         "archive and their index cards alone. Baking one series' reports should "
                         "not cost a full re-bake of the other five (90 minutes, 2026-09-13)")
    ap.add_argument("--no-archive", action="store_true",
                    help="skip staging the frozen archive and re-stamping its clip SAS (a 102 MB "
                         "copy and ~5,286 url rewrites). Implied by --only; pass it on a full run "
                         "only when the archive SAS is still inside its ~6.5-day life")
    args = ap.parse_args()
    out = os.path.join(HERE, args.out)
    build(out, min(args.sas_hours, 167), only=args.only,
          stage_archive=not (args.no_archive or args.only))
    if args.deploy_repo:
        deploy_github(out, args.deploy_repo, args.branch)
    else:
        print("Upload that folder to your static host, or pass --deploy-repo to push to GitHub Pages.")


if __name__ == "__main__":
    main()
