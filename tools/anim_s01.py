#!/usr/bin/env python3
"""シーン 1 の動画を、見本の絵(games/main/ref)を部品に分けて動かして作る。

    .venv/bin/python tools/anim_s01.py            games/main/clips/ に s01.mp4 と s01_miss.mp4 を作る
    .venv/bin/python tools/anim_s01.py --fps 60   コマ数を変える(既定は台本と同じ 20)

カメラは止めたまま、人物と物だけを坂の奥へ動かす。背景が変わらないので容量が小さい。
動きの時刻は games/main/game.toml の指示(2.5・7.0・11.5・16.0 秒)に合わせてある。
効果音もここで合成する(外の素材は使わない)。
"""
from __future__ import annotations

import math

from PIL import Image, ImageDraw

from anim_lib import HERO, H, OUTLINE, STEP, W, Camera, Hero, background, box, build, ease, shade, falling, upset

CAM = Camera(590, 704, 300)


def barrel(phase: float) -> Image.Image:
    """横向きに転がる樽(奥へ転がるので、板の線が下から上へ動いて見える)"""
    w, h = 520, 380
    c = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(c)
    half = lambda x: (h / 2 - 8) * (1 - 0.22 * ((x - w / 2) / (w / 2)) ** 2)
    xs = range(10, w - 9, 10)
    body = [(x, h / 2 - half(x)) for x in xs] + [(x, h / 2 + half(x)) for x in reversed(xs)]
    d.polygon(body, fill=(168, 98, 46))
    for k in range(12):
        a = phase + k * math.tau / 12
        if math.cos(a) > 0:
            d.line([(x, h / 2 + half(x) * math.sin(a)) for x in xs], fill=(92, 50, 26), width=7)
    for x in (70, 180, 340, 450):
        d.rectangle((x - 15, h / 2 - half(x), x + 15, h / 2 + half(x)), fill=(120, 124, 140), outline=OUTLINE, width=5)
    d.line(body + body[:2], fill=OUTLINE, width=12, joint="curve")
    return c


def net(f, k: float):
    """道いっぱいに広がる漁の網。k: 右から左へ引き出された割合"""
    d = ImageDraw.Draw(f)
    n, m, z0, z1 = 12, 3, 1.24, 1.52
    pt = lambda i, j: (CAM.vx + (680 - 1300 * k * i / n) / (z0 + (z1 - z0) * j / m), CAM.vy + CAM.ground / (z0 + (z1 - z0) * j / m))
    d.polygon([pt(0, 0), pt(n, 0), pt(n, m), pt(0, m)], fill=(40, 92, 96))
    for i in range(n + 1):
        d.line([pt(i, 0), pt(i, m)], fill=(190, 205, 190), width=9)
    for j in range(m + 1):
        d.line([pt(0, j), pt(n, j)], fill=(190, 205, 190), width=9)
    for i in range(0, n + 1, 2):
        x, y = pt(i, 0)
        d.ellipse((x - 17, y - 17, x + 17, y + 17), fill=(214, 110, 40), outline=OUTLINE, width=4)


def light(dark, lit, cx, cy, r):
    """手灯りの丸い明かりの中だけ明るい絵にする(2 段)"""
    f = dark.copy()
    for rr, src in ((r, Image.blend(dark, lit, 0.5)), (r * 0.72, lit)):
        m = Image.new("L", f.size, 0)
        ImageDraw.Draw(m).ellipse((cx - rr, cy - rr * 0.8, cx + rr, cy + rr * 0.8), fill=255)
        f.paste(src, (0, 0), m)
    return f


def stairs(bg) -> Image.Image:
    """すぐ前から下へ続く階段"""
    f = bg.copy()
    d = ImageDraw.Draw(f)
    edges = [1.20 * 1.36 ** i for i in range(5)]
    for i, (a, b) in enumerate(zip(edges, edges[1:])):
        ya, yb = CAM.vy + CAM.ground / a, CAM.vy + CAM.ground / b
        q = lambda x, z, y: (CAM.vx + x / z, y)
        mid = ya + (yb - ya) * 0.55
        d.polygon([q(-440, a, ya), q(440, a, ya), q(440, b, yb), q(-440, b, yb)], fill=(150, 146, 170))
        d.polygon([q(-440, a, ya), q(440, a, ya), q(440, a, mid), q(-440, a, mid)], fill=(44, 44, 78))
    return f


def cart() -> Image.Image:
    """横から見た荷車(左へ進む)"""
    c = Image.new("RGBA", (760, 520), (0, 0, 0, 0))
    d = ImageDraw.Draw(c)
    wood, dark = (176, 104, 48), (104, 58, 30)
    d.line((20, 300, 190, 330), fill=OUTLINE, width=34)
    d.line((24, 301, 190, 330), fill=wood, width=18)
    for x, y, w, h, col in ((220, 60, 200, 170, (150, 60, 50)), (440, 100, 220, 130, (110, 140, 170))):
        d.rectangle((x, y, x + w, y + h), fill=col, outline=OUTLINE, width=10)
    d.rectangle((170, 225, 720, 360), fill=wood, outline=OUTLINE, width=12)
    d.line((176, 292, 714, 292), fill=dark, width=10)
    return c


def cart_at(roll: float) -> Image.Image:
    c = cart()
    d = ImageDraw.Draw(c)
    cx, cy, r = 450, 380, 125
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(120, 72, 40), outline=OUTLINE, width=12)
    d.ellipse((cx - r + 30, cy - r + 30, cx + r - 30, cy + r - 30), fill=(40, 44, 70), outline=OUTLINE, width=8)
    for k in range(3):
        a = roll + k * math.pi / 3
        dx, dy = math.cos(a) * (r - 24), math.sin(a) * (r - 24)
        d.line((cx - dx, cy - dy, cx + dx, cy + dy), fill=(176, 104, 48), width=20)
    d.ellipse((cx - 26, cy - 26, cx + 26, cy + 26), fill=(176, 104, 48), outline=OUTLINE, width=8)
    return c


def cut_a(A, t):
    """樽: 2.5 秒に → が出る。3.75 秒から右へよけ、樽は左を通り過ぎる"""
    f = A.bg.copy()
    e = ease(t, 3.65, 4.15)
    hop = math.sin(math.pi * e)
    items = [(0.92 + 0.07 * t, A.hero.draw(t * STEP, 13 * hop), -130 + 430 * e, HERO | dict(up=60 * hop))]
    if t > 1.85:
        items.append((0.52 + 0.28 * (t - 1.9), barrel(-t * 9), -240, dict(width=400, foot=372)))
    for z, s, x, kw in sorted(items, key=lambda i: -i[0]):
        CAM.put(f, s, x, z, **kw)
    return f


def cut_b(A, t):
    """網: 1.3 秒から網が道に広がる。2.0 秒に ↑。3.25 秒から跳び越す"""
    f = A.bg.copy()
    if t > 1.3:
        net(f, ease(t, 1.3, 1.9))
    j = min(1.0, max(0.0, (t - 3.2) / 0.75))
    hop = math.sin(math.pi * j)
    z = 0.92 + 0.07 * min(t, 3.2) + 0.50 * j + 0.10 * max(0.0, t - 3.95)
    CAM.put(f, A.hero.draw(t * STEP if j in (0.0, 1.0) else 0.75), 0, z, **HERO, up=300 * hop)
    return f


def cut_c(A, t):
    """暗闇: 1.5 秒に街灯が消える。2.0 秒にボタン。3.25 秒に手灯りが光り、階段が見える"""
    z = 0.92 + 0.10 * min(t, 1.8) + 0.13 * max(0.0, t - 3.6)
    step = t * STEP if t < 1.8 else (t - 3.6) * 2 if t > 3.6 else None
    hero = A.hero.draw(step)
    if t < 1.5:
        f = A.bg.copy()
    elif t < 3.25:
        f, hero = A.dark.copy(), shade(hero, 0.30)
    elif t < 3.36:
        f = Image.new("RGB", (W, H), (236, 236, 244))
    else:
        f = A.lit
    CAM.put(f := f.copy(), hero, 0, z, **HERO)
    return f


def cut_d(A, t):
    """荷車: 1.4 秒に右の路地から出てくる。2.0 秒に ←。3.25 秒から左へよける"""
    f = A.dim.copy()
    e = ease(t, 3.15, 3.65)
    hop = math.sin(math.pi * e)
    x = 860 - 700 * min(1.0, max(0.0, (t - 1.3) / 2.5)) ** 0.8
    CAM.put(f, cart_at(x / 60), x, 1.32, 620, 505, shadow=0.42)
    CAM.put(f, A.hero.draw(t * STEP if t < 3.15 else 0.75 if t < 3.65 else None, -13 * hop), 40 - 400 * e, 0.92 + 0.06 * min(t, 3.7), **HERO, up=60 * hop)
    return f


SEA = 640


def harbor() -> Image.Image:
    """失敗の背景。色は MSX の 1 色でぴったり出る値(36.4 の倍数)にして、2 枚の差のちらつきを無くす"""
    f = Image.new("RGB", (W, H), (36, 73, 146))
    d = ImageDraw.Draw(f)
    d.ellipse((1080, 90, 1200, 210), fill=(219, 219, 219))
    d.polygon([(700, SEA), (860, 520), (1100, 480), (W, 560), (W, SEA)], fill=(0, 0, 73))
    d.polygon([(1000, 490), (1012, 330), (1052, 330), (1064, 490)], fill=(0, 0, 73))       # 明かりの消えた灯台
    d.rectangle((1004, 296, 1060, 330), fill=(0, 0, 73))
    d.rectangle((0, SEA, W, H), fill=(0, 109, 146))
    d.polygon([(0, 400), (330, 470), (330, H), (0, H)], fill=(73, 73, 73))
    d.polygon([(0, 400), (330, 470), (330, 510), (0, 440)], fill=(219, 219, 219))
    return f


def cut_miss(A, t):
    """樽と一緒に海へ落ち、頭に箱をのせて浮かぶ"""
    f = A.harbor.copy()
    fall = lambda t0, x1, h: ((t - t0) / 0.95, x1, h)
    back, front = [], []
    for t0, x1, h, spin in ((0.0, 980, 330, 7), (0.45, 480, 260, -6)):
        k, x1, h = fall(t0, x1, h)
        if 0 <= k < 1:
            back.append((barrel(t * spin).resize((230, 168)).rotate(-t * 200, expand=True), 200 + (x1 - 200) * k, 420 - 4 * h * k * (1 - k) + 280 * k * k))
    k = (t - 0.2) / 0.95
    if 0 <= k < 1:
        s = A.fall.rotate(25 * math.sin(t * 9), Image.BICUBIC, expand=True)
        back.append((s, 200 + 530 * k, 330 - 4 * 110 * k * (1 - k) + 330 * k * k))
    for s, x, y in back:
        f.paste(s, (int(x - s.width / 2), int(y - s.height / 2)), s)
    bob = lambda p: 12 * math.sin(t * 3.4 + p)
    if t > 1.5:                                                       # 浮かび上がる
        up = ease(t, 1.7, 2.2)
        g = A.face.rotate(3 * math.sin(t * 7), Image.BICUBIC)
        y = int(SEA + 130 + 330 * (1 - up) + bob(0))
        f.paste(g, (730 - 396, y - g.height), g)
        front = [(980, 1.0, 1.5), (480, 2.2, 1.9)]
        for x, p, t0 in front:
            b = barrel(0.4 + 0.1 * math.sin(t * 2 + p)).resize((250, 183), Image.LANCZOS)
            f.paste(b, (x - 125, int(SEA + 130 + 200 * (1 - ease(t, t0, t0 + 0.4)) + bob(p) - 110)), b)
    d = ImageDraw.Draw(f)
    if t > 1.0:                                                       # 手前の海面と波
        top = SEA + 95
        d.polygon([(330, H), (330, top)] + [(x, top + 9 * math.sin(x / 48 + t * 3)) for x in range(330, W + 20, 20)] + [(W, H)], fill=(0, 109, 146))
    for x, t0 in ((980, 0.95), (730, 1.15), (480, 1.4)):               # 水しぶき
        k = (t - t0) / 0.55
        if 0 <= k < 1:
            for i in range(-3, 4):
                px, py = x + i * 70 * (0.4 + k), SEA + 90 - (300 - 50 * abs(i)) * 4 * k * (1 - k) * 0.9
                q = 34 * (1 - 0.6 * k)
                d.ellipse((px - q, py - q * 1.5, px + q, py + q * 1.5), fill=(219, 219, 219))
    return f


class Art:
    def __init__(self):
        self.fall = falling()
        self.bg, self.hero = background("s01_street.png"), Hero()
        self.dark, self.dim = shade(self.bg, 0.22), None
        self.lit = light(self.dark, stairs(self.bg), CAM.vx, 860, 640)
        self.dim = light(shade(self.bg, 0.45), self.bg, CAM.vx + 40, 860, 760)
        self.harbor = harbor()
        self.face = upset()
        self.face.paste(box().resize((252, 193), Image.LANCZOS), (270, 104))


def sfx_a(s):
    s.steps(0.0, 5.0)
    for i in range(21):                                           # 樽の転がる音
        s.add(1.9 + i * 0.15, 0.2, 0.42 * (1 - i / 30), 40, 62, decay=3)
    s.add(3.7, 0.25, 0.3, 4, attack=0.1)


def sfx_b(s):
    s.steps(0.0, 3.2), s.steps(4.0, 4.5)
    s.add(1.3, 0.6, 0.4, 5, attack=0.25, decay=2)
    s.add(3.2, 0.4, 0.4, 3, attack=0.15)
    s.add(3.95, 0.2, 0.6, 25, 80)


def sfx_c(s):
    s.steps(0.0, 1.8), s.steps(3.6, 4.5, 0.5)
    s.add(1.5, 0.7, 0.6, 20, 170, decay=3)
    s.add(3.25, 0.7, 0.5, 2, 880, decay=5)


def sfx_d(s):
    s.steps(0.0, 3.2)
    for i in range(16):                                           # 車輪
        s.add(1.3 + i * 0.15, 0.16, 0.34, 18, 120 + 25 * (i % 2), decay=3)
    s.add(3.15, 0.3, 0.3, 4, attack=0.12)
    s.add(3.8, 0.35, 0.7, 30, 70)


def sfx_miss(s):
    s.add(0.1, 0.9, 0.35, 6, 700, attack=0.05, decay=2)
    for t0 in (0.95, 1.15, 1.4):
        s.add(t0, 0.8, 0.75, 5, attack=0.01, decay=4)
    s.add(2.2, 0.35, 0.45, 8, 300, decay=4)


if __name__ == "__main__":
    build(__doc__, Art, {"a": (cut_a, sfx_a, 5.0), "b": (cut_b, sfx_b, 4.5), "c": (cut_c, sfx_c, 4.5),
                         "d": (cut_d, sfx_d, 4.0), "miss": (cut_miss, sfx_miss, 3.5)},
          {"s01": "abcd", "s01_miss": ["miss"]})
