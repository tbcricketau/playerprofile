"""rescope_web.py — repair the web reports of a series already built, without rebuilding them.

Until 30-11-2026 every scope tab of a web report played one clip list: the batter's all-bowling
reels under the Off spin tab, a bowler's all-hands reels under Left-handers, the all-overs reels
under Death. `report_web.py` now builds each tab its own reels from that tab's rows. That is the
fix for a series being built. A series that is live, finished or archived should not have its
figures re-derived on today's record to mend its vision, so this does the narrow thing:

- reads each `web/<kind>_<pid>.html` and the clip list it plays,
- resolves every clip to its delivery (vision_gate.resolve: the url, never the builder's word),
- gives each scope tab the clips of its own that the page already held (a batter's tab the balls
  from that bowler type, a hand tab the balls to that hand, a phase tab the balls of that phase),
- drops a button left with none,
- and writes the page its own clips file, `web/<kind>_<pid>.clips.json`, in the shape the new
  builder writes, so `build_coach_site.py` can cut the plan cards' vision pages from it.

Nothing else on a page changes: no figure, no picture, no note. A tab's reels are thinner than a
rebuild would give (a subset of at most eight clips a reel), and a normal rebuild replaces them.

    venv/bin/python rescope_web.py england-odi-home-2026            # then build_coach_site, then the gate
    venv/bin/python rescope_web.py england-odi-home-2026 --dry-run

Run it once: a page already on its own clips file is left alone.
"""
import argparse
import json
import os
import re
import sys

import vision_gate as V

HERE = os.path.dirname(os.path.abspath(__file__))
_ANCHOR = r"<a class='vlink rl' data-pl='{k}' data-n='\d+' href='#'>([^<]*)</a>"


def _keep(kind, scope):
    """The test a clip must pass to stay under this tab, or None for a tab that takes everything."""
    s = scope.lower()
    if s == "all":
        return None
    if kind == "batting" and s in V.GROUPS:
        return lambda f: f.get("group") == s
    if kind == "bowling" and s in ("rhb", "lhb"):
        return lambda f: f.get("hand") == s
    if kind == "bowling" and s in ("powerplay", "middle", "death"):
        return lambda f: V._phase(f) == s
    raise SystemExit(f"rescope_web: a scope tab with no rule: {kind} {scope}")


def rescope(slug, root=None, dry=False):
    web = os.path.join(root or os.path.join(HERE, "coach_build"), "coach", slug, "web")
    pages = sorted(f for f in os.listdir(web) if re.match(r"^(batting|bowling)_\d+\.html$", f))
    jobs, urls = [], []
    for fn in pages:
        p = os.path.join(web, fn)
        text = open(p, encoding="utf-8").read()
        pls, src = V._page_playlists(p, text)
        own = fn[:-len(".html")] + ".clips.json"
        if not pls or os.path.basename(src) == own:
            continue                                # no footage, or already on its own file
        jobs.append((fn, p, text, pls, own))
        urls += [it["url"] for v in pls.values() for it in v["items"]]
    facts = V.resolve(urls, quiet=True) if urls else {}
    tot = {"pages": 0, "buttons": 0, "kept": 0, "dropped": 0, "clips_before": 0, "clips_after": 0}
    for fn, p, text, pls, own in jobs:
        kind = fn.split("_", 1)[0]
        marks = [(m.start(), m.group(1)) for m in re.finditer(r"<div class='scope' data-scope='([^']+)'", text)]
        end = text.find("</main>")
        end = end if end > 0 else len(text)
        flat = dict(pls)
        out = [text[:marks[0][0]]] if marks else [text]
        for i, (pos, scope) in enumerate(marks):
            seg = text[pos:(marks[i + 1][0] if i + 1 < len(marks) else end)]
            ok = _keep(kind, scope)
            if ok is not None:
                sx = f"__{scope.lower()}"
                for k in sorted(set(re.findall(r"data-pl='([^']+)'", seg))):
                    items = (pls.get(k) or {}).get("items") or []
                    mine = [it for it in items if (facts.get(V._norm(it["url"])) or {}).get("src") not in (None, "handcut")
                            and ok(facts[V._norm(it["url"])])]
                    tot["buttons"] += 1
                    tot["clips_before"] += len(items)
                    tot["clips_after"] += len(mine)
                    pat = _ANCHOR.format(k=re.escape(k))
                    if mine:
                        flat[k + sx] = {"title": pls[k]["title"], "items": mine}
                        seg = re.sub(pat, lambda m, k=k, n=len(mine): f"<a class='vlink rl' data-pl='{k}{sx}' data-n='{n}' href='#'>{m.group(1)}</a>", seg)
                        tot["kept"] += 1
                    else:
                        seg = re.sub(pat, "", seg)
                        tot["dropped"] += 1
                    if re.search(r"data-pl='" + re.escape(k) + r"'", seg):
                        raise SystemExit(f"rescope_web: {fn} tab {scope}: a {k} button in a form this tool does not rewrite")
                seg = seg.replace("<div class='reels'></div>", "<p class='thin'>No available footage.</p>")
                seg = seg.replace("<div class='reels inline'></div>", "")
            out.append(seg)
        if marks:
            out.append(text[end:])
        new = "".join(out)
        new, n = re.subn(r'const VM_SRC = "[^"]+"', f'const VM_SRC = "{own}"', new)
        if n != 1:
            raise SystemExit(f"rescope_web: {fn}: expected one clips-file line, found {n}")
        tot["pages"] += 1
        if not dry:
            with open(os.path.join(web, own), "w", encoding="utf-8") as fh:
                json.dump(flat, fh, ensure_ascii=False, separators=(",", ":"))
            with open(p, "w", encoding="utf-8") as fh:
                fh.write(new)
    print(f"  {slug}: {tot['pages']} page(s) re-scoped of {len(pages)} · {tot['buttons']} tab buttons, "
          f"{tot['kept']} kept on their own clips, {tot['dropped']} dropped with none · "
          f"clips under tabs {tot['clips_before']:,} -> {tot['clips_after']:,}" + (" (dry run)" if dry else ""))
    return tot


def replan(slug, root=None, dry=False):
    """The same narrow repair for the Pace and Spin plan packs of a series whose data files are no
    longer here to rebuild from (South Africa ODI, frozen out of series.json): each technique on
    each card gets its own vision page, cut from the batter's re-scoped web clips, and the one
    all-bowling link per batter goes. Nothing else in the card data is touched."""
    from build_coach_site import _batter_vision, _file_version, PACK_JS
    base = os.path.join(root or os.path.join(HERE, "coach_build"), "coach", slug)
    n = v = 0
    for fn in ("pace.html", "spin.html"):
        p = os.path.join(base, "plans", fn)
        if not os.path.exists(p):
            continue
        text = open(p, encoding="utf-8").read()
        m = re.search(r"(window\.PK=)(\{.*?\})(;</script>)", text, re.S)
        if not m:
            raise SystemExit(f"rescope_web: {slug}/plans/{fn} has no card data")
        pk = json.loads(m.group(2))
        labels = {g["key"]: g.get("long") or g.get("label") or g["key"] for g in pk.get("groups", [])}
        for b in pk.get("batters", []):
            b.pop("vision", None)
            for g, row in (b.get("groups") or {}).items():
                n += 1
                row["vision"] = "" if dry else _batter_vision(base, str(b["id"]), b.get("name") or "", g, labels.get(g, g))
                v += bool(row["vision"])
        new = (text[:m.start()] + m.group(1) + json.dumps(pk, separators=(",", ":"), ensure_ascii=False).replace("</", "<\\/")
               + m.group(3) + text[m.end():])
        new = re.sub(r'src="/coach/pack\.js\?v=[^"]*"', f'src="/coach/pack.js?v={_file_version(PACK_JS)}"', new)
        if not dry:
            with open(p, "w", encoding="utf-8") as fh:
                fh.write(new)
    print(f"  {slug}: plan packs re-linked, {v} of {n} technique cards with a vision page of their own" + (" (dry run)" if dry else ""))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("slug", nargs="+")
    ap.add_argument("--root", help="the folder holding coach/ (default coach_build)")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--plans", action="store_true",
                    help="also re-link the Pace and Spin plan packs in place (a series that cannot be rebuilt)")
    a = ap.parse_args()
    for s in a.slug:
        rescope(s, a.root, a.dry_run)
        if a.plans:
            replan(s, a.root, a.dry_run)
    return 0


if __name__ == "__main__":
    sys.exit(main())
