"""コマの記録・チャンク・目次(index.bin)。形式は docs/format.md。

チャンクの中身 = 記録の並び + 終わりの印(0xFF)
記録 = [フラグ 1][映像の長さ 2][映像(命令列。END で終わる)][音声の長さ 2][音声]
  フラグ    bit0 KEY  … このコマはキーフレーム(前のコマを使わない)
            bit1 MORE … このコマはまだ続く(次の記録が続き)
            bit2 CONT … この記録は前の記録の続き(コマの頭ではない)
            bit3 SEG  … 高圧縮(lz.py): 戻した命令列を RAM の次の区画の頭から置く
  音声の長さ bit15 = 1 なら無音(データ無し)で、下位 15 ビットがサンプル数
            bit15 = 0 ならサンプル数(偶数)で、その半分のバイト数の 4 ビット圧縮(adpcm.py)が続く
            (2 ビット圧縮のときも「バイト数 × 2」を書く。サンプル数はその 2 倍)
"""
from __future__ import annotations

import struct
from dataclasses import dataclass, field

from .codec import OP_END, split_commands

F_KEY = 0x01
F_MORE = 0x02
F_CONT = 0x04
F_SEG = 0x08
CHUNK_END = 0xFF

MAGIC = b"MSXV"
VERSION = 2                # 2: 音声を 4 ビット圧縮にした
VERSION_PACKED = 3         # 3: 映像の高圧縮か、音声の 2 ビット圧縮を使っている(使わなければ 2 のまま)
HEADER_SIZE = 22
ENTRY_SIZE = 13
EXT_TAG = b"PLY1"
EXT_SIZE = 40
REC_OVERHEAD = 5          # フラグ 1 + 映像の長さ 2 + 音声の長さ 2


@dataclass
class Chunk:
    data: bytearray = field(default_factory=bytearray)
    start_frame: int = -1
    frame_count: int = 0       # このチャンクで始まるコマの数
    audio_bytes: int = 0       # 音声の長さの欄と音声データの合計
    video_bytes: int = 0       # フラグ・映像の長さの欄と映像データの合計
    key_frames: list = field(default_factory=list)


class ChunkWriter:
    """記録をチャンクに詰める。1 チャンクは chunk_max バイト以下(終わりの印を含む)。"""

    def __init__(self, chunk_max: int):
        if chunk_max < 64:
            raise ValueError("chunk_max が小さすぎます")
        self.chunk_max = chunk_max
        self.chunks: list[Chunk] = []
        self.warnings: list[str] = []
        self.split_frames: list[int] = []

    @property
    def cur(self) -> Chunk | None:
        return self.chunks[-1] if self.chunks else None

    def room(self) -> int:
        """今のチャンクに入る記録のバイト数(終わりの印の 1 バイトを除いた残り)。"""
        if self.cur is None:
            return -1
        return self.chunk_max - 1 - len(self.cur.data)

    def new_chunk(self):
        if self.cur is not None:
            self.cur.data.append(CHUNK_END)
        self.chunks.append(Chunk())

    def finish(self):
        if self.cur is not None:
            self.cur.data.append(CHUNK_END)

    def fits(self, video: bytes, audio_len: int) -> bool:
        return self.cur is not None and REC_OVERHEAD + len(video) + audio_len <= self.room()

    def _put(self, flags: int, video: bytes, nsamples: int, audio: bytes | None, frame_no: int):
        c = self.cur
        if not (flags & F_CONT):
            if c.frame_count == 0:
                c.start_frame = frame_no
            c.frame_count += 1
            if flags & F_KEY:
                c.key_frames.append(frame_no)
        c.data.append(flags)
        c.data += struct.pack("<H", len(video))
        c.data += video
        if audio is None:
            c.data += struct.pack("<H", 0x8000 | nsamples)
            c.audio_bytes += 2
        else:
            assert len(audio) * 2 == nsamples
            c.data += struct.pack("<H", nsamples)
            c.data += audio
            c.audio_bytes += 2 + len(audio)
        c.video_bytes += 3 + len(video)

    def put_packed(self, frame_no: int, flags: int, video: bytes, nsamples: int, audio: bytes | None):
        """縮めた記録を詰める(途中では分けられないので、入らなければ次のチャンクへ)"""
        if not self.fits(video, len(audio or b"")):
            self.new_chunk()
            if not self.fits(video, len(audio or b"")):
                raise ValueError(f"コマ {frame_no} の記録が 1 チャンクに入りません")
        self._put(flags, video, nsamples, audio, frame_no)

    def put_frame(self, frame_no: int, key: bool, video: bytes, nsamples: int, audio: bytes | None):
        """1 コマを詰める。今のチャンクに入らないときは呼ぶ側が新しいチャンクを始めてから呼ぶ。
        新しいチャンクにも入らない大きさなら、命令の切れ目で分けて次のチャンクへまたがせる。"""
        alen = len(audio) if audio is not None else 0
        if self.fits(video, alen):
            self._put(F_KEY if key else 0, video, nsamples, audio, frame_no)
            return
        # 分ける。映像は命令の切れ目で、音声はバイト(2 サンプル)の間ならどこでも切れる
        self.split_frames.append(frame_no)
        cmds = split_commands(video)
        flags_first = F_KEY if key else 0
        part_flags = flags_first
        ai = 0
        ci = 0
        while True:
            room = self.room() - REC_OVERHEAD - 1          # 1 = 区切りの END
            if room < 8:
                self.new_chunk()
                continue
            part = bytearray()
            while ci < len(cmds) and len(part) + len(cmds[ci]) <= room:
                part += cmds[ci]
                ci += 1
            if ci < len(cmds) and not part:
                # 1 つの命令が大きすぎる(LIT 長)。命令を割る
                cmd = cmds[ci]
                head, rest = _split_lit(cmd, room)
                part += head
                cmds[ci] = rest
            part.append(OP_END)
            video_done = ci >= len(cmds)
            if video_done:
                left = self.room() - REC_OVERHEAD - len(part)
                if audio is None:
                    take_a = nsamples
                    a_bytes = None
                else:
                    a_bytes = audio[ai:ai + min(alen - ai, max(left, 0))]
                    ai += len(a_bytes)
                    take_a = 2 * len(a_bytes)
                done = (audio is None) or ai >= alen
            else:
                take_a, a_bytes, done = 0, (b"" if audio is not None else None), False
            flags = part_flags | (0 if done else F_MORE)
            self._put(flags, bytes(part), take_a, a_bytes if a_bytes is not None else None, frame_no)
            if done:
                return
            part_flags = (flags_first & F_KEY) | F_CONT
            self.new_chunk()


def _split_lit(cmd: bytes, room: int):
    """LIT の命令を、頭の room バイト以内と残りに割る。"""
    op = cmd[0]
    if op < 0x40:
        data = cmd[1:]
    elif 0x80 <= op < 0xA0:
        data = cmd[2:]
    else:
        raise ValueError("この命令は割れない")
    take = max(1, min(len(data) - 1, room - 2))
    from .codec import _emit_lit
    a = bytearray()
    _emit_lit(a, data[:take])
    b = bytearray()
    _emit_lit(b, data[take:])
    return bytes(a), bytes(b)


def build_index(*, mode_id: int, width: int, height: int, fps: int, frames: int, rate: int,
                bits: int, keyint: int, chunks: list[Chunk], first_bank: int,
                palette_vdp: bytes, period256: int, loop: bool = False, mapper: int = 0, pack: int = 0) -> bytes:
    """pack: 映像の高圧縮の種類(0 なし / 1 lz / 2 lzh)。bits = 2 なら音声が 2 ビット"""
    kind = pack | (4 if bits == 2 else 0)
    out = bytearray()
    out += MAGIC
    out += struct.pack("<BBHHHIHBBH", VERSION_PACKED if kind else VERSION, mode_id, width, height, fps, frames,
                       rate & 0xFFFF, bits, keyint, len(chunks))
    assert len(out) == HEADER_SIZE
    for i, c in enumerate(chunks):
        out += struct.pack("<BHIHHH", (first_bank + i) & 0xFF, 0, max(c.start_frame, 0),
                           c.frame_count, c.audio_bytes, c.video_bytes)
    ext = bytearray(EXT_TAG)
    ext += palette_vdp
    ext += struct.pack("<HBB", period256, (1 if loop else 0) | kind << 1, mapper)
    assert len(ext) == EXT_SIZE
    out += ext
    return bytes(out)


def parse_index(data: bytes) -> dict:
    if data[:4] != MAGIC:
        raise ValueError("index.bin ではありません(MSXV が無い)")
    (ver, mode, w, h, fps, frames, rate, bits, keyint, n) = struct.unpack_from("<BBHHHIHBBH", data, 4)
    if ver not in (VERSION, VERSION_PACKED):
        raise ValueError(f"index.bin の形式がバージョン {ver} です(読めるのは {VERSION} と {VERSION_PACKED})。convert をやり直してください")
    table = []
    for i in range(n):
        bank, off, sf, fc, ab, vb = struct.unpack_from("<BHIHHH", data, HEADER_SIZE + i * ENTRY_SIZE)
        table.append(dict(bank=bank, offset=off, start_frame=sf, frame_count=fc,
                          audio_bytes=ab, video_bytes=vb))
    e = HEADER_SIZE + n * ENTRY_SIZE
    ext = None
    if data[e:e + 4] == EXT_TAG:
        period256, flags, mapper = struct.unpack_from("<HBB", data, e + 36)
        ext = dict(offset=e, palette=data[e + 4:e + 36], period256=period256, loop=bool(flags & 1),
                   mapper=mapper, kind=flags >> 1 & 7)
    return dict(version=ver, mode=mode, width=w, height=h, fps=fps, frames=frames, rate=rate,
                bits=bits, keyint=keyint, chunks=table, ext=ext)


def iter_records(chunk: bytes):
    """チャンクの記録を順に返す: (flags, video, nsamples, 4 ビット圧縮の音声 or None)。"""
    i = 0
    while True:
        flags = chunk[i]
        if flags == CHUNK_END:
            return
        vlen = struct.unpack_from("<H", chunk, i + 1)[0]
        video = chunk[i + 3:i + 3 + vlen]
        i += 3 + vlen
        alen = struct.unpack_from("<H", chunk, i)[0]
        i += 2
        if alen & 0x8000:
            yield flags, video, alen & 0x7FFF, None
        else:
            yield flags, video, alen, chunk[i:i + alen // 2]
            i += alen // 2
