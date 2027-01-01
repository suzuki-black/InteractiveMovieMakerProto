"""msxvideo game: 台本(game.toml)と動画 → インタラクティブムービーの MegaROM

表の形は docs/format.md 6 章、読むのは player/src/game.asm。
動画が無いクリップは、名前と秒数を書いた仮の動画を作って入れる。
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import io
import json
import re
import struct
import tomllib
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from . import adpcm, codec, container, convert, font, lz, modes, pack, palette, placeholder, roll, video_io

TICK_HZ = 3579545 * 6 / 1368 / 262        # 垂直帰線の回数(59.92Hz)
MAGIC = b"MSXG"
VERSION, VERSION_PACKED = 1, 2             # 2 = 高圧縮のクリップがある
HEADER_SIZE = 32
CLIP_SIZE, NODE_SIZE, CUE_SIZE = 48, 16, 12
MAX_CUES = 32                             # 1 つの場面の指示(スプライトの表と RAM の写しの大きさ)
DEST_NONE, DEST_RETRY = 0xFF, 0xFE
LEVELS = ("easy", "normal", "hard")
INPUTS = {"up": 1, "down": 2, "left": 4, "right": 8, "button": 16}
ICONS = {"up": 1, "down": 2, "left": 3, "right": 4, "button": 5}
# 映像 1 秒の見積り(KB、12fps のとき)。sc4: イラストの見本の実測(docs/性能.md 1.2)。sc3s: シーン 1 の樽の 5 秒の実測(20fps で 11.1KB)
VIDEO_KB_S = {"sc4": 13.2, "sc3s": 6.6}
PROMPT_COLOR = (7, 7, 1)                  # 矢印の色(パレット 15 番)
GAME_KEYS = {"mode", "fps", "audio_rate", "lives", "first", "gameover", "difficulty", "mapper", "grace", "pack", "audio_bits"}
NODE_KEYS = {"clip", "placeholder", "next", "start", "miss", "loop", "skip", "checkpoint", "cue", "keep", "roll", "speed", "music", "hold",
             "pack", "audio_bits", "audio_rate"}
PACK_KEYS = ("pack", "audio_bits", "audio_rate")      # [game] が全体の値、[node.…] に書けばその場面だけ
CUE_KEYS = {"at", "window", "press", "also", "pos", "ok", "miss"}


class ScriptError(SystemExit):
    pass


def ticks(sec: float) -> int:
    return round(sec * TICK_HZ)


def load(path: Path) -> dict:
    """台本を読み、形の誤りをまとめて報告する。"""
    try:
        with open(path, "rb") as f:
            doc = tomllib.load(f)
    except tomllib.TOMLDecodeError as e:
        raise ScriptError(f"{path}: 書き方の誤り: {e}")
    err: list[str] = []
    g = {"mode": "sc4", "fps": 12, "audio_rate": 11025, "lives": 3, "gameover": None,
         "difficulty": "normal", "mapper": "ascii16x", "grace": 0.0,
         "pack": "none", "audio_bits": 4}
    g.update(doc.get("game", {}))
    nodes = doc.get("node", {})
    for k in set(g) - GAME_KEYS:
        err.append(f"[game] に知らない項目 {k}")
    if g["mode"] not in VIDEO_KB_S:
        err.append(f"mode = {g['mode']}: ゲームで使えるのは {' / '.join(VIDEO_KB_S)} です")
    elif g["mode"] == "sc3s" and g["lives"] > 4:
        err.append("sc3s の lives は 4 までです(スプライトは横に 4 枚まで)")
    if g["difficulty"] not in LEVELS:
        err.append(f"difficulty は {' / '.join(LEVELS)} です")
    if g["mapper"] not in pack.MAPPERS:
        err.append("mapper は ascii8 / ascii16 / ascii16x です")
    def packing(where, d):
        """圧縮の選び方(書いていなければ全体の値)"""
        p = {k: d.get(k, g[k]) for k in PACK_KEYS}
        if p["pack"] not in lz.KINDS:
            err.append(f"{where}: pack は {' / '.join(lz.KINDS)} です")
        if p["audio_bits"] not in (2, 4):
            err.append(f"{where}: audio_bits は 4 か 2 です")
        if type(p["audio_rate"]) is not int or not 4000 <= p["audio_rate"] <= 15700:
            err.append(f"{where}: audio_rate は 4000〜15700(Hz)です")
        return p
    packing("[game]", {})
    if not 1 <= g["lives"] <= 5:
        err.append("lives は 1〜5 です")
    if not 1 <= len(nodes) <= 250:
        err.append("[node.…] は 1〜250 個です")
    level = {n: {"window": w, "prompt": "show"} for n, w in zip(LEVELS, (1.5, 1.0, 0.6))}
    for n, v in doc.get("difficulty", {}).items():
        if n not in level:
            err.append(f"[difficulty.{n}] は {' / '.join(LEVELS)} のどれかです")
            continue
        level[n].update(v)
        if level[n]["prompt"] not in ("show", "hide"):
            err.append(f"[difficulty.{n}] prompt は show / hide です")

    names = list(nodes)
    refs: dict[str, set] = {n: set() for n in names}

    def dest(where, v, frm=None, retry=True):
        if v is None:
            return DEST_NONE
        if v == "@retry" and retry:
            return DEST_RETRY
        if v not in nodes:
            err.append(f"{where}: 行き先 {v} がありません")
            return DEST_NONE
        if frm:
            refs[frm].add(v)
        return names.index(v)

    first = g.get("first", names[0] if names else None)
    dest("[game] first", first, retry=False)
    out_nodes = []
    clip_pack: dict[str, tuple] = {}
    for n, d in nodes.items():
        w = f"[node.{n}]"
        how = packing(w, d)
        if clip_pack.setdefault(d.get("clip", n), how) != how:
            err.append(f"{w}: 同じ動画を使う場面では、pack・audio_bits・audio_rate をそろえてください")
        for k in set(d) - NODE_KEYS:
            err.append(f"{w} に知らない項目 {k}")
        cues = []
        miss = dest(f"{w} miss", d.get("miss"), n)
        for i, c in enumerate(d.get("cue", [])):
            cw = f"{w} の {i + 1} 番目の指示"
            for k in set(c) - CUE_KEYS:
                err.append(f"{cw} に知らない項目 {k}")
            if "at" not in c or c.get("press") not in INPUTS:
                err.append(f"{cw}: at(秒)と press({' / '.join(INPUTS)})が要ります")
                continue
            also = c.get("also", [])
            for a in also:
                if a not in INPUTS:
                    err.append(f"{cw}: also の {a} は使えません")
            base = c.get("window", 1.0)
            wins = [ticks(base * level[l]["window"] + g["grace"]) for l in LEVELS]
            if min(wins) < 6 or max(wins) > 255:
                err.append(f"{cw}: 受付時間が 0.1〜4.2 秒に収まりません(easy {wins[0] / TICK_HZ:.2f} 秒)")
            x, y = c.get("pos", [128, 96])
            if not (16 <= x <= 240 and 16 <= y <= 176):
                err.append(f"{cw}: pos は矢印の中心で、x 16〜240、y 16〜176 です")
            cmiss = dest(f"{cw} miss", c.get("miss"), n)
            if miss == DEST_NONE and cmiss == DEST_NONE:
                err.append(f"{cw}: 失敗したときの行き先(miss)がありません")
            cues.append(dict(at=ticks(c["at"]), wins=wins, icon=ICONS[c["press"]], name=c["press"],
                             mask=INPUTS[c["press"]] | sum(INPUTS.get(a, 0) for a in set(also) - {c["press"]}),
                             x=x, y=y, ok=dest(f"{cw} ok", c.get("ok"), n), miss=cmiss))
        for a, b in zip(cues, cues[1:]):
            if b["at"] <= a["at"] + max(a["wins"]):
                err.append(f"{w}: {a['at'] / TICK_HZ:.2f} 秒と {b['at'] / TICK_HZ:.2f} 秒の指示の受付時間が重なります")
        if len(cues) > MAX_CUES:
            err.append(f"{w}: 指示は {MAX_CUES} 個までです")
        flags = ((1 if d.get("loop") else 0) | (2 if d.get("skip") else 0)
                 | (4 if d.get("checkpoint", bool(cues)) else 0) | (8 if "start" in d else 0))
        if d.get("loop") and cues:
            err.append(f"{w}: loop の場面に指示は置けません")
        if d.get("loop") and "start" not in d:
            err.append(f"{w}: loop の場面には start(スペースの行き先)が要ります")
        credit = None
        if "roll" in d:
            if g["mode"] != "sc3s":
                err.append(f"{w}: roll(エンドロール)は mode = \"sc3s\" のときだけ使えます")
            if cues or d.get("loop") or {"clip", "placeholder"} & set(d):
                err.append(f"{w}: roll の場面に cue・loop・clip・placeholder は書けません")
            try:
                credit = roll.load(path.parent / "roll", d["roll"], d.get("speed", 30), d.get("music"), d.get("hold", 4.0))
            except roll.RollError as e:
                err.append(f"{w}: {e}")
        elif {"speed", "music", "hold"} & set(d):
            err.append(f"{w}: speed・music・hold は roll と一緒に書きます")
        keep = d.get("keep", [])
        if not (isinstance(keep, list) and len(keep) <= 10 and len(set(map(str, keep))) == len(keep)
                and all(isinstance(c, str) and re.fullmatch("[0-7]{3}", c) and c not in ("000", "%d%d%d" % PROMPT_COLOR) for c in keep)):
            err.append(f"{w}: keep は、必ず残す色を \"511\" のように R・G・B(0〜7)で書いた並びです(10 色まで、重なりなし。黒と矢印の色は書けません)")
        out_nodes.append(dict(name=n, keep=keep, packing=how, clip=d.get("clip", n), roll=credit,
                              seconds=credit.seconds if credit else float(d.get("placeholder", 5.0)), flags=flags,
                              cues=cues, end=dest(f"{w} next", d.get("next"), n),
                              start=dest(f"{w} start", d.get("start"), n, retry=False), miss=miss))
    uses_retry = any(DEST_RETRY in (n["end"], n["miss"]) for n in out_nodes)
    over = dest("[game] gameover", g["gameover"], retry=False)
    if uses_retry and over == DEST_NONE:
        err.append("@retry を使うときは [game] gameover が要ります")
    if not err:
        seen, todo = set(), [first] + ([g["gameover"]] if g["gameover"] else [])
        while todo:
            n = todo.pop()
            if n not in seen:
                seen.add(n)
                todo += refs[n]
        for n in names:
            if n not in seen:
                err.append(f"[node.{n}] へはどこからも行けません")
    if err:
        raise ScriptError(f"{path} に誤りがあります:\n" + "\n".join("  - " + e for e in err))
    return dict(game=g, levels=level, nodes=out_nodes, first=names.index(first), gameover=over)


def _how(c) -> str:
    """報告に出す圧縮の種類"""
    names = {v: k for k, v in lz.KINDS.items()}
    return f"  圧縮 {names[c['kind'] & 3]}・音 {2 if c['kind'] & 4 else 4} ビット {c['how']['audio_rate']}Hz" if c["kind"] else ""


def _convert_roll(name, credit, out: Path, g, keep):
    """エンドロールを作る。材料が前と同じなら何もしない。"""
    out.mkdir(parents=True, exist_ok=True)
    key = json.dumps([g["fps"], g["audio_rate"], credit.digest(), keep,
                      {k: g[k] for k in PACK_KEYS},
                      [hashlib.sha256(Path(m.__file__).read_bytes()).hexdigest() for m in (roll, codec, lz, font, modes, palette, container, adpcm, convert)]])
    stamp = out / "source.json"
    if stamp.exists() and stamp.read_text() == key:
        return name, False
    stamp.unlink(missing_ok=True)
    roll.build(credit, out, g["fps"], g["audio_rate"], [tuple(map(int, c)) for c in keep], g["pack"], g["audio_bits"])
    stamp.write_text(key)
    return name, True


def _convert_one(job):
    """1 本を変換する(別プロセスで動く)。材料が前と同じなら何もしない。"""
    src, out, seconds, name, g, keep = job
    out = Path(out)
    if isinstance(src, roll.Roll):
        return _convert_roll(name, src, out, g, keep)
    fake = src is None
    out.mkdir(parents=True, exist_ok=True)
    params = dict(mode=g["mode"], align="frame", fps=g["fps"], rate=g["audio_rate"], color=PROMPT_COLOR,
                  code=[hashlib.sha256(Path(m.__file__).read_bytes()).hexdigest()
                        for m in (convert, container, modes, placeholder, adpcm, video_io, codec, palette, lz)],
                  pack=g["pack"], bits=g["audio_bits"])
    params["src"] = f"placeholder {name} {seconds}" if fake else hashlib.sha256(Path(src).read_bytes()).hexdigest()
    if keep:
        params["keep"] = keep
    key = json.dumps(params, sort_keys=True)
    stamp = out / "source.json"
    if stamp.exists() and stamp.read_text() == key:
        return name, False
    stamp.unlink(missing_ok=True)
    if fake:
        src = out / "placeholder.mp4"
        placeholder.make(src, name, seconds, g["fps"])
    args = argparse.Namespace(
        input=str(src), mode=g["mode"], size=None, fit="keep", fps=g["fps"], audio_rate=g["audio_rate"], audio_bits=g["audio_bits"],
        no_audio=False, pack=g["pack"], keyframe_interval=0 if g["pack"] != "none" else min(255, round(2 * g["fps"])), chunk_max=16384, chunk_align="frame", palette="auto",
        no_fill=False, max_frames=0, no_preview=True, out=str(out), reserve_color=PROMPT_COLOR,
        keep_colors=[tuple(map(int, c)) for c in keep])
    with contextlib.redirect_stdout(io.StringIO()):
        convert.run(args)
    stamp.write_text(key)
    return name, True


def build_table(sc: dict, clips: list[dict]) -> bytes:
    cid = {c["name"]: i for i, c in enumerate(clips)}
    ct, nt, qt = bytearray(), bytearray(), bytearray()
    for c in clips:
        ct += struct.pack("<HHHHHBB4x", c["bank"], c["chunks"], c["frames"], min(c["ticks"], 0xFFFF),
                          c["period"], sc["game"]["fps"], c["kind"]) + c["palette"]
    for n in sc["nodes"]:
        credit = n["roll"]
        nt += struct.pack("<BBHBBBBBH5x", cid[n["clip"]], n["flags"], len(qt) // CUE_SIZE, len(n["cues"]),
                          n["end"], n["start"], n["miss"], credit.step if credit else 0, credit.travel if credit else 0)
        for q in n["cues"]:
            qt += struct.pack("<H3BBBBBBBB", q["at"], *q["wins"], q["mask"], q["icon"],
                              q["x"] - 16, q["y"] - 17, q["ok"], q["miss"], 0)
    pats = placeholder.sprite_patterns()
    o1 = HEADER_SIZE
    o2 = o1 + len(ct)
    o3 = o2 + len(nt)
    o4 = o3 + len(qt)
    g = sc["game"]
    head = MAGIC + struct.pack("<BBBBBBBBHHHHBB3B", VERSION_PACKED if any(c["kind"] for c in clips) else VERSION, modes.MODE_IDS[g["mode"]], sc["first"], len(sc["nodes"]),
                               len(clips), g["lives"], sc["gameover"], LEVELS.index(g["difficulty"]),
                               o1, o2, o3, o4, len(pats) // 32, 0,
                               *[1 if sc["levels"][l]["prompt"] == "show" else 0 for l in LEVELS])
    head = head.ljust(HEADER_SIZE, b"\0")
    assert (len(ct), len(nt)) == (len(clips) * CLIP_SIZE, len(sc["nodes"]) * NODE_SIZE)
    table = head + ct + nt + qt + pats
    if len(table) > pack.BANK:
        raise ScriptError(f"ゲームの表が 16KB を超えます({len(table)} バイト)")
    return bytes(table)


def run(args) -> int:
    path = Path(args.script)
    sc = load(path)
    g = sc["game"]
    if args.difficulty:
        g["difficulty"] = args.difficulty
    build = Path(args.build)
    secs: dict[str, float] = {}
    for n in sc["nodes"]:
        secs[n["clip"]] = max(secs.get(n["clip"], 0), n["seconds"])
    keep = {}
    for n in sc["nodes"]:
        if n["keep"]:
            keep.setdefault(n["clip"], n["keep"])
    packing = {n["clip"]: n["packing"] for n in sc["nodes"]}
    rolls = {n["clip"]: n["roll"] for n in sc["nodes"] if n["roll"]}
    if len(secs) < len({(n["clip"], bool(n["roll"])) for n in sc["nodes"]}):
        raise ScriptError("roll の場面の名前を、ほかの場面の clip に使えません")
    jobs = []
    for c, s in secs.items():
        if Path(c).name != c:
            raise ScriptError(f"clip = {c}: フォルダの区切りは使えません")
        src = rolls.get(c, path.parent / "clips" / f"{c}.mp4")
        jobs.append((src if c in rolls else str(src) if src.exists() else None, str(build / c), s, c, {**g, **packing[c]}, keep.get(c, [])))
    with ProcessPoolExecutor(max_workers=4) as ex:
        done = dict(ex.map(_convert_one, jobs))

    player = Path(args.player).read_bytes()
    if player[:2] != b"AB" or len(player) > pack.BANK:
        raise ScriptError("再生ツールがおかしい(make player でビルドしてください)")
    clips, body = [], []
    for src, out, s, c, *_ in jobs:
        idx = container.parse_index((Path(out) / "index.bin").read_bytes())
        n = len(idx["chunks"])
        clips.append(dict(name=c, roll=c in rolls, bank=2 + len(body), chunks=n, frames=idx["frames"], fake=src is None,
                          seconds=idx["frames"] / idx["fps"], ticks=ticks(idx["frames"] / idx["fps"]),
                          period=idx["ext"]["period256"], palette=idx["ext"]["palette"], new=done[c],
                          kind=idx["ext"]["kind"], how=packing[c], bytes=sum((Path(out) / f"chunk_{i:03d}.bin").stat().st_size for i in range(n))))
        body += [(Path(out) / f"chunk_{i:03d}.bin").read_bytes() for i in range(n)]
    byname = {c["name"]: c for c in clips}
    err = []
    for n in sc["nodes"]:
        for q in n["cues"]:
            if q["at"] + max(q["wins"]) > byname[n["clip"]]["ticks"]:
                err.append(f"[node.{n['name']}] の {q['at'] / TICK_HZ:.2f} 秒の指示({q['name']})の受付が、"
                           f"動画の長さ {byname[n['clip']]['seconds']:.2f} 秒を超えます")
    mapper_id, max_banks = pack.MAPPERS[g["mapper"]]
    banks = 2 + len(body)
    if banks > max_banks:
        err.append(f"ROM が {banks * 16}KB で、{g['mapper']} の上限 {max_banks * 16}KB を超えます")
    if err:
        raise ScriptError(f"{path} に誤りがあります:\n" + "\n".join("  - " + e for e in err))

    table = build_table(sc, clips)
    rom = bytearray(b"\xFF" * (banks * pack.BANK))
    pack.put_player(rom, player, g["mapper"])
    rom[pack.BANK:pack.BANK + len(table)] = table
    for i, d in enumerate(body):
        rom[(2 + i) * pack.BANK:(2 + i) * pack.BANK + len(d)] = d
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(rom)
    lines = ["msxvideo game report", "====================",
             f"ROM        : {out}  {len(rom) // 1024}KB / 上限 {max_banks * 16}KB({g['mapper']})",
             f"画面       : {g['mode']} {g['fps']}fps  音 {g['audio_rate']}Hz  難易度 {g['difficulty']}  残機 {g['lives']}",
             f"場面       : {len(sc['nodes'])}  指示 {sum(len(n['cues']) for n in sc['nodes'])}  表 {len(table)} バイト",
             f"動画       : {len(clips)} 本、合計 {sum(c['seconds'] for c in clips):.1f} 秒", "",
             "クリップ:"]
    fake = [c for c in clips if c["fake"]]
    if fake:
        real_kb = 32 + sum(c["chunks"] * 16 for c in clips if not c["fake"])
        est = real_kb + sum(c["seconds"] * (VIDEO_KB_S[g["mode"]] * g["fps"] / 12 + g["audio_rate"] / 2048) + 8 for c in fake)
        lines.insert(-2, f"見積り     : 仮の動画 {len(fake)} 本を同じ長さのイラストの動画に替えると約 {est / 1024:.1f}MB"
                         f"{'(上限を超える)' if est > max_banks * 16 else ''}。動きの激しい動画ではもっと増える")
    for c in clips:
        lines.append(f"  {c['name']:12} {c['seconds']:6.2f} 秒  バンク {c['bank']:3d}〜 {c['chunks']:3d} 個"
                     f"  {'エンドロール' if c['roll'] else '仮の動画' if c['fake'] else '本物'}{_how(c)}  {c['bytes'] // 1024}KB{'' if c['new'] else '(前の変換を使い回し)'}")
    for (_, d, *_), c in zip(jobs, clips):
        rep = Path(d) / "report.txt"
        if c["kind"] & 3 and rep.exists():
            slow = [l.strip()[2:] for l in rep.read_text(encoding="utf-8").splitlines() if "圧縮を戻すのが間に合わず" in l]
            lines += [f"  警告 {c['name']}: {l.replace('--pack ', 'pack = ').replace('--fps', 'fps')}" for l in slow]
    text = "\n".join(lines) + "\n"
    out.with_suffix(".report.txt").write_text(text, encoding="utf-8")
    print(text)
    return 0
