#!/usr/bin/env python3
"""今の SC3 と、ずらし表示の SC3 を左右に並べた 60fps の動画を PC で作る。

  .venv/bin/python experiments/sc3shift/video.py samples/original_v2.mp4 --out dist/sc3shift_illust.mp4

MSX の画面の書き換え(60 回/秒)ごとに 1 コマにするので、2 枚が交互に出る様子(ちらつき)もそのまま入る。
60 回/秒で再生できないと、ちらつき方が変わる。絵は 24fps で更新する。
"""
import argparse
import subprocess
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from make import H, LUM, W, block_ids, gam, lin, modes, palette, ROOT

FONT = "/System/Library/Fonts/Hiragino Sans GB.ttc"
SHIFT = [(0, 0), (2, 2)]
IDS = [block_ids(*s).ravel() for s in SHIFT]
NB = 64 * 49
SCALE = 3
LABELS = {
    "ja": ("今の SC3(24fps)", "ずらし表示(斜め 2 ドット、毎秒 60 回交互)"),
    "en": ("Normal SCREEN 3 (64x48)", "Shifted: 2 images swapped at 60Hz (PC simulation)"),
}


def init(pal_rgb):
    """2 色の平均の色の表(16×16)を先に作っておく。"""
    global PAL, MIX, FL
    PAL = pal_rgb / 255.
    pl = lin(PAL)
    MIX = gam((pl[:, None] + pl[None]) / 2)
    y = PAL @ LUM
    FL = 0.15 * (y[:, None] - y[None]) ** 2


def best(t, ids, other, w):
    """ブロックごとに、もう 1 枚の色との平均が元の絵に近くなる色を選ぶ。other=None は 1 枚だけのとき。"""
    err = np.empty((NB, 16))
    for c in range(16):
        m, f = (PAL[c], 0) if other is None else (MIX[c][other], FL[c][other])
        err[:, c] = np.bincount(ids, (((t - m) ** 2).sum(-1) + f) * w, NB)
    return err.argmin(1)


def work(img):
    t = img.reshape(-1, 3) / 255.
    one = np.ones(W * H)
    w = np.tile(np.arange(W) >= 8, H).astype(float)      # 左 8 ドットは隠れる
    now = best(t, IDS[0], None, one)[IDS[0]]
    a = best(t, IDS[0], None, w)[IDS[0]]
    b = None
    for _ in range(4):
        b = best(t, IDS[1], a, w)[IDS[1]]
        a = best(t, IDS[0], b, w)[IDS[0]]
    return [x.reshape(H, W).astype(np.uint8) for x in (now, a, b)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input")
    ap.add_argument("--out", required=True)
    ap.add_argument("--start", type=float, default=0)
    ap.add_argument("--sec", type=float, default=20)
    ap.add_argument("--lang", choices=LABELS, default="ja", help="見出しの言語")
    a = ap.parse_args()
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(a.start), "-t", str(a.sec), "-i", str(ROOT / a.input),
                          "-vf", f"fps=24,scale={W}:{H}:flags=area", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"],
                         capture_output=True, check=True).stdout
    fr = np.frombuffer(raw, np.uint8).reshape(-1, H, W, 3)
    pal = modes.palette_to_rgb(palette.choose_palette(list(fr[::12]))).astype(np.uint8)
    with ProcessPoolExecutor(6, initializer=init, initargs=(pal.astype(float),)) as ex:
        res = list(ex.map(work, fr, chunksize=8))

    pw, ph, top = W * SCALE, H * SCALE, 44
    full = np.zeros((ph + top, pw * 2 + 16, 3), np.uint8)
    lab = Image.fromarray(full[:top].copy())
    d = ImageDraw.Draw(lab)
    font = ImageFont.truetype(FONT, 26) if Path(FONT).exists() else ImageFont.load_default()
    d.text((8, 6), LABELS[a.lang][0], font=font, fill="white")
    d.text((pw + 24, 6), LABELS[a.lang][1], font=font, fill="white")
    full[:top] = np.asarray(lab)
    out = ROOT / a.out
    out.parent.mkdir(parents=True, exist_ok=True)
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s",
                            f"{full.shape[1]}x{full.shape[0]}", "-r", "60", "-i", "-", "-c:v", "libx264", "-preset",
                            "veryfast", "-crf", "14", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out)],
                           stdin=subprocess.PIPE)
    up = lambda ix: pal[ix].repeat(SCALE, 0).repeat(SCALE, 1)
    for tick in range(len(fr) * 60 // 24):
        now, p0, p1 = res[tick * 24 // 60]
        sh = (p0, p1)[tick % 2].copy()
        sh[:, :8] = 0
        full[top:, :pw] = up(now)
        full[top:, pw + 16:] = up(sh)
        enc.stdin.write(full.tobytes())
    enc.stdin.close()
    if enc.wait():
        raise SystemExit("ffmpeg が失敗しました")

    show = lambda ix: pal[ix] / 255.
    src = fr / 255.
    psnr = lambda f: np.mean([-10 * np.log10(((f(r) - s)[:, 8:] ** 2).mean()) for r, s in zip(res, src)])
    mix = lambda r: gam((lin(show(r[1])) + lin(show(r[2]))) / 2)
    fl = np.mean([(np.abs((show(r[1]) - show(r[2])) @ LUM)[:, 8:] > .2).mean() for r in res])
    print(f"{a.out}: 今 {psnr(lambda r: show(r[0])):.2f}dB  ずらし {psnr(mix):.2f}dB  明暗差 0.2 超 {fl*100:.1f}%")


if __name__ == "__main__":
    main()
