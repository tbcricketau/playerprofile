"""Make a 720p viewing copy of every Fairplay clip a build links that has none yet.

The last step of every build script (Tom, atq 08-12-2026: "Top up as the last step of every
build"). A pack plays a clip from its copy when one exists and through the app's relay when not,
so a build that adds clips and skips this leaves those clips slow, with nothing reporting it.

    venv/bin/python viewcopies_topup.py --region au ~/projects/playerprofile/player_site_nz ~/hub_nz

It reads every .json, .html and .js under the folders named, lists the Fairplay clips with no entry
in the store's manifest, and converts them on this machine with cricket-core's worker, one clip at
a time. That suits a top-up (a clip takes about 20 seconds on the build machine). Above --max it
converts nothing, writes the list to ~/viewcopies_<region>/topup.txt and exits 2: a first run for a
series is thousands of clips and wants the temporary machine, `provision_viewcopies.py job` + `vm`
(cricket-core docs/HOSTING.md, Viewing copies).

Needs the build machine: its identity reads Fairplay and can sign for the store. Exit 0 = every
clip has a copy, 1 = a clip failed, 2 = too many for this machine.
"""
import argparse
import os
import subprocess
import sys
import urllib.parse
from pathlib import Path

CORE = Path(__file__).resolve().parent.parent / "cricket-core"
CLIENT_ID = "59306d54-544e-40bd-8d23-fce4e046a25d"      # the build identity, which reads Fairplay


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("roots", nargs="+", help="built folders to read clip links from")
    ap.add_argument("--region", required=True, help="the store, where the viewers are: au, za, …")
    ap.add_argument("--max", type=int, default=150, help="most clips to convert on this machine")
    ap.add_argument("--list-only", action="store_true", help="count and write the list, convert nothing")
    a = ap.parse_args()

    os.environ["PACKVISION_REGION"] = a.region
    work = Path.home() / f"viewcopies_{a.region}"
    work.mkdir(exist_ok=True)
    py = sys.executable
    prov = [py, "-W", "ignore", str(CORE / "scripts" / "provision_viewcopies.py")]
    # Fresh tokens each run: the write token lasts 48 hours.
    subprocess.run(prov + ["tokens", str(work)], check=True, stdout=subprocess.DEVNULL)
    os.environ["PACKVISION_SAS"] = (work / "read.sas").read_text(encoding="utf-8").strip()
    from cricket_core import viewcopies as VC

    have = VC.manifest()
    seen = set()
    for root in a.roots:
        for dp, _dn, fn in os.walk(os.path.expanduser(root)):
            for f in fn:
                if not f.endswith((".json", ".html", ".js")):
                    continue
                try:
                    text = Path(dp, f).read_text(encoding="utf-8", errors="replace")
                except OSError:
                    continue
                for m in VC._FAIRPLAY_RE.finditer(text):
                    seen.add(urllib.parse.unquote(m.group(1)))
                for m in VC._APP_RE.finditer(text):
                    seen.add(urllib.parse.unquote(m.group(1)))
    miss = sorted(k for k in seen if k not in have)
    todo = work / "topup.txt"
    todo.write_text("\n".join(miss) + ("\n" if miss else ""), encoding="utf-8")
    print(f"viewing copies ({VC.ACCOUNT}): {len(seen)} clips linked, {len(seen) - len(miss)} with a copy, "
          f"{len(miss)} without")
    if not miss or a.list_only:
        return 0
    if len(miss) > a.max:
        print(f"!! {len(miss)} is more than --max {a.max}: nothing converted. The list is {todo}. "
              f"Use the temporary machine: provision_viewcopies.py job {todo}, then vm")
        return 2
    tmp = Path.home() / "tmp" / "vcw"
    tmp.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, TMPDIR=str(tmp.parent))
    subprocess.run(["nice", py, str(CORE / "scripts" / "viewcopies_worker.py"),
                    "--store", f"{VC.ACCOUNT_URL}/{VC.CONTAINER}/", "--jobs", str(todo),
                    "--sas-file", str(work / "write.sas"), "--client-id", CLIENT_ID,
                    "--workers", "1", "--threads", "2"], cwd=tmp, env=env, check=False)
    have = VC.manifest()
    left = [k for k in miss if k not in have]
    print(f"viewing copies: {len(miss) - len(left)} made, {len(left)} still without a copy")
    for k in left[:10]:
        print(f"   no copy: {k}")
    return 1 if left else 0


if __name__ == "__main__":
    raise SystemExit(main())
