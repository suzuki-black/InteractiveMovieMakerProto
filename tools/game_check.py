#!/usr/bin/env python3
"""openMSX(ヘッドレス)でゲームの ROM にキーを送り込み、決めたとおりの場面へ進むかを確かめる。

  .venv/bin/python tools/game_check.py games/demo/game.toml dist/game_demo.rom --work <作業フォルダ>

キーは「n 回目に入った場面の、t 刻み目(1/59.92 秒)」に押す。RAM 256KB の機械で走らせる。
場合ごとに別の名前の機械を作るので、並行して走らせられる。後始末は openmsx_check.py と同じ。
"""
from __future__ import annotations

import argparse
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
from msxvideo import game  # noqa: E402
from openmsx_check import OMSX_HOME, make_env  # noqa: E402

KEY = {"right": (8, 0x80), "down": (8, 0x40), "up": (8, 0x20), "left": (8, 0x10), "button": (8, 0x01)}


def symbol(name: str) -> int:
    for line in (ROOT / "player/build/main.sym").read_text().splitlines():
        m = re.match(rf"{name}\s+EQU\s+0?([0-9A-F]+)H", line)
        if m:
            return int(m.group(1), 16)
    raise SystemExit(f"main.sym に {name} がありません")


def play(rom: Path, out: Path, keys, stop: int, limit: float, ram: int, tag: str, work_root, record=False, romtype="ASCII16-X") -> list[str]:
    out.mkdir(parents=True, exist_ok=True)
    for p in [*out.glob("*.txt"), *out.glob("screen*.avi")]:
        p.unlink()
    work = Path(tempfile.mkdtemp(prefix="msxgame_omsx_", dir=work_root))
    machine, env = make_env(work, ram, tag)
    env.update(MG_OUT=str(out.resolve()), MG_STOP=str(stop), MG_LIMIT=str(limit), MG_RECORD="1" if record else "0",
               MG_SYNC=f"{symbol('fs_body')} {symbol('p_sync')}",
               MG_KEYS=" ".join(f"{v}:{t}:{KEY[k][0]}:{KEY[k][1]}:{n}" for v, t, k, n in keys))
    try:
        with open(out / "stdout.txt", "w") as f:
            subprocess.run(["timeout", str(int(limit * 1.5 + 60)), "openmsx", "-setting", str(work / "s.xml"), "-machine", machine,
                            "-carta", str(rom.resolve()), *(["-romtype", romtype] if romtype else []),
                            "-script", str(ROOT / "tools/game_check.tcl")], env=env, cwd=work, stdout=f, stderr=subprocess.STDOUT)
    finally:
        pers = OMSX_HOME / "persistent" / machine
        if pers.exists() and machine.startswith("MsxVideoTest_"):
            shutil.rmtree(pers)
        shutil.rmtree(work, ignore_errors=True)
    return (out / "log.txt").read_text().splitlines() if (out / "log.txt").exists() else []


def cases(sc: dict, level: int):
    """(名前, 押すキー, 期待する場面の並び, 期待する判定の並び)。試作の台本(games/demo)用の細かい場合。"""
    N = {n["name"]: n for n in sc["nodes"]}
    q1, q2 = N["s01"]["cues"], N["s02"]["cues"]
    start = [(1, 30, "button", 5), (2, 30, "button", 5)]          # タイトル → 導入を飛ばす → s01(3 回目の場面)
    head = ["title", "intro", "s01"]

    def ok(v, cues, d=20):
        return [(v, c["at"] + d, c["name"], 5) for c in cues]
    a, w = q1[0]["at"], q1[0]["wins"][level]
    return [
        ("全部正解", start + ok(3, q1) + ok(4, q2), head + ["s02", "ending", "title"], [1] * 6),
        ("違う入力", start + [(3, a + 20, "left", 5)], head + ["s01_miss", "s01"], [2]),
        ("時間切れ", start, head + ["s01_miss", "s01"], [3]),
        ("早押しは無視し、押し直しで正解", start + [(3, a - 10, "left", 5), (3, a + 20, "right", 5)] + ok(3, q1[1:]),
         head + ["s02"], [1] * 3),
        ("押しっぱなしは数えない", start + [(3, a - 20, "right", w + 40)], head + ["s01_miss", "s01"], [3]),
        ("最初の刻みと最後の刻みで正解", start + [(3, a + 1, "right", 5), (3, q1[1]["at"] + q1[1]["wins"][level], "up", 5)]
         + ok(3, q1[2:]), head + ["s02"], [1] * 3),
        ("1 刻み遅れは失敗", start + [(3, a + w + 1, "right", 5)], head + ["s01_miss", "s01"], [3]),
        ("斜め(正解と違う方向を同時)は失敗", start + [(3, a + 20, "right", 5), (3, a + 20, "up", 5)],
         head + ["s01_miss", "s01"], [2]),
        ("別の正解(also)と、指示ごとの失敗", start + ok(3, q1) + ok(4, q2[:1]) + [(4, q2[1]["at"] + 20, "button", 5)],
         head + ["s02", "s02_missb", "s02"], [1] * 5 + [3]),
        ("残機が尽きてゲームオーバー", start + [(9, 30, "button", 5)],
         head + ["s01_miss", "s01", "s01_miss", "s01", "s01_miss", "gameover", "title"], [3, 3, 3]),
    ]


def simulate(sc: dict, level: int, plan: dict, end: str, visits_of_end: int = 1, watch: bool = False):
    """台本どおりに進めたときの、押すキー・場面の並び・判定の並び・残機の並びを計算する。

    plan: {(場面の名前, その場面に入った何回目か): (何番目の指示で, "wrong" / "late")}。書いていない所は全部正解。
    end の場面に visits_of_end 回目に入ったところで終わる。watch = 飛ばせる場面を飛ばさずに最後まで見る。"""
    nodes = sc["nodes"]
    keys, names, results, lives_log = [], [], [], []
    lives, retry, count, sec = sc["game"]["lives"], None, {}, 0.0
    n = sc["first"]
    while True:
        d = nodes[n]
        name = d["name"]
        count[name] = count.get(name, 0) + 1
        names.append(name)
        lives_log.append(lives)
        v = len(names)
        if name == end and count[name] == visits_of_end:
            return keys, names, results, lives_log, sec
        if d["flags"] & 4:
            retry = n
        if d["flags"] & 8:
            lives = sc["game"]["lives"]
        go = None
        if d["start"] != game.DEST_NONE or (d["flags"] & 2 and not watch):
            keys.append((v, 30, "button", 5))
            go = d["start"] if d["start"] != game.DEST_NONE else d["end"]
            sec += 1
        else:
            fail = plan.get((name, count[name]))
            for i, c in enumerate(d["cues"]):
                if fail and fail[0] == i:
                    if fail[1] == "wrong":
                        bad = next(k for k in KEY if not game.INPUTS[k] & c["mask"])
                        keys.append((v, c["at"] + 10, bad, 5))
                    results.append(2 if fail[1] == "wrong" else 3)
                    go = c["miss"] if c["miss"] != game.DEST_NONE else d["miss"]
                    break
                keys.append((v, c["at"] + c["wins"][level] // 2, c["name"], 5))
                results.append(1)
                if c["ok"] != game.DEST_NONE:
                    go = c["ok"]
                    break
            if go is None:
                go = d["end"]
            sec += d["seconds"]
        if go == game.DEST_RETRY:
            lives -= 1
            go = retry if lives else sc["gameover"]
        n = go


def route_cases(sc: dict, level: int):
    """どの台本でも使える場合: 全部正解で最後まで / 全部のシーンで最初の指示を時間切れ、最後の指示を間違い / 残機切れ。
    前提: 最後の場面の名前が ending で、残機が 3 以上。"""
    scenes = [n["name"] for n in sc["nodes"] if n["cues"]]
    cnt = {n["name"]: len(n["cues"]) for n in sc["nodes"]}
    out = [("飛ばさずに見て、全部正解でエンディング → タイトルへ戻る", *simulate(sc, level, {}, "title", 2, True))]
    order = [("late", 0), ("wrong", -1)]
    for r in range(2):                       # 2 シーンずつ失敗(残機 3 で 2 回まで)。r で失敗の仕方を入れ替える
        for i in range(0, len(scenes), 2):
            pair = scenes[i:i + 2]
            plan = {(s, 1): (order[(j + r) % 2][1] % cnt[s], order[(j + r) % 2][0]) for j, s in enumerate(pair)}
            nodes = [n["name"] for n in sc["nodes"]]
            last = sc["nodes"][nodes.index(pair[-1])]
            after = nodes[last["end"]]
            how = "・".join(f"{s} の {plan[(s, 1)][0] + 1} 番目を{'時間切れ' if plan[(s, 1)][1] == 'late' else '間違い'}" for s in pair)
            out.append((how, *simulate(sc, level, plan, after)))
    s = scenes[0]
    out.append((f"{s} で 3 回失敗 → ゲームオーバー → 始め直すと残機が戻る",
                *simulate(sc, level, {(s, k): (0, "late") for k in range(1, sc["game"]["lives"] + 1)}, scenes[1])))
    return out


def judge(sc, log, nodes, results):
    names = [n["name"] for n in sc["nodes"]]
    got_n = [names[int(m.group(1))] for l in log if (m := re.search(r" node \d+ (\d+)", l))]
    got_r = [int(m.group(1)) for l in log if (m := re.search(r" result (\d)", l))]
    return got_n == nodes and got_r == results, got_n, got_r


def timing(log):
    """場面が決まってから(ev)次の絵が出るまで。返り値は ms の並び。"""
    ev, out = None, []
    for l in log:
        t, what = l.split(" ", 1)
        if what.startswith("ev"):
            ev = float(t)
        elif what.startswith("shown") and ev is not None:
            out.append((float(t) - ev) * 1000)
            ev = None
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("script")
    ap.add_argument("rom")
    ap.add_argument("--ram", type=int, default=256, choices=[256, 512])
    ap.add_argument("--out", default=str(ROOT / "build/check/game"))
    ap.add_argument("--work", default=None)
    ap.add_argument("--only", type=int, default=None)
    ap.add_argument("--routes", action="store_true", help="台本から作る場合(全シーンの成功と失敗)。どの台本でも使える")
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--auto-romtype", action="store_true", help="-romtype を付けず、openMSX に ROM の形式を見分けさせる")
    a = ap.parse_args()
    sc = game.load(Path(a.script))
    level = game.LEVELS.index(sc["game"]["difficulty"])
    if a.routes:
        cs = route_cases(sc, level)
    else:
        cs = [(*c, None, 60) for c in cases(sc, level)]
    idx = range(len(cs)) if a.only is None else [a.only]

    def one(i):
        name, keys, nodes, results, lives, sec = cs[i]
        log = play(Path(a.rom), Path(a.out) / f"{a.ram}K_{i:02d}", keys, len(nodes), sec + 15 + len(nodes), a.ram,
                   f"_{Path(a.rom).stem}{i}", a.work,
                   romtype=None if a.auto_romtype else {"ascii8": "ASCII8", "ascii16": "ASCII16", "ascii16x": "ASCII16-X"}[sc["game"]["mapper"]])
        return i, log
    bad, sw, skips = 0, [], 0
    with ThreadPoolExecutor(a.jobs) as ex:
        for i, log in ex.map(one, idx):
            name, keys, nodes, results, lives, sec = cs[i]
            ok, gn, gr = judge(sc, log, nodes, results)
            gl = [int(x) for l in log for x in re.findall(r"lives=(\d+)", l)]
            sk = [int(x) for l in log for x in re.findall(r"skips=(\d+)", l)]
            skips = max(skips, max(sk, default=0))
            if lives is not None and gl != lives:
                ok = False
                print(f"    残機: {gl} 期待: {lives}")
            sw += timing(log)
            print(f"{'○' if ok else '×'} {i} {name}: {' → '.join(gn)}  判定 {gr}")
            if not ok:
                bad += 1
                print(f"    期待: {' → '.join(nodes)}  {results}\n    最後の記録: {log[-1] if log else '(なし)'}")
    if sw:
        print(f"切り替え(決まってから次の絵が出るまで): 中央 {statistics.median(sw):.0f}ms  最大 {max(sw):.0f}ms  {len(sw)} 回")
    print(f"飛ばしたコマ: 最大 {skips}")
    print(f"{len(idx) - bad}/{len(idx)} 通り(RAM {a.ram}KB)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
