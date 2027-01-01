"""映像の高圧縮: コマの命令列(codec.py)を、前のコマの命令列からの写し(LZ)とハフマン符号で縮める。

形は docs/format.md 2.5、戻すのは player/src/unpack.asm。画質は変わらない(戻すと同じ命令列になる)。
  lz    写す長さと距離だけハフマン符号。文字(写せなかったバイト)はそのまま。展開が軽い
  lzh   文字か写しかの別と、よく出る文字もハフマン符号。いちばん縮む

戻した命令列は RAM の 128KB(16KB の区画 8 つ)を輪にして残る。1 記録は区画をまたがないので、
入りきらないときは次の区画の頭から書く(F_SEG)。ここでは RAM の並びと同じ「通し番地」の上で写す元を探す。
"""
from __future__ import annotations

import heapq
from collections import Counter

import numpy as np

from . import codec, container

KINDS = {"none": 0, "lz": 1, "lzh": 2}
SEG, RING = 16384, 131072
PART_MAX = 8192                           # 1 記録の命令列の上限(これより大きいコマは分ける)
MAX_LEN = 255
EOB = 34                                  # 距離の記号のうち、記録の終わり
NEW, REP, ESC = 256, 257, 258             # lzh の文字の木の記号: 新しい距離で写す / 前と同じ距離で写す / 木に無い文字
LITERALS = 125                            # 文字の木に入れる文字の数
_KS = (2, 3, 4, 5, 6, 8, 10, 12, 16, 20, 24, 32, 48, 64, 96, 128, 192, 255)


# 戻す時間の見積り(R800 モード、µs。11kHz の音を出す手間を含む)。openMSX で測った 13 通りの「遅れの最大」
# (45〜3057ms)に合わせて選んだ値(docs/性能.md 1.5)
COST_LIT = {1: 20.0, 2: 46.0}             # 文字 1 つ
COST_COPY, COST_BYTE = 90.0, 4.0          # 写し 1 つと、その 1 バイト
DRAW_SCALE = 1.3                          # 描く時間(codec.estimate_us)に掛ける。見回りと記録の出し入れの分
AHEAD = 7                                 # 先に戻して貯められる記録の数(unpack.asm の Q_MAX)


def slot(v: int) -> tuple[int, int]:
    """値 → (記号, 続くビット数)。0〜3 はそのまま、4 からは上位 2 ビットと桁数で分ける"""
    if v < 4:
        return v, 0
    b = v.bit_length() - 1
    return 2 * b + ((v >> (b - 1)) & 1), b - 1


_LEN = [slot(n) for n in range(MAX_LEN + 1)]


# ---- ハフマン符号 ----
def _tree(count: Counter):
    """木。葉 = 整数、節 = (0 の子, 1 の子)。根は必ず節"""
    c = dict(count)
    for s in (0, 1):
        if len(c) < 2:
            c.setdefault(s, 0)
    h = [(v, k, k) for k, v in sorted(c.items())]
    heapq.heapify(h)
    serial = 1 << 20
    while len(h) > 1:
        a, b = heapq.heappop(h), heapq.heappop(h)
        serial += 1
        heapq.heappush(h, (a[0] + b[0], serial, (a[2], b[2])))
    return h[0][2]


def _codes(tree) -> dict[int, tuple[int, int]]:
    """記号 → (符号, ビット数)"""
    out, todo = {}, [(tree, 0, 0)]
    while todo:
        t, code, n = todo.pop()
        if isinstance(t, int):
            out[t] = (code, n)
        else:
            todo += [(t[0], code << 1, n + 1), (t[1], code << 1 | 1, n + 1)]
    if max(n for _, n in out.values()) > 24:
        raise ValueError("ハフマン符号が深すぎます")       # 再生ツールは木の深さだけスタックを使う
    return out


class _Bits:
    """ビットの列とバイトの列を 1 本に混ぜて書く(読む側が次の 8 ビットを要るときに、その場所のバイトを取る)"""

    def __init__(self):
        self.out, self.at, self.n = bytearray(), 0, 8

    def put(self, v: int, n: int):
        for i in range(n - 1, -1, -1):
            if self.n == 8:
                self.at, self.n = len(self.out), 0
                self.out.append(0)
            self.out[self.at] |= ((v >> i) & 1) << (7 - self.n)
            self.n += 1

    def byte(self, b: int):
        self.out.append(b)

    def value(self, v: int):
        """記号の後ろに続くビット"""
        n = slot(v)[1]
        if n > 8:
            self.put((v >> 8) & ((1 << (n - 8)) - 1), n - 8)
            self.byte(v & 255)
        else:
            self.put(v & ((1 << n) - 1), n)

    def tree(self, t):
        for c in t:
            if isinstance(c, int):
                self.put(512 | c, 10)
            else:
                self.put(0, 1)
                self.tree(c)


# ---- 写す元を探す ----
def _previous(a: np.ndarray) -> list[tuple[int, np.ndarray]]:
    """長さ k ごとに、同じ k バイトが直前に出た位置(無ければ -1)"""
    n = len(a)

    def ids(x, y, d, k):
        m = n - k + 1
        return np.unique(x[:m] * (1 << 32) + y[d:d + m], return_inverse=True)[1].reshape(-1).astype(np.int64)
    pw = {1: a.astype(np.int64)}
    k = 1
    while k * 2 <= 128 and k * 2 <= n:
        pw[k * 2] = ids(pw[k], pw[k], k, k * 2)
        k *= 2
    out = []
    for k in _KS:
        if k > n:
            break
        p = max(q for q in pw if q <= k)
        g = pw[k] if k in pw else ids(pw[p], pw[p], k - p, k)
        o = np.argsort(g, kind="stable")
        s = g[o]
        same = s[1:] == s[:-1]
        prev = np.full(n, -1, np.int64)
        prev[o[1:][same]] = o[:-1][same]
        out.append((k, prev))
    return out


def _candidates(a: np.ndarray, limit: np.ndarray) -> list[list[int]]:
    """位置ごとの、写す元の候補(長く一致するものほど後ろ)。limit[p] = 位置 p から写してよい終わり"""
    cand: list[list[int]] = [[] for _ in range(len(a))]
    for k, prev in _previous(a):
        i = np.flatnonzero(prev >= 0)
        p = prev[i]
        good = (i - p < RING) & (limit[p] > p + 1) & (limit[i] > i + 1)
        for x, y in zip(i[good].tolist(), p[good].tolist()):
            c = cand[x]
            if not c or c[-1] != y:
                c.append(y)
    return cand


def _parse(d: bytes, start: int, end: int, floor: int, cand, limit, cost, rep: int):
    """1 記録の最も安い分け方。返り値: [(位置, 長さ, 距離 or 0 = 文字, 前と同じ距離か)], 最後の距離。
    floor = 写してよい最初の位置(キーフレームの頭)"""
    lit, clen, coff, f_lit, f_new, f_rep = cost
    m = end - start
    best = [1e18] * (m + 1)
    frm = [(0, 0)] * (m + 1)
    reps = [0] * (m + 1)
    best[0], reps[0] = 0.0, rep
    for x in range(m):
        c, i, r = best[x], start + x, reps[x]
        v = c + f_lit + lit[d[i]]
        if v < best[x + 1]:
            best[x + 1], frm[x + 1], reps[x + 1] = v, (x, 0), r
        room = min(MAX_LEN, m - x)
        p = i - r
        if r and p >= floor and d[p] == d[i] and limit[p] > p:
            top = min(room, limit[p] - p)
            n = 1
            while n < top and d[i + n] == d[p + n]:
                n += 1
            b = c + f_rep
            for q in range(1, n + 1):
                v = b + clen[q]
                if v < best[x + q]:
                    best[x + q], frm[x + q], reps[x + q] = v, (x, r), r
        done = 1
        for p in cand[i]:
            if p < floor:
                continue
            top = min(room, limit[p] - p)
            n = 0
            while n < top and d[i + n] == d[p + n]:
                n += 1
            if n <= done:
                continue
            o = i - p
            s, extra = slot(o)
            b = c + f_new + coff[s] + extra
            for q in range(done + 1, n + 1):
                v = b + clen[q]
                if v < best[x + q]:
                    best[x + q], frm[x + q], reps[x + q] = v, (x, o), o
            done = n
    toks, x = [], m
    while x:
        y, o = frm[x]
        toks.append((start + y, x - y, o, o != 0 and o == reps[y]))
        x = y
    return toks[::-1], reps[m]


def pack(records: list[tuple[bool, bytes]], kind: int) -> list[tuple[bool, bytes, float]]:
    """records: (キーフレームの頭か, 命令列。END つき)の並び → (次の区画から書くか, 縮めた列, 戻す時間の見積り µs)の並び"""
    # RAM に戻したときの並び(通し番地)を先に決める
    place, pos = [], 0
    base = 0                                                  # いまのキーフレームが始まる番地
    for key, s in records:
        assert s[-1] == codec.OP_END and len(s) <= PART_MAX
        seg = False
        if key:
            pos = base = -(-pos // SEG) * SEG
        elif pos % SEG + len(s) > SEG or (pos and pos % SEG == 0):
            pos, seg = -(-pos // SEG) * SEG, True
        place.append((pos, base, seg))
        pos += len(s)
    d = bytearray(pos)
    limit = np.zeros(pos, np.int64)                           # 0 = 使っていない所
    seg_end: dict[int, int] = {}
    for (p, _, _), (_, s) in zip(place, records):
        d[p:p + len(s)] = s
        seg_end[p // SEG] = p + len(s)
    for g, e in seg_end.items():
        limit[g * SEG:e] = e
    cand = _candidates(np.frombuffer(bytes(d), np.uint8), limit)
    limit = limit.tolist()
    d = bytes(d)

    cost = ([8.0] * 256, [0.0] + [3.0 + s / 2 + e for s, e in _LEN[1:]], [4.5] * 35, 1.0, 2.0, 2.0)
    for turn in range(4):
        parsed, rep = [], 0
        for (p, b, _), (key, s) in zip(place, records):
            toks, rep = _parse(d, p, p + len(s) - 1, b, cand, limit, cost, 0 if key else rep)
            parsed.append(toks)
        clit, cl, co = Counter(), Counter(), Counter({EOB: len(records)})     # 終わりの印も「新しい距離」から入る
        clit[NEW] = len(records)
        for toks in parsed:
            for p, n, o, same in toks:
                if not o:
                    clit[d[p]] += 1
                else:
                    cl[_LEN[n][0]] += 1
                    clit[REP if same else NEW] += 1
                    if not same:
                        co[slot(o)[0]] += 1
        rare = [b for b, _ in clit.most_common() if b < 256][LITERALS:]
        if rare:
            clit[ESC] = sum(clit.pop(b) for b in rare)
        tl, to, tt = _tree(cl), _tree(co), _tree(clit)
        kl, ko, kt = _codes(tl), _codes(to), _codes(tt)
        if turn < 3:
            rest = (kt[ESC][1] if ESC in kt else 10) + 8.0
            lit = [float(kt[b][1]) if b in kt else rest for b in range(256)] if kind == 2 else [8.0] * 256
            flags = (0.0, kt[NEW][1], kt[REP][1] if REP in kt else 10) if kind == 2 else (1.0, 2.0, 2.0)
            cost = (lit, [0.0] + [(kl[s][1] if s in kl else 10) + e for s, e in _LEN[1:]],
                    [float(ko[s][1]) if s in ko else 10.0 for s in range(35)], *flags)

    out = []
    for (_, _, seg), (key, _), toks in zip(place, records, parsed):
        w = _Bits()
        if key:
            w.tree(tl)
            w.tree(to)
            if kind == 2:
                w.tree(tt)
        for p, n, o, same in toks:
            if not o:
                if kind == 1:
                    w.put(0, 1)
                elif d[p] in kt:
                    w.put(*kt[d[p]])
                    continue
                else:
                    w.put(*kt[ESC])
                w.byte(d[p])
                continue
            if kind == 1:
                w.put(3 if same else 2, 2)
            else:
                w.put(*kt[REP if same else NEW])
            if not same:
                w.put(*ko[slot(o)[0]])
                w.value(o)
            w.put(*kl[_LEN[n][0]])
            w.value(n)
        w.put(*((2, 2) if kind == 1 else kt[NEW]))
        w.put(*ko[EOB])
        us = sum(COST_COPY + COST_BYTE * n if o else COST_LIT[kind] for _, n, o, _ in toks)
        out.append((seg, bytes(w.out), us))
    return out


class Unpacker:
    """縮めた記録を戻す(再生ツールと同じ手順。確認用)"""

    def __init__(self, kind: int):
        self.kind, self.ram = kind, bytearray(RING)
        self.seg = self.off = self.dist = 0

    def record(self, flags: int, data: bytes) -> bytes:
        i, bits, left = 0, 0, 0

        def bit():
            nonlocal i, bits, left
            if not left:
                bits, left, i = data[i], 8, i + 1
            left -= 1
            return bits >> left & 1

        def number(n):
            v = 0
            for _ in range(n):
                v = v << 1 | bit()
            return v

        def tree():
            return tuple(number(9) if bit() else tree() for _ in range(2))

        def symbol(t):
            while not isinstance(t, int):
                t = t[bit()]
            return t

        def value(s):
            nonlocal i
            if s < 4:
                return s
            n, v = s // 2 - 1, 2 | s & 1
            if n > 8:
                v = (v << (n - 8) | number(n - 8)) << 8 | data[i]
                i += 1
                return v
            return v << n | number(n)

        if flags & container.F_KEY and not flags & container.F_CONT:
            self.seg, self.off = (self.seg + 1) % 8, 0
            self.len_tree, self.off_tree = tree(), tree()
            self.lit_tree = tree() if self.kind == 2 else None
        elif flags & container.F_SEG:
            self.seg, self.off = (self.seg + 1) % 8, 0
        head = self.seg * SEG + self.off
        pos = head
        while True:
            if self.kind == 2:
                t = symbol(self.lit_tree)
            else:
                t = ESC if not bit() else REP if bit() else NEW
            if t < 256 or t == ESC:
                if t == ESC:
                    t = data[i]
                    i += 1
                self.ram[pos] = t
                pos += 1
                continue
            if t == NEW:
                s = symbol(self.off_tree)
                if s == EOB:
                    break
                self.dist = value(s)
            for _ in range(value(symbol(self.len_tree))):
                self.ram[pos] = self.ram[(pos - self.dist) % RING]
                pos += 1
        if i != len(data):
            raise ValueError("縮めた記録の長さが合いません")
        self.ram[pos] = codec.OP_END
        self.off = pos + 1 - self.seg * SEG
        if self.off > SEG:
            raise ValueError("記録が RAM の区画をはみ出しました")
        return bytes(self.ram[head:pos + 1])


def split(stream: bytes) -> list[bytes]:
    """大きなコマの命令列を、命令の切れ目で PART_MAX 以下に分ける(どれも END つき)"""
    if len(stream) <= PART_MAX:
        return [stream]
    parts, cur = [], bytearray()
    for c in codec.split_commands(stream):
        while len(c) > PART_MAX // 2:                         # 長い LIT
            c, rest = container._split_lit(c, PART_MAX // 2)
            if len(cur) + len(c) >= PART_MAX:
                parts.append(bytes(cur) + b"\xff")
                cur = bytearray()
            cur += c
            c = rest
        if len(cur) + len(c) >= PART_MAX:
            parts.append(bytes(cur) + b"\xff")
            cur = bytearray()
        cur += c
    parts.append(bytes(cur) + b"\xff")
    return parts


def write_chunks(cw: container.ChunkWriter, frames: list[tuple[bool, bytes]], sounds: list[tuple[int, bytes | None]], kind: int) -> list[float]:
    """全部のコマを縮めてチャンクに詰める。frames: (キーフレームか, 命令列)、sounds: (長さの欄の値, 音声)。
    返り値: コマごとの、戻す時間の見積り(µs)"""
    times = []
    parts = [split(s) for _, s in frames]
    packed = iter(pack([(key and j == 0, s) for (key, _), ps in zip(frames, parts) for j, s in enumerate(ps)], kind))
    for i, ((key, _), ps, (ns, a)) in enumerate(zip(frames, parts, sounds)):
        times.append(0.0)
        for j in range(len(ps)):
            last = j == len(ps) - 1
            seg, data, us = next(packed)
            times[-1] += us
            flags = ((container.F_KEY if key and j == 0 else 0) | (0 if last else container.F_MORE)
                     | (container.F_CONT if j else 0) | (container.F_SEG if seg else 0))
            sound = a if last else (None if a is None else b"")
            cw.put_packed(i, flags, data, ns if last else 0, sound)
    return times


def lateness(unpack_us: list[float], draw_us: list[float], fps: float) -> list[float]:
    """コマごとの、描き終わりの遅れの見積り(µs。出す時刻から)。空いた時間に AHEAD 個先まで戻しておく動きをまねる"""
    left = list(unpack_us)
    left[0] = 0.0                                             # 最初のコマは、音を始める前に戻してある
    now, ready, out = 0.0, 0, []
    for i, draw in enumerate(draw_us):
        due = i * 1e6 / fps
        while ready < len(left) and (ready <= i or (now < due and ready < i + AHEAD)):
            step = left[ready] if ready <= i else min(left[ready], due - now)
            now += step
            left[ready] -= step
            if left[ready] <= 0:
                ready += 1
        now = max(now, due) + draw * DRAW_SCALE
        out.append(now - due)
    return out
