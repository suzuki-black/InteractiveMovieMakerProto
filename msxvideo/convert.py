"""msxvideo convert: MP4 → index.bin + chunk_NNN.bin + preview.mp4 + report.txt"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np

from . import adpcm, codec, container, lz, modes, palette, video_io

TIMER_HZ = 3579545 / 14          # システムタイマ(E6h/E7h)の 1 秒あたりのカウント
PCM_TICK_HZ = 3579545 / 227.5    # PCM の D/A が値を出す刻み(15.7kHz)
ASCII16_MAX_BANKS = 256
COST_SAMPLE_US = 0.0             # 1 サンプルを出す手間(codec の値に含めて合わせたので 0。docs/性能.md)


def parse_size(s: str | None, mode: modes.ModeInfo):
    if not s:
        return mode.width, mode.height
    try:
        w, h = (int(v) for v in s.lower().split("x"))
    except ValueError:
        raise SystemExit(f"--size は 256x212 の形で書いてください: {s}")
    if w <= 0 or h <= 0:
        raise SystemExit("--size は正の数で書いてください")
    return w, h


def pcm_timing(rate_req: int):
    """要求のサンプルレートを、タイマの刻みで出せる値にする。返り値: (period256, 実際のレート)"""
    rate = min(max(rate_req, 1000), int(PCM_TICK_HZ))
    period256 = round(TIMER_HZ * 256 / rate)
    period256 = min(period256, 0xFFFF)
    return period256, TIMER_HZ * 256 / period256


def run(args) -> int:
    src = Path(args.input)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("chunk_*.bin"):
        old.unlink()
    warnings: list[str] = []

    mode = modes.MODES[args.mode]
    mode_id = modes.MODE_IDS[args.mode]
    info = video_io.probe(src)
    sw, sh = info["video"]["width"], info["video"]["height"]

    # 出力の大きさ: 画面より大きければ縮め、小さければ中央に置く(余白は黒)
    w, h = parse_size(args.size, mode)
    if w > mode.width or h > mode.height:
        s = min(mode.width / w, mode.height / h)
        nw, nh = max(1, int(w * s)), max(1, int(h * s))
        warnings.append(f"--size {w}x{h} は {args.mode} の画面({mode.width}x{mode.height})より大きいので "
                        f"{nw}x{nh} に縮めました")
        w, h = nw, nh
    pw, ph = video_io.fit_size(sw, sh, w, h, keep_aspect=(args.fit == "keep"))
    ox = (mode.width - pw) // 2
    oy = (mode.height - ph) // 2

    fps = int(args.fps)
    if fps < 1 or fps > 60:
        raise SystemExit("--fps は 1〜60 にしてください")
    if info["video"]["fps"] and fps > info["video"]["fps"] + 0.01:
        warnings.append(f"--fps {fps} は入力({info['video']['fps']:.3f}fps)より高いので、同じコマが続きます")
    keyint = int(args.keyframe_interval)
    if not 0 <= keyint <= 255:
        raise SystemExit("--keyframe-interval は 0〜255 にしてください(0 = 最初のコマだけ)")
    bits = args.audio_bits
    if bits not in (2, 4):
        raise SystemExit("--audio-bits は 4 か 2 です(圧縮で入れて、8 ビットに戻して鳴らす。docs/format.md)")
    kind = lz.KINDS[getattr(args, "pack", "none")]
    chunk_max = int(args.chunk_max)
    if chunk_max > 16384:
        raise SystemExit("--chunk-max は 16384(1 バンク)以下にしてください")

    # ---- 映像を読む ----
    print(f"読み込み: {src} ({sw}x{sh}, {info['video']['fps']:.3f}fps, {info['duration']:.2f}s)")
    canvases = []
    for f in video_io.read_frames(src, fps, pw, ph):
        c = np.zeros((mode.height, mode.width, 3), dtype=np.uint8)
        c[oy:oy + ph, ox:ox + pw] = f
        canvases.append(c)
        if args.max_frames and len(canvases) >= args.max_frames:
            break
    n = len(canvases)
    if n == 0:
        raise SystemExit("コマが 1 つも読めませんでした")
    print(f"  {n} コマ({fps}fps)、画像 {pw}x{ph} を画面 {mode.width}x{mode.height} の ({ox},{oy}) に置く")

    # ---- パレット ----
    keep = getattr(args, "keep_colors", None) or ()
    if args.mode == "sc12":
        pal9 = np.zeros((16, 3), dtype=np.int64)
    elif args.palette == "msx":
        pal9 = palette.msx_default_palette()
    else:
        step = max(1, n // 48)
        pal9 = palette.choose_palette(canvases[::step], keep=keep)
    if getattr(args, "reserve_color", None):
        pal9 = palette.reserve_last(pal9, args.reserve_color, len(keep))
    pal_rgb = modes.palette_to_rgb(pal9)

    # ---- 1 コマずつ VRAM の形にする ----
    enc = modes.ENCODERS[args.mode]
    if args.mode == "sc3s" and getattr(args, "reserve_color", None):
        # 2 色を混ぜるモードでは、矢印の色が絵の中でちらつかないよう、絵には使わない
        segs = [enc(c, pal_rgb, reserved=15) for c in canvases]
    else:
        segs = [enc(c, pal_rgb) for c in canvases]

    # ---- 音声 ----
    period256, rate = pcm_timing(int(args.audio_rate))
    if abs(rate - args.audio_rate) > 0.5:
        warnings.append(f"--audio-rate {args.audio_rate} を {rate:.1f}Hz にしました"
                        f"(システムタイマの刻み {period256 / 256:.3f} カウントごと)")
    has_audio = info["audio"] is not None and not args.no_audio
    bits = bits if has_audio else 4                                     # 無音のときは数えるだけ
    unit = 8 // bits                                                    # 1 バイトのサンプル数にそろえる
    bounds = [unit * round(i * rate / fps / unit) for i in range(n + 1)]
    if has_audio:
        wav = video_io.read_audio(src, round(rate))[:bounds[-1]]
        wav = np.concatenate([wav, np.full(bounds[-1] - len(wav), 128.0)])
        pcm = adpcm.pack(adpcm.encode(wav, bits), bits)
    else:
        pcm = None
        if info["audio"] is None:
            warnings.append("入力に音声がありません。無音として扱います(音声のデータは入れず、サンプル数だけ記録)")

    # ---- チャンクに詰める ----
    rep4 = args.mode == "sc12"
    fill_bpl = mode.bitmap_bytes_per_line if not args.no_fill else 0
    align_key = args.chunk_align == "keyframe"
    cw = container.ChunkWriter(chunk_max)
    prev = None
    last_key = -10 ** 9
    est = []
    kinds = []
    vsizes = []
    raw, sounds = [], []
    for i in range(n):
        a = pcm[bounds[i] // unit:bounds[i + 1] // unit] if pcm is not None else None
        ns = bounds[i + 1] - bounds[i] if a is None else 2 * len(a)     # 記録の「音声の長さ」
        alen = len(a) if a is not None else 0
        if kind:                       # 高圧縮: 全部のコマを並べてから、まとめて縮める
            key = i == 0 or (keyint > 0 and i % keyint == 0)
            stream = codec.encode_frame(None if key else prev, segs[i], key, rep4, fill_bpl, near=True)
            raw.append((key, stream))
            sounds.append((ns, a))
            prev = segs[i]
            est.append(codec.estimate_us(stream))
            kinds.append(key)
            vsizes.append(len(stream))
            continue
        # チャンクの頭は必ずキーフレーム(大きすぎて分けたコマの続きで始まるチャンクを除く)
        key = (cw.cur is None) or (len(cw.cur.data) == 0 and align_key) or (keyint > 0 and i - last_key >= keyint)
        stream = codec.encode_frame(None if key else prev, segs[i], key, rep4, fill_bpl)
        if not cw.fits(stream, alen):
            if cw.cur is None or len(cw.cur.data) > 0:
                cw.new_chunk()
            if not key and align_key:
                key = True
                stream = codec.encode_frame(None, segs[i], True, rep4, fill_bpl)
        cw.put_frame(i, key, stream, ns, a)
        if key:
            last_key = i
        prev = segs[i]
        est.append(codec.estimate_us(stream) + ns * COST_SAMPLE_US)
        kinds.append(key)
        vsizes.append(len(stream))
    late, late_draw = [], []
    if kind:
        late = lz.lateness(lz.write_chunks(cw, raw, sounds, kind), est, fps)
        late_draw = lz.lateness([0.0] * len(est), est, fps)
    cw.finish()
    chunks = cw.chunks
    for fno in cw.split_frames:
        warnings.append(f"コマ {fno} が 1 チャンクに入らないので、命令の切れ目で次のチャンクへ分けました")

    # ---- 書き出し ----
    for i, c in enumerate(chunks):
        assert len(c.data) <= chunk_max, (i, len(c.data))
        (out / f"chunk_{i:03d}.bin").write_bytes(bytes(c.data))
    index = container.build_index(
        mode_id=mode_id, width=pw, height=ph, fps=fps, frames=n, rate=round(rate), bits=bits,
        keyint=keyint, chunks=chunks, first_bank=2, palette_vdp=modes.palette_to_vdp(pal9),
        period256=period256, pack=kind)
    if len(index) > 16384:
        raise SystemExit(f"目次が 16KB を超えます(チャンク {len(chunks)} 個)。--chunk-max か --fps を見直してください")
    (out / "index.bin").write_bytes(index)

    # ---- 逆変換(チャンクのファイルだけから戻す)----
    dec = decode_dir(out)
    if len(dec["frames"]) != n:
        raise SystemExit(f"逆変換のコマ数が合いません: {len(dec['frames'])} != {n}")
    mismatch = [i for i in range(n) if dec["segs"][i] != [s[1] for s in segs[i]]]
    psnr = []
    for i in range(n):
        d = dec["frames"][i].astype(np.float64) - canvases[i].astype(np.float64)
        mse = float((d * d).mean())
        psnr.append(99.0 if mse == 0 else 10 * math.log10(255 * 255 / mse))
    if mismatch:
        warnings.append(f"逆変換が VRAM の形と食い違うコマがあります: {mismatch[:10]}")

    snr = ""
    if pcm is not None:
        if dec["audio"] != adpcm.decode(pcm, bits):
            warnings.append("逆変換の音声が、変換した音声と食い違います")
        err = float(((np.frombuffer(dec["audio"], np.uint8) - wav) ** 2).mean())
        power = float(((wav - 128) ** 2).mean())
        if power and err:
            snr = f"  元の音との差 SNR {10 * math.log10(power / err):.1f}dB"

    scale = {"sc3": 8, "sc3s": 4}.get(args.mode, 2)
    if not args.no_preview:
        video_io.write_video(out / "preview.mp4", dec["frames"], fps, mode.width, mode.height, scale,
                             dec["audio"], round(rate))

    # ---- 報告 ----
    total = sum(len(c.data) for c in chunks) + len(index)
    banks = 2 + len(chunks)
    frame_us = 1e6 / fps
    key_sizes = [s for s, k in zip(vsizes, kinds) if k]
    diff_sizes = [s for s, k in zip(vsizes, kinds) if not k]
    over_half = [i for i, t in enumerate(est) if t > frame_us / 2]
    over_full = [i for i, t in enumerate(est) if t > frame_us]
    if banks > ASCII16_MAX_BANKS:
        warnings.append(f"バンク数 {banks} が ASCII16 の上限 {ASCII16_MAX_BANKS}(4MB)を超えます。"
                        f"--mapper ascii16x を使うか、--mode を軽く(sc3/sc4)するか、--fps を下げてください")
    # 圧縮を戻さなくても遅れるコマ(最初の全面の描き直しなど)は、圧縮のせいではないので数えない
    too_late = [i for i, (t, u) in enumerate(zip(late, late_draw)) if t > frame_us * 1.5 and t - u > frame_us / 2]
    if too_late:
        worst = max(too_late, key=late.__getitem__)
        warnings.append(f"圧縮を戻すのが間に合わず、絵が音から遅れる見積りのコマが {len(too_late)} 個あります(最大 {late[worst] / 1000:.0f}ms、"
                        f"コマ {worst})。" + ("--pack lz にするか、" if kind == 2 else "") + "--fps を下げるか、--pack none にしてください")
    if over_full:
        warnings.append(f"再生の見積りが 1 コマの時間({frame_us / 1000:.0f}ms)を超えるコマが {len(over_full)} 個あります"
                        f"(コマ落ちします)。--fps を下げると減ります")
    lines = [
        "msxvideo convert report",
        "=======================",
        f"入力            : {src.name}  {sw}x{sh}  {info['video']['fps']:.3f}fps  {info['duration']:.2f}s"
        f"  音声: {'あり' if info['audio'] else 'なし'}",
        f"モード          : {args.mode}  画面 {mode.width}x{mode.height}  画像 {pw}x{ph}  位置 ({ox},{oy})",
        f"フレームレート  : {fps}fps",
        f"総フレーム数    : {n}(キーフレーム {len(key_sizes)}、差分 {len(diff_sizes)})",
        f"キーフレーム間隔: {keyint}",
        f"PCM             : {rate:.1f}Hz {bits}bit 圧縮 モノラル{'(無音)' if pcm is None else ''}"
        f"  総サンプル {bounds[-1]}{snr}",
        *([f"映像の高圧縮    : {args.pack}  命令列 {sum(vsizes)} → {sum(c.video_bytes for c in chunks)} バイト"
           f"({sum(c.video_bytes for c in chunks) / sum(vsizes):.2f} 倍)",
           f"描き終わりの遅れ: 見積りの最大 {max(late) / 1000:.0f}ms(圧縮を戻す時間を含む。1 コマ半 {frame_us / 667:.0f}ms を超えるコマ {len(too_late)})"] if kind else []),
        f"総サイズ        : {total} バイト(目次 {len(index)} + チャンク {total - len(index)})",
        f"分割数          : {len(chunks)} チャンク(1 チャンク最大 {chunk_max} バイト、"
        f"最大 {max(len(c.data) for c in chunks)})",
        f"必要なバンク数  : {banks}(再生ツール 1 + 目次 1 + チャンク {len(chunks)})"
        f" = {banks * 16}KB / ASCII16 の上限 {ASCII16_MAX_BANKS * 16}KB",
        f"1コマの非圧縮   : {mode.frame_bytes} バイト",
        f"1コマの平均     : 全体 {np.mean(vsizes):.0f} / キー {np.mean(key_sizes):.0f}"
        + (f" / 差分 {np.mean(diff_sizes):.0f}" if diff_sizes else "") + " バイト(映像の命令列)",
        f"逆変換の差 PSNR : 平均 {np.mean(psnr):.2f}dB  最小 {np.min(psnr):.2f}dB(コマ {int(np.argmin(psnr))})"
        "  ※減色前の画像との比較",
        f"逆変換の一致    : {'全コマ一致' if not mismatch else f'{len(mismatch)} コマ不一致'}"
        "(チャンクのファイルから戻した VRAM が、変換した VRAM の形と同じか)",
        f"再生の見積り    : 平均 {np.mean(est) / 1000:.1f}ms  最大 {max(est) / 1000:.1f}ms"
        f"(1 コマ {frame_us / 1000:.1f}ms。半分を超えるコマ {len(over_half)}、全部を超えるコマ {len(over_full)})",
        "",
        "パレット(R,G,B 各 0〜7):" if args.mode != "sc12" else "パレット: 使わない(YJK)",
    ]
    if args.mode != "sc12":
        lines.append("  " + " ".join(f"{i}:{r}{g}{b}" for i, (r, g, b) in enumerate(pal9.tolist())))
    lines += ["", "チャンク:"]
    for i, c in enumerate(chunks):
        lines.append(f"  chunk_{i:03d}.bin  バンク {2 + i:3d}  {len(c.data):5d} バイト  開始コマ {c.start_frame:5d}"
                     f"  コマ数 {c.frame_count:3d}  映像 {c.video_bytes:5d}  音声 {c.audio_bytes:5d}")
    lines += ["", "警告:"] + ([f"  - {w_}" for w_ in warnings] or ["  なし"])
    if banks > ASCII16_MAX_BANKS or over_full:
        lines += ["", "提案: --mode を sc3 / sc4 にする、--fps を下げる、--size を小さくする、--audio-rate を下げる"]
    (out / "report.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0


def decode_dir(d: Path) -> dict:
    """index.bin とチャンクのファイルだけから、全部のコマと音声を戻す(再生ツールと同じ手順)。"""
    idx = container.parse_index((d / "index.bin").read_bytes())
    mode_name = modes.MODE_NAMES[idx["mode"]]
    mode = modes.MODES[mode_name]
    pal_vdp = idx["ext"]["palette"]
    pal9 = np.array([((pal_vdp[2 * i] >> 4) & 7, pal_vdp[2 * i + 1] & 7, pal_vdp[2 * i] & 7)
                     for i in range(16)], dtype=np.int64)
    pal_rgb = modes.palette_to_rgb(pal9)
    seg_layout = [(a, len(b)) for a, b in modes.ENCODERS[mode_name](
        np.zeros((mode.height, mode.width, 3), dtype=np.uint8), pal_rgb)]
    vram = bytearray(0x20000)
    vaddr, near = 0, [0]
    kind, bits = idx["ext"]["kind"] & 3, idx["bits"]
    unpacker = lz.Unpacker(kind) if kind else None
    frames, segs_out = [], []
    audio = bytearray()
    silent = 0
    pending = None
    for ci in range(len(idx["chunks"])):
        data = (d / f"chunk_{ci:03d}.bin").read_bytes()
        for flags, video, ns, a in container.iter_records(data):
            if not (flags & container.F_CONT) and pending is not None:
                raise ValueError("続きの記録が来ていない")
            if unpacker:
                video = unpacker.record(flags, video)
            vaddr = codec.apply_frame(vram, video, vaddr, mode.bitmap_bytes_per_line, near)
            if a is not None:
                audio += a
            else:
                silent += ns
            if flags & container.F_MORE:
                pending = True
                continue
            pending = None
            s = [bytes(vram[addr:addr + ln]) for addr, ln in seg_layout]
            segs_out.append(s)
            frames.append(modes.DECODERS[mode_name](list(zip([x[0] for x in seg_layout], s)), pal_rgb))
    if audio and silent:
        raise ValueError("音声のデータと無音の記録が混ざっている")
    return dict(index=idx, frames=frames, segs=segs_out, audio=adpcm.decode(audio, bits) if audio else None)
