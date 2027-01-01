"""msxvideo のコマンドライン。"""
from __future__ import annotations

import argparse
import sys


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="msxvideo", description="MP4 を MSX turbo R で再生できる MegaROM にする")
    sub = p.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("convert", help="MP4 を MSX 用のデータにする")
    c.add_argument("input")
    c.add_argument("--mode", choices=["sc3", "sc3s", "sc4", "sc5", "sc12"], default="sc5",
                   help="sc3s = SC3 を 2 枚、半ブロックずらして毎秒 60 回交互に出す(画面がちらつく)")
    c.add_argument("--size", default=None, help="出力の縦横(例 256x212)。省略時はモードの画面の大きさ")
    c.add_argument("--fit", choices=["keep", "stretch"], default="keep",
                   help="--size の枠への合わせ方(keep=縦横比を保つ、stretch=引き伸ばす)")
    c.add_argument("--fps", type=int, default=6)
    c.add_argument("--audio-rate", type=int, default=11025)
    c.add_argument("--audio-bits", type=int, default=4, choices=[2, 4], help="音声の圧縮(2 = 大きさが半分。雑音が増える)")
    c.add_argument("--pack", choices=["none", "lz", "lzh"], default="none",
                   help="映像の高圧縮(画質は同じ。lz=軽い、lzh=いちばん縮む)。展開の時間が要るので、動きの多い動画ではコマが遅れることがある")
    c.add_argument("--no-audio", action="store_true", help="音声を入れない(無音として扱う)")
    c.add_argument("--keyframe-interval", type=int, default=24, help="コマ数(0 = 最初だけ。--pack では 0 がいちばん縮むが、遅れたときに飛ばして追いつけない)")
    c.add_argument("--chunk-max", type=int, default=16384)
    c.add_argument("--chunk-align", choices=["keyframe", "frame"], default="keyframe",
                   help="チャンクの境界(keyframe=必ずキーフレームから始める〔指示書どおり〕、"
                        "frame=差分のコマからも始めてよい〔容量が減る。頭出しはキーフレームまで戻れない〕)")
    c.add_argument("--palette", choices=["auto", "msx"], default="auto",
                   help="SC3/SC4/SC5 のパレット(auto=動画から選ぶ、msx=MSX2 の既定)")
    c.add_argument("--no-fill", action="store_true", help="VDP の塗りつぶし(FILL)を使わない(SC5・SC12)")
    c.add_argument("--max-frames", type=int, default=0, help="先頭からこのコマ数だけ(試験用)")
    c.add_argument("--no-preview", action="store_true")
    c.add_argument("--out", required=True)

    k = sub.add_parser("pack", help="再生ツールと変換したデータを MegaROM にする")
    k.add_argument("--video", required=True)
    k.add_argument("--player", required=True)
    k.add_argument("--mapper", choices=["ascii8", "ascii16", "ascii16x"], default=None)
    k.add_argument("--on-end", choices=["stop", "loop"], default=None)
    k.add_argument("--config", default=None, help="設定ファイル(TOML)。mapper / on_end を書ける")
    k.add_argument("--out", required=True)

    g = sub.add_parser("game", help="台本(TOML)と動画から、インタラクティブムービーの MegaROM を作る")
    g.add_argument("script", help="game.toml")
    g.add_argument("--player", default="player/build/player.bin")
    g.add_argument("--build", required=True, help="仮の動画と変換したデータを置く場所(変わっていない動画は使い回す)")
    g.add_argument("--out", required=True)
    g.add_argument("--difficulty", choices=["easy", "normal", "hard"], default=None, help="台本の difficulty を上書き")

    a = p.parse_args(argv)
    if a.cmd == "convert":
        from . import convert
        return convert.run(a)
    if a.cmd == "game":
        from . import game
        return game.run(a)
    from . import pack
    return pack.run(a)


if __name__ == "__main__":
    sys.exit(main())
