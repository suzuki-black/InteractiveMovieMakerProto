#!/usr/bin/env python3
"""シーン 4(地下の水路)の動画を作る。

    .venv/bin/python tools/anim_s04.py            games/main/clips/ に s04.mp4 と s04_miss.mp4 を作る

動きの時刻は games/main/game.toml の指示(2.5 ↓・5.9 ←・9.2 ボタン・12.6 ↑・16.0 →)に合わせてある。
"""
from __future__ import annotations

import math

from PIL import Image, ImageDraw

from anim_lib import H, OUTLINE, POSE, REF, W, Camera, Hero, background, build, cutout, ease, falling, flash, pose, prop, recolor, splash, upset

CAM = Camera(688, 592, 430)
WATER, FOAM, DARK = (0, 109, 109), (219, 219, 219), (0, 0, 0)
STONE, SHADE, IRON = (109, 73, 73), (73, 73, 73), (182, 109, 73)
SPEED = 1.6
SIZE = 0.8                             # 舟の上のイサリの大きさ(奥行き 1 の人に対して)
DECK = 250                             # 舟の底から、足を置く所までの高さ
LEVEL = 966                            # 舟の浮く所の画面の高さ


def canal(d, z0=0.9, z1=7.4, right=778):
    d.polygon([CAM.at(-778, z0), CAM.at(right, z0), CAM.at(right, z1), CAM.at(-778, z1)], fill=WATER)


def flow(f, run):
    """手前へ流れてくるアーチの骨と、水面の光"""
    d = ImageDraw.Draw(f)
    gap = 2.6
    for i in range(2, -1, -1):
        z = 0.7 + (i + 1) * gap - run % gap
        if z < 6.5:
            arc = [(-850, 60), (-850, 700), (-700, 920), (-380, 1050), (0, 1090), (380, 1050), (700, 920), (850, 700), (850, 60)]
            d.line([CAM.at(x, z, u) for x, u in arc], fill=OUTLINE, width=int(70 / z), joint="curve")
    for i in range(7, -1, -1):
        z = 0.85 + (i + 1) * 0.8 - run % 0.8
        x = (-560, 470, -330, 600, -640, 330)[(i + int(run / 0.8)) % 6]
        if z < 4.5:
            d.polygon([CAM.at(x - 90, z), CAM.at(x + 90, z), CAM.at(x + 70, z + 0.07), CAM.at(x - 70, z + 0.07)], fill=(73, 146, 146))


def boat(A, f, x=0.0, who=None, hx=0.0, lean=0.0, tilt=0.0, sink=0.0, bob=0.0, lift=0.0):
    """舟とイサリ。x: 画面の中央からのずれ。who: ポーズの名前(None = 立つ、"" = 乗っていない)"""
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    cx, by = 688 + x, LEVEL + 50 + bob + sink
    b = A.boat
    layer.paste(b, (int(cx - b.width / 2), int(by - b.height)), b)
    if who != "":
        if who is None:
            s = A.hero.draw(None, lean)
            k, foot = 0.8 * SIZE, 1038
        else:
            s, k = A.pose[who], POSE * SIZE
            foot = s.height - 6
        s = s.resize((int(s.width * k), int(s.height * k)), Image.LANCZOS)
        layer.paste(s, (int(cx + hx - s.width / 2), int(by - DECK - lift - foot * k)), s)
    s = A.stern
    layer.paste(s, (int(cx - s.width / 2), int(by - s.height)), s)
    if tilt:
        layer = layer.rotate(tilt, Image.BICUBIC, center=(cx, by - 60))
    f.paste(layer, (0, 0), layer)
    d = ImageDraw.Draw(f)
    top = LEVEL + 6
    d.polygon([(cx - 330, H)] + [(cx + i * 30, top + 7 * math.sin(i * 1.3 + bob)) for i in range(-11, 12)] + [(cx + 330, H)], fill=WATER)
    for s in (-1, 1):                                                # 舟が分ける水
        d.polygon([(cx + s * 235, top - 6), (cx + s * 350, top + 22), (cx + s * 330, top + 44), (cx + s * 225, top + 20)], fill=FOAM)


def bobbing(t):
    return 9 * math.sin(t * 5)


def cut_a(A, t):
    """低い天井: 0.4 秒から石の梁が近づく。2.5 秒に ↓。3.5 秒に伏せ、3.7 秒に頭の上を過ぎる"""
    f = A.bg.copy()
    run = t * SPEED
    flow(f, run)
    z = 1.0 + (3.75 - t) * SPEED

    def beam():
        if 0.55 < z < 6.6:
            d = ImageDraw.Draw(f)
            q = lambda x, u, zz: CAM.at(x, zz, u)
            if z > 1:
                d.polygon([q(-640, 640, z), q(640, 640, z), q(640, 640, z + 0.6), q(-640, 640, z + 0.6)], fill=OUTLINE)
            gate = [q(-640, 0, z), q(-640, 640, z), q(640, 640, z), q(640, 0, z)]
            d.polygon([q(-1000, 0, z), *gate, q(1000, 0, z), q(1000, 1300, z), q(-1000, 1300, z)], fill=STONE)
            d.line(gate, fill=OUTLINE, width=int(34 / z))
            for x in (-430, 0, 430):
                d.line([q(x, 660, z), q(x, 1300, z)], fill=SHADE, width=int(30 / z))
    if z >= 1:
        beam()
    low = 3.45 <= t < 4.3
    boat(A, f, who="crouch" if low else None, bob=bobbing(t), tilt=1.5 * math.sin(t * 3.1))
    if z < 1:
        beam()
    return f


def cut_b(A, t):
    """分かれ道: 右は滝。1.3 秒に ←。2.4 秒から左へ舵を切る"""
    f = A.bg.copy()
    run = (4.6 + t) * SPEED
    flow(f, run)
    d = ImageDraw.Draw(f)
    zp = 1.15 + max(-0.75, (2.95 - t) * 1.45)
    ze = zp + 0.5
    if ze < 7:                                                       # 右の流れは、壁の少し先で落ちている
        d.polygon([CAM.at(60, ze), CAM.at(778, ze), CAM.at(778, 7.4), CAM.at(60, 7.4)], fill=DARK)
        d.line([CAM.at(60, ze), CAM.at(790, ze)], fill=FOAM, width=int(110 / ze))
        for i in range(6):                                           # 水けむり
            x, y = CAM.at(170 + i * 110, ze + 0.15, 70 + 60 * math.sin(t * 9 + i * 2))
            r = 135 / ze
            d.ellipse((x - r, y - r, x + r, y + r), fill=(146, 182, 182))
    if zp > 0.5:                                                     # 分かれ目の壁
        d.polygon([CAM.at(-130, zp), CAM.at(-130, 7.4), CAM.at(-130, 7.4, 1000), CAM.at(-130, zp, 1300)], fill=SHADE)
        (x0, y0), (x1, y1) = CAM.at(-130, zp, 1300), CAM.at(130, zp)
        d.rectangle((x0, y0, x1, y1), fill=STONE, outline=OUTLINE, width=int(22 / zp))
    e = ease(t, 2.35, 3.0)
    boat(A, f, x=-200 + 60 * ease(t, 0.8, 2.3) - 340 * e, bob=bobbing(t), tilt=-3 * ease(t, 1.0, 2.0) * (1 - e) + 8 * math.sin(math.pi * e), lean=-10 * math.sin(math.pi * e))
    return f


def cut_c(A, t):
    """大ガニ: 0.3 秒に水から出てくる。1.2 秒にボタン。2.35 秒に手灯り、ひるんで沈む"""
    f = A.dim.copy()
    flow(f, 8 * SPEED + 0.5 * t)
    c = A.crab
    up = ease(t, 0.2, 0.7) * (1 - ease(t, 2.7, 3.25))
    shy = ease(t, 2.4, 2.7)
    s = c.resize((int(c.width * (1 - 0.18 * shy)), int(c.height * (1 - 0.10 * shy))), Image.LANCZOS).rotate(5 * math.sin(t * (22 if shy > 0 else 7)), Image.BICUBIC, expand=True)
    cx, base = 900 + 190 * shy, 835
    top = int(base - s.height * up + 30)
    vis = s.crop((0, 0, s.width, max(1, base - top)))
    if up > 0.02:
        f.paste(vis, (int(cx - s.width / 2), top), vis)
        d = ImageDraw.Draw(f)
        for i in range(-3, 4):
            x = cx + i * 95
            d.ellipse((x - 62, base - 26 + 8 * math.sin(t * 8 + i), x + 62, base + 22), fill=FOAM if i % 2 else WATER)
    lamp = 2.3 <= t < 3.3
    boat(A, f, x=-330, who="lamp" if lamp else None, bob=bobbing(t), tilt=1.5 * math.sin(t * 3))
    if 2.35 <= t < 2.75:
        flash(ImageDraw.Draw(f), 688 - 330 + (288 - 175) * POSE * SIZE, LEVEL + 50 - DECK - 701 * POSE * SIZE + bobbing(t), 210 if t < 2.5 else 130)
    return f


def ladder(d, x, y0, y1, off=0.0):
    for s in (-70, 70):
        d.line([(x + s, y0), (x + s, y1)], fill=OUTLINE, width=38)
        d.line([(x + s, y0), (x + s, y1)], fill=IRON, width=22)
    y = y1 - 40 - off % 110
    while y > y0:
        d.line([(x - 66, y), (x + 66, y)], fill=IRON, width=24)
        y -= 110


def climber(A, f, x, hand, t, moving=True):
    s = A.climb[int(t * 5) % 2 if moving else 0]
    f.paste(s, (int(x - s.width / 2), int(hand)), s)


def cut_d(A, t):
    """沈む舟: 0.3 秒から水が入る。上からはしごが見える。1.2 秒に ↑。2.35 秒につかんで登る"""
    f = A.bg.copy()
    flow(f, 11.4 * SPEED)
    d = ImageDraw.Draw(f)
    lx = 850
    d.polygon([(lx - 190, 0), (lx + 190, 0), (lx + 150, 60), (lx - 150, 60)], fill=DARK)
    ladder(d, lx, 0, 560)
    sink = 120 * ease(t, 0.4, 2.2) + 330 * ease(t, 2.4, 3.2)
    on = t >= 2.35
    boat(A, f, who="" if on else None, sink=sink, tilt=-9 * ease(t, 0.5, 2.0), bob=bobbing(t), lean=6 * ease(t, 0.8, 2.0))
    if on:
        k = min(1.0, (t - 2.35) / 0.3)
        climber(A, f, 688 + (lx - 688) * k, 380 - 190 * k - 230 * max(0.0, t - 2.65), t, k >= 1)
    d = ImageDraw.Draw(f)
    for i in range(5):                                               # あぶく
        p = (t * 1.3 + i * 0.37) % 1
        if t > 0.6:
            x, r = 688 + (i - 2) * 105, 26 * (1 - p) + 8
            d.ellipse((x - r, LEVEL - 10 - 60 * p - r, x + r, LEVEL - 10 - 60 * p + r), fill=FOAM)
    return f


def cut_e(A, t):
    """たて穴: 下から水が上がってくる。1.2 秒に →。2.35 秒に右の丸い扉へ飛びこむ"""
    f = A.shaft.copy()
    d = ImageDraw.Draw(f)
    lx, dx, dy = 470, 1010, 470
    ladder(d, lx, 0, H, t * 150)
    d.ellipse((dx - 205, dy - 215, dx + 205, dy + 215), fill=DARK, outline=OUTLINE, width=16)
    open_ = 0.72 * ease(t, 0.3, 0.8) + 0.10 * ease(t, 2.2, 2.35) - 0.82 * ease(t, 2.8, 3.0)
    s = A.door.resize((max(20, int(A.door.width * (1 - open_))), A.door.height), Image.LANCZOS)
    f.paste(s, (int(dx - A.door.width / 2 - 8), int(dy - s.height / 2)), s)
    jump = (t - 2.35) / 0.45
    if 0 <= jump < 1:
        s = A.pose["jump"]
        k = 0.80 - 0.42 * jump
        s = s.resize((int(s.width * k), int(s.height * k)), Image.LANCZOS)
        x, y = lx + (dx - lx) * jump, 460 - 150 * math.sin(math.pi * jump) + 20 * jump
        f.paste(s, (int(x - s.width / 2), int(y - s.height / 2)), s)
    elif jump < 0:
        climber(A, f, lx, 190, t)
    d = ImageDraw.Draw(f)
    y0 = 1010 - 300 * ease(t, 0.2, 3.2) - 60 * ease(t, 2.4, 3.2)
    wave = [(x, y0 + 16 * math.sin(x / 70 + t * 6)) for x in range(0, W + 40, 31)]
    d.polygon([(0, H)] + wave + [(W + 40, H)], fill=WATER)
    d.line(wave, fill=FOAM, width=24)
    return f


SEA = 700


def cut_miss(A, t):
    """排水口から水と一緒に飛び出して海へ落ち、頭にカニをのせて顔を出す"""
    f = A.out.copy()
    d = ImageDraw.Draw(f)
    reach = ease(t, 0.15, 0.7)
    if reach > 0:                                                    # 吹き出す水
        n = max(2, int(23 * reach) + 1)
        mid = [(290 + 26 * i, 330 + 0.98 * i * i) for i in range(n)]
        wob = lambda i: 8 * math.sin(i * 0.9 - t * 25)
        thin = 1 - 0.55 * ease(t, 1.6, 2.6)
        d.polygon([(x, y - 78 * thin + wob(i)) for i, (x, y) in enumerate(mid)] + [(x, y + 78 * thin + wob(i)) for i, (x, y) in reversed(list(enumerate(mid)))], fill=FOAM)
        d.polygon([(x, y - 40 * thin + wob(i)) for i, (x, y) in enumerate(mid)] + [(x, y + 40 * thin + wob(i)) for i, (x, y) in reversed(list(enumerate(mid)))], fill=(0, 109, 146))
    d.ellipse((90, 190, 330, 470), outline=SHADE, width=34)
    k = (t - 0.4) / 0.85
    if 0 <= k < 1:
        s = A.fall.rotate(25 * math.sin(t * 9), Image.BICUBIC, expand=True)
        z = 0.45 + 0.55 * min(1, k * 2)
        s = s.resize((int(s.width * z), int(s.height * z)), Image.LANCZOS)
        x, y = 290 + 560 * k, 330 - 4 * 130 * k * (1 - k) + 420 * k * k
        f.paste(s, (int(x - s.width / 2), int(y - s.height / 2)), s)
    if t > 1.7:
        g = A.face.rotate(3 * math.sin(t * 7), Image.BICUBIC)
        y = int(SEA + 130 + 380 * (1 - ease(t, 1.75, 2.2)) + 12 * math.sin(t * 3.4))
        f.paste(g, (860 - 396, y - g.height), g)
    d = ImageDraw.Draw(f)
    if t > 0.5:
        top = SEA + 60
        d.polygon([(0, H), (0, top)] + [(x, top + 9 * math.sin(x / 48 + t * 3)) for x in range(0, W + 40, 20)] + [(W + 40, H)], fill=(0, 109, 146))
    splash(d, 850, SEA + 70, (t - 1.2) / 0.6)
    splash(d, 860, SEA + 70, (t - 1.75) / 0.5, 0.7)
    return f


def outfall() -> Image.Image:
    """失敗の背景。色は MSX の 1 色でぴったり出る値(36.4 の倍数)"""
    f = Image.new("RGB", (W, H), (36, 73, 146))
    d = ImageDraw.Draw(f)
    d.rectangle((0, SEA, W, H), fill=(0, 109, 146))
    d.polygon([(0, 0), (520, 0), (430, 260), (470, 480), (400, SEA + 40), (0, SEA + 40)], fill=(73, 73, 109))
    d.ellipse((90, 190, 330, 470), fill=DARK)
    return f


def shaft() -> Image.Image:
    """たて穴の壁(大きな石)"""
    f = Image.new("RGB", (W, H), (73, 73, 73))
    d = ImageDraw.Draw(f)
    for y in (250, 690):
        d.line([(0, y), (W, y)], fill=(36, 36, 36), width=26)
    for x, y0, y1 in ((230, 0, 250), (760, 250, 690), (160, 690, H), (1240, 690, H)):
        d.line([(x, y0), (x, y1)], fill=(36, 36, 36), width=26)
    return f


class Art:
    def __init__(self):
        self.bg, self.hero, self.fall = background("s04_tunnel.png"), Hero(), falling()
        self.bg = self.bg.point([min(255, int(v * 1.55)) for v in range(256)] * 3)
        canal(ImageDraw.Draw(self.bg))
        self.dim = self.bg.point([int(v * 0.62) for v in range(256)] * 3)
        canal(ImageDraw.Draw(self.dim))
        self.shaft, self.out = shaft(), outfall()
        self.boat = prop("boat", 1.75)
        self.stern = self.boat.copy()                                # 手前の板(足を隠す)
        self.stern.paste((0, 0, 0, 0), (0, 0, self.boat.width, 268))
        self.stern = self.stern.crop((0, 0, self.boat.width, self.boat.height))
        self.crab, self.door = prop("crab", 2.0), prop("door", 1.25)
        self.pose = {"crouch": pose((28, 512, 348, 938)), "jump": pose((400, 106, 712, 892), [(120, 60), (240, 0)]),
                     "lamp": pose((1146, 100, 1496, 938), [(150, 837), (250, 837), (180, 20)])}
        c = cutout(Image.open(REF / "isari_sheet2.png"), (136, 502, 300, 1004), [(0, 0), (163, 0), (0, 501), (163, 501), (82, 20), (150, 450), (4, 300)])
        c = recolor(c).resize((203, 622), Image.LANCZOS)
        self.climb = [c, c.transpose(Image.Transpose.FLIP_LEFT_RIGHT)]
        self.face = upset()
        s = prop("crab", 0.68)
        self.face.alpha_composite(s, (396 - s.width // 2, 312 - s.height))


def river(s, a, b, vol=0.2):
    s.add(a, b - a, vol, 6, attack=0.2, decay=0.3)


def sfx_a(s):
    river(s, 0.0, 4.6)
    s.add(1.6, 2.6, 0.7, 40, 46, attack=1.8, decay=1.2)
    s.add(3.7, 0.5, 0.5, 4, attack=0.1)


def sfx_b(s):
    river(s, 0.0, 3.4)
    s.add(0.2, 3.1, 0.75, 9, attack=1.9, decay=0.8)                  # 滝
    s.add(2.4, 0.5, 0.5, 4, attack=0.1)


def sfx_c(s):
    river(s, 0.0, 3.4, 0.12)
    s.add(0.25, 0.5, 0.8, 8, 90)
    for t0 in (0.8, 1.0, 1.4, 1.6, 2.0, 2.15):                       # はさみの音
        s.add(t0, 0.07, 0.5, 2, 900)
    s.add(2.35, 0.5, 0.5, 2, 880)
    s.add(2.75, 0.6, 0.7, 7, 80)


def sfx_d(s):
    river(s, 0.0, 3.4, 0.14)
    for i in range(12):                                              # あぶく
        s.add(0.5 + i * 0.22, 0.12, 0.35, 5, 190 + 60 * (i % 3), decay=3)
    s.add(2.35, 0.2, 0.5, 6, 330)
    for t0 in (2.8, 3.0, 3.2):
        s.add(t0, 0.08, 0.35, 4, 420)


def sfx_e(s):
    s.add(0.0, 3.2, 0.7, 7, attack=2.2, decay=0.5)
    for i in range(11):
        s.add(0.1 + i * 0.2, 0.08, 0.3, 4, 420)
    s.add(0.35, 0.5, 0.35, 3, 360, attack=0.1, decay=2)
    s.add(2.35, 0.4, 0.4, 3, attack=0.15)
    s.add(2.98, 0.22, 1.0, 18, 95)


def sfx_miss(s):
    s.add(0.0, 1.8, 0.8, 5, attack=0.3, decay=1.5)
    s.add(0.4, 0.8, 0.35, 4, 700, attack=0.05, decay=2)
    s.add(1.2, 0.6, 0.9, 12, 70)
    for t0 in (2.4, 2.6, 2.9, 3.1):
        s.add(t0, 0.07, 0.45, 2, 900)


if __name__ == "__main__":
    build(__doc__, Art, {"a": (cut_a, sfx_a, 4.6), "b": (cut_b, sfx_b, 3.4), "c": (cut_c, sfx_c, 3.4),
                         "d": (cut_d, sfx_d, 3.4), "e": (cut_e, sfx_e, 3.2), "miss": (cut_miss, sfx_miss, 3.5)},
          {"s04": "abcde", "s04_miss": ["miss"]})
