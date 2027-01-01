"""msxvideo pack: 再生ツール + 目次 + チャンク → MegaROM イメージ

  バンク 0      再生ツール(0x4000〜0x7FFF。先頭に ROM のヘッダ "AB")
  バンク 1      目次(index.bin)
  バンク 2〜    チャンク(chunk_000.bin から順に。1 チャンク = 1 バンク)

マッパーは --mapper か設定ファイル(--config、TOML)の mapper で選ぶ。
"""
from __future__ import annotations

import struct
import tomllib
from pathlib import Path

from . import container

BANK = 16384
# ascii16x の上限は openMSX 22.0 で確かめた値(バンク番号の 8 ビット目が番地の A8。docs/format.md)
MAPPERS = {"ascii16": (0, 256), "ascii16x": (1, 512), "ascii8": (2, 128)}       # (番号, 16KB で数えた上限)
MAP_FLAG = 0x18                    # 再生ツールの中の、ASCII8 かどうかの印(player/src/boot.asm の rom_map)


def put_player(rom: bytearray, player: bytes, mapper: str):
    """バンク 0 に再生ツールを置き、マッパーの印を付ける"""
    if player[0x10:0x18] != b"MSXVPLAY" or player[MAP_FLAG] != 0:
        raise SystemExit("再生ツールが古いか壊れています(make player でビルドしてください)")
    rom[0:len(player)] = player
    if mapper == "ascii8":
        if len(player) > BANK // 2:
            raise SystemExit(f"ASCII8 では再生ツールは 8KB までです({len(player)} バイト)")      # 起動時に見えるのは先頭の 8KB だけ
        rom[MAP_FLAG] = 1
    if mapper == "ascii16x":
        rom[0x10:0x18] = b"ASCII16X"     # 仕様書がすすめる目印。エミュレータが ROM の形式を自分で見分けられる


def load_config(path: str | None) -> dict:
    if not path:
        return {}
    with open(path, "rb") as f:
        cfg = tomllib.load(f)
    return cfg.get("pack", cfg)


def run(args) -> int:
    cfg = load_config(args.config)
    mapper = (args.mapper or cfg.get("mapper") or "ascii16").lower()
    on_end = (args.on_end or cfg.get("on_end") or "stop").lower()
    if mapper not in MAPPERS:
        raise SystemExit(f"--mapper は ascii8 / ascii16 / ascii16x です: {mapper}")
    if on_end not in ("stop", "loop"):
        raise SystemExit(f"--on-end は stop か loop です: {on_end}")
    mapper_id, max_banks = MAPPERS[mapper]

    vdir = Path(args.video)
    player = Path(args.player).read_bytes()
    if len(player) > BANK:
        raise SystemExit(f"再生ツールが 16KB を超えています({len(player)} バイト)")
    if player[:2] != b"AB":
        raise SystemExit("再生ツールの先頭に ROM のヘッダ(AB)がありません")
    index = bytearray((vdir / "index.bin").read_bytes())
    idx = container.parse_index(bytes(index))
    if idx["ext"] is None:
        raise SystemExit("index.bin に再生ツール用の追補(PLY1)がありません。convert をやり直してください")
    nch = len(idx["chunks"])
    chunks = []
    for i in range(nch):
        p = vdir / f"chunk_{i:03d}.bin"
        data = p.read_bytes()
        if len(data) > BANK:
            raise SystemExit(f"{p.name} が 1 バンク(16KB)を超えています")
        chunks.append(data)

    banks = 2 + nch
    if banks > max_banks:
        raise SystemExit(f"バンク数 {banks} が {mapper} の上限 {max_banks} を超えます"
                         + ("(--mapper ascii16x なら 512 バンク = 8MB まで)" if mapper == "ascii16" else ""))

    # 目次の書き換え: バンク番号(下位 8 ビット)、終わったときの動き、マッパー
    for i in range(nch):
        index[container.HEADER_SIZE + i * container.ENTRY_SIZE] = (2 + i) & 0xFF
    e = idx["ext"]["offset"]
    index[e + 38] = index[e + 38] & 0xFE | (1 if on_end == "loop" else 0)
    index[e + 39] = mapper_id
    if len(index) > BANK:
        raise SystemExit("目次が 16KB を超えています")

    rom = bytearray(b"\xFF" * (banks * BANK))
    put_player(rom, player, mapper)
    rom[0:2] = b"AB"                                   # ROM のヘッダ(自動起動)
    init = struct.unpack_from("<H", player, 2)[0]
    if not 0x4010 <= init < 0x8000:
        raise SystemExit(f"再生ツールの開始番地がおかしい: {init:#06x}")
    rom[BANK:BANK + len(index)] = index
    for i, data in enumerate(chunks):
        o = (2 + i) * BANK
        rom[o:o + len(data)] = data

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(rom)
    used = banks
    lines = [
        "",
        "msxvideo pack report",
        "====================",
        f"ROM            : {out}  {len(rom)} バイト({len(rom) // 1024}KB)",
        f"マッパー       : {mapper}(上限 {max_banks} バンク = {max_banks * 16 // 1024}MB)",
        f"終わったとき   : {'先頭からループ' if on_end == 'loop' else '最後のコマで止める'}",
        f"使ったバンク数 : {used}(再生ツール 1 + 目次 1 + チャンク {nch})",
        f"空きバンク数   : {max_banks - used}(このマッパーの上限まで)",
        f"再生ツール     : {len(player)} バイト / 16384",
        f"目次           : {len(index)} バイト / 16384",
    ]
    text = "\n".join(lines) + "\n"
    print(text)
    out.with_suffix(".report.txt").write_text(text.lstrip("\n"), encoding="utf-8")
    rep = vdir / "report.txt"
    if rep.exists():
        old = rep.read_text(encoding="utf-8")
        cut = old.find("\nmsxvideo pack report")
        if cut >= 0:
            old = old[:cut]
        rep.write_text(old.rstrip("\n") + "\n" + text, encoding="utf-8")
    return 0
