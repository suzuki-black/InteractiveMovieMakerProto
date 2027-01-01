"""1 コマ分の命令列(RLE と差分)の符号化・復元と、再生にかかる時間の見積り。

命令(1 バイト目で種類が決まる。docs/format.md と player/src/player.asm に同じ表がある)

  00nnnnnn                      LIT 短: 続く n+1 バイト(1〜64)をそのまま書く
  01nnnnnn v                    RUN 短: v を n+1 回(1〜64)書く
  100nnnnn nnnnnnnn ...         LIT 長: 13 ビットの n+1(1〜8192)バイト
  101nnnnn nnnnnnnn v           RUN 長: v を n+1 回(1〜8192)
  1100000a llllllll hhhhhhhh    ADDR : VRAM の書き込み位置を a:h:l(17 ビット)にする
  11000010 llllllll hhhhhhhh p0 p1 p2 p3
                                REP4 : 4 バイトの並び p0〜p3 を (h:l)+1 回(1〜65536)書く(SC12 の平らな面)
  11000011 x y w h v            FILL : VDP の HMMV で、横 x〜x+w(バイト単位。w は 1 を引いた値)、
                                       縦 y〜y+h(h も 1 を引いた値)の四角を v で塗る(SC5・SC12 だけ)。
                                       VDP が塗るので CPU は先へ進める。書き込みの番地は変わらないので、
                                       後に LIT・RUN・REP4 が続くときは、変換ツールが ADDR を入れる
  11000100 d                    SKIP : 前に飛んだ番地(SKIP・ADDR16)から d(1〜255)先へ飛ぶ   高圧縮(lz.py)の
  11000101 llllllll hhhhhhhh    ADDR16: h:l へ飛ぶ                                          ときだけ使う
  11111111                      END  : このコマ(またはこの区切り)の終わり

差分のコマは「前のコマから変わっていないところ」を ADDR で飛ばす。VRAM には前のコマが
残っているので、飛ばすことがそのまま「前のコマからのコピー」になる。
"""
from __future__ import annotations

import numpy as np

OP_END = 0xFF

# 再生にかかる時間の見積り(R800 モード、µs)。openMSX で SC5・8kHz の 118 コマを測り、最小二乗で合わせた値
# (中央の誤差 9%。8kHz の PCM の手間を含む。docs/性能.md)
COST_CMD = 13.0        # 命令 1 つの読み取りと分岐と PCM の見回り
COST_LIT = 12.0        # LIT の 1 バイト(R800 の VDP への書き込みは 1 バイト 8.67µs)
COST_RUN = 8.0         # RUN・REP4 の 1 バイト
COST_ADDR = 28.0       # ADDR の VDP への 4 回の書き込み(命令の分は COST_CMD)
COST_FILL = 200.0      # FILL の VDP のレジスタへの 13 回の書き込みと、前の塗りを待つ時間

MIN_RUN = 4            # これより短い同じ値の並びは LIT に含める
MIN_REP4 = 16          # REP4 にする最短のバイト数
MIN_FILL = 24          # FILL(VDP に塗らせる)にする最短のバイト数
MIN_GAP = 6            # これより短い「変わっていない区間」は飛ばさずに書き直す


def _emit_lit(out: bytearray, data: bytes):
    i = 0
    while i < len(data):
        n = min(len(data) - i, 8192)
        if n <= 64:
            out.append(n - 1)
        else:
            out.append(0x80 | ((n - 1) >> 8))
            out.append((n - 1) & 0xFF)
        out += data[i:i + n]
        i += n


def _emit_run(out: bytearray, v: int, n: int):
    while n > 0:
        m = min(n, 8192)
        if m <= 64:
            out.append(0x40 | (m - 1))
        else:
            out.append(0xA0 | ((m - 1) >> 8))
            out.append((m - 1) & 0xFF)
        out.append(v)
        n -= m


def _emit_addr(out: bytearray, addr: int):
    out.append(0xC0 | ((addr >> 16) & 1))
    out.append(addr & 0xFF)
    out.append((addr >> 8) & 0xFF)


def _emit_addr_near(out: bytearray, addr: int, last: int | None):
    """高圧縮のときの ADDR。前に飛んだ番地 last から近ければ、差の 1 バイトで書く(同じ並びが増えて縮みやすい)"""
    if last is not None and 0 < addr - last < 256:
        out += bytes([0xC4, addr - last])
    else:
        out += bytes([0xC5, addr & 0xFF, addr >> 8])


def _emit_rep4(out: bytearray, pat: bytes, reps: int):
    while reps > 0:
        m = min(reps, 65536)
        out.append(0xC2)
        out.append((m - 1) & 0xFF)
        out.append((m - 1) >> 8)
        out += pat
        reps -= m


def _run_lengths(eq: np.ndarray) -> np.ndarray:
    """eq[i] が True の並びの、i から数えた長さ。"""
    n = len(eq)
    idx = np.where(~eq, np.arange(n), n)
    nxt = np.minimum.accumulate(idx[::-1])[::-1]
    return nxt - np.arange(n)


def _emit_fill(out: bytearray, addr: int, n: int, v: int, bpl: int):
    """VRAM の addr から n バイトを v で塗る FILL を出す(行をまたぐときは四角を分ける)。"""
    while n > 0:
        y, x = divmod(addr, bpl)
        if x or n < bpl:
            w, h = min(n, bpl - x), 1
        else:
            w, h = bpl, min(n // bpl, 256)
        out += bytes([0xC3, x, y, w - 1, h - 1, v])
        addr += w * h
        n -= w * h


def _rle(out: bytearray, data: np.ndarray, rep4: bool = False, base: int = 0, fill_bpl: int = 0):
    """data の全部を書く命令を出す(同じ値の並びは RUN か FILL、4 バイトの繰り返しは REP4、それ以外は LIT)。
    base は data の先頭の VRAM 番地、fill_bpl はビットマップの 1 行のバイト数(0 なら FILL を使わない)。"""
    n = len(data)
    if n == 0:
        return
    d = data.astype(np.int16)
    run1 = np.ones(n, dtype=np.int64)
    if n > 1:
        run1[:-1] += _run_lengths(d[1:] == d[:-1])
    if rep4 and n > 4:
        run4 = np.full(n, 4, dtype=np.int64)
        run4[:-4] += _run_lengths(d[4:] == d[:-4])
        run4[-4:] = np.arange(4, 0, -1)
    else:
        run4 = None
    i = 0
    lit_start = None
    addr_ok = True                 # VDP の書き込みの番地が i を指しているか(FILL の後は指していない)
    run1l = run1.tolist()
    run4l = run4.tolist() if run4 is not None else None

    def flush(upto):
        nonlocal lit_start, addr_ok
        if lit_start is not None:
            if not addr_ok:
                _emit_addr(out, base + lit_start)
                addr_ok = True
            _emit_lit(out, data[lit_start:upto].tobytes())
            lit_start = None

    while i < n:
        r = run1l[i]
        if fill_bpl and r >= MIN_FILL:
            flush(i)
            _emit_fill(out, base + i, r, int(data[i]), fill_bpl)
            addr_ok = False
            i += r
            continue
        if r >= MIN_RUN:
            flush(i)
            if not addr_ok:
                _emit_addr(out, base + i)
                addr_ok = True
            _emit_run(out, int(data[i]), r)
            i += r
            continue
        if run4l is not None and run4l[i] >= MIN_REP4:
            reps = run4l[i] // 4
            flush(i)
            if not addr_ok:
                _emit_addr(out, base + i)
                addr_ok = True
            _emit_rep4(out, data[i:i + 4].tobytes(), reps)
            i += reps * 4
            continue
        if lit_start is None:
            lit_start = i
        i += 1
    flush(n)


def encode_frame(prev_segs, cur_segs, key: bool, rep4: bool = False, fill_bpl: int = 0,
                 near: bool = False) -> bytes:
    """1 コマの命令列(最後に END を付ける)。key のときは前のコマを見ずに全部書く。near = 高圧縮用の飛び方"""
    out = bytearray()
    last = None
    for si, (addr, cur) in enumerate(cur_segs):
        c = np.frombuffer(cur, dtype=np.uint8)
        if key or prev_segs is None:
            regions = [(0, len(c))]
        else:
            p = np.frombuffer(prev_segs[si][1], dtype=np.uint8)
            changed = np.flatnonzero(c != p)
            regions = []
            if len(changed):
                # 変わったところの間が MIN_GAP より短ければつなげる
                gaps = np.flatnonzero(np.diff(changed) > MIN_GAP)
                rs = np.concatenate([[0], gaps + 1])
                re_ = np.concatenate([gaps, [len(changed) - 1]])
                for a, b in zip(rs.tolist(), re_.tolist()):
                    regions.append((int(changed[a]), int(changed[b]) + 1))
        for s, e in regions:
            if near:
                _emit_addr_near(out, addr + s, last)
                last = addr + s
            else:
                _emit_addr(out, addr + s)
            _rle(out, c[s:e], rep4, addr + s, fill_bpl)
    out.append(OP_END)
    return bytes(out)


def split_commands(stream: bytes) -> list[bytes]:
    """命令列を命令ごとに切り分ける(END は含めない)。大きすぎるコマを分けるときに使う。"""
    cmds = []
    i = 0
    while i < len(stream):
        op = stream[i]
        if op == OP_END:
            break
        if op < 0x40:
            n = 1 + (op + 1)
        elif op < 0x80:
            n = 2
        elif op < 0xA0:
            n = 2 + (((op & 0x1F) << 8) | stream[i + 1]) + 1
        elif op < 0xC0:
            n = 3
        elif op < 0xC2:
            n = 3
        elif op == 0xC2:
            n = 7
        elif op == 0xC3:
            n = 6
        elif op == 0xC4:
            n = 2
        elif op == 0xC5:
            n = 3
        else:
            raise ValueError(f"unknown op {op:#x} at {i}")
        cmds.append(stream[i:i + n])
        i += n
    return cmds


def apply_frame(vram: bytearray, stream: bytes, addr: int = 0, bpl: int = 0, near: list | None = None) -> int:
    """命令列を VRAM(128KB の bytearray)に当てる。返り値は終わったときの書き込み位置
    (再生ツールと同じく、書き込み位置は記録をまたいで続く)。確認用の復元。near = [最後に飛んだ番地](SKIP の基準。記録をまたいで続く)"""
    i = 0
    near = near if near is not None else [0]
    while True:
        op = stream[i]
        if op == OP_END:
            return addr
        if op < 0x40:
            n = op + 1
            vram[addr:addr + n] = stream[i + 1:i + 1 + n]
            addr += n
            i += 1 + n
        elif op < 0x80:
            n = (op & 0x3F) + 1
            vram[addr:addr + n] = bytes([stream[i + 1]]) * n
            addr += n
            i += 2
        elif op < 0xA0:
            n = (((op & 0x1F) << 8) | stream[i + 1]) + 1
            vram[addr:addr + n] = stream[i + 2:i + 2 + n]
            addr += n
            i += 2 + n
        elif op < 0xC0:
            n = (((op & 0x1F) << 8) | stream[i + 1]) + 1
            vram[addr:addr + n] = bytes([stream[i + 2]]) * n
            addr += n
            i += 3
        elif op < 0xC2:
            addr = ((op & 1) << 16) | stream[i + 1] | (stream[i + 2] << 8)
            i += 3
        elif op == 0xC2:
            n = (stream[i + 1] | (stream[i + 2] << 8)) + 1
            vram[addr:addr + 4 * n] = bytes(stream[i + 3:i + 7]) * n
            addr += 4 * n
            i += 7
        elif op == 0xC3:
            x, y, w, h, v = stream[i + 1], stream[i + 2], stream[i + 3] + 1, stream[i + 4] + 1, stream[i + 5]
            if not bpl:
                raise ValueError("FILL はビットマップのモードだけ")
            for yy in range(y, y + h):
                o = yy * bpl + x
                vram[o:o + w] = bytes([v]) * w
            i += 6
        elif op in (0xC4, 0xC5):
            addr = near[0] = near[0] + stream[i + 1] if op == 0xC4 else stream[i + 1] | stream[i + 2] << 8
            i += 2 if op == 0xC4 else 3
        else:
            raise ValueError(f"unknown op {op:#x} at {i}")
        addr &= 0x1FFFF


def estimate_us(stream: bytes) -> float:
    """命令列の再生にかかる時間の見積り(µs)。"""
    t = 0.0
    for cmd in split_commands(stream):
        op = cmd[0]
        t += COST_CMD
        if op < 0x40:
            t += COST_LIT * (op + 1)
        elif op < 0x80:
            t += COST_RUN * ((op & 0x3F) + 1)
        elif op < 0xA0:
            t += COST_LIT * ((((op & 0x1F) << 8) | cmd[1]) + 1)
        elif op < 0xC0:
            t += COST_RUN * ((((op & 0x1F) << 8) | cmd[1]) + 1)
        elif op == 0xC2:
            t += COST_RUN * 4 * ((cmd[1] | (cmd[2] << 8)) + 1)
        elif op == 0xC3:
            t += COST_FILL
        else:
            t += COST_ADDR
    return t
