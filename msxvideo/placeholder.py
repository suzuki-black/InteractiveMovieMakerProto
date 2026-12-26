"""仮の動画(名前と時刻を大きく書いたもの)と、矢印などのスプライトの絵を作る。"""
from __future__ import annotations

import hashlib
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from . import video_io

W, H = 512, 384
FONTS = ("/System/Library/Fonts/Helvetica.ttc", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")
BACK = [(36, 72, 109), (109, 36, 72), (36, 109, 72), (72, 36, 109), (109, 72, 36), (36, 109, 109)]


def _font(size: int):
    for f in FONTS:
        if Path(f).exists():
            return ImageFont.truetype(f, size)
    return ImageFont.load_default(size)


def make(path: Path, name: str, seconds: float, fps: int):
    """平らな背景に、クリップの名前・経過秒・動く円。1 秒ごとに短い音が鳴る。"""
    seed = hashlib.sha256(name.encode()).digest()
    back = BACK[seed[0] % len(BACK)]
    big, small = _font(72), _font(34)
    frames = []
    n = round(seconds * fps)
    for i in range(n):
        t = i / fps
        im = Image.new("RGB", (W, H), back)
        d = ImageDraw.Draw(im)
        d.rectangle((0, 300, W, H), fill=tuple(c // 2 for c in back))
        x = W / 2 + math.sin(t * 1.7) * 190
        y = 270 - abs(math.sin(t * 3.4)) * 60
        d.ellipse((x - 28, y - 28, x + 28, y + 28), fill=(219, 146, 109))
        d.text((W / 2, 90), name, font=big, fill=(255, 255, 255), anchor="mm")
        d.text((W / 2, 344), f"PLACEHOLDER  {t:4.1f} / {seconds:.1f}s", font=small, fill=(219, 219, 219), anchor="mm")
        frames.append(np.asarray(im))
    rate = 22050
    t = np.arange(int(seconds * rate)) / rate
    note = 220 * 2 ** ((seed[1] % 12) / 12)
    a = 0.25 * np.sin(2 * np.pi * note * t) * np.exp(-6 * (t % 1.0)) + 0.08 * np.sin(np.pi * note * t)
    video_io.write_video(path, frames, fps, W, H, 1, (128 + a * 127).clip(0, 255).astype(np.uint8).tobytes(), rate)


def _pattern(mask: np.ndarray) -> bytes:
    """16×16 の真偽 → スプライトの絵 32 バイト(左の 8 列の 16 行、右の 8 列の 16 行)。"""
    b = np.packbits(mask, axis=1)
    return b[:, 0].tobytes() + b[:, 1].tobytes()


def _outline(m: np.ndarray) -> np.ndarray:
    p = np.pad(m, 1)
    o = np.zeros_like(m)
    for dy in (0, 1, 2):
        for dx in (0, 1, 2):
            o |= p[dy:dy + 16, dx:dx + 16]
    return o & ~m


def sprite_patterns() -> bytes:
    """上・下・左・右・ボタンの面と縁(2 つずつ)、最後にハート。"""
    up = np.zeros((16, 16), bool)
    for y in range(1, 8):
        up[y, 8 - y:8 + y] = True
    up[8:15, 5:11] = True
    yy, xx = np.mgrid[0:16, 0:16] - 7.5
    r = np.hypot(yy, xx)
    button = (r < 6.6) & ~((r > 3.2) & (r < 4.6))
    out = b""
    for m in (up, up[::-1], up.T, up.T[:, ::-1], button):
        out += _pattern(m) + _pattern(_outline(m))
    heart = np.zeros((16, 16), bool)
    for y, row in enumerate(("0110110", "1111111", "1111111", "0111110", "0011100", "0001000")):
        heart[y, :7] = [c == "1" for c in row]
    return out + _pattern(heart)
