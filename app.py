import os
import uuid
import subprocess
import threading
import time
import re
import math
import array
import sys
import glob
import io
import zipfile
import urllib.request
import urllib.parse
from datetime import datetime
from flask import Flask, render_template, request, jsonify, send_file, url_for, redirect
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.secret_key = "reel-maker-secret-key"

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_FOLDER = os.path.join(BASE_DIR, "uploads")
REEL_FOLDER = os.path.join(BASE_DIR, "reels")
ALLOWED_EXTENSIONS = {
    "mp4", "mov", "avi", "mkv", "webm", "m4v", "flv", "wmv"
}
MAX_FILE_SIZE_MB = 500
MAX_SINGLE_SEC = 120  # max reel length in single mode
MAX_CLIPS = 5
MIN_CLIP_SEC = 8
MAX_CLIP_SEC = 90
OUT_W, OUT_H = 1080, 1920  # 9:16 vertical

os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(REEL_FOLDER, exist_ok=True)

# In-memory job tracker (simple, no DB for phone)
JOBS = {}
JOBS_LOCK = threading.Lock()


# ------------------- Helpers -------------------

def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def update_job(job_id, **fields):
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if job is not None:
            job.update(fields)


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
        return float(result.stdout.strip())
    except Exception:
        return 0.0


def pick_font():
    """Find a font that supports Hindi (Devanagari) + Latin."""
    candidates = [
        "/system/fonts/MiSansDevanagariVF.ttf",
        "/product/fonts/MiSansDevanagariVF.ttf",
        os.path.join(os.path.expanduser("~"), "..", "usr", "share", "fonts", "TTF", "DejaVuSans.ttf"),
        "/system/fonts/NotoSansDevanagari-Regular.ttf",
    ]
    for p in candidates:
        if os.path.isfile(p) and os.access(p, os.R_OK):
            return os.path.abspath(p)
    return None


def escape_drawtext(text):
    text = " ".join(str(text).split())
    text = text.replace("\\", "\\\\").replace("'", "\\'")
    text = text.replace(":", "\\:").replace("%", "\\%")
    return text


def build_blur_bg_filter(out_w=OUT_W, out_h=OUT_H):
    """ffmpeg filter_complex: blurred bg + centered video in 9:16 frame."""
    return (
        "[0:v]split=2[bg][fg];"
        "[bg]scale={ow}:{oh}:force_original_aspect_ratio=increase,"
        "crop={ow}:{oh},gblur=sigma=20[bgb];"
        "[fg]scale={ow}:{oh}:force_original_aspect_ratio=decrease,"
        "pad={ow}:{oh}:(ow-iw)/2:(oh-ih)/2:black[fgc];"
        "[bgb][fgc]overlay=0:0[outv]"
    ).format(ow=out_w, oh=out_h)


def run_ffmpeg_reel(input_path, output_path, start, clip_duration, title=None, add_blur=True):
    """Cut [start, start+clip_duration] and convert to vertical 9:16 reel."""
    cmd = [
        "ffmpeg", "-y",
        "-ss", f"{max(0.0, float(start)):.3f}",
        "-i", input_path,
        "-t", f"{max(0.1, float(clip_duration)):.3f}",
    ]

    if add_blur:
        vf = build_blur_bg_filter(OUT_W, OUT_H)
        final_map = "[outv]"
        if title:
            safe = escape_drawtext(title)
            font = pick_font()
            font_opt = f"fontfile='{font}':" if font else ""
            vf += (
                f";[outv]drawtext=text='{safe}':{font_opt}fontcolor=white:fontsize=42:"
                "x=(w-text_w)/2:y=h-160:box=1:boxcolor=black@0.6:boxborderw=12[final]"
            )
            final_map = "[final]"
        cmd += ["-filter_complex", vf, "-map", final_map]
    else:
        cmd += [
            "-vf",
            "crop=w='min(iw,ih*9/16)':h='min(ih,iw*16/9)':x='(iw-ow)/2':y='(ih-oh)/2',"
            f"scale={OUT_W}:{OUT_H}",
            "-map", "0:v",
        ]

    cmd += [
        "-map", "0:a?",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "24",
        "-c:a", "aac", "-b:a", "128k",
        "-movflags", "+faststart",
        output_path,
    ]

    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
    if proc.returncode != 0:
        raise Exception(f"FFmpeg error: {proc.stderr[-400:]}")
    if not os.path.exists(output_path) or os.path.getsize(output_path) < 512:
        raise Exception("FFmpeg output file nahi bana")
    return output_path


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
            total = sum(map(lambda v: v * v, arr))
            rms = math.sqrt(total / n) / 32768.0
            energies.append(rms)
    finally:
        try:
            proc.stdout.close()
        finally:
            proc.wait()
    return energies, frame_seconds


def find_highlights(energies, frame_sec, total_duration, clip_len, num_clips):
    """
    Pick num_clips non-overlapping windows of ~clip_len seconds with highest
    speech energy + dynamics, avoiding silence, intros and outros.
    Returns list of (start_seconds, duration_seconds).
    """
    n = len(energies)
    if n == 0 or total_duration <= 0:
        return [(0.0, round(min(clip_len, max(total_duration, 1.0)), 2))]

    win = max(1, int(round(clip_len / frame_sec)))
    if n <= win + 4:
        return [(0.0, round(min(total_duration, clip_len), 2))]

    max_e = max(energies) or 1.0
    sil_thresh = max_e * 0.02
    logs = [math.log(e + 1e-4) for e in energies]

    pre = [0.0] * (n + 1)
    pre2 = [0.0] * (n + 1)
    for i, v in enumerate(logs):
        pre[i + 1] = pre[i] + v
        pre2[i + 1] = pre2[i] + v * v

    # skip intro / outro a bit (up to 8s or 2% of video)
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
        # loud speech + dynamics (excited conversation) - silence penalty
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

    # snap clip boundaries to nearby low-energy frames (pauses) to avoid mid-word cuts
    chosen.sort(key=lambda x: x[1])
    radius = max(1, int(round(1.0 / frame_sec)))
    refined = []
    prev_end = 0
    for score, s, e in chosen:
        lo = max(prev_end + gap, s - radius)
        hi = min(n - 1, s + radius)
        if hi >= lo:
            s2 = min(range(lo, hi + 1), key=lambda k: energies[k])
        else:
            s2 = s
        e_lo = max(s2 + 1, e - radius)
        e_hi = min(n - 1, e + radius)
        if e_hi >= e_lo:
            e2 = min(range(e_lo, e_hi + 1), key=lambda k: energies[k]) + 1
        else:
            e2 = e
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
        clips = [(0.0, round(min(clip_len, total_duration), 2))]
    return clips


# ------------------- Download from URL -------------------

def looks_like_direct_video_url(url):
    try:
        parsed = urllib.parse.urlparse(url)
        ext = os.path.splitext(parsed.path)[1].lower().lstrip(".")
        return ext in ALLOWED_EXTENSIONS
    except Exception:
        return False


def download_from_url(url, base_noext, max_height=480):
    """
    Download video from a URL.
    - yt-dlp for YouTube / social sites (needs node JS runtime for YouTube)
    - urllib fallback for direct video file links
    Returns (filepath, title).
    """
    title = ""
    # 1) yt-dlp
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
            if os.path.getsize(files[0]) > 1024:
                return files[0], title
    except Exception as e:
        print(f"[download] yt-dlp failed: {e}")

    # 2) Fallback: direct media link
    if not looks_like_direct_video_url(url):
        raise Exception(
            "Link se video download nahi ho paya. YouTube link check karo "
            "ya direct .mp4 link daalo."
        )

    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        out = base_noext + _ext_from_url(url)
        with urllib.request.urlopen(req, timeout=120) as response:
            ctype = (response.headers.get("Content-Type") or "").lower()
            if ctype and not ctype.startswith(("video/", "audio/", "application/octet-stream")):
                raise Exception("Ye link video file nahi de raha")
            with open(out, "wb") as f:
                while True:
                    chunk = response.read(65536)
                    if not chunk:
                        break
                    f.write(chunk)
        if os.path.exists(out) and os.path.getsize(out) > 1024:
            return out, ""
    except Exception as e:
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
            clip_len_str, num_clips_str, add_blur):
    """Process a downloaded/uploaded video into one reel or auto highlights."""
    try:
        update_job(job_id, status="processing", progress=15,
                   message="Video analyze ho raha hai...")

        total_duration = get_video_duration(source_path)
        if total_duration <= 0:
            raise Exception("Video duration read nahi ho rahi (file valid video hai?)")

        if mode == "auto":
            try:
                clip_len = float(clip_len_str)
            except (TypeError, ValueError):
                clip_len = 30.0
            clip_len = max(MIN_CLIP_SEC, min(MAX_CLIP_SEC, clip_len))

            try:
                num_clips = int(num_clips_str)
            except (TypeError, ValueError):
                num_clips = 3
            num_clips = max(1, min(MAX_CLIPS, num_clips))

            update_job(job_id, progress=22,
                       message="Highlights dhoondhe ja rahe hain (audio analysis)...")
            energies, frame_sec = analyze_audio_energy(source_path)
            clips = find_highlights(energies, frame_sec, total_duration, clip_len, num_clips)
        else:
            try:
                dur_val = float(duration_str) if duration_str else 0.0
            except (TypeError, ValueError):
                dur_val = 0.0
            if dur_val > 0:
                clip_dur = min(dur_val, MAX_SINGLE_SEC, total_duration)
            else:
                clip_dur = min(total_duration, MAX_SINGLE_SEC)
            clips = [(0.0, round(clip_dur, 2))]

        base_title = (title or "").strip()
        if not base_title and source_title:
            base_title = source_title.strip()

        total_clips = len(clips)
        reels = []
        for idx, (start, dur) in enumerate(clips):
            progress = 30 + int(65 * idx / max(1, total_clips))
            update_job(
                job_id, progress=progress,
                message=f"Short {idx + 1}/{total_clips} ban raha hai (ffmpeg)..."
                if total_clips > 1 else "Reel ban raha hai (ffmpeg)..."
            )
            if mode == "auto":
                out_name = f"{job_id}_short{idx + 1}.mp4"
            else:
                out_name = f"{job_id}_reel.mp4"
            out_path = os.path.join(REEL_FOLDER, out_name)

            clip_title = base_title
            if clip_title and total_clips > 1:
                clip_title = f"{clip_title[:30]} #{idx + 1}"

            run_ffmpeg_reel(source_path, out_path, start, dur, clip_title, add_blur)

            reel = {
                "file": out_name,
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

        done_msg = (
            f"{len(reels)} shorts taiyar hain!" if len(reels) > 1 else "Reel taiyar hai!"
        )
        update_job(
            job_id, status="done", progress=100, message=done_msg,
            reels=reels, output_file=reels[0]["file"],
        )

    except Exception as e:
        update_job(job_id, status="error", message=str(e), error=str(e))
    finally:
        # source video ab zaroorat nahi - storage bachao
        try:
            if source_path and os.path.exists(source_path):
                os.remove(source_path)
        except Exception:
            pass


def start_url_job(job_id, url, mode, title, duration, clip_len, num_clips, add_blur):
    source_path = None
    try:
        update_job(job_id, status="processing", progress=5,
                   message="Video download ho raha hai (YouTube/link)...")
        base = os.path.join(UPLOAD_FOLDER, f"{job_id}_src")
        source_path, video_title = download_from_url(url, base)
        update_job(job_id, progress=15,
                   message="Download complete! Ab process ho raha hai...")
        run_job(job_id, source_path, video_title, mode, title, duration,
                clip_len, num_clips, add_blur)
    except Exception as e:
        update_job(job_id, status="error", message=str(e), error=str(e))


# ------------------- Gallery -------------------

def list_reels():
    reels = []
    if not os.path.isdir(REEL_FOLDER):
        return reels
    files = []
    for fname in os.listdir(REEL_FOLDER):
        fpath = os.path.join(REEL_FOLDER, fname)
        if not os.path.isfile(fpath):
            continue
        ext = fname.rsplit(".", 1)[-1].lower() if "." in fname else ""
        if ext not in ALLOWED_EXTENSIONS:
            continue
        files.append((os.path.getmtime(fpath), fname, fpath))
    files.sort(reverse=True)
    for mtime, fname, fpath in files:
        stat = os.stat(fpath)
        reels.append({
            "name": fname,
            "size_mb": round(stat.st_size / (1024 * 1024), 2),
            "created": datetime.fromtimestamp(mtime).strftime("%d %b %Y, %I:%M %p"),
            "preview_url": url_for("preview_reel", filename=fname),
            "download_url": url_for("download_reel", filename=fname),
        })
    return reels


# ------------------- Routes -------------------

@app.route("/")
def index():
    reels = list_reels()
    return render_template("index.html", recent=reels[:3], total=len(reels))


@app.route("/upload", methods=["POST"])
def upload():
    """Handle both file upload and URL paste, single or auto-shorts mode."""
    file = request.files.get("video")
    has_file = bool(file and file.filename)

    payload = request.get_json(silent=True) or {}
    url = (request.form.get("video_url") or payload.get("video_url") or "").strip()

    mode = (request.form.get("mode") or payload.get("mode") or "single").strip()
    if mode not in ("single", "auto"):
        mode = "single"
    title = (request.form.get("title") or payload.get("title") or "").strip()
    duration = (request.form.get("duration") or payload.get("duration") or "").strip()
    clip_len = (request.form.get("clip_len") or payload.get("clip_len") or "30").strip()
    num_clips = (request.form.get("num_clips") or payload.get("num_clips") or "3").strip()
    add_blur = (request.form.get("add_blur") or payload.get("add_blur") or "true")
    add_blur = str(add_blur).lower() in ("true", "1", "on", "yes")

    job_id = str(uuid.uuid4())[:8]

    if has_file:
        if not allowed_file(file.filename):
            return jsonify({"error": "Ye file format supported nahi hai"}), 400

        safe_name = secure_filename(file.filename)
        input_path = os.path.join(UPLOAD_FOLDER, f"{job_id}_{safe_name}")
        file.save(input_path)

        with JOBS_LOCK:
            JOBS[job_id] = {
                "status": "queued", "progress": 0,
                "message": "Queue mein hai...",
                "input_file": safe_name, "output_file": None,
                "reels": [], "error": None, "mode": mode,
                "title": title,
                "created_at": datetime.now().strftime("%d %b %Y, %I:%M %p"),
                "is_url": False,
            }

        t = threading.Thread(
            target=run_job,
            args=(job_id, input_path, "", mode, title, duration,
                  clip_len, num_clips, add_blur),
            daemon=True,
        )
        t.start()
        return jsonify({"job_id": job_id, "status": "queued"})

    # URL mode
    if not url:
        return jsonify({"error": "Koi video file ya link nahi mila"}), 400
    if not url.startswith(("http://", "https://")):
        return jsonify({"error": "Link http:// ya https:// se shuru hona chahiye"}), 400

    with JOBS_LOCK:
        JOBS[job_id] = {
            "status": "queued", "progress": 0,
            "message": "Queue mein hai...",
            "input_file": url, "output_file": None,
            "reels": [], "error": None, "mode": mode,
            "title": title,
            "created_at": datetime.now().strftime("%d %b %Y, %I:%M %p"),
            "is_url": True,
        }

    t = threading.Thread(
        target=start_url_job,
        args=(job_id, url, mode, title, duration, clip_len, num_clips, add_blur),
        daemon=True,
    )
    t.start()
    return jsonify({"job_id": job_id, "status": "queued"})


@app.route("/job/<job_id>")
def job_status(job_id):
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if not job:
            return jsonify({"error": "Job nahi mila"}), 404
        return jsonify(job)


@app.route("/gallery")
def gallery():
    reels = list_reels()
    total_mb = round(sum(r["size_mb"] for r in reels), 1)
    return render_template("gallery.html", reels=reels, total=len(reels), total_mb=total_mb)


@app.route("/preview/<filename>")
def preview_reel(filename):
    """Stream reel inline for <video> preview."""
    fpath = os.path.join(REEL_FOLDER, os.path.basename(filename))
    if not os.path.isfile(fpath):
        return "File nahi mili", 404
    return send_file(fpath, mimetype="video/mp4", conditional=True)


@app.route("/reels/<filename>")
def download_reel(filename):
    fpath = os.path.join(REEL_FOLDER, os.path.basename(filename))
    if not os.path.isfile(fpath):
        return "File nahi mili", 404
    return send_file(fpath, as_attachment=True)


@app.route("/job/<job_id>/zip")
def download_job_zip(job_id):
    """Download all shorts of a job as a single ZIP."""
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        reels = list(job.get("reels") or []) if job else []
    if not reels:
        return "Koi reel nahi mila", 404
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as zf:
        for r in reels:
            fname = os.path.basename(r["file"])
            fpath = os.path.join(REEL_FOLDER, fname)
            if os.path.isfile(fpath):
                zf.write(fpath, arcname=fname)
    buf.seek(0)
    return send_file(
        buf, mimetype="application/zip", as_attachment=True,
        download_name=f"shorts_{job_id}.zip",
    )


@app.route("/delete/<filename>", methods=["POST"])
def delete_reel(filename):
    fpath = os.path.join(REEL_FOLDER, os.path.basename(filename))
    try:
        if os.path.isfile(fpath):
            os.remove(fpath)
    except Exception:
        pass
    return redirect(url_for("gallery"))


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000, debug=False, threaded=True)
