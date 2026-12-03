# -*- coding: utf-8 -*-
"""图库视频：ffmpeg 封面、按时间/帧率抽帧预览与导出。"""
import base64
import logging
import os
import re
import shutil
import subprocess
from typing import List, Optional, Tuple

from django.conf import settings

logger = logging.getLogger(__name__)

VIDEO_EXTENSIONS = {".mp4", ".webm", ".mov", ".avi", ".mkv", ".m4v", ".flv", ".wmv"}
VIDEO_MIME_PREFIX = "video/"

# 视频 MIME 类型映射
VIDEO_MIME_TYPES = {
    '.mp4': 'video/mp4',
    '.webm': 'video/webm',
    '.mov': 'video/quicktime',
    '.avi': 'video/x-msvideo',
    '.mkv': 'video/x-matroska',
    '.m4v': 'video/x-m4v',
    '.flv': 'video/x-flv',
    '.wmv': 'video/x-ms-wmv',
}


def normalize_video_title(name: str = "", fallback: str = "未命名视频", max_length: int = 180) -> str:
    """生成不带视频后缀的安全展示名，兼容历史的重复 .mp4 后缀。"""
    value = str(name or "").strip()
    value = re.split(r"[\\/]", value)[-1].strip()
    while os.path.splitext(value)[1].lower() in VIDEO_EXTENSIONS:
        value = os.path.splitext(value)[0].rstrip()
    value = re.sub(r"[\x00-\x1f<>:\"/\\|?*]", "_", value)
    value = re.sub(r"\s+", " ", value).strip(" .")
    return value[:max_length].rstrip(" .") or fallback


def get_video_mime_type(filename: str) -> str:
    """根据文件扩展名获取 MIME 类型"""
    if not filename:
        return 'video/mp4'
    ext = os.path.splitext(filename.lower())[1]
    return VIDEO_MIME_TYPES.get(ext, 'video/mp4')


def resolve_ffmpeg_bin() -> Optional[str]:
    custom = getattr(settings, "GALLERY_FFMPEG_PATH", None) or os.environ.get("FFMPEG_PATH")
    if custom and os.path.isfile(custom):
        return custom
    return shutil.which("ffmpeg")


def resolve_ffprobe_bin() -> Optional[str]:
    custom = getattr(settings, "GALLERY_FFPROBE_PATH", None) or os.environ.get("FFPROBE_PATH")
    if custom and os.path.isfile(custom):
        return custom
    found = shutil.which("ffprobe")
    if found:
        return found
    ffmpeg = resolve_ffmpeg_bin()
    if ffmpeg:
        candidate = os.path.join(os.path.dirname(ffmpeg), "ffprobe.exe" if os.name == "nt" else "ffprobe")
        if os.path.isfile(candidate):
            return candidate
    return None


def ffmpeg_available() -> bool:
    return bool(resolve_ffmpeg_bin())


def is_video_upload(filename: str = "", content_type: str = "") -> bool:
    if content_type and content_type.startswith(VIDEO_MIME_PREFIX):
        return True
    ext = os.path.splitext((filename or "").lower())[1]
    return ext in VIDEO_EXTENSIONS


def _run_cmd(args: List[str], timeout: int = 120) -> Tuple[int, bytes, bytes]:
    try:
        proc = subprocess.run(
            args,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout,
            check=False,
        )
        return proc.returncode, proc.stdout or b"", proc.stderr or b""
    except subprocess.TimeoutExpired:
        return -1, b"", b"timeout"
    except Exception as exc:
        return -1, b"", str(exc).encode()


def probe_video(path: str) -> dict:
    """返回 duration、宽高；失败时 duration 为 0。"""
    ffprobe = resolve_ffprobe_bin()
    if not ffprobe or not path or not os.path.isfile(path):
        return {"duration_seconds": 0.0, "width": 0, "height": 0}
    width, height, duration = 0, 0, 0.0
    code_d, out_d, _ = _run_cmd(
        [
            ffprobe,
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            path,
        ],
        timeout=60,
    )
    if code_d == 0 and out_d.strip():
        try:
            duration = float(out_d.decode(errors="ignore").strip().splitlines()[0])
        except (TypeError, ValueError, IndexError):
            pass
    code_s, out_s, _ = _run_cmd(
        [
            ffprobe,
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height",
            "-of",
            "csv=p=0:s=x",
            path,
        ],
        timeout=60,
    )
    if code_s == 0 and out_s.strip():
        line = out_s.decode(errors="ignore").strip().splitlines()[0]
        if "x" in line:
            w, h = line.split("x", 1)
            try:
                width = int(float(w))
                height = int(float(h))
            except (TypeError, ValueError):
                pass
    return {"duration_seconds": max(0.0, duration), "width": width, "height": height}


def extract_frame_jpeg(
    video_path: str,
    timestamp_sec: float,
    max_width: int = 1280,
    quality: int = 2,
) -> bytes:
    """在指定时间点抽取一帧，返回 JPEG 字节。"""
    ffmpeg = resolve_ffmpeg_bin()
    if not ffmpeg:
        raise RuntimeError("未找到 ffmpeg，请安装并加入 PATH，或配置 GALLERY_FFMPEG_PATH")
    if not os.path.isfile(video_path):
        raise FileNotFoundError(f"视频文件不存在: {video_path}")
    ts = max(0.0, float(timestamp_sec))
    scale = f"scale='min({max_width},iw)':-2"
    args = [
        ffmpeg,
        "-hide_banner",
        "-loglevel",
        "error",
        "-ss",
        str(ts),
        "-i",
        video_path,
        "-vframes",
        "1",
        "-vf",
        scale,
        "-q:v",
        str(max(2, min(int(quality), 31))),
        "-f",
        "image2pipe",
        "-vcodec",
        "mjpeg",
        "pipe:1",
    ]
    code, out, err = _run_cmd(args, timeout=90)
    if code != 0 or not out:
        raise RuntimeError(f"ffmpeg 抽帧失败: {err.decode(errors='ignore')[:500]}")
    return out


def extract_poster_jpeg(video_path: str, timestamp_sec: Optional[float] = None) -> bytes:
    meta = probe_video(video_path)
    duration = meta.get("duration_seconds") or 0.0
    if timestamp_sec is None:
        timestamp_sec = min(1.0, duration * 0.1) if duration > 0 else 0.0
    return extract_frame_jpeg(video_path, timestamp_sec, max_width=720, quality=3)


def build_timestamps_for_range(
    start_sec: float,
    end_sec: float,
    fps: float = 1.0,
    max_frames: int = 60,
) -> List[float]:
    start = max(0.0, float(start_sec))
    end = max(start, float(end_sec))
    if end <= start:
        return [start]
    interval = 1.0 / max(0.1, float(fps))
    times: List[float] = []
    t = start
    while t <= end + 1e-6 and len(times) < max_frames:
        times.append(round(t, 3))
        t += interval
    if times and times[-1] < end:
        times.append(round(end, 3))
    return times[:max_frames]


def preview_frames_base64(
    video_path: str,
    timestamps: List[float],
    thumb_width: int = 320,
) -> List[dict]:
    """批量抽帧预览，返回 base64 JPEG 列表。"""
    results = []
    for idx, ts in enumerate(timestamps):
        try:
            raw = extract_frame_jpeg(video_path, ts, max_width=thumb_width, quality=4)
            b64 = base64.b64encode(raw).decode("ascii")
            results.append(
                {
                    "index": idx,
                    "time": ts,
                    "time_label": _format_time_label(ts),
                    "preview_base64": b64,
                    "mime_type": "image/jpeg",
                }
            )
        except Exception as exc:
            logger.warning("抽帧预览失败 t=%s: %s", ts, exc)
            results.append(
                {
                    "index": idx,
                    "time": ts,
                    "time_label": _format_time_label(ts),
                    "error": str(exc),
                }
            )
    return results


def _format_time_label(seconds: float) -> str:
    s = int(max(0, seconds))
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    if h:
        return f"{h:02d}:{m:02d}:{sec:02d}"
    return f"{m:02d}:{sec:02d}"
