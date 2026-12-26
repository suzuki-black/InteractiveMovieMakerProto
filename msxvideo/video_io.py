"""ffmpeg を使った読み書き。"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import numpy as np


def need(tool: str):
    if shutil.which(tool) is None:
        raise SystemExit(f"{tool} が見つかりません。docs/README の「依存関係のインストール」を見てください。")


def probe(path: Path) -> dict:
    need("ffprobe")
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries",
         "stream=index,codec_type,width,height,r_frame_rate,sample_rate,channels:format=duration",
         "-of", "json", str(path)],
        check=True, capture_output=True, text=True).stdout
    j = json.loads(out)
    info = {"video": None, "audio": None, "duration": float(j.get("format", {}).get("duration", 0) or 0)}
    for s in j.get("streams", []):
        if s["codec_type"] == "video" and info["video"] is None:
            num, den = s.get("r_frame_rate", "0/1").split("/")
            info["video"] = dict(width=int(s["width"]), height=int(s["height"]),
                                 fps=float(num) / float(den or 1))
        elif s["codec_type"] == "audio" and info["audio"] is None:
            info["audio"] = dict(rate=int(s.get("sample_rate", 0)), channels=int(s.get("channels", 0)))
    if info["video"] is None:
        raise SystemExit(f"{path}: 映像が入っていません")
    return info


def fit_size(src_w: int, src_h: int, box_w: int, box_h: int, keep_aspect: bool):
    """box に収まる大きさ(縦横比を保つときは小さい方に合わせる)。"""
    if not keep_aspect:
        return box_w, box_h
    s = min(box_w / src_w, box_h / src_h)
    return max(1, round(src_w * s)), max(1, round(src_h * s))


def read_frames(path: Path, fps: int, w: int, h: int):
    """fps に間引いて w×h に縮めた RGB のコマを順に返す。"""
    need("ffmpeg")
    cmd = ["ffmpeg", "-v", "error", "-nostdin", "-i", str(path),
           "-vf", f"fps={fps},scale={w}:{h}:flags=area",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    size = w * h * 3
    try:
        while True:
            buf = p.stdout.read(size)
            if len(buf) < size:
                break
            yield np.frombuffer(buf, dtype=np.uint8).reshape(h, w, 3)
    finally:
        p.stdout.close()
        p.wait()


def read_audio(path: Path, rate: int) -> np.ndarray:
    """モノラルの音。0〜255 の小数(中心 128)。"""
    need("ffmpeg")
    r = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-i", str(path), "-vn",
                        "-ac", "1", "-ar", str(rate), "-f", "s16le", "-"],
                       check=True, capture_output=True)
    return np.frombuffer(r.stdout, "<i2") / 256 + 128


def write_video(path: Path, frames, fps: int, w: int, h: int, scale: int,
                audio_u8: bytes | None = None, audio_rate: int = 0):
    """RGB のコマを mp4 に書く(scale 倍に、ぼかさずに拡大する)。"""
    need("ffmpeg")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_wav = None
    cmd = ["ffmpeg", "-v", "error", "-nostdin", "-y",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(fps), "-i", "-"]
    if audio_u8:
        tmp_wav = path.with_suffix(".tmp.wav")
        write_wav_u8(tmp_wav, audio_u8, audio_rate)
        cmd += ["-i", str(tmp_wav)]
    cmd += ["-vf", f"scale={w * scale}:{h * scale}:flags=neighbor",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18"]
    if audio_u8:
        cmd += ["-c:a", "aac", "-b:a", "96k", "-shortest"]
    cmd += [str(path)]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    try:
        for f in frames:
            p.stdin.write(np.ascontiguousarray(f, dtype=np.uint8).tobytes())
    finally:
        p.stdin.close()
        p.wait()
        if tmp_wav is not None:
            tmp_wav.unlink(missing_ok=True)
    if p.returncode != 0:
        raise SystemExit(f"ffmpeg が {path} の書き出しに失敗しました")


def write_wav_u8(path: Path, data: bytes, rate: int):
    import wave
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(1)
        w.setframerate(rate)
        w.writeframes(data)
