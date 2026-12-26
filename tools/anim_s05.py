#!/usr/bin/env python3
"""シーン 5(ガラスの温室)の動画を作る。

    .venv/bin/python tools/anim_s05.py            games/main/clips/ に s05.mp4 と s05_miss.mp4 を作る

動きの時刻は games/main/game.toml の指示(2.5 ボタン・5.9 →・9.2 ↑・12.6 ←・16.0 ↓)に合わせてある。
容量を抑えるため、背景は動かさない。
"""
from __future__ import annotations

import math

from PIL import Image, ImageDraw

from anim_lib import HERO, H, OUTLINE, POSE, REF, STEP, W, Camera, Hero, background, build, cutout, ease, falling, flash, pose, prop, recolor

CAM = Camera(688, 634, 380)
GREEN, LEAF, FLOOR, DARK = (36, 109, 73), (73, 146, 73), (109, 109, 109), (0, 0, 0)
WHITE, CLAY, WOOD, BROWN = (225, 225, 230), (182, 109, 73), (146, 109, 73), (109, 73, 36)


def runner(A, f, t, x, z, step=None, **kw):
    CAM.put(f, A.hero.draw(t * STEP if step is None else step, kw.pop("lean", 0)), x, z, **HERO, **kw)


def stand(A, f, x, z, name=None, lean=0, **kw):
    if name is None:
        CAM.put(f, A.hero.draw(None, lean), x, z, **HERO, **kw)
    else:
        s = A.pose[name]
        CAM.put(f, s, x, z, width=s.width * POSE, foot=s.height - 6, **kw)


def turned(f, s, x, y, deg, px, py):
    """部品 s を (x, y) に置き、(px, py) を支点に deg 度回す(画面の外にはみ出した分も一緒に回る)"""
    m = 700
    layer = Image.new("RGBA", (W + 2 * m, H + 2 * m), (0, 0, 0, 0))
    layer.paste(s, (int(x) + m, int(y) + m), s)
    layer = layer.rotate(deg, Image.BICUBIC, center=(px + m, py + m)).crop((m, m, m + W, m + H))
    f.paste(layer, (0, 0), layer)


def lerp(a, b, k):
    return tuple(p + (q - p) * k for p, q in zip(a, b))


def vine(f, p0, p1, p2, p3, w=46, leaves=5):
    """曲線のつる(p0 が根元、p3 が先)"""
    d = ImageDraw.Draw(f)
    pts = []
    for i in range(25):
        u = i / 24
        c = ((1 - u) ** 3, 3 * u * (1 - u) ** 2, 3 * u * u * (1 - u), u ** 3)
        pts.append(tuple(sum(k * p[j] for k, p in zip(c, (p0, p1, p2, p3))) for j in (0, 1)))
    for i in range(leaves):
        x, y = pts[4 + i * 20 // max(1, leaves)]
        s = -1 if i % 2 else 1
        d.polygon([(x, y), (x + 34, y - 62 * s), (x + 96, y - 84 * s), (x + 70, y - 22 * s)], fill=LEAF, outline=OUTLINE, width=8)
    for extra, col in ((18, OUTLINE), (0, LEAF)):
        for i, (a, b) in enumerate(zip(pts, pts[1:])):
            r = (w * (1 - 0.55 * i / 24) + extra) / 2
            d.line([a, b], fill=col, width=int(2 * r))
            d.ellipse((b[0] - r, b[1] - r, b[0] + r, b[1] + r), fill=col)


def cut_a(A, t):
    """つる: 0.7 秒から床をはってくる。2.5 秒にボタン。3.6 秒に手灯り、つるは光のほうへ伸びていく"""
    f = A.bg.copy()
    walk = min(t, 1.8)
    z = 0.95 + 0.06 * walk
    hold = 2.0 < t < 3.75
    if t < 1.8:
        runner(A, f, t, 0, z)
    elif 3.55 <= t:
        stand(A, f, 30, z, "lamp")
    else:
        stand(A, f, 8 * math.sin(t * 16) if hold else 0, z, lean=3 * math.sin(t * 9) if hold else 0)
    if t > 0.6:
        go, turn = ease(t, 0.6, 2.1), ease(t, 3.7, 4.3)
        sway = 16 * math.sin(t * 6)
        tip = lerp(lerp((-60, 930), (800, 925), go), (1120, 330 + sway), turn)
        m1 = lerp(lerp((-80, 940), (240, 990 + sway), go), (330, 1000), turn)
        m2 = lerp(lerp((-70, 930), (560, 860 - sway), go), (880, 760 + sway), turn)
        vine(f, (-90, 900), m1, m2, tip)
        if 2.1 < t < 3.75:                                           # 足に巻きつく輪
            x, y = CAM.at(0, z)
            d = ImageDraw.Draw(f)
            for i, u in enumerate((70, 150)):
                d.arc((x - 112, y - u - 40, x + 112, y - u + 30), 0, 180, fill=OUTLINE, width=44)
                d.arc((x - 106, y - u - 36, x + 106, y - u + 24), 0, 180, fill=LEAF, width=30)
    if t >= 3.6:                                                     # 手灯りの光と、宙に残る明かり
        d = ImageDraw.Draw(f)
        if t < 3.8:
            flash(d, 830, 200, 220)
        else:
            r = 62 + 10 * math.sin(t * 20)
            d.ellipse((1185 - r, 230 - r, 1185 + r, 230 + r), fill=WHITE)
    return f


def cut_b(A, t):
    """棚: 左の棚がゆれて、2.3 秒に倒れてくる。1.3 秒に →。2.4 秒に右へよける"""
    f = A.bg.copy()
    e = ease(t, 2.35, 2.75)
    z = 0.92 + 0.07 * min(t, 2.4)
    deg = 4 * math.sin(t * 19) * ease(t, 0.3, 1.0) if t < 2.2 else 82 * min(1.0, (t - 2.2) / 0.65) ** 2
    px, py = CAM.at(-330, 1.15)
    s = A.shelf
    turned(f, s, px - s.width, py - s.height, -deg, px, py)
    hop = math.sin(math.pi * e)
    runner(A, f, t, -20 + 420 * e, z, lean=14 * hop, up=60 * hop)
    if t > 2.8:                                                      # 飛び散る鉢と土けむり
        k = min(1.0, (t - 2.8) / 0.5)
        d = ImageDraw.Draw(f)
        for i, (x, v) in enumerate(((330, -120), (470, -40), (600, 40), (700, 110))):
            cx, cy, q = x + v * k, 930 - 190 * 4 * k * (1 - k) * (0.6 + 0.2 * (i % 3)), 36
            d.polygon([(cx - q, cy - q * 0.7), (cx + q, cy - q), (cx + q * 0.5, cy + q), (cx - q * 0.8, cy + q * 0.6)], fill=CLAY, outline=OUTLINE, width=8)
    return f


def cut_c(A, t):
    """床: 0.9 秒に割れ、穴が広がる。1.2 秒に ↑。2.3 秒に頭の上の大きな葉へ跳びつく"""
    f = A.bg.copy()
    d = ImageDraw.Draw(f)
    g = 0.25 * ease(t, 0.8, 1.1) + 0.45 * ease(t, 1.4, 2.2) + 0.50 * ease(t, 2.3, 2.7)
    z = 0.92 + 0.10 * min(t, 0.9)
    if g > 0:
        c = CAM.at(0, 1.07)
        pts = []
        for i in range(16):
            a = i * math.pi / 8
            r = (1.0 if i % 2 else 0.74) * g
            pts.append((c[0] + 640 * r * math.cos(a), c[1] + 105 * r * math.sin(a)))
        d.polygon(pts, fill=DARK, outline=OUTLINE, width=12)
    hang = t >= 2.6
    dip = 70 * math.exp(-4 * (t - 2.6)) * math.cos(12 * (t - 2.6)) + 40 if hang else 0
    if t < 0.9:
        runner(A, f, t, 0, z)
    elif t < 2.3:
        if g > 0.3:                                                  # 残った足場
            x, y = CAM.at(0, z)
            d.polygon([(x - 130, y - 26), (x + 120, y - 30), (x + 150, y + 14), (x - 110, y + 24)], fill=FLOOR, outline=OUTLINE, width=8)
        stand(A, f, 6 * math.sin(t * 24), z, lean=5 * math.sin(t * 11), shadow=0)
    elif not hang:
        k = (t - 2.3) / 0.3
        stand(A, f, 0, z, "jump", up=190 * k, shadow=0)
    leaf = A.leaf.rotate(3 * math.sin(t * 3), Image.BICUBIC)
    if hang:
        s = A.pose["hang"]
        s = s.resize((int(s.width * 0.80), int(s.height * 0.80)), Image.LANCZOS)
        s = s.rotate(6 * math.sin((t - 2.6) * 6), Image.BICUBIC, expand=True)
        f.paste(s, (int(690 - s.width / 2), int(205 + dip)), s)
    f.paste(leaf, (690 - 330, int(-120 + dip)), leaf)
    return f


def cut_d(A, t):
    """花: 0.3 秒に右から大きな花がのびる。1.2 秒に ←。2.45 秒にかみつく。2.3 秒に左へ飛びのく"""
    f = A.bg.copy()
    e = ease(t, 2.25, 2.65)
    z = 0.95 + 0.05 * min(t, 2.3)
    hop = math.sin(math.pi * e)
    runner(A, f, t if t < 1.0 or t > 2.25 else 1.0, 60 - 420 * e, z, lean=-14 * hop, up=70 * hop)
    grow = ease(t, 0.2, 0.9)
    bite = ease(t, 2.35, 2.6)
    s = A.flower
    if bite > 0 and t > 2.55:                                        # 口を閉じる
        s = s.resize((s.width, int(s.height * (0.86 if t < 2.8 else 0.93))), Image.LANCZOS)
    bx, by = 1130, 1040
    turned(f, s, bx - s.width / 2, by - s.height + 900 * (1 - grow), 5 * math.sin(t * 5) * (1 - bite) - 9 * ease(t, 1.7, 2.3) * (1 - bite) + 34 * bite - 12 * ease(t, 2.8, 3.3), bx, by)
    return f


GATE = 1.75


def cut_e(A, t):
    """よろい戸: 0.3 秒から下りてくる。1.2 秒に ↓。2.3 秒に座ってすべりこみ、3.0 秒に閉まる"""
    f = A.exit.copy()
    z = 0.92 + 0.13 * min(t, 2.3) + (1.35 * (t - 2.3) if t > 2.3 else 0)
    up = 1010 - 440 * ease(t, 0.2, 2.2) - 570 * ease(t, 2.85, 3.02)

    def hero():
        if t < 2.3:
            runner(A, f, t, 0, z)
        else:
            s = A.sit
            CAM.put(f, s, 0, z, width=s.width, foot=s.height - 6)

    def shutter():
        d = ImageDraw.Draw(f)
        (x0, y0), (x1, y1) = CAM.at(-400, GATE, 1010), CAM.at(400, GATE, max(0, up))
        if y1 - y0 > 8:
            d.rectangle((x0, y0, x1, y1), fill=WOOD)
            y = y1 - 44
            while y > y0 + 10:
                d.line([(x0, y), (x1, y)], fill=BROWN, width=22)
                y -= 66
            d.line([(x0, y1), (x1, y1)], fill=OUTLINE, width=24)
    if z > GATE:
        hero(), shutter()
    else:
        shutter(), hero()
    return f


GROUND_Y = 880


def cut_miss(A, t):
    """つるに投げられ、落ち葉の山に頭から刺さって、足をばたばたさせる"""
    f = A.corner.copy()
    land = 1.05
    if t < 0.75:                                                     # 投げたつる
        k = ease(t, 0.0, 0.3)
        vine(f, (-60, 700), (120, 560 - 200 * k), (240 + 60 * k, 260 - 60 * k), (330 + 90 * k, 330 - 120 * k), leaves=3)
    if t < land:
        k = t / land
        s = A.fall.rotate(-190 * k, Image.BICUBIC, expand=True)
        x, y = 420 + 370 * k, 330 - 4 * 170 * k * (1 - k) + 400 * k * k
        s = s.crop((0, 0, s.width, max(1, min(s.height, int(GROUND_Y - 10 - y + s.height / 2)))))
        f.paste(s, (int(x - s.width / 2), int(y - A.fall.height / 2)), s)
    else:
        sq = 40 * math.exp(-5 * (t - land)) * math.cos(16 * (t - land))
        a = 9 * math.sin(t * 15) * (0.35 + 0.65 * (math.sin(t * 2.6) > -0.3))
        s = A.legs
        turned(f, s, 790 - s.width / 2, GROUND_Y - 70 - s.height + sq, a, 790, GROUND_Y - 70)
    d = ImageDraw.Draw(f)
    sq = 0.28 * math.exp(-5 * (t - land)) * math.cos(16 * (t - land)) if t > land else 0
    for x, w, h, col in ((600, 220, 170, CLAY), (980, 220, 175, WOOD), (790, 290, 125, (219, 109, 36))):
        w, h = w * (1 + 0.5 * sq), h * (1 - sq)
        d.chord((x - w, GROUND_Y - h, x + w, GROUND_Y + h), 180, 360, fill=col, outline=OUTLINE, width=10)
    for i, (x, y) in enumerate(((500, 60), (640, 90), (720, 30), (860, 85), (950, 50), (1090, 70), (580, 25), (1020, 20))):
        leaflet(d, x, GROUND_Y - y, 40, i, (WOOD, CLAY, (219, 109, 36))[(i + 1) % 3])
    if t > land:                                                     # 舞う葉
        for i in range(-3, 4):
            k = min(1.0, (t - land) / (1.1 + 0.12 * abs(i)))
            if k < 1:
                leaflet(d, 790 + i * 150 * k, GROUND_Y - 130 - 440 * 4 * k * (1 - k) * (0.6 + 0.12 * (i % 3)), 44, i + int(t * 8), CLAY if i % 2 else (219, 109, 36))
    return f


def leaflet(d, x, y, r, turn, col):
    a = turn * 0.9
    c, s = math.cos(a), math.sin(a)
    pts = [(x + (u * c - v * s) * r, y + (u * s + v * c) * r) for u, v in ((-1.2, 0), (-0.3, -0.7), (0.7, -0.5), (1.3, 0), (0.7, 0.5), (-0.3, 0.7))]
    d.polygon(pts, fill=col, outline=OUTLINE, width=8)


def corner() -> Image.Image:
    """失敗の背景。色は MSX の 1 色でぴったり出る値(36.4 の倍数)"""
    f = Image.new("RGB", (W, H), (36, 73, 146))
    d = ImageDraw.Draw(f)
    for x in (180, 620, 1060):
        d.rectangle((x, 0, x + 44, GROUND_Y), fill=(0, 73, 73))
    d.rectangle((0, 330, W, 374), fill=(0, 73, 73))
    d.rectangle((0, GROUND_Y - 10, W, H), fill=(0, 0, 73))
    return f


def exit_wall(bg) -> Image.Image:
    """出口の壁。戸口の向こうは夜の谷"""
    f = bg.copy()
    d = ImageDraw.Draw(f)
    d.rectangle((0, 0, W, CAM.at(0, GATE)[1]), fill=GREEN)
    d.rectangle((*CAM.at(-460, GATE, 1080), *CAM.at(460, GATE)), fill=WOOD, outline=OUTLINE, width=14)
    d.rectangle((*CAM.at(-400, GATE, 1010), *CAM.at(400, GATE)), fill=(0, 36, 109))
    d.polygon([CAM.at(-400, GATE), CAM.at(-400, GATE, 260), CAM.at(-120, GATE, 90), CAM.at(130, GATE, 150), CAM.at(400, GATE, 330), CAM.at(400, GATE)], fill=(0, 36, 73))
    for x in (-690, 690):
        d.rectangle((*CAM.at(x - 70, GATE, 900), *CAM.at(x + 70, GATE, 420)), fill=(36, 73, 146), outline=OUTLINE, width=12)
    d.line([(0, CAM.at(0, GATE)[1]), (W, CAM.at(0, GATE)[1])], fill=OUTLINE, width=16)
    return f


class Art:
    def __init__(self):
        self.bg, self.hero, self.fall, self.corner = background("s05_greenhouse.png"), Hero(), falling(), corner()
        self.bg = self.bg.point([min(255, int(v * 1.4)) for v in range(256)] * 3)
        self.exit = exit_wall(self.bg)
        self.shelf, self.flower = prop("shelf", 1.75), prop("flower", 2.0)
        leaf = prop("leaf", 2.1)
        px = leaf.load()
        for y in range(leaf.height):                                 # 葉は 1 色にそろえる
            for x in range(leaf.width):
                r, g, b, a = px[x, y]
                if a and g > 60 and g >= r:
                    px[x, y] = (*LEAF, a)
        self.leaf = leaf
        self.pose = {"jump": pose((400, 106, 712, 892), [(120, 60), (240, 0)]),
                     "hang": pose((852, 86, 1064, 914), [(106, 60), (106, 700), (106, 826)]),
                     "lamp": pose((1146, 100, 1496, 938), [(150, 837), (250, 837), (180, 20)])}
        im = Image.open(REF / "isari_sheet2.png")
        s = recolor(cutout(im, (434, 660, 712, 986), [(0, 0), (277, 0), (0, 325), (277, 325), (139, 2), (139, 323)]))
        self.sit = s.resize((int(s.width * 1.6), int(s.height * 1.6)), Image.LANCZOS)
        s = recolor(cutout(im, (1204, 806, 1424, 1014), [(0, 0), (219, 0), (0, 207), (219, 207), (110, 200), (5, 100), (214, 100)]))
        self.legs = s.transpose(Image.Transpose.FLIP_TOP_BOTTOM).resize((484, 458), Image.LANCZOS)


def sfx_a(s):
    s.steps(0.0, 1.8)
    s.add(0.6, 1.6, 0.4, 5, attack=0.8, decay=1.5)
    s.add(2.05, 0.25, 0.6, 10, 130)
    for t0 in (2.4, 2.7, 3.0, 3.3):
        s.add(t0, 0.15, 0.3, 4, 300, decay=3)
    s.add(3.6, 0.6, 0.5, 2, 880)
    s.add(3.8, 0.7, 0.35, 5, attack=0.3, decay=2)


def sfx_b(s):
    s.steps(0.0, 3.4)
    for i in range(7):                                               # 棚のがたつき
        s.add(0.5 + i * 0.25, 0.08, 0.35, 5, 260)
    s.add(2.2, 0.6, 0.35, 10, 90, attack=0.4, decay=1)
    s.add(2.82, 0.6, 0.95, 22, 65)
    for t0 in (2.85, 2.95, 3.08):                                    # 鉢の割れる音
        s.add(t0, 0.15, 0.4, 2, 1700)


def sfx_c(s):
    s.steps(0.0, 0.9)
    s.add(0.9, 0.35, 0.8, 12, 110)
    for t0 in (1.4, 1.7, 1.95, 2.35):
        s.add(t0, 0.3, 0.55, 16, 90)
    s.add(2.3, 0.3, 0.35, 3, attack=0.1)
    s.add(2.6, 0.5, 0.45, 5, 240, decay=3)


def sfx_d(s):
    s.steps(0.0, 1.0)
    s.add(0.2, 0.8, 0.45, 6, 120, attack=0.4, decay=1.5)
    for t0 in (1.2, 1.7):                                            # うなり声
        s.add(t0, 0.45, 0.45, 20, 75, attack=0.1, decay=1.5)
    s.add(2.3, 0.3, 0.4, 3, attack=0.1)
    s.add(2.56, 0.2, 1.0, 6, 190)


def sfx_e(s):
    s.steps(0.0, 2.3)
    for i in range(11):                                              # よろい戸の鎖
        s.add(0.25 + i * 0.18, 0.09, 0.32, 3, 520)
    s.add(2.3, 0.6, 0.5, 5, attack=0.08, decay=1.5)
    s.add(3.0, 0.2, 1.0, 20, 80)


def sfx_miss(s):
    s.add(0.0, 0.5, 0.5, 4, attack=0.15)
    s.add(0.3, 0.7, 0.35, 4, 700, attack=0.05, decay=2)
    s.add(1.05, 0.7, 0.8, 4, 80)
    for i in range(6):
        s.add(1.6 + i * 0.3, 0.14, 0.3, 4, decay=3)


if __name__ == "__main__":
    build(__doc__, Art, {"a": (cut_a, sfx_a, 4.6), "b": (cut_b, sfx_b, 3.4), "c": (cut_c, sfx_c, 3.4),
                         "d": (cut_d, sfx_d, 3.4), "e": (cut_e, sfx_e, 3.2), "miss": (cut_miss, sfx_miss, 3.5)},
          {"s05": "abcde", "s05_miss": ["miss"]})
