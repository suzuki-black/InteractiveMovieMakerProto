"""動画ごとの 16 色パレットを選ぶ(SC3 / SC4 / SC5 用)。

0 番は黒に固定(余白の色)。残りの 15 色は、動画から間引いて集めたドットを Lab の空間で k-means でまとめ、
それぞれに Lab で最も近い V9938 の色(R・G・B 各 3 ビット = 512 色)を当てる。重なった色は、
集めたドットのうち今のパレットから最も遠い色で埋め直す。
"""
from __future__ import annotations

import numpy as np

from .modes import palette_to_rgb, rgb_to_lab

_ALL9 = np.array([(r, g, b) for r in range(8) for g in range(8) for b in range(8)], dtype=np.int64)
_ALL9_LAB = rgb_to_lab(palette_to_rgb(_ALL9))


def _nearest9(lab: np.ndarray) -> tuple:
    d = ((_ALL9_LAB - lab) ** 2).sum(-1)
    return tuple(_ALL9[d.argmin()].tolist())


def _kmeans(p: np.ndarray, w: np.ndarray, k: int, iters: int = 30, seed: int = 1, fixed=()) -> np.ndarray:
    """重み付きの k-means(p: 点、w: 重み)。fixed: 動かさない中心(先頭に置く)。"""
    rng = np.random.default_rng(seed)
    centers = list(fixed) or [p[w.argmax()]]
    for _ in range(len(centers), k):
        d = np.min(((p[:, None, :] - np.array(centers)[None]) ** 2).sum(-1), axis=1) * w
        centers.append(p[rng.choice(len(p), p=d / d.sum())] if d.sum() > 0 else p[rng.integers(len(p))])
    c = np.array(centers)
    for _ in range(iters):
        lab = ((p[:, None, :] - c[None]) ** 2).sum(-1).argmin(1)
        for i in range(len(fixed), k):
            m = lab == i
            if m.any():
                c[i] = (p[m] * w[m, None]).sum(0) / w[m].sum()
    return c


def choose_palette(frames: list[np.ndarray], max_points: int = 200000, keep=()) -> np.ndarray:
    """frames: 画面の大きさにした RGB 画像の並び。keep: 必ず入れる色(0..7 の組)。返り値は (16,3) の 0..7。"""
    pts = np.concatenate([f.reshape(-1, 3) for f in frames])
    if len(pts) > max_points:
        rng = np.random.default_rng(0)
        pts = pts[rng.choice(len(pts), max_points, replace=False)]
    lab = rgb_to_lab(pts).astype(np.float64)
    # 似た色をまとめて数え、数の平方根を重みにする(広い面の色ばかりにならず、小さくても目立つ色が残る)
    q, cnt = np.unique((pts // 8).astype(np.int64), axis=0, return_counts=True)
    qlab = rgb_to_lab((q * 8 + 4).astype(np.uint8)).astype(np.float64)
    black = rgb_to_lab(np.zeros(3, dtype=np.uint8)).astype(np.float64)
    far = ((qlab - black) ** 2).sum(-1) > 25.0           # 黒(0 番)に近い色は除く
    if far.sum() >= 15:
        qlab, cnt = qlab[far], cnt[far]
    centers = _kmeans(qlab, cnt.astype(np.float64), max(len(keep), min(15, len(qlab))),
                      fixed=[rgb_to_lab(palette_to_rgb(np.array([c])))[0].astype(np.float64) for c in keep])
    pal = [(0, 0, 0), *(tuple(c) for c in keep)]
    for c in centers[len(keep):]:
        t = _nearest9(c)
        if t not in pal:
            pal.append(t)
    while len(pal) < 16:
        plab = rgb_to_lab(palette_to_rgb(np.array(pal)))
        d = ((lab[:, None, :] - plab[None]) ** 2).sum(-1).min(1)
        cand = _nearest9(lab[d.argmax()])
        if cand in pal:
            # 絵の色はもう全部入っている。残りの番号は灰色、それも尽きたら使っていない色で埋める
            fill = [(v, v, v) for v in range(8)] + list(np.ndindex(8, 8, 8))
            cand = next(c for c in fill if c not in pal)
        pal.append(cand)
    return np.array(pal[:16], dtype=np.int64)


def reserve_last(pal9: np.ndarray, color: tuple, kept: int = 0) -> np.ndarray:
    """15 番を決まった色にする(ゲームの矢印の色)。いちばん近い色が他にあるものを 1 つ捨てる。kept: 捨てない色の数(1 番から)"""
    lab = rgb_to_lab(palette_to_rgb(pal9)).astype(np.float64)
    d = ((lab[:, None] - lab[None]) ** 2).sum(-1)
    np.fill_diagonal(d, np.inf)
    drop = 1 + kept + int(d[1 + kept:].min(1).argmin())                 # 0 番(黒)は捨てない
    keep = [i for i in range(len(pal9)) if i != drop]
    return np.vstack([pal9[keep], np.array([color], dtype=np.int64)])


def msx_default_palette() -> np.ndarray:
    """MSX2 の既定のパレット(--palette msx 用)。0 番は黒にしてある。"""
    return np.array([
        (0, 0, 0), (0, 0, 0), (1, 6, 1), (3, 7, 3), (1, 1, 7), (2, 3, 7), (5, 1, 1), (2, 6, 7),
        (7, 1, 1), (7, 3, 3), (6, 6, 1), (6, 6, 4), (1, 4, 1), (6, 2, 5), (5, 5, 5), (7, 7, 7),
    ], dtype=np.int64)
