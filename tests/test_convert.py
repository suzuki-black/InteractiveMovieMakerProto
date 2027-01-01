"""変換ツールの自動テスト(PC だけで動く。openMSX は使わない)。

  .venv/bin/python -m unittest discover -s tests -v

入力の大きさ・フレームレート・秒数・音声の有無を変えた数秒のテスト動画を ffmpeg で作り、
変換 → チャンクのファイルだけから逆変換して、次を確かめる。
  - 逆変換した VRAM が、変換した VRAM の形とバイト単位で同じ(チャンクの境目で途切れない)
  - 1 チャンクが --chunk-max を超えない
  - チャンクの頭がキーフレーム(大きすぎて分けたコマの続きを除く)
  - コマ数 = 秒数 × fps、音声のサンプル数 = 秒数 × レート
  - pack した ROM の大きさ = バンク数 × 16KB、目次と チャンクが決まったバンクにある
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from msxvideo import container, convert, pack  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="msxvideo_test_"))


def make_video(name: str, w: int, h: int, fps: int, dur: float, audio: bool) -> Path:
    p = TMP / f"{name}.mp4"
    if p.exists():
        return p
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "lavfi",
           "-i", f"testsrc2=size={w}x{h}:rate={fps}:duration={dur}"]
    if audio:
        cmd += ["-f", "lavfi", "-i", f"sine=frequency=500:sample_rate=22050:duration={dur}",
                "-c:a", "aac", "-shortest"]
    cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p", str(p)]
    subprocess.run(cmd, check=True)
    return p


def convert_args(src: Path, out: Path, **kw) -> argparse.Namespace:
    d = dict(input=str(src), mode="sc5", size=None, fit="keep", fps=6, audio_rate=11025, audio_bits=4,
             no_audio=False, keyframe_interval=24, chunk_max=16384, chunk_align="keyframe", palette="auto",
             no_fill=False, max_frames=0, no_preview=True, out=str(out))
    d.update(kw)
    return argparse.Namespace(**d)


def run_convert(src: Path, out: Path, **kw):
    convert.run(convert_args(src, out, **kw))
    return convert.decode_dir(out)


class ConvertTest(unittest.TestCase):

    def check_dir(self, out: Path, chunk_max: int, frames: int, samples: int | None, align="keyframe"):
        idx = container.parse_index((out / "index.bin").read_bytes())
        self.assertEqual(idx["frames"], frames)
        self.assertIn("全コマ一致", (out / "report.txt").read_text(encoding="utf-8"))
        total_samples = 0
        for i, c in enumerate(idx["chunks"]):
            data = (out / f"chunk_{i:03d}.bin").read_bytes()
            self.assertLessEqual(len(data), chunk_max)
            self.assertEqual(data[-1], container.CHUNK_END)
            recs = list(container.iter_records(data))
            first = recs[0][0]
            if align == "keyframe" and not (first & container.F_CONT):
                self.assertTrue(first & container.F_KEY, f"chunk {i} の頭がキーフレームでない")
            total_samples += sum(r[2] for r in recs)
            self.assertEqual(c["frame_count"], sum(1 for r in recs if not (r[0] & container.F_CONT)))
        if samples is not None:
            self.assertEqual(total_samples, samples)
        return idx

    def test_modes(self):
        src = make_video("v320", 320, 240, 30, 2, True)
        for mode in ("sc3", "sc3s", "sc4", "sc5", "sc12"):
            with self.subTest(mode=mode):
                out = TMP / f"out_{mode}"
                run_convert(src, out, mode=mode)
                self.check_dir(out, 16384, 12, 2 * round(12 * convert.pcm_timing(11025)[1] / 6 / 2))

    def test_sizes_fps_durations(self):
        cases = [(1920, 1080, 60, 1.5, 12), (100, 80, 7, 3, 5), (333, 777, 25, 2.2, 10), (64, 48, 15, 1, 15)]
        for w, h, fin, dur, fps in cases:
            with self.subTest(w=w, h=h, fps=fin, dur=dur):
                src = make_video(f"v{w}x{h}_{fin}", w, h, fin, dur, False)
                out = TMP / f"out_{w}x{h}"
                dec = run_convert(src, out, fps=fps)
                n = len(dec["frames"])
                self.assertAlmostEqual(n, dur * fps, delta=1)
                self.check_dir(out, 16384, n, None)

    def test_small_chunks_and_split(self):
        # チャンクを小さくして、分割と「1 チャンクに入らないコマ」の分け方を通す
        src = make_video("v320", 320, 240, 30, 2, True)
        for mode, cmax in (("sc5", 4096), ("sc12", 8192), ("sc3", 1024)):
            with self.subTest(mode=mode, chunk_max=cmax):
                out = TMP / f"out_small_{mode}"
                run_convert(src, out, mode=mode, chunk_max=cmax)
                self.check_dir(out, cmax, 12, None)

    def test_options(self):
        src = make_video("v320", 320, 240, 30, 2, True)
        out = TMP / "out_opts"
        run_convert(src, out, size="128x96", fit="stretch", palette="msx", no_fill=True,
                    keyframe_interval=3, audio_rate=15000, chunk_align="frame")
        self.check_dir(out, 16384, 12, None, align="frame")
        rep = (out / "report.txt").read_text(encoding="utf-8")
        self.assertIn("画像 128x96", rep)

    def test_pack(self):
        src = make_video("v320", 320, 240, 30, 2, True)
        out = TMP / "out_pack"
        run_convert(src, out)
        player = ROOT / "player" / "build" / "player.bin"
        if not player.exists():
            self.skipTest("再生ツールがビルドされていない(make player)")
        rom = TMP / "x.rom"
        pack.run(argparse.Namespace(video=str(out), player=str(player), mapper=None, on_end="loop",
                                    config=None, out=str(rom)))
        data = rom.read_bytes()
        idx = container.parse_index((out / "index.bin").read_bytes())
        banks = 2 + len(idx["chunks"])
        self.assertEqual(len(data), banks * 16384)
        self.assertEqual(data[:2], b"AB")
        self.assertEqual(data[16384:16388], b"MSXV")
        rom_idx = container.parse_index(data[16384:32768])
        self.assertTrue(rom_idx["ext"]["loop"])
        for i in range(len(idx["chunks"])):
            c = (out / f"chunk_{i:03d}.bin").read_bytes()
            self.assertEqual(data[(2 + i) * 16384:(2 + i) * 16384 + len(c)], c)


def tearDownModule():
    shutil.rmtree(TMP, ignore_errors=True)


class AdpcmTest(unittest.TestCase):
    def test_roundtrip(self):
        """静かな音は 8 ビットと同じ細かさで、振り切れる音でもはみ出さずに戻る"""
        from msxvideo import adpcm
        t = np.arange(6000)
        quiet = 128 + 6 * np.sin(t / 9)
        self.assertLessEqual(np.abs(np.frombuffer(adpcm.decode(adpcm.pack(adpcm.encode(quiet))), np.uint8) - quiet).max(), 1.0)
        loud = 127.5 + 127.5 * np.sign(np.sin(t / 40))
        out = np.frombuffer(adpcm.decode(adpcm.pack(adpcm.encode(loud))), np.uint8).astype(int)
        self.assertLess(np.abs(np.diff(out)).max(), 128)            # 一周していない
        hold = np.abs(np.diff(loud, prepend=loud[0])) == 0
        for k in range(1, 12):                                      # 反転の直後の 12 音は追いつく途中
            hold[k:] &= np.diff(loud, prepend=loud[0])[:-k] == 0
        self.assertLess(np.abs(out - loud)[hold][12:].max(), 20)

    def test_player_table(self):
        """再生ツールの表が adpcm.py と同じ"""
        from msxvideo import adpcm
        self.assertEqual((adpcm.ASM / "adpcm_table.asm").read_text(encoding="utf-8"), adpcm.asm_table())


class PaletteTest(unittest.TestCase):
    def test_few_colors(self):
        """灰色 8 段と紺だけの絵でも、16 色が重ならずに決まる"""
        from msxvideo import palette
        cols = [(v * 255 // 7,) * 3 for v in range(8)] + [(36, 36, 109)]
        f = np.array(cols, dtype=np.uint8).repeat(64, 0).reshape(24, 24, 3)
        pal = palette.choose_palette([f])
        self.assertEqual(len({tuple(c) for c in pal.tolist()}), 16)


    def test_keep(self):
        """必ず残す色は、面積が小さくても残り、矢印の色を入れても捨てられない"""
        from msxvideo import palette
        f = np.random.default_rng(0).integers(0, 256, (96, 128, 3), dtype=np.uint8)
        keep = [(5, 1, 1), (5, 1, 2), (2, 2, 2)]
        pal = palette.reserve_last(palette.choose_palette([f], keep=keep), (7, 7, 1), len(keep))
        self.assertEqual([tuple(c) for c in pal[1:4].tolist()], keep)
        self.assertEqual(tuple(pal[15]), (7, 7, 1))
        self.assertEqual(len({tuple(c) for c in pal.tolist()}), 16)


class Sc3sReservedTest(unittest.TestCase):
    def test_reserved_color_is_not_used(self):
        """黄色い絵でも、矢印の色(15 番)は 2 枚のどちらにも使わない"""
        from msxvideo import modes, palette
        pal = modes.palette_to_rgb(palette.reserve_last(palette.msx_default_palette(), (7, 7, 1)))
        img = np.full((96, 128, 3), (255, 255, 36), dtype=np.uint8)
        self.assertIn(15, modes.solve_sc3s(img, pal)[0])
        for phase in modes.solve_sc3s(img, pal, reserved=15):
            self.assertNotIn(15, phase)


if __name__ == "__main__":
    unittest.main()
