"""音声の 4 ビット圧縮(ADPCM)。

1 音を 4 ビットの符号で表す。戻す側の状態は、いまの音(8 ビット)と行(0〜15)だけ。
    音 += DELTA[行][符号]、行 = NEXT[行][符号]
DELTA は整数で、行 0 は ±1 刻みなので、静かな所は 8 ビットのときと同じ細かさで出る。
音が 0〜255 からはみ出さない符号だけを作る側が選ぶので、戻す側にあふれの検査は要らない。

戻す側の表(player/src/adpcm_table.asm)は `python -m msxvideo.adpcm` で作る。
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

ROWS = 16
START = (0x80, 0)                   # 音と行の初めの値(クリップの頭と、先頭へ戻ったとき)
BEAM = 12
_ADJ = (-1, -1, 0, 0, 1, 1, 2, 3)   # 差の大きさ 0〜7 ごとの、行の動き
ASM = Path(__file__).resolve().parent.parent / "player/src/adpcm_table.asm"


def tables() -> tuple[np.ndarray, np.ndarray]:
    """差 (16,16) と、次の行 (16,16)。符号の 8〜15 が負"""
    mag = np.array([[round(j * s + (s - 1) * 0.35) for j in range(8)] for s in 24 ** (np.arange(ROWS) / (ROWS - 1))])
    neg = -np.where(mag[:, :1] == 0, mag + 1, mag)              # 差 0 が 2 つにならないよう、1 つずらす
    nxt = np.clip(np.arange(ROWS)[:, None] + np.array(_ADJ * 2), 0, ROWS - 1)
    return np.concatenate([mag, neg], axis=1), nxt


def encode(x: np.ndarray, state=START) -> np.ndarray:
    """x: 0〜255 の音(小数可)→ 符号の列。道を BEAM 本残して、誤差の合計が小さいものを選ぶ"""
    delta, nxt = tables()
    n = len(x)
    p, row, cost = np.array([state[0]]), np.array([state[1]]), np.zeros(1)
    back, code = np.zeros((n, BEAM), np.int16), np.zeros((n, BEAM), np.uint8)
    for t in range(n):
        q = p[:, None] + delta[row]
        e = cost[:, None] + (q - x[t]) ** 2
        e[(q < 0) | (q > 255)] = np.inf
        e = e.ravel()
        k = min(BEAM, e.size)
        best = np.argpartition(e, k - 1)[:k]
        best = best[np.isfinite(e[best])]
        a, c = best >> 4, best & 15
        back[t, :len(best)], code[t, :len(best)] = a, c
        p, cost, row = q.ravel()[best], e[best], nxt[row[a], c]
        cost = cost - cost.min()
    k = int(cost.argmin())
    out = np.zeros(n, np.uint8)
    for t in range(n - 1, -1, -1):
        out[t] = code[t, k]
        k = back[t, k]
    return out


def pack(codes: np.ndarray) -> bytes:
    """2 音を 1 バイトに(上位 4 ビットが先)。音の数は偶数"""
    if len(codes) % 2:
        raise ValueError("音の数が奇数です")
    return (codes[0::2] << 4 | codes[1::2]).astype(np.uint8).tobytes()


def decode(data: bytes, state=START) -> bytes:
    """詰めたデータ → 8 ビットの音(再生ツールと同じ計算)"""
    delta, nxt = (t.tolist() for t in tables())
    p, row = state
    out = bytearray()
    for b in data:
        for c in (b >> 4, b & 15):
            p = (p + delta[row][c]) & 0xFF
            row = nxt[row][c]
            out.append(p)
    return bytes(out)


def asm_table() -> str:
    delta, nxt = tables()
    lines = ["; 音声の 4 ビット圧縮を戻す表。msxvideo/adpcm.py が作る(python -m msxvideo.adpcm)。手で直さない",
             "; 番地の下位 = 行 × 16 + 符号。1 枚目 = 音に足す差、2 枚目 = 次の行 × 16"]
    for name, t in (("ADPCM_DELTA", delta & 0xFF), ("ADPCM_NEXT", nxt * 16)):
        lines.append(f"{name}:")
        lines += ["\tdb\t" + ", ".join(str(v) for v in r) for r in t.tolist()]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    ASM.write_text(asm_table(), encoding="utf-8")
    print(ASM)
