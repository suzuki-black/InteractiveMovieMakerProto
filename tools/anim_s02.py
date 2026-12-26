#!/usr/bin/env python3
"""シーン 2(屋根の上)の動画を作る。

    .venv/bin/python tools/anim_s02.py            games/main/clips/ に s02.mp4 と s02_miss.mp4 を作る

動きの時刻は games/main/game.toml の指示(2.5 ←・7.0 ボタン・11.5 →・16.0 ↓)に合わせてある。
"""
from __future__ import annotations

import math

from PIL import Image, ImageDraw

from anim_lib import HERO, H, OUTLINE, POSE, REF, STEP, W, Camera, Hero, background, build, cutout, ease, pose, falling, upset

CAM = Camera(682, 484, 520)
BRICK, STONE, WOOD = (182, 109, 73), (120, 124, 140), (168, 98, 46)
WHITE, RED, BLUE = (225, 225, 230), (185, 40, 40), (110, 150, 185)


def block(d, pivot, w, h, deg, s, fill):
    """pivot(左下)で立つ w×h の板を deg 度だけ左へ倒した四角"""
    a = math.radians(deg)
    ux, uy, vx, vy = math.cos(a), -math.sin(a), -math.sin(a), -math.cos(a)
    q = lambda x, y: (pivot[0] + (ux * x + vx * y) * s, pivot[1] + (uy * x + vy * y) * s)
    d.polygon([q(0, 0), q(w, 0), q(w, h), q(0, h)], fill=fill)
    d.line([q(0, 0), q(w, 0), q(w, h), q(0, h), q(0, 0), q(w, 0)], fill=OUTLINE, width=max(4, int(10 * s)), joint="curve")


def runner(A, f, t, x, z, step=None, **kw):
    CAM.put(f, A.hero.draw(t * STEP if step is None else step, kw.pop("lean", 0)), x, z, **HERO, **kw)


def stand(A, f, name, x, z, **kw):
    s = A.pose[name]
    CAM.put(f, s, x, z, width=s.width * POSE, foot=s.height - 6, **kw)


def cut_a(A, t):
    """煙突: 2.5 秒に ←。右の煙突が左へ倒れ、3.7 秒から左へよける。空を大きな影が横切る"""
    f = A.bg.copy()
    if 0.3 < t < 2.0:
        x = 1500 - 1900 * (t - 0.3) / 1.7
        wing = 1 - 0.25 * abs(math.sin(t * 5))
        s = A.shadow.resize((620, int(230 * wing)))
        f.paste(s, (int(x - 310), 190 - s.height // 2), s)
    d = ImageDraw.Draw(f)
    base = CAM.at(430, 1.28)
    deg = 3 * math.sin(t * 22) * ease(t, 1.7, 2.3) if t < 2.9 else 84 * min(1.0, (t - 2.9) / 1.0) ** 2
    if t < 3.9:
        block(d, base, 170, 560, deg, 1 / 1.28, BRICK)
        a = math.radians(deg)
        top = (base[0] - math.sin(a) * 545 / 1.28 - 18 * math.cos(a), base[1] - math.cos(a) * 545 / 1.28 + 18 * math.sin(a))
        block(d, top, 206, 70, deg, 1 / 1.28, STONE)
    else:                                                            # 砕けて転がる
        k = t - 3.9
        for i, (x0, vx, up, col) in enumerate(((330, 60, 200, BRICK), (180, -40, 320, BRICK), (40, 50, 260, STONE), (-70, -60, 180, BRICK), (420, 120, 120, STONE))):
            h = max(0.0, up * 4 * k * (0.6 - k) / 0.36) if k < 0.6 else 0
            block(d, CAM.at(x0 + vx * min(k, 0.7), 1.28, h), 120, 90, (i * 40 + 200 * min(k, 0.6)) % 90, 1 / 1.28, col)
    e = ease(t, 3.55, 4.0)
    hop = math.sin(math.pi * e)
    runner(A, f, t, 110 - 460 * e, 0.92 + 0.06 * t, lean=-13 * hop, up=60 * hop)
    if 3.9 <= t < 4.35:                                              # 土けむり
        r = 60 + 130 * (t - 3.9)
        d = ImageDraw.Draw(f)
        for x in (-60, 120, 300):
            px, py = CAM.at(x, 1.2, 30)
            d.ellipse((px - r, py - r * 0.6, px + r, py + r * 0.6), fill=(170, 172, 186))
    return f


def bird(d, x, y, s, flap):
    w = 0.9 * math.sin(flap)
    d.polygon([(x, y - 10 * s), (x - 60 * s, y - (20 + 60 * w) * s), (x - 118 * s, y - 40 * w * s), (x - 50 * s, y + 14 * s), (x, y + 26 * s),
               (x + 50 * s, y + 14 * s), (x + 118 * s, y - 40 * w * s), (x + 60 * s, y - (20 + 60 * w) * s)], fill=WHITE, outline=OUTLINE)
    d.ellipse((x - 20 * s, y - 24 * s, x + 20 * s, y + 34 * s), fill=WHITE, outline=OUTLINE, width=max(2, int(5 * s)))
    d.polygon([(x - 8 * s, y - 8 * s), (x + 8 * s, y - 8 * s), (x, y + 10 * s)], fill=(214, 110, 40))


BIRDS = ((-0.9, 0.5, 0.0), (0.7, 0.8, 0.1), (-0.3, 1.0, 0.25), (1.2, 0.35, 0.3), (0.15, 0.3, 0.4), (-1.3, 0.9, 0.45), (0.45, 1.3, 0.6))


def cut_b(A, t):
    """鳥: 1.4 秒から群れが正面に来る。2.0 秒にボタン。3.25 秒に手灯りで左右に分かれる"""
    f = A.bg.copy()
    stop = 3.15
    z = 0.92 + 0.07 * min(t, stop)
    if t < stop:
        runner(A, f, t, 0, z)
    else:
        stand(A, f, "lamp", 30, z)
    d = ImageDraw.Draw(f)
    if 3.25 <= t < 3.7:                                              # 手灯りの光
        r = 330 if t < 3.4 else 190
        cx, cy = 905, 270
        for k in range(12):
            a = k * math.pi / 6
            d.polygon([(cx + math.cos(a - 0.12) * r * 0.5, cy + math.sin(a - 0.12) * r * 0.5), (cx + math.cos(a) * r, cy + math.sin(a) * r),
                       (cx + math.cos(a + 0.12) * r * 0.5, cy + math.sin(a + 0.12) * r * 0.5)], fill=WHITE)
        d.ellipse((cx - r * 0.5, cy - r * 0.5, cx + r * 0.5, cy + r * 0.5), fill=WHITE)
    for i, (bx, by, late) in enumerate(BIRDS):
        k = (t - 1.2 - late * 0.4) / 2.3
        if k <= 0:
            continue
        s = 0.34 + 0.80 * min(k, 0.85) ** 1.5
        x, y = CAM.vx + bx * 330 * (0.25 + s), 300 - 170 * (by - 0.5) * (0.3 + s)
        if t > 3.3:                                                  # 散る
            m = t - 3.3
            x += (1 if bx > 0 else -1) * (900 * m + 900 * m * m)
            y -= 260 * m
            s *= 1 + 0.5 * m
        if -200 < x < W + 200:
            bird(d, x, y, s, t * 16 + i)
    return f


def laundry(d):
    """左の綱に干した洗濯物(止まっている)"""
    d.line([CAM.at(-560, 0.9, 760), CAM.at(-560, 2.4, 760)], fill=OUTLINE, width=8)
    for z, w, col in ((1.02, 0.18, WHITE), (1.32, 0.24, RED), (1.75, 0.35, BLUE)):
        d.polygon([CAM.at(-560, z, 760), CAM.at(-560, z + w, 760), CAM.at(-560, z + w, 380), CAM.at(-560, z, 380)], fill=col, outline=OUTLINE, width=6)


ROPE_X, ROPE_UP = 330, 850


def cut_c(A, t):
    """屋根の切れ目: 2.0 秒に →。3.2 秒から右の綱へ飛びつき、向こうの屋根へすべっていく"""
    f = A.bg.copy()
    d = ImageDraw.Draw(f)
    far, near = 2.5, 1.32
    ya, yb = CAM.at(0, near)[1], CAM.at(0, far)[1]
    d.polygon([(0, ya + 40), (CAM.at(-600, near)[0], ya), (CAM.at(600, near)[0], ya), (W, ya + 40), (W, yb + 60), (CAM.at(600, far)[0], yb), (CAM.at(-600, far)[0], yb), (0, yb + 60)], fill=(4, 8, 30))
    d.line([(0, ya + 40), (CAM.at(-600, near)[0], ya), (CAM.at(600, near)[0], ya), (W, ya + 40)], fill=STONE, width=16)
    laundry(d)
    d.line([CAM.at(ROPE_X, 2.7), CAM.at(ROPE_X, 2.7, ROPE_UP + 60)], fill=WOOD, width=18)
    d.line([CAM.at(ROPE_X, 0.72, ROPE_UP), CAM.at(ROPE_X, 2.7, ROPE_UP)], fill=(190, 160, 120), width=12)
    z0 = 0.92 + 0.07 * 3.2
    if t < 3.2:
        runner(A, f, t, 0, 0.92 + 0.07 * t)
    elif t < 3.6:
        k = (t - 3.2) / 0.4
        s = A.pose["jump"]
        CAM.put(f, s, ROPE_X * k, z0 + 0.08 * k, s.width * POSE, s.height - 6, up=90 * k + 70 * math.sin(math.pi * k), shadow=0.3 if k < 0.6 else 0)
    else:
        z = z0 + 0.08 + 1.1 * ((t - 3.6) / 0.9) ** 1.3
        s = A.pose["hang"]
        CAM.put(f, s, ROPE_X, z, s.width * POSE, s.height, up=ROPE_UP - (s.height - 34) * POSE, shadow=0)
    return f


def cut_d(A, t):
    """看板: 風で回った看板が 3.5 秒に顔の高さを横切る。2.0 秒に ↓。3.15 秒からしゃがむ"""
    f = A.bg.copy()
    if t < 1.4:
        phi = 6 * math.sin(t * 6)
    elif t < 2.8:
        phi = 12 + 24 * ease(t, 1.4, 2.2) + 5 * math.sin(t * 9)
    else:
        phi = 38 + 150 * ((t - 2.8) / 1.2) ** 1.6
    a = math.radians(phi)
    px, pz, up, arm = 640, 1.2, 640, 640
    sx, sz = px - arm * math.sin(a), pz + 0.52 * math.cos(a)

    def sign(d):
        for u in (up + 60, up - 60):
            d.line([CAM.at(px, pz, u), CAM.at(sx, sz, u)], fill=OUTLINE, width=14)
        w = 170 * (0.35 + 0.65 * abs(math.sin(a)))
        c = [CAM.at(sx - w, sz, up + 110), CAM.at(sx + w, sz, up + 110), CAM.at(sx + w, sz, up - 110), CAM.at(sx - w, sz, up - 110)]
        d.polygon(c, fill=RED, outline=OUTLINE, width=12)
        cx, cy = CAM.at(sx, sz, up)
        q = w / sz * 0.62                                            # 魚の印
        d.ellipse((cx - q, cy - 40, cx + q * 0.5, cy + 40), fill=WHITE)
        d.polygon([(cx + q * 0.3, cy), (cx + q, cy - 38), (cx + q, cy + 38)], fill=WHITE)
    z = 0.92 + 0.07 * min(t, 3.15)
    d = ImageDraw.Draw(f)
    d.line([CAM.at(px, pz), CAM.at(px, pz, up + 130)], fill=WOOD, width=34)
    if sz > z:
        sign(d)
    if t < 3.15:
        runner(A, f, t, 0, z)
    elif t < 3.25:
        runner(A, f, t, 0, z, step=0.25)
    else:
        stand(A, f, "crouch", 0, z)
    if sz <= z:
        sign(ImageDraw.Draw(f))
    return f


GROUND_Y = 880


def cut_miss(A, t):
    """屋根をすべり落ち、洗濯物の山に埋まって、頭に靴下をのせて顔を出す"""
    f = A.yard.copy()
    land = 1.05
    if t < land:
        k = t / land
        s = A.fall.rotate(25 * math.sin(t * 9), Image.BICUBIC, expand=True)
        x, y = (300 + 330 * k / 0.45, 190 + 200 * k / 0.45) if k < 0.45 else (630 + 90 * (k - 0.45) / 0.55, 390 + 400 * ((k - 0.45) / 0.55) ** 1.6)
        f.paste(s, (int(x - s.width / 2), int(y - s.height / 2)), s)
    d = ImageDraw.Draw(f)
    sq = 0.28 * math.exp(-5 * (t - land)) * math.cos(16 * (t - land)) if t > land else 0
    if t > 1.7:                                                      # 顔を出す
        g = A.face.rotate(3 * math.sin(t * 7), Image.BICUBIC)
        y = int(GROUND_Y - 20 + 420 * (1 - ease(t, 1.7, 2.1)) + 8 * math.sin(t * 5))
        g = g.crop((0, 0, g.width, min(g.height, GROUND_Y - 10 - y + g.height)))    # 地面より下は隠す
        f.paste(g, (720 - 396, y - A.face.height), g)
        d = ImageDraw.Draw(f)
    for x, w, h, col in ((560, 200, 190, BLUE), (880, 210, 180, WHITE), (640, 190, 130, RED), (800, 200, 140, BLUE), (720, 230, 110, WHITE)):
        h = h * (1 - sq)
        w = w * (1 + 0.5 * sq)
        d.chord((x - w, GROUND_Y - h, x + w, GROUND_Y + h), 180, 360, fill=col, outline=OUTLINE, width=10)
    if land <= t < land + 0.9:                                       # 舞い上がる布
        k = (t - land) / 0.9
        for i, col in ((-2, WHITE), (-1, RED), (1, BLUE), (2, WHITE)):
            x, y = 720 + i * 190 * k, GROUND_Y - 150 - 420 * 4 * k * (1 - k) * (0.7 + 0.15 * abs(i))
            q = 58
            d.polygon([(x - q, y - 20 + 14 * i), (x, y - q), (x + q, y + 10), (x + 10, y + q)], fill=col, outline=OUTLINE)
    return f


def sock(d):
    """頭の上に乗った、赤と白のしまの靴下(履き口が左、かかとで曲がって、つま先が右下へ垂れる)"""
    leg, foot = [(250, 296), (520, 268)], [(520, 268), (590, 440)]
    for w, col in ((112, OUTLINE), (88, RED)):
        g = 12 if col == OUTLINE else 0
        d.line([(leg[0][0] - g, leg[0][1] + g * 0.1), leg[1]], fill=col, width=w)
        d.line(foot, fill=col, width=w)
        for x, y in foot:
            d.ellipse((x - w / 2, y - w / 2, x + w / 2, y + w / 2), fill=col)
    for x in (300, 390):                                             # しま
        y = 296 - (x - 250) * 28 / 270
        d.line([(x, y), (x + 42, y - 4)], fill=WHITE, width=88)
    d.line([(546, 332), (562, 371)], fill=WHITE, width=88)


def yard() -> Image.Image:
    """失敗の背景。色は MSX の 1 色でぴったり出る値(36.4 の倍数)"""
    f = Image.new("RGB", (W, H), (36, 73, 146))
    d = ImageDraw.Draw(f)
    d.polygon([(0, 60), (640, 420), (640, 480), (0, 480)], fill=(0, 73, 109))
    d.rectangle((0, 470, 560, H), fill=(0, 0, 73))
    d.rectangle((180, 600, 330, 760), fill=(219, 109, 36), outline=OUTLINE, width=12)
    d.rectangle((0, GROUND_Y - 10, W, H), fill=(0, 0, 73))
    return f


class Art:
    def __init__(self):
        self.fall = falling()
        self.bg, self.hero, self.yard = background("s02_roof.png"), Hero(), yard()
        self.pose = {"crouch": pose((28, 512, 348, 938)), "jump": pose((400, 106, 712, 892), [(120, 60), (240, 0)]),
                     "hang": pose((852, 86, 1064, 914), [(106, 60), (106, 700), (106, 826)]),
                     "lamp": pose((1146, 100, 1496, 938), [(150, 837), (250, 837), (180, 20)])}
        h = cutout(Image.open(REF / "horoba.png"), (20, 5, 740, 317), [(0, 0), (719, 0), (0, 311), (719, 311), (360, 5), (360, 305), (5, 120), (715, 120)])
        self.shadow = Image.new("RGBA", h.size, (4, 8, 30, 255))
        self.shadow.putalpha(h.getchannel("A"))
        self.face = upset()
        sock(ImageDraw.Draw(self.face))


def sfx_a(s):
    s.steps(0.0, 5.0)
    s.add(0.4, 1.4, 0.35, 30, 48, attack=0.5, decay=2)               # 影の羽音
    for i in range(6):
        s.add(1.8 + i * 0.18, 0.12, 0.25, 6, 260)
    s.add(3.0, 0.9, 0.35, 10, 90, attack=0.6, decay=1)
    s.add(3.88, 0.8, 0.95, 28, 55)
    s.add(4.1, 0.3, 0.4, 10, 130)


def sfx_b(s):
    s.steps(0.0, 3.15)
    for i in range(18):                                              # 羽ばたき
        s.add(1.4 + i * 0.14, 0.12, 0.10 + 0.3 * min(1, i / 12), 5, attack=0.03, decay=3)
    for t0 in (1.7, 2.3, 2.7, 3.4, 3.7):
        s.add(t0, 0.18, 0.22, 2, 1500, decay=3)
    s.add(3.25, 0.7, 0.5, 2, 880)


def sfx_c(s):
    s.steps(0.0, 3.2)
    s.add(3.2, 0.4, 0.4, 3, attack=0.15)
    s.add(3.6, 0.2, 0.5, 10, 140)
    s.add(3.65, 0.85, 0.4, 3, 520, attack=0.1, decay=1.5)


def sfx_d(s):
    s.steps(0.0, 3.15)
    for t0 in (0.5, 1.4, 1.9, 2.4):                                  # きしみ
        s.add(t0, 0.35, 0.28, 3, 620, attack=0.1, decay=3)
    s.add(2.9, 1.0, 0.6, 6, attack=0.55, decay=1.5)


def sfx_miss(s):
    s.add(0.0, 0.5, 0.4, 8, 150, decay=1)
    s.add(0.45, 0.6, 0.35, 4, 700, attack=0.05, decay=2)
    s.add(1.05, 0.5, 0.9, 40, 70)
    s.add(1.15, 0.6, 0.35, 4, attack=0.1)
    s.add(1.9, 0.3, 0.4, 6, 340)


if __name__ == "__main__":
    build(__doc__, Art, {"a": (cut_a, sfx_a, 5.0), "b": (cut_b, sfx_b, 4.5), "c": (cut_c, sfx_c, 4.5),
                         "d": (cut_d, sfx_d, 4.0), "miss": (cut_miss, sfx_miss, 3.5)},
          {"s02": "abcd", "s02_miss": ["miss"]})
