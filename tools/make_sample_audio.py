#!/usr/bin/env python3
"""音声の無い動画に、試験用の短い曲(その場で合成)を付ける。

  .venv/bin/python tools/make_sample_audio.py samples/original_v2.mp4 samples/original_v2_audio.mp4

曲はこのスクリプトで作るオリジナル(C-Am-F-G を 2 回くり返す 4 拍子、BPM 120)。
ベース(三角波)・和音のアルペジオ(矩形波)・メロディ(正弦波+倍音)・拍ごとのハイハット(ノイズ)。
音の確認に使いやすいように、低い音・高い音・はっきりした立ち上がりを混ぜてある。
映像はそのまま写し、音声だけを AAC 44.1kHz ステレオで足す。
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np

SR = 44100
BPM = 120
BEAT = 60 / BPM

CHORDS = [  # 根音の MIDI 番号と和音
    (48, [60, 64, 67]),  # C
    (45, [57, 60, 64]),  # Am
    (41, [53, 57, 60]),  # F
    (43, [55, 59, 62]),  # G
]
# メロディ(1 小節 = 8 個の 8 分音符。0 は休み)
MELODY = [
    [72, 0, 76, 79, 76, 74, 72, 0],
    [72, 0, 69, 72, 76, 0, 74, 72],
    [69, 0, 72, 77, 76, 74, 72, 69],
    [71, 74, 79, 0, 77, 76, 74, 71],
]


def hz(n):
    return 440.0 * 2 ** ((n - 69) / 12)


def env(n, attack=0.005, release=0.05):
    e = np.ones(n)
    a = min(n, int(attack * SR))
    r = min(n - a, int(release * SR))
    if a:
        e[:a] = np.linspace(0, 1, a)
    if r:
        e[-r:] = np.linspace(1, 0, r)
    return e


def tone(freq, dur, kind):
    t = np.arange(int(dur * SR)) / SR
    ph = (freq * t) % 1.0
    if kind == "tri":
        w = 4 * np.abs(ph - 0.5) - 1
    elif kind == "sq":
        w = np.where(ph < 0.5, 1.0, -1.0)
    else:
        w = np.sin(2 * np.pi * ph) + 0.3 * np.sin(4 * np.pi * ph)
    return w * env(len(t))


def synth(seconds: float) -> np.ndarray:
    out = np.zeros(int(seconds * SR) + SR)
    bar = 4 * BEAT
    nbars = int(np.ceil(seconds / bar))
    rng = np.random.default_rng(1)
    for b in range(nbars):
        root, chord = CHORDS[b % 4]
        t0 = b * bar
        for k in range(4):  # ベース(4 分音符)
            s = int((t0 + k * BEAT) * SR)
            w = tone(hz(root), BEAT * 0.9, "tri") * 0.35
            out[s:s + len(w)] += w
        for k in range(16):  # アルペジオ(16 分音符)
            s = int((t0 + k * BEAT / 4) * SR)
            w = tone(hz(chord[k % 3] + 12), BEAT / 4 * 0.8, "sq") * 0.07
            out[s:s + len(w)] += w
        for k, n in enumerate(MELODY[b % 4]):  # メロディ(8 分音符)
            if n:
                s = int((t0 + k * BEAT / 2) * SR)
                w = tone(hz(n), BEAT / 2 * 0.95, "sin") * 0.25
                out[s:s + len(w)] += w
        for k in range(8):  # ハイハット(8 分音符、表拍を強く)
            s = int((t0 + k * BEAT / 2) * SR)
            n = int(0.03 * SR)
            w = rng.uniform(-1, 1, n) * np.linspace(1, 0, n) ** 3 * (0.25 if k % 2 == 0 else 0.12)
            out[s:s + n] += w
    out = out[:int(seconds * SR)]
    # 終わりを 0.5 秒で消す
    f = int(0.5 * SR)
    out[-f:] *= np.linspace(1, 0, f)
    return out / max(1e-9, np.abs(out).max()) * 0.8


def main():
    src, dst = Path(sys.argv[1]), Path(sys.argv[2])
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of",
                                "default=nw=1:nk=1", str(src)], capture_output=True, text=True, check=True).stdout)
    pcm = (synth(dur) * 32767).astype("<i2")
    with tempfile.TemporaryDirectory() as td:
        wav = Path(td) / "a.wav"
        with wave.open(str(wav), "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes(np.repeat(pcm, 2).tobytes())
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-i", str(wav), "-map", "0:v", "-map", "1:a",
                        "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-shortest", str(dst)], check=True)
    print(dst)


if __name__ == "__main__":
    main()
