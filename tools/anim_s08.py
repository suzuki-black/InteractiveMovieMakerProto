#!/usr/bin/env python3
"""シーン 8(嵐の海)の動画を作る。

    .venv/bin/python tools/anim_s08.py            games/main/clips/ に s08.mp4 と s08_miss.mp4 を作る

動きの時刻は games/main/game.toml の指示(2.5 ↑・5.2 ボタン・7.9 ←・10.6 ↓・13.3 →・16.0 ボタン)に合わせてある。
空と島は動かさず、舟・波・クラゲ・岩・帆の横木・渦・綱だけを動かす。
"""
from __future__ import annotations

import math

import numpy as np
from PIL import Image, ImageDraw

from anim_lib import H, OUTLINE, POSE, W, Camera, Hero, background, build, ease, falling, flash, pose, prop, splash

HORIZON = 520
CAM = Camera(682, HORIZON, 440)
WATER, WAVE, FOAM = (0, 109, 146), (0, 73, 109), (219, 219, 219)
ROCK, ROCK_D, WOOD, CLOTH, GLOW = (109, 109, 109), (73, 73, 73), (146, 109, 73), (146, 146, 146), (255, 255, 219)
SIZE = 0.56                            # 舟の上のイサリの大きさ
DECK = 168                             # 舟の底から、足を置く所までの高さ
MAST = -92                             # 舟の中央から帆柱までのずれ
BASE = 960                             # 舟の浮く所の画面の高さ


def swell(f, t, rows=6):
    """手前へ流れる波がしら"""
    d = ImageDraw.Draw(f)
    for i in range(rows):
        z = 0.9 + (i + 1) * 0.85 - (t * 1.1) % 0.85
        for j in (-2, -1, 0, 1, 2):
            x, y = CAM.at(j * 620 + (i % 2) * 310, z)
            w = 95 / z
            if y < H + 20:
                d.line([(x - w, y + 8 / z), (x, y - 12 / z), (x + w, y + 8 / z)], fill=(73, 182, 182), width=max(9, int(17 / z)))


def boat(A, f, t, x=0.0, who=None, lean=0.0, tilt=0.0, up=0.0, bob=1.0, over=None):
    """舟とイサリ。who: ポーズの名前(None = 立つ)。up: 持ち上がり。over: 舟の層に描き足す関数(d, 帆柱の x, 甲板の y)"""
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    cx, by = CAM.vx + x, BASE + 40 + bob * 13 * math.sin(t * 4.2)
    d = ImageDraw.Draw(layer)
    mx, deck = cx + MAST, by - DECK
    d.rectangle((mx - 15, -300, mx + 15, deck), fill=WOOD, outline=OUTLINE, width=8)          # 帆柱
    if not over:                                                     # 巻いてある帆
        d.rounded_rectangle((mx - 34, deck - 640, mx + 34, deck - 190), 32, fill=CLOTH, outline=OUTLINE, width=9)
        for y in (560, 420, 280):
            d.line([(mx - 34, deck - y), (mx + 34, deck - y - 14)], fill=OUTLINE, width=14)
    b = A.boat
    layer.paste(b, (int(cx - b.width / 2), int(by - b.height)), b)
    if who is None:
        s, k, foot = A.hero.draw(None, lean), 0.8 * SIZE, 1038
    else:
        s, k = A.pose[who], POSE * SIZE
        foot = s.height - 6
    s = s.resize((int(s.width * k), int(s.height * k)), Image.LANCZOS)
    layer.alpha_composite(s, (int(cx - s.width / 2), int(by - DECK - foot * k)))
    layer.paste(A.stern, (int(cx - b.width / 2), int(by - b.height)), A.stern)
    if over:
        over(ImageDraw.Draw(layer), mx, deck)
    if tilt:
        layer = layer.rotate(tilt + bob * 1.5 * math.sin(t * 3.1), Image.BICUBIC, center=(cx, by - 40))
    f.paste(layer, (0, int(-up)), layer)
    d = ImageDraw.Draw(f)
    top = BASE + 4 - up
    if up < 40:
        d.polygon([(cx - 230, H)] + [(cx + i * 23, top + 8 * math.sin(i * 1.3 + t * 5)) for i in range(-10, 11)] + [(cx + 230, H)], fill=WATER)
    for s in (-1, 1):                                                # 舟が分ける水
        d.polygon([(cx + s * 165, top - 8), (cx + s * 262, top + 18), (cx + s * 240, top + 36), (cx + s * 155, top + 14)], fill=FOAM)


def lamp_at(x, t):
    """手灯りの画面の位置"""
    return CAM.vx + x + (309 - 175) * POSE * SIZE, BASE + 40 + 13 * math.sin(t * 4.2) - DECK - 702 * POSE * SIZE


def big_wave(f, z, t):
    """正面から来る大波"""
    d = ImageDraw.Draw(f)
    xs = np.linspace(-1, 1, 23)
    top = [CAM.at(x * 760 * z ** 0.55, z, 560 * (1 - abs(x) ** 2.2) + 14 * math.sin(x * 14 + t * 9)) for x in xs]
    foot = [CAM.at(x * 1000 * z ** 0.55, max(0.45, z - 0.35)) for x in xs]
    d.polygon(top + foot[::-1], fill=WAVE)
    w = 74 / z
    d.polygon(top + [(x, y + w * (0.6 + 0.4 * math.sin(i * 1.9))) for i, (x, y) in reversed(list(enumerate(top)))], fill=FOAM)
    for k in (0.35, 0.65):                                           # 波の面の筋
        d.line([(a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k) for a, b in zip(top[4:-4], foot[4:-4])], fill=(73, 182, 182), width=max(9, int(20 / z)))


def cut_a(A, t):
    """大波: 0.5 秒から沖に立ち、近づく。2.5 秒に ↑。3.5 秒に乗り上げ、4.1 秒に向こうへ下りる"""
    f = A.bg.copy()
    swell(f, t)
    z = 5.2 - 1.28 * max(0, t - 0.4) if t < 3.5 else 1.23 - 1.1 * (min(t, 3.8) - 3.5) - 2.4 * max(0, t - 3.8)
    k = ease(t, 3.35, 3.75) * (1 - ease(t, 3.95, 4.3))
    if t > 0.4 and z > 0.9:
        big_wave(f, z, t)
    boat(A, f, t, up=330 * k, tilt=0.01 + 7 * math.sin(math.pi * 2 * ease(t, 3.4, 4.3)), lean=0)
    if 0.42 < z <= 0.9:
        big_wave(f, z * 0.9, t)
    return f


JELLY = ((-430, 1.5, 0.0), (400, 1.35, 0.15), (-250, 2.4, 0.1), (230, 2.6, 0.25), (-560, 0.95, 0.3), (560, 1.0, 0.2))


def cut_b(A, t):
    """クラゲ: 0 秒から次々に浮かび上がって囲む。0.9 秒にボタン。1.95 秒に手灯りを振ると、離れて沈む"""
    f = A.dim.copy()
    away = ease(t, 2.05, 2.65)
    order = sorted(JELLY, key=lambda j: -j[1])

    def draw(js):
        d = ImageDraw.Draw(f)
        for x, z, t0 in js:
            k = ease(t, t0, t0 + 0.55) * (1 - away)
            if k < 0.03:
                continue
            s = A.jelly
            q = 0.92 / z
            s = s.resize((int(s.width * q * (1 + 0.06 * math.sin(t * 8 + x))), int(s.height * q)), Image.LANCZOS)
            sx, sy = CAM.at(x * (1 + 0.5 * away), z)
            vis = int(s.height * (0.78 * k))
            y = sy - vis + 9 * math.sin(t * 5 + x)
            s = s.crop((0, 0, s.width, max(1, vis)))
            f.paste(s, (int(sx - s.width / 2), int(y)), s)
            r = s.width * 0.55
            d.ellipse((sx - r, sy - 13 / z, sx + r, sy + 15 / z), fill=GLOW)
    draw([j for j in order if j[1] > 1.1])
    lamp = 1.9 <= t
    boat(A, f, t, who="lamp" if lamp else None, tilt=0.01)
    draw([j for j in order if j[1] <= 1.1])
    if 1.95 <= t < 2.4:
        flash(ImageDraw.Draw(f), *lamp_at(0, t), 125 if t < 2.15 else 80, fill=GLOW)
    return f


def rock(f, x, z, k=1.0):
    d = ImageDraw.Draw(f)
    p = lambda a, u: CAM.at(x + a * k, z, u * k)
    d.polygon([p(-300, 0), p(-235, 300), p(-120, 560), p(20, 700), p(130, 520), p(250, 380), p(330, 0)], fill=ROCK_D, outline=OUTLINE, width=max(8, int(20 / z)))
    d.polygon([p(-270, 10), p(-215, 290), p(-110, 540), p(10, 670), p(-20, 400), p(-90, 200), p(-80, 10)], fill=ROCK)
    for i in range(-4, 5):
        cx, cy = p(i * 82, 0)
        r = 66 * k / z
        d.ellipse((cx - r, cy - r * 0.45, cx + r, cy + r * 0.45), fill=FOAM)


def cut_c(A, t):
    """岩: 0.2 秒から右の前に見え、迫る。0.9 秒に ←。1.95 秒に左へ切る"""
    f = A.bg.copy()
    swell(f, t + 1)
    z = 3.6 - 1.22 * t if t < 2.05 else 1.1 - 0.9 * (t - 2.05)
    e = ease(t, 1.85, 2.3)
    x = 40 - 400 * e
    lean = -13 * math.sin(math.pi * e)
    if z >= 1.0:
        rock(f, 240 + 110 * max(0, z - 1), z)
    boat(A, f, t, x=x, tilt=0.01 - lean * 0.9, lean=lean)
    if 0.5 < z < 1.0:
        rock(f, 240 + 110 * max(0, z - 1), z)
    return f


def cut_d(A, t):
    """帆の横木: 0.2 秒から揺れ始め、0.9 秒に ↓。2.1 秒に頭の高さを左から右へ振り抜ける"""
    f = A.bg.copy()
    swell(f, t + 2)
    a = 0.10 * math.sin(t * 9) * ease(t, 0.1, 0.6) + math.pi * ease(t, 1.95, 2.35) + 0.16 * math.sin(max(0, t - 2.35) * 12) * (t > 2.35)

    def boom(d, cx, deck):
        y = deck - 365
        c, s = -math.cos(a), max(0.0, math.sin(a))                   # 左 → 手前 → 右
        L = 520 * (1 + 0.35 * s)
        tx, ty = cx + L * c, y + 70 * s + 24 * math.sin(t * 9 + 1) * (a < 0.5)
        d.polygon([(cx, y - 330), (tx, ty), (cx, y)], fill=CLOTH, outline=OUTLINE, width=10)
        w = 26 + 26 * s
        n = math.hypot(tx - cx, ty - y) or 1
        nx, ny = -(ty - y) / n * w, (tx - cx) / n * w
        d.polygon([(cx + nx * 0.6, y + ny * 0.6), (tx + nx, ty + ny), (tx - nx, ty - ny), (cx - nx * 0.6, y - ny * 0.6)], fill=WOOD, outline=OUTLINE, width=10)
    low = t >= 1.85
    boat(A, f, t, who="crouch" if low else None, tilt=0.01 + 5 * math.sin(math.pi * ease(t, 1.9, 2.5)), lean=3 * math.sin(t * 7), over=boom)
    return f


def cut_e(A, t):
    """渦: 0 秒から左に口を開け、舟を引き寄せる。0.9 秒に →。1.95 秒に右へ切って抜ける"""
    f = A.bg.copy()
    d = ImageDraw.Draw(f)
    open_ = ease(t, -0.2, 0.7)
    cx, cy = CAM.at(-330, 1.32)
    for i in range(6):
        r = (430 - 68 * i) * open_
        col = (WAVE, WATER, WAVE, WATER, WAVE, OUTLINE)[i]
        d.ellipse((cx - r, cy - r * 0.33 + i * 7, cx + r, cy + r * 0.33 + i * 7), fill=col)
    for arm in range(3):                                             # 回る白い筋
        p = []
        for j in range(12):
            q = j / 11
            r = (420 - 330 * q) * open_
            a = arm * 2 * math.pi / 3 + q * 3.2 + t * 6
            p.append((cx + r * math.cos(a), cy + r * 0.33 * math.sin(a) + 34 * q))
        d.line(p, fill=FOAM, width=20, joint="curve")
    e = ease(t, 1.9, 2.4)
    x = 90 - 130 * ease(t, 0.3, 1.9) + 430 * e
    lean = 12 * math.sin(math.pi * e)
    boat(A, f, t, x=x, tilt=0.01 + 7 * ease(t, 0.4, 1.8) * (1 - e) - lean * 0.8, lean=lean)
    return f


CLIFF_Y, KEEPER = 330, 930


def cut_f(A, t):
    """岩場: 崖の上に人影。0.9 秒にボタン。1.95 秒に手灯りで合図、2.3 秒から綱が下りてくる"""
    f = A.shore.copy()
    d = ImageDraw.Draw(f)
    k = ease(t, 2.25, 2.7)
    s = A.keeper[1 if t > 2.1 else 0]
    f.paste(s, (KEEPER - s.width // 2, CLIFF_Y + 14 - s.height + int(5 * abs(math.sin(t * 6)) * (t > 2.1))), s)
    if k > 0:
        y1 = CLIFF_Y + 10 + 420 * k
        pts = [(KEEPER - 90 + 14 * math.sin(u * 5 + t * 6) * u, CLIFF_Y + 10 + (y1 - CLIFF_Y - 10) * u) for u in np.linspace(0, 1, 9)]
        d.line(pts, fill=OUTLINE, width=34, joint="curve")
        d.line(pts, fill=(182, 146, 109), width=18, joint="curve")
    lamp = t >= 1.9
    x = -60 + 40 * ease(t, 0, 1.0)
    for i in range(7):                                               # 岸の白波
        cx, r = 70 + i * 205, 70 + 14 * math.sin(t * 5 + i * 2)
        d.ellipse((cx - r * 1.5, 716 - r * 0.45, cx + r * 1.5, 716 + r * 0.45), fill=FOAM)
    boat(A, f, t, x=x, who="lamp" if lamp else None, tilt=0.01)
    if 1.95 <= t < 2.9 and int((t - 1.95) * 5) % 2 == 0:
        flash(ImageDraw.Draw(f), *lamp_at(x, t), 115, fill=GLOW)
    return f


def cut_miss(A, t):
    """舟がひっくり返り、裏返しの舟の底に尻もち。頭にクラゲがのる"""
    f = A.bg.copy()
    swell(f, t + 3, 4)
    d = ImageDraw.Draw(f)
    cx, level = 682, 880
    roll = 180 * ease(t, 0.1, 0.75)
    bob = 10 * math.sin(t * 4)
    land = 1.35
    sit = t >= land
    b = A.big
    c = Image.new("RGBA", (900, 900), (0, 0, 0, 0))
    c.paste(b, (450 - b.width // 2, 450 - b.height // 2), b)
    c = c.rotate(roll, Image.BICUBIC)
    y0 = int(level - 450 - 60 + bob + (26 * math.exp(-(t - land) * 6) if sit else 0))
    c = c.crop((0, 0, 900, max(1, level + 26 - y0)))
    top = level - 60 - b.height // 2 + 90                             # 裏返った舟の底
    s = A.fall
    if not sit:
        k = t / land
        y = top - s.height + 60 - 1500 * k * (1 - k)
        f.paste(c, (cx - 450, y0), c)
        g = s.rotate(-360 * ease(t, 0.2, 1.2), Image.BICUBIC)
        f.paste(g, (cx - s.width // 2, int(y)), g)
    else:
        f.paste(c, (cx - 450, y0), c)
        yy = int(top - s.height + 92 + bob)
        f.paste(s, (cx - s.width // 2, yy), s)
        if t > 1.9:
            j = A.hat[int(t * 5) % 2]
            jy = yy + 46 - j.height + 68 - 900 * max(0.0, (2.3 - t) / 0.4) ** 1.0
            f.paste(j, (cx - 24 - j.width // 2, int(jy)), j)
    d = ImageDraw.Draw(f)
    d.polygon([(cx - 420, H)] + [(cx + i * 42, level + 14 + 9 * math.sin(i * 1.3 + t * 5)) for i in range(-10, 11)] + [(cx + 420, H)], fill=WATER)
    for i in (-1, 1):
        d.ellipse((cx + i * 330 - 110, level - 4, cx + i * 330 + 110, level + 44), fill=FOAM)
    splash(d, cx, level + 20, (t - 0.45) / 0.6, 1.7)
    splash(d, cx, level + 20, (t - land) / 0.5, 1.2)
    return f


def sea():
    """島を左へ寄せ、水平線を上げた海"""
    b = background("s08_sea.png").point([min(255, int(v * 1.5)) for v in range(256)] * 3)
    wide = Image.new("RGB", (W * 2, H))
    wide.paste(b, (0, 0))
    wide.paste(b.transpose(Image.Transpose.FLIP_LEFT_RIGHT), (W, 0))
    f = Image.new("RGB", (W, H), WATER)
    f.paste(wide.crop((350, 744 - HORIZON, 350 + W, 744)), (0, 0))
    ImageDraw.Draw(f).line([(0, HORIZON), (W, HORIZON)], fill=OUTLINE, width=8)
    return f


def shore(bg):
    """灯台の下の岩場"""
    f = bg.copy()
    f.paste(f.crop((900, 0, W, HORIZON)).resize((W, HORIZON)), (0, 0))
    d = ImageDraw.Draw(f)
    d.rectangle((0, HORIZON, W, H), fill=WATER)
    d.polygon([(1130, -20), (W + 20, -20), (W + 20, 340), (1100, 340)], fill=CLOTH, outline=OUTLINE, width=16)      # 灯台の根もと
    d.rectangle((1210, 120, 1290, 340), fill=ROCK_D, outline=OUTLINE, width=12)
    d.polygon([(-20, 720), (-20, 560), (140, 500), (300, 430), (430, CLIFF_Y + 30), (600, CLIFF_Y), (W + 20, CLIFF_Y), (W + 20, 720)], fill=ROCK_D, outline=OUTLINE, width=16)
    for p in ([(150, 512), (300, 446), (270, 712), (120, 712)], [(440, 372), (600, 344), (660, 712), (400, 712)], [(760, 344), (900, 344), (820, 712), (720, 712)], [(1040, 344), (1190, 344), (1230, 712), (1080, 712)]):
        d.polygon(p, fill=ROCK)
    return f


def keepers():
    """崖の上の人影(手を下ろす・上げる)"""
    out = []
    for up in (False, True):
        s = Image.new("RGBA", (260, 300), (0, 0, 0, 0))
        d = ImageDraw.Draw(s)
        col = (36, 36, 73)
        d.ellipse((92, 66, 168, 146), fill=col)
        d.rounded_rectangle((96, 46, 164, 96), 16, fill=col)
        d.rounded_rectangle((78, 84, 182, 100), 8, fill=col)
        d.polygon([(94, 140), (166, 140), (192, 296), (68, 296)], fill=col)
        arm = [((104, 160), (40, 60)), ((156, 160), (220, 60))] if up else [((104, 160), (66, 236)), ((156, 160), (194, 236))]
        for a, b in arm:
            d.line([a, b], fill=col, width=30)
        out.append(s)
    return out


class Art:
    def __init__(self):
        self.bg, self.hero, self.fall = sea(), Hero(), falling()
        self.dim = self.bg.point([int(v * 0.6) for v in range(256)] * 3)
        ImageDraw.Draw(self.dim).rectangle((0, HORIZON + 5, W, H), fill=WAVE)
        self.shore, self.keeper = shore(self.bg), keepers()
        self.boat = prop("boat", 1.2)
        self.stern = self.boat.copy()                                # 手前の板(足を隠す)
        self.stern.paste((0, 0, 0, 0), (0, 0, self.boat.width, 184))
        self.big = prop("boat", 1.9)
        self.jelly = prop("jelly", 1.0)
        h = prop("jelly", 0.72)
        self.hat = [h, h.resize((int(h.width * 1.06), int(h.height * 0.94)), Image.LANCZOS)]
        self.pose = {"crouch": pose((28, 512, 348, 938)), "lamp": pose((1146, 100, 1496, 938), [(150, 837), (250, 837), (180, 20)])}


def storm(s, sec, vol=0.22):
    s.add(0, sec, vol, 7, attack=0.05, decay=0.2)


def sfx_a(s):
    storm(s, 4.3)
    s.add(0.6, 3.2, 0.7, 9, attack=2.6, decay=0.5)
    s.add(3.45, 0.8, 1.0, 5, attack=0.08, decay=2)
    s.add(4.05, 0.25, 0.6, 10, 80)


def sfx_b(s):
    storm(s, 2.7, 0.12)
    for i, (_, _, t0) in enumerate(sorted(JELLY, key=lambda j: j[2])):
        s.add(t0 + 0.1, 0.3, 0.35, 2, 420 + 70 * i, attack=0.05, decay=3)
    s.add(1.95, 0.6, 0.6, 2, 880)
    for i in range(3):
        s.add(2.15 + i * 0.14, 0.2, 0.35, 2, 640 - 90 * i, attack=0.03, decay=3)


def sfx_c(s):
    storm(s, 2.7)
    s.add(0.3, 2.0, 0.6, 5, attack=1.6, decay=0.5)
    s.add(1.9, 0.5, 0.7, 3, attack=0.1, decay=2)
    s.add(2.2, 0.4, 0.7, 4, attack=0.03, decay=2)


def sfx_d(s):
    storm(s, 2.7)
    for t0 in (0.25, 0.7, 1.15, 1.6):
        s.add(t0, 0.25, 0.5, 6, 160 + 20 * (t0 > 1), attack=0.05, decay=3)
    s.add(1.95, 0.45, 0.9, 3, attack=0.2, decay=1.5)
    s.add(2.33, 0.2, 0.9, 6, 120)


def sfx_e(s):
    storm(s, 2.7)
    s.add(0.0, 2.3, 0.7, 12, 60, attack=0.8, decay=0.7)
    s.add(1.9, 0.6, 0.7, 3, attack=0.1, decay=2)


def sfx_f(s):
    storm(s, 2.9)
    for t0 in (0.1, 0.9):
        s.add(t0, 0.7, 0.5, 5, attack=0.2, decay=2)
    for t0 in (1.95, 2.35, 2.75):
        s.add(t0, 0.15, 0.55, 2, 880, decay=4)
    s.add(2.3, 0.4, 0.35, 3, attack=0.15)


def sfx_miss(s):
    storm(s, 3.5, 0.15)
    s.add(0.1, 0.4, 0.6, 6, 130, attack=0.1)
    s.add(0.45, 0.7, 1.0, 5, attack=0.02, decay=2)
    s.add(1.35, 0.25, 0.9, 8, 110)
    s.add(1.95, 0.35, 0.3, 2, 900, attack=0.05, decay=1)
    s.add(2.3, 0.2, 0.7, 3, 300)


if __name__ == "__main__":
    build(__doc__, Art, {"a": (cut_a, sfx_a, 4.3), "b": (cut_b, sfx_b, 2.7), "c": (cut_c, sfx_c, 2.7), "d": (cut_d, sfx_d, 2.7),
                         "e": (cut_e, sfx_e, 2.7), "f": (cut_f, sfx_f, 2.9), "miss": (cut_miss, sfx_miss, 3.5)},
          {"s08": "abcdef", "s08_miss": ["miss"]})
