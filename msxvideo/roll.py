"""エンドロール: 文字と絵を縦に並べた長い 1 枚を、SC3 の半ドットずらしのまま、1 ドットずつ上へ送る。

動画ではない。送るのは再生ツールの game.asm(R#23 の縦スクロール)で、ここで作るクリップは
「これから下に見えてくる行」と曲だけを運ぶ。VRAM は縦 256 ドット(ブロック 64 行)を輪にして使う。

文言のファイル(games/<名前>/roll/<roll>)は 1 行 = 画面の 1 行:
    ふつうの行        英数字(小文字は大文字になる)
    # 見出し          青い字
    ## 大きい字       2 倍の字
    @絵.png           絵(幅いっぱい。同じフォルダに置く)
    空の行            すき間       ; で始まる行は覚え書き
"""
from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image

from . import adpcm, codec, container, convert, font, lz, modes, palette, video_io

TICK_HZ = 3579545 * 6 / 1368 / 262
VIEW, RING = 192, 64                      # 画面の縦(ドット)、輪のブロックの行の数
LEAD = 4                                  # 見える行より、これだけ先の行まで書いておく
WIDTH, LINE, GAP = 124, 16, 8             # 1 行の幅、文字の行の高さ、空の行の高さ(どれも升 = 2 ドット)
TEXT, HEAD = (7, 7, 6), (3, 5, 7)
SPEEDS = (60, 30, 20, 15)
_ADDR = np.array([[(y // 8 * 32 + c) * 8 + y % 8 for c in range(32)] for y in range(RING)])


class RollError(Exception):
    pass


@dataclass
class Roll:
    strip: np.ndarray                     # (縦の升, 128, 3)
    step: int                             # 1 ドット送る間隔(刻み)
    travel: int                           # 送るドット数
    seconds: float
    music: Path | None

    def digest(self) -> str:
        h = hashlib.sha256(self.strip.tobytes() + f"{self.step} {self.travel} {self.seconds}".encode())
        h.update(self.music.read_bytes() if self.music else b"")
        return h.hexdigest()

    def scroll(self, sec: float) -> int:
        """場面に入ってから sec 秒の、送ったドット数"""
        return min(int(sec * TICK_HZ) // self.step, self.travel)


def _line(folder: Path, s: str, where: str) -> np.ndarray:
    if s.startswith("@"):
        p = folder / Path(s[1:].strip()).name
        if not p.is_file():
            raise RollError(f"{where}: 絵 {p.name} が {folder} にありません")
        im = Image.open(p).convert("RGB")
        h = max(2, round(im.height * 128 / im.width / 2) * 2)
        return np.asarray(im.resize((128, h), Image.LANCZOS))
    unit, color = 1, TEXT
    if s.startswith("##"):
        unit, s = 2, s[2:]
    elif s.startswith("#"):
        color, s = HEAD, s[1:]
    try:
        m = font.mask(s.strip()).repeat(unit, 0).repeat(unit, 1)
    except ValueError as e:
        raise RollError(f"{where}: {e}")
    if m.shape[1] > WIDTH:
        raise RollError(f"{where}: 「{s.strip()}」が画面の幅を超えます(横 {m.shape[1]} 升、上限 {WIDTH} 升)。2 行に分けてください")
    out = np.zeros((m.shape[0] + LINE - font.HEIGHT, 128, 3), np.uint8)
    x = 4 + (WIDTH - m.shape[1]) // 4 * 2                     # 偶数の升にそろえると、ブロックにそろってくっきりする
    out[2:2 + m.shape[0], x:x + m.shape[1]][m] = np.array(color) * 255 // 7
    return out


def load(folder: Path, name: str, speed: int, music: str | None, hold: float) -> Roll:
    for n in (name, music or name):
        if Path(n).name != n:
            raise RollError(f"{n}: フォルダの区切りは使えません({folder} に置いてください)")
    path = folder / name
    if not path.is_file():
        raise RollError(f"文言のファイル {path} がありません")
    if speed not in SPEEDS:
        raise RollError(f"speed は 1 秒に送るドット数で、{' / '.join(map(str, SPEEDS))} のどれかです")
    if not 0 <= hold <= 60:
        raise RollError("hold は 0〜60 秒です")
    if music and not (folder / music).is_file():
        raise RollError(f"曲 {folder / music} がありません")
    parts = []
    for i, s in enumerate(path.read_text(encoding="utf-8").splitlines()):
        s = s.strip()
        if not s.startswith(";"):
            parts.append(_line(folder, s, f"{name} の {i + 1} 行目") if s else np.zeros((GAP, 128, 3), np.uint8))
    strip = np.concatenate(parts) if parts else np.zeros((0, 128, 3), np.uint8)
    if len(strip) < VIEW // 2:
        strip = np.concatenate([strip, np.zeros((VIEW // 2 - len(strip), 128, 3), np.uint8)])
    step, travel = 60 // speed, len(strip) * 2 - VIEW
    return Roll(strip, step, travel, travel * step / TICK_HZ + hold, folder / music if music else None)


def rings(r: Roll, a: np.ndarray, b: np.ndarray, frames: int, fps: int):
    """コマごとの VRAM の形(相 A・相 B のパターン 2048 バイトずつ)"""
    n = math.ceil((len(b) + RING) / 8) * 8
    rows = []
    for m in (a, b):
        v = np.zeros((n, 32), np.uint8)
        v[:len(m)] = (m[:, 0::2] << 4) | m[:, 1::2]
        rows.append(v)
    bufs = [np.zeros(2048, np.uint8) for _ in rows]
    done = 0
    for i in range(frames):
        need = min(math.ceil((r.scroll(i / fps) // 4 + 49 + LEAD) / 8) * 8, n)
        for y in range(done, need):
            for buf, v in zip(bufs, rows):
                buf[_ADDR[y % RING]] = v[y]
        done = max(done, need)
        yield [(modes.SC3_PGT, bufs[0].tobytes()), (modes.SC3S_PGT_B, bufs[1].tobytes())]


def build(r: Roll, out: Path, fps: int, audio_rate: int, keep=(), pack: str = "none", audio_bits: int = 4):
    """index.bin と chunk_NNN.bin を書く(動画のクリップと同じ入れ物)"""
    for old in out.glob("chunk_*.bin"):
        old.unlink()
    # 字の色は必ず入れる。残りの色は、絵のある所(黒くない行)から選ぶ
    seen = r.strip[r.strip.max((1, 2)) > 0]
    pal9 = palette.choose_palette([seen if len(seen) else r.strip], keep=(TEXT, HEAD, *(c for c in keep if c not in (TEXT, HEAD))))
    a, b = modes.solve_sc3s(r.strip, modes.palette_to_rgb(pal9))
    n = math.ceil(r.seconds * fps)
    period256, rate = convert.pcm_timing(audio_rate)
    kind, bits = lz.KINDS[pack], audio_bits if r.music else 4
    unit = 8 // bits
    bounds = [unit * round(i * rate / fps / unit) for i in range(n + 1)]
    pcm = None
    if r.music:
        wav = video_io.read_audio(r.music, round(rate))[:bounds[-1]]
        pcm = adpcm.pack(adpcm.encode(np.concatenate([wav, np.full(bounds[-1] - len(wav), 128.0)]), bits), bits)
    cw = container.ChunkWriter(16384)
    prev = None
    raw, sounds = [], []
    for i, segs in enumerate(rings(r, a, b, n, fps)):
        stream = codec.encode_frame(prev, segs, prev is None, near=kind > 0)
        audio = pcm[bounds[i] // unit:bounds[i + 1] // unit] if pcm is not None else None
        ns = bounds[i + 1] - bounds[i] if audio is None else 2 * len(audio)
        if kind:
            raw.append((prev is None, stream))
            sounds.append((ns, audio))
            prev = segs
            continue
        if not cw.fits(stream, len(audio) if audio is not None else 0):
            cw.new_chunk()
        cw.put_frame(i, prev is None, stream, ns, audio)
        prev = segs
    if kind:
        lz.write_chunks(cw, raw, sounds, kind)
    cw.finish()
    for i, c in enumerate(cw.chunks):
        (out / f"chunk_{i:03d}.bin").write_bytes(bytes(c.data))
    (out / "index.bin").write_bytes(container.build_index(
        mode_id=modes.MODE_IDS["sc3s"], width=128, height=96, fps=fps, frames=n, rate=round(rate), bits=bits, keyint=255,
        chunks=cw.chunks, first_bank=2, palette_vdp=modes.palette_to_vdp(pal9), period256=period256, pack=kind))
