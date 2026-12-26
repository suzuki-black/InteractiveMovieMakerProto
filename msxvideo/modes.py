"""スクリーンモードごとの「画像 → VRAM のバイト列」と、その逆(確認用の復元)。

どのモードも、1 コマを「VRAM の区間(先頭番地とバイト列)の並び」として表す。
差分の符号化(codec.py)はこの区間だけを見るので、モードの違いはここに閉じ込めてある。

色の扱い
  SC3 / SC4 / SC5 … 16 色のパレット(9 ビット RGB)。パレットは動画ごとに選ぶ(palette.py)。
                     0 番は黒に固定する(余白の色。再生側は R#8 の TP を立てて 0 番を不透明にする)。
  SC12            … YJK(V9958)。パレットは使わない。
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import numpy as np

MODE_IDS = {"sc3": 0, "sc4": 1, "sc5": 2, "sc12": 3, "sc3s": 4}
MODE_NAMES = {v: k for k, v in MODE_IDS.items()}


@dataclass(frozen=True)
class ModeInfo:
    name: str
    width: int          # 画面の横(ドット)
    height: int         # 画面の縦(ドット)
    frame_bytes: int    # 1 コマの非圧縮のバイト数(VRAM に書く量)
    bitmap_bytes_per_line: int  # ビットマップのモードの 1 行のバイト数(それ以外は 0)


MODES = {
    "sc3": ModeInfo("sc3", 64, 48, 1536, 0),
    "sc4": ModeInfo("sc4", 256, 192, 12288, 0),
    "sc5": ModeInfo("sc5", 256, 212, 27136, 128),
    "sc12": ModeInfo("sc12", 256, 212, 54272, 256),
    "sc3s": ModeInfo("sc3s", 128, 96, 3104, 0),    # 2 枚が混ざって見える升(2×2 ドット)の数
}

# ---------------------------------------------------------------------------
# VRAM の番地(再生ツール player/src/player.asm の画面の初期化と合わせること)
#   SC3 : パターンジェネレータ 0x0000、ネームテーブル 0x0800(標準の並び)
#   SC4 : パターンジェネレータ 0x0000、ネームテーブル 0x1800、カラーテーブル 0x2000
#   SC3S: 相 A のパターン 0x0000、相 B のパターン 0x1000、ネームテーブル 0x0800
#   SC5 : 0x0000〜(1 行 128 バイト)
#   SC12: 0x0000〜(1 行 256 バイト)
# ---------------------------------------------------------------------------
SC3_PGT = 0x0000
SC4_PGT = 0x0000
SC4_CT = 0x2000


# ---------------------------------------------------------------------------
# パレット
# ---------------------------------------------------------------------------
def palette_to_rgb(pal9: np.ndarray) -> np.ndarray:
    """(16,3) の 0..7 の値を、表示の 0..255 に。"""
    return (pal9.astype(np.float64) * 255.0 / 7.0).round().astype(np.uint8)


def palette_to_vdp(pal9: np.ndarray) -> bytes:
    """V9938 のパレットレジスタへ書く形(1 色 2 バイト: 0RRR0BBB, 00000GGG)。"""
    out = bytearray()
    for r, g, b in pal9.tolist():
        out.append(((r & 7) << 4) | (b & 7))
        out.append(g & 7)
    return bytes(out)


def rgb_to_lab(rgb: np.ndarray) -> np.ndarray:
    """sRGB (...,3) 0..255 → CIELAB (...,3)。色の距離は Lab で測る(RGB の距離だと色相がずれやすい)。"""
    c = rgb.astype(np.float32) / 255.0
    c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    m = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]],
                 dtype=np.float32)
    xyz = c @ m.T / np.array([0.9505, 1.0, 1.089], dtype=np.float32)
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    L = 116 * f[..., 1] - 16
    a = 500 * (f[..., 0] - f[..., 1])
    b = 200 * (f[..., 1] - f[..., 2])
    return np.stack([L, a, b], axis=-1)


def color_distances(img: np.ndarray, pal_rgb: np.ndarray) -> np.ndarray:
    """img (...,3) uint8 と パレット (16,3) の距離の 2 乗 (...,16)。Lab で測る。"""
    a = rgb_to_lab(img)[..., None, :]
    b = rgb_to_lab(pal_rgb)
    d = a - b
    return (d * d).sum(axis=-1)


def nearest_index(img: np.ndarray, pal_rgb: np.ndarray) -> np.ndarray:
    return color_distances(img, pal_rgb).argmin(axis=-1).astype(np.uint8)


# ---------------------------------------------------------------------------
# 各モードの変換。どれも (区間の並び, 確認用の画像) ではなく、区間の並びだけを返す。
# 区間 = [(VRAM 番地, bytes), ...]
# ---------------------------------------------------------------------------
def encode_sc5(img: np.ndarray, pal_rgb: np.ndarray):
    idx = nearest_index(img, pal_rgb)                     # (212,256)
    b = (idx[:, 0::2] << 4) | idx[:, 1::2]                # 左のドットが上位 4 ビット
    return [(0x0000, b.astype(np.uint8).tobytes())]


def decode_sc5(segs, pal_rgb):
    data = np.frombuffer(segs[0][1], dtype=np.uint8).reshape(212, 128)
    idx = np.empty((212, 256), dtype=np.uint8)
    idx[:, 0::2] = data >> 4
    idx[:, 1::2] = data & 15
    return pal_rgb[idx]


def _sc3_addr_table():
    # 64x48 のブロック → パターンジェネレータのバイトと、上位/下位のどちらか
    # 名前の行 r(0..23)、列 c(0..31)。標準の並び: 名前 = (r // 4) * 32 + c
    # そのパターンの 8 バイトのうち (r % 4) * 2 + (by % 2) バイト目。上位 4 ビット = 左のブロック
    addr = np.zeros((48, 32), dtype=np.int32)
    for by in range(48):
        r = by // 2
        for c in range(32):
            name = (r // 4) * 32 + c
            addr[by, c] = name * 8 + (r % 4) * 2 + (by % 2)
    return addr


_SC3_ADDR = _sc3_addr_table()


def encode_sc3(img: np.ndarray, pal_rgb: np.ndarray):
    idx = nearest_index(img, pal_rgb)                     # (48,64)
    vals = (idx[:, 0::2] << 4) | idx[:, 1::2]             # (48,32)
    buf = np.zeros(1536, dtype=np.uint8)
    buf[_SC3_ADDR.ravel()] = vals.ravel()
    return [(SC3_PGT, buf.tobytes())]


def decode_sc3(segs, pal_rgb):
    buf = np.frombuffer(segs[0][1], dtype=np.uint8)
    vals = buf[_SC3_ADDR]                                 # (48,32)
    idx = np.empty((48, 64), dtype=np.uint8)
    idx[:, 0::2] = vals >> 4
    idx[:, 1::2] = vals & 15
    return pal_rgb[idx]


# SC4: 8x1 ドットごとに 2 色。全組 (i<=j) を試して誤差の最も小さい組を選ぶ
_PAIRS = np.array([(i, j) for i in range(16) for j in range(i, 16)], dtype=np.int64)  # (136,2)


def _sc4_layout_index():
    # 画面の (y, cx) → パターン/カラーの表の中の位置
    # 番地 = (y >> 3) * 256 + cx * 8 + (y & 7)
    y = np.arange(192)[:, None]
    cx = np.arange(32)[None, :]
    return ((y >> 3) * 256 + cx * 8 + (y & 7)).astype(np.int64)


_SC4_POS = _sc4_layout_index()


def encode_sc4(img: np.ndarray, pal_rgb: np.ndarray):
    d = color_distances(img, pal_rgb)                     # (192,256,16)
    cells = d.reshape(192, 32, 8, 16)                     # (y,cx,px,color)
    a = cells[..., _PAIRS[:, 0]]                          # (192,32,8,136)
    b = cells[..., _PAIRS[:, 1]]
    err = np.minimum(a, b).sum(axis=2)                    # (192,32,136)
    best = err.argmin(axis=-1)                            # (192,32)
    bg = _PAIRS[best, 0]                                  # 小さい番号 = 背景色(ビット 0)
    fg = _PAIRS[best, 1]                                  # 大きい番号 = 前景色(ビット 1)
    # 各ドットが前景色に近いか
    da = np.take_along_axis(cells, bg[..., None, None].repeat(8, axis=2), axis=3)[..., 0]
    db = np.take_along_axis(cells, fg[..., None, None].repeat(8, axis=2), axis=3)[..., 0]
    bit = (db < da) & (fg[..., None] != bg[..., None])    # (192,32,8)
    weights = (1 << np.arange(7, -1, -1)).astype(np.int64)
    pat = (bit.astype(np.int64) * weights).sum(axis=-1)   # (192,32)
    col = (fg << 4) | bg
    pgt = np.zeros(6144, dtype=np.uint8)
    ct = np.zeros(6144, dtype=np.uint8)
    pgt[_SC4_POS.ravel()] = pat.ravel()
    ct[_SC4_POS.ravel()] = col.ravel()
    return [(SC4_PGT, pgt.tobytes()), (SC4_CT, ct.tobytes())]


def decode_sc4(segs, pal_rgb):
    pgt = np.frombuffer(segs[0][1], dtype=np.uint8)[_SC4_POS]   # (192,32)
    ct = np.frombuffer(segs[1][1], dtype=np.uint8)[_SC4_POS]
    bits = (pgt[..., None] >> np.arange(7, -1, -1)) & 1         # (192,32,8)
    fg = (ct >> 4)[..., None]
    bg = (ct & 15)[..., None]
    idx = np.where(bits == 1, fg, bg).reshape(192, 256)
    return pal_rgb[idx]


# SC12: YJK。4 ドットで J・K を共有し、ドットごとに Y(5 ビット)
def yjk_to_rgb5(y, j, k):
    r = np.clip(y + j, 0, 31)
    g = np.clip(y + k, 0, 31)
    b = np.clip((5 * y - 2 * j - k + 2) // 4, 0, 31)
    return r, g, b


def encode_sc12(img: np.ndarray, _pal_rgb=None):
    f = img.astype(np.float64) * (31.0 / 255.0)          # (212,256,3) 0..31
    r, g, b = f[..., 0], f[..., 1], f[..., 2]
    y0 = b / 2 + r / 4 + g / 8
    j = (r - y0).reshape(212, 64, 4).mean(axis=-1)
    k = (g - y0).reshape(212, 64, 4).mean(axis=-1)
    J = np.clip(np.round(j), -32, 31).astype(np.int64)  # (212,64)
    K = np.clip(np.round(k), -32, 31).astype(np.int64)
    # ドットごとに、誤差の最も小さい Y を 32 通りから選ぶ
    Ys = np.arange(32)
    Jb = np.repeat(J, 4, axis=1)[..., None]               # (212,256,1)
    Kb = np.repeat(K, 4, axis=1)[..., None]
    rr, gg, bb = yjk_to_rgb5(Ys[None, None, :], Jb, Kb)   # (212,256,32)
    err = (3 * (rr - r[..., None]) ** 2 + 4 * (gg - g[..., None]) ** 2 + 2 * (bb - b[..., None]) ** 2)
    Y = err.argmin(axis=-1).astype(np.int64).reshape(212, 64, 4)
    out = np.empty((212, 64, 4), dtype=np.int64)
    out[..., 0] = (Y[..., 0] << 3) | (K & 7)
    out[..., 1] = (Y[..., 1] << 3) | ((K >> 3) & 7)
    out[..., 2] = (Y[..., 2] << 3) | (J & 7)
    out[..., 3] = (Y[..., 3] << 3) | ((J >> 3) & 7)
    return [(0x0000, out.astype(np.uint8).tobytes())]


def _signed6(v):
    v = v.astype(np.int64)
    return np.where(v >= 32, v - 64, v)


def decode_sc12(segs, _pal_rgb=None):
    d = np.frombuffer(segs[0][1], dtype=np.uint8).reshape(212, 64, 4).astype(np.int64)
    K = _signed6((d[..., 0] & 7) | ((d[..., 1] & 7) << 3))[..., None]
    J = _signed6((d[..., 2] & 7) | ((d[..., 3] & 7) << 3))[..., None]
    Y = d >> 3
    r, g, b = yjk_to_rgb5(Y, J, K)
    rgb = np.stack([r, g, b], axis=-1).reshape(212, 256, 3)
    return (rgb * 255.0 / 31.0).round().astype(np.uint8)


# SC3S: SC3 の絵 2 枚(相 A・相 B)を画面の書き換えごとに交互に出し、相 B を半ブロック(2 ドット)ずらす。
#   相 B は R#23 = 2(上へ 2 ドット)と R#27 = 2(右へ 2 ドット)。左 8 ドットは R#25 の MSK で隠れる。
#   目には 2 枚の光の平均が見えると仮定し、平均が元の絵に近くなるように 2 枚の色を合わせて決める。
#   2 枚のブロックの境目は 2 ドットごとなので、2×2 ドットの升(128×96)で計算すれば足りる。
SC3S_PGT_B = 0x1000
SC3S_HIDE = 4                # 隠れる左端の升の数(8 ドット)
SC3S_FLICKER = 0.15          # 2 枚の明るさの差を嫌う強さ(大きいほどちらつきが減り、細かさも減る)
_LUM = np.array([.2126, .7152, .0722])


@lru_cache
def _sc3s_ids(h: int):
    """縦 h 升の絵の、升ごとの 相 A・相 B のブロックの番号と、見えるかどうか。相 B の縦は h / 2 + 1 行"""
    cy, cx = np.mgrid[0:h, 0:128]
    return ((cy // 2 * 64 + cx // 2).ravel(), ((cy + 1) // 2 * 64 + np.maximum(cx - 1, 0) // 2).ravel(),
            (cx >= SC3S_HIDE).ravel().astype(np.float32))


_SC3S_A, _SC3S_B, _ = _sc3s_ids(96)


def _to_linear(x):
    return np.where(x <= .04045, x / 12.92, ((x + .055) / 1.055) ** 2.4)


def _to_gamma(x):
    return np.where(x <= .0031308, x * 12.92, 1.055 * np.maximum(x, 1e-9) ** (1 / 2.4) - .055)


def _mix_table(pal_rgb):
    """2 色を交互に出したときに見える色 (16,16,3)、0..1。"""
    pl = _to_linear(pal_rgb / 255.)
    return _to_gamma((pl[:, None] + pl[None]) / 2)


def _sum_blocks(ids, err, n):
    """升ごとの誤差 (升,16) をブロックごとに足す (n,16)。"""
    flat = (ids[:, None] * 16 + np.arange(16)).ravel()
    return np.bincount(flat, err.ravel(), n * 16).reshape(n, 16)


def solve_sc3s(img: np.ndarray, pal_rgb: np.ndarray, iters: int = 4, reserved: int | None = None):
    """(縦,128,3) → 相 A の色 (縦/2,64)、相 B の色 (縦/2+1,64)。画面 1 枚なら縦は 96。reserved: 絵に使わない色の番号(ゲームの矢印の色)"""
    ia, ib, seen = _sc3s_ids(len(img))
    na, nb = len(img) // 2, len(img) // 2 + 1
    t = (img.reshape(-1, 3) / 255.).astype(np.float32)
    mix = _mix_table(pal_rgb).reshape(256, 3).astype(np.float32)
    y = pal_rgb / 255. @ _LUM
    extra = (mix * mix).sum(1) + (SC3S_FLICKER * (y[:, None] - y[None]) ** 2).ravel().astype(np.float32)
    err = ((extra - 2 * (t @ mix.T)) * seen[:, None]).reshape(-1, 16, 16)      # (升, A の色, B の色)
    if reserved is not None:
        err[:, reserved, :] = err[:, :, reserved] = 1e3
    at = np.arange(len(t))
    same = err[:, np.arange(16), np.arange(16)]                                    # 1 枚だけのときの誤差
    a = _sum_blocks(ia, same, na * 64).argmin(1)
    b = None
    for _ in range(iters):
        b = _sum_blocks(ib, err[at, a[ia]], nb * 64).argmin(1)
        a = _sum_blocks(ia, err[at, :, b[ib]], na * 64).argmin(1)
    return a.reshape(na, 64).astype(np.uint8), b.reshape(nb, 64).astype(np.uint8)


def encode_sc3s(img: np.ndarray, pal_rgb: np.ndarray, reserved: int | None = None):
    a, b = solve_sc3s(img, pal_rgb, reserved=reserved)
    va = (a[:, 0::2] << 4) | a[:, 1::2]
    vb = (b[:, 0::2] << 4) | b[:, 1::2]
    pa = np.zeros(1536, dtype=np.uint8)
    pb = np.zeros(1536, dtype=np.uint8)
    pa[_SC3_ADDR.ravel()] = va.ravel()
    pb[_SC3_ADDR.ravel()] = vb[:48].ravel()
    # 49 行目(下の端に出る 2 ドット)は次の文字の 1 バイト目。残り 7 バイトは見えないので同じ値にして縮みやすくする
    return [(SC3_PGT, pa.tobytes()), (SC3S_PGT_B, pb.tobytes() + vb[48].repeat(8).tobytes())]


def sc3s_phases(segs):
    """区間から 2 枚の色の番号 (96,128) を戻す。隠れる左端は 0 番(黒)。"""
    out = []
    for (_, data), ids in zip(segs, (_SC3S_A, _SC3S_B)):
        buf = np.frombuffer(data, dtype=np.uint8)
        v = buf[_SC3_ADDR]
        if len(buf) > 1536:
            v = np.vstack([v, buf[1536::8]])
        idx = np.stack([v >> 4, v & 15], axis=-1).reshape(-1)
        p = idx[ids].reshape(96, 128).copy()
        p[:, :SC3S_HIDE] = 0
        out.append(p)
    return out


def decode_sc3s(segs, pal_rgb):
    a, b = sc3s_phases(segs)
    return (_mix_table(pal_rgb)[a, b] * 255).round().astype(np.uint8)


ENCODERS = {"sc3s": encode_sc3s, "sc3": encode_sc3, "sc4": encode_sc4, "sc5": encode_sc5, "sc12": encode_sc12}
DECODERS = {"sc3s": decode_sc3s, "sc3": decode_sc3, "sc4": decode_sc4, "sc5": decode_sc5, "sc12": decode_sc12}
