#!/usr/bin/env python3
"""openMSX の録画 2 本(256×192 の画面)を左右に並べた 60fps の動画を作る。SC3 とずらし表示の見比べ用。

  .venv/bin/python tools/make_pair.py --left A/screen.avi --right B/screen.avi \
      --left-label "..." --right-label "..." --out dist/x.mp4

録画は tools/openmsx_check.py --record で作る。画面の書き換え 1 回が録画の 1 コマなので、コマを間引いたり
足したりせず、そのまま 60fps の 1 コマにする(59.92 → 60。20 秒で 26ms だけ速い)。音は右の録画の音。
"""
import argparse
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FONT = "/System/Library/Fonts/Hiragino Sans GB.ttc"
W, H, TOP, GAP = 768, 576, 44, 16          # 3 倍に拡大、見出しの高さ、間


def main():
    ap = argparse.ArgumentParser()
    for k in ("left", "right", "left-label", "right-label", "out"):
        ap.add_argument(f"--{k}", required=True)
    a = ap.parse_args()
    im = Image.new("RGB", (W * 2 + GAP, H + TOP))
    d = ImageDraw.Draw(im)
    font = ImageFont.truetype(FONT, 26) if Path(FONT).exists() else ImageFont.load_default()
    for x, s in ((8, a.left_label), (W + GAP + 8, a.right_label)):
        if d.textlength(s, font=font) > W - 16:
            raise SystemExit(f"見出しが長すぎます: {s}")
        d.text((x, 6), s, font=font, fill="white")
    crop = f"settb=1/60,setpts=N,crop=256:192:32:24,scale={W}:{H}:flags=neighbor"
    with tempfile.TemporaryDirectory() as t:
        bg = Path(t) / "bg.png"
        im.save(bg)
        subprocess.run(
            ["ffmpeg", "-v", "error", "-y", "-loop", "1", "-r", "60", "-i", str(bg), "-i", a.left, "-i", a.right,
             "-filter_complex", f"[1:v]{crop}[l];[2:v]{crop}[r];[0:v][l]overlay=0:{TOP}:shortest=1[m];"
                                f"[m][r]overlay={W + GAP}:{TOP}:shortest=1[v]",
             "-map", "[v]", "-map", "2:a", "-r", "60", "-c:v", "libx264", "-preset", "medium", "-crf", "14",
             "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", a.out], check=True)
    print(a.out)


if __name__ == "__main__":
    main()
