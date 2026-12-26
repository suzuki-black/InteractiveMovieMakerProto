#!/usr/bin/env python3
"""シーン 3(崖のケーブルカー)の動画を作る。

    .venv/bin/python tools/anim_s03.py            games/main/clips/ に s03.mp4 と s03_miss.mp4 を作る

動きの時刻は games/main/game.toml の指示(2.5 ↑・7.0 →・11.5 ←・16.0 ボタン)に合わせてある。
"""
from __future__ import annotations

import math

from PIL import Image, ImageDraw

from anim_lib import HERO, H, OUTLINE, POSE, REF, STEP, W, Camera, Hero, background, build, ease, falling, flash, pose, upset

CAM = Camera(686, 327, 650)
RAIL = (30, 42, 74)                    # 背景のレールと同じ色
WHITE, RED, WOOD, ORANGE = (225, 225, 230), (186, 38, 40), (146, 109, 73), (219, 109, 36)
TEAL, RUST = (73, 146, 146), (182, 109, 73)
RIDE = 1.25                            # 乗っている場面の、車の奥行き
KX, KY = 0.90, 1.10                    # 車の絵の倍率(奥行き 1)。横はレールの幅に、縦は人の背に合わせる
WHEEL, FLOOR = 987, 806                # 車の絵の中の、車輪の下端と床の高さ
DECK = (WHEEL - FLOOR) * KY            # 床の高さ


def car_art(paint) -> tuple[Image.Image, Image.Image]:
    """ケーブルカー(全体, 手前の柱だけ)。色は 1 色ずつにそろえ、床と天井の細い板目は消す"""
    im = Image.open(REF / "s03_car.png").convert("RGB")
    c = Image.new("RGBA", im.size, (0, 0, 0, 0))
    src, px = im.load(), c.load()
    for y in range(50, 992):
        for x in range(258, 1278):
            r, g, b = src[x, y]
            if min(r, g, b) > 150:
                continue
            f = (y - 735) / 105
            floor = 0 <= f <= 1 and 522 - 112 * f < x < 1016 + 112 * f
            roof = 138 < y < 258 and 440 + (y - 138) * 0.5 < x < 1095 - (y - 138) * 0.5
            if floor or r > b + 18:
                col = WOOD if y > 400 else (109, 73, 36)
            elif roof and max(r, g, b) < 50:
                col = (109, 73, 36)
            elif max(r, g, b) < 50:
                col = OUTLINE
            elif g > r + 12:
                col = paint
            else:
                col = (73, 73, 73)
            px[x, y] = (*col, 255)
    front = c.copy()
    front.paste((0, 0, 0, 0), (403, 0, 1134, 1024))
    return c, front


def put_car(f, art, x, z, up=0.0):
    k = 1 / z
    s = art.resize((int(art.width * KX * k), int(art.height * KY * k)), Image.LANCZOS)
    sx, sy = CAM.at(x, z, up)
    f.paste(s, (int(sx - s.width / 2), int(sy - WHEEL * KY * k)), s)


def ride(A, f, x=0.0, z=RIDE, tilt=0.0, hop=0.0, hx=0.0, lean=0.0, who=None):
    """車とイサリ。tilt: 左への傾き(度。負なら右)。hx: 車の中での左右の位置。who: 立ち姿の代わりのポーズ"""
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    put_car(layer, A.car[0], x, z, hop)
    kw = dict(up=DECK + hop, shadow=0)
    if who is None:
        CAM.put(layer, A.hero.draw(None, lean), x + hx, z, **HERO, **kw)
    else:
        s = A.pose[who]
        CAM.put(layer, s, x + hx, z, width=s.width * POSE, foot=s.height - 6, **kw)
    put_car(layer, A.car[1], x, z, hop)
    if tilt:                                                         # 傾いた側の車輪を支点に回す
        layer = layer.rotate(tilt, Image.BICUBIC, center=CAM.at(x + (-290 if tilt > 0 else 290), z))
    sx, sy = CAM.at(x, z)
    ImageDraw.Draw(f).ellipse((sx - 380 / z, sy - 34, sx + 380 / z, sy + 26), fill=OUTLINE)
    f.paste(layer, (0, 0), layer)


def track(f, run):
    """流れる枕木と、左の崖ぎわの柱。run: 進んだ距離"""
    d = ImageDraw.Draw(f)
    gap = 0.62
    for i in range(6, -1, -1):
        z = 0.80 + (i + 1) * gap - run % gap
        if z < 3.4:
            d.polygon([CAM.at(-250, z), CAM.at(195, z), CAM.at(195, z + 0.14), CAM.at(-250, z + 0.14)], fill=RAIL)
    for i in range(3, -1, -1):
        z = 0.75 + (i + 1) * 2.0 - run % 2.0
        if z < 6:
            (x0, y0), (x1, y1) = CAM.at(-660, z, 620), CAM.at(-600, z)
            d.rectangle((x0, y0, x1, y1), fill=WOOD, outline=OUTLINE, width=max(3, int(9 / z)))


SPEED = 1.3


def cut_a(A, t):
    """乗り場: 1.2 秒に車が動き出す。2.5 秒に ↑。3.2 秒に跳んで、3.75 秒に乗る"""
    f = A.bg.copy()
    track(f, 0.35)
    zc = 1.62 + (0.30 * (t - 1.2) + 0.05 * (t - 1.2) ** 2 if t > 1.2 else 0)
    shake = 5 * math.sin(t * 40) if 0.8 < t < 1.6 else 0
    if t >= 3.75:
        ride(A, f, z=zc, hop=-14 * math.exp(-7 * (t - 3.75)))
        return f
    put_car(f, A.car[0], shake, zc)
    if t < 3.2:
        CAM.put(f, A.hero.draw(t * STEP), 0, 0.90 + 0.15 * t, **HERO)
    else:
        k = (t - 3.2) / 0.55
        z0 = 0.90 + 0.15 * 3.2
        s = A.pose["jump"]
        CAM.put(f, s, 0, z0 + (zc - z0) * k, width=s.width * POSE, foot=s.height - 6, up=DECK * k + 80 * math.sin(math.pi * k), shadow=0)
    return f


def cut_b(A, t):
    """傾く: 1.3 秒から車が左へ傾く。2.0 秒に →。3.2 秒に右へ体重をかけると戻る"""
    f = A.bg.copy()
    track(f, t * SPEED)
    back = ease(t, 3.2, 3.6)
    tilt = 15 * ease(t, 1.2, 2.3) + (1.5 * math.sin(t * 17) if t > 1.4 else 0)
    if t > 3.2:
        tilt = 15 * (1 - ease(t, 3.25, 3.7)) - (5 * math.exp(-5 * (t - 3.7)) * math.cos(14 * (t - 3.7) - math.pi / 2) if t > 3.7 else 0)
    slide = ease(t, 1.4, 2.4)
    ride(A, f, tilt=tilt, hop=5 * math.sin(t * 15), hx=-120 * slide * (1 - back) + 130 * back, lean=-10 * slide * (1 - back) + 16 * back * (1 - ease(t, 3.8, 4.3)))
    return f


def cut_c(A, t):
    """すれ違い: 1.0 秒に上から灯りが見える。2.0 秒に ←。3.45 秒に、右をすれすれに下っていく"""
    f = A.bg.copy()
    track(f, t * SPEED)
    z = RIDE + (3.45 - t) * 1.7

    def other():
        if 0.62 < z < 6.6:
            put_car(f, A.down, 900, z)
            x, y = CAM.at(900, z, 330)                               # 前照灯
            r = 130 / z
            ImageDraw.Draw(f).ellipse((x - r, y - r, x + r, y + r), fill=WHITE, outline=OUTLINE, width=max(2, int(12 / z)))
    e = ease(t, 3.1, 3.35)
    near = 3.3 < t < 3.9
    if z >= RIDE:
        other()
    ride(A, f, hop=5 * math.sin(t * 15) + (9 * math.sin(t * 60) if near else 0), tilt=3 * math.exp(-3 * (t - 3.4)) if t > 3.4 else 0,
         hx=20 - 155 * e, lean=-14 * e * (1 - ease(t, 4.0, 4.4)))
    if z < RIDE:
        other()
    return f


def cut_d(A, t):
    """行き止まり: 前から車止めが近づく。2.0 秒にボタン。3.2 秒に手灯り、番小屋の灯りが答えて、3.45 秒に右の線路へ移る"""
    f = A.bg.copy()
    track(f, t * SPEED)
    d = ImageDraw.Draw(f)
    zb = 1.6 + (4.0 - t) * SPEED
    za, zc = zb - 1.1, zb + 0.1
    for dx in (-290, 250):                                           # 右の線路への渡り線
        q = lambda z, w: CAM.at(max(0.0, (z - za) / (zc - za)) * 777 + dx + w, max(z, 0.6))
        d.polygon([q(za, -38), q(za, 38), q(zc, 38), q(zc, -38)], fill=WHITE if t > 3.35 else RAIL)
    for x in (-170, 150):                                            # 車止め
        d.line([CAM.at(x, zb), CAM.at(x, zb, 500)], fill=OUTLINE, width=int(60 / zb))
    (x0, y0), (x1, y1) = CAM.at(-300, zb, 660), CAM.at(300, zb, 380)
    d.rectangle((x0, y0, x1, y1), fill=RED, outline=OUTLINE, width=max(3, int(14 / zb)))
    d.rectangle((x0 + (x1 - x0) * 0.2, y0 + (y1 - y0) * 0.36, x1 - (x1 - x0) * 0.2, y1 - (y1 - y0) * 0.36), fill=WHITE)
    if t > 3.3:                                                      # 番小屋の答え
        flash(d, 872, 325, 80 if int(t * 10) % 2 else 58)
    x = 777 * max(0.0, (RIDE - za) / (zc - za))
    hop = 5 * math.sin(t * 15)
    ride(A, f, x=x, tilt=4 * math.sin(math.pi * ease(t, 3.4, 4.0)), hop=hop, hx=-190, who="lamp" if t >= 3.15 else None)
    if 3.2 <= t < 3.45:
        s = A.pose["lamp"]
        lx, ly = CAM.at(x - 190 + (288 - s.width / 2) * POSE, RIDE, DECK + hop + (s.height - 6 - 131) * POSE)
        flash(ImageDraw.Draw(f), lx, ly, 170 if t < 3.3 else 110)
    return f


GROUND_Y = 880
NET = (73, 146, 146)


def slope(x):
    return 660 - 0.62 * x


def cut_miss(A, t):
    """車から振り落とされ、ふもとの網の山に埋まり、頭にヒトデをのせて顔を出す"""
    f = A.foot.copy()
    land = 1.05
    s = A.small.rotate(32 + 5 * math.sin(t * 20), Image.BICUBIC, expand=True)
    cx = 330 + 420 * t
    if cx < W + 200:
        f.paste(s, (int(cx - s.width / 2), int(slope(cx) - 20 - s.height)), s)
    if t < land:
        k = t / land
        s = A.fall.rotate(25 * math.sin(t * 9), Image.BICUBIC, expand=True)
        x, y = 400 + 380 * k, 330 - 4 * 90 * k * (1 - k) + 430 * k * k
        y0 = int(y - s.height / 2)
        s = s.crop((0, 0, s.width, min(s.height, GROUND_Y - 10 - y0)))
        f.paste(s, (int(x - s.width / 2), y0), s)
    if t > 1.6:
        g = A.face.rotate(3 * math.sin(t * 7), Image.BICUBIC)
        y = int(GROUND_Y - 20 + 420 * (1 - ease(t, 1.7, 2.1)) + 8 * math.sin(t * 5))
        g = g.crop((0, 0, g.width, min(g.height, GROUND_Y - 10 - y + g.height)))    # 地面より下は隠す
        f.paste(g, (780 - 396, y - A.face.height), g)
    d = ImageDraw.Draw(f)
    sq = 0.28 * math.exp(-5 * (t - land)) * math.cos(16 * (t - land)) if t > land else 0
    for x, w, h in ((610, 210, 190), (950, 210, 185), (780, 270, 125)):       # 網の山
        w, h = w * (1 + 0.5 * sq), h * (1 - sq)
        d.chord((x - w, GROUND_Y - h, x + w, GROUND_Y + h), 180, 360, fill=NET, outline=OUTLINE, width=10)
        for q in (0.34, 0.68):
            d.arc((x - w * q, GROUND_Y - h, x + w * q, GROUND_Y + h), 180, 360, fill=WHITE, width=14)
    for x, y in ((470, 60), (640, 50), (900, 60), (1090, 50)):                # 浮き
        d.ellipse((x - 38, GROUND_Y - y - 38, x + 38, GROUND_Y - y + 38), fill=ORANGE, outline=OUTLINE, width=9)
    if land <= t < land + 0.9:                                                # はね飛ぶ浮き
        k = (t - land) / 0.9
        for i in (-2, -1, 1, 2):
            x, y = 780 + i * 190 * k, GROUND_Y - 150 - 400 * 4 * k * (1 - k) * (0.7 + 0.15 * abs(i))
            d.ellipse((x - 36, y - 36, x + 36, y + 36), fill=ORANGE, outline=OUTLINE, width=9)
    return f


def foot() -> Image.Image:
    """失敗の背景。色は MSX の 1 色でぴったり出る値(36.4 の倍数)"""
    f = Image.new("RGB", (W, H), (36, 73, 146))
    d = ImageDraw.Draw(f)
    d.polygon([(0, slope(0)), (W, slope(W)), (W, H), (0, H)], fill=(0, 73, 109))
    d.line([(0, slope(0) - 6), (W, slope(W) - 6)], fill=OUTLINE, width=26)
    d.rectangle((0, GROUND_Y - 10, W, H), fill=(0, 0, 73))
    return f


def starfish(d, x, y, r):
    pts = [(x + math.sin(k * math.pi / 5 + 0.15) * (r if k % 2 == 0 else r * 0.46), y - math.cos(k * math.pi / 5 + 0.15) * (r if k % 2 == 0 else r * 0.46)) for k in range(10)]
    d.polygon(pts, fill=ORANGE)
    d.line(pts + pts[:2], fill=OUTLINE, width=13, joint="curve")


class Art:
    def __init__(self):
        self.bg, self.hero, self.fall, self.foot = background("s03_track.png"), Hero(), falling(), foot()
        d = ImageDraw.Draw(self.bg)                                  # 番小屋(下ごしらえで消えるので描き直す)
        d.rectangle((812, 262, 932, 372), fill=RAIL)
        d.polygon([(790, 268), (872, 205), (954, 268)], fill=OUTLINE)
        d.rectangle((842, 292, 902, 346), fill=ORANGE)
        self.car, self.down = car_art(TEAL), car_art(RUST)[0]
        self.small = self.car[0].crop((255, 45, 1281, 995)).resize((330, 330), Image.LANCZOS)
        self.pose = {"jump": pose((400, 106, 712, 892), [(120, 60), (240, 0)]),
                     "lamp": pose((1146, 100, 1496, 938), [(150, 837), (250, 837), (180, 20)])}
        self.face = upset()
        starfish(ImageDraw.Draw(self.face), 400, 205, 150)


def wheels(s, a, b, vol=0.22):
    """車輪の音(2 つ続けて打つ)と低いうなり"""
    s.add(a, b - a, vol, 60, 52, attack=0.3, decay=0.4)
    while a < b - 0.1:
        s.add(a, 0.07, vol, 9, 170), s.add(a + 0.11, 0.07, vol * 0.8, 9, 150)
        a += 0.48


def sfx_a(s):
    s.steps(0.0, 3.2)
    for t0 in (0.6, 0.85):                                           # 発車の鐘
        s.add(t0, 0.7, 0.45, 2, 1320, decay=5)
    s.add(1.15, 0.4, 0.5, 20, 80)
    wheels(s, 1.3, 5.0, 0.18)
    s.add(3.2, 0.35, 0.35, 3, attack=0.12)
    s.add(3.75, 0.3, 0.8, 24, 85)


def sfx_b(s):
    wheels(s, 0.0, 4.5)
    for t0 in (1.3, 1.8, 2.3, 2.8):                                  # きしみ
        s.add(t0, 0.4, 0.32, 3, 480, attack=0.1, decay=2)
    s.add(3.65, 0.4, 0.9, 24, 75)


def sfx_c(s):
    wheels(s, 0.0, 4.5)
    for t0 in (1.1, 1.6, 2.1, 2.6):                                  # 下りの車の鐘
        s.add(t0, 0.4, 0.15 + 0.12 * (t0 - 1.1), 2, 1180, decay=5)
    s.add(2.3, 1.9, 0.75, 10, 70, attack=1.1, decay=1.5)


def sfx_d(s):
    wheels(s, 0.0, 4.0)
    for t0 in (1.0, 1.5, 2.0, 2.5):                                  # 危険の知らせ
        s.add(t0, 0.22, 0.3, 3, 620, decay=2)
    s.add(3.2, 0.5, 0.5, 2, 880)
    s.add(3.35, 0.25, 0.8, 14, 210)
    s.add(3.5, 0.5, 0.5, 5, 300, attack=0.05, decay=2)


def sfx_miss(s):
    s.add(0.0, 0.6, 0.5, 8, 150, decay=1)
    s.add(0.35, 0.65, 0.35, 4, 700, attack=0.05, decay=2)
    s.add(1.05, 0.5, 0.9, 40, 70)
    for t0 in (1.75, 1.95, 2.1):                                     # 浮きが落ちる
        s.add(t0, 0.1, 0.35, 4, 520)


if __name__ == "__main__":
    build(__doc__, Art, {"a": (cut_a, sfx_a, 5.0), "b": (cut_b, sfx_b, 4.5), "c": (cut_c, sfx_c, 4.5),
                         "d": (cut_d, sfx_d, 4.0), "miss": (cut_miss, sfx_miss, 3.5)},
          {"s03": "abcd", "s03_miss": ["miss"]})
