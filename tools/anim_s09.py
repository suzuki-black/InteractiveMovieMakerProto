#!/usr/bin/env python3
"""シーン 9(灯台のらせん階段)の動画を作る。

    .venv/bin/python tools/anim_s09.py            games/main/clips/ に s09.mp4 と s09_miss.mp4 を作る

動きの時刻は games/main/game.toml の指示(2.5 ↓・5.2 →・7.9 ボタン・10.6 ←・13.3 ↑・16.0 →)に合わせてある。
壁と階段は動かさず(最後のカットだけ壁が下へ流れる)、羽・石・歯車・鎖・イサリだけを動かす。
"""
from __future__ import annotations

import math

import numpy as np
from PIL import Image, ImageDraw

from anim_s06 import snap
from anim_lib import H, OUTLINE, POSE, REF, STEP, W, Hero, background, build, cutout, ease, falling, flash, pose, prop, recolor, upset

WING, WING_D = (146, 146, 146), (109, 109, 146)
STONE, SHADE, DARK = (109, 146, 182), (73, 109, 146), (0, 0, 36)
IRON, IRON_D, GLOW = (182, 109, 73), (109, 73, 36), (255, 255, 219)
PATH = ((985, 668, 0.66), (850, 675, 0.58), (755, 700, 0.51), (680, 735, 0.45))      # 段の (高さ, 中央, 人の大きさ)


def on_stairs(u):
    """段の番号 u(0〜3)の、足元の x・y・大きさ"""
    i = min(2, int(u))
    a, b, k = PATH[i], PATH[i + 1], u - i
    y, x, s = (p + (q - p) * k for p, q in zip(a, b))
    return x, y, s


def put(f, s, x, y, k, foot):
    s = s.resize((max(1, int(s.width * k)), max(1, int(s.height * k))), Image.LANCZOS)
    f.paste(s, (int(x - s.width / 2), int(y - foot * k)), s)


def hero(A, f, x, y, size, step=None, who=None, lean=0.0):
    """step: 走りの歩数(None = 立つ)。who: ポーズの名前"""
    if who:
        s = A.pose[who]
        put(f, s, x, y, POSE * size, s.height - 6)
    else:
        put(f, A.hero.draw(step, lean), x, y, 0.8 * size, 1038)


def cut_a(A, t):
    """窓の羽: 1.3 秒から窓に羽先がのぞき、2.5 秒に ↓。3.75 秒に頭の高さをなぎ払う"""
    f = A.bg.copy()
    x, y, k = on_stairs(ease(t, 0.0, 1.9))
    low = t >= 3.45
    run = t < 1.75
    sweep = ease(t, 3.55, 3.85) * (1 - ease(t, 4.0, 4.3))

    def draw_wing():
        if t > 1.2:
            s, edge = A.long, 98
            tip = edge + 150 * ease(t, 1.2, 1.6) + 26 * math.sin(t * 7) * (1 - sweep) + 885 * sweep
            cut = max(0, int(s.width - (tip - edge)))                # 窓の外の分は見えない
            f.paste(s.crop((cut, 0, s.width, s.height)), (int(tip) - s.width + cut, 246), s.crop((cut, 0, s.width, s.height)))
    if low:
        hero(A, f, x, y, k, who="crouch")
    draw_wing()
    if not low:
        hero(A, f, x, y, k, step=t * STEP if run else None)
    return f


HOLE = [(60, 1023), (60, 975), (178, 960), (178, 858), (290, 842), (290, 755), (398, 742), (398, 675), (640, 675), (610, 760), (655, 850), (620, 950), (660, 1023)]
CHUNKS = ((150, 990, 120), (270, 900, 110), (380, 960, 120), (400, 800, 100), (520, 880, 120), (560, 990, 110), (540, 730, 90))


def cut_b(A, t):
    """崩れる段: 0.2 秒からひびが走り、0.9 秒に →。1.9 秒に右へ跳び、2.0 秒に左の段が落ちる"""
    f = A.bg.copy()
    d = ImageDraw.Draw(f)
    fall = t - 1.98
    if fall > 0:
        d.polygon(HOLE, fill=DARK, outline=OUTLINE, width=14)
        for i, (x, y, r) in enumerate(CHUNKS):
            yy = y + 1500 * fall * fall + 60 * fall * (i % 3)
            if yy < H + r:
                a = fall * (3 if i % 2 else -3)
                d.polygon([(x + r * 0.75 * math.cos(a + j * math.pi / 2 + 0.7), yy + r * 0.6 * math.sin(a + j * math.pi / 2 + 0.7)) for j in range(4)], fill=STONE, outline=OUTLINE, width=12)
    else:
        g = ease(t, 0.15, 1.2)
        if g > 0:                                                    # 右端のひび
            n = max(2, int(5 * g) + 1)
            d.line(HOLE[8:8 + n], fill=OUTLINE, width=24, joint="curve")
            for p in ([(250, 1023), (300, 930), (260, 850)], [(440, 940), (400, 850), (450, 750)]):
                if g > 0.6:
                    d.line(p, fill=OUTLINE, width=20, joint="curve")
        for i in range(4):                                           # こぼれる小石
            k = (t * 1.6 + i * 0.27) % 1
            if t > 0.3:
                x, y = 160 + i * 130, 960 - i * 70 + 200 * k * k
                d.ellipse((x - 16, y - 16, x + 16, y + 16), fill=STONE, outline=OUTLINE, width=6)
    e = ease(t, 1.85, 2.2)
    x, y = 500 + 380 * e, 945 - 150 * math.sin(math.pi * e)
    shake = 7 * math.sin(t * 50) * (0.4 < t < 1.85)
    hero(A, f, x + shake, y, 0.63, who="jump" if 0.05 < e < 0.95 else None)
    return f


def cut_c(A, t):
    """羽の壁: 0.1 秒から左右の羽が閉じて階段をふさぐ。0.9 秒にボタン。1.95 秒に手灯りで開いて引っこむ"""
    f = A.dim.copy()
    k = ease(t, 0.0, 0.55)
    away = ease(t, 2.05, 2.6)
    off = 900 * (1 - k) + 950 * away + 22 * math.sin(t * 6)
    s = A.pair
    f.paste(s[0], (int(-60 - off), int(20 + 26 * math.sin(t * 6))), s[0])
    f.paste(s[1], (int(W + 60 - s[1].width + off), int(-10 - 26 * math.sin(t * 6))), s[1])
    lamp = t >= 1.9
    hero(A, f, 668, 985, 0.66, who="lamp" if lamp else None)
    if 1.95 <= t < 2.45:
        flash(ImageDraw.Draw(f), 668 + (309 - 175) * POSE * 0.66, 985 - 702 * POSE * 0.66, 170 if t < 2.15 else 100, fill=GLOW)
    return f


def gear(f, x, y, r, a):
    d = ImageDraw.Draw(f)
    n, p = 8, []
    for i in range(n):
        for da, m in ((-0.26, 0.78), (-0.17, 1.0), (0.17, 1.0), (0.26, 0.78)):
            b = a + i * 2 * math.pi / n + da
            p.append((x + r * m * math.cos(b), y + r * m * math.sin(b)))
    d.polygon(p, fill=IRON, outline=OUTLINE, width=max(9, int(r * 0.09)))
    d.ellipse((x - r * 0.5, y - r * 0.5, x + r * 0.5, y + r * 0.5), fill=IRON_D)
    d.ellipse((x - r * 0.2, y - r * 0.2, x + r * 0.2, y + r * 0.2), fill=OUTLINE)


def cut_d(A, t):
    """歯車: 0.2 秒に右の上から現れ、段をはねて落ちてくる。0.9 秒に ←。2.15 秒に、よけた横を過ぎる"""
    f = A.bg.copy()
    e = ease(t, 1.8, 2.15)
    k = max(0.0, (t - 0.15) / 2.0)
    hop = abs(math.sin(k * math.pi * 3.5))
    x = 960 - 130 * min(1, k) + 40 * max(0, k - 1)
    y = 330 + 500 * k ** 1.4 - 100 * hop * (0.4 + k)
    r = 60 + 135 * k
    man = lambda: hero(A, f, 790 - 400 * e, 945, 0.63, lean=-14 * math.sin(math.pi * e))
    if k < 0.93:
        if k > 0:
            gear(f, x, y, r, -t * 7)
        man()
    else:
        man()
        gear(f, x, y + 900 * max(0, k - 0.98), r, -t * 7)
    return f


def chain(d, x, y0, y1, off=0.0):
    """縦の鎖。off: 送り"""
    y = y0 - 70 + off % 70
    while y < y1:
        if y > y0 - 80 and y1 - y > 45:
            d.rounded_rectangle((x - 20, y, x + 20, min(y1, y + 62)), 18, outline=OUTLINE, width=24)
            d.rounded_rectangle((x - 16, y + 4, x + 16, min(y1, y + 58)), 14, outline=WING, width=11)
        y += 70


GRIP = 0.60 * 1.17


def hang(A, f, x, y, i=0):
    """鎖につかまる。y: 手の高さ"""
    s = A.climb[i]
    s = s.resize((int(s.width * GRIP), int(s.height * GRIP)), Image.LANCZOS)
    f.paste(s, (int(x - s.width / 2), int(y)), s)


def cut_e(A, t):
    """切れた階段: 頭の上に重りの鎖。0.9 秒に ↑。1.95 秒に跳びつき、2.2 秒から上へ運ばれる"""
    f = A.shaft.copy()
    d = ImageDraw.Draw(f)
    up = 700 * max(0.0, t - 2.2) ** 1.3 * 1.6
    cx = 700 + 12 * math.sin(t * 3.2) * (t < 2.0)
    chain(d, cx, -10, 300 - up)
    if t < 2.2 or up < 400:                                          # 鎖の先の輪
        y = 300 - up
        d.ellipse((cx - 48, y - 12, cx + 48, y + 84), outline=OUTLINE, width=36)
        d.ellipse((cx - 40, y - 4, cx + 40, y + 76), outline=IRON, width=20)
    w = -260 + up                                                    # 代わりに下りてくる重り
    if w > -200:
        chain(d, 300, -10, w)
        d.rectangle((230, w, 370, w + 200), fill=IRON, outline=OUTLINE, width=16)
    f.paste(A.ledge, (0, 0), A.ledge)
    j = ease(t, 1.9, 2.15)
    if j < 0.05:
        hero(A, f, 700, 905, 0.60)
    elif j < 0.98:
        hero(A, f, 700, 905 - 200 * j, 0.60, who="jump")
    else:
        hang(A, f, cx, 320 - up)
    return f


def cut_f(A, t):
    """最上階: 鎖で上がり、右の床が下りてくる。0.9 秒に →。1.95 秒に床へ飛び移る"""
    rise = 330 * min(t, 1.95) + 330 * 0.12 * ease(t, 1.95, 2.3)
    f = A.wall_at(rise)
    d = ImageDraw.Draw(f)
    y = 90 + rise                                                    # 床の高さ
    d.rectangle((900, y - 430, W + 20, y), fill=SHADE, outline=OUTLINE, width=16)        # 奥の部屋
    d.rounded_rectangle((1060, y - 330, 1230, y + 60), 80, fill=(0, 73, 146), outline=OUTLINE, width=16)
    d.rectangle((880, y, W + 20, y + 90), fill=STONE, outline=OUTLINE, width=16)
    j = ease(t, 1.92, 2.35)
    go = 0.0 if t < 1.95 else 500 * (t - 1.95)
    cx = 560 + 16 * math.sin(t * 3)
    chain(d, cx, -10, H + 80, -go)
    if j <= 0:
        hang(A, f, cx, 330 + 8 * math.sin(t * 5))
    elif j < 0.97:
        hero(A, f, 560 + 470 * j, 770 + (y + 30 - 770) * j - 170 * math.sin(math.pi * j), 0.60, who="jump")
    else:
        hero(A, f, 1030, y + 30, 0.60)
    return f


def cut_miss(A, t):
    """塔の底: 帆布の山へ落ちて埋まり、布をかぶって顔を出す"""
    f = A.floor.copy()
    d = ImageDraw.Draw(f)
    land = 0.8
    sq = math.exp(-(t - land) * 5) * math.cos((t - land) * 16) if t > land else 0.0      # 山のはずみ
    c = A.cloth
    back = c.resize((int(c.width * (1 + 0.10 * sq)), int(c.height * (1 - 0.28 * sq))), Image.LANCZOS)
    hide = lambda im, y: im.crop((0, 0, im.width, max(1, min(im.height, 900 - y))))         # 山の下へはみ出さない
    if t < land:
        s = A.fall.rotate(200 * t, Image.BICUBIC, expand=True)
        s = s.resize((int(s.width * 0.85), int(s.height * 0.85)), Image.LANCZOS)
        y = int(-480 + 1000 * (t / land) ** 1.6)
        s = hide(s, y)
        f.paste(s, (690 - s.width // 2, y), s)
    if t > 1.65:
        g = A.face.rotate(4 * math.sin(t * 6), Image.BICUBIC)
        y = int(690 + 420 * (1 - ease(t, 1.7, 2.05)) + 8 * math.sin(t * 4))
        y -= g.height
        g = hide(g, y)
        f.paste(g, (690 - 396, y), g)
    f.paste(back, (690 - back.width // 2, 1000 - back.height), back)
    k = (t - land) / 0.7
    if 0 <= k < 1:                                                   # 舞うほこり
        for i in range(-3, 4):
            x, y = 690 + i * 120 * (0.6 + k), 600 - (220 - 40 * abs(i)) * k
            r = 60 * (1 - k)
            d.ellipse((x - r, y - r, x + r, y + r), fill=(182, 182, 182))
    return f


def shaft_wall(rise=0.0):
    """塔の内側の、丸い壁。rise: 上がった高さ"""
    f = Image.new("RGB", (W, H), (36, 73, 109))
    d = ImageDraw.Draw(f)
    d.rectangle((0, 0, 150, H), fill=(0, 36, 73))
    d.rectangle((W - 150, 0, W, H), fill=(0, 36, 73))
    y = -400 + rise % 340
    while y < H + 100:                                               # 石の段の目地
        d.line([(x, y + 150 * (1 - ((x - W / 2) / (W / 2)) ** 2)) for x in range(0, W + 62, 62)], fill=OUTLINE, width=20, joint="curve")
        y += 340
    return f


def ledge():
    """途中で切れた階段の端"""
    s = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(s)
    d.polygon([(330, 880), (1010, 880), (1060, 925), (1000, 950), (1040, 1000), (1000, 1040), (240, 1040), (280, 940)], fill=STONE, outline=OUTLINE, width=16)
    d.polygon([(300, 965), (1010, 965), (1034, 1000), (1000, 1040), (250, 1040)], fill=SHADE)
    return s


def tower_floor():
    f = shaft_wall(120)
    d = ImageDraw.Draw(f)
    d.ellipse((-160, 800, W + 160, 1400), fill=STONE, outline=OUTLINE, width=16)
    return f


def wings():
    """ホロバの絵から切り出した羽。横へ長い羽(右が先)と、2 枚ひと組の羽(左から・右から)"""
    cols = [WING, WING_D, OUTLINE]
    im = Image.open(REF / "horoba.png")
    a = cutout(im, (262, 322, 684, 468), [(421, 0), (421, 145), (0, 145), (300, 0), (421, 80), (200, 2), (330, 60)])
    b = cutout(im, (442, 8, 738, 324), [(295, 0), (0, 0), (0, 315), (295, 315), (295, 160), (0, 230), (150, 312)])
    a, b = (snap(s.resize((int(s.width * k), int(s.height * k)), Image.LANCZOS), cols) for s, k in ((a, 2.5), (b, 2.7)))
    return a, (b, b.transpose(Image.Transpose.FLIP_LEFT_RIGHT))


def stairs():
    """階段の背景。MSX の色でぴったり出る青だけにする(まだらを防ぐ)。明るい絵と、暗い絵"""
    a = np.asarray(background("s09_stairs.png")).astype(int) * 1.35
    lit = np.array([OUTLINE, (36, 73, 109), (73, 109, 146), (109, 146, 182), (0, 73, 146)])
    dark = np.array([(0, 0, 0), (0, 0, 36), (0, 36, 73), (36, 73, 109), (0, 0, 109)])
    near = np.array([(12, 28, 44), (46, 68, 88), (80, 104, 126), (108, 128, 150), (0, 62, 130)])      # 元の絵での色
    i = ((a[:, :, None, :] - near) ** 2).sum(-1).argmin(-1)
    return [Image.fromarray(c[i].astype(np.uint8)) for c in (lit, dark)]


class Art:
    def __init__(self):
        self.bg, self.dim = stairs()
        self.long, self.pair = wings()
        self.hero, self.fall = Hero(), falling()
        self.pose = {"crouch": pose((28, 512, 348, 938)), "jump": pose((400, 106, 712, 892), [(120, 60), (240, 0)]),
                     "lamp": pose((1146, 100, 1496, 938), [(150, 837), (250, 837), (180, 20)])}
        c = cutout(Image.open(REF / "isari_sheet2.png"), (136, 502, 300, 1004), [(0, 0), (163, 0), (0, 501), (163, 501), (82, 20), (150, 450), (4, 300)])
        c = recolor(c).resize((203, 622), Image.LANCZOS)
        self.climb = [c, c.transpose(Image.Transpose.FLIP_LEFT_RIGHT)]
        self.shaft, self.ledge, self.wall_at, self.floor = shaft_wall(), ledge(), shaft_wall, tower_floor()
        self.cloth = prop("cloth", 1.9)
        g = self.cloth.convert("L").point(lambda v: 0 if v < 70 else 109 if v < 150 else 146 if v < 185 else 182)
        self.cloth = Image.merge("RGBA", (g, g, g, self.cloth.getchannel("A")))
        self.face = upset()                                          # 頭に布をかぶる
        d = ImageDraw.Draw(self.face)
        p = [(230, 440), (250, 330), (300, 262), (396, 232), (500, 262), (545, 330), (570, 450), (512, 420), (480, 352), (396, 330), (312, 352), (280, 420)]
        d.polygon(p, fill=WING)
        d.line(p + p[:2], fill=OUTLINE, width=14, joint="curve")
        d.line([(396, 236), (392, 328)], fill=WING_D, width=12)


def sfx_a(s):
    s.steps(0.0, 1.75)
    for t0 in (1.3, 2.0, 2.7):
        s.add(t0, 0.4, 0.35, 6, attack=0.12, decay=2)
    s.add(3.5, 0.6, 1.0, 4, attack=0.25, decay=1.5)


def sfx_b(s):
    for t0 in (0.2, 0.5, 0.8, 1.1, 1.4, 1.65):
        s.add(t0, 0.12, 0.45, 5, 180)
    s.add(1.98, 0.7, 1.0, 14, 60, attack=0.02, decay=2)
    s.add(2.2, 0.12, 0.5, 10, 95)


def sfx_c(s):
    for t0 in (0.05, 0.55, 1.05, 1.55):
        s.add(t0, 0.45, 0.55, 6, attack=0.15, decay=2)
    s.add(1.95, 0.6, 0.6, 2, 880)
    s.add(2.1, 0.5, 0.8, 4, attack=0.1, decay=2)


def sfx_d(s):
    for i in range(4):                                               # 段に当たる音
        s.add(0.15 + 2.0 * i / 3.5, 0.3, 0.5 + 0.12 * i, 3, 330 - 40 * i)
    s.add(2.2, 0.4, 0.8, 8, 120, decay=2)


def sfx_e(s):
    for t0 in (0.2, 0.9, 1.6):
        s.add(t0, 0.15, 0.25, 2, 700)
    s.add(2.12, 0.2, 0.7, 2, 520)
    for i in range(5):
        s.add(2.2 + i * 0.09, 0.08, 0.5, 3, 420)


def sfx_f(s):
    for i in range(16):
        s.add(i * 0.12, 0.08, 0.4, 3, 420)
    s.add(1.95, 0.3, 0.4, 3, attack=0.1, decay=2)
    s.add(2.35, 0.15, 0.7, 10, 95)


def sfx_miss(s):
    s.add(0.0, 0.8, 0.5, 2, 700, attack=0.3, decay=0.5)
    s.add(0.8, 0.5, 1.0, 14, 70, decay=2)
    s.add(1.72, 0.3, 0.6, 5, attack=0.05, decay=2)
    s.add(2.1, 0.2, 0.5, 3, 300)


if __name__ == "__main__":
    build(__doc__, Art, {"a": (cut_a, sfx_a, 4.3), "b": (cut_b, sfx_b, 2.7), "c": (cut_c, sfx_c, 2.7), "d": (cut_d, sfx_d, 2.7),
                         "e": (cut_e, sfx_e, 2.7), "f": (cut_f, sfx_f, 2.9), "miss": (cut_miss, sfx_miss, 3.5)},
          {"s09": "abcdef", "s09_miss": ["miss"]})
