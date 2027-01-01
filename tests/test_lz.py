"""映像の高圧縮(lz / lzh)と、音声の 2 ビット圧縮の試験。"""
import argparse
import random
import struct
import sys
import tempfile
import unittest
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from msxvideo import adpcm, codec, container, game, lz  # noqa: E402


def streams(n: int, seed: int) -> list[bytes]:
    """命令列に似せたバイトの並び(前に出たものの写しと、新しいバイトが混ざる)"""
    r = random.Random(seed)
    past, out = bytearray(r.randbytes(300)), []
    for _ in range(n):
        s = bytearray()
        for _ in range(r.randint(0, 60)):
            if r.random() < 0.7:
                p = r.randrange(len(past) - 1)
                s += past[p:p + r.choice((2, 3, 5, 9, 70, 400))]
            else:
                s += r.randbytes(r.randint(1, 12))
        s = s[:lz.PART_MAX - 1]
        past += s
        out.append(bytes(s) + b"\xff")
    return out


def round_trip(records, kind: int) -> int:
    """縮めて戻し、同じ列になることを確かめる。返り値: 縮めた大きさ"""
    packed = lz.pack(records, kind)
    u = lz.Unpacker(kind)
    for i, ((key, s), (seg, data, us)) in enumerate(zip(records, packed)):
        flags = (container.F_KEY if key else 0) | (container.F_SEG if seg else 0)
        if u.record(flags, data) != s or us < 0:
            raise AssertionError(f"戻した列が違う: 種類 {kind}、記録 {i}")
    return sum(len(d) for _, d, _ in packed)


class LzTest(unittest.TestCase):

    def both(self, records):
        """lz と lzh を別のプロセスで同時に試す(時間がかかるため)。返り値: 縮めた大きさ"""
        with ProcessPoolExecutor(2) as ex:
            return list(ex.map(round_trip, [records] * 2, (1, 2)))

    def test_ring(self):
        """RAM の輪(128KB)を 1 周より多く回り、遠くからも写す"""
        s = streams(190, 1)
        self.assertGreater(sum(map(len, s)), 1.1 * lz.RING)
        rec = [(i == 0, x) for i, x in enumerate(s)]
        for size in self.both(rec):
            self.assertLess(size, 0.8 * sum(map(len, s)))

    def test_keyframes(self):
        """途中のキーフレームから先は、その前を写さない(そこから戻し始められる)"""
        s = streams(24, 2)
        rec = [(i % 9 == 0, x) for i, x in enumerate(s)]
        for kind in (1, 2):
            packed = lz.pack(rec, kind)
            u = lz.Unpacker(kind)
            for (key, x), (seg, data, _) in list(zip(rec, packed))[9:]:
                self.assertEqual(u.record((1 if key else 0) | (container.F_SEG if seg else 0), data), x)

    def test_edges(self):
        for rec in ([b"\xff"], [b"\x00\xff"], [bytes(lz.PART_MAX - 1) + b"\xff"] * 5,
                    [bytes(range(256)) * 31 + b"\xff"] * 3, [b"ab" * 200 + b"\xff", b"\xff", b"ab" * 200 + b"\xff"]):
            self.both([(i == 0, x) for i, x in enumerate(rec)])

    def test_split(self):
        """大きなコマは命令の切れ目で分かれ、続けて当てると同じ絵になる"""
        v = np.random.default_rng(3).integers(0, 256, 27000, dtype=np.uint8).tobytes()
        s = codec.encode_frame(None, [(0x100, v)], True, near=True)
        parts = lz.split(s)
        self.assertGreater(len(parts), 1)
        self.assertLessEqual(max(map(len, parts)), lz.PART_MAX)
        ram, addr, near = bytearray(0x20000), 0, [0]
        for p in parts:
            addr = codec.apply_frame(ram, p, addr, 0, near)
        self.assertEqual(bytes(ram[0x100:0x100 + len(v)]), v)

    def test_near_address(self):
        a = bytearray(2000)
        b = bytearray(a)
        for i in (3, 200, 455, 456, 1500):
            b[i] = 7
        s = codec.encode_frame([(0, bytes(a))], [(0, bytes(b))], False, near=True)
        self.assertIn(0xC4, [c[0] for c in codec.split_commands(s)])
        codec.apply_frame(a, s)
        self.assertEqual(a[:2000], b)

    def test_lateness(self):
        """軽いコマの間に貯めた分で、重いコマを乗り切る。重いコマが続けば遅れる"""
        draw = [5000.0] * 40
        one = lz.lateness([20000.0] * 20 + [90000.0] + [20000.0] * 19, draw, 20)
        self.assertLess(max(one), 50000)
        self.assertGreater(max(lz.lateness([60000.0] * 40, draw, 20)), 200000)

    def test_audio_2bit(self):
        t = np.arange(4000)
        x = 128 + 60 * np.sin(t / 9) * np.sin(t / 700)
        d = adpcm.pack(adpcm.encode(x, 2), 2)
        self.assertEqual(len(d), 1000)
        y = np.frombuffer(adpcm.decode(d, 2), np.uint8)
        self.assertEqual(len(y), 4000)
        self.assertGreater(10 * np.log10(((x - 128) ** 2).mean() / ((x - y) ** 2).mean()), 12)

    def test_asm_tables(self):
        """再生ツールの表が、いまの adpcm.py と同じ"""
        self.assertEqual((adpcm.ASM / "adpcm_table.asm").read_text(encoding="utf-8"), adpcm.asm_table())
        for name, text in adpcm.asm_table2().items():
            self.assertEqual((adpcm.ASM / f"adpcm2_{name}.asm").read_text(encoding="utf-8"), text)


class GamePackTest(unittest.TestCase):
    TEXT = """
[game]
mode = "sc3s"
fps = 20
pack = "lzh"
audio_bits = 2
first = "a"
[node.a]
placeholder = 1.0
next = "b"
[node.b]
placeholder = 1.0
pack = "lz"
audio_bits = 4
audio_rate = 8000
next = "c"
[node.c]
placeholder = 1.0
pack = "none"
audio_bits = 4
next = "a"
"""

    def test_per_scene(self):
        player = ROOT / "player/build/player.bin"
        if not player.exists():
            self.skipTest("再生ツールがビルドされていない(make player)")
        with tempfile.TemporaryDirectory(prefix="msxlz_test_") as d:
            d = Path(d)
            p = d / "game.toml"
            p.write_text(self.TEXT, encoding="utf-8")
            game.run(argparse.Namespace(script=str(p), player=str(player), build=str(d / "b"), out=str(d / "g.rom"), difficulty=None))
            t = (d / "g.rom").read_bytes()[16384:32768]
            self.assertEqual(t[4], game.VERSION_PACKED)
            o = struct.unpack_from("<H", t, 12)[0]
            kinds = [t[o + 48 * i + 11] for i in range(3)]
            audio = [container.parse_index((d / "b" / n / "index.bin").read_bytes())["bits"] for n in "abc"]
            self.assertEqual([k & 3 for k in kinds], [2, 1, 0])
            self.assertEqual([2 if k & 4 else 4 for k in kinds], audio)
            for bad, word in (('pack = "zip"', "pack は"), ("audio_bits = 3", "audio_bits は"), ("audio_rate = 99", "audio_rate は")):
                key = bad.split(" =")[0]
                text = "\n".join(bad if l.startswith(key) else l for l in self.TEXT.splitlines())
                p.write_text(text, encoding="utf-8")
                with self.assertRaises(SystemExit) as c:
                    game.load(p)
                self.assertIn(word, str(c.exception))


if __name__ == "__main__":
    unittest.main()
