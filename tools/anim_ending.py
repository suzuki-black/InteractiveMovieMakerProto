#!/usr/bin/env python3
"""エンドロールの絵(4 枚)と曲を作る。

    .venv/bin/python tools/anim_ending.py         games/main/roll/ に light・moon・morning・lamp の png と ending.m4a を作る

文言は games/main/roll/ending.txt。曲の長さは、文言から決まるロールの長さに合わせる。
"""
from __future__ import annotations

import subprocess
import sys
import tomllib
import wave
from pathlib import Path

from PIL import Image, ImageDraw

import theme
from anim_lib import MAIN, OUTLINE, RATE, REF, W, Sound, beacon, cutout, prop, recolor
from anim_s06 import horoba
from anim_story import DIM, GLOW, LAMP, LIT_D, WHITE, cape, master, put, rock_mask, shop

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from msxvideo import roll  # noqa: E402

ROLL = MAIN / "roll"
BLACK = (0, 0, 0)


def edge(im: Image.Image) -> Image.Image:
    """上下に黒い余白を付けて、文字とのさかいをはっきりさせる"""
    f = Image.new("RGB", (im.width, im.height + 80), BLACK)
    f.paste(im, (0, 40))
    return f


def light():
    """灯がもどり、船が岩場をよけて進む"""
    f = cape(False)
    beacon(f, LAMP, 335, 741, 1600, 20000, 17, 500, DIM)                   # 背中合わせの 2 本。奥へ向くほうは灯台の後ろ
    c = cape(False).convert("RGBA")
    c.putalpha(rock_mask())
    f.paste(c, (0, 0), c)
    beacon(f, LAMP, 155, 741, 1600, 20000, 17, 500, DIM)
    ImageDraw.Draw(f).ellipse((LAMP[0] - 40, LAMP[1] - 40, LAMP[0] + 40, LAMP[1] + 40), fill=GLOW)
    s = prop("ship", 0.95)
    f.paste(s, (30, 850 - s.height), s)
    ImageDraw.Draw(f).line([(40, 852), (420, 852)], fill=WHITE, width=18)
    return f.crop((0, 220, W, 960))


def moon():
    """雲が切れて、ホロバが月へ飛ぶ"""
    f = Image.new("RGB", (W, 800), (0, 0, 73))
    d = ImageDraw.Draw(f)
    d.ellipse((800, 60, 1200, 460), fill=GLOW)
    for x, y in ((90, 640), (1290, 620), (240, 700), (1120, 720)):
        for dx, dy, r in ((-130, 20, 80), (-30, -10, 110), (90, 10, 95)):
            d.ellipse((x + dx - r, y + dy - r * 0.7, x + dx + r, y + dy + r * 0.7), fill=(0, 36, 109))
    s = horoba(306)[1].rotate(14, Image.BICUBIC, expand=True)
    put(f, s, 560, 420, 0.95, s.height * 0.45)
    return f


def morning():
    """朝の港で、親方とイサリが手をふる"""
    f = Image.new("RGB", (W, 860), (146, 182, 219))
    d = ImageDraw.Draw(f)
    d.rectangle((0, 420, W, 700), fill=(73, 146, 182))
    d.line([(0, 420), (W, 420)], fill=OUTLINE, width=10)
    s = prop("ship", 1.15)
    f.paste(s, (60, 520 - s.height), s)
    d.line([(60, 522), (520, 522)], fill=WHITE, width=18)
    d.rectangle((-20, 680, W + 20, 900), fill=LIT_D, outline=OUTLINE, width=16)
    m = master()[2]
    put(f, m, 1080, 840, 1.45, m.height - 4)
    b = (1192, 478, 1470, 1015)
    w, h = b[2] - b[0], b[3] - b[1]
    c = recolor(cutout(Image.open(REF / "isari_sheet2.png"), b, [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1), (0, h // 2), (w - 1, h // 2), (150, h - 3)]))
    put(f, c, 700, 840, 1.25, c.height - 6)
    return f


def lamp():
    """工房の手灯りに、小さなホロバが 1 匹とまっている"""
    f = shop().crop((0, 160, 760, 620)).resize((W, 826), Image.LANCZOS)
    d = ImageDraw.Draw(f)
    d.rectangle((-20, 640, W + 20, 860), fill=LIT_D, outline=OUTLINE, width=16)
    a = cutout(Image.open(REF / "isari.png"), (12, 514, 100, 665), [(0, 0), (87, 150), (0, 150), (87, 46), (0, 26)])
    d.ellipse((860, 400, 1220, 760), fill=(255, 146, 73))
    put(f, a, 1040, 790, 2.4, a.height)
    s = horoba(306)[0]
    put(f, s, 1040, 460, 0.72, s.height * 0.8)
    return f


def song(sec: float) -> Sound:
    s = Sound(sec)
    bars = [(None, c) for _, c in theme.LIGHT[:2]] + theme.LIGHT + theme.SEA + theme.LIGHT + theme.SEA + theme.LIGHT
    n = int(sec / 2) - len(theme.CODA) - 1
    bars = bars[:n - n % 2] if n < len(bars) else bars
    theme.play(s, [(t or "", c) for t, c in bars], vol=0.36)
    theme.play(s, theme.CODA, len(bars) * 2.0, vol=0.36)
    return s


if __name__ == "__main__":
    ROLL.mkdir(exist_ok=True)
    for name, fn in (("light", light), ("moon", moon), ("morning", morning), ("lamp", lamp)):
        edge(fn()).resize((682, round((fn().height + 80) / 2)), Image.LANCZOS).save(ROLL / f"{name}.png", optimize=True)
    n = tomllib.loads((MAIN / "game.toml").read_text())["node"]["ending"]
    r = roll.load(ROLL, n["roll"], n.get("speed", 30), None, n.get("hold", 4.0))
    s = song(r.seconds)
    tmp = ROLL / "ending.tmp.wav"
    with wave.open(str(tmp), "wb") as w:
        w.setparams((1, 2, RATE, 0, "NONE", ""))
        w.writeframes(s.pcm())
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(tmp), "-c:a", "aac", "-b:a", "96k", str(ROLL / "ending.m4a")], check=True)
    tmp.unlink()
    print(f"ロール {r.seconds:.1f} 秒、{len(r.strip) * 2} ドット")
