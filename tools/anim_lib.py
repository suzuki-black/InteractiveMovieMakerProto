"""シーンの動画を、見本の絵(games/main/ref)を部品に分けて動かして作るための共通の部品。

使う側(tools/anim_sNN.py)は、カットごとの関数 fn(art, t) → 画像 と、効果音の関数を書いて build() に渡す。
"""
from __future__ import annotations

import argparse
import math
import subprocess
import tempfile
import wave
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

MAIN = Path(__file__).resolve().parent.parent / "games/main"
REF = MAIN / "ref"
RATE = 22050
W, H = 1364, 1023
OUTLINE = (20, 18, 26)
HERO = dict(width=560, foot=1038)      # Hero.draw の絵を put するときの大きさ


def ease(t: float, a: float, b: float) -> float:
    """t が a から b へ進む間に 0 → 1(なめらかに)"""
    x = min(1.0, max(0.0, (t - a) / (b - a)))
    return x * x * (3 - 2 * x)


def background(name: str) -> Image.Image:
    """細い線(石の目地など)と細かいむらを消して、平らな色にする。
    SC3 の 1 ブロックはこの絵の約 21 ドットなので、それより細い線はざらつきとちらつきになる"""
    im = Image.open(REF / name).convert("RGB").resize((W // 3, H // 3), Image.LANCZOS)
    for _ in range(3):
        im = im.filter(ImageFilter.MedianFilter(7))
    im = im.resize((W, H), Image.LANCZOS)
    return im.quantize(14, method=Image.Quantize.MAXCOVERAGE, kmeans=3, dither=Image.Dither.NONE).convert("RGB")


def recast(name: str, table: dict) -> np.ndarray:
    """背景の色を、近い見本の色ごとに置きかえる。table: {元の色: 新しい色}。
    新しい色を MSX でぴったり出る値(36.4 の倍数)にすると、むらが出ない"""
    a = np.asarray(background(name)).astype(int)
    i = ((a[:, :, None, :] - np.array(list(table))) ** 2).sum(-1).argmin(-1)
    return np.array(list(table.values()))[i].astype(np.uint8)


def cutout(im: Image.Image, box, seeds) -> Image.Image:
    """薄い灰色の地を透明にして切り抜く"""
    c = im.crop(box).convert("RGB")
    key = (255, 0, 255)
    for p in seeds:
        if min(c.getpixel(p)) > 170:
            ImageDraw.floodfill(c, p, key, thresh=45)
    a = c.convert("RGBA")
    px = a.load()
    for y in range(a.height):
        for x in range(a.width):
            if px[x, y][:3] == key:
                px[x, y] = (0, 0, 0, 0)
                continue
            r, g, b, _ = px[x, y]
            if r > 90 and r > 2 * g and r > 2 * b:                 # 上着の赤: 変換で茶色にならないよう、はっきりさせる
                px[x, y] = (min(255, int(r * 1.45)), int(g * 0.7), int(b * 0.8), 255)
    return a


def recolor(c: Image.Image) -> Image.Image:
    """人物の色を isari.png に寄せて 1 色ずつにそろえる(上着の赤・ズボンの緑・箱の青・靴の茶)"""
    green = Image.open(REF / "isari.png").convert("RGB").getpixel((770, 650))
    px = c.load()
    for y in range(c.height):
        for x in range(c.width):
            r, g, b, a = px[x, y]
            if a and g > r + 8 and g > b + 8 and g < 120:
                px[x, y] = (*green, 255) if g > 60 else (r, g, b, 255)
            elif a and r > 70 and r > 1.7 * g and abs(g - b) < 28:
                px[x, y] = (186, 38, 40, 255)
            elif a and b > 120 and b > r + 25:                   # 背中の箱: 灰色に寄らないよう青を強める
                px[x, y] = (84, 146, 200, 255)
            elif a and 95 < r < 160 and r - g > 25 and g - b > 15:
                px[x, y] = (int(r * 1.3), int(g * 1.25), b, 255)
    return c


STEP = 2.5                    # 1 秒の歩数。1 歩 = 4 コマの絵なので、20fps では 1 枚がちょうど 2 コマずつ出る


class Hero:
    """後ろ姿。draw() は 700×1100 の絵で、足元の中央が (350, 1038)。身長 約 870

    走りの絵(isari_run.png)は 1 歩ぶんの 4 コマ。左から 着地・沈む・通過・伸び上がる。
    2・3 コマ目は軸足が逆に描かれているので反転する。着地は、腕の振りがつながるよう上半身だけ反転する。
    残りの 1 歩は全体を反転する。手灯りは反転すると左右が変わるので、あとから右の腰に付ける
    """
    CX = (212, 588, 963, 1353)                            # 4 コマの箱の中央
    HEM = 526                                             # 着地のコマの、上着のすそ

    def __init__(self):
        im = Image.open(REF / "isari_run.png")
        flip = lambda c: c.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        cells = []
        for cx in self.CX:
            seeds = [(0, 0), (359, 0), (0, 769), (359, 769), (180, 5), (180, 768), (4, 600), (355, 600)]
            cells.append(recolor(cutout(im, (cx - 180, 120, cx + 180, 890), seeds)))
        land, y = cells[0].copy(), self.HEM - 120
        land.paste(flip(cells[0]).crop((0, 0, 360, y)), (0, 0))
        half = [land, flip(cells[1]), flip(cells[2]), cells[3]]
        k = 1.17
        self.run = [c.resize((round(360 * k), round(770 * k)), Image.LANCZOS) for c in half + [flip(c) for c in half]]
        self.foot = round((880 - 120) * k)
        ref = Image.open(REF / "isari.png")
        self.stand = cutout(ref, (660, 55, 1010, 945), [(0, 0), (349, 0), (0, 889), (349, 889), (180, 885), (180, 700)])
        px = self.stand.load()                               # 立ち姿は箱の青だけそろえる
        for y in range(self.stand.height):
            for x in range(self.stand.width):
                r, g, b, a = px[x, y]
                if a and b > 120 and b > r + 25:
                    px[x, y] = (84, 146, 200, 255)
        self.lamp = cutout(ref, (12, 480, 100, 665), [(0, 0), (87, 184), (0, 184), (87, 80), (0, 60)])

    def draw(self, step: float | None = None, lean: float = 0) -> Image.Image:
        """step: 歩数(None = 立ち止まる)。lean: 傾き(度)"""
        c = Image.new("RGBA", (700, 1100), (0, 0, 0, 0))
        if step is None:
            c.alpha_composite(self.stand, (350 - self.stand.width // 2, 1038 - 883))
            c.alpha_composite(self.lamp, (438, 635))
        else:
            i = int(step * 4 + 1e-6) % 8
            s = self.run[i]
            c.alpha_composite(s, (350 - s.width // 2, 1038 - self.foot))
            dy = (8, 50, 0, -22)[i % 4]
            c.alpha_composite(self.lamp.rotate(10 * math.sin(math.pi * step), Image.BICUBIC, expand=True), (448, 500 + dy))
        return c.rotate(-lean, Image.BICUBIC, center=(350, 1038)) if lean else c


POSE = 0.941                  # ポーズの絵 1 ドットの、奥行き 1 での大きさ(Hero とそろえる)


def pose(box_, seeds=()) -> Image.Image:
    """ポーズを切り抜き、色を isari.png に寄せる(緑と靴を明るく)"""
    im = Image.open(REF / "isari_poses.png")
    w, h = box_[2] - box_[0], box_[3] - box_[1]
    return recolor(cutout(im, box_, [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1), (0, h // 2), (w - 1, h // 2), *seeds]))


def prop(name: str, k: float) -> Image.Image:
    """小物(props_s04_s08.png・props_s08_s10.png)を切り抜いて k 倍にする。色は MSX の 1 色でぴったり出る値(36.4 の倍数)にそろえる"""
    sheet, b = ("props_s04_s08.png", PROPS[name]) if name in PROPS else ("props_s08_s10.png", PROPS2[name])
    im = Image.open(REF / sheet).convert("RGB")
    c = im.crop(b)
    w, h = c.size
    for y in range(0, h, 6):                               # 薄い灰色の地を、囲まれた所(棚のすき間など)も含めて消す
        for x in range(0, w, 6):
            p = c.getpixel((x, y))
            if min(p) > 195 and max(p) - min(p) < 12:
                ImageDraw.floodfill(c, (x, y), (255, 0, 255), thresh=24)
    clear = (np.asarray(c) == (255, 0, 255)).all(-1)
    c.paste((0, 0, 0), (0, 0), Image.fromarray((clear * 255).astype(np.uint8)))
    c = c.filter(ImageFilter.MedianFilter(5)).quantize(12, method=Image.Quantize.MAXCOVERAGE, kmeans=3, dither=Image.Dither.NONE).convert("RGB")
    a = np.asarray(c).astype(float)                        # 細かいむらを消して、平らな色にする
    v = np.round(np.round(np.minimum(a * 1.12, 255) * 7 / 255) * 255 / 7)
    out = np.dstack([v, np.where(clear, 0, 255)]).astype(np.uint8)
    return Image.fromarray(out, "RGBA").resize((round(w * k), round(h * k)), Image.LANCZOS)


PROPS = {"boat": (16, 156, 364, 446), "crab": (394, 130, 748, 438), "door": (788, 88, 1136, 456), "flower": (1164, 60, 1514, 480),
         "leaf": (20, 622, 368, 914), "shelf": (430, 562, 718, 968), "crate": (798, 648, 1120, 926), "jelly": (1178, 586, 1504, 948)}
PROPS2 = {"ship": (1126, 140, 1526, 408), "lens": (26, 564, 356, 960), "core": (436, 650, 662, 922), "rope": (734, 634, 1090, 952), "cloth": (1122, 630, 1524, 900)}


def flash(d, x, y, r, fill=(225, 225, 230)):
    """手灯りの光"""
    for k in range(12):
        a = k * math.pi / 6
        q = lambda b, m: (x + math.cos(a + b) * r * m, y + math.sin(a + b) * r * m)
        d.polygon([q(-0.14, 0.5), q(0, 1), q(0.14, 0.5)], fill=fill)
    d.ellipse((x - r * 0.55, y - r * 0.55, x + r * 0.55, y + r * 0.55), fill=fill)


BEACON_TURN = 20.0             # 灯台のレンズが 1 周する秒数
BEACON_WIDE = 2.75            # 光の束の広がり(中心から端まで、度)


def beacon(f, lamp, deg, horizon, dist, length, r0, bright, cols=((182, 219, 219), (109, 146, 182))):
    """灯台の光の束 1 本。細い円錐を、奥行きをつけて描く(調べた内容は docs/調査_灯台の光.md)。

    deg: 水平の向き(0 = 右、90 = 手前、180 = 左、270 = 奥)。灯台の光は往復せず、この角度が同じ向きに増え続ける
    lamp: 灯の位置。horizon: 水平線の y。dist: 目から灯台まで。length: 光が見える長さ。r0: レンズの半径
    bright: 明るい色で描く長さ。その先はもやで薄れた色
    cols: 明るい所と薄れた所の色。先の切り口は、円を斜めから見た楕円になる"""
    d = ImageDraw.Draw(f)
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    n = 500
    for i in range(n, -1, -1):
        p = length * (i / n) ** 2                                   # 近い所ほど細かく
        z = dist - p * s
        if z < dist * 0.12:
            continue
        k = dist / z
        x, y = lamp[0] + c * p * k, horizon + (lamp[1] - horizon) * k
        r = (r0 + p * math.tan(math.radians(BEACON_WIDE))) * k
        w = r * max(0.3, abs(s))
        d.ellipse((x - w, y - r, x + w, y + r), fill=cols[p > bright])


def splash(d, x, y, k, size=1.0, fill=(219, 219, 219)):
    """水しぶき。k: 0〜1"""
    if 0 <= k < 1:
        for i in range(-3, 4):
            px, py = x + i * 70 * size * (0.4 + k), y - (300 - 50 * abs(i)) * size * 3.6 * k * (1 - k)
            q = 34 * size * (1 - 0.6 * k)
            d.ellipse((px - q, py - q * 1.5, px + q, py + q * 1.5), fill=fill)


def falling() -> Image.Image:
    """びっくりして落ちる正面の絵(失敗ムービー用)"""
    c = cutout(Image.open(REF / "isari_sheet2.png"), (765, 580, 1125, 920), [(0, 0), (359, 0), (0, 339), (359, 339), (180, 335), (180, 4)])
    return recolor(c).resize((504, 476), Image.LANCZOS)


class Camera:
    """vx, vy: 消える点。ground: 奥行き 1 の地面が、消える点からどれだけ下か"""

    def __init__(self, vx, vy, ground):
        self.vx, self.vy, self.ground = vx, vy, ground

    def at(self, x, z, up=0.0):
        """横 x・高さ up・奥行き z の点の、画面の位置"""
        return self.vx + x / z, self.vy + (self.ground - up) / z

    def put(self, frame, sprite, x, z, width, foot, up=0.0, shadow=0.30):
        """奥行き z の地面の x に置く。width: z = 1 での幅。foot: 部品の中の足元の高さ。up: 浮き。shadow: 影の幅(0 = 無し)"""
        k = width / sprite.width / z
        s = sprite.resize((max(1, int(sprite.width * k)), max(1, int(sprite.height * k))), Image.LANCZOS)
        sx, sy = self.at(x, z)
        if shadow:
            sw = width * shadow / z
            ImageDraw.Draw(frame).ellipse((sx - sw, sy - sw * 0.16, sx + sw, sy + sw * 0.16), fill=(22, 26, 52))
        frame.paste(s, (int(sx - s.width / 2), int(sy - foot * k - up / z)), s)


def shade(im: Image.Image, k: float) -> Image.Image:
    """暗くする(少し青く)。透明な所はそのまま"""
    if im.mode == "RGBA":
        c = shade(im.convert("RGB"), k).convert("RGBA")
        c.putalpha(im.getchannel("A"))
        return c
    m = Image.merge("RGB", [ch.point([int(v * g) for v in range(256)]) for ch, g in zip(im.split(), (k, k, min(1.0, k * 1.35)))])
    return m


def upset() -> Image.Image:
    """びっくり顔で両手を上げた胸から上(864×660)。頭の上に 240 の余白がある。頭の中心は x = 396、髪の上端は y = 280"""
    c = cutout(Image.open(REF / "isari_sheet2.png"), (765, 580, 1125, 755), [(0, 0), (359, 0), (0, 174), (359, 174), (70, 4), (250, 4)])
    f = Image.new("RGBA", (864, 660), (0, 0, 0, 0))
    f.paste(recolor(c).resize((864, 420), Image.LANCZOS), (0, 240))
    return f


def box() -> Image.Image:
    return Image.open(REF / "isari.png").crop((748, 266, 932, 434)).resize((300, 230), Image.LANCZOS)


class Sound:
    """効果音の合成(外の素材は使わない)"""

    def __init__(self, sec: float):
        self.n = round(sec * RATE)
        self.out = np.zeros(self.n + RATE)
        self.rng = np.random.default_rng(1)

    def add(self, t0, dur, vol, lo, tone=0.0, attack=0.005, decay=5.0):
        """雑音(lo: 平均する幅。大きいほど低い)と、高さ tone の音を、t0 秒から足す"""
        m = int(dur * RATE)
        x = np.arange(m) / RATE
        s = np.convolve(self.rng.standard_normal(m + lo), np.ones(lo) / math.sqrt(lo), "valid")[:m] * 0.35
        if tone:
            s = 0.3 * s + np.sin(2 * np.pi * tone * x * (1 - 0.3 * x / dur))
        a = round(t0 * RATE)
        if a < self.n:
            seg = s * vol * np.minimum(1, x / attack) * np.exp(-decay * x / dur)
            self.out[a:a + m] += seg[:len(self.out) - a]

    def note(self, t0, dur, freq, vol=0.3, soft=False):
        """曲の 1 音(オルゴールふう。soft = のばす音)。曲は全部ここで合成する"""
        m = int((dur + 0.6) * RATE)
        x = np.arange(m) / RATE
        w = 2 * np.pi * freq * x
        if soft:
            s = (np.sin(w) + 0.3 * np.sin(2 * w)) * np.minimum(1, x / 0.12) * np.clip((dur + 0.5 - x) / 0.5, 0, 1)
        else:
            s = (np.sin(w) + 0.45 * np.sin(2 * w) * np.exp(-4 * x) + 0.2 * np.sin(4 * w) * np.exp(-9 * x)) * np.minimum(1, x / 0.004) * np.exp(-2.6 * x) * np.clip((dur + 0.6 - x) / 0.2, 0, 1)
        a = round(t0 * RATE)
        if a < self.n:
            self.out[a:a + m] += (s * vol)[:len(self.out) - a]

    def steps(self, a, b, every=1 / STEP):
        while a < b:
            self.add(a, 0.09, 0.30, 12, 95)
            a += every

    def pcm(self) -> bytes:
        return (np.tanh(self.out[:self.n] * 0.9) * 30000).astype("<i2").tobytes()


def _render(job):
    """1 カットを作る(別プロセスで動く)"""
    name, fn, sfx, sec, art_class, fps, tmp = job
    snd = Sound(sec)
    sfx(snd)
    with wave.open(str(Path(tmp) / f"{name}.wav"), "wb") as w:
        w.setparams((1, 2, RATE, 0, "NONE", ""))
        w.writeframes(snd.pcm())
    art = art_class()
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "640x480",
                          "-r", str(fps), "-i", "-", "-c:v", "libx264", "-crf", "8", "-pix_fmt", "yuv420p",
                          str(Path(tmp) / f"{name}.mp4")], stdin=subprocess.PIPE)
    for i in range(round(sec * fps)):
        p.stdin.write(fn(art, i / fps).resize((640, 480), Image.LANCZOS).tobytes())
    p.stdin.close()
    if p.wait():
        raise SystemExit("ffmpeg が失敗しました")


def build(doc: str, art_class, cuts: dict, clips: dict):
    """cuts: {名前: (絵の関数, 音の関数, 秒)}、clips: {動画の名前: [つなぐカット]}"""
    ap = argparse.ArgumentParser(description=doc, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fps", type=int, default=20)
    ap.add_argument("--out", type=Path, default=MAIN / "clips")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        with ProcessPoolExecutor(5) as ex:
            list(ex.map(_render, [(n, *c, art_class, a.fps, tmp) for n, c in cuts.items()]))
        for clip, parts in clips.items():
            for ext in ("mp4", "wav"):
                (Path(tmp) / f"{ext}.txt").write_text("".join(f"file '{n}.{ext}'\n" for n in parts))
            cat = lambda ext: ["-f", "concat", "-safe", "0", "-i", f"{tmp}/{ext}.txt"]
            subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", *cat("mp4"), *cat("wav"), "-map", "0:v", "-map", "1:a",
                            "-c:v", "copy", "-c:a", "aac", "-b:a", "128k", str(a.out / f"{clip}.mp4")], check=True)
