"""Commands:  make  (one video, no posting) | run  (the daily job) | check  (test the logins)"""
import argparse
import datetime
import os
import subprocess
import sys
import zlib
from zoneinfo import ZoneInfo

from . import bank, hosting, instagram, video, youtube


def env(name):
    return os.environ.get(name, "").strip()


def yt_ready(page):
    keys = [env("YT_CLIENT_ID"), env("YT_CLIENT_SECRET"), env(f"YT_REFRESH_TOKEN_{page.upper()}")]
    return keys if all(keys) else None


def make(verse, page, pick, day):
    out = bank.ROOT / "out" / f"{day}-{page}.mp4"
    video.render(verse, page, pick["image"], pick["music"], out, seed=zlib.crc32(f"{day}{page}".encode()) % 1000)
    title, text = video.captions(verse, page, pick["image"], pick["music"])
    out.with_suffix(".txt").write_text(f"{title}\n\n{text}\n", "utf-8")
    return out, title, text


def cmd_run(args):
    day = args.date or datetime.datetime.now(ZoneInfo(bank.config()["timezone"])).date().isoformat()
    pages = list(bank.config()["pages"])
    state = bank.load_state()
    today = bank.plan(state, day, pages)
    verse = next(v for v in bank.verses() if v["ref"] == today["verse"])
    print(f"{day}: verse {verse['ref']} ({verse['theme']})")
    failed, videos = [], {}

    def todo(page, platform):
        ready = yt_ready(page) if platform == "youtube" else env(f"IG_TOKEN_{page.upper()}")
        if not ready and not args.dry_run:
            print(f"  {page} {platform}: not connected yet, skipped")
        return ready and platform not in today["pages"][page]["posted"]

    work = [(p, s) for p in pages for s in ("youtube", "instagram") if todo(p, s)]
    for page in pages:
        if args.dry_run or any(p == page for p, _ in work):
            try:
                videos[page] = make(verse, page, today["pages"][page], day)
                print(f"  {page}: made {videos[page][0].name}")
            except Exception as e:
                failed.append(f"{page} video: {e}")
    if args.dry_run:
        print("Dry run: nothing was posted.")
    else:
        links = {}
        ig = [videos[p][0] for p, s in work if s == "instagram" and p in videos]
        if ig:
            try:
                links = hosting.publish_files(ig)
            except Exception as e:
                failed.append(f"video hosting for Instagram: {e}")
        for page, platform in work:
            if page not in videos:
                continue
            path, title, text = videos[page]
            try:
                if platform == "youtube":
                    done = youtube.upload(youtube.access_token(*yt_ready(page)), path, title, text, page,
                                          env("YT_PRIVACY") or "public")
                elif str(path) in links:
                    done = instagram.publish(env(f"IG_TOKEN_{page.upper()}"), bank.config()["pages"][page]["instagram"], links[str(path)], text)
                else:
                    continue
                today["pages"][page]["posted"][platform] = done
                bank.save_state(state)  # saved after each post, so a re-run never repeats it
                print(f"  {page} {platform}: posted ({done})")
            except Exception as e:
                failed.append(f"{page} {platform}: {e}")
        if any(p["posted"] for p in today["pages"].values()):
            bank.save_state(state)
    for f in failed:
        print("ERROR", f, file=sys.stderr)
    return 1 if failed else 0


def cmd_make(args):
    verse = next((v for v in bank.verses() if v["ref"] == args.verse), None)
    if not verse:
        raise SystemExit(f"{args.verse} is not in data/verses.csv")
    pick = bank.plan({"days": {}}, args.verse, [args.page])["pages"][args.page]
    print(make(verse, args.page, pick, "sample-" + args.verse)[0])
    return 0


def cmd_check(_):
    bad = 0
    for page, cfg in bank.config()["pages"].items():
        for name, ready, who in (
            ("YouTube", yt_ready(page), lambda k: youtube.channel(youtube.access_token(*k))),
            ("Instagram", env(f"IG_TOKEN_{page.upper()}"), lambda t: instagram.account(t, cfg["instagram"]) and "@" + cfg["instagram"]),
        ):
            if not ready:
                print(f"{page} {name}: not connected yet")
                continue
            try:
                print(f"{page} {name}: OK, posts to {who(ready)}")
            except Exception as e:
                bad = 1
                print(f"{page} {name}: PROBLEM {e}")
    return bad


def cmd_refresh(_):
    """Renew the 60-day Instagram tokens and store them back in the repo's secrets."""
    bad = 0
    for page in bank.config()["pages"]:
        name = f"IG_TOKEN_{page.upper()}"
        if not env(name):
            continue
        if not instagram.renewable(env(name)):
            print(f"{name}: a Unified login key, nothing to renew here")
            continue
        if not env("GH_PAT"):
            print(f"::warning::{name} expires in 60 days or less. Add the GH_PAT secret to renew it automatically.")
            continue
        try:
            token, days = instagram.refresh(env(name))
            print(f"::add-mask::{token}")
            subprocess.run(["gh", "secret", "set", name, "--repo", env("GITHUB_REPOSITORY")], input=token,
                           text=True, check=True, capture_output=True, env={**os.environ, "GH_TOKEN": env("GH_PAT")})
            print(f"{name}: renewed, {days} days left")
        except Exception as e:
            bad = 1
            print(f"::error::{name} could not be renewed: {type(e).__name__} {e}")
    return bad


p = argparse.ArgumentParser(prog="python3 -m gita", description=__doc__)
sub = p.add_subparsers(required=True)
r = sub.add_parser("run")
r.add_argument("--dry-run", action="store_true")
r.add_argument("--date")
r.set_defaults(f=cmd_run)
m = sub.add_parser("make")
m.add_argument("--verse", default="2.47")
m.add_argument("--page", choices=list(bank.config()["pages"]), default="te")
m.set_defaults(f=cmd_make)
sub.add_parser("check").set_defaults(f=cmd_check)
sub.add_parser("refresh-tokens").set_defaults(f=cmd_refresh)
a = p.parse_args()
sys.exit(a.f(a))
