#!/usr/bin/env python3
"""元の動画と、openMSX で録った各モードの再生を並べた比較動画を作る。

  .venv/bin/python tools/make_compare.py samples/original_v2.mp4 --out dist/compare.mp4 \
      --tile "SC3=build/check/original_sc3_256K/screen.avi" --tile "SC5=..." ...

録画は tools/openmsx_check.py --record で作る(openMSX の実際の画面。320x240)。
並べ方は 3 列。1 枚目が元の動画。それぞれの左上に名前を書く(名前は Pillow で絵にして重ねる。
ffmpeg に drawtext が無い作りでも動くように)。
"""
from __future__ import annotations

import argparse
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FONT = "/System/Library/Fonts/Helvetica.ttc"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("original")
    ap.add_argument("--tile", action="append", default=[], help="名前=動画のパス")
    ap.add_argument("--out", required=True)
    ap.add_argument("--cols", type=int, default=3)
    ap.add_argument("--audio", type=int, default=None,
                    help="音を取る動画の番号(0 = 元の動画、1 = 1 つ目の --tile …)。省くと音なし")
    a = ap.parse_args()

    tiles = [("original", a.original)] + [tuple(t.split("=", 1)) for t in a.tile]
    tmp = Path(tempfile.mkdtemp(prefix="msxvideo_cmp_"))
    font = ImageFont.truetype(FONT, 16) if Path(FONT).exists() else ImageFont.load_default()
    cmd = ["ffmpeg", "-v", "error", "-y"]
    for _, p in tiles:
        cmd += ["-i", p]
    n = len(tiles)
    for i, (name, _) in enumerate(tiles):
        im = Image.new("RGBA", (320, 240), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        w = d.textlength(name, font=font)
        d.rectangle([2, 2, 10 + w, 24], fill=(0, 0, 0, 160))
        d.text((6, 4), name, font=font, fill=(255, 255, 255, 255))
        lab = tmp / f"label{i}.png"
        im.save(lab)
        cmd += ["-i", str(lab)]
    parts = []
    for i in range(n):
        parts.append(f"[{i}:v]fps=30,scale=320:240:flags=neighbor,setsar=1,format=rgba[b{i}];"
                     f"[b{i}][{n + i}:v]overlay=0:0,trim=duration=20,setpts=PTS-STARTPTS[v{i}]")
    cols = a.cols
    rows = (n + cols - 1) // cols
    while len(parts) < rows * cols:
        k = len(parts)
        parts.append(f"color=c=black:s=320x240:r=30:d=20,format=rgba[v{k}]")
    layout = "|".join(f"{(k % cols) * 320}_{(k // cols) * 240}" for k in range(rows * cols))
    inputs = "".join(f"[v{k}]" for k in range(rows * cols))
    filt = ";".join(parts) + f";{inputs}xstack=inputs={rows * cols}:layout={layout}[out]"
    cmd += ["-filter_complex", filt, "-map", "[out]"]
    if a.audio is not None:
        cmd += ["-map", f"{a.audio}:a", "-c:a", "aac", "-b:a", "160k"]
    cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", "-t", "20", a.out]
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    try:
        subprocess.run(cmd, check=True)
    finally:
        for f in tmp.iterdir():
            f.unlink()
        tmp.rmdir()
    print(a.out)


if __name__ == "__main__":
    main()
