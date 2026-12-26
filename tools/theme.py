"""『岬の灯』の曲(このゲームのために作ったもの)。3 拍子、1 小節 2 秒。オープニング・タイトル・エンドロールで使う。"""
from __future__ import annotations

BEAT = 2 / 3
_N = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


def hz(n: str) -> float:
    """A4 = 440。G#4 のように書く"""
    return 440 * 2 ** ((_N[n[0]] + ("#" in n) + 12 * (int(n[-1]) - 4) - 9) / 12)


# 1 小節 = (旋律「音:拍」の並び, 伴奏の 3 音)
SEA = [("A4:1 C5:1 E5:1", "A2 E3 C4"), ("D5:2 C5:1", "A2 E3 C4"), ("B4:1 D5:1 G5:1", "G2 D3 B3"), ("E5:3", "C3 G3 E4"),
       ("F5:1 E5:1 C5:1", "F2 C3 A3"), ("D5:2 A4:1", "D3 A3 F4"), ("B4:2 G#4:1", "E2 B2 G#3"), ("A4:3", "A2 E3 C4")]
LIGHT = [("E5:1 G5:1 C6:1", "C3 G3 E4"), ("B5:2 G5:1", "G2 D3 B3"), ("A5:1 E5:1 A5:1", "A2 E3 C4"), ("G5:3", "F2 C3 A3"),
         ("E5:1 F5:1 G5:1", "C3 G3 E4"), ("A5:2 F5:1", "F2 C3 A3"), ("E5:1 D5:1 B4:1", "G2 D3 B3"), ("C5:3", "C3 G3 E4")]
CODA = [("C5:1 E5:1 G5:1", "C3 G3 E4"), ("C6:3", "F2 C3 A3"), ("B5:1 G5:1 D5:1", "G2 D3 B3"), ("C5:3", "C3 G3 C4")]


def play(s, bars, t0=0.0, vol=0.34, tune=True):
    """Sound に書きこむ。tune = False なら伴奏だけ"""
    for i, (tune_, chord) in enumerate(bars):
        t = t0 + i * 3 * BEAT
        for k, n in enumerate(chord.split()):
            s.note(t + k * BEAT, (3 - k) * BEAT, hz(n), vol * (0.75 if k == 0 else 0.45), soft=k == 0)
        if tune:
            for n in tune_.split():
                n, b = n.split(":")
                s.note(t, float(b) * BEAT, hz(n), vol)
                t += float(b) * BEAT
