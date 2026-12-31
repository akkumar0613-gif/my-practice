import os
import uuid
import subprocess
import threading
import time
import json
import re
import math
import array
import sys
import glob
import shutil
import secrets
import tempfile
import textwrap
import ipaddress
import zipfile
import urllib.request
import urllib.parse
from datetime import datetime
from flask import (
    Flask, render_template, request, jsonify,
    send_file, url_for, redirect, after_this_request
)
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY") or secrets.token_hex(24)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_FOLDER = os.path.join(BASE_DIR, "uploads")
REEL_FOLDER = os.path.join(BASE_DIR, "reels")
EDITOR_DIR = os.path.join(BASE_DIR, "editor_assets")
FONTS_DIR = os.path.join(BASE_DIR, "static", "fonts")
JOBS_FILE = os.path.join(BASE_DIR, "jobs.json")
META_FILE = os.path.join(BASE_DIR, "reels_meta.json")
TOOLKIT_FILE = os.path.join(BASE_DIR, "toolkit_repos.json")

ALLOWED_EXTENSIONS = {
    "mp4", "mov", "avi", "mkv", "webm", "m4v", "flv", "wmv"
}
MAX_FILE_SIZE_MB = 500
MAX_SINGLE_SEC = 180  # max reel length in single mode (Instagram reels ke liye 90s, YouTube 3min)
MAX_CLIPS = 5
MIN_CLIP_SEC = 8
MAX_CLIP_SEC = 180
AUTO_MIN_CLIP_SEC = 8  # auto mode: har short ka minimum (video itni chhoti ho to kam shorts)
MAX_RANGE_CLIPS = 12
MAX_TITLE_LEN = 80
MAX_JOBS_KEEP = 100
MAX_JOB_AGE_SEC = 7 * 24 * 3600
OUT_W, OUT_H = 1080, 1920  # 9:16 vertical
MIN_VALID_BYTES = 1024
STARTED_AT = time.time()

# CapCut-style editor constants
EDITOR_AUDIO_EXT = {"mp3", "wav", "m4a", "aac", "ogg", "flac"}
EDITOR_IMAGE_EXT = {"jpg", "jpeg", "png", "webp", "bmp"}
EDITOR_ASPECTS = {"9:16": (1080, 1920), "1:1": (1080, 1080), "16:9": (1920, 1080)}
EDITOR_FILTERS = {
    "none": "",
    "warm": "colorbalance=rs=0.10:gs=0.03:bs=-0.10,eq=contrast=1.05:saturation=1.12",
    "cool": "colorbalance=rs=-0.06:gs=0.02:bs=0.12,eq=contrast=1.05:saturation=1.05",
    "bw": "hue=s=0,eq=contrast=1.12",
    "vivid": "eq=contrast=1.12:saturation=1.35",
    "cinematic": "colorbalance=rs=0.06:gs=-0.02:bs=0.08,eq=contrast=1.15:saturation=0.9",
    "vintage": "curves=preset=vintage,eq=saturation=0.85",
    "auto": "eq=contrast=1.08:saturation=1.15:brightness=0.015,unsharp=5:5:0.6",
}
EDITOR_TRANSITIONS = {"none": None, "fade": "fade", "slide": "slideleft", "circle": "circleopen"}
EDITOR_TEXT_STYLES = ("subtle", "glass", "bold", "neon", "highlight")
EDITOR_TRANSITION_SEC = 0.35
MAX_EDITOR_CLIPS = 30
MAX_EDITOR_TEXTS = 20
MAX_EDITOR_CLIP_SEC = 1800.0
MAX_MUSIC_PREVIEW_BYTES = 15 * 1024 * 1024
MUSIC_ALLOWED_HOSTS = ("audio-ssl.itunes.apple.com", "itunes.apple.com", "mzstatic.com", "apple.com")
MUSIC_CACHE_TTL = 600  # 10 min
MUSIC_CACHE = {}
MUSIC_CACHE_LOCK = threading.Lock()
EDITOR_HISTORY_FILE = os.path.join(BASE_DIR, "editor_history.json")
EDITOR_HISTORY_LOCK = threading.Lock()
MAX_EDITOR_HISTORY = 40

app.config["MAX_CONTENT_LENGTH"] = MAX_FILE_SIZE_MB * 1024 * 1024

os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(REEL_FOLDER, exist_ok=True)
os.makedirs(EDITOR_DIR, exist_ok=True)

JOBS = {}
JOBS_LOCK = threading.Lock()
REEL_META = {}
META_LOCK = threading.Lock()


# ------------------- Persistence -------------------

def _atomic_write_json(path, data):
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def _prune_jobs_locked():
    now = time.time()
    stale = [
        jid for jid, job in JOBS.items()
        if now - float(job.get("created_ts") or now) > MAX_JOB_AGE_SEC
    ]
    for jid in stale:
        JOBS.pop(jid, None)
    if len(JOBS) > MAX_JOBS_KEEP:
        ordered = sorted(
            JOBS.items(),
            key=lambda kv: float(kv[1].get("created_ts") or 0),
            reverse=True,
        )
        keep_ids = {k for k, _ in ordered[:MAX_JOBS_KEEP]}
        for jid in list(JOBS.keys()):
            if jid not in keep_ids:
                JOBS.pop(jid, None)


def load_state():
    global JOBS, REEL_META
    if os.path.isfile(JOBS_FILE):
        try:
            with open(JOBS_FILE, "r", encoding="utf-8") as f:
                raw = json.load(f)
            if isinstance(raw, dict):
                changed = False
                for jid, job in raw.items():
                    if isinstance(job, dict) and job.get("status") in ("queued", "processing"):
                        job["status"] = "error"
                        job["error"] = "Server restart hone se job ruk gaya. Dobara try karein."
                        job["message"] = job["error"]
                        changed = True
                JOBS = raw
                if changed:
                    _atomic_write_json(JOBS_FILE, JOBS)
        except Exception as e:
            print(f"[state] Failed to load jobs.json: {e}")

    if os.path.isfile(META_FILE):
        try:
            with open(META_FILE, "r", encoding="utf-8") as f:
                raw = json.load(f)
            if isinstance(raw, dict):
                REEL_META = raw
        except Exception as e:
            print(f"[state] Failed to load reels_meta.json: {e}")


def save_jobs():
    with JOBS_LOCK:
        _prune_jobs_locked()
        snapshot = dict(JOBS)
    try:
        _atomic_write_json(JOBS_FILE, snapshot)
    except Exception as e:
        print(f"[state] Failed to save jobs.json: {e}")


def set_reel_meta(filename, meta):
    with META_LOCK:
        REEL_META[filename] = meta
        snapshot = dict(REEL_META)
    try:
        _atomic_write_json(META_FILE, snapshot)
    except Exception as e:
        print(f"[state] Failed to save reels_meta.json: {e}")


def remove_reel_meta(filename):
    with META_LOCK:
        if filename not in REEL_META:
            return
        REEL_META.pop(filename, None)
        snapshot = dict(REEL_META)
    try:
        _atomic_write_json(META_FILE, snapshot)
    except Exception as e:
        print(f"[state] Failed to update reels_meta.json: {e}")


def clear_all_reel_meta():
    with META_LOCK:
        REEL_META.clear()
    try:
        _atomic_write_json(META_FILE, {})
    except Exception as e:
        print(f"[state] Failed to clear reels_meta.json: {e}")


load_state()


# ------------------- Helpers -------------------

def wants_json_response():
    path = request.path or ""
    if (
        path.startswith("/upload")
        or path.startswith("/job/")
        or path.startswith("/health")
        or path.startswith("/delete")
    ):
        if request.headers.get("X-Requested-With") == "fetch":
            return True
        if path.startswith(("/upload", "/health")) or (
            path.startswith("/job/") and not path.endswith("/zip")
        ):
            return True
    accept = (request.headers.get("Accept") or "").lower()
    return "application/json" in accept and "text/html" not in accept


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def safe_upload_filename(raw_name):
    """Preserve validated extension even when filename contains Hindi/Unicode."""
    ext = raw_name.rsplit(".", 1)[1].lower() if "." in raw_name else "mp4"
    if ext not in ALLOWED_EXTENSIONS:
        ext = "mp4"
    cleaned = secure_filename(raw_name)
    stem = cleaned.rsplit(".", 1)[0] if "." in cleaned else cleaned
    stem = stem.strip("._- ")[:60] or "video"
    return f"{stem}.{ext}"


def is_safe_public_url(url):
    if not url or len(url) > 2048:
        return False, "URL invalid ya bahut lamba hai."
    try:
        parsed = urllib.parse.urlparse(url)
    except Exception:
        return False, "URL format galat hai."
    if parsed.scheme not in ("http", "https"):
        return False, "Link http:// ya https:// se shuru hona chahiye."
    host = (parsed.hostname or "").strip().lower()
    if not host:
        return False, "URL mein valid domain nahi hai."
    if host in ("localhost", "localhost.localdomain") or host.endswith(".local"):
        return False, "Localhost / private links allowed nahi hain."
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            return False, "Private ya local IP links allowed nahi hain."
    except ValueError:
        # Hostname is a domain name, not a literal IP.
        pass
    return True, ""


def update_job(job_id, persist=True, **fields):
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if job is not None:
            job.update(fields)
    if persist:
        save_jobs()


def get_video_duration(filepath):
    """Return duration in seconds using ffprobe."""
    try:
        result = subprocess.run(
            [
                "ffprobe", "-v", "error", "-show_entries",
                "format=duration", "-of",
                "default=noprint_wrappers=1:nokey=1", filepath
            ],
            capture_output=True, text=True, timeout=30
        )
        val = float((result.stdout or "").strip())
        return val if math.isfinite(val) and val > 0 else 0.0
    except Exception:
        return 0.0


def get_video_dimensions(filepath):
    """Return (width, height) of first video stream using ffprobe."""
    try:
        result = subprocess.run(
            [
                "ffprobe", "-v", "error", "-select_streams", "v:0",
                "-show_entries", "stream=width,height", "-of",
                "csv=p=0", filepath
            ],
            capture_output=True, text=True, timeout=30
        )
        parts = (result.stdout or "").strip().split(",")
        if len(parts) >= 2:
            w = int(float(parts[0].strip()))
            h = int(float(parts[1].strip()))
            if w > 0 and h > 0:
                return w, h
    except Exception:
        pass
    return 0, 0


def validate_wm_coords(wm_coords, input_path=None):
    """Validate watermark removal coordinates.
    Returns (ok, error_message). Requires w,h >= 4 and coords inside video bounds.
    """
    if not wm_coords:
        return False, "Watermark ke liye x, y, width, height zaroori hain."
    try:
        x, y, w, h = (float(v) for v in wm_coords)
    except (TypeError, ValueError):
        return False, "Watermark coordinates galat hain (number dalein)."
    if x < 0 or y < 0:
        return False, "X aur Y 0 ya usse zyada hona chahiye."
    if w < 4 or h < 4:
        return False, "Width aur Height kam se kam 4 pixel honi chahiye."
    if input_path:
        src_w, src_h = get_video_dimensions(input_path)
        if src_w > 0 and src_h > 0:
            if x >= src_w or y >= src_h:
                return False, f"X/Y video ke size ({src_w}x{src_h}) ke andar hona chahiye."
            if x + w > src_w or y + h > src_h:
                return False, f"Watermark rectangle video ke size ({src_w}x{src_h}) ke bahar ja raha hai — coordinates chhota karo."
    return True, ""


def extract_sample_frames(video_path, count=12, width=320):
    """Extract evenly spaced grayscale frames (PIL L images) for watermark analysis."""
    try:
        from PIL import Image
        import io as _io
    except Exception:
        return []
    duration = get_video_duration(video_path)
    if duration <= 0:
        return []
    lo = duration * 0.03
    hi = duration * 0.97
    if hi - lo < 2.0:
        lo, hi = 0.0, duration
    step = (hi - lo) / max(1, count - 1)
    frames = []
    for i in range(count):
        t = lo + step * i
        cmd = [
            "ffmpeg", "-v", "error",
            "-ss", f"{t:.3f}", "-i", video_path,
            "-frames:v", "1",
            "-vf", f"scale={width}:-2",
            "-f", "image2pipe", "-vcodec", "png", "-",
        ]
        try:
            proc = subprocess.run(cmd, capture_output=True, timeout=60)
            if proc.returncode == 0 and proc.stdout:
                frames.append(Image.open(_io.BytesIO(proc.stdout)).convert("L"))
        except Exception:
            continue
    return frames


def detect_watermark_region(video_path, min_score=0.30):
    """Auto-detect a static watermark/logo region by sampling frames.
    Watermark stays fixed while video content moves → low variance = static.
    Returns (x, y, w, h) in source pixels, or None if nothing found.
    """
    frames = extract_sample_frames(video_path, count=12, width=320)
    if len(frames) < 4:
        return None
    w, h = frames[0].size
    n = len(frames)
    size = w * h
    datas = [f.tobytes() for f in frames]
    if any(len(d) != size for d in datas):
        return None

    var_thresh = 100.0  # std ~10 gray levels → static
    static = bytearray(size)
    static_count = 0
    for p in range(size):
        s = 0
        s2 = 0
        for d in datas:
            v = d[p]
            s += v
            s2 += v * v
        mean = s / n
        var = s2 / n - mean * mean
        if var <= var_thresh:
            static[p] = 1
            static_count += 1
    if static_count == 0 or static_count / size > 0.60:
        # Too much static (static scene/camera) → unreliable, skip
        return None

    zw = max(8, int(w * 0.45))
    zh = max(8, int(h * 0.35))
    zones = [
        (0, 0, zw, zh),
        (w - zw, 0, w, zh),
        (0, h - zh, zw, h),
        (w - zw, h - zh, w, h),
        (int(w * 0.6), int(h * 0.30), w, int(h * 0.70)),
    ]
    frame_area = float(size)
    best = None
    for zx0, zy0, zx1, zy1 in zones:
        row_cnt = []
        for y in range(zy0, zy1):
            base = y * w
            c = 0
            for x in range(zx0, zx1):
                if static[base + x]:
                    c += 1
            row_cnt.append(c)
        col_cnt = []
        for x in range(zx0, zx1):
            c = 0
            for y in range(zy0, zy1):
                if static[y * w + x]:
                    c += 1
            col_cnt.append(c)
        active_rows = [zy0 + i for i, c in enumerate(row_cnt) if c >= 3]
        active_cols = [zx0 + i for i, c in enumerate(col_cnt) if c >= 3]
        if not active_rows or not active_cols:
            continue
        bx = min(active_cols)
        by = min(active_rows)
        bw = max(active_cols) - bx + 1
        bh = max(active_rows) - by + 1
        area = bw * bh
        if area < frame_area * 0.002 or area > frame_area * 0.30:
            continue
        cnt = 0
        for y in range(by, by + bh):
            base = y * w
            for x in range(bx, bx + bw):
                if static[base + x]:
                    cnt += 1
        density = cnt / area
        area_ratio = area / frame_area
        score = density - 1.5 * area_ratio
        if best is None or score > best[0]:
            best = (score, (bx, by, bw, bh))

    if not best or best[0] < min_score:
        return None

    bx, by, bw, bh = best[1]
    orig_w, orig_h = get_video_dimensions(video_path)
    if orig_w <= 0 or orig_h <= 0:
        return None
    sx = orig_w / w
    sy = orig_h / h
    x = int(bx * sx)
    y = int(by * sy)
    tw = int(bw * sx)
    th = int(bh * sy)
    pad_x = max(4, int(tw * 0.06))
    pad_y = max(4, int(th * 0.06))
    x -= pad_x
    y -= pad_y
    tw += 2 * pad_x
    th += 2 * pad_y
    # delogo needs rect strictly inside frame (not touching borders)
    x = max(1, x)
    y = max(1, y)
    if x + tw > orig_w - 1:
        tw = orig_w - 1 - x
    if y + th > orig_h - 1:
        th = orig_h - 1 - y
    if tw < 4 or th < 4:
        return None
    return (x, y, tw, th)


def normalize_wm_items(wm_coords):
    """Normalize wm_coords: single rect, list of rects, or list of plan dicts."""
    if not wm_coords:
        return []
    if isinstance(wm_coords, dict):
        wm_coords = [wm_coords]
    elif (
        isinstance(wm_coords, (list, tuple))
        and len(wm_coords) == 4
        and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in wm_coords)
    ):
        wm_coords = [wm_coords]
    items = []
    try:
        for entry in wm_coords:
            if isinstance(entry, dict):
                rect = entry.get("rect")
                patch = entry.get("patch")
                if (
                    isinstance(rect, (list, tuple))
                    and len(rect) == 4
                    and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in rect)
                ):
                    p = None
                    if (
                        isinstance(patch, (list, tuple))
                        and len(patch) == 2
                        and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in patch)
                    ):
                        p = tuple(float(v) for v in patch)
                    items.append({"rect": tuple(float(v) for v in rect), "patch": p})
            elif (
                isinstance(entry, (list, tuple))
                and len(entry) == 4
                and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in entry)
            ):
                items.append({"rect": tuple(float(v) for v in entry), "patch": None})
    except TypeError:
        return []
    return items


def wm_rect_list(wm_coords):
    """Normalize wm_coords → list of 4-float rect tuples."""
    return [it["rect"] for it in normalize_wm_items(wm_coords)]


def _sample_rgb_arrays(video_path, count=14, width=320):
    """Extract evenly spaced RGB frames as float32 numpy arrays (fast seeks, rawvideo)."""
    try:
        import numpy as np
        from concurrent.futures import ThreadPoolExecutor
    except Exception:
        return None
    duration = get_video_duration(video_path)
    if duration <= 0:
        return None
    lo = duration * 0.04
    hi = duration * 0.96
    if hi - lo < 2.0:
        lo, hi = 0.0, duration
    times = [lo + (hi - lo) * i / max(1, count - 1) for i in range(count)]

    def grab(t):
        for extra in ([], ["-noaccurate_seek"]):
            cmd = [
                "ffmpeg", "-v", "error",
                *extra, "-ss", f"{t:.3f}", "-i", video_path,
                "-frames:v", "1",
                "-vf", f"scale={width}:-2",
                "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
            ]
            try:
                proc = subprocess.run(cmd, capture_output=True, timeout=10)
                if proc.returncode != 0 or not proc.stdout:
                    continue
                data = proc.stdout
                frame_px = width * 3
                if len(data) % frame_px:
                    continue
                h = len(data) // frame_px
                if h < 8:
                    continue
                return np.frombuffer(data, dtype=np.uint8).reshape(h, width, 3).astype(np.float32)
            except Exception:
                # Slow seek/frame — try fast noaccurate_seek; if that fails too skip frame
                continue
        return None

    try:
        with ThreadPoolExecutor(max_workers=3) as pool:
            results = list(pool.map(grab, times))
    except Exception:
        results = [grab(t) for t in times]
    results = [r for r in results if r is not None]
    if len(results) < 4:
        return None
    h0, w0 = results[0].shape[:2]
    results = [r for r in results if r.shape[:2] == (h0, w0)]
    if len(results) < 4:
        return None
    return np.stack(results)


def _mask_components(mask, dilate=2, min_raw=5):
    """Connected components on a boolean 2D mask (after dilation).
    Returns [(x0, y0, x1, y1, raw_pixels)] with inclusive coordinates."""
    h, w = mask.shape
    dil = mask.copy()
    for _ in range(dilate):
        grown = dil.copy()
        grown[1:, :] |= dil[:-1, :]
        grown[:-1, :] |= dil[1:, :]
        grown[:, 1:] |= dil[:, :-1]
        grown[:, :-1] |= dil[:, 1:]
        dil = grown
    visited = [[False] * w for _ in range(h)]
    out = []
    for y in range(h):
        for x in range(w):
            if not dil[y, x] or visited[y][x]:
                continue
            stack = [(y, x)]
            visited[y][x] = True
            minx = maxx = x
            miny = maxy = y
            raw = 0
            x0r = y0r = 10**9
            x1r = y1r = -1
            while stack:
                cy, cx = stack.pop()
                if mask[cy, cx]:
                    raw += 1
                    if cx < x0r:
                        x0r = cx
                    if cx > x1r:
                        x1r = cx
                    if cy < y0r:
                        y0r = cy
                    if cy > y1r:
                        y1r = cy
                if cx < minx:
                    minx = cx
                if cx > maxx:
                    maxx = cx
                if cy < miny:
                    miny = cy
                if cy > maxy:
                    maxy = cy
                if cy + 1 < h and dil[cy + 1, cx] and not visited[cy + 1][cx]:
                    visited[cy + 1][cx] = True
                    stack.append((cy + 1, cx))
                if cy > 0 and dil[cy - 1, cx] and not visited[cy - 1][cx]:
                    visited[cy - 1][cx] = True
                    stack.append((cy - 1, cx))
                if cx + 1 < w and dil[cy, cx + 1] and not visited[cy][cx + 1]:
                    visited[cy][cx + 1] = True
                    stack.append((cy, cx + 1))
                if cx > 0 and dil[cy, cx - 1] and not visited[cy][cx - 1]:
                    visited[cy][cx - 1] = True
                    stack.append((cy, cx - 1))
            if raw >= min_raw:
                out.append((x0r, y0r, x1r, y1r, raw))
    return out


def _merge_wm_boxes(boxes, gap_x, gap_y):
    """Merge bbox tuples (x0, y0, x1, y1) whose expanded rectangles overlap."""
    boxes = [list(b[:4]) for b in boxes]
    changed = True
    while changed and len(boxes) > 1:
        changed = False
        merged = []
        used = [False] * len(boxes)
        for i in range(len(boxes)):
            if used[i]:
                continue
            x0, y0, x1, y1 = boxes[i]
            used[i] = True
            again = True
            while again:
                again = False
                for j in range(len(boxes)):
                    if used[j]:
                        continue
                    a0, b0, a1, b1 = boxes[j]
                    if (
                        a0 <= x1 + gap_x and a1 >= x0 - gap_x
                        and b0 <= y1 + gap_y and b1 >= y0 - gap_y
                    ):
                        x0 = min(x0, a0)
                        y0 = min(y0, b0)
                        x1 = max(x1, a1)
                        y1 = max(y1, b1)
                        used[j] = True
                        again = True
                        changed = True
            merged.append([x0, y0, x1, y1])
        boxes = merged
    return boxes


def _detect_white_overlay_rects(arr, sx, sy, orig_w, orig_h):
    """Detect bright/white overlay icons & handles anywhere near frame edges.

    Works for full-frame videos and overlays on moving video content: finds white-ish
    pixels that persist or alternate at the same spot across sampled frames, groups
    them, and returns full-res rects (x, y, w, h). Centered always-on titles and
    large moving bright video regions are ignored.
    """
    try:
        import numpy as np  # noqa: F401
    except Exception:
        return []
    n, h, w = arr.shape[:3]
    white = arr.min(axis=3) > 200  # pure white glyph pixels (icon outline / @handle)
    bcnt = white.sum(axis=0)
    frame_area = float(w * h)
    pad_x = max(4, int(orig_w * 0.004))
    pad_y = max(5, int(orig_h * 0.003))
    out = []
    masks = (
        ((bcnt >= 2) & (bcnt <= int(n * 0.75)), False),  # alternating / pop-up icons
        (bcnt >= max(3, int(n * 0.8)), True),             # always-on corner icons
    )
    for mask, corner_only in masks:
        blobs = _mask_components(mask, dilate=2, min_raw=40)
        boxes = []
        for bx0, by0, bx1, by1, _raw in blobs:
            bw = bx1 - bx0 + 1
            bh = by1 - by0 + 1
            area = bw * bh
            if area < frame_area * 0.0008 or area > frame_area * 0.08:
                continue
            if bw > w * 0.55 or bh > h * 0.30:
                continue
            cx = (bx0 + bx1 + 1) / 2.0 / w
            cy = (by0 + by1 + 1) / 2.0 / h
            if corner_only:
                if not (cx <= 0.30 or cx >= 0.70):
                    continue
            else:
                if not (cx <= 0.30 or cx >= 0.70 or cy <= 0.20 or cy >= 0.80):
                    continue
            boxes.append((bx0, by0, bx1 + 1, by1 + 1))
        if not boxes:
            continue
        boxes = _merge_wm_boxes(boxes, gap_x=int(w * 0.045), gap_y=int(h * 0.045))
        for bx0, by0, bx1, by1 in boxes:
            bw = (bx1 - bx0) * sx
            bh = (by1 - by0) * sy
            if bw * bh > orig_w * orig_h * 0.12:
                continue
            x = max(1, int(bx0 * sx) - pad_x)
            y = max(1, int(by0 * sy) - pad_y)
            x2 = min(orig_w - 1, int(math.ceil(bx1 * sx)) + pad_x)
            y2 = min(orig_h - 1, int(math.ceil(by1 * sy)) + pad_y)
            if x2 - x >= 8 and y2 - y >= 8:
                out.append((x, y, x2 - x, y2 - y))
    return out


def _detect_watermark_items(video_path, deep_clean=True):

    """Detect existing watermark/logo areas with clone-patch info.

    Returns list of {"rect": (x, y, w, h), "patch": (sx, sy) | None} in source pixels.
    Handles letterboxed reels (static top/bottom bars) where overlays sit in the bars,
    including watermarks that rotate corners and multiple logo/handle groups.
    Falls back to the classic static-region detector (delogo) for full-frame videos.
    """
    try:
        import numpy as np
    except Exception:
        r = detect_watermark_region(video_path)
        return [{"rect": r, "patch": None}] if r else []
    arr = _sample_rgb_arrays(video_path, count=14, width=320)
    if arr is None:
        r = detect_watermark_region(video_path)
        return [{"rect": r, "patch": None}] if r else []
    n, h, w = arr.shape[:3]
    luma = arr.mean(axis=3)
    std = luma.std(axis=0)
    static_frac = (std < 10).mean(axis=1)
    top_h = 0
    while top_h < h and static_frac[top_h] >= 0.5:
        top_h += 1
    bot_y = h - 1
    while bot_y >= 0 and static_frac[bot_y] >= 0.5:
        bot_y -= 1
    bot_y += 1

    min_bar = max(6, int(h * 0.05))
    bars = []
    if top_h >= min_bar:
        bars.append((0, top_h))
    if (h - bot_y) >= min_bar:
        bars.append((bot_y, h))

    orig_w, orig_h = get_video_dimensions(video_path)
    if orig_w <= 0 or orig_h <= 0:
        return []
    sx = orig_w / float(w)
    sy = orig_h / float(h)
    frame_area = float(w * h)
    regions = []
    for bi, (bar_y0, bar_y1) in enumerate(bars):
        bar = arr[:, bar_y0:bar_y1, :, :]
        bg = np.median(bar.reshape(-1, 3), axis=0)
        diff = np.abs(bar - bg).sum(axis=3)
        cnt = (diff > 75).sum(axis=0)
        # Transient overlays (present in some frames, e.g. watermark rotating corners)
        trans_mask = (cnt >= 3) & (cnt <= int(n * 0.7))
        # Always-on overlays — only kept in corner/edge zones so central titles survive
        static_mask = cnt >= max(3, int(n * 0.8))
        for mask, corner_only in ((trans_mask, False), (static_mask, True)):
            blobs = _mask_components(mask, dilate=2, min_raw=40)
            if not blobs:
                continue
            local_boxes = [
                (bx0, by0, bx1 + 1, by1 + 1) for bx0, by0, bx1, by1, _raw in blobs
            ]
            local_boxes = _merge_wm_boxes(local_boxes, gap_x=int(w * 0.045), gap_y=int(h * 0.045))
            for bx0, by0, bx1, by1 in local_boxes:
                trim_l = trim_r = False
                if not corner_only:
                    # Trim sparse edge-noise columns and columns that belong to an
                    # always-on title (so original title text is not clipped).
                    y0t = max(0, by0)
                    y1t = min(bar_y1 - bar_y0, by1)
                    if y1t > y0t:
                        col_t = trans_mask[y0t:y1t, :].sum(axis=0)
                        col_s = static_mask[y0t:y1t, :].sum(axis=0)
                        l = bx0
                        while l < bx1 - 1 and (col_t[l] < 4 or (col_s[l] >= 3 and col_t[l] < 8)):
                            l += 1
                        r = bx1 - 1
                        while r > l and (col_t[r] < 4 or (col_s[r] >= 3 and col_t[r] < 8)):
                            r -= 1
                        if l > bx0:
                            trim_l = True
                            bx0 = l
                        if r < bx1 - 1:
                            trim_r = True
                            bx1 = r + 1
                bw = bx1 - bx0
                bh = by1 - by0
                area = bw * bh
                if area < frame_area * 0.0008 or area > frame_area * 0.25:
                    continue
                if corner_only:
                    cx = ((bx0 + bx1) / 2.0) / w
                    in_corner = cx <= 0.30 or cx >= 0.70
                    if not in_corner or bw > w * 0.55:
                        continue
                regions.append((bx0, by0 + bar_y0, bx1, by1 + bar_y0, bi, trim_l, trim_r))

    pad_x = max(4, int(orig_w * 0.004))
    pad_y = max(5, int(orig_h * 0.003))
    full_rects = []
    for bx0, by0, bx1, by1, bi, trim_l, trim_r in regions:
        bar_y0, bar_y1 = bars[bi]
        bar_f0 = int(round(bar_y0 * sy))
        bar_f1 = int(round(bar_y1 * sy))
        # Clamp inside the static bar so we never touch the moving video strip
        x = max(1, int(bx0 * sx) - (0 if trim_l else pad_x))
        y = max(bar_f0 + 2, int(by0 * sy) - pad_y)
        x2 = min(orig_w - 1, int(math.ceil(bx1 * sx)) + (0 if trim_r else pad_x))
        y2 = min(bar_f1 - 2, int(math.ceil(by1 * sy)) + pad_y)
        if x2 - x >= 8 and y2 - y >= 8:
            full_rects.append((x, y, x2 - x, y2 - y))

    # Deep clean: also catch Instagram/social icons on the video area or full-frame videos
    if deep_clean:
        bar_spans = [
            (int(round(y0 * sy)), int(round(y1 * sy))) for y0, y1 in bars
        ]
        for gx, gy, gw, gh in _detect_white_overlay_rects(arr, sx, sy, orig_w, orig_h):
            cyg = gy + gh / 2.0
            if any(f0 <= cyg <= f1 for f0, f1 in bar_spans):
                continue  # already handled with clone-patch by the bar detector
            full_rects.append((gx, gy, gw, gh))

    if not full_rects:
        r = detect_watermark_region(video_path)
        return [{"rect": r, "patch": None}] if r else []

    merged = []
    for rx, ry, rw, rh in full_rects:
        rx2, ry2 = rx + rw, ry + rh
        hit = None
        for i, (mx, my, mx2, my2) in enumerate(merged):
            if rx <= mx2 and rx2 >= mx and ry <= my2 and ry2 >= my:
                hit = i
                break
        if hit is None:
            merged.append([rx, ry, rx2, ry2])
        else:
            mx, my, mx2, my2 = merged[hit]
            merged[hit] = [min(mx, rx), min(my, ry), max(mx2, rx2), max(my2, ry2)]
    rects = [(mx, my, mx2 - mx, my2 - my) for mx, my, mx2, my2 in merged]

    # Extend corner handle rects upward to catch social icons that sit just above the handle
    final_rects = []
    for rx, ry, rw, rh in rects:
        cx_frac = (rx + rw / 2.0) / orig_w if orig_w > 0 else 0.5
        cy_frac = (ry + rh / 2.0) / orig_h if orig_h > 0 else 0.5
        in_corner = cx_frac <= 0.30 or cx_frac >= 0.70
        near_top = cy_frac <= 0.35
        if in_corner and near_top and ry > 20:
            icon_room = max(60, int(rh * 1.2))
            new_ry = max(2, ry - icon_room)
            new_rh = rh + (ry - new_ry)
            final_rects.append((rx, new_ry, rw, new_rh))
        else:
            final_rects.append((rx, ry, rw, rh))
    rects = final_rects

    # Find a clean clone-patch source inside the same static bar for each rect
    items = []
    for rx, ry, rw, rh in rects:
        patch = None
        for bar_y0, bar_y1 in bars:
            bar_f0 = int(round(bar_y0 * sy)) + 4
            bar_f1 = int(round(bar_y1 * sy)) - 4
            if not (ry >= bar_f0 - 4 and ry + rh <= bar_f1 + 4):
                continue
            limit = bar_f1 - rh
            cy = bar_f0
            while cy <= limit:
                cx0, cx1 = rx - 8, rx + rw + 8
                cy0, cy1 = cy - 8, cy + rh + 8
                clash = False
                for ox, oy, ow, oh in rects:
                    if cx0 < ox + ow and cx1 > ox and cy0 < oy + oh and cy1 > oy:
                        clash = True
                        break
                if not clash and rx >= 0 and rx + rw <= orig_w and cy >= 0 and cy + rh <= orig_h:
                    patch = (rx, cy)
                    break
                cy += 8
            break
        items.append({"rect": (rx, ry, rw, rh), "patch": patch})
    return items


def detect_watermark_regions(video_path):
    """Return list of detected watermark rectangles (x, y, w, h) in source pixels."""
    return [it["rect"] for it in _detect_watermark_items(video_path)]


def pick_font(bold=False):
    """Pick a font that supports both Latin + Hindi (Devanagari) in one file.
    Bundled Hind fonts cover mixed text like 'पॉडकास्ट Shorts #1' and '@Handle'.
    """
    local = ["Hind-Medium.ttf", "Hind-Regular.ttf"] if bold else ["Hind-Regular.ttf", "Hind-Medium.ttf"]
    candidates = [os.path.join(FONTS_DIR, name) for name in local] + [
        "/system/fonts/MiSansDevanagariVF.ttf",
        "/product/fonts/MiSansDevanagariVF.ttf",
        "/system/fonts/NotoSansDevanagari-VF.ttf",
        os.path.join(os.path.expanduser("~"), "..", "usr", "share", "fonts", "TTF", "DejaVuSans.ttf"),
    ]
    for p in candidates:
        if os.path.isfile(p) and os.access(p, os.R_OK):
            return os.path.abspath(p)
    return None


def escape_filter_path(path):
    """Escape a file path for FFmpeg filter option values."""
    return (
        str(path)
        .replace("\\", "\\\\")
        .replace(":", "\\:")
        .replace("'", "\\'")
        .replace(",", "\\,")
    )


def parse_time_input(raw):
    """Parse a user time input into seconds.
    Accepts plain minutes ('29', '29.5', '29 min'), 'mm:ss' (29:30) or 'hh:mm:ss'.
    Returns float seconds, or None if the format is invalid.
    """
    if raw is None:
        return None
    s = str(raw).strip().lower().replace(",", ".")
    if not s:
        return None
    s = re.sub(r"\s*(minutes?|mins?|mint|m)$", "", s).strip()
    try:
        if ":" in s:
            parts = s.split(":")
            if len(parts) not in (2, 3):
                return None
            nums = [float(p) for p in parts]
            if any(not math.isfinite(n) or n < 0 for n in nums):
                return None
            if any(n >= 60 for n in nums[1:]):
                return None
            if len(parts) == 2:
                return nums[0] * 60 + nums[1]
            return nums[0] * 3600 + nums[1] * 60 + nums[2]
        mins = float(s)
    except ValueError:
        return None
    if not math.isfinite(mins) or mins < 0:
        return None
    return mins * 60


def build_range_clips(range_start, range_end, clip_len):
    """Split [range_start, range_end] seconds into equal consecutive clips.
    Each clip <= clip_len (and <= 180s); a short tail is merged by distributing
    duration evenly so the whole range is covered without tiny leftover clips.
    """
    span = range_end - range_start
    if span < 1.0:
        raise Exception("Range kam se kam 1 second ki honi chahiye.")
    clip_len = max(8.0, min(float(MAX_CLIP_SEC), float(clip_len)))
    count = max(1, int(math.ceil(span / clip_len)))
    if count > MAX_RANGE_CLIPS:
        raise Exception(
            f"Ye range bahut lambi hai — max {MAX_RANGE_CLIPS} reels ban sakte hain. "
            "Range chhota karo ya lambi clip length chuno."
        )
    per = span / count
    return [(round(range_start + i * per, 2), round(per, 2)) for i in range(count)]


def wrap_title(title, width=28, max_lines=3):
    clean = " ".join(str(title or "").split())[:MAX_TITLE_LEN]
    if not clean:
        return ""
    lines = textwrap.wrap(clean, width=width, break_long_words=True)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        if len(lines[-1]) > 3:
            lines[-1] = lines[-1][:-1].rstrip() + "…"
    return "\n".join(lines)


def build_blur_bg_filter(out_w=OUT_W, out_h=OUT_H):
    """ffmpeg filter_complex: blurred bg + centered video in 9:16 frame.

    Blur is computed at 1/4 resolution then upscaled — visually same, much faster
    than blurring a full 1080x1920 frame on a phone.
    """
    bw = max(64, int(out_w) // 4)
    bh = max(64, int(out_h) // 4)
    if bw % 2:
        bw += 1
    if bh % 2:
        bh += 1
    return (
        "[0:v]split=2[bg][fg];"
        f"[bg]scale={bw}:{bh}:force_original_aspect_ratio=increase,"
        f"crop={bw}:{bh},gblur=sigma=5,scale={int(out_w)}:{int(out_h)}:flags=bilinear[bgb];"
        f"[fg]scale={int(out_w)}:{int(out_h)}:force_original_aspect_ratio=decrease,"
        f"pad={int(out_w)}:{int(out_h)}:(ow-iw)/2:(oh-ih)/2:black[fgc];"
        "[bgb][fgc]overlay=0:0[outv]"
    )


def build_drawtext_filter(textfile_path, fontsize=44):
    font = pick_font(bold=True)
    font_opt = f"fontfile='{escape_filter_path(font)}':" if font else ""
    tpath = escape_filter_path(textfile_path)
    return (
        f"drawtext=textfile='{tpath}':expansion=none:{font_opt}"
        f"fontcolor=white:fontsize={fontsize}:line_spacing=10:"
        "text_align=C:x=(w-text_w)/2:y=h-max(160\\,text_h+110):"
        "box=1:boxcolor=black@0.62:boxborderw=14"
    )


def build_watermark_filter(textfile_path, fontsize=32):
    """Small branded handle overlay in the top-left corner of the reel."""
    font = pick_font(bold=False)
    font_opt = f"fontfile='{escape_filter_path(font)}':" if font else ""
    tpath = escape_filter_path(textfile_path)
    return (
        f"drawtext=textfile='{tpath}':expansion=none:{font_opt}"
        f"fontcolor=white@0.9:fontsize={fontsize}:"
        "x=40:y=56:"
        "box=1:boxcolor=black@0.42:boxborderw=10"
    )


def run_ffmpeg_reel(input_path, output_path, start, clip_duration, title=None, add_blur=True, watermark=None,
                    remove_wm=False, wm_coords=None, remove_audio=False):
    """Cut [start, start+clip_duration] and convert to vertical 9:16 reel atomically.
    remove_wm + wm_coords: delogo filter to hide existing watermark/logo area.
    remove_audio: drop audio track (silent output).
    """
    tmp_out = f"{output_path}.tmp.mp4"
    textfile_path = None
    watermark_path = None
    try:
        wrapped = wrap_title(title) if title else ""
        if wrapped:
            fd, textfile_path = tempfile.mkstemp(prefix="rm_title_", suffix=".txt")
            with os.fdopen(fd, "w", encoding="utf-8") as tf:
                tf.write(wrapped)

        wm_text = " ".join(str(watermark or "").split())[:40]
        if wm_text:
            fd, watermark_path = tempfile.mkstemp(prefix="rm_wm_", suffix=".txt")
            with os.fdopen(fd, "w", encoding="utf-8") as tf:
                tf.write(wm_text)

        cmd = [
            "ffmpeg", "-y",
            "-ss", f"{max(0.0, float(start)):.3f}",
            "-i", input_path,
            "-t", f"{max(0.1, float(clip_duration)):.3f}",
        ]

        wm_delogo = []
        wm_patches = []
        if remove_wm and wm_coords:
            src_w, src_h = get_video_dimensions(input_path)
            last_err = "coordinates galat hain"
            for item in normalize_wm_items(wm_coords):
                rect = item["rect"]
                ok, err = validate_wm_coords(rect, input_path)
                if not ok:
                    last_err = err
                    continue
                x, y, w, h = rect
                patch = item.get("patch")
                if patch and src_w > 0 and src_h > 0:
                    px, py = patch
                    if (
                        px >= 0 and py >= 0
                        and px + w <= src_w and py + h <= src_h
                        and not (px < x + w and px + w > x and py < y + h and py + h > y)
                    ):
                        wm_patches.append((x, y, w, h, px, py))
                        continue
                    patch = None
                wm_delogo.append((x, y, w, h))
            if not wm_delogo and not wm_patches:
                raise Exception(f"Watermark removal skip ho gaya: {last_err}")

        # Build cleanup filter chain (clone patches from clean bar areas + delogo fallback)
        pre_parts = []
        clean_label = "[0:v]"
        if wm_patches:
            n_p = len(wm_patches)
            split_out = "[dc0]" + "".join(f"[ps{i}]" for i in range(n_p))
            pre_parts.append(f"[0:v]split={n_p + 1}{split_out}")
            cur = "[dc0]"
            for i, (x, y, w, h, px, py) in enumerate(wm_patches):
                pre_parts.append(f"[ps{i}]crop={w}:{h}:{px}:{py}[pc{i}]")
                nxt = f"[dc{i + 1}]"
                pre_parts.append(f"{cur}[pc{i}]overlay=x={x}:y={y}{nxt}")
                cur = nxt
            clean_label = cur
        if wm_delogo:
            delogo_chain = ",".join(
                f"delogo=x={int(round(x))}:y={int(round(y))}:w={int(round(w))}:h={int(round(h))}"
                for x, y, w, h in wm_delogo
            )
            if pre_parts:
                pre_parts.append(f"{clean_label}{delogo_chain}[dlogoclean]")
            else:
                pre_parts.append(f"[0:v]{delogo_chain}[dlogoclean]")
            clean_label = "[dlogoclean]"
        has_cleanup = bool(pre_parts)

        # Already 9:16 (or very close)? Blur background is hidden anyway — skip it.
        in_w, in_h = get_video_dimensions(input_path)
        target_ratio = OUT_W / float(OUT_H)
        aspect_close = (
            in_w > 0 and in_h > 0
            and abs((in_w / float(in_h)) - target_ratio) <= 0.04 * target_ratio
        )
        use_blur = bool(add_blur) and not aspect_close

        if use_blur:
            base_vf = build_blur_bg_filter(OUT_W, OUT_H)
            if has_cleanup:
                vf = ";".join(pre_parts) + f";{clean_label}{base_vf[len('[0:v]'):]}"
            else:
                vf = base_vf
            cur_label = "[outv]"
            if textfile_path:
                vf += f";{cur_label}{build_drawtext_filter(textfile_path)}[withtitle]"
                cur_label = "[withtitle]"
            if watermark_path:
                vf += f";{cur_label}{build_watermark_filter(watermark_path)}[withwm]"
                cur_label = "[withwm]"
            cmd += ["-filter_complex", vf, "-map", cur_label]
        else:
            rest = (
                "crop=w='min(iw,ih*9/16)':h='min(ih,iw*16/9)':x='(iw-ow)/2':y='(ih-oh)/2',"
                f"scale={OUT_W}:{OUT_H}"
            )
            if textfile_path:
                rest += f",{build_drawtext_filter(textfile_path)}"
            if watermark_path:
                rest += f",{build_watermark_filter(watermark_path)}"
            if has_cleanup:
                vf = ";".join(pre_parts) + f";{clean_label}{rest}[vout]"
                cmd += ["-filter_complex", vf, "-map", "[vout]"]
            else:
                cmd += ["-vf", rest, "-map", "0:v"]

        if remove_audio:
            cmd += ["-an"]
        else:
            cmd += ["-map", "0:a?", "-c:a", "aac", "-b:a", "128k"]

        cmd += [
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "24",
            "-pix_fmt", "yuv420p",
            "-movflags", "+faststart",
            tmp_out,
        ]

        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
        if proc.returncode != 0:
            raise Exception(f"FFmpeg error: {proc.stderr[-400:]}")
        if not os.path.exists(tmp_out) or os.path.getsize(tmp_out) < MIN_VALID_BYTES:
            raise Exception("FFmpeg output file valid nahi bana")

        # Verify actual rendered duration matches requested (catch 1s bugs early)
        actual_dur = get_video_duration(tmp_out)
        expected = max(0.1, float(clip_duration))
        if actual_dur > 0 and expected >= 3.0 and actual_dur < expected * 0.5:
            os.remove(tmp_out)
            raise Exception(
                f"Render duration mismatch: request {expected:.1f}s, actual {actual_dur:.2f}s — "
                f"source video seek/duration issue, retry with original file"
            )

        os.replace(tmp_out, output_path)
        return output_path
    except Exception:
        if os.path.exists(tmp_out):
            try:
                os.remove(tmp_out)
            except Exception:
                pass
        raise
    finally:
        for tmp_file in (textfile_path, watermark_path):
            if tmp_file and os.path.exists(tmp_file):
                try:
                    os.remove(tmp_file)
                except Exception:
                    pass


# ------------------- CapCut-style Editor -------------------

def editor_asset_kind(filename):
    """Return 'video' | 'audio' | 'image' | '' based on extension."""
    ext = filename.rsplit(".", 1)[-1].lower() if "." in (filename or "") else ""
    if ext in ALLOWED_EXTENSIONS:
        return "video"
    if ext in EDITOR_AUDIO_EXT:
        return "audio"
    if ext in EDITOR_IMAGE_EXT:
        return "image"
    return ""


def _editor_asset_path(filename):
    safe = os.path.basename(filename or "")
    if not safe or safe != filename or not editor_asset_kind(safe):
        return None
    path = os.path.join(EDITOR_DIR, safe)
    if not os.path.isfile(path) or os.path.getsize(path) < MIN_VALID_BYTES:
        return None
    return path


def _has_audio_stream(filepath):
    try:
        result = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "a:0",
             "-show_entries", "stream=codec_type", "-of", "csv=p=0", filepath],
            capture_output=True, text=True, timeout=30,
        )
        return "audio" in (result.stdout or "").strip().lower()
    except Exception:
        return False


def _editor_asset_display_name(safe):
    """Readable name from stored '<8hex>_<stem>.<ext>' asset filename."""
    stem = str(safe or "").rsplit(".", 1)[0]
    if len(stem) > 9 and stem[8] == "_" and all(c in "0123456789abcdef" for c in stem[:8].lower()):
        stem = stem[9:]
    name = stem.replace("_", " ").strip()
    return (name or stem or str(safe))[:80]


def _editor_asset_meta(asset):
    """Full asset metadata dict (same shape /editor/upload returns) or None."""
    safe = os.path.basename(str(asset or ""))
    kind = editor_asset_kind(safe)
    path = _editor_asset_path(safe)
    if not path or not kind:
        return None
    duration, width, height = 0.0, 0, 0
    if kind in ("video", "audio"):
        duration = get_video_duration(path)
    if kind == "video":
        width, height = get_video_dimensions(path)
    return {
        "asset": safe, "name": _editor_asset_display_name(safe), "kind": kind,
        "duration": round(duration, 2), "width": width, "height": height,
        "url": f"/editor/asset/{safe}",
    }


def _load_editor_history_file():
    if not os.path.isfile(EDITOR_HISTORY_FILE):
        return []
    try:
        with open(EDITOR_HISTORY_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, list):
            return [e for e in data if isinstance(e, dict)]
    except Exception as e:
        print(f"[editor] Failed to read history: {e}")
    return []


def _save_editor_history_file(entries):
    try:
        _atomic_write_json(EDITOR_HISTORY_FILE, entries[:MAX_EDITOR_HISTORY])
    except Exception as e:
        print(f"[editor] Failed to save history: {e}")


def record_editor_history(job_id, file_name, project, duration):
    """Save a finished editor export (with project + asset metadata) to history."""
    assets = {}
    for c in project.get("clips") or []:
        meta = _editor_asset_meta(c.get("asset"))
        if meta:
            assets[meta["asset"]] = meta
    if project.get("music"):
        meta = _editor_asset_meta(project["music"].get("asset"))
        if meta:
            assets[meta["asset"]] = meta
    entry = {
        "job_id": job_id,
        "file": file_name,
        "title": project.get("title") or "CapCut Edit",
        "duration": round(float(duration or 0), 2),
        "created_ts": time.time(),
        "created_at": datetime.now().strftime("%d %b %Y, %I:%M %p"),
        "project": project,
        "assets": assets,
    }
    with EDITOR_HISTORY_LOCK:
        entries = [e for e in _load_editor_history_file() if e.get("job_id") != job_id]
        entries.insert(0, entry)
        _save_editor_history_file(entries)
    return entry


def get_editor_history():
    """History list: saved editor exports + backfilled done editor jobs (file must exist)."""
    entries = _load_editor_history_file()
    seen = {e.get("job_id") for e in entries}
    with JOBS_LOCK:
        jobs_snapshot = [
            (jid, dict(j)) for jid, j in JOBS.items()
            if j.get("mode") == "editor" and j.get("status") == "done"
            and not j.get("history_dismissed")
        ]
    for jid, j in jobs_snapshot:
        if jid in seen:
            continue
        out = os.path.basename(str(j.get("output_file") or ""))
        if not out:
            continue
        first_reel = (j.get("reels") or [{}])[0] if isinstance(j.get("reels"), list) else {}
        entries.append({
            "job_id": jid,
            "file": out,
            "title": j.get("title") or "CapCut Edit",
            "duration": float(first_reel.get("duration") or 0),
            "created_ts": j.get("created_ts") or 0,
            "created_at": j.get("created_at") or "",
            "project": None,
            "assets": {},
        })

    out_items = []
    for e in sorted(entries, key=lambda x: x.get("created_ts") or 0, reverse=True):
        fname = str(e.get("file") or "")
        safe, fpath = _resolve_reel_path(fname)
        if not fpath:
            continue
        item = dict(e)
        item["file"] = safe
        item["preview_url"] = f"/preview/{safe}"
        item["download_url"] = f"/reels/{safe}"
        try:
            item["size_mb"] = round(os.path.getsize(fpath) / (1024 * 1024), 2)
        except OSError:
            item["size_mb"] = 0
        dur = float(item.get("duration") or 0)
        if dur <= 0:
            meta = REEL_META.get(safe) or {}
            dur = float(meta.get("duration") or 0)
            item["duration"] = round(dur, 2)
        item["has_project"] = bool(item.get("project"))
        out_items.append(item)
        if len(out_items) >= 30:
            break
    return out_items


def normalize_editor_project(project):
    """Validate + normalize CapCut-style editor project JSON.
    Returns (normalized, error_message).
    """
    if not isinstance(project, dict):
        return None, "Project data galat hai."

    raw_clips = project.get("clips") or []
    if not isinstance(raw_clips, list) or not raw_clips:
        return None, "Timeline me kam se kam ek clip add karo."
    if len(raw_clips) > MAX_EDITOR_CLIPS:
        return None, f"Ek project me max {MAX_EDITOR_CLIPS} clips aa sakte hain."

    clips = []
    for i, c in enumerate(raw_clips):
        if not isinstance(c, dict):
            return None, f"Clip {i + 1} data galat hai."
        asset = os.path.basename(str(c.get("asset") or ""))
        path = _editor_asset_path(asset)
        if not path:
            return None, f"Clip {i + 1} ka media nahi mila — dobara upload karo."
        kind = editor_asset_kind(asset)
        if kind == "audio":
            return None, f"Clip {i + 1} audio hai — audio ko Music tab me lagao, timeline me nahi."
        try:
            start = max(0.0, float(c.get("start") or 0))
            dur = float(c.get("duration") or 0)
        except (TypeError, ValueError):
            return None, f"Clip {i + 1} ki timing galat hai."
        src_dur = get_video_duration(path) if kind == "video" else 0.0
        if dur <= 0:
            dur = 3.0 if kind == "image" else max(0.5, src_dur)
        dur = max(0.3, min(MAX_EDITOR_CLIP_SEC, dur))
        if kind == "image":
            start = 0.0
        elif src_dur > 0:
            start = min(start, max(0.0, src_dur - 0.2))
            dur = min(dur, max(0.3, src_dur - start))
        clips.append({
            "asset": asset, "kind": kind,
            "start": round(start, 3), "duration": round(dur, 3),
        })

    texts = []
    raw_texts = project.get("texts") or []
    if isinstance(raw_texts, list):
        for t in raw_texts[:MAX_EDITOR_TEXTS]:
            if not isinstance(t, dict):
                continue
            text = str(t.get("text") or "").strip()[:200]
            if not text:
                continue
            try:
                ts = max(0.0, float(t.get("start") or 0))
                te = max(ts + 0.2, float(t.get("end") if t.get("end") is not None else ts + 3.0))
                size = float(t.get("size") or 48)
                tx = float(t.get("x") if t.get("x") is not None else 0.5)
                ty = float(t.get("y") if t.get("y") is not None else 0.8)
            except (TypeError, ValueError):
                continue
            color = str(t.get("color") or "#ffffff")
            if not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
                color = "#ffffff"
            style = str(t.get("style") or "subtle")
            if style not in EDITOR_TEXT_STYLES:
                style = "subtle"
            texts.append({
                "text": text,
                "start": round(ts, 3),
                "end": round(te, 3),
                "size": int(max(18, min(160, size))),
                "x": round(min(1.0, max(0.0, tx)), 3),
                "y": round(min(1.0, max(0.0, ty)), 3),
                "color": color,
                "bold": bool(t.get("bold")),
                "style": style,
            })

    filt = str(project.get("filter") or "none")
    if filt not in EDITOR_FILTERS:
        filt = "none"
    transition = str(project.get("transition") or "none")
    if transition not in EDITOR_TRANSITIONS:
        transition = "none"
    aspect = str(project.get("aspect") or "9:16")
    if aspect not in EDITOR_ASPECTS:
        aspect = "9:16"

    music = None
    raw_music = project.get("music")
    if isinstance(raw_music, dict) and raw_music.get("asset"):
        m_asset = os.path.basename(str(raw_music.get("asset") or ""))
        if _editor_asset_path(m_asset) and editor_asset_kind(m_asset) == "audio":
            try:
                vol = float(raw_music.get("volume") if raw_music.get("volume") is not None else 0.3)
            except (TypeError, ValueError):
                vol = 0.3
            music = {"asset": m_asset, "volume": round(max(0.0, min(1.0, vol)), 2)}

    try:
        original_volume = float(
            project.get("original_volume") if project.get("original_volume") is not None else 1.0
        )
    except (TypeError, ValueError):
        original_volume = 1.0
    original_volume = round(max(0.0, min(2.0, original_volume)), 2)

    title = " ".join(str(project.get("title") or "CapCut Edit").split())[:MAX_TITLE_LEN]
    return {
        "clips": clips,
        "texts": texts,
        "filter": filt,
        "transition": transition,
        "aspect": aspect,
        "blur_bg": bool(project.get("blur_bg")),
        "music": music,
        "mute_original": bool(project.get("mute_original")),
        "original_volume": original_volume,
        "normalize_audio": bool(project.get("normalize_audio")),
        "video_fade": bool(project.get("video_fade")),
        "audio_fade": bool(project.get("audio_fade")),
        "title": title or "CapCut Edit",
    }, None


def build_editor_text_filter(tf_path, text, out_w):
    """One FFmpeg drawtext filter string for an editor text layer (style-aware)."""
    font = pick_font(bold=text.get("bold", False) or text.get("style") in ("bold", "highlight")) or ""
    fontsize = max(12, int(round(float(text["size"]) * out_w / 1080.0)))
    color = "0x" + str(text.get("color") or "#ffffff").lstrip("#")
    style = text.get("style") or "subtle"
    if style not in EDITOR_TEXT_STYLES:
        style = "subtle"

    parts = [
        f"textfile='{escape_filter_path(tf_path)}'",
        "expansion=none",
        f"fontsize={fontsize}",
        f"x=(w-text_w)*{float(text['x']):.4f}",
        f"y=(h-text_h)*{float(text['y']):.4f}",
        f"enable='between(t,{float(text['start']):.3f},{float(text['end']):.3f})'",
    ]
    if style == "highlight":
        # Accent background pill with dark text
        parts += [
            "fontcolor=0x0b1024",
            "box=1", f"boxcolor={color}@0.95", "boxborderw=10",
            "shadowcolor=black@0.35", "shadowx=0", "shadowy=3",
        ]
    elif style == "glass":
        parts += [
            f"fontcolor={color}",
            "box=1", "boxcolor=black@0.36", "boxborderw=14",
            "shadowcolor=black@0.45", "shadowx=0", "shadowy=2",
        ]
    elif style == "bold":
        parts += [
            f"fontcolor={color}",
            "borderw=5", "bordercolor=black@0.85",
            "shadowcolor=black@0.55", "shadowx=0", "shadowy=4",
        ]
    elif style == "neon":
        parts += [
            f"fontcolor={color}",
            "borderw=2", f"bordercolor={color}@0.95",
            f"shadowcolor={color}@0.9", "shadowx=2", "shadowy=2",
        ]
    else:  # subtle
        parts += [
            f"fontcolor={color}",
            "shadowcolor=black@0.75", "shadowx=0", "shadowy=3",
        ]
    if font:
        parts.insert(2, f"fontfile='{escape_filter_path(font)}'")
    return "drawtext=" + ":".join(parts)


# ------------------- Online music search (iTunes / Apple Music previews) -------------------

def _music_json(url, timeout=12):
    req = urllib.request.Request(
        url, headers={"User-Agent": "Mozilla/5.0 (ReelMaker local editor)"}
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def _music_result(title, artist, artwork, preview, track_id=""):
    return {
        "title": str(title or "Unknown")[:120],
        "artist": str(artist or "")[:120],
        "artwork": str(artwork or ""),
        "preview_url": str(preview or ""),
        "track_id": str(track_id or ""),
    }


def _itunes_search_music(query, limit=12):
    params = urllib.parse.urlencode({
        "term": query, "media": "music", "entity": "song",
        "limit": max(1, min(25, int(limit))), "country": "in",
    })
    data = _music_json(f"https://itunes.apple.com/search?{params}")
    out = []
    for r in data.get("results", []):
        if r.get("kind") != "song":
            continue
        preview = r.get("previewUrl") or ""
        if not preview.startswith("https://"):
            continue
        artwork = (r.get("artworkUrl100") or "").replace("100x100bb", "200x200bb")
        out.append(_music_result(
            r.get("trackName"), r.get("artistName"), artwork, preview, r.get("trackId", "")
        ))
    return out


def _itunes_trending_music(limit=12):
    """India most-played songs feed → lookup previews in one batch request."""
    data = _music_json(
        f"https://rss.applemarketingtools.com/api/v2/in/music/most-played/{max(1, min(25, int(limit)))}/songs.json"
    )
    feed = data.get("feed") or {}
    entries = feed.get("results")
    if entries is None:
        entries = feed.get("entry") or []
    ids = []
    base = {}
    for e in entries:
        if not isinstance(e, dict):
            continue
        if "im:name" in e:  # legacy feed format fallback
            name = (e.get("im:name") or {}).get("label") or ""
            artist = (e.get("im:artist") or {}).get("label") or ""
            img_list = e.get("im:image") or []
            artwork = img_list[-1].get("label") if img_list else ""
            rid = str(e.get("id", {}).get("attributes", {}).get("im:id") or "")
        else:
            name = e.get("name") or ""
            artist = e.get("artistName") or ""
            artwork = e.get("artworkUrl100") or ""
            rid = str(e.get("id") or "")
        if not rid or not name:
            continue
        ids.append(rid)
        base[rid] = (name, artist, artwork)
    if not ids:
        return []
    look = _music_json(
        "https://itunes.apple.com/lookup?country=in&id=" + ",".join(ids[:25])
    )
    by_id = {}
    for r in look.get("results", []):
        if r.get("kind") != "song":
            continue
        preview = r.get("previewUrl") or ""
        if not preview.startswith("https://"):
            continue
        by_id[str(r.get("trackId"))] = r
    out = []
    for rid in ids:
        r = by_id.get(rid)
        if not r:
            continue
        name, artist, artwork = base[rid]
        artwork2 = (r.get("artworkUrl100") or artwork or "").replace("100x100bb", "200x200bb")
        out.append(_music_result(
            r.get("trackName") or name, r.get("artistName") or artist,
            artwork2, r.get("previewUrl"), rid,
        ))
    return out


def search_editor_music(query, limit=12):
    """Search trending / songs; cached in memory for 10 minutes."""
    q = " ".join(str(query or "").strip().split())[:80]
    key = (q or "trending").lower()
    now = time.time()
    with MUSIC_CACHE_LOCK:
        cached = MUSIC_CACHE.get(key)
        if cached and now - cached[0] < MUSIC_CACHE_TTL:
            return cached[1]

    result = []
    if not q or key in ("trending", "trending india", "top songs", "most played"):
        try:
            result = _itunes_trending_music(limit)
        except Exception:
            result = []
        if not result:
            try:
                result = _itunes_search_music("bollywood hits", limit)
            except Exception:
                result = []
    else:
        try:
            result = _itunes_search_music(q, limit)
        except Exception:
            result = []

    if result:
        with MUSIC_CACHE_LOCK:
            if len(MUSIC_CACHE) > 60:
                MUSIC_CACHE.clear()
            MUSIC_CACHE[key] = (now, result)
    return result


def _music_url_allowed(url):
    try:
        p = urllib.parse.urlparse(str(url or ""))
        if p.scheme != "https" or not p.hostname:
            return False
        host = p.hostname.lower()
        return any(host == h or host.endswith("." + h) for h in MUSIC_ALLOWED_HOSTS)
    except Exception:
        return False


def download_music_preview(url, title="", artist=""):
    """Download an iTunes preview clip into editor_assets/ (validated + size-capped)."""
    if not _music_url_allowed(url):
        raise Exception("Ye music link supported nahi hai (sirf iTunes preview links).")
    req = urllib.request.Request(
        url, headers={"User-Agent": "Mozilla/5.0 (ReelMaker local editor)"}
    )
    with urllib.request.urlopen(req, timeout=25) as resp:
        data = resp.read(MAX_MUSIC_PREVIEW_BYTES + 1)
    if not data or len(data) > MAX_MUSIC_PREVIEW_BYTES:
        raise Exception("Preview file bahut badi hai ya khali hai.")
    ext = os.path.splitext(urllib.parse.urlparse(url).path)[1].lower()
    if ext not in (".m4a", ".mp3", ".aac", ".mp4", ".wav", ".ogg"):
        ext = ".m4a"
    stored = f"music_{uuid.uuid4().hex[:8]}{ext}"
    dest = os.path.join(EDITOR_DIR, stored)
    with open(dest, "wb") as f:
        f.write(data)
    try:
        duration = get_video_duration(dest)
        if duration <= 0:
            raise Exception("Audio file valid nahi hai.")
    except Exception:
        try:
            os.remove(dest)
        except Exception:
            pass
        raise
    display = f"{title} - {artist}".strip(" -")[:80] or "Trending Audio"
    return {
        "asset": stored,
        "name": display,
        "kind": "audio",
        "duration": round(duration, 2),
        "width": 0,
        "height": 0,
        "url": f"/editor/asset/{stored}",
    }


def run_editor_job(job_id, project):
    """Render a CapCut-style editor project to a 1080p reel using FFmpeg."""
    tmp_out = None
    text_paths = []
    try:
        update_job(job_id, status="processing", progress=10,
                   message="Timeline taiyar ho raha hai...")

        out_w, out_h = EDITOR_ASPECTS[project["aspect"]]
        clips = project["clips"]
        clip_count = len(clips)

        # Transition duration (fade/slide/circle) — chhoti clips ke liye clamp.
        use_trans = project["transition"] != "none" and clip_count > 1
        trans_d = 0.0
        if use_trans:
            min_dur = min(c["duration"] for c in clips)
            trans_d = round(min(EDITOR_TRANSITION_SEC, min_dur * 0.4), 3)
            if trans_d < 0.05:
                use_trans = False
                trans_d = 0.0

        cmd = ["ffmpeg", "-y"]
        clip_infos = []
        for i, c in enumerate(clips):
            path = os.path.join(EDITOR_DIR, c["asset"])
            if c["kind"] == "image":
                cmd += ["-loop", "1", "-framerate", "30", "-t", f"{c['duration']:.3f}", "-i", path]
            else:
                cmd += ["-ss", f"{c['start']:.3f}", "-t", f"{c['duration']:.3f}", "-i", path]
            need_silence = (
                project["mute_original"]
                or c["kind"] != "video"
                or not _has_audio_stream(path)
            )
            clip_infos.append({
                "input_idx": i, "audio_idx": None,
                "dur": c["duration"], "need_silence": need_silence,
            })

        next_idx = clip_count
        for ci in clip_infos:
            if ci["need_silence"]:
                ci["audio_idx"] = next_idx
                cmd += ["-f", "lavfi", "-t", f"{ci['dur']:.3f}",
                        "-i", "anullsrc=r=48000:cl=stereo"]
                next_idx += 1
            else:
                ci["audio_idx"] = ci["input_idx"]

        music_idx = None
        if project.get("music"):
            music_path = os.path.join(EDITOR_DIR, project["music"]["asset"])
            cmd += ["-stream_loop", "-1", "-i", music_path]
            music_idx = next_idx
            next_idx += 1

        update_job(job_id, progress=25, message="Timeline compose ho rahi hai...")
        parts = []
        filt = EDITOR_FILTERS.get(project["filter"], "")
        tail = f",{filt}" if filt else ""
        for i, ci in enumerate(clip_infos):
            in_idx = ci["input_idx"]
            dur = ci["dur"]
            if project.get("blur_bg"):
                bgw = max(64, int(out_w) // 4)
                bgh = max(64, int(out_h) // 4)
                if bgw % 2:
                    bgw += 1
                if bgh % 2:
                    bgh += 1
                chain = (
                    f"[{in_idx}:v]fps=30,split=2[bg{i}][fg{i}];"
                    f"[bg{i}]scale={bgw}:{bgh}:force_original_aspect_ratio=increase,"
                    f"crop={bgw}:{bgh},gblur=sigma=5,scale={out_w}:{out_h}:flags=bilinear[bgb{i}];"
                    f"[fg{i}]scale={out_w}:{out_h}:force_original_aspect_ratio=decrease[fgc{i}];"
                    f"[bgb{i}][fgc{i}]overlay=(W-w)/2:(H-h)/2,setsar=1{tail},settb=AVTB,"
                    f"fps=30,trim=duration={dur:.3f},setpts=PTS-STARTPTS,format=yuv420p[v{i}]"
                )
            else:
                chain = (
                    f"[{in_idx}:v]fps=30,scale={out_w}:{out_h}:force_original_aspect_ratio=increase,"
                    f"crop={out_w}:{out_h},setsar=1{tail},settb=AVTB,"
                    f"trim=duration={dur:.3f},setpts=PTS-STARTPTS,format=yuv420p[v{i}]"
                )
            parts.append(chain)

            a_idx = ci["audio_idx"]
            if ci["need_silence"]:
                parts.append(
                    f"[{a_idx}:a]atrim=duration={dur:.3f},asetpts=PTS-STARTPTS[a{i}]"
                )
            else:
                parts.append(
                    f"[{a_idx}:a]aresample=48000,aformat=channel_layouts=stereo,"
                    f"atrim=duration={dur:.3f},asetpts=PTS-STARTPTS[a{i}]"
                )

        if clip_count == 1:
            parts.append("[v0]null[vbase0]")
            parts.append("[a0]anull[abase0]")
            total_dur = clip_infos[0]["dur"]
        elif use_trans:
            cur_v = "[v0]"
            cur_a = "[a0]"
            offset = clip_infos[0]["dur"] - trans_d
            trans_name = EDITOR_TRANSITIONS[project["transition"]]
            for i in range(1, clip_count):
                v_out = f"[vx{i}]"
                parts.append(
                    f"{cur_v}[v{i}]xfade=transition={trans_name}:"
                    f"duration={trans_d:.3f}:offset={max(0.0, offset):.3f}{v_out}"
                )
                cur_v = v_out
                a_out = f"[ax{i}]"
                parts.append(
                    f"{cur_a}[a{i}]acrossfade=d={trans_d:.3f}:c1=tri:c2=tri{a_out}"
                )
                cur_a = a_out
                offset += clip_infos[i]["dur"] - trans_d
            parts.append(f"{cur_v}null[vbase0]")
            parts.append(f"{cur_a}anull[abase0]")
            total_dur = sum(ci["dur"] for ci in clip_infos) - trans_d * (clip_count - 1)
        else:
            v_inputs = "".join(f"[v{i}]" for i in range(clip_count))
            a_inputs = "".join(f"[a{i}]" for i in range(clip_count))
            parts.append(f"{v_inputs}concat=n={clip_count}:v=1:a=0[vbase0]")
            parts.append(f"{a_inputs}concat=n={clip_count}:v=0:a=1[abase0]")
            total_dur = sum(ci["dur"] for ci in clip_infos)
        total_dur = max(0.3, round(total_dur, 3))

        # Video fade in/out (before text overlays so text stays crisp)
        if project.get("video_fade"):
            vf_out = max(0.0, total_dur - 0.5)
            parts.append(
                f"[vbase0]fade=t=in:st=0:d=0.4,fade=t=out:st={vf_out:.3f}:d=0.5[vbase]"
            )
        else:
            parts.append("[vbase0]null[vbase]")

        # Original audio loudness: auto level (dynaudnorm) + user volume %
        orig_vol = float(project.get("original_volume", 1.0))
        a_chain = []
        if project.get("normalize_audio"):
            a_chain.append("dynaudnorm=f=250:g=15")
        if abs(orig_vol - 1.0) > 0.001:
            a_chain.append(f"volume={orig_vol:.2f}")
        if a_chain:
            parts.append(f"[abase0]{','.join(a_chain)}[abase]")
        else:
            parts.append("[abase0]anull[abase]")

        if music_idx is not None:
            vol = project["music"]["volume"]
            parts.append(
                f"[{music_idx}:a]aresample=48000,aformat=channel_layouts=stereo,"
                f"volume={vol:.2f},atrim=duration={total_dur:.3f},"
                "asetpts=PTS-STARTPTS[bgm]"
            )
            parts.append(
                f"[abase][bgm]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,"
                f"atrim=duration={total_dur:.3f}[amix0]"
            )
        else:
            parts.append("[abase]anull[amix0]")

        if project.get("audio_fade"):
            af_out = max(0.0, total_dur - 0.7)
            parts.append(
                f"[amix0]afade=t=in:st=0:d=0.5,afade=t=out:st={af_out:.3f}:d=0.7[aout]"
            )
        else:
            parts.append("[amix0]anull[aout]")

        draw_filters = []
        for k, t in enumerate(project["texts"]):
            fd, tp = tempfile.mkstemp(prefix=f"rm_edtxt_{k}_", suffix=".txt")
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(t["text"])
            text_paths.append(tp)
            draw_filters.append(build_editor_text_filter(tp, t, out_w))
        if draw_filters:
            parts.append("[vbase]" + ",".join(draw_filters) + "[vout]")
        else:
            parts.append("[vbase]null[vout]")

        out_name = f"{job_id}_edit.mp4"
        output_path = os.path.join(REEL_FOLDER, out_name)
        tmp_out = f"{output_path}.tmp.mp4"
        cmd += [
            "-filter_complex", ";".join(parts),
            "-map", "[vout]", "-map", "[aout]",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k",
            "-movflags", "+faststart", "-t", f"{total_dur:.3f}", tmp_out,
        ]

        update_job(job_id, progress=35, message="Video render ho rahi hai (FFmpeg)...")
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=1800)
        if proc.returncode != 0:
            raise Exception(f"FFmpeg error: {proc.stderr[-400:]}")
        if not os.path.exists(tmp_out) or os.path.getsize(tmp_out) < MIN_VALID_BYTES:
            raise Exception("Export file valid nahi bani")
        os.replace(tmp_out, output_path)
        tmp_out = None

        set_reel_meta(out_name, {
            "title": project["title"], "duration": total_dur, "start": 0.0,
            "mode": "editor", "job_id": job_id,
        })
        try:
            record_editor_history(job_id, out_name, project, total_dur)
        except Exception as hist_err:
            print(f"[editor] history save failed: {hist_err}")
        reel = {
            "file": out_name, "index": 1, "title": project["title"],
            "start": 0.0, "duration": total_dur,
            "preview_url": f"/preview/{out_name}",
            "download_url": f"/reels/{out_name}",
            "url": f"/preview/{out_name}",
        }
        update_job(job_id, status="done", progress=100, output_file=out_name,
                   reels=[reel], message="Edit taiyar hai!")
    except Exception as e:
        if tmp_out and os.path.exists(tmp_out):
            try:
                os.remove(tmp_out)
            except Exception:
                pass
        update_job(job_id, status="error", error=str(e), message=f"Error: {e}")
    finally:
        for tf in text_paths:
            try:
                if tf and os.path.exists(tf):
                    os.remove(tf)
            except Exception:
                pass


def _detect_silence_trim(path, start, duration, noise_db=-35, min_silence=0.4, max_trim=2.5):
    """Detect leading/trailing silence inside a clip using ffmpeg silencedetect.
    Returns (new_start, new_duration, trimmed_seconds); falls back to (start, duration, 0).
    """
    try:
        cmd = [
            "ffmpeg", "-hide_banner", "-v", "info",
            "-ss", f"{float(start):.3f}", "-t", f"{float(duration):.3f}", "-i", path,
            "-vn", "-af", f"silencedetect=n={noise_db}dB:d={min_silence}",
            "-f", "null", "-",
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=25)
        text = proc.stderr or ""
    except Exception:
        return start, duration, 0.0
    starts = [float(m) for m in re.findall(r"silence_start:\s*(-?[0-9.]+)", text)]
    ends = [float(m) for m in re.findall(r"silence_end:\s*([0-9.]+)", text)]
    lead = 0.0
    trail = 0.0
    if starts and starts[0] <= 0.35 and ends:
        lead = min(max_trim, max(0.0, ends[0] - 0.15))
    if starts:
        last_start = starts[-1]
        trailing_silence = (
            len(ends) < len(starts)
            or (ends and ends[-1] >= duration - 0.35)
            or (last_start >= duration - 0.35)
        )
        if trailing_silence:
            trail = min(max_trim, max(0.0, duration - last_start - 0.15))
    if lead + trail < 0.4:
        return start, duration, 0.0
    new_dur = duration - lead - trail
    if new_dur < 0.5:
        return start, duration, 0.0
    return round(start + lead, 3), round(new_dur, 3), round(lead + trail, 2)


def _auto_title_from_project(proj):
    title = " ".join(str(proj.get("title") or "").split())
    if title and title != "CapCut Edit":
        return title
    clips = proj.get("clips") or []
    if clips:
        derived = _editor_asset_display_name(clips[0].get("asset") or "")
        if derived and derived != clips[0].get("asset"):
            return derived[:MAX_TITLE_LEN]
    return "My Reel"


def auto_edit_project(project, watermark=None, add_music=True):
    """Apply 12 automatic advanced edits to a normalized editor project.

    Returns (project, steps, music_meta). Never raises for network/silence issues.
    """
    proj = json.loads(json.dumps(project))
    steps = []
    clips = proj.get("clips") or []
    if not clips:
        return proj, ["❌ Timeline khali hai — pehle clip add karo"], None

    # 1. Vertical 9:16 aspect (Reels/Shorts ready)
    proj["aspect"] = "9:16"
    steps.append("📱 9:16 vertical aspect set")

    # 2. Blur background for non-vertical clips
    proj["blur_bg"] = True
    steps.append("🌫️ Blur background ON")

    # 3. Auto color grade + sharpness
    proj["filter"] = "auto"
    steps.append("🎨 Auto color enhance + sharpness filter")

    # 4. Fade transition between clips
    if len(clips) > 1:
        proj["transition"] = "fade"
        steps.append(f"✨ Fade transitions ON ({len(clips)} clips ke beech)")
    else:
        steps.append("✨ Transition skip (single clip — 2+ clips par lagta hai)")

    # 5. Auto silence trim (leading/trailing silence)
    trimmed_total = 0.0
    for c in clips:
        if c.get("kind") != "video":
            continue
        path = _editor_asset_path(c.get("asset"))
        if not path or not _has_audio_stream(path):
            continue
        ns, nd, cut = _detect_silence_trim(path, float(c.get("start") or 0), float(c.get("duration") or 0))
        if cut > 0:
            c["start"], c["duration"] = ns, nd
            trimmed_total += cut
    if trimmed_total > 0:
        steps.append(f"✂️ Silence auto-trim — shuru/ant ki khamosh awaaz hatai ({trimmed_total:.1f}s)")
    else:
        steps.append("✂️ Silence trim skip (khamosh edges nahi mile)")

    total = max(0.3, round(sum(float(c.get("duration") or 0) for c in clips), 3))

    # 6. Auto volume leveling
    proj["normalize_audio"] = True
    steps.append("🔊 Auto volume level (normalize) ON")

    # 7. Balanced volumes
    proj["original_volume"] = 1.0
    if proj.get("music"):
        proj["music"]["volume"] = 0.22
    steps.append("🎚️ Volume balance — original 100%" + (", music 22%" if proj.get("music") else ""))

    # 8. Auto trending music (if none already)
    music_meta = None
    if proj.get("music"):
        steps.append("🎵 Music pehle se hai — volume 22% set")
    elif add_music:
        try:
            results = search_editor_music("trending", 1)
            if results:
                r0 = results[0]
                music_meta = download_music_preview(
                    r0.get("preview_url"), r0.get("title"), r0.get("artist")
                )
                proj["music"] = {"asset": music_meta["asset"], "volume": 0.22}
                steps.append(f"🎵 Auto trending music add: {(r0.get('title') or 'Trending')[:40]}")
            else:
                steps.append("🎵 Auto music skip (trending list nahi mili)")
        except Exception:
            steps.append("🎵 Auto music skip (internet/preview nahi mila)")
    else:
        steps.append("🎵 Auto music skip (off)")

    # 9. Video + audio fade in/out
    proj["video_fade"] = True
    proj["audio_fade"] = True
    steps.append("🌅 Fade in/out ON (video + audio)")

    # 10. Auto title overlay
    texts = proj.setdefault("texts", [])
    title = _auto_title_from_project(proj)
    if title and title != "CapCut Edit":
        proj["title"] = title
    has_title = any((t.get("text") or "").strip().lower() == title.lower() for t in texts)
    if not has_title and len(texts) < MAX_EDITOR_TEXTS:
        texts.append({
            "text": title[:80], "start": 0.0, "end": total, "size": 56,
            "x": 0.5, "y": 0.10, "color": "#ffffff", "bold": True, "style": "bold",
        })
        steps.append(f"🏷️ Auto title overlay: {title[:40]}")
    else:
        steps.append("🏷️ Auto title skip (title/text pehle se hai)")

    # 11. Auto watermark / handle (saved watermark from browser)
    wm = " ".join(str(watermark or "").split())[:40]
    if wm:
        has_wm = any((t.get("text") or "").strip().lower() == wm.lower() for t in texts)
        if not has_wm and len(texts) < MAX_EDITOR_TEXTS:
            texts.append({
                "text": wm, "start": 0.0, "end": total, "size": 30,
                "x": 0.07, "y": 0.06, "color": "#ffffff", "bold": False, "style": "glass",
            })
            steps.append(f"💧 Watermark/handle overlay: {wm}")
        else:
            steps.append("💧 Watermark skip (pehle se hai)")
    else:
        steps.append("💧 Watermark skip (koi handle saved nahi)")

    # 12. Final export + history save (client triggers export)
    steps.append("⬆️ 1080p auto export + History save")

    norm, err = normalize_editor_project(proj)
    if err:
        return proj, steps, music_meta
    return norm, steps, music_meta


# ------------------- Audio analysis for auto highlights -------------------

def analyze_audio_energy(input_path, frame_seconds=0.5, sample_rate=8000):
    """Decode audio to mono 16-bit PCM and return (rms_per_frame, frame_seconds)."""
    frame_bytes = int(sample_rate * frame_seconds) * 2
    cmd = [
        "ffmpeg", "-v", "error", "-i", input_path,
        "-vn", "-ac", "1", "-ar", str(sample_rate),
        "-f", "s16le", "-",
    ]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    energies = []
    try:
        while True:
            chunk = proc.stdout.read(frame_bytes)
            if not chunk:
                break
            usable = len(chunk) - (len(chunk) % 2)
            if usable <= 0:
                break
            arr = array.array("h")
            arr.frombytes(chunk[:usable])
            if sys.byteorder == "big":
                arr.byteswap()
            n = len(arr)
            if n == 0:
                break
            total = sum(v * v for v in arr)
            rms = math.sqrt(total / n) / 32768.0
            energies.append(rms)
    finally:
        try:
            if proc.stdout:
                proc.stdout.close()
        finally:
            proc.wait()
    return energies, frame_seconds


def _evenly_spaced_clips(total_duration, clip_len, num_clips):
    """Fallback clip picker when audio track is missing or silent."""
    if total_duration <= 0:
        return [(0.0, 1.0)]
    actual_len = min(clip_len, total_duration)
    max_possible = max(1, int(total_duration // max(3.0, actual_len)))
    count = min(num_clips, max_possible)
    if count <= 1:
        return [(0.0, round(actual_len, 2))]
    usable_span = max(0.0, total_duration - actual_len)
    step = usable_span / (count - 1) if count > 1 else 0.0
    return [(round(i * step, 2), round(actual_len, 2)) for i in range(count)]


def build_auto_clips(total_duration, num_clips, energies=None, frame_sec=0.5):
    """Split the FULL video into num_clips equal parts (no fixed 60s/120s cap).

    Each short ki length = video length / number of shorts, so poori video cover hoti
    hai. Audio energy ho to cut points ±3s ke andar sabse quiet frame par snap hote hain.
    Returns list of (start_seconds, duration_seconds).
    """
    try:
        total = float(total_duration)
    except (TypeError, ValueError):
        total = 0.0
    if total <= 0:
        return [(0.0, 1.0)]
    try:
        wanted = int(num_clips)
    except (TypeError, ValueError):
        wanted = 3
    wanted = max(1, min(MAX_CLIPS, wanted))
    # Itni chhoti video ko itne hisson mein mat todo ki har part 8s se kam ho jaye.
    count = max(1, min(wanted, int(total // AUTO_MIN_CLIP_SEC)))
    if count <= 1:
        return [(0.0, round(total, 2))]

    bounds = [total * i / count for i in range(count + 1)]
    energies = energies or []
    if energies and frame_sec and frame_sec > 0:
        n = len(energies)
        seg = total / count
        snap = min(3.0, seg * 0.2)
        for i in range(1, count):
            lo = max(bounds[i - 1] + AUTO_MIN_CLIP_SEC, bounds[i] - snap)
            hi = min(bounds[i + 1] - AUTO_MIN_CLIP_SEC, bounds[i] + snap)
            if lo > hi:
                continue
            k_lo = max(0, int(lo / frame_sec))
            k_hi = min(n - 1, int(hi / frame_sec))
            best_k = None
            best_e = None
            for k in range(k_lo, k_hi + 1):
                if best_e is None or energies[k] < best_e:
                    best_e = energies[k]
                    best_k = k
            if best_k is not None:
                t = best_k * frame_sec
                bounds[i] = min(
                    max(t, bounds[i - 1] + AUTO_MIN_CLIP_SEC),
                    bounds[i + 1] - AUTO_MIN_CLIP_SEC,
                )

    clips = []
    for i in range(count):
        start = round(bounds[i], 2)
        end = round(bounds[i + 1], 2)
        if end > start:
            clips.append((start, round(end - start, 2)))
    return clips or [(0.0, round(total, 2))]


def find_highlights(energies, frame_sec, total_duration, clip_len, num_clips):
    """
    Pick num_clips non-overlapping windows of ~clip_len seconds with highest
    speech energy + dynamics, avoiding silence, intros and outros.
    Returns list of (start_seconds, duration_seconds).
    """
    n = len(energies)
    if n == 0 or total_duration <= 0:
        return _evenly_spaced_clips(total_duration, clip_len, num_clips)

    win = max(1, int(round(clip_len / frame_sec)))
    if n <= win + 4:
        return [(0.0, round(min(total_duration, clip_len), 2))]

    max_e = max(energies) or 0.0
    if max_e <= 1e-5:
        return _evenly_spaced_clips(total_duration, clip_len, num_clips)

    sil_thresh = max_e * 0.02
    logs = [math.log(e + 1e-4) for e in energies]

    pre = [0.0] * (n + 1)
    pre2 = [0.0] * (n + 1)
    for i, v in enumerate(logs):
        pre[i + 1] = pre[i] + v
        pre2[i + 1] = pre2[i] + v * v

    margin_frames = int(min(8.0, max(2.0, total_duration * 0.02)) / frame_sec)
    latest_start = n - win
    start_lo = min(margin_frames, max(0, latest_start))
    start_hi = max(start_lo, latest_start - margin_frames)

    step = max(1, int(round(2.0 / frame_sec)))
    candidates = []
    for s in range(start_lo, start_hi + 1, step):
        e = min(n, s + win)
        L = e - s
        if L <= 0:
            continue
        mean = (pre[e] - pre[s]) / L
        var = max(0.0, (pre2[e] - pre2[s]) / L - mean * mean)
        std = math.sqrt(var)
        sil = sum(1 for k in range(s, e) if energies[k] < sil_thresh) / L
        score = mean + 0.6 * std - 2.0 * sil
        candidates.append((score, s, e))

    candidates.sort(key=lambda x: x[0], reverse=True)

    gap = max(1, int(round(1.0 / frame_sec)))
    chosen = []
    for score, s, e in candidates:
        if len(chosen) >= num_clips:
            break
        conflict = any(not (e + gap <= cs or s >= ce + gap) for _, cs, ce in chosen)
        if not conflict:
            chosen.append((score, s, e))

    if not chosen:
        chosen = [(0.0, start_lo, min(n, start_lo + win))]

    chosen.sort(key=lambda x: x[1])
    radius = max(1, int(round(1.0 / frame_sec)))
    refined = []
    prev_end = 0
    for score, s, e in chosen:
        lo = max(prev_end + gap, s - radius)
        hi = min(n - 1, s + radius)
        s2 = min(range(lo, hi + 1), key=lambda k: energies[k]) if hi >= lo else s
        e_lo = max(s2 + 1, e - radius)
        e_hi = min(n - 1, e + radius)
        e2 = min(range(e_lo, e_hi + 1), key=lambda k: energies[k]) + 1 if e_hi >= e_lo else e
        if e2 - s2 < win - radius:
            e2 = min(n, s2 + win)
        prev_end = e2
        refined.append((s2, e2))

    clips = []
    for s, e in refined:
        start_sec = s * frame_sec
        dur_sec = min((e - s) * frame_sec, total_duration - start_sec)
        if dur_sec >= 3:
            clips.append((round(start_sec, 2), round(dur_sec, 2)))

    if not clips:
        clips = _evenly_spaced_clips(total_duration, clip_len, num_clips)
    return clips


# ------------------- Download from URL -------------------

def looks_like_direct_video_url(url):
    try:
        parsed = urllib.parse.urlparse(url)
        ext = os.path.splitext(parsed.path)[1].lower().lstrip(".")
        return ext in ALLOWED_EXTENSIONS
    except Exception:
        return False


def _cleanup_prefix(prefix):
    for f in glob.glob(glob.escape(prefix) + "*"):
        try:
            if os.path.isfile(f):
                os.remove(f)
        except Exception:
            pass


def download_from_url(url, base_noext, max_height=480):
    """
    Download video from a URL.
    - yt-dlp for YouTube / social sites (uses node JS runtime if available)
    - urllib fallback for direct video file links
    Returns (filepath, title).
    """
    title = ""
    try:
        import yt_dlp
        ydl_opts = {
            "outtmpl": base_noext + ".%(ext)s",
            "format": (
                f"bv*[height<={max_height}][ext=mp4]+ba[ext=m4a]/"
                f"bv*[height<={max_height}]+ba/"
                f"b[height<={max_height}]/b"
            ),
            "merge_output_format": "mp4",
            "quiet": True,
            "no_warnings": True,
            "noplaylist": True,
            "js_runtimes": {"node": {}},
            "retries": 2,
            "socket_timeout": 30,
        }
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
            if info.get("_type") == "playlist" and info.get("entries"):
                info = info["entries"][0]
            title = info.get("title") or ""
            ydl.download([url])

        files = [
            f for f in glob.glob(glob.escape(base_noext) + ".*")
            if not f.endswith((".part", ".ytdl"))
        ]
        if files:
            files.sort(key=lambda f: (not f.endswith(".mp4"), -os.path.getsize(f)))
            if os.path.getsize(files[0]) > MIN_VALID_BYTES:
                return files[0], title
    except Exception as e:
        print(f"[download] yt-dlp failed: {e}")

    if not looks_like_direct_video_url(url):
        raise Exception(
            "Link se video download nahi ho paya. YouTube link check karo "
            "ya direct .mp4 link daalo."
        )

    out = base_noext + _ext_from_url(url)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        total_bytes = 0
        max_bytes = MAX_FILE_SIZE_MB * 1024 * 1024
        with urllib.request.urlopen(req, timeout=120) as response:
            ctype = (response.headers.get("Content-Type") or "").lower()
            if ctype and not ctype.startswith(("video/", "audio/", "application/octet-stream")):
                raise Exception("Ye link video file nahi de raha")
            with open(out, "wb") as f:
                while True:
                    chunk = response.read(65536)
                    if not chunk:
                        break
                    total_bytes += len(chunk)
                    if total_bytes > max_bytes:
                        raise Exception(f"Video {MAX_FILE_SIZE_MB} MB limit se bada hai")
                    f.write(chunk)
        if os.path.exists(out) and os.path.getsize(out) > MIN_VALID_BYTES:
            return out, ""
    except Exception as e:
        if os.path.exists(out):
            try:
                os.remove(out)
            except Exception:
                pass
        raise Exception(f"Direct download fail: {e}")

    raise Exception("Video download nahi ho paya")


def _ext_from_url(url):
    parsed = urllib.parse.urlparse(url)
    ext = os.path.splitext(parsed.path)[1].lower()
    if ext.lstrip(".") in ALLOWED_EXTENSIONS:
        return ext
    return ".mp4"


# ------------------- Main job processing -------------------

def run_job(job_id, source_path, source_title, mode, title, duration_str,
            start_time_str, clip_len_str, num_clips_str, add_blur, watermark="",
            range_start_str="", range_end_str="", remove_wm=False, wm_coords=None,
            remove_audio=False, deep_clean=True):
    """Process a downloaded/uploaded video into reels (auto, single, or time range)."""
    try:
        update_job(job_id, status="processing", progress=15,
                   message="Video analyze ho raha hai...")

        total_duration = get_video_duration(source_path)
        if total_duration <= 0:
            raise Exception("Video duration read nahi ho rahi (file valid video hai?)")

        wm_note = ""
        if remove_wm and not wm_coords:
            update_job(job_id, progress=18,
                       message="Watermark/logo automatic detect ho raha hai (frame analysis)...")
            detected = _detect_watermark_items(source_path, deep_clean=deep_clean)
            if detected:
                wm_coords = detected
            else:
                wm_note = " (⚠️ Watermark auto-detect nahi hua — video bina watermark-removal ke ban gaya)"

        if mode == "auto":
            # Short ki length video ke hisaab se automatic: poori video barabar
            # hisson mein divide hoti hai (koi fixed 60s/120s cut nahi).
            try:
                num_clips = int(num_clips_str)
            except (TypeError, ValueError):
                num_clips = 3
            num_clips = max(1, min(MAX_CLIPS, num_clips))

            update_job(job_id, progress=22,
                       message="Video ke hisaab se shorts taiyar ho rahe hain (audio analysis)...")
            energies, frame_sec = analyze_audio_energy(source_path)
            clips = build_auto_clips(total_duration, num_clips, energies, frame_sec)
        elif mode == "range":
            range_start = parse_time_input(range_start_str)
            range_end = parse_time_input(range_end_str)
            if range_start is None or range_end is None:
                raise Exception(
                    "Time range format galat hai — minute (29) ya mm:ss (29:30) mein likho."
                )
            if range_end <= range_start:
                raise Exception("End time, Start time se bada hona chahiye.")
            if range_start >= total_duration - 0.5:
                raise Exception(
                    f"Start time video ki length ({int(total_duration)}s) se aage hai."
                )
            range_end = min(range_end, total_duration)
            try:
                range_clip_len = float(clip_len_str)
            except (TypeError, ValueError):
                range_clip_len = 60.0
            clips = build_range_clips(range_start, range_end, range_clip_len)
        else:
            try:
                start_val = float(start_time_str) if start_time_str else 0.0
            except (TypeError, ValueError):
                start_val = 0.0
            start_val = max(0.0, start_val)
            if start_val >= total_duration - 1.0:
                start_val = 0.0

            remaining = max(1.0, total_duration - start_val)
            try:
                dur_val = float(duration_str) if duration_str else 0.0
            except (TypeError, ValueError):
                dur_val = 0.0
            if dur_val > 0:
                clip_dur = min(dur_val, MAX_SINGLE_SEC, remaining)
            else:
                clip_dur = min(remaining, MAX_SINGLE_SEC)
            clips = [(round(start_val, 2), round(clip_dur, 2))]

        base_title = " ".join((title or "").split())[:MAX_TITLE_LEN]
        overlay_title = base_title or " ".join((source_title or "").split())[:MAX_TITLE_LEN]

        total_clips = len(clips)
        reels = []
        kind = "Cut" if mode == "range" else "Short"
        for idx, (start, dur) in enumerate(clips):
            progress = 30 + int(65 * idx / max(1, total_clips))
            update_job(
                job_id, progress=progress,
                message=f"{kind} {idx + 1}/{total_clips} ban raha hai (ffmpeg)..."
                if total_clips > 1 else "Reel ban raha hai (ffmpeg)..."
            )
            if mode == "auto":
                out_name = f"{job_id}_short{idx + 1}.mp4"
            elif mode == "range":
                out_name = f"{job_id}_cut{idx + 1}.mp4"
            else:
                out_name = f"{job_id}_reel.mp4"
            out_path = os.path.join(REEL_FOLDER, out_name)

            clip_title = overlay_title
            if clip_title and total_clips > 1:
                clip_title = f"{clip_title[:45].rstrip()} #{idx + 1}"

            run_ffmpeg_reel(source_path, out_path, start, dur, clip_title, add_blur, watermark,
                            remove_wm, wm_coords, remove_audio)

            display_name = clip_title or (f"Short #{idx + 1}" if mode == "auto" else "Single Reel")
            set_reel_meta(out_name, {
                "title": display_name,
                "duration": round(dur, 1),
                "start": round(start, 1),
                "mode": mode,
                "job_id": job_id,
                "watermark": watermark,
            })

            reel = {
                "file": out_name,
                "title": display_name,
                "url": f"/preview/{out_name}",
                "download_url": f"/reels/{out_name}",
                "start": start,
                "duration": dur,
                "index": idx + 1,
            }
            reels.append(reel)
            update_job(job_id, reels=list(reels))

        if not reels:
            raise Exception("Koi reel generate nahi hui")

        if len(reels) > 1:
            if mode == "range":
                done_msg = f"{len(reels)} cut reels taiyar hain!"
            else:
                done_msg = f"{len(reels)} shorts taiyar hain!"
        else:
            done_msg = "Reel taiyar hai!"
        if wm_note:
            done_msg += wm_note
        update_job(
            job_id, status="done", progress=100, message=done_msg,
            reels=reels, output_file=reels[0]["file"],
        )

    except Exception as e:
        update_job(job_id, status="error", message=str(e), error=str(e))
    finally:
        try:
            if source_path and os.path.exists(source_path):
                os.remove(source_path)
        except Exception:
            pass


def start_url_job(job_id, url, mode, title, duration, start_time, clip_len, num_clips, add_blur, watermark="",
                  range_start="", range_end="", remove_wm=False, wm_coords=None, remove_audio=False,
                  deep_clean=True):
    base = os.path.join(UPLOAD_FOLDER, f"{job_id}_src")
    source_path = None
    try:
        update_job(job_id, status="processing", progress=5,
                   message="Video download ho raha hai (YouTube/link)...")
        source_path, video_title = download_from_url(url, base)
        update_job(job_id, progress=15,
                   message="Download complete! Ab process ho raha hai...")
        run_job(job_id, source_path, video_title, mode, title, duration,
                start_time, clip_len, num_clips, add_blur, watermark,
                range_start, range_end, remove_wm, wm_coords, remove_audio, deep_clean)
    except Exception as e:
        update_job(job_id, status="error", message=str(e), error=str(e))
    finally:
        _cleanup_prefix(base)


# ------------------- Gallery -------------------

def _fallback_display_name(fname):
    stem = fname.rsplit(".", 1)[0]
    if "_short" in stem:
        parts = stem.split("_short", 1)
        return f"Short #{parts[1]} ({parts[0][:6]})"
    if stem.endswith("_reel"):
        return f"Reel ({stem[:-5][:6]})"
    if "_cut" in stem:
        parts = stem.split("_cut", 1)
        return f"Cut #{parts[1]} ({parts[0][:6]})"
    return stem


def load_toolkit():
    """Load curated GitHub toolkit repos (read-only data file)."""
    try:
        with open(TOOLKIT_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        repos = data.get("repos") if isinstance(data, dict) else data
        if not isinstance(repos, list):
            return []
        out = []
        for repo in repos:
            if not isinstance(repo, dict):
                continue
            url = str(repo.get("url") or "").strip()
            name = str(repo.get("name") or "").strip()
            if not name or not url.startswith("https://github.com/"):
                continue
            out.append({
                "id": str(repo.get("id") or name.lower()),
                "name": name,
                "url": url,
                "category": str(repo.get("category") or "Other"),
                "description": str(repo.get("description") or ""),
                "reel_use": str(repo.get("reel_use") or ""),
            })
        return out
    except (OSError, ValueError, TypeError):
        return []


def list_reels():
    reels = []
    if not os.path.isdir(REEL_FOLDER):
        return reels
    files = []
    for fname in os.listdir(REEL_FOLDER):
        if fname.endswith(".tmp.mp4") or ".tmp." in fname:
            continue
        fpath = os.path.join(REEL_FOLDER, fname)
        if not os.path.isfile(fpath):
            continue
        ext = fname.rsplit(".", 1)[-1].lower() if "." in fname else ""
        if ext not in ALLOWED_EXTENSIONS:
            continue
        stat = os.stat(fpath)
        if stat.st_size < MIN_VALID_BYTES:
            continue
        files.append((stat.st_mtime, stat.st_size, fname))
    files.sort(reverse=True)
    with META_LOCK:
        meta_copy = dict(REEL_META)
    for mtime, size_bytes, fname in files:
        meta = meta_copy.get(fname) or {}
        reels.append({
            "name": fname,
            "display_name": meta.get("title") or _fallback_display_name(fname),
            "duration": meta.get("duration"),
            "start": meta.get("start"),
            "size_mb": round(size_bytes / (1024 * 1024), 2),
            "size_bytes": size_bytes,
            "mtime": int(mtime),
            "created": datetime.fromtimestamp(mtime).strftime("%d %b %Y, %I:%M %p"),
            "preview_url": url_for("preview_reel", filename=fname),
            "download_url": url_for("download_reel", filename=fname),
        })
    return reels


def _resolve_reel_path(filename):
    safe = os.path.basename(filename or "")
    if not safe or safe != filename or not allowed_file(safe):
        return None, None
    fpath = os.path.join(REEL_FOLDER, safe)
    if not os.path.isfile(fpath) or os.path.getsize(fpath) < MIN_VALID_BYTES:
        return None, None
    return safe, fpath


def _send_zip_of_reels(filenames, download_name):
    """Build a ZIP from validated reel filenames and stream it with auto-cleanup.
    Returns (response, added_count); response is None when nothing valid was added.
    """
    fd, zip_path = tempfile.mkstemp(prefix="reels_zip_", suffix=".zip")
    os.close(fd)
    added = 0
    try:
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_STORED) as zf:
            seen = set()
            for name in filenames:
                safe, fpath = _resolve_reel_path(name)
                if fpath and safe not in seen:
                    zf.write(fpath, arcname=safe)
                    seen.add(safe)
                    added += 1
        if added == 0:
            os.remove(zip_path)
            return None, 0
    except Exception:
        if os.path.exists(zip_path):
            os.remove(zip_path)
        raise

    @after_this_request
    def _cleanup(response):
        try:
            if os.path.exists(zip_path):
                os.remove(zip_path)
        except Exception:
            pass
        return response

    resp = send_file(
        zip_path, mimetype="application/zip", as_attachment=True,
        download_name=download_name,
    )
    return resp, added


# ------------------- Error handlers -------------------

@app.errorhandler(404)
def handle_404(e):
    if wants_json_response():
        return jsonify({"error": "Resource nahi mila"}), 404
    return render_template(
        "error.html", code=404,
        heading="Page nahi mila",
        message="Jo page ya reel aap dhoondh rahe hain wo exist nahi karta ya delete ho chuka hai."
    ), 404


@app.errorhandler(413)
def handle_413(e):
    msg = f"File size {MAX_FILE_SIZE_MB} MB limit se badi hai."
    if wants_json_response():
        return jsonify({"error": msg}), 413
    return render_template("error.html", code=413, heading="File bahut badi hai", message=msg), 413


@app.errorhandler(500)
def handle_500(e):
    if wants_json_response():
        return jsonify({"error": "Server error aaya, please dobara try karein."}), 500
    return render_template(
        "error.html", code=500,
        heading="Server Error",
        message="Kuch unexpected problem aa gayi. Thodi der baad dobara try karein."
    ), 500


# ------------------- Routes -------------------

# ------------------- CapCut-style Editor routes -------------------

@app.route("/editor")
def editor():
    return render_template("editor.html", max_mb=MAX_FILE_SIZE_MB)


@app.route("/editor/upload", methods=["POST"])
def editor_upload():
    """Upload media (video / audio / image) for the editor and return metadata."""
    file = request.files.get("file")
    if not file or not file.filename:
        return jsonify({"error": "File select karo."}), 400
    original = file.filename
    safe = secure_filename(original)
    if not safe or "." not in safe:
        return jsonify({"error": "File ka naam ya format galat hai."}), 400
    ext = safe.rsplit(".", 1)[-1].lower()
    kind = editor_asset_kind("x." + ext)
    if not kind:
        return jsonify({"error": "Ye format support nahi hai (video, audio ya image daalo)."}), 400

    stem = safe.rsplit(".", 1)[0][:60] or "media"
    stored = f"{uuid.uuid4().hex[:8]}_{stem}.{ext}"
    dest = os.path.join(EDITOR_DIR, stored)
    file.save(dest)
    try:
        if os.path.getsize(dest) < MIN_VALID_BYTES:
            raise Exception("File khali ya bahut chhoti hai.")
        duration = 0.0
        if kind in ("video", "audio"):
            duration = get_video_duration(dest)
            if duration <= 0:
                raise Exception("Media ki duration read nahi ho rahi (file valid hai?)")
        width, height = (0, 0)
        if kind == "video":
            width, height = get_video_dimensions(dest)
    except Exception as e:
        try:
            os.remove(dest)
        except Exception:
            pass
        return jsonify({"error": str(e)}), 400

    return jsonify({
        "asset": stored,
        "name": original,
        "kind": kind,
        "duration": round(duration, 2),
        "width": width,
        "height": height,
        "url": url_for("editor_asset", filename=stored),
    })


@app.route("/editor/asset/<path:filename>")
def editor_asset(filename):
    path = _editor_asset_path(filename)
    if not path:
        return "Asset nahi mila", 404
    return send_file(path, conditional=True)


@app.route("/editor/music/search")
def editor_music_search():
    """Online song search — trending India or keyword (iTunes 30s previews, free)."""
    q = request.args.get("q", "")
    limit = request.args.get("limit", "12")
    try:
        limit_n = max(1, min(25, int(limit)))
    except (TypeError, ValueError):
        limit_n = 12
    try:
        results = search_editor_music(q, limit_n)
    except Exception as e:
        return jsonify({"error": f"Music search fail: {e}", "results": []}), 502
    return jsonify({"query": q or "trending", "results": results})


@app.route("/editor/music/add", methods=["POST"])
def editor_music_add():
    """Download a selected iTunes preview into editor_assets and return an audio asset."""
    payload = request.get_json(silent=True) or {}
    url = str(payload.get("preview_url") or "").strip()
    title = str(payload.get("title") or "").strip()
    artist = str(payload.get("artist") or "").strip()
    if not url:
        return jsonify({"error": "Music preview link missing hai."}), 400
    try:
        asset = download_music_preview(url, title, artist)
    except Exception as e:
        return jsonify({"error": f"Music add fail: {e}"}), 400
    return jsonify(asset)


@app.route("/editor/export", methods=["POST"])
def editor_export():
    project, err = normalize_editor_project(request.get_json(silent=True) or {})
    if err:
        return jsonify({"error": err}), 400

    job_id = str(uuid.uuid4())[:8]
    with JOBS_LOCK:
        JOBS[job_id] = {
            "status": "queued", "progress": 0,
            "message": "Export queue mein hai...",
            "input_file": "editor", "output_file": None,
            "reels": [], "error": None, "mode": "editor",
            "title": project["title"],
            "created_ts": time.time(),
            "created_at": datetime.now().strftime("%d %b %Y, %I:%M %p"),
            "is_url": False,
        }
    save_jobs()
    t = threading.Thread(target=run_editor_job, args=(job_id, project), daemon=True)
    t.start()
    return jsonify({"job_id": job_id, "status": "queued"})


@app.route("/editor/auto", methods=["POST"])
def editor_auto():
    """Apply 12 automatic edits and return the improved project (client then exports)."""
    payload = request.get_json(silent=True) or {}
    project, err = normalize_editor_project(payload)
    if err:
        return jsonify({"error": err}), 400
    watermark = " ".join(str(payload.get("watermark") or "").split())[:40]
    add_music = payload.get("add_music", True)
    if isinstance(add_music, str):
        add_music = add_music.strip().lower() not in ("0", "false", "no", "off")
    proj, steps, music_meta = auto_edit_project(
        project, watermark=watermark, add_music=bool(add_music)
    )
    return jsonify({"project": proj, "steps": steps, "music_meta": music_meta})


@app.route("/editor/history")
def editor_history():
    return jsonify({"items": get_editor_history()})


@app.route("/editor/history/<job_id>")
def editor_history_item(job_id):
    for item in get_editor_history():
        if item.get("job_id") == job_id:
            return jsonify(item)
    return jsonify({"error": "History item nahi mila."}), 404


@app.route("/editor/history/<job_id>/reuse", methods=["POST"])
def editor_history_reuse(job_id):
    """Copy an exported reel into editor_assets and return it as a new timeline asset."""
    item = next((e for e in get_editor_history() if e.get("job_id") == job_id), None)
    if not item:
        return jsonify({"error": "History item nahi mila."}), 404
    _, fpath = _resolve_reel_path(item.get("file", ""))
    if not fpath:
        return jsonify({"error": "Reel file nahi mili (delete ho gayi hogi)."}), 404
    base = secure_filename(str(item.get("title") or "edit"))[:40] or "edit"
    ext = item["file"].rsplit(".", 1)[-1].lower() if "." in item["file"] else "mp4"
    if ext not in ALLOWED_EXTENSIONS:
        ext = "mp4"
    stored = f"{uuid.uuid4().hex[:8]}_{base}.{ext}"
    dest = os.path.join(EDITOR_DIR, stored)
    try:
        shutil.copyfile(fpath, dest)
    except Exception as e:
        return jsonify({"error": f"File copy fail: {e}"}), 500
    meta = _editor_asset_meta(stored)
    if not meta:
        try:
            os.remove(dest)
        except Exception:
            pass
        return jsonify({"error": "Reel ko timeline asset banana fail hua."}), 500
    meta["name"] = item.get("title") or meta["name"]
    return jsonify(meta)


@app.route("/editor/history/<job_id>", methods=["DELETE"])
def editor_history_remove(job_id):
    """Remove an entry from the editor history list (keeps the exported video file)."""
    removed = False
    with EDITOR_HISTORY_LOCK:
        entries = _load_editor_history_file()
        kept = [e for e in entries if e.get("job_id") != job_id]
        if len(kept) != len(entries):
            removed = True
        _save_editor_history_file(kept)
    with JOBS_LOCK:
        if job_id in JOBS:
            JOBS[job_id]["history_dismissed"] = True
            removed = True
    if removed:
        save_jobs()
    else:
        return jsonify({"error": "History item nahi mila."}), 404
    return jsonify({"ok": True})


@app.route("/manifest.webmanifest")
def pwa_manifest():
    return send_file(
        os.path.join(BASE_DIR, "static", "manifest.webmanifest"),
        mimetype="application/manifest+json",
        max_age=0,
    )


@app.route("/sw.js")
def pwa_service_worker():
    return send_file(
        os.path.join(BASE_DIR, "static", "sw.js"),
        mimetype="application/javascript",
        max_age=0,
    )


@app.route("/health")
def health():
    ytdlp_ok = False
    try:
        import yt_dlp  # noqa: F401
        ytdlp_ok = True
    except Exception:
        pass
    return jsonify({
        "status": "ok",
        "uptime_sec": int(time.time() - STARTED_AT),
        "ffmpeg": bool(shutil.which("ffmpeg")),
        "ffprobe": bool(shutil.which("ffprobe")),
        "yt_dlp": ytdlp_ok,
        "font": bool(pick_font()),
        "reels": len(list_reels()),
        "max_file_mb": MAX_FILE_SIZE_MB,
    })


@app.route("/")
def index():
    reels = list_reels()
    return render_template("index.html", recent=reels[:4], total=len(reels), max_mb=MAX_FILE_SIZE_MB)


@app.route("/upload", methods=["POST"])
def upload():
    """Handle both file upload and URL paste, single or auto-shorts mode."""
    file = request.files.get("video")
    has_file = bool(file and file.filename)

    payload = request.get_json(silent=True) or {}
    url = (request.form.get("video_url") or payload.get("video_url") or "").strip()

    mode = (request.form.get("mode") or payload.get("mode") or "auto").strip()
    if mode not in ("single", "auto", "range"):
        mode = "auto"
    title = " ".join((request.form.get("title") or payload.get("title") or "").split())[:MAX_TITLE_LEN]
    duration = (request.form.get("duration") or payload.get("duration") or "").strip()
    start_time = (request.form.get("start_time") or payload.get("start_time") or "0").strip()
    clip_len = (request.form.get("clip_len") or payload.get("clip_len") or "30").strip()
    num_clips = (request.form.get("num_clips") or payload.get("num_clips") or "3").strip()
    range_start = (request.form.get("range_start") or payload.get("range_start") or "").strip()
    range_end = (request.form.get("range_end") or payload.get("range_end") or "").strip()
    watermark = " ".join((request.form.get("watermark") or payload.get("watermark") or "").split())[:40]
    add_blur = (request.form.get("add_blur") if "add_blur" in request.form else payload.get("add_blur", "true"))
    add_blur = str(add_blur).lower() in ("true", "1", "on", "yes")

    remove_wm = (request.form.get("remove_wm") or payload.get("remove_wm") or "false").lower() in ("true", "1", "on", "yes")
    wm_x = (request.form.get("wm_x") or payload.get("wm_x") or "").strip()
    wm_y = (request.form.get("wm_y") or payload.get("wm_y") or "").strip()
    wm_w = (request.form.get("wm_w") or payload.get("wm_w") or "").strip()
    wm_h = (request.form.get("wm_h") or payload.get("wm_h") or "").strip()
    remove_audio = (request.form.get("remove_audio") or payload.get("remove_audio") or "false").lower() in ("true", "1", "on", "yes")
    deep_clean = (request.form.get("deep_clean") if "deep_clean" in request.form else payload.get("deep_clean", "true"))
    deep_clean = str(deep_clean).lower() in ("true", "1", "on", "yes")

    wm_coords = None
    if remove_wm and any(v for v in (wm_x, wm_y, wm_w, wm_h)):
        # Manual coordinates provided via API (UI ab auto-detect use karta hai)
        try:
            wm_coords = (float(wm_x or 0), float(wm_y or 0), float(wm_w or 0), float(wm_h or 0))
        except (TypeError, ValueError):
            wm_coords = None
        ok_wm, err_wm = validate_wm_coords(wm_coords, None)
        if not ok_wm:
            return jsonify({"error": err_wm}), 400

    job_id = str(uuid.uuid4())[:8]

    if has_file:
        if not allowed_file(file.filename):
            return jsonify({"error": "Ye file format supported nahi hai (MP4, MOV, MKV, AVI, WEBM chalega)."}), 400

        safe_name = safe_upload_filename(file.filename)
        input_path = os.path.join(UPLOAD_FOLDER, f"{job_id}_{safe_name}")
        file.save(input_path)

        with JOBS_LOCK:
            JOBS[job_id] = {
                "status": "queued", "progress": 0,
                "message": "Queue mein hai...",
                "input_file": safe_name, "output_file": None,
                "reels": [], "error": None, "mode": mode,
                "title": title,
                "created_ts": time.time(),
                "created_at": datetime.now().strftime("%d %b %Y, %I:%M %p"),
                "is_url": False,
            }
        save_jobs()

        t = threading.Thread(
            target=run_job,
            args=(job_id, input_path, "", mode, title, duration,
                  start_time, clip_len, num_clips, add_blur, watermark,
                  range_start, range_end, remove_wm, wm_coords, remove_audio, deep_clean),
            daemon=True,
        )
        t.start()
        return jsonify({"job_id": job_id, "status": "queued"})

    if not url:
        return jsonify({"error": "Koi video file ya link nahi mila"}), 400
    ok, err = is_safe_public_url(url)
    if not ok:
        return jsonify({"error": err}), 400

    with JOBS_LOCK:
        JOBS[job_id] = {
            "status": "queued", "progress": 0,
            "message": "Queue mein hai...",
            "input_file": url, "output_file": None,
            "reels": [], "error": None, "mode": mode,
            "title": title,
            "created_ts": time.time(),
            "created_at": datetime.now().strftime("%d %b %Y, %I:%M %p"),
            "is_url": True,
        }
    save_jobs()

    t = threading.Thread(
        target=start_url_job,
        args=(job_id, url, mode, title, duration, start_time, clip_len, num_clips, add_blur, watermark,
              range_start, range_end, remove_wm, wm_coords, remove_audio, deep_clean),
        daemon=True,
    )
    t.start()
    return jsonify({"job_id": job_id, "status": "queued"})


@app.route("/job/<job_id>")
def job_status(job_id):
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if not job:
            return jsonify({"error": "Job nahi mila (expire ho gaya ya delete ho gaya)."}), 404
        return jsonify(dict(job))


@app.route("/gallery")
def gallery():
    reels = list_reels()
    total_mb = round(sum(r["size_mb"] for r in reels), 1)
    return render_template("gallery.html", reels=reels, total=len(reels), total_mb=total_mb)


@app.route("/toolkit")
def toolkit():
    repos = load_toolkit()
    categories = []
    category_counts = {}
    for repo in repos:
        if repo["category"] not in categories:
            categories.append(repo["category"])
        category_counts[repo["category"]] = category_counts.get(repo["category"], 0) + 1
    return render_template(
        "toolkit.html",
        repos=repos,
        categories=categories,
        category_counts=category_counts,
        total=len(repos),
    )


@app.route("/api/toolkit")
def api_toolkit():
    return jsonify({"repos": load_toolkit()})


@app.route("/preview/<filename>")
def preview_reel(filename):
    """Stream reel inline for <video> preview."""
    safe, fpath = _resolve_reel_path(filename)
    if not fpath:
        return "File nahi mili", 404
    ext = safe.rsplit(".", 1)[-1].lower()
    mime = "video/webm" if ext == "webm" else "video/mp4"
    return send_file(fpath, mimetype=mime, conditional=True)


@app.route("/reels/<filename>")
def download_reel(filename):
    _, fpath = _resolve_reel_path(filename)
    if not fpath:
        return "File nahi mili", 404
    return send_file(fpath, as_attachment=True)


@app.route("/job/<job_id>/zip")
def download_job_zip(job_id):
    """Download all shorts of a job as a single ZIP using a temp disk file."""
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        reels = list(job.get("reels") or []) if job else []
    if not reels:
        return "Koi reel nahi mila", 404

    resp, _ = _send_zip_of_reels(
        [r.get("file", "") for r in reels], f"shorts_{job_id}.zip"
    )
    if resp is None:
        return "Koi valid reel file nahi mili", 404
    return resp


@app.route("/zip-selected", methods=["POST"])
def download_selected_zip():
    """Download user-selected reels from the gallery as a single ZIP."""
    payload = request.get_json(silent=True) or {}
    files = payload.get("files")
    if not isinstance(files, list):
        files = request.form.getlist("files")
    files = [f for f in files if isinstance(f, str)][:200]
    if not files:
        return jsonify({"error": "Koi reel select nahi ki gayi."}), 400

    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    resp, added = _send_zip_of_reels(files, f"reels_selected_{stamp}.zip")
    if resp is None:
        return jsonify({"error": "Koi valid reel file nahi mili."}), 404
    return resp


@app.route("/delete/<filename>", methods=["POST"])
def delete_reel(filename):
    safe, fpath = _resolve_reel_path(filename)
    deleted = False
    if fpath:
        try:
            os.remove(fpath)
            remove_reel_meta(safe)
            deleted = True
        except Exception:
            pass
    if wants_json_response():
        if not deleted:
            return jsonify({"error": "Reel nahi mili"}), 404
        reels = list_reels()
        return jsonify({
            "ok": True,
            "deleted": safe,
            "total": len(reels),
            "total_mb": round(sum(r["size_mb"] for r in reels), 1),
        })
    return redirect(url_for("gallery"))


@app.route("/delete-all", methods=["POST"])
def delete_all_reels():
    count = 0
    if os.path.isdir(REEL_FOLDER):
        for fname in os.listdir(REEL_FOLDER):
            fpath = os.path.join(REEL_FOLDER, fname)
            if os.path.isfile(fpath) and allowed_file(fname):
                try:
                    os.remove(fpath)
                    count += 1
                except Exception:
                    pass
    clear_all_reel_meta()
    if wants_json_response():
        return jsonify({"ok": True, "deleted": count, "total": 0, "total_mb": 0})
    return redirect(url_for("gallery"))


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000, debug=False, threaded=True)
