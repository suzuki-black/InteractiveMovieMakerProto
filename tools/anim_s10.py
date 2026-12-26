#!/usr/bin/env python3
"""シーン 10(灯室)の動画を作る。

    .venv/bin/python tools/anim_s10.py            games/main/clips/ に s10.mp4 と s10_miss.mp4 を作る

動きの時刻は games/main/game.toml の指示(2.5 ←・5.2 ↑・7.9 →・10.6 ボタン・13.3 ↓・16.0 ボタン)に合わせてある。
部屋は動かさず、ホロバ・レンズ・イサリと、最後の光・船・雲だけを動かす。
"""
from __future__ import annotations

import math

import numpy as np
from PIL import Image, ImageDraw

from anim_lib import BEACON_TURN, H, OUTLINE, POSE, STEP, W, Hero, background, beacon, build, ease, flash, pose, prop
from anim_s06 import horoba
from anim_s09 import wings

GLOW, FOAM = (255, 255, 219), (219, 219, 219)
SKY, CLOUD, WALL, FLOOR, RIM, ROOF = (0, 73, 146), (73, 109, 182), (73, 109, 109), (109, 109, 109), (146, 146, 146), (36, 36, 73)
SEA, IRON = (0, 36, 73), (73, 73, 73)
MID = 682                              # 台の中央
FLAP = (1.0, 0.86, 0.72, 0.86)


def put(f, s, x, y, k, foot):
    s = s.resize((max(1, int(s.width * k)), max(1, int(s.height * k))), Image.LANCZOS)
    f.paste(s, (int(x - s.width / 2), int(y - foot * k)), s)


def hero(A, f, x, y=965, size=0.72, step=None, who=None, lean=0.0):
    """step: 走りの歩数(None = 立つ)。who: ポーズの名前"""
    if who:
        s = A.pose[who]
        put(f, s, x, y, POSE * size, s.height - 6)
    else:
        put(f, A.hero.draw(step, lean), x, y, 0.8 * size, 1038)


def fly(A, f, x, y, k, t, happy=False, rate=8):
    """ホロバ。(x, y): 顔の中央"""
    s = A.horoba[1 if happy else 0]
    w, h = int(s.width * k), int(s.height * k * FLAP[int(t * rate) % 4])
    s = s.resize((max(1, w), max(1, h)), Image.BICUBIC)
    f.paste(s, (int(x - w / 2), int(y - h * 0.42)), s)


def cut_a(A, t):
    """体当たり: 右の奥で羽ばたき、2.5 秒に ←。3.75 秒に、よけた所へ飛びこんでくる"""
    f = A.room.copy()
    go = ease(t, 3.2, 3.8)
    out = max(0.0, t - 3.8)
    e = ease(t, 3.4, 3.75)
    near = ease(t, 0.0, 2.6)
    x = 1120 - 230 * go + 700 * out
    y = 250 + 16 * math.sin(t * 5) + 520 * go + 1300 * out
    k = 0.42 + 0.18 * near + 0.75 * go + 0.5 * out
    if go < 0.5:
        fly(A, f, x, y, k, t)
    if t < 0.8:
        hero(A, f, 700 + 60 * t, 1040 - 75 * ease(t, 0, 0.8), step=t * STEP)
    else:
        hero(A, f, 748 - 460 * e, lean=-15 * math.sin(math.pi * e))
    if go >= 0.5:
        fly(A, f, x, y, k, t)
    return f


def cut_b(A, t):
    """床を払う羽: 0.2 秒から左に羽先が出て、0.9 秒に ↑。1.95 秒に台へ跳び上がり、その下を羽が払う"""
    f = A.room.copy()
    e = ease(t, 1.85, 2.15)
    sweep = ease(t, 1.98, 2.25) * (1 - ease(t, 2.4, 2.7))
    tip = -20 + 250 * ease(t, 0.1, 0.5) + 30 * math.sin(t * 8) * (1 - sweep) + 1230 * sweep
    s = A.long
    if e < 0.97:
        hero(A, f, 640 + 42 * e, 965 - 320 * e - 90 * math.sin(math.pi * e), 0.72 - 0.12 * e, who="jump" if e > 0.05 else None)
    else:
        hero(A, f, MID, 645, 0.60)
    f.paste(s, (int(tip - s.width), 640), s)
    return f


def cut_c(A, t):
    """回るレンズの枠: 左から回ってきて、0.9 秒に →。2.15 秒に、よけた所で止まる"""
    f = A.bare.copy()
    k = min(1.0, (t + 0.6) / 2.75) ** 1.4
    s = A.lens
    size = 1.0 + 0.85 * k
    w, h = int(s.width * size * (0.35 + 0.65 * k)), int(s.height * size)
    shake = 10 * math.sin(t * 60) * (2.12 < t < 2.4)
    x, y = -120 + 590 * k + shake, 860 + 150 * k
    e = ease(t, 1.8, 2.12)
    hx = 700 + 370 * e
    d = ImageDraw.Draw(f)
    d.line([(MID, 700), (x, y - 60)], fill=OUTLINE, width=52)         # 回る腕
    d.line([(MID, 700), (x, y - 60)], fill=WALL, width=28)
    hero(A, f, hx, lean=15 * math.sin(math.pi * e))
    g = s.resize((max(1, w), h), Image.LANCZOS)
    f.paste(g, (int(x - w / 2), int(y - h)), g)
    return f


def dish(f):
    """台の上の火皿"""
    d = ImageDraw.Draw(f)
    d.polygon([(560, 540), (804, 540), (764, 606), (600, 606)], fill=IRON, outline=OUTLINE, width=12)
    d.ellipse((556, 520, 808, 562), fill=OUTLINE)


def cut_d(A, t):
    """点火: 暗い部屋の台に火皿。奥に目が 2 つ。0.9 秒にボタン。1.95 秒に灯の芯が入って、部屋が明るくなる"""
    lit = t >= 1.95
    f = (A.bright if lit else A.dark).copy()
    d = ImageDraw.Draw(f)
    if lit:
        fly(A, f, 1090, 270 + 10 * math.sin(t * 5), 0.55, t, rate=5)
        r = 330 - 90 * ease(t, 1.95, 2.3) + 14 * math.sin(t * 30)
        flash(d, MID, 440, r, fill=GLOW)
    elif not 1.0 < t % 1.3 < 1.12:                                   # まばたき
        for x in (1064, 1116):
            d.ellipse((x - 13, 252, x + 13, 292), fill=GLOW)
    dish(f)
    if t >= 1.8:
        s = A.core
        y = 548 - 120 * (1 - ease(t, 1.8, 1.95))
        f.paste(s, (MID - s.width // 2, int(y - s.height)), s)
    hero(A, f, 455, who="lamp" if t >= 1.8 else None)
    return f


def cut_e(A, t):
    """よろこぶホロバ: 0 秒から奥で跳ね、0.9 秒に ↓。2.05 秒に、しゃがんだ頭の上を過ぎる"""
    f = A.bright.copy()
    flash(ImageDraw.Draw(f), MID, 440, 190 + 10 * math.sin(t * 25), fill=GLOW)
    dish(f)
    f.paste(A.core, (MID - A.core.width // 2, 548 - A.core.height), A.core)
    go = ease(t, 1.5, 2.1)
    out = max(0.0, t - 2.1)
    x = MID + 330 * math.cos(t * 3.4) * (1 - go)
    y = 240 - 60 * abs(math.sin(t * 6)) * (1 - go) + 60 * go - 1500 * out
    low = t >= 1.85
    if low:
        hero(A, f, MID, who="crouch")
    fly(A, f, x, y, 0.5 + 0.95 * go + 0.6 * out, t, happy=True, rate=12)
    if not low:
        hero(A, f, MID)
    return f


LENS = (1090, 760)


def cut_f(A, t):
    """灯がともる: 船が岩へ近づく。0.9 秒にボタン。1.95 秒に留め金が外れ、光が海と月へ走る"""
    f = A.night.copy()
    d = ImageDraw.Draw(f)
    lit = t >= 1.95
    part = ease(t, 1.95, 2.6)
    moon = (930, 150)
    if lit:
        b = ease(t, 1.95, 2.25)                                      # 光の先
        d.ellipse((moon[0] - 100, moon[1] - 100, moon[0] + 100, moon[1] + 100), fill=GLOW)
        beacon(f, LENS, 188 + 360 * (t - 1.95) / BEACON_TURN, 560, 500, 8000 * b, 70, 1300)      # 船のほうへ伸び、ゆっくり回っていく
    for s, x, y in ((-1, 850, 170), (1, 1030, 130)):                 # 月をかくす雲
        x += s * 330 * part
        for dx, dy, r in ((-130, 20, 70), (-50, -20, 100), (60, -10, 95), (140, 25, 66)):
            d.ellipse((x + dx - r, y + dy - r * 0.8, x + dx + r, y + dy + r * 0.8), fill=CLOUD)
    s = A.ship
    x = 150 + 60 * min(t, 2.0) - 40 * ease(t, 2.2, 2.9)
    f.paste(s, (int(x - s.width / 2), int(612 - s.height + 7 * math.sin(t * 4))), s)
    d.polygon([(470, 640), (500, 520), (550, 470), (600, 540), (640, 500), (690, 640)], fill=IRON, outline=OUTLINE, width=12)      # 岩
    for i in range(5):
        r = 40 + 8 * math.sin(t * 6 + i * 2)
        d.ellipse((480 + i * 50 - r, 636 - r * 0.4, 480 + i * 50 + r, 636 + r * 0.4), fill=FOAM)
    d.line([(x - 150, 616), (x + 150, 616)], fill=FOAM, width=16)
    if t > 2.2:                                                      # 月へ飛ぶホロバ
        k = ease(t, 2.2, 2.95)
        fly(A, f, 330 + 420 * k, 420 - 230 * k, 0.34 - 0.10 * k, t, happy=True)
    f.paste(A.rail, (0, 0), A.rail)
    if lit:
        flash(ImageDraw.Draw(f), *LENS, 400 - 60 * ease(t, 1.95, 2.3) + 12 * math.sin(t * 28), fill=GLOW)
    s = A.lens
    f.paste(s, (LENS[0] - s.width // 2, 1000 - s.height), s)
    hero(A, f, 790, 1010, who="lamp" if t >= 1.8 else None)
    return f


def cut_miss(A, t):
    """手灯りが消えて真っ暗。大きな目が 2 つ開き、その下で小さな目も 2 つ開く"""
    f = Image.new("RGB", (W, H), (0, 0, 0))
    d = ImageDraw.Draw(f)
    if t < 0.75 and not 0.35 < t < 0.45 and not 0.55 < t < 0.65:       # ちらつく手灯り
        d.ellipse((MID - 430, 330, MID + 430, 1100), fill=ROOF)
        hero(A, f, MID)
        return f
    blink = lambda a: 1.0 - max(0.0, 1 - abs(t - a) / 0.09)
    big = ease(t, 1.1, 1.3) * blink(1.85) * blink(3.0)
    if big > 0.03:
        d.ellipse((MID - 420, 20, MID + 420, 640), fill=(0, 0, 73))
        for x in (MID - 180, MID + 180):
            r = 118 * big
            d.ellipse((x - 84, 320 - r, x + 84, 320 + r), fill=GLOW)
    small = ease(t, 2.1, 2.2) * blink(2.5)
    if small > 0.03:
        wide = 1 + 0.35 * ease(t, 2.6, 2.75)
        up = 14 * math.sin(t * 40) * (t > 2.7)
        for x in (MID - 62, MID + 62):
            r = 46 * small * wide
            d.ellipse((x - 42 * wide + up, 840 - r, x + 42 * wide + up, 840 + r), fill=(255, 255, 255))
            if small > 0.6:
                d.ellipse((x - 15 + up, 818, x + 15 + up, 850), fill=(0, 0, 0))
    return f


def rooms():
    """灯室。MSX の色でぴったり出る色だけにする。ふだん・暗い・灯がともった"""
    a = np.asarray(background("s10_lamproom.png")).astype(int)
    near = np.array([(16, 24, 34), (1, 42, 82), (25, 64, 105), (57, 74, 89), (78, 88, 100), (108, 118, 132), (25, 40, 52)])
    i = ((a[:, :, None, :] - near) ** 2).sum(-1).argmin(-1)
    out = []
    for c in ((OUTLINE, SKY, CLOUD, WALL, FLOOR, RIM, ROOF),
              ((0, 0, 0), (0, 0, 36), (0, 0, 73), (0, 36, 36), (36, 36, 73), (36, 73, 109), (0, 0, 0)),
              (OUTLINE, SKY, CLOUD, FLOOR, RIM, GLOW, WALL)):
        out.append(Image.fromarray(np.array(c)[i].astype(np.uint8)))
    return out


def night():
    """灯室の外に見える海"""
    f = Image.new("RGB", (W, H), SKY)
    d = ImageDraw.Draw(f)
    d.rectangle((0, 560, W, H), fill=SEA)
    d.line([(0, 560), (W, 560)], fill=OUTLINE, width=8)
    for x, y in ((90, 720), (330, 690), (560, 760), (220, 810)):
        d.line([(x - 60, y), (x + 60, y)], fill=(73, 146, 182), width=14)
    r = Image.new("RGBA", (W, H), (0, 0, 0, 0))                      # 手すりと床
    d = ImageDraw.Draw(r)
    d.rectangle((-10, 930, W + 10, H + 10), fill=FLOOR, outline=OUTLINE, width=14)
    for x in range(60, W, 250):
        d.rectangle((x - 14, 850, x + 14, 935), fill=WALL, outline=OUTLINE, width=8)
    d.rectangle((-10, 826, W + 10, 862), fill=RIM, outline=OUTLINE, width=10)
    return f, r


class Art:
    def __init__(self):
        self.bare, self.dark, self.bright = rooms()
        self.lens, self.core, self.ship = prop("lens", 1.12), prop("core", 0.62), prop("ship", 0.72)
        self.room = self.bare.copy()
        self.room.paste(self.lens, (MID - self.lens.width // 2, 628 - self.lens.height), self.lens)
        self.night, self.rail = night()
        self.hero, self.horoba = Hero(), horoba(306)
        s = wings()[0]
        self.long = s.resize((int(s.width * 1.45), int(s.height * 1.05)), Image.NEAREST)
        self.pose = {"crouch": pose((28, 512, 348, 938)), "jump": pose((400, 106, 712, 892), [(120, 60), (240, 0)]),
                     "lamp": pose((1146, 100, 1496, 938), [(150, 837), (250, 837), (180, 20)])}


def beats(s, a, b, every, vol=0.4):
    """羽ばたき"""
    while a < b:
        s.add(a, 0.3, vol, 6, attack=0.1, decay=2)
        a += every


def sfx_a(s):
    s.steps(0.0, 0.8)
    beats(s, 0.2, 3.1, 0.5)
    s.add(3.2, 0.9, 1.0, 4, attack=0.5, decay=1.2)


def sfx_b(s):
    beats(s, 0.1, 1.8, 0.4, 0.35)
    s.add(1.9, 0.12, 0.6, 8, 200)
    s.add(1.98, 0.6, 1.0, 5, attack=0.2, decay=1.5)


def sfx_c(s):
    s.add(0.0, 2.15, 0.6, 14, 55, attack=0.6, decay=0.3)
    for i in range(8):
        s.add(0.1 + i * 0.25, 0.08, 0.35, 3, 380)
    s.add(2.13, 0.4, 1.0, 4, 240, decay=3)


def sfx_d(s):
    s.add(0.5, 0.5, 0.2, 7, attack=0.2)
    s.add(1.9, 0.12, 0.7, 3, 500)
    s.add(1.97, 0.7, 0.9, 3, attack=0.05, decay=2)
    for i, n in enumerate((523, 659, 784)):
        s.add(2.0 + i * 0.12, 0.45, 0.45, 2, n)


def sfx_e(s):
    beats(s, 0.0, 1.5, 0.25, 0.4)
    s.add(1.55, 0.9, 1.0, 4, attack=0.45, decay=1.2)


def sfx_f(s):
    s.add(0.0, 2.0, 0.3, 7, attack=0.2, decay=0.4)
    s.add(0.3, 0.6, 0.6, 10, 110, attack=0.05, decay=1)                # 船の汽笛
    s.add(1.9, 0.12, 0.8, 3, 420)
    for i, n in enumerate((523, 659, 784, 1047)):
        s.add(1.98 + i * 0.13, 0.5, 0.45, 2, n)


def sfx_miss(s):
    s.add(0.35, 0.08, 0.4, 3, 300)
    s.add(0.55, 0.08, 0.4, 3, 260)
    s.add(0.75, 0.3, 0.5, 5, 150)
    s.add(1.1, 0.25, 0.7, 2, 330)
    s.add(1.85, 0.08, 0.4, 2, 500)
    s.add(2.1, 0.1, 0.5, 2, 900)
    s.add(2.6, 0.5, 0.5, 2, 1200, attack=0.05, decay=2)


if __name__ == "__main__":
    build(__doc__, Art, {"a": (cut_a, sfx_a, 4.3), "b": (cut_b, sfx_b, 2.7), "c": (cut_c, sfx_c, 2.7), "d": (cut_d, sfx_d, 2.7),
                         "e": (cut_e, sfx_e, 2.7), "f": (cut_f, sfx_f, 2.9), "miss": (cut_miss, sfx_miss, 3.5)},
          {"s10": "abcdef", "s10_miss": ["miss"]})
