"""Turn one verse into a 1080x1920 video: Chrome draws the text, ffmpeg does the rest."""
import html
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from .bank import ROOT, assets, config

W, H, ART_H, FPS = 1080, 1920, 1080, 30
CARDS = [13, 10, 13]  # seconds: shloka, meaning, today's life
FADE = 0.6
TOTAL = sum(CARDS)
BG = "#0d2230"

CSS = """
@font-face{font-family:Te;src:url(FONTS/NotoSerifTelugu.ttf);font-weight:100 900}
@font-face{font-family:Hi;src:url(FONTS/NotoSerifDevanagari.ttf);font-weight:100 900}
@font-face{font-family:En;src:url(FONTS/NotoSerif.ttf);font-weight:100 900}
*{margin:0;padding:0;box-sizing:border-box}
html,body{background:transparent;width:1080px}
.card{position:relative;width:1080px;height:1920px;overflow:hidden;color:#fbf1dc;
 background:linear-gradient(to bottom,rgba(13,34,48,.35) 0,rgba(13,34,48,0) 260px,rgba(13,34,48,0) 660px,BG 1050px)}
.te{font-family:Te,En,serif}.hi{font-family:Hi,En,serif}
.name{position:absolute;top:120px;left:72px;font-size:34px;font-weight:600;text-shadow:0 2px 12px #000c}
.label{position:absolute;top:940px;left:72px;right:72px;font-size:42px;font-weight:700;line-height:1.5;color:#f2b33d}
.box{position:absolute;top:1035px;left:72px;width:900px;height:570px}
.last .box{height:480px}
.follow{position:absolute;top:1570px;left:72px;width:900px;font-size:34px;font-weight:600;line-height:1.5;color:#f2b33d;white-space:nowrap}
.native{font-weight:600;line-height:1.55}.shloka{white-space:pre-line}
.en{font-family:En,serif;font-weight:400;line-height:1.42;color:#c9dbe0;margin-top:34px}
"""

# Shrink the text until it fits its box, so no verse is ever cut off.
FIT = """
document.fonts.ready.then(()=>{for(const b of document.querySelectorAll('.box')){
 let s=74;const n=b.querySelector('.native'),e=b.querySelector('.en');
 const over=()=>b.scrollHeight>b.clientHeight||b.scrollWidth>b.clientWidth;
 do{n.style.fontSize=s+'px';if(e)e.style.fontSize=Math.round(s*.72)+'px';s-=1}while(over()&&s>20);
 b.dataset.size=s+1;b.dataset.over=over()}
document.body.dataset.ready=1})
"""


def find_chrome():
    options = [os.environ.get("CHROME"), "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
               *map(shutil.which, ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome"))]
    for c in options:
        if c and Path(c).exists():
            return c
    raise SystemExit("Google Chrome was not found. Install it, or set CHROME to its path.")


def find_ffmpeg():
    found = os.environ.get("FFMPEG") or shutil.which("ffmpeg")
    if found:
        return found
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        raise SystemExit("ffmpeg was not found. Run: pip install imageio-ffmpeg")


def cards_html(verse, page):
    cfg = config()["pages"][page]
    esc = html.escape
    lab = cfg["labels"]
    items = [
        (f"{lab['shloka']} {verse['ref']}", f'<div class="native shloka">{esc(verse["shloka_" + page])}</div><div class="en">{esc(verse["meaning_en"])}</div>'),
        (lab["meaning"], f'<div class="native">{esc(verse["meaning_" + page])}</div>'),
        (lab["life"], f'<div class="native">{esc(verse["life_" + page])}</div><div class="en">{esc(verse["life_en"])}</div>'),
    ]
    return "".join(
        f'<section class="card {page}{' last' if i == 2 else ''}" data-ref="{verse["ref"]}"><div class="name">{esc(cfg["name"])}</div>'
        f'<div class="label">{esc(label)}</div><div class="box">{body}</div>'
        + (f'<div class="follow">{esc(cfg["follow_video"])}</div>' if i == 2 else "") + "</section>"
        for i, (label, body) in enumerate(items)
    )


def document(body):
    css = CSS.replace("FONTS", (ROOT / "assets" / "fonts").as_uri()).replace("BG", BG)
    return f'<!doctype html><meta charset="utf-8"><style>{css}</style><body>{body}<script>{FIT}</script>'


def chrome(html_text, *args):
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "cards.html"
        src.write_text(html_text, "utf-8")
        cmd = [find_chrome(), "--headless=new", "--disable-gpu", "--no-first-run", "--hide-scrollbars",
               "--allow-file-access-from-files", "--force-device-scale-factor=1",
               f"--user-data-dir={tmp}/profile", "--virtual-time-budget=8000", *args, src.as_uri()]
        if os.environ.get("CI"):
            cmd.insert(1, "--no-sandbox")
        return subprocess.run(cmd, check=True, capture_output=True, timeout=60).stdout.decode("utf-8", "replace")


def check_fit(html_text):
    """Return the list of text boxes that still overflow (should be empty)."""
    dom = chrome(html_text, "--dump-dom")
    boxes = re.findall(r'data-ref="([^"]+)".*?data-size="(\d+)" data-over="(\w+)"', dom, re.S)
    if len(boxes) != html_text.count('class="box"'):
        raise RuntimeError("Chrome did not finish laying out the text")
    return boxes


def render(verse, page, image, music, out, seed=0):
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    art = next(a for a in assets("backgrounds") if a["file"] == image)
    fx, fy = art["focus"]
    song = ROOT / "assets" / "music" / music
    ffmpeg = find_ffmpeg()
    probe = subprocess.run([ffmpeg, "-hide_banner", "-i", str(song)], capture_output=True, text=True).stderr
    h, m, s = re.search(r"Duration: (\d+):(\d+):([\d.]+)", probe).groups()
    spare = max(0, int(int(h) * 3600 + int(m) * 60 + float(s) - TOTAL - 1))
    start = (seed * 37) % (spare + 1)

    doc = document(cards_html(verse, page))
    bad = [b for b in check_fit(doc) if b[2] != "false"]
    if bad:
        raise RuntimeError(f"Text does not fit on screen for {bad}")

    with tempfile.TemporaryDirectory() as tmp:
        png = Path(tmp) / "cards.png"
        chrome(doc, "--default-background-color=00000000", f"--window-size={W},{H * 3 + 200}", f"--screenshot={png}")
        frames = TOTAL * FPS
        graph = [
            f"[0:v]scale={W*2}:{ART_H*2}:force_original_aspect_ratio=increase,"
            f"crop={W*2}:{ART_H*2}:(iw-ow)*{fx}:(ih-oh)*{fy},"
            f"zoompan=z='1+0.10*on/{frames}':x='(iw-iw/zoom)*{fx}':y='(ih-ih/zoom)*{fy}':d={frames}:s={W}x{ART_H}:fps={FPS},"
            f"pad={W}:{H}:0:0:color=0x{BG[1:]},setsar=1[v0]",
            "[1:v]format=rgba,split=3[a0][a1][a2]",
        ]
        t = 0
        for i, secs in enumerate(CARDS):
            fades = "" if i == 0 else f",fade=in:st={t}:d={FADE}:alpha=1"
            if i < 2:
                fades += f",fade=out:st={t + secs}:d={FADE}:alpha=1"
            graph.append(f"[a{i}]crop={W}:{H}:0:{i * H}{fades}[c{i}]")
            graph.append(f"[v{i}][c{i}]overlay=0:0:enable='between(t,{t},{t + secs + FADE})'[v{i + 1}]")
            t += secs
        graph.append("[v3]scale=out_range=tv:out_color_matrix=bt709,format=yuv420p[v]")
        graph.append(f"[2:a]loudnorm=I=-16:TP=-1.5:LRA=11,aresample=44100,afade=in:d=1.2,afade=out:st={TOTAL - 2.5}:d=2.5[a]")
        cmd = [ffmpeg, "-y", "-v", "error", "-i", str(ROOT / "assets" / "backgrounds" / image),
               "-loop", "1", "-framerate", str(FPS), "-t", str(TOTAL), "-i", str(png),
               "-ss", str(start), "-t", str(TOTAL), "-i", str(song),
               "-filter_complex", ";".join(graph), "-map", "[v]", "-map", "[a]", "-t", str(TOTAL),
               "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-maxrate", "3500k", "-bufsize", "7000k",
               "-profile:v", "high", "-color_range", "tv", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-g", str(FPS * 2), "-c:a", "aac", "-b:a", "128k", "-ar", "44100",
               "-movflags", "+faststart", str(out)]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
        if r.returncode:
            raise RuntimeError("ffmpeg failed: " + r.stderr[-1500:])
    return out


def captions(verse, page, image, music):
    """Title and description, with the credits the CC BY licences require."""
    cfg = config()["pages"][page]
    credit = {a["file"]: a for k in ("backgrounds", "music") for a in assets(k)}
    text = "\n\n".join([
        verse["shloka_" + page],
        f"{cfg['labels']['meaning']}: {verse['meaning_' + page]}\n{verse['meaning_en']}",
        f"{cfg['labels']['life']}: {verse['life_' + page]}\n{verse['life_en']}",
        cfg["follow_caption"],
        cfg["ai_note"],
        cfg["hashtags"] + " #" + verse["theme"].replace("-", "").capitalize(),
        f"Music: {credit[music]['credit']}\nArt: {credit[image]['credit']}",
    ])
    return cfg["title"].format(ref=verse["ref"])[:100], text
