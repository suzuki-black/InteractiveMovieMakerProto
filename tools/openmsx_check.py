#!/usr/bin/env python3
"""openMSX(ヘッドレス)で ROM を再生させて確かめる。

  .venv/bin/python tools/openmsx_check.py dist/x.rom build/x/ [--ram 256] [--audio] [--throttle on]

確かめること
  1. 最後のコマまで再生して止まるか(かかった時間 = コマ数 / fps になっているか)
  2. 指定したコマを描き終えたときの VRAM が、変換ツールの逆変換(期待値)とバイト単位で一致するか
  3. 各コマを描き終えた時刻と、そのコマの本来の時刻(番号 / fps)の差(映像と音声のずれ)
  4. (--audio)録った音と、変換した PCM の相関と遅れ

openMSX の扱い(~/.claude/CLAUDE.md の約束)
  - 設定は ~/.openMSX/share/settings.xml の写しで起動する(本体の設定を書き換えない)
  - 機械は My_FS-A1ST_512K の定義を写し、RAM の大きさだけ替えた別名の機械にする(作者の機械の
    フォルダには足さない)。終わったら、その機械の ~/.openMSX/persistent/<名前>/ だけを消す
  - timeout を付けて起動する
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from msxvideo import convert, modes  # noqa: E402

OMSX_HOME = Path.home() / ".openMSX"
BASE_MACHINE = "My_FS-A1ST_512K"


def make_env(work: Path, ram: int, tag: str = "") -> tuple[str, dict]:
    ud = work / "ud"
    (ud / "machines").mkdir(parents=True, exist_ok=True)
    src = OMSX_HOME / "share" / "machines" / f"{BASE_MACHINE}.xml"
    if not src.exists():
        raise SystemExit(f"{src} がありません(turbo R の機械の定義。ROM はリポジトリに入れない)")
    name = f"MsxVideoTest_{ram}K{tag}"
    xml = src.read_text(encoding="utf-8")
    if "<size>512</size>" not in xml:
        raise SystemExit("機械の定義に <size>512</size> がありません")
    (ud / "machines" / f"{name}.xml").write_text(xml.replace("<size>512</size>", f"<size>{ram}</size>"),
                                                encoding="utf-8")
    link = ud / "systemroms"
    if not link.exists():
        link.symlink_to(OMSX_HOME / "share" / "systemroms")
    shutil.copy(OMSX_HOME / "share" / "settings.xml", work / "s.xml")
    env = dict(os.environ, OPENMSX_USER_DATA=str(ud))
    return name, env


def run_openmsx(rom: Path, out: Path, *, ram: int, dumps, shots, limit: float, audio: bool,
                throttle: str, romtype: str, work: Path, record: bool = False) -> list[str]:
    out.mkdir(parents=True, exist_ok=True)
    for p in list(out.glob("vram_*.bin")) + list(out.glob("shot_*.png")) + list(out.glob("audio*.wav")) + list(out.glob("screen*.avi")):
        p.unlink()
    machine, env = make_env(work, ram, "_" + re.sub(r"\W", "", rom.stem))   # 並行して走らせても混ざらない名前
    sym = ROOT / "player" / "build" / "main.sym"
    bp = []                       # fs_body: ふつうの再生、p_sync: 高圧縮の再生
    for line in sym.read_text().splitlines():
        m = re.match(r"(?:fs_body|p_sync)\s+EQU\s+0?([0-9A-F]+)H", line)
        if m:
            bp.append(f"0x{int(m.group(1), 16):04x}")
    if len(bp) != 2:
        raise SystemExit(f"{sym} に fs_body がありません(再生ツールをビルドしてください)")
    env["MV_SYNC_BP"] = " ".join(bp)
    env.update(MV_OUT=str(out), MV_DUMPS=" ".join(map(str, sorted(dumps))),
               MV_SHOTS=" ".join(map(str, sorted(shots))), MV_LIMIT=str(limit),
               MV_AUDIO="1" if audio else "0", MV_THROTTLE=throttle, MV_RECORD="1" if record else "0")
    cmd = ["openmsx", "-setting", str(work / "s.xml"), "-machine", machine,
           "-carta", str(rom.resolve()), "-romtype", romtype,
           "-script", str(ROOT / "tools" / "openmsx_check.tcl")]
    wall = limit * (1.2 if throttle == "on" else 0.5) + 60
    try:
        subprocess.run(["timeout", str(int(wall)), *cmd], env=env, cwd=work,
                       stdout=open(out / "stdout.txt", "w"), stderr=subprocess.STDOUT)
    finally:
        pers = OMSX_HOME / "persistent" / machine
        if pers.exists() and machine.startswith("MsxVideoTest_"):
            shutil.rmtree(pers)
    log = (out / "log.txt").read_text().splitlines() if (out / "log.txt").exists() else []
    return log


def check(args) -> int:
    rom = Path(args.rom)
    vdir = Path(args.video)
    out = Path(args.out or (ROOT / "build" / "check" / f"{rom.stem}_{args.ram}K"))
    dec = convert.decode_dir(vdir)
    idx = dec["index"]
    n = idx["frames"]
    fps = idx["fps"]
    mode_name = modes.MODE_NAMES[idx["mode"]]
    if args.dumps:
        dumps = [int(x) for x in args.dumps.split(",")]
    else:
        # 各チャンクの最初のコマと最後のコマ、全体の最後のコマ
        dumps = set()
        for c in idx["chunks"]:
            if c["frame_count"]:
                dumps.add(c["start_frame"])
                dumps.add(c["start_frame"] + c["frame_count"] - 1)
        dumps.add(n - 1)
        dumps = sorted(dumps)
    shots = [int(x) for x in args.shots.split(",")] if args.shots else []
    limit = args.limit or (n / fps + 15)
    work = Path(tempfile.mkdtemp(prefix="msxvideo_omsx_", dir=args.work))
    try:
        log = run_openmsx(rom, out, ram=args.ram, dumps=dumps, shots=shots, limit=limit,
                          audio=args.audio, throttle=args.throttle, romtype=args.romtype, work=work,
                          record=args.record)
    finally:
        shutil.rmtree(work, ignore_errors=True)

    ok = True
    lines = [f"openMSX での確認: {rom.name}  RAM {args.ram}KB  モード {mode_name}  {n} コマ {fps}fps"]
    end = [l for l in log if l.startswith("end ")]
    if not end:
        lines.append("× 最後まで再生されなかった: " + (log[-1] if log else "(記録なし)"))
        ok = False
    else:
        t_end = float(end[0].split()[1])
        lines.append(f"○ 最後まで再生して止まった: {t_end:.3f} 秒(本来 {n / fps:.3f} 秒)  {end[0]}")
        if abs(t_end - n / fps) > 1.0 / fps + 0.2:
            lines.append("  × 再生にかかった時間が本来の時間とずれている")
            ok = False

    # VRAM の一致
    seg_layout = [(a, len(b)) for a, b in modes.ENCODERS[mode_name](
        np.zeros((modes.MODES[mode_name].height, modes.MODES[mode_name].width, 3), dtype=np.uint8),
        modes.palette_to_rgb(np.zeros((16, 3), dtype=np.int64)))]
    got = sorted(out.glob("vram_*.bin"))
    good = 0
    for p in got:
        f = int(p.stem.split("_")[1])
        v = p.read_bytes()
        exp = dec["segs"][f]
        same = all(v[a:a + ln] == exp[i] for i, (a, ln) in enumerate(seg_layout))
        if same:
            good += 1
        else:
            diff = sum(int(np.count_nonzero(np.frombuffer(v[a:a + ln], np.uint8) != np.frombuffer(exp[i], np.uint8)))
                       for i, (a, ln) in enumerate(seg_layout))
            lines.append(f"  × コマ {f} の VRAM が {diff} バイト違う")
            ok = False
    lines.append(f"{'○' if got and good == len(got) else '×'} VRAM の一致: {good}/{len(got)} コマ"
                 f"(写せなかったコマ {len(dumps) - len(got)}: 飛ばしたコマなど)")
    if not got:
        ok = False

    # 時刻
    drawn = []
    for l in log:
        m = re.match(r"D (-?\d+) ([\d.]+) (-?\d+)", l)
        if m and int(m.group(1)) >= 0:
            drawn.append((int(m.group(1)), float(m.group(2)), int(m.group(3))))
    if drawn:
        lag = [t - f / fps for f, t, _ in drawn]
        frame_t = 1.0 / fps
        # 開始の時刻は 2ms ごとの見回りで取るので、2ms ほど早く見えることがある
        within = sum(1 for x in lag if -0.003 <= x <= frame_t)
        skips = re.search(r"skips=(\d+)", end[0]).group(1) if end else "?"
        lines.append(f"  時刻を記録したコマ {len(drawn)}/{n}(最後のコマは止まる前に待たないので記録されない)"
                     f"  再生ツールが飛ばしたコマ {skips}")
        lines.append(f"  描き終えた時刻 - 本来の時刻: 中央 {statistics.median(lag) * 1000:.1f}ms  "
                     f"最大 {max(lag) * 1000:.1f}ms  最小 {min(lag) * 1000:.1f}ms  "
                     f"(1 コマの時間 {frame_t * 1000:.0f}ms 以内のコマ {within}/{len(drawn)})")
        (out / "timing.csv").write_text("frame,done_s,nominal_s,lag_ms,audio_frame\n" + "".join(
            f"{f},{t:.6f},{f / fps:.6f},{(t - f / fps) * 1000:.2f},{a}\n" for f, t, a in drawn))

    # 音
    if args.audio:
        wavs = sorted(out.glob("audio*.wav"))
        if not wavs:
            lines.append("× 音が録れていない")
            ok = False
        elif dec["audio"] is None:
            with wave.open(str(wavs[0])) as w:
                data = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float64)
            lines.append(f"  音: 入力が無音(録った音の最大振幅 {np.abs(data).max():.0f})")
        else:
            lines.append(audio_report(wavs[0], dec["audio"], idx["rate"]))
    for s in sorted(out.glob("screen*.avi")):
        lines.append(f"  録画: {s}")
    for s in sorted(out.glob("shot_*.png")):
        lines.append(f"  画面: {s}")
    text = "\n".join(lines) + "\n"
    (out / "result.txt").write_text(text, encoding="utf-8")
    print(text)
    return 0 if ok else 1


def audio_report(wav_path: Path, pcm_u8: bytes, rate: int) -> str:
    with wave.open(str(wav_path)) as w:
        sr = w.getframerate()
        ch = w.getnchannels()
        data = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float64)
    if ch > 1:
        data = data.reshape(-1, ch).mean(axis=1)
    ref = (np.frombuffer(pcm_u8, dtype=np.uint8).astype(np.float64) - 128.0)
    # 期待値を録音のサンプルレートへ(サンプルを保つ。D/A と同じ)
    t = np.arange(int(len(ref) * sr / rate)) * rate / sr
    ref_r = ref[np.minimum(t.astype(np.int64), len(ref) - 1)]
    n = min(len(data), len(ref_r))
    a = data[:n] - data[:n].mean()
    b = ref_r[:n] - ref_r[:n].mean()
    if not a.any() or not b.any():
        return "× 音: 録った音が無音"
    size = 1 << int(np.ceil(np.log2(2 * n)))
    xc = np.fft.irfft(np.fft.rfft(a, size) * np.conj(np.fft.rfft(b, size)), size)
    max_lag = int(0.5 * sr)
    cand = np.concatenate([xc[:max_lag], xc[-max_lag:]])
    k = int(np.argmax(cand))
    lag = k if k < max_lag else k - 2 * max_lag
    corr = cand[k] / np.sqrt((a * a).sum() * (b * b).sum())
    mark = "○" if corr > 0.8 else "×"
    return (f"{mark} 音: 録った音と変換した PCM の相関 {corr:.3f}、録った音の遅れ {lag / sr * 1000:.1f}ms"
            f"(録音 {sr}Hz、{len(data) / sr:.2f} 秒)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("rom")
    ap.add_argument("video", help="convert の出力先(期待値を作る)")
    ap.add_argument("--out")
    ap.add_argument("--ram", type=int, default=256, choices=[256, 512])
    ap.add_argument("--dumps", help="VRAM を写すコマ(カンマ区切り)。省略時はチャンクの境目")
    ap.add_argument("--shots", help="画面を撮るコマ(カンマ区切り)。--throttle on のときに使う")
    ap.add_argument("--audio", action="store_true")
    ap.add_argument("--record", action="store_true", help="openMSX の画面と音を screen.avi に録る(比較動画用)")
    ap.add_argument("--throttle", choices=["on", "off"], default="off")
    ap.add_argument("--romtype", default="ASCII16")
    ap.add_argument("--limit", type=float, default=0)
    ap.add_argument("--work", default=None, help="openMSX の作業フォルダを作る場所")
    sys.exit(check(ap.parse_args()))


if __name__ == "__main__":
    main()
