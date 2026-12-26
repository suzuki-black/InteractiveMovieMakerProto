#!/usr/bin/env python3
"""シーンの外の動画(オープニング・タイトル・導入・ゲームオーバー)を作る。

    .venv/bin/python tools/anim_story.py          games/main/clips/ に op・title・intro・gameover の mp4 を作る

題字は線で描き、「PUSH SPACE」などの英字は msxvideo/font.py の字を使う(外のフォントは使わない)。
曲は tools/theme.py。
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

import theme
from anim_lib import BEACON_TURN, H, OUTLINE, REF, STEP, W, Hero, beacon, build, cutout, ease, prop, recast
from anim_s06 import horoba

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from msxvideo import font  # noqa: E402

GLOW, LIT, LIT_D = (255, 255, 219), (255, 146, 73), (182, 109, 73)
SHADOW, WHITE, FOAM = (0, 0, 36), (219, 219, 219), (73, 146, 182)
CELL = W / 128                                           # ずらし表示の 1 升


def put(f, s, x, y, k, foot):
    s = s.resize((max(1, int(s.width * k)), max(1, int(s.height * k))), Image.LANCZOS)
    f.paste(s, (int(x - s.width / 2), int(y - foot * k)), s)


def text(f, t, y, unit=1, fill=WHITE):
    """中央に英字を書く。y: 上から何升目か(偶数にすると、ブロックにそろってくっきりする)"""
    m = font.mask(t)
    m = Image.fromarray((m * 255).astype(np.uint8)).resize((round(m.shape[1] * unit * CELL), round(m.shape[0] * unit * CELL)), Image.NEAREST)
    x = round((64 - font.mask(t).shape[1] * unit / 2) / 2) * 2
    f.paste(fill, (round(x * CELL), round(y * CELL)), m)


# ---- 絵の部品 ----
def street():
    """港の坂道。明かりの無い絵と、全部ついた絵(夕方・夜)"""
    keys = [(48, 63, 99), (9, 40, 96), (63, 75, 110), (25, 41, 76), (10, 28, 59), (79, 80, 106), (7, 16, 29), (39, 38, 50),
            (98, 83, 94), (71, 54, 55), (118, 84, 73), (198, 112, 62), (160, 98, 68), (240, 149, 67)]
    dusk = [(73, 73, 109), (146, 73, 109), (109, 109, 146), (36, 36, 73), (73, 36, 73), (109, 109, 146), OUTLINE, (36, 36, 36)]
    night = [(36, 36, 73), (0, 0, 73), (36, 73, 109), (0, 36, 73), SHADOW, (36, 73, 109), (0, 0, 0), OUTLINE]
    on = [None, (109, 73, 73), LIT_D, LIT, LIT_D, GLOW]
    off = [None, (36, 36, 36), (36, 36, 73), (36, 36, 73), (36, 36, 73), (36, 36, 73)]
    out = []
    for base in (dusk, night):
        for lamp in (off, on):
            out.append(Image.fromarray(recast("s01_street.png", dict(zip(keys, base + [base[2]] + lamp[1:])))))
    return out


LAMPS = [(1250, 0, W, 330), (250, 440, 330, 640), (840, 500, 910, 660), (430, 560, 500, 660), (740, 590, 800, 720), (510, 640, 580, 720),
         (940, 330, 1130, 560), (0, 200, 250, 900)]         # 明かりのまとまり(つく順)


def cape(light):
    """嵐の前の海と灯台。light = 明るい夕方か、暗い夜か"""
    keys = [(13, 38, 62), (9, 74, 97), (26, 57, 90), (18, 36, 54), (13, 28, 44), (46, 64, 82), (72, 88, 105), (32, 49, 66)]
    a = [(73, 73, 146), (0, 73, 109), (109, 73, 146), OUTLINE, OUTLINE, (73, 73, 109), (182, 182, 219), (73, 73, 109)]
    b = [(0, 0, 73), (0, 36, 73), (0, 36, 109), SHADOW, SHADOW, SHADOW, (36, 73, 109), SHADOW]
    return Image.fromarray(recast("s08_sea.png", dict(zip(keys, a if light else b))))


def rock_mask():
    """灯台と岩の形"""
    m = Image.new("L", (W, H), 0)
    ImageDraw.Draw(m).polygon([(262, 745), (430, 610), (560, 560), (625, 565), (648, 428), (640, 400), (726, 400), (720, 428), (736, 530), (822, 535), (830, 570), (900, 580), (1235, 745)], fill=255)
    return m


LAMP = (683, 372)                                        # 灯台の灯の位置


def shadow():
    """ホロバの影(羽を広げた形だけ)"""
    s = horoba(306)[0]
    a = s.getchannel("A")
    f = Image.new("RGBA", s.size, (*SHADOW, 255))
    f.putalpha(a)
    return f


def shop():
    keys = [(140, 92, 62), (111, 73, 49), (57, 42, 32), (70, 50, 38), (96, 64, 44), (81, 56, 40), (40, 30, 24), (2, 56, 102), (3, 44, 77), (119, 96, 77)]
    to = [(182, 109, 73), (146, 109, 73), (36, 36, 36), (73, 36, 36), (109, 73, 36), (109, 73, 36), OUTLINE, (0, 73, 146), (0, 36, 109), (219, 182, 146)]
    return Image.fromarray(recast("workshop.png", dict(zip(keys, to))))


def master():
    """親方: 立つ・左を指さす・両手を上げて笑う"""
    im = Image.open(REF / "props_s08_s10.png")
    out = []
    for b in ((22, 40, 350, 496), (352, 40, 752, 496), (766, 40, 1124, 496)):
        w, h = b[2] - b[0], b[3] - b[1]
        out.append(cutout(im, b, [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1), (0, h // 2), (w - 1, h // 2), (w // 2, h - 2)]))
    return out


def logo():
    """題字「岬の灯」。横 1000 くらい。線で描く"""
    s = Image.new("RGBA", (1080, 330), (0, 0, 0, 0))

    def strokes(d, col, w):
        def ln(*p, fill=None):
            d.line(p, fill=fill or col, width=w, joint="curve")
            for x, y in p:
                d.ellipse((x - w / 2, y - w / 2, x + w / 2, y + w / 2), fill=fill or col)
        ln((70, 60), (70, 230)); ln((25, 120), (25, 230), (115, 230), (115, 120))                      # 山
        ln((165, 60), (165, 180), (305, 180), (305, 60), (165, 60)); ln((165, 120), (305, 120)); ln((235, 60), (235, 285))   # 甲
        arc = [(540 + 100 * math.cos(math.radians(a)), 170 + 92 * math.sin(math.radians(a))) for a in range(-90, -331, -12)]
        ln((540, 78), (525, 160), (480, 235), (445, 200), *[p for p in arc[::-1] if p[0] < 445])       # の(左の輪)
        right = [(545 + 105 * math.cos(math.radians(a)), 170 + 95 * math.sin(math.radians(a))) for a in range(-180, 71, 10)]
        ln(*right)
        fire = col if col != WHITE else LIT
        ln((800, 60), (800, 150), (740, 280), fill=fire); ln((800, 165), (855, 275), fill=fire)         # 火
        ln((740, 110), (752, 165), fill=fire); ln((862, 100), (842, 160), fill=fire)
        ln((890, 80), (1045, 80)); ln((970, 80), (970, 280), (925, 262))                                # 丁
    d = ImageDraw.Draw(s)
    strokes(d, (*OUTLINE, 255), 62)
    strokes(d, WHITE, 32)
    return s


# ---- オープニング ----
def cut_op_a(A, t):
    """夕方の坂道。明かりがひとつずつともる。人影がふたつ、家へ帰る"""
    f = A.dusk[0].copy()
    for i, b in enumerate(LAMPS):
        if t > 1.0 + 0.5 * i:
            f.paste(A.dusk[1].crop(b), b[:2])
    for x0, z0, h in ((640, 0.0, 1.0), (760, 0.6, 0.9)):
        k = 0.95 - 0.10 * (t + z0)                                   # 奥へ小さくなる
        s = A.folk
        put(f, s, 682 + (x0 - 682) * k * 2.2, 700 + 260 * k + 6 * abs(math.sin(t * 6 + z0 * 5)), 0.95 * k * h, s.height)
    return f


DIM, DUSK = ((182, 219, 219), (73, 109, 146)), ((219, 219, 255), (146, 146, 182))


def beams(A, f, deg, cols):
    """灯台と、背中合わせの 2 本の光。奥へ向く光は灯台の後ろ、手前へ向く光は前に重なる。
    光がこちらを向く一瞬だけ、レンズ全体が強く光って見える(遠くの船が見る「閃光」)"""
    pair = sorted((deg % 360, (deg + 180) % 360), key=lambda a: math.sin(math.radians(a)))
    beacon(f, LAMP, pair[0], 741, 1600, 20000, 17, 500, cols)
    tower(A, f)
    beacon(f, LAMP, pair[1], 741, 1600, 20000, 17, 500, cols)
    off = abs(pair[1] - 90)
    r = 30 + 60 * math.exp(-(off / 7) ** 2)
    ImageDraw.Draw(f).ellipse((LAMP[0] - r, LAMP[1] - r, LAMP[0] + r, LAMP[1] + r), fill=GLOW)


def tower(A, f):
    """光の前に灯台と岩を描き直す"""
    f.paste(A.rock, (0, 0), A.rock)


def cut_op_b(A, t):
    """回る灯台の光に導かれて、船が沖を行く"""
    f = A.cape[0].copy()
    beams(A, f, 30 + 360 * t / BEACON_TURN, DUSK)
    s = A.ship
    x = 180 + 60 * t
    f.paste(s, (int(x - s.width / 2), int(806 - s.height + 6 * math.sin(t * 3))), s)
    d = ImageDraw.Draw(f)
    d.line([(x - 150, 808), (x + 150, 808)], fill=WHITE, width=16)
    for i in range(4):
        y, w = 850 + 45 * i, 90 + 20 * i
        cx = (200 + 370 * i + 50 * math.sin(t * 1.3 + i)) % W
        d.line([(cx - w, y), (cx + w, y)], fill=FOAM, width=14)
    return f


def cut_op_c(A, t):
    """大きな影が灯台をおおう。3.0 秒に灯がまたたき、3.6 秒に消える"""
    on = t < 2.9 or (t < 3.6 and int(t * 10) % 3 == 0)
    f = A.cape[1].copy()
    if on:
        beams(A, f, 120 + 360 * t / BEACON_TURN, DIM)                # 前のカットの続きの角度
    else:
        tower(A, f)
    k = ease(t, 0.8, 3.4)
    flap = (1.0, 0.86, 0.72, 0.86)[int(t * 6) % 4]
    s = A.shadow
    z = 0.55 + 1.35 * k
    s = s.resize((int(s.width * z), int(s.height * z * flap)), Image.NEAREST)
    f.paste(s, (int(1750 - 1068 * k - s.width / 2), int(330 - 40 * k - s.height * 0.42)), s)
    if t > 3.9:                                                      # 影の中に目がひらく
        r = 40 * ease(t, 3.9, 4.1) * (0.05 if 4.5 < t < 4.6 else 1)
        d = ImageDraw.Draw(f)
        for x in (612, 742):
            d.ellipse((x - 28, 290 - r, x + 28, 290 + r), fill=GLOW)
    return f


def cut_op_d(A, t):
    """坂道の明かりが、奥から手前へ順に消えて、真っ暗になる"""
    f = A.night[1].copy()
    order = [LAMPS[i] for i in (4, 5, 3, 2, 1, 0, 6, 7)]
    for i, b in enumerate(order):
        if t > 0.7 + 0.28 * i:
            f.paste(A.night[0].crop(b), b[:2])
    s = A.shadow
    x = -900 + 1300 * t
    s2 = s.resize((int(s.width * 1.3), int(s.height * 1.3 * (0.8 + 0.2 * math.sin(t * 9)))), Image.NEAREST)
    f.paste(s2, (int(x - s2.width / 2), -140), s2)
    if t > 3.1:
        return Image.new("RGB", (W, H))
    return f


# ---- タイトル(8 秒でひとまわり。動きは全部、8 秒の約数の周期) ----
def cut_title(A, t):
    f = A.title.copy()
    d = ImageDraw.Draw(f)
    p = 2 * math.pi * t / 8
    for i in range(5):
        y, w = 850 + 34 * i, 70 + 22 * i
        cx = 560 + 190 * i % 700 + 40 * math.sin(p * 2 + i)
        d.line([(cx - w, y), (cx + w, y)], fill=(36, 73, 109), width=14)
    f.paste(A.cliff, (0, 0), A.cliff)
    a = 14 * math.sin(p * 4)
    hx, hy, k = 300, 900, 0.62
    lx, ly = hx + 78 + 1.3 * a, hy - 235
    r = 78 + 8 * math.sin(p * 6)
    d.ellipse((lx - r, ly - r + 45, lx + r, ly + r + 45), fill=LIT_D)
    c = A.hero.stand
    put(f, c, hx, hy, 0.8 * k * 1.25, c.height - 6)
    l = A.lamp.rotate(a, Image.BICUBIC, expand=True)
    put(f, l, lx, ly - 40, 0.75, 0)
    f.paste(A.logo, ((W - A.logo.width) // 2, 40), A.logo)
    if t % 1.0 < 0.7:
        text(f, "PUSH SPACE", 84)
    return f


# ---- 導入 ----
WIN = (296, 263, 545, 553)
DOOR = (670, 300, 905, 735)


def tiny_ship(A, f, t):
    s = A.tiny
    x = 330 + 16 * t
    w = f.crop(WIN)
    w.paste(s, (int(x - WIN[0]), 455 - WIN[1] - s.height + int(4 * math.sin(t * 4))), s)
    f.paste(w, WIN[:2])
    ImageDraw.Draw(f).line([((WIN[0] + WIN[2]) // 2, WIN[1]), ((WIN[0] + WIN[2]) // 2, WIN[3])], fill=OUTLINE, width=16)


def cut_in_a(A, t):
    """工房。1.2 秒に親方が窓の外の船を指さす。イサリがふり向く"""
    f = A.shop.copy()
    tiny_ship(A, f, t)
    point = t >= 1.2
    m = A.master[1 if point else 0]
    hop = 26 * abs(math.sin((t - 1.2) * 9)) if 1.2 < t < 2.2 else 0
    put(f, m, 1010 - (30 if point else 0), 985 - hop, 1.42, m.height - 4)
    put(f, A.hero.draw(None), 640 - 40 * ease(t, 1.8, 2.4), 1000, 0.62, 1038)
    return f


def cut_in_b(A, t):
    """窓の外: 灯の消えた灯台と岩場へ、船が進んでいく"""
    f = A.cape[1].copy()
    tower(A, f)
    s = A.ship
    x = 130 + 55 * t
    f.paste(s, (int(x - s.width / 2), int(806 - s.height + 8 * math.sin(t * 4))), s)
    d = ImageDraw.Draw(f)
    d.line([(x - 150, 808), (x + 150, 808)], fill=WHITE, width=16)
    for i in range(3):                                               # 岩に砕ける波
        r = 44 + 12 * math.sin(t * 5 + i * 2)
        d.ellipse((480 + 90 * i - r, 744 - r * 0.6, 480 + 90 * i + r, 744 + r * 0.6), fill=WHITE)
    return f


def cut_in_c(A, t):
    """箱に灯の芯を入れる。1.6 秒に入り、2.3 秒にふたが閉まる"""
    f = Image.new("RGB", (W, H), (109, 73, 36))
    d = ImageDraw.Draw(f)
    d.rectangle((0, 640, W, H), fill=(182, 109, 73), outline=OUTLINE, width=16)
    y = 640 - 470 * (1 - ease(t, 0.4, 1.6))
    blue, blue_d = (73, 146, 182), (36, 73, 109)
    lid = ease(t, 2.05, 2.3)
    d.polygon([(420, 520), (944, 520), (944 + 40 * (1 - lid), 520 - 230 * (1 - lid)), (420 - 40 * (1 - lid), 520 - 230 * (1 - lid))], fill=blue_d, outline=OUTLINE, width=16)
    d.rectangle((420, 500, 944, 570), fill=OUTLINE)
    if t < 2.2:
        s = A.core
        if t > 1.2:
            r = 210 + 20 * math.sin(t * 20)
            d.ellipse((682 - r, y - 150 - r, 682 + r, y - 150 + r), fill=LIT_D)
        f.paste(s, (682 - s.width // 2, int(y - s.height + 90)), s)
    d.rounded_rectangle((400, 540, 964, 920), 30, fill=blue, outline=OUTLINE, width=18)
    for x in (520, 844):                                             # 革のベルト
        d.rectangle((x - 34, 540, x + 34, 910), fill=LIT_D, outline=OUTLINE, width=10)
    if lid > 0.9:
        d.rounded_rectangle((388, 470, 976, 590), 30, fill=blue, outline=OUTLINE, width=18)
        for x in (520, 844):
            d.rectangle((x - 34, 480, x + 34, 660), fill=LIT_D, outline=OUTLINE, width=10)
            d.rectangle((x - 44, 640, x + 44, 700), fill=GLOW, outline=OUTLINE, width=10)
    return f


def cut_in_d(A, t):
    """扉へ走り、0.9 秒に扉が開き、夜の町へ出ていく。親方が両手を上げて送る"""
    f = A.shop.copy()
    tiny_ship(A, f, 0)
    o = ease(t, 0.9, 1.3)
    d = ImageDraw.Draw(f)
    if o > 0:
        d.rectangle(DOOR, fill=(0, 0, 73))
        d.rectangle((DOOR[0], 560, DOOR[2], DOOR[3]), fill=(36, 73, 109))
        for x, y in ((730, 360), (800, 420), (860, 340)):
            d.ellipse((x - 9, y - 9, x + 9, y + 9), fill=WHITE)
        w = (DOOR[2] - DOOR[0]) * (1 - 0.8 * o)
        d.polygon([(DOOR[2] - w, DOOR[1] - 0), (DOOR[2], DOOR[1]), (DOOR[2], DOOR[3]), (DOOR[2] - w, DOOR[3] + 40 * o)], fill=(73, 36, 36), outline=OUTLINE, width=12)
    k = ease(t, 0.1, 2.7)
    if t < 2.9:
        size = 0.62 - 0.36 * k
        if t > 2.3:                                                  # 扉の外は、わくの中だけに見える
            g = f.copy()
            put(g, A.hero.draw(t * STEP), 600 + 175 * k, 1000 - 270 * k, size, 1038)
            f.paste(g.crop((DOOR[0], DOOR[1], DOOR[2] - 50, H)), DOOR[:2])
        else:
            put(f, A.hero.draw(t * STEP), 600 + 175 * k, 1000 - 270 * k, size, 1038)
    m = A.master[2 if t > 1.2 else 0]
    hop = 30 * abs(math.sin((t - 1.2) * 8)) if t > 1.2 else 0
    put(f, m, 1120, 985 - hop, 1.42, m.height - 4)
    return f


# ---- ゲームオーバー ----
def cut_over(A, t):
    """暗い海に手灯りがひとつ。だんだん小さくなって 2.9 秒に消え、GAME OVER が出る"""
    f = Image.new("RGB", (W, H), (0, 0, 0))
    d = ImageDraw.Draw(f)
    d.rectangle((0, 560, W, H), fill=SHADOW)
    k = 1 - ease(t, 0.5, 2.9)
    y = 600 + 14 * math.sin(t * 3) - 90 * k
    for i in range(4):
        w = 150 - 24 * i
        cx = 682 + 30 * math.sin(t * 2 + i * 1.7)
        if k > 0.05:
            d.line([(cx - w * k, 690 + 60 * i), (cx + w * k, 690 + 60 * i)], fill=LIT_D, width=18)
    if k > 0.05:
        r = 210 * k + 8 * math.sin(t * 17) * k
        d.ellipse((682 - r, y - r, 682 + r, y + r), fill=LIT_D)
        s = A.alone.rotate(8 * math.sin(t * 3), Image.BICUBIC, expand=True)
        put(f, s, 682, y - 90 * k * 1.6, 1.6 * k, 0)
    if t > 3.3:
        text(f, "GAME", 22, 2)
        text(f, "OVER", 46, 2)
    return f


class Art:
    def __init__(self):
        a = street()
        self.dusk, self.night = a[:2], a[2:]
        self.cape = [cape(True), cape(False)]
        self.hero, self.shadow = Hero(), shadow()
        self.rock = self.cape[1].convert("RGBA")
        self.rock.putalpha(rock_mask())
        self.ship, self.tiny, self.core = prop("ship", 0.72), prop("ship", 0.2), prop("core", 1.5)
        self.shop, self.master, self.logo = shop(), master(), logo()
        self.lamp = self.hero.lamp
        self.alone = self.lamp.crop((0, 34, self.lamp.width, self.lamp.height))      # 手を除いた手灯り
        self.folk = Image.new("RGBA", (200, 330), (0, 0, 0, 0))      # 町の人の影
        d = ImageDraw.Draw(self.folk)
        c = (36, 36, 36, 255)
        d.ellipse((66, 10, 134, 84), fill=c)
        d.polygon([(66, 88), (134, 88), (160, 120), (150, 240), (50, 240), (40, 120)], fill=c)
        d.rectangle((62, 236, 92, 326), fill=c)
        d.rectangle((108, 236, 138, 326), fill=c)
        d.rounded_rectangle((44, 26, 156, 44), 8, fill=c)
        t = self.cape[1]                                             # タイトル: 灯台を右へ寄せる
        self.title = Image.new("RGB", (W, H))
        self.title.paste(t.transpose(Image.Transpose.FLIP_TOP_BOTTOM).crop((0, H - 70, W, H)), (330, 0))
        self.title.paste(t, (330, 70))
        self.title.paste(self.title.crop((330, 0, 660, H)).transpose(Image.Transpose.FLIP_LEFT_RIGHT), (0, 0))
        self.cliff = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(self.cliff).polygon([(-20, 880), (420, 870), (540, 940), (600, H + 20), (-20, H + 20)], fill=(36, 36, 36), outline=OUTLINE, width=16)


def sfx_op_a(s):
    theme.play(s, theme.SEA[:3])
    for i in range(8):
        s.add(1.0 + 0.5 * i, 0.06, 0.25, 3, 700)


def sfx_op_b(s):
    theme.play(s, [("E5:2 D5:1", "C3 G3 E4"), ("C5:3", "F2 C3 A3")])
    s.add(0, 5, 0.14, 8, attack=0.4, decay=0.2)
    s.add(1.5, 1.0, 0.45, 10, 110, attack=0.05, decay=1)


def sfx_op_c(s):
    s.add(0, 5, 0.2, 9, attack=0.4, decay=0.2)
    s.note(0.2, 4.4, 55, 0.4, soft=True)
    s.note(0.2, 4.4, 58.3, 0.25, soft=True)
    for i in range(7):
        s.add(0.6 + 0.62 * i, 0.4, 0.5 + 0.05 * i, 6, attack=0.12, decay=2)
    s.add(3.6, 0.5, 0.7, 5, 130)


def sfx_op_d(s):
    s.add(0.2, 2.8, 0.7, 6, attack=1.2, decay=0.8)
    for i in range(8):
        s.add(0.7 + 0.28 * i, 0.1, 0.4, 3, 420 - 28 * i)


def sfx_title(s):
    theme.play(s, theme.SEA[4:])
    s.out[:RATE_TAIL] += s.out[s.n:s.n + RATE_TAIL]                  # 終わりの余韻を頭へ足して、くり返しをつなぐ


RATE_TAIL = 22050


def sfx_in_a(s):
    theme.play(s, theme.SEA[:2], vol=0.22, tune=False)
    s.add(1.2, 0.15, 0.7, 6, 260)
    s.add(1.45, 0.15, 0.7, 6, 240)
    s.steps(1.8, 2.4)


def sfx_in_b(s):
    s.add(0, 3, 0.35, 8, attack=0.2, decay=0.3)
    s.add(0.8, 1.0, 0.6, 10, 110, attack=0.05, decay=1)


def sfx_in_c(s):
    s.note(0.4, 1.0, theme.hz("E5"), 0.3)
    s.note(1.2, 1.0, theme.hz("A5"), 0.3)
    s.add(1.6, 0.12, 0.7, 6, 220)
    s.add(2.28, 0.15, 0.9, 5, 170)
    s.add(2.6, 0.06, 0.6, 2, 900)


def sfx_in_d(s):
    s.steps(0.1, 2.9)
    s.add(0.9, 0.4, 0.8, 5, 140)
    for i, n in enumerate(("A4", "C5", "E5", "A5")):
        s.note(1.3 + i * 0.33, 0.7, theme.hz(n), 0.3)


def sfx_over(s):
    s.add(0, 6, 0.15, 9, attack=0.4, decay=0.2)
    for i, n in enumerate(("A4", "G4", "F4", "E4")):
        s.note(0.5 + i * 0.6, 0.8, theme.hz(n), 0.32)
    s.note(3.3, 2.0, theme.hz("A3"), 0.35, soft=True)
    s.note(3.3, 2.0, theme.hz("E3"), 0.3, soft=True)


if __name__ == "__main__":
    build(__doc__, Art, {"op_a": (cut_op_a, sfx_op_a, 6.0), "op_b": (cut_op_b, sfx_op_b, 5.0), "op_c": (cut_op_c, sfx_op_c, 5.2), "op_d": (cut_op_d, sfx_op_d, 3.8),
                         "title": (cut_title, sfx_title, 8.0), "in_a": (cut_in_a, sfx_in_a, 4.3), "in_b": (cut_in_b, sfx_in_b, 3.0),
                         "in_c": (cut_in_c, sfx_in_c, 3.2), "in_d": (cut_in_d, sfx_in_d, 4.0), "gameover": (cut_over, sfx_over, 6.0)},
          {"op": ["op_a", "op_b", "op_c", "op_d"], "title": ["title"], "intro": ["in_a", "in_b", "in_c", "in_d"], "gameover": ["gameover"]})
