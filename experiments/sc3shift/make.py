#!/usr/bin/env python3
"""SC3 のずらし表示の試作 ROM を作る。

  .venv/bin/python experiments/sc3shift/make.py --pasmo /path/to/pasmo

2 枚の SC3 の絵(相 A・相 B)を毎フレーム交互に出し、相 B を半ブロック(2 ドット)ずらす。
目には 2 枚の光の平均が見えると仮定し、平均が元の絵に近くなるように 2 枚の色を合わせて決める。
  縦: 相 B は R#23 = 2(絵が 2 ドット上へ)。画面の枠は動かない。下の端は 49 行目のブロックで埋める
  横: 相 B は R#27 = 2(絵が 2 ドット右へ)。左端に出る余白は R#25 の MSK(左 8 ドットを隠す)で隠す
出力: build/sc3shift/sc3shift.rom(32KB)と、確かめ用の期待値 expect.npz
"""
import argparse
import subprocess
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from msxvideo import modes, palette  # noqa: E402

W, H, BW, BH = 256, 192, 64, 49
OUT = ROOT / "build" / "sc3shift"
LUM = np.array([.2126, .7152, .0722])
SOURCES = [("samples/original_v2.mp4", 3.3), ("samples/test/photo_pan.mp4", 10)]
# (相の並び(横, 縦の R#23), ちらつきを抑える重み)
SETS = [([(0, 0)], 0), ([(0, 0), (0, 2)], 0), ([(0, 0), (2, 2)], 0), ([(0, 0), (2, 2)], 0.3)]


def lin(x):
    return np.where(x <= .04045, x / 12.92, ((x + .055) / 1.055) ** 2.4)


def gam(x):
    return np.where(x <= .0031308, x * 12.92, 1.055 * np.maximum(x, 1e-9) ** (1 / 2.4) - .055)


def frame(path, t):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", str(ROOT / path), "-frames:v", "1",
                          "-vf", f"scale={W}:{H}:flags=area", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(H, W, 3)


def block_ids(dx, dy):
    y, x = np.mgrid[0:H, 0:W]
    return (y + dy) // 4 * BW + np.maximum(x - dx, 0) // 4


def solve(img, pal, shifts, lam, iters=8):
    t = img / 255.
    pl = lin(pal / 255.)
    n = len(shifts)
    nb = BW * BH
    ids = [block_ids(*s) for s in shifts]
    weight = np.ones((H, W))
    if any(s[0] for s in shifts):
        weight[:, :8] = 0                       # MSK で隠れる
    cols = [np.zeros(nb, int) for _ in shifts]
    for it in range(iters + 1):
        for k in range(n):
            err = np.zeros((nb, 16))
            others = [pl[cols[j]][ids[j]] for j in range(n) if j != k]
            for c in range(16):
                flick = 0
                if it == 0 or n == 1:
                    p = np.broadcast_to(gam(pl[c]), t.shape)
                else:
                    p = gam((sum(others) + pl[c]) / n)
                    flick = lam * (gam(others[0]) @ LUM - gam(pl[c]) @ LUM) ** 2
                e = (((t - p) ** 2).sum(-1) + flick) * weight
                err[:, c] = np.bincount(ids[k].ravel(), e.ravel(), nb)
            cols[k] = err.argmin(1)
    return [c.reshape(BH, BW) for c in cols], [pal[c][i] for c, i in zip(cols, ids)]


def pattern(blocks):
    """49×64 ブロックを SC3 のパターン(2KB)にする。名前 = (文字の行 / 4) × 32 + 列。"""
    out = bytearray(2048)
    for by in range(BH):
        r = by // 2
        for c in range(32):
            out[((r // 4) * 32 + c) * 8 + (r % 4) * 2 + by % 2] = blocks[by, c * 2] << 4 | blocks[by, c * 2 + 1]
    return bytes(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pasmo", default="pasmo")
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    pages, pals, expect = b"", b"", {}
    for si, (path, t) in enumerate(SOURCES):
        img = frame(path, t)
        pal9 = palette.choose_palette([img])
        rgb = modes.palette_to_rgb(pal9).astype(np.float64)
        pals += modes.palette_to_vdp(pal9)
        expect[f"src{si}"] = img
        for mi, (shifts, lam) in enumerate(SETS):
            blocks, views = solve(img, rgb, shifts, lam)
            for b in blocks:
                pages += pattern(b)
            expect[f"v{si}{mi}"] = np.stack(views).astype(np.uint8)
    np.savez_compressed(OUT / "expect.npz", **expect)
    (OUT / "pages.bin").write_bytes(pages)
    (OUT / "pal.bin").write_bytes(pals)
    subprocess.run([a.pasmo, "-I", str(OUT), str(Path(__file__).with_name("sc3shift.asm")),
                    str(OUT / "sc3shift.rom"), str(OUT / "sc3shift.sym")], check=True)
    print(OUT / "sc3shift.rom", (OUT / "sc3shift.rom").stat().st_size)


if __name__ == "__main__":
    main()
