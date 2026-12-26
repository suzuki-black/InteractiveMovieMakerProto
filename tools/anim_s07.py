#!/usr/bin/env python3
"""シーン 7(船の墓場)の動画を作る。

    .venv/bin/python tools/anim_s07.py            games/main/clips/ に s07.mp4 と s07_miss.mp4 を作る

動きの時刻は games/main/game.toml の指示(2.5 →・5.9 ←・9.2 ↑・12.6 ボタン・16.0 ↓)に合わせてある。
背景は動かさず、帆柱・木箱・割れ目・光・イサリだけを動かす(カット b の傾きだけは 3 段で切り替える)。
"""
from __future__ import annotations

import math

import numpy as np
from PIL import Image, ImageDraw

from anim_lib import HERO, H, OUTLINE, POSE, REF, STEP, W, Camera, Hero, background, build, cutout, ease, falling, flash, pose, prop, recolor, upset

CAM = Camera(694, 457, 530)                           # 甲板
HOLD = Camera(694, 470, 520)                          # 船倉
WOOD, WOOD_D, WOOD_L, EDGE = (146, 109, 73), (109, 73, 36), (182, 146, 109), (73, 36, 36)
WHITE, BEAM, DARK, HULL, HULL_L = (219, 219, 219), (255, 255, 219), (0, 0, 36), (36, 36, 73), (73, 73, 109)
SEA, SKY = (0, 109, 146), (0, 36, 109)


def runner(A, f, t, x, z, lean=0, cam=CAM, **kw):
    cam.put(f, A.hero.draw(t * STEP, lean), x, z, **HERO, shadow=0, **kw)


def stand(A, f, x, z, name=None, lean=0, cam=CAM, **kw):
    if name is None:
        cam.put(f, A.hero.draw(None, lean), x, z, **HERO, shadow=0, **kw)
    else:
        s = A.pose[name]
        cam.put(f, s, x, z, width=s.width * POSE, foot=s.height - 6, shadow=0, **kw)


def mast(f, fall, shake=0.0, side=0.0):
    """左の帆柱。fall: 0 = 立っている、1 = 手前へ倒れきった。side: 立ったままの右への傾き"""
    d = ImageDraw.Draw(f)
    a = fall * math.pi / 2
    bx, bz, long = -800, 3.0, 2300

    def at(k):                                         # 根元から k(0〜1)の点の x・奥行き・高さ
        return bx + (760 * math.sin(a) + shake + side * math.cos(a)) * k, bz - 2.42 * math.sin(a) * k, long * math.cos(a) * k + 50

    def beam(p, w0, w1):
        q = [(CAM.at(x, z, up), z) for x, z, up in p]
        (x0, y0), (x1, y1) = q[0][0], q[-1][0]
        n = math.hypot(x1 - x0, y1 - y0) or 1
        nx, ny = -(y1 - y0) / n, (x1 - x0) / n
        r = [w0 / z if i < len(q) / 2 else w1 / z for i, (_, z) in enumerate(q)]
        d.polygon([(x + nx * k, y + ny * k) for ((x, y), _), k in zip(q, r)] + [(x - nx * k, y - ny * k) for ((x, y), _), k in reversed(list(zip(q, r)))],
                  fill=WOOD, outline=OUTLINE, width=max(7, int(14 / q[-1][1])))
    x, z, up = at(0.62)                                # 横木
    beam([(x - 330, z, up - 40), (x + 330, z, up + 40)], 50, 50)
    beam([at(k) for k in np.linspace(0, 1, 9)], 100, 88)


def cut_a(A, t):
    """帆柱: 1.4 秒からきしみ、2.0 秒から傾き、2.9 秒から倒れる。2.5 秒に →。3.55 秒に右へよける"""
    f = A.deck.copy()
    side = 620 * ease(t, 1.7, 2.9)
    fall = 0.06 * ease(t, 1.9, 2.8) + 0.94 * max(0.0, min(1.0, (t - 2.85) / 1.05)) ** 2.2
    e = ease(t, 3.5, 3.85)
    x, z = -70 + 390 * e, 1.0
    hop = math.sin(math.pi * e)
    if fall < 0.6:
        mast(f, fall, 30 * math.sin(t * 24) if 1.3 < t < 2.9 else 0, side)
    if t < 1.8:
        runner(A, f, t, x, z)
    elif t < 4.05:
        stand(A, f, x + (5 * math.sin(t * 24) if e == 0 else 0), z, lean=14 * hop, up=80 * hop)
    else:
        runner(A, f, t, x, z)
    if fall >= 0.6:
        mast(f, fall, side=side)
    if 3.9 <= t < 4.35:                                # 当たって飛ぶ木くず
        k = (t - 3.9) / 0.45
        d = ImageDraw.Draw(f)
        for i in range(8):
            px, py = 520 + (i - 3.5) * 120 * (0.4 + k), 940 - (250 + 60 * (i % 3)) * 3.2 * k * (1 - k)
            d.polygon([(px - 26, py), (px, py - 18), (px + 28, py + 4), (px, py + 18)], fill=WOOD_L, outline=EDGE, width=6)
    return f


def cut_b(A, t):
    """木箱: 0.3 秒から船が傾き、0.7 秒から右奥の箱がすべり出す。1.3 秒に ←。2.35 秒に左へよける"""
    i = 0 if t < 0.35 else 1 if t < 0.6 else 2
    f = A.tilt[i].copy()
    deg = 3 * i
    slope = math.sin(math.radians(deg))
    slides = []
    for t0, x0, x1, end in ((0.6, 1000, 120, 2.6), (1.2, 1050, 330, 3.2)):
        k = max(0.0, (t - t0) / (end - t0)) ** 1.7
        z = 3.4 - 2.75 * k
        if z > 0.42:
            slides.append((z, x0 + (x1 - x0) * min(1.0, k) ** 1.5))
    e = ease(t, 2.2, 2.55)
    hx = -40 - 330 * e
    hop = math.sin(math.pi * e)

    def me():
        if t < 0.5 or t > 2.75:
            runner(A, f, t, hx, 1.0, up=hx * slope)
        else:
            stand(A, f, hx + (5 * math.sin(t * 22) if e == 0 else 0), 1.0, lean=4 * (e == 0) * (i > 0) - 13 * hop, up=80 * hop + hx * slope)
    done = False
    for z, x in sorted(slides, reverse=True):
        if z < 1.0 and not done:
            me()
            done = True
        c = A.crate[i]
        CAM.put(f, c, x, z, width=480, foot=c.height - 8, up=x * slope, shadow=0)
    if not done:
        me()
    return f


def crack(f, run, wide):
    """甲板の割れ目。run: 左から右へ走った割合、wide: 開いた割合"""
    if run <= 0:
        return
    d = ImageDraw.Draw(f)
    n = 14
    zig = (0, 60, -40, 70, -60, 40, -70, 50, -30, 80, -50, 40, -60, 30, 0)
    near, far = [], []
    for i in range(n + 1):
        if i / n > run:
            break
        x = -905 + 1755 * i / n                        # 船べりから船べりまで
        zn, zf = 1.62 - 0.32 * wide + zig[i] / 700, 1.70 + 0.62 * wide + zig[(i * 3) % 15] / 700
        near.append(CAM.at(x, zn))
        far.append(CAM.at(x, zf))
    if len(near) < 2:
        return
    lip = [(x, y + 34 * wide) for x, y in far]
    d.polygon(near + far[::-1], fill=OUTLINE)
    if wide > 0.2:
        d.polygon(far + lip[::-1], fill=EDGE)          # 奥の板の断面
    d.line(near, fill=OUTLINE, width=16)
    d.line(far, fill=OUTLINE, width=12)


def cut_c(A, t):
    """割れ目: 0.25 秒から走り、0.9 秒から開く。1.2 秒に ↑。2.3 秒に跳び越す"""
    f = A.deck.copy()
    crack(f, ease(t, 0.2, 0.85), ease(t, 0.8, 2.2))
    e = ease(t, 2.25, 2.8)
    z = 0.98 + 1.72 * e
    if t < 0.7 or t > 2.85:
        runner(A, f, t, 0, z + max(0, t - 2.85) * 0.5)
    elif t < 2.25:
        stand(A, f, 5 * math.sin(t * 22), z)
    elif t < 2.8:
        stand(A, f, 0, z, "jump", up=360 * math.sin(math.pi * e))
    else:
        stand(A, f, 0, z)
    return f


MIRROR, HATCH = (1130, 430), (215, 420)               # 鏡の中心、出口の中心


def cut_d(A, t):
    """船倉: 鏡がときどき光る。1.2 秒にボタン。2.3 秒に手灯りを鏡へ、はね返った光が出口を照らす"""
    lit = t >= 2.4
    f = (A.hold_lit if lit else A.hold).copy()
    d = ImageDraw.Draw(f)
    hx = -60
    run = ease(t, 2.95, 3.4)
    if lit and t < 2.95:
        lx, ly = 694 + hx + 126, 330
        for (x0, y0), (x1, y1), w0, w1 in (((lx, ly), MIRROR, 14, 46), (MIRROR, (HATCH[0] + 104, HATCH[1] + 20), 46, 160)):
            if t > 2.55 or (x1, y1) == MIRROR:
                for k in np.linspace(0, 1, 120):                     # 丸い光の束(先の切り口は斜めに見た円)
                    x, y, r = x0 + (x1 - x0) * k, y0 + (y1 - y0) * k, w0 + (w1 - w0) * k
                    d.ellipse((x - r * 0.4, y - r, x + r * 0.4, y + r), fill=BEAM)
        if t < 2.75:
            flash(d, *MIRROR, 170, fill=BEAM)
    elif 0.5 < t < 2.3 and int(t * 5) % 3 == 0:       # 鏡のきらめき
        flash(d, MIRROR[0] + 20, MIRROR[1] - 70, 70, fill=WHITE)
    if t < 0.5:
        runner(A, f, t, hx, 1.0, cam=HOLD)
    elif t < 2.3:
        stand(A, f, hx + (5 * math.sin(t * 22) if t > 0.9 else 0), 1.0, cam=HOLD)
    elif t < 2.95:
        stand(A, f, hx, 1.0, "lamp", cam=HOLD)
        flash(d, 694 + hx + 126, 330, 110 if t > 2.4 else 170, fill=BEAM)
    else:
        runner(A, f, t, hx - 480 * run, 1.0 + 0.5 * run, cam=HOLD)
    return f


CHUTE = ((90, 1023), (1298, 1023), (800, 640), (588, 640))


def cut_e(A, t):
    """すべり台: 0.5 秒から天井の板が落ちてくる。1.2 秒に ↓。2.3 秒に座って、下の小舟へすべる"""
    f = A.chute.copy()
    d = ImageDraw.Draw(f)
    s = max(0.0, (t - 2.5) / 0.75) ** 1.6
    z = 0.96 + 2.6 * min(1.0, s)
    x, y = 694, 1000 - 340 * (1 - 1 / z) / (1 - 1 / 3.56)
    if t < 0.6:
        runner(A, f, t, 0, 1.0)
    elif t < 2.3:
        stand(A, f, 6 * math.sin(t * 22), 1.0, lean=3 * math.sin(t * 9))
    else:
        p = A.pose["sit"]
        k = 0.82 / z
        p = p.resize((int(p.width * k), int(p.height * k)), Image.LANCZOS)
        f.paste(p, (int(x - p.width / 2), int(y - p.height)), p)
        if s > 0.05:
            for i in (-1, 1):
                for j in range(3):
                    q = x + i * (p.width * 0.5 + 24 / z + j * 30 / z)
                    d.line([(q, y - (150 + 60 * j) / z), (q + i * 26 / z, y - (330 + 50 * j) / z)], fill=WHITE, width=max(6, int(14 / z)))
    for i, (t0, px) in enumerate(((0.5, 210), (0.95, 1130), (1.4, 330), (1.8, 1010), (2.25, 180), (2.6, 1180))):
        k = t - t0
        if 0 <= k < 0.75:
            py = -80 + 2100 * k * k
            a = 0.5 + i + k * 5
            c, r = math.cos(a), math.sin(a)
            box = [(-95, -24), (95, -24), (95, 24), (-95, 24)]
            d.polygon([(px + u * c - v * r, py + u * r + v * c) for u, v in box], fill=WOOD, outline=OUTLINE, width=10)
    return f


def barrel(f, cx, top, w, h, back=False):
    """樽。back: 口の奥側だけ"""
    d = ImageDraw.Draw(f)
    r = w * 0.13
    if back:
        d.ellipse((cx - w / 2, top - r, cx + w / 2, top + r), fill=OUTLINE, outline=OUTLINE)
        return
    side = [(cx - w / 2 - w * 0.11 * math.sin(math.pi * k), top + h * k) for k in np.linspace(0, 1, 12)]
    rim = [(cx - w / 2 * math.cos(a), top + r * math.sin(a)) for a in np.linspace(0, math.pi, 16)]
    body = rim + [(2 * cx - x, y) for x, y in side] + side[::-1]
    d.polygon(body, fill=WOOD, outline=OUTLINE, width=14)
    for i in (-2, -1, 0, 1, 2):
        d.line([(cx + i * w * 0.18, top + r * 0.95), (cx + i * w * 0.21, top + h * 0.5), (cx + i * w * 0.18, top + h)], fill=EDGE, width=10)
    for k in (0.2, 0.72):
        q = w / 2 + w * 0.11 * math.sin(math.pi * k)
        arc = [(cx - q * math.cos(a), top + h * k + r * math.sin(a)) for a in np.linspace(0, math.pi, 16)]
        d.line(arc, fill=OUTLINE, width=52)
        d.line(arc, fill=HULL_L, width=30)
    d.line(rim, fill=OUTLINE, width=14)


def cut_miss(A, t):
    """甲板が抜けて船底へ落ち、樽にすっぽり入る。ふたを頭にのせて顔を出す"""
    f = A.bottom.copy()
    d = ImageDraw.Draw(f)
    cx, top, w, h = 682, 640, 470, 420
    land = 0.95
    wob = 16 * math.sin(t * 26) * max(0.0, 1 - (t - land) / 0.7) if t > land else 0
    if t < 0.25:                                       # まだ抜けていない板
        d.rectangle((452, 0, 912, 58), fill=WOOD_D, outline=OUTLINE, width=12)
    elif t < 1.1:
        for i in range(5):
            k = t - 0.25
            px, py = 500 + i * 95 + (i - 2) * 260 * k, 30 + 1900 * k * k + 40 * (i % 2)
            a = i + k * 7
            c, r = math.cos(a) * 80, math.sin(a) * 80
            d.line([(px - c, py - r), (px + c, py + r)], fill=OUTLINE, width=52)
            d.line([(px - c * 0.9, py - r * 0.9), (px + c * 0.9, py + r * 0.9)], fill=WOOD, width=30)
    barrel(f, cx + wob, top, w, h, back=True)
    if 0.3 < t < land + 0.12:
        s = A.fall
        y = -430 + 2700 * (t - 0.3) ** 2
        s = s.crop((0, 0, s.width, max(1, min(s.height, int(top + 30 - y)))))
        if y < top:
            f.paste(s, (int(cx - s.width / 2), int(y)), s)
    elif t > 1.95:
        r = ease(t, 1.95, 2.2)
        s = A.lid
        y = top + 60 - 590 * r + 7 * math.sin(t * 9)
        s = s.crop((0, 0, s.width, max(1, min(s.height, int(top + 50 - y)))))
        f.paste(s, (int(cx + wob - 396), int(y)), s)
    barrel(f, cx + wob, top, w, h)
    if land <= t < land + 0.5:                         # ほこり
        k = (t - land) / 0.5
        for i in (-2, -1, 1, 2):
            px, q = cx + i * (190 + 130 * k), 60 * (1 - 0.7 * k)
            d.ellipse((px - q, 960 - 90 * k - q, px + q, 960 - 90 * k + q), fill=WOOD_L)
    return f


def bright(im, k=1.55):
    return im.point([min(255, int(v * k)) for v in range(256)] * 3)


def tilted(bg, deg):
    """傾けても隅が空かないよう、少し広げてから回す"""
    c = bg.resize((int(W * 1.14), int(H * 1.14)), Image.LANCZOS)
    ox, oy = CAM.vx * 1.14 - CAM.vx, CAM.vy * 1.14 - CAM.vy
    c = c.rotate(deg, Image.BICUBIC, center=(CAM.vx * 1.14, CAM.vy * 1.14))
    return c.crop((int(ox), int(oy), int(ox) + W, int(oy) + H))


def hold(lit):
    """船倉。奥の壁・肋材・鏡・出口。lit: 光が当たった後"""
    wall, rib, floor = (WOOD_D, WOOD, EDGE) if lit else (DARK, HULL, (0, 0, 0))
    f = Image.new("RGB", (W, H), wall)
    d = ImageDraw.Draw(f)
    d.polygon([(479, 640), (909, 640), (W, 1000), (W, H), (0, H), (0, 1019)], fill=floor)
    for s in (-1, 1):                                  # 左右の肋材
        for z in (1.15, 1.7, 2.8):
            x = 694 + s * 640 / z * 1.05
            w = 60 / z
            d.polygon([(x - w, 0), (x + w, 0), (x + w + s * 40 / z, 470 + 500 / z), (x - w + s * 40 / z, 470 + 500 / z)], fill=rib, outline=OUTLINE, width=8)
    for y in (70, 190):                                # 天井の梁
        d.rectangle((0, y - 24, W, y + 24), fill=rib, outline=OUTLINE, width=8)
    x, y = HATCH
    if lit:
        d.rectangle((x - 130, y - 170, x + 130, y + 190), fill=OUTLINE)
        d.rectangle((x - 104, y - 144, x + 104, y + 190), fill=SEA)
        d.polygon([(x - 104, y + 190), (x + 104, y + 190), (x + 60, y + 60), (x - 60, y + 60)], fill=WOOD_L)
    x, y = MIRROR
    d.polygon([(x - 60, y + 200), (x + 60, y + 200), (x + 90, y + 330), (x - 90, y + 330)], fill=rib, outline=OUTLINE, width=10)
    d.ellipse((x - 132, y - 232, x + 132, y + 232), fill=OUTLINE)
    d.ellipse((x - 118, y - 218, x + 118, y + 218), fill=WOOD if lit else HULL_L)
    d.ellipse((x - 86, y - 186, x + 86, y + 186), fill=WHITE if lit else (109, 146, 182), outline=OUTLINE, width=10)
    return f


def chute(boat):
    """船の横腹の出口。すべり台の先に小舟"""
    f = Image.new("RGB", (W, H), EDGE)
    d = ImageDraw.Draw(f)
    d.polygon([(220, 130), (1168, 130), (1240, 1023), (148, 1023)], fill=OUTLINE)
    d.polygon([(244, 154), (1144, 154), (1200, 1023), (188, 1023)], fill=SKY)
    d.rectangle((800, 220, 890, 310), fill=SKY)
    d.ellipse((850, 210, 960, 320), fill=WHITE)        # 月
    d.polygon([(232, 480), (1156, 480), (1200, 1023), (188, 1023)], fill=SEA)
    for x, y in ((290, 560), (1010, 545), (330, 760), (980, 740), (1060, 640)):
        d.line([(x, y), (x + 90, y)], fill=(73, 182, 182), width=14)
    f.paste(boat, (694 - boat.width // 2, 650 - boat.height), boat)
    d.polygon(CHUTE, fill=WOOD, outline=OUTLINE, width=14)
    (x0, y0), (x1, _), (x2, y2), (x3, _) = CHUTE
    for k in (1 / 3, 2 / 3):
        d.line([(x0 + (x1 - x0) * k, y0), (x3 + (x2 - x3) * k, y2)], fill=EDGE, width=9)
    for a, b in (((x0, y0), (x3, y2)), ((x1, y0), (x2, y2))):
        d.line([a, b], fill=OUTLINE, width=44)
        d.line([a, b], fill=WOOD_L, width=22)
    for y in (0, 1):                                   # 出口のまわりの板の目
        d.line([(0, 330 + 380 * y), (190 - 30 * y, 330 + 380 * y)], fill=OUTLINE, width=10)
        d.line([(1184 + 30 * y, 330 + 380 * y), (W, 330 + 380 * y)], fill=OUTLINE, width=10)
    return f


def bottom():
    """船底。天井に抜けた穴"""
    f = Image.new("RGB", (W, H), HULL)
    d = ImageDraw.Draw(f)
    d.rectangle((0, 0, W, 70), fill=WOOD_D, outline=OUTLINE, width=12)
    d.polygon([(452, 0), (912, 0), (890, 76), (820, 58), (760, 84), (690, 60), (620, 86), (540, 58), (474, 80)], fill=SKY, outline=OUTLINE, width=10)
    for x in (120, 1244):
        d.polygon([(x - 46, 70), (x + 46, 70), (x + 46, 850), (x - 46, 850)], fill=WOOD_D, outline=OUTLINE, width=12)
    d.rectangle((0, 850, W, H), fill=WOOD_D)
    d.line([(0, 850), (W, 850)], fill=OUTLINE, width=14)
    barrel(f, 300, 660, 230, 250, back=True)
    barrel(f, 300, 660, 230, 250)
    return f


def with_lid(s):
    """頭に樽のふたをのせた顔(頭のてっぺん = (396, 280))"""
    s = s.copy()
    d = ImageDraw.Draw(s)
    x, y = 402, 300
    c = Image.new("RGBA", s.size, (0, 0, 0, 0))
    e = ImageDraw.Draw(c)
    e.rounded_rectangle((x - 190, y - 20, x + 190, y + 40), 24, fill=EDGE, outline=OUTLINE, width=12)
    e.ellipse((x - 190, y - 66, x + 190, y + 22), fill=WOOD, outline=OUTLINE, width=12)
    for i in (-1, 0, 1):
        e.line([(x + i * 84, y - 58 + 6 * abs(i)), (x + i * 84, y + 12 - 6 * abs(i))], fill=EDGE, width=9)
    s.alpha_composite(c.rotate(9, Image.BICUBIC, center=(x, y)))
    return s


def sit():
    """床に座った後ろ姿"""
    s = cutout(Image.open(REF / "isari_sheet2.png"), (432, 660, 714, 990), [(0, 0), (281, 0), (0, 329), (281, 329), (141, 325), (4, 165), (277, 165), (50, 290), (232, 290)])
    return recolor(s).resize((282 * 2, 330 * 2), Image.LANCZOS)


class Art:
    def __init__(self):
        self.deck = bright(background("s07_deck.png"))
        self.tilt = [tilted(self.deck, a) for a in (0, 3, 6)]
        c = prop("crate", 1.5)
        box = Image.new("RGBA", (c.width + 80, c.height + 60), (0, 0, 0, 0))
        box.alpha_composite(c, (40, 30))
        self.crate = [box.rotate(a, Image.BICUBIC) for a in (0, 3, 6)]
        self.hero, self.fall, self.lid = Hero(), falling(), with_lid(upset())
        self.hold, self.hold_lit, self.bottom, self.chute = hold(False), hold(True), bottom(), chute(prop("boat", 0.62))
        self.pose = {"jump": pose((400, 106, 712, 892), [(120, 60), (240, 0)]),
                     "lamp": pose((1146, 100, 1496, 938), [(150, 837), (250, 837), (180, 20)]), "sit": sit()}


def sfx_a(s):
    s.steps(0.0, 1.8)
    for t0, tone in ((1.4, 150), (1.75, 170), (2.1, 140), (2.5, 125)):      # きしみ
        s.add(t0, 0.32, 0.45, 6, tone, attack=0.06, decay=3)
    s.add(2.9, 1.0, 0.5, 5, attack=0.8, decay=0.6)
    s.add(3.5, 0.25, 0.35, 3, attack=0.08)
    s.add(3.9, 0.55, 1.0, 14, 70)
    s.add(3.92, 0.3, 0.7, 3, 230)
    s.steps(4.1, 4.6)


def sfx_b(s):
    s.steps(0.0, 0.5)
    s.add(0.3, 0.6, 0.5, 8, 110, attack=0.1, decay=2)
    s.add(0.8, 1.9, 0.55, 7, attack=1.3, decay=0.6)
    s.add(1.5, 1.7, 0.4, 9, attack=1.2, decay=0.6)
    s.add(2.2, 0.25, 0.35, 3, attack=0.08)
    s.add(2.65, 0.25, 0.8, 6, 130)
    s.add(3.15, 0.25, 0.6, 6, 130)


def sfx_c(s):
    s.steps(0.0, 0.7)
    for i in range(7):
        s.add(0.2 + i * 0.09, 0.1, 0.55, 3, 340 - 20 * i)
    s.add(0.8, 1.3, 0.55, 14, 65, attack=0.2, decay=1.5)
    s.add(2.25, 0.35, 0.4, 3, attack=0.12)
    s.add(2.8, 0.15, 0.8, 10, 110)
    s.steps(2.9, 3.4)


def sfx_d(s):
    s.steps(0.0, 0.5)
    for t0 in (0.7, 1.5):                                                   # しずく
        s.add(t0, 0.12, 0.35, 2, 1250, decay=6)
    s.add(2.3, 0.35, 0.5, 2, 880)
    s.add(2.42, 0.5, 0.5, 2, 1320, decay=3)
    s.add(2.57, 0.6, 0.45, 2, 1760, decay=3)
    s.steps(2.95, 3.4)


def sfx_e(s):
    s.steps(0.0, 0.6)
    for t0 in (0.5, 0.95, 1.4, 1.8, 2.25, 2.6):
        s.add(t0, 0.2, 0.45, 5, 210)
    s.add(2.3, 0.15, 0.6, 10, 100)
    s.add(2.5, 0.75, 0.6, 3, attack=0.35, decay=1)


def sfx_miss(s):
    s.add(0.2, 0.35, 1.0, 4, 200)
    s.add(0.35, 0.6, 0.35, 4, 560, attack=0.05, decay=2)
    s.add(0.95, 0.4, 1.0, 12, 85)
    for i in range(4):
        s.add(1.15 + i * 0.15, 0.1, 0.5 - 0.1 * i, 8, 150)
    s.add(1.95, 0.14, 0.6, 3, 420)
    s.add(2.15, 0.12, 0.4, 5, 260)


if __name__ == "__main__":
    build(__doc__, Art, {"a": (cut_a, sfx_a, 4.6), "b": (cut_b, sfx_b, 3.4), "c": (cut_c, sfx_c, 3.4),
                         "d": (cut_d, sfx_d, 3.4), "e": (cut_e, sfx_e, 3.2), "miss": (cut_miss, sfx_miss, 3.5)},
          {"s07": "abcde", "s07_miss": ["miss"]})
