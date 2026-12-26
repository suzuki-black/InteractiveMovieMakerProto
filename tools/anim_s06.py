#!/usr/bin/env python3
"""シーン 6(谷のつり橋)の動画を作る。

    .venv/bin/python tools/anim_s06.py            games/main/clips/ に s06.mp4 と s06_miss.mp4 を作る

動きの時刻は games/main/game.toml の指示(2.5 ←・5.9 ↓・9.2 →・12.6 ボタン・16.0 ↑)に合わせてある。
背景と橋は動かさず、落ちる板・綱・イサリ・ホロバだけを動かす。
"""
from __future__ import annotations

import math

import numpy as np
from PIL import Image, ImageDraw

from anim_lib import HERO, H, OUTLINE, POSE, REF, STEP, W, Camera, Hero, background, build, cutout, ease, falling, flash, pose, splash, upset

CAM = Camera(682, 560, 440)
PLANK, EDGE, ROPE, ROCK, CLIFF = (146, 109, 73), (73, 36, 36), (182, 146, 109), (109, 109, 109), (73, 73, 73)
WHITE, RIVER, SKY, FISH = (219, 219, 219), (0, 109, 146), (0, 36, 109), (219, 109, 73)
HALF, CABLE = 330, 800                                # 橋の幅の半分と、綱の高さ
ZS = [0.80 * 1.17 ** i for i in range(15)]            # 板の手前の端の奥行き


def runner(A, f, t, x, z, lean=0, **kw):
    CAM.put(f, A.hero.draw(t * STEP, lean), x, z, **HERO, shadow=0, **kw)


def stand(A, f, x, z, name=None, lean=0, **kw):
    if name is None:
        CAM.put(f, A.hero.draw(None, lean), x, z, **HERO, shadow=0, **kw)
    else:
        s = A.pose[name]
        CAM.put(f, s, x, z, width=s.width * POSE, foot=s.height - 6, shadow=0, **kw)


def plank(d, z, x0, x1, up0=0.0, up1=0.0):
    """奥行き z の板。x0〜x1、左右の端の高さ up0・up1"""
    z2 = z * 1.13
    d.polygon([CAM.at(x0, z, up0), CAM.at(x1, z, up1), CAM.at(x1, z2, up1), CAM.at(x0, z2, up0)],
              fill=PLANK, outline=EDGE, width=max(3, int(12 / z)))


def cable(d, side, sag=0.0, near=0.62, far=8.0):
    pts = [CAM.at(side * (HALF + 40), z, CABLE - sag / z) for z in np.geomspace(near, far, 14)]
    d.line(pts, fill=OUTLINE, width=26)
    d.line(pts, fill=ROPE, width=13)


def hanger(d, side, z, low=0.0):
    a, b = CAM.at(side * (HALF + 40), z, CABLE), CAM.at(side * HALF, z, low)
    d.line([a, b], fill=ROPE, width=max(4, int(12 / z)))


def bridge(f, left=1, right=1, tilt=0.0, gone=None, end=99.0):
    """橋。gone(i, 側 0/1) = その半分の板の落ちた高さ(None なら落ちていない)。tilt = 左の端の下がり"""
    d = ImageDraw.Draw(f)
    for i in reversed(range(len(ZS))):
        z = ZS[i]
        if z > end:
            continue
        for s, on in ((-1, left), (1, right)):
            if on and i % 2 == 0:
                hanger(d, s, z, -tilt if s < 0 else 0)
        for k, (x0, x1) in enumerate(((-HALF, 0), (0, HALF))):
            drop = gone(i, k) if gone else None
            if drop is None:
                h = lambda x: -tilt * (HALF - x) / (2 * HALF)
                plank(d, z, x0, x1, h(x0), h(x1))
            elif drop < 1500:
                plank(d, z, x0 + 40, x1 - 20, -drop, -drop * 1.25)
    if left:
        cable(d, -1)
    if right:
        cable(d, 1)


def wind(f, t, n, seed):
    """横に流れる風の筋"""
    d = ImageDraw.Draw(f)
    for i in range(n):
        y = 130 + (i * 211 + seed * 97) % 760
        x = -500 + ((t * 2300 + i * 547) % 2300)
        d.line([(x, y), (x + 170, y - 10), (x + 360, y + 4)], fill=WHITE, width=14)


def cut_a(A, t):
    """右の板: 1.3 秒からがたつき、2.2 秒から奥の順に落ちる。2.5 秒に ←。3.6 秒に左の板へ"""
    f = A.bg.copy()
    when = {5: 2.1, 4: 2.5, 3: 2.9, 2: 3.55, 1: 3.7, 0: 3.8}

    def gone(i, k):
        if k == 0 or i not in when:
            return None
        if t < when[i]:
            return 14 * abs(math.sin(t * 25 + i)) if t > when[i] - 0.9 else None
        return 2600 * (t - when[i]) ** 2 + 30
    bridge(f, gone=gone)
    e = ease(t, 3.4, 3.8)
    hop = math.sin(math.pi * e)
    x, z = 130 - 300 * e, 0.98 + 0.03 * min(t, 2.0)
    if t < 2.0 or t > 3.8:
        runner(A, f, t, x, z)
    else:
        stand(A, f, x + (5 * math.sin(t * 24) if e == 0 else 0), z, lean=-12 * hop, up=80 * hop)
    return f


def cut_b(A, t):
    """突風: 0.5 秒から風が強まる。1.3 秒に ↓。2.35 秒に伏せる"""
    f = A.bridge.copy()
    if t < 0.7:
        runner(A, f, t, 0, 1.0)
    elif t < 2.35:
        stand(A, f, 10 * math.sin(t * 12) + 30 * ease(t, 1.2, 2.3), 1.0, lean=5 + 5 * math.sin(t * 9))
    else:
        stand(A, f, 0, 1.0, "crouch")
    if t > 0.45:
        wind(f, t, 3 if t < 1.8 else 7, 1)
    return f


def cut_c(A, t):
    """左の綱: 0.6 秒からほつれ、1.9 秒に切れて橋が左へ傾く。1.2 秒に →。2.3 秒に右の綱へ跳びつく"""
    f = A.bg.copy()
    snap = 1.9
    tilt = 330 * ease(t, snap, 2.5)
    bridge(f, left=t < snap, tilt=tilt)
    d = ImageDraw.Draw(f)
    kx, ky = CAM.at(-(HALF + 40), 1.25, CABLE)
    if t < snap:
        if t > 0.6:                                                  # ほつれた糸
            r = 26 + 34 * ease(t, 0.6, 1.8)
            for i in range(6):
                a = i * math.pi / 3 + 0.4 * math.sin(t * 20)
                d.line([(kx, ky), (kx + r * 1.6 * math.cos(a), ky + r * 1.6 * math.sin(a))], fill=WHITE, width=12)
    else:                                                            # 切れて垂れた綱
        k = ease(t, snap, 2.5)
        a, b = CAM.at(-(HALF + 40), 8.0, CABLE), CAM.at(-(HALF + 40), 3.6, CABLE)
        near = [(-20, 60), (85 - 100 * k, 210 + 350 * k), (230 - 200 * k, 260 + 700 * k)]
        for pts in (near, [a, (b[0], b[1] + 60 * k), (b[0] - 30, b[1] + 250 * k)]):
            d.line(pts, fill=OUTLINE, width=26)
            d.line(pts, fill=ROPE, width=13)
    e = ease(t, 2.25, 2.6)
    if t < 0.9:
        runner(A, f, t, 0, 1.0)
    elif t < 2.25:
        stand(A, f, 5 * math.sin(t * 22), 1.0, lean=-7 * ease(t, snap, 2.2), up=-tilt * 0.4)
    else:
        stand(A, f, 180 * e, 1.0, "jump", up=30 + 120 * e - 60 * (1 - e) + 10 * math.sin(t * 8))
    return f


def cut_d(A, t):
    """ホロバ: 0.2 秒に遠くから近づく。1.2 秒にボタン。2.3 秒に手灯り、目をつぶって上へ逃げる"""
    f = A.bridge.copy()
    near = ease(t, 0.0, 2.2)
    away = ease(t, 2.55, 3.35)
    k = (0.22 + 1.45 * near ** 2) * (1 - 0.45 * away)
    s = A.horoba[1 if 2.32 < t else 0]
    flap = (1.0, 0.86, 0.72, 0.86)[int(t * 8) % 4]
    s = s.resize((int(s.width * k), int(s.height * k * flap)), Image.BICUBIC)
    x, y = 800 - 60 * near + 200 * away, 330 + 60 * near - 900 * away
    f.paste(s, (int(x - s.width / 2), int(y - s.height / 2)), s)
    hx = -240
    if t < 0.5:
        runner(A, f, t, hx, 1.0)
    elif t < 2.3:
        stand(A, f, hx + (6 * math.sin(t * 22) if t > 1.0 else 0), 1.0, lean=-4 * ease(t, 1.2, 2.2))
    else:
        stand(A, f, hx, 1.0, "lamp")
        if t < 2.75:
            flash(ImageDraw.Draw(f), 575, 215, 210 if t < 2.55 else 130)
    return f


BANK = 2.05


def cut_e(A, t):
    """最後の板: 0.6 秒から手前の順に落ち、すき間が開く。1.2 秒に ↑。2.3 秒に対岸へ跳ぶ"""
    f = A.bank.copy()
    when = {5: 0.7, 4: 1.1, 3: 1.6, 2: 2.0, 1: 2.55, 0: 2.6}

    def gone(i, k):
        if i not in when:
            return None
        if t < when[i]:
            return 12 * abs(math.sin(t * 25 + i + k)) if t > when[i] - 0.5 else None
        return 2600 * (t - when[i]) ** 2 + 30
    bridge(f, gone=gone, end=BANK - 0.1)
    e = ease(t, 2.25, 2.75)
    z = 0.96 + 1.30 * e
    if t < 0.9 or t > 2.8:
        runner(A, f, t, 0, z + max(0, t - 2.8) * 0.5)
    elif t < 2.2:
        stand(A, f, 5 * math.sin(t * 22), z)
    elif t < 2.75:
        stand(A, f, 0, z, "jump", up=330 * math.sin(math.pi * e))
    else:
        stand(A, f, 0, z)
    return f


def cut_miss(A, t):
    """橋が裏返り、さかさにぶら下がり、川へ落ちる。頭に魚をのせて顔を出す"""
    f = A.river.copy()
    d = ImageDraw.Draw(f)
    level = 790
    turn = ease(t, 0.1, 0.65)
    cx, cy = 682, 190
    for i in range(-5, 6):                                           # 裏返る板(縦の幅が 1 回つぶれる)
        h = 62 * abs(math.cos(math.pi * turn)) + 14
        sag = 60 - 2.4 * i * i
        if t > 1.55 and i == 0:
            continue
        d.rectangle((cx + i * 126 - 58, cy + sag - h / 2, cx + i * 126 + 58, cy + sag + h / 2), fill=PLANK, outline=EDGE, width=10)
    for s in (-1, 1):
        y = 70 * s * math.cos(math.pi * turn)
        pts = [(cx + i * 126, cy + 60 - 2.4 * i * i + y) for i in range(-6, 7)]
        d.line(pts, fill=OUTLINE, width=22)
        d.line(pts, fill=ROPE, width=11)
    land = 1.93
    if t < land:
        fall = 0 if t < 1.55 else 2700 * (t - 1.55) ** 2
        swing = 13 * math.sin(t * 7) * ease(t, 0.6, 0.9) if t < 1.55 else 0
        s = A.fall.rotate(180 * turn + swing, Image.BICUBIC, expand=True)
        y = cy + 60 + (-190 + 400 * turn) + fall
        s = s.crop((0, 0, s.width, max(1, min(s.height, int(level - y + s.height / 2)))))
        f.paste(s, (int(cx - s.width / 2), int(y - s.height / 2)), s)
    elif t > 2.55:
        r = ease(t, 2.55, 2.8)
        s = A.wet
        y = level + 40 - 610 * r + 10 * math.sin(t * 9)
        s = s.crop((0, 0, s.width, max(1, min(s.height, int(level + 60 - y)))))
        f.paste(s, (int(cx - 396), int(y)), s)
    d.rectangle((0, level + 50, W, H), fill=RIVER)
    for i in range(5):
        x = (i * 330 + 60 * math.sin(t * 2 + i)) - 60
        d.line([(x, level + 100 + 34 * (i % 3)), (x + 150, level + 100 + 34 * (i % 3))], fill=(73, 182, 182), width=14)
    if land <= t < 2.75:
        splash(d, cx, level + 50, (t - land) / 0.7, 2.0)
    elif t >= 2.6:
        splash(d, cx, level + 60, min(1.0, (t - 2.6) / 0.6), 1.2)
    return f


def snap(im, colors):
    """色を決めた色だけにする(透けはそのまま)"""
    a = np.array(im)
    c = np.array(colors)
    i = ((a[..., None, :3].astype(int) - c) ** 2).sum(-1).argmin(-1)
    a[..., :3] = c[i]
    a[..., 3] = np.where(a[..., 3] > 127, 255, 0)
    return Image.fromarray(a)


def horoba(low=266):
    """正面のホロバ。目を開けた絵と、つぶった絵。low: ここより下の中央を消す"""
    s = cutout(Image.open(REF / "horoba.png"), (28, 10, 740, 326), [(0, 0), (711, 0), (0, 315), (711, 315), (350, 4), (354, 312), (4, 160), (708, 160)])
    s.paste((0, 0, 0, 0), (180, low, 450, s.height))                 # 下に並んだ横向きの絵の羽
    k = 1.25
    s = snap(s.resize((int(s.width * k), int(s.height * k)), Image.LANCZOS), [(146, 146, 146), (109, 109, 146), (36, 36, 109), (255, 255, 219), OUTLINE])
    shut = s.copy()
    d = ImageDraw.Draw(shut)
    for x in (324, 388):
        x, y = x * k, 125 * k
        d.ellipse((x - 17, y - 22, x + 17, y + 22), fill=(36, 36, 109))
        d.arc((x - 16, y - 12, x + 16, y + 14), 180, 360, fill=(255, 255, 219), width=8)
    return s, shut


def valley():
    """橋の上から見た谷。手前の地面を消すため、その上の谷を下まで引き伸ばす"""
    bg = background("s06_valley.png").convert("RGB")
    cut, top = 832, 640
    low = bg.crop((0, top, W, cut)).resize((W, H - top), Image.NEAREST)
    bg.paste(low, (0, top))
    return bg.point([min(255, int(v * 1.55)) for v in range(256)] * 3)


def bank(bg):
    """対岸の崖"""
    f = bg.copy()
    d = ImageDraw.Draw(f)
    y0, y1 = CAM.at(0, 7.0)[1], CAM.at(0, BANK)[1]
    d.polygon([(120, y0), (W - 120, y0), (W, y1), (W, H), (0, H), (0, y1)], fill=CLIFF)
    d.polygon([(200, y0), (W - 200, y0), (W, y1 - 10), (W, y1), (0, y1), (0, y1 - 10)], fill=ROCK, outline=OUTLINE, width=12)
    d.rectangle((0, y1, W, H), fill=CLIFF)
    d.line([(0, y1), (W, y1)], fill=OUTLINE, width=16)
    for x, y in ((90, 860), (330, 930), (1010, 880), (1220, 950)):
        d.line([(x, y), (x + 60, y + 50), (x + 40, y + 120)], fill=OUTLINE, width=12)
    return f


def river():
    f = Image.new("RGB", (W, H), SKY)
    d = ImageDraw.Draw(f)
    d.polygon([(0, 90), (150, 130), (230, 480), (330, 850), (0, 850)], fill=CLIFF, outline=OUTLINE, width=14)
    d.polygon([(W, 90), (W - 150, 130), (W - 230, 480), (W - 330, 850), (W, 850)], fill=CLIFF, outline=OUTLINE, width=14)
    d.rectangle((0, 840, W, H), fill=RIVER)
    return f


def with_fish(s):
    """頭に魚をのせた顔(頭のてっぺん = (396, 280))"""
    s = s.copy()
    d = ImageDraw.Draw(s)
    x, y = 396, 232
    d.polygon([(x + 90, y), (x + 200, y - 75), (x + 178, y), (x + 200, y + 70)], fill=FISH, outline=OUTLINE, width=10)
    d.polygon([(x - 30, y - 50), (x + 30, y - 105), (x + 60, y - 44)], fill=FISH, outline=OUTLINE, width=10)
    d.ellipse((x - 160, y - 66, x + 120, y + 66), fill=FISH, outline=OUTLINE, width=10)
    d.ellipse((x - 122, y - 34, x - 78, y + 10), fill=(255, 255, 219), outline=OUTLINE, width=8)
    d.ellipse((x - 110, y - 20, x - 94, y - 4), fill=OUTLINE)
    d.arc((x - 60, y - 44, x + 10, y + 44), 280, 80, fill=OUTLINE, width=8)
    return s


class Art:
    def __init__(self):
        self.bg, self.hero, self.fall, self.wet = valley(), Hero(), falling(), with_fish(upset())
        self.bridge = self.bg.copy()
        bridge(self.bridge)
        self.bank, self.river, self.horoba = bank(self.bg), river(), horoba()
        self.pose = {"crouch": pose((28, 512, 348, 938)),
                     "jump": pose((400, 106, 712, 892), [(120, 60), (240, 0)]),
                     "lamp": pose((1146, 100, 1496, 938), [(150, 837), (250, 837), (180, 20)])}


def sfx_a(s):
    s.steps(0.0, 2.0)
    for i in range(8):
        s.add(1.3 + i * 0.16, 0.07, 0.3, 5, 300)
    for t0 in (2.1, 2.5, 2.9, 3.55, 3.7):
        s.add(t0, 0.18, 0.7, 8, 170)
    s.add(3.4, 0.3, 0.35, 3, attack=0.1)
    s.steps(3.8, 4.6)


def sfx_b(s):
    s.steps(0.0, 0.7)
    s.add(0.4, 1.6, 0.35, 5, attack=1.0, decay=1.0)
    s.add(1.7, 1.6, 0.8, 4, attack=0.5, decay=1.2)
    s.add(2.35, 0.12, 0.6, 8, 120)


def sfx_c(s):
    s.steps(0.0, 0.9)
    for t0 in (0.6, 0.9, 1.2, 1.45, 1.65):
        s.add(t0, 0.12, 0.4, 3, 700, decay=4)
    s.add(1.9, 0.3, 1.0, 3, 210)
    s.add(1.95, 0.7, 0.6, 16, 80)
    s.add(2.3, 0.3, 0.4, 3, attack=0.1)
    s.add(2.6, 0.4, 0.4, 5, 260, decay=3)


def sfx_d(s):
    s.steps(0.0, 0.5)
    for i in range(9):                                               # 羽の音
        s.add(0.1 + i * 0.25, 0.22, 0.18 + 0.08 * i, 9, attack=0.08, decay=2)
    s.add(2.3, 0.6, 0.6, 2, 880)
    for i in range(3):
        s.add(2.6 + i * 0.25, 0.22, 0.6 - 0.18 * i, 9, attack=0.08, decay=2)


def sfx_e(s):
    s.steps(0.0, 0.9)
    for t0 in (0.7, 1.1, 1.6, 2.0, 2.55):
        s.add(t0, 0.2, 0.7, 8, 170)
    s.add(2.25, 0.35, 0.4, 3, attack=0.12)
    s.add(2.75, 0.15, 0.8, 10, 110)
    s.steps(2.9, 3.2)


def sfx_miss(s):
    s.add(0.1, 0.5, 0.5, 5, attack=0.2)
    for t0 in (0.75, 1.15):
        s.add(t0, 0.2, 0.4, 5, 320, decay=3)
    s.add(1.52, 0.15, 0.9, 4, 240)
    s.add(1.6, 0.45, 0.35, 4, 620, attack=0.05, decay=2)
    s.add(1.93, 0.7, 1.0, 5, attack=0.02, decay=2)
    s.add(2.6, 0.4, 0.5, 4, attack=0.03, decay=3)
    s.add(2.95, 0.12, 0.4, 3, 520)


if __name__ == "__main__":
    build(__doc__, Art, {"a": (cut_a, sfx_a, 4.6), "b": (cut_b, sfx_b, 3.4), "c": (cut_c, sfx_c, 3.4),
                         "d": (cut_d, sfx_d, 3.4), "e": (cut_e, sfx_e, 3.2), "miss": (cut_miss, sfx_miss, 3.5)},
          {"s06": "abcde", "s06_miss": ["miss"]})
