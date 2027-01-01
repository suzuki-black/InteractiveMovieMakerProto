"""音声の 4 ビット圧縮と 2 ビット圧縮(ADPCM)。

1 音を 4 ビットの符号で表す。戻す側の状態は、いまの音(8 ビット)と行(0〜15)だけ。
    音 += DELTA[行][符号]、行 = NEXT[行][符号]
DELTA は整数で、行 0 は ±1 刻みなので、静かな所は 8 ビットのときと同じ細かさで出る。
音が 0〜255 からはみ出さない符号だけを作る側が選ぶので、戻す側にあふれの検査は要らない。
2 ビットは符号が 4 つ(差の大きさ 0・1 と正負)になるだけで、仕組みは同じ。大きさは半分、雑音は増える。

戻す側の表(player/src/adpcm_table.asm・adpcm2_delta.asm・adpcm2_next.asm)は `python -m msxvideo.adpcm` で作る。
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

ROWS = 16
START = (0x80, 0)                   # 音と行の初めの値(クリップの頭と、先頭へ戻ったとき)
BEAM = 12
_ADJ = {4: (-1, -1, 0, 0, 1, 1, 2, 3), 2: (-1, 2)}      # 差の大きさごとの、行の動き
ASM = Path(__file__).resolve().parent.parent / "player/src"


def tables(bits: int = 4) -> tuple[np.ndarray, np.ndarray]:
    """差 (16, 符号の数) と、次の行。符号の後ろ半分が負"""
    mag = np.array([[round(j * s + (s - 1) * 0.35) for j in range(len(_ADJ[bits]))] for s in 24 ** (np.arange(ROWS) / (ROWS - 1))])
    neg = -np.where(mag[:, :1] == 0, mag + 1, mag)              # 差 0 が 2 つにならないよう、1 つずらす
    nxt = np.clip(np.arange(ROWS)[:, None] + np.array(_ADJ[bits] * 2), 0, ROWS - 1)
    return np.concatenate([mag, neg], axis=1), nxt


def encode(x: np.ndarray, bits: int = 4, state=START) -> np.ndarray:
    """x: 0〜255 の音(小数可)→ 符号の列。道を BEAM 本残して、誤差の合計が小さいものを選ぶ"""
    delta, nxt = tables(bits)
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
        a, c = best >> bits, best & ((1 << bits) - 1)
        back[t, :len(best)], code[t, :len(best)] = a, c
        p, cost, row = q.ravel()[best], e[best], nxt[row[a], c]
        cost = cost - cost.min()
    k = int(cost.argmin())
    out = np.zeros(n, np.uint8)
    for t in range(n - 1, -1, -1):
        out[t] = code[t, k]
        k = back[t, k]
    return out


def pack(codes: np.ndarray, bits: int = 4) -> bytes:
    """2 音(2 ビットなら 4 音)を 1 バイトに。上位が先"""
    if len(codes) % (8 // bits):
        raise ValueError(f"音の数が {8 // bits} の倍数ではありません")
    out = np.zeros(len(codes) * bits // 8, np.uint8)
    for i in range(8 // bits):
        out |= codes[i::8 // bits] << (8 - bits * (i + 1))
    return out.tobytes()


def decode(data: bytes, bits: int = 4, state=START) -> bytes:
    """詰めたデータ → 8 ビットの音(再生ツールと同じ計算)"""
    delta, nxt = (t.tolist() for t in tables(bits))
    p, row = state
    out = bytearray()
    for b in data:
        for s in range(8 - bits, -1, -bits):
            c = b >> s & ((1 << bits) - 1)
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


def asm_table2() -> dict[str, str]:
    """2 ビットの表。番地の下位 = 40h + 行 × 4 + 符号(main.asm の空いている所に置く)"""
    delta, nxt = tables(2)
    return {name: f"; 音声の 2 ビット圧縮を戻す表({what})。msxvideo/adpcm.py が作る。手で直さない\nADPCM2_{name.upper()}:\n"
            + "".join("\tdb\t" + ", ".join(map(str, r)) + "\n" for r in t.tolist())
            for name, what, t in (("delta", "音に足す差", delta & 0xFF), ("next", "40h + 次の行 × 4", 0x40 + nxt * 4))}


if __name__ == "__main__":
    (ASM / "adpcm_table.asm").write_text(asm_table(), encoding="utf-8")
    for name, text in asm_table2().items():
        (ASM / f"adpcm2_{name}.asm").write_text(text, encoding="utf-8")
