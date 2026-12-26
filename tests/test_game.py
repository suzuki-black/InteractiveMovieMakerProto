"""台本(game.toml)の読み取りと、ROM の表の試験。"""
import argparse
import shutil
import struct
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from msxvideo import codec, container, game, modes, roll  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="msxgame_test_"))
BASE = """
[game]
first = "a"
gameover = "over"
[node.a]
placeholder = 1.0
loop = true
start = "s"
[node.s]
placeholder = 3.0
miss = "m"
next = "a"
[[node.s.cue]]
at = 0.5
window = 0.5
press = "right"
also = ["button"]
pos = [200, 90]
ok = "a"
[node.m]
placeholder = 1.0
next = "@retry"
[node.over]
placeholder = 1.0
next = "a"
"""


def script(text: str) -> Path:
    p = TMP / "game.toml"
    p.write_text(text, encoding="utf-8")
    return p


class GameTest(unittest.TestCase):

    def bad(self, text: str, word: str):
        with self.assertRaises(SystemExit) as c:
            game.load(script(text))
        self.assertIn(word, str(c.exception))

    def test_errors(self):
        self.bad(BASE.replace('miss = "m"', 'miss = "x"'), "行き先 x がありません")
        self.bad(BASE + "[node.z]\n", "どこからも行けません")
        self.bad(BASE.replace('gameover = "over"', ""), "gameover が要ります")
        self.bad(BASE.replace('pos = [200, 90]', 'pos = [250, 90]'), "pos は")
        self.bad(BASE.replace('window = 0.5', 'window = 3.0'), "受付時間が")
        self.bad(BASE.replace('press = "right"', 'press = "jump"'), "press(")
        self.bad(BASE.replace("[node.m]", '[[node.s.cue]]\nat = 1.0\npress = "up"\n[node.m]'), "重なります")
        self.bad(BASE.replace("loop = true", "lop = true"), "知らない項目 lop")
        self.bad(BASE.replace("[game]", "[game"), "書き方の誤り")

    def test_rom(self):
        player = ROOT / "player/build/player.bin"
        if not player.exists():
            self.skipTest("再生ツールがビルドされていない(make player)")
        a = argparse.Namespace(script=str(script(BASE)), player=str(player), build=str(TMP / "b"),
                               out=str(TMP / "g.rom"), difficulty="hard")
        game.run(a)
        rom = (TMP / "g.rom").read_bytes()
        self.assertEqual(rom[0x10:0x18], b"ASCII16X")                                  # ROM の形式の目印
        t = rom[16384:32768]
        self.assertEqual(t[:4], b"MSXG")
        ver, mode, first, nn, nc, lives, over, diff, o1, o2, o3, o4, np_, _ = struct.unpack_from("<8B4H2B", t, 4)
        self.assertEqual((ver, mode, first, nn, nc, lives, over, diff), (1, 1, 0, 4, 4, 3, 3, 2))
        self.assertEqual(t[o2 + 16:o2 + 24], bytes([1, 4, 0, 0, 1, 0, 0xFF, 2]))      # 場面 s
        self.assertEqual(t[o2 + 32 + 5], 0xFE)                                         # m → @retry
        at, e, n, h, mask, icon, x, y, ok, miss, kind = struct.unpack_from("<H10B", t, o3)
        self.assertEqual((at, e, n, h), (30, 45, 30, 18))
        self.assertEqual((mask, icon, x, y, ok, miss, kind), (8 | 16, 4, 184, 73, 0, 0xFF, 0))
        self.assertEqual(np_, 11)
        for i in range(nc):                                                            # クリップの頭 = キーフレーム
            bank, chunks = struct.unpack_from("<HH", t, o1 + 48 * i)
            self.assertEqual(rom[bank * 16384] & 1, 1)
            self.assertEqual(t[o1 + 48 * i + 16 + 30:o1 + 48 * i + 48], bytes([0x71, 7]))   # 15 番 = 矢印の色
        # 動画が長さより短い指示は止める
        with self.assertRaises(SystemExit) as c:
            game.run(argparse.Namespace(**{**vars(a), "script": str(script(BASE.replace("at = 0.5", "at = 2.8")))}))
        self.assertIn("超えます", str(c.exception))

    def test_roll(self):
        """エンドロール: どのコマの時刻でも、画面に見える行がもう VRAM に入っている"""
        d = TMP / "roll"
        d.mkdir(exist_ok=True)
        (d / "e.txt").write_text("; memo\n# STAFF\n" + "\n".join(f"LINE {i}" for i in range(20)) + "\n## END\n", encoding="utf-8")
        text = BASE.replace("[game]", '[game]\nmode = "sc3s"\nfps = 20').replace('[node.over]\nplaceholder = 1.0', '[node.over]\nroll = "e.txt"\nhold = 1.0')
        for speed in roll.SPEEDS:
            r = roll.load(d, "e.txt", speed, None, 1.0)
            out = TMP / f"r{speed}"
            out.mkdir(exist_ok=True)
            roll.build(r, out, 20, 11025)
            idx = container.parse_index((out / "index.bin").read_bytes())
            pal = np.array([((idx["ext"]["palette"][2 * i] >> 4) & 7, idx["ext"]["palette"][2 * i + 1] & 7, idx["ext"]["palette"][2 * i] & 7) for i in range(16)])
            a, b = modes.solve_sc3s(r.strip, modes.palette_to_rgb(pal))
            vram, addr, frame = bytearray(0x20000), 0, 0
            for i in range(len(idx["chunks"])):
                for flags, video, _, _ in container.iter_records((out / f"chunk_{i:03d}.bin").read_bytes()):
                    addr = codec.apply_frame(vram, video, addr, 0)
                    if flags & container.F_MORE:
                        continue
                    for late in (0.0, 0.12):                       # 描くのが遅れても、早く見えるだけの余裕がある
                        top = r.scroll(frame / 20 + late) // 4
                        for base, m, n in ((0, a, 48), (0x1000, b, 49)):
                            for y in range(top, min(top + n, len(m))):
                                got = [vram[base + int(q)] for q in roll._ADDR[y % 64]]
                                self.assertEqual(got, ((m[y, 0::2] << 4) | m[y, 1::2]).tolist(), (speed, frame, y))
                    frame += 1
            self.assertEqual(frame, idx["frames"])
        sc = game.load(script(text))
        self.assertEqual((sc["nodes"][3]["roll"].step, sc["nodes"][3]["roll"].travel), (2, r.travel))
        self.bad(text.replace("e.txt", "none.txt"), "文言のファイル")
        self.bad(text.replace('mode = "sc3s"', 'mode = "sc4"'), "sc3s")
        self.bad(text.replace("hold = 1.0", "speed = 25"), "speed は")
        (d / "e.txt").write_text("THIS LINE IS FAR TOO LONG FOR THE SCREEN\n", encoding="utf-8")
        self.bad(text, "幅を超えます")
        (d / "e.txt").write_text("日本語\n", encoding="utf-8")
        self.bad(text, "使えない文字")


def tearDownModule():
    shutil.rmtree(TMP, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
