import os
import uuid
import subprocess
import threading
import time
from datetime import datetime
from flask import Flask, render_template, request, jsonify, send_file, url_for, redirect, flash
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
MAX_DURATION_SEC = 120  # max reel length

os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(REEL_FOLDER, exist_ok=True)

# In-memory job tracker (simple, no DB for phone)
JOBS = {}  # job_id -> {status, progress, message, output_file, error, created_at}


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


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


def build_blur_bg_filter(width, height, out_w, out_h):
    """
    Build ffmpeg filter_complex to convert horizontal video to 9:16 vertical reel
    with blurred background filling the sides.
    """
    # Scale input to fit height, keep aspect ratio -> then crop center if wider
    # Background: scale to output size with blur
    # Foreground: scale to fit width/height, center with pad
    filter_complex = (
        "[0:v]split=2[bg][fg];"
        "[bg]scale={ow}:{oh}:force_original_aspect_ratio=increase,"
        "crop={ow}:{oh},gblur=sigma=20[bgb];"
        "[fg]scale={ow}:{oh}:force_original_aspect_ratio=decrease,"
        "pad={ow}:{oh}:(ow-iw)/2:(oh-ih)/2:black[fgc];"
        "[bgb][fgc]overlay=0:0[outv]"
    ).format(ow=out_w, oh=out_h)
    return filter_complex


def process_reel(job_id, input_path, output_path, title, duration_sec, add_blur=True):
    """Run ffmpeg to convert input into a vertical 9:16 reel."""
    JOBS[job_id]["status"] = "processing"
    JOBS[job_id]["progress"] = 10
    JOBS[job_id]["message"] = "Video analyze ho raha hai..."

    try:
        total_duration = get_video_duration(input_path)
        if total_duration <= 0:
            raise Exception("Video duration read nahi ho pa raha")

        # Trim to requested duration (cap at MAX_DURATION_SEC)
        try:
            duration_val = float(duration_sec) if duration_sec else 0.0
        except (TypeError, ValueError):
            duration_val = 0.0
        if duration_val and duration_val > 0:
            clip_duration = min(duration_val, MAX_DURATION_SEC)
        else:
            clip_duration = min(total_duration, MAX_DURATION_SEC)

        JOBS[job_id]["progress"] = 25
        JOBS[job_id]["message"] = "Reel process ho raha hai (ffmpeg)..."

        out_w, out_h = 1080, 1920  # 9:16 vertical

        if add_blur:
            vf = build_blur_bg_filter(out_w, out_h, out_w, out_h)
            final_map = "[outv]"
            # Add title text overlay if provided
            if title:
                safe_title = title.replace("'", "\\'").replace(":", "\\:")
                vf += f";[outv]drawtext=text='{safe_title}':fontcolor=white:fontsize=40:"
                vf += "x=(w-text_w)/2:y=h-150:box=1:boxcolor=black@0.6:boxborderw=10[final]"
                final_map = "[final]"
            filter_args = ["-filter_complex", vf, "-map", final_map]
        else:
            # Simple crop center vertical
            filter_args = [
                "-vf", f"crop='min(iw,ih*9/16)':'min(ih,iw*16/9)':"
                       f"'(iw-crop_w)/2':'(ih-crop_h)/2',scale={out_w}:{out_h}",
                "-map", "0:v"
            ]

        # Audio: keep original audio
        cmd = [
            "ffmpeg", "-y",
            "-i", input_path,
            "-ss", "0",
            "-t", str(clip_duration),
        ] + filter_args + [
            "-map", "0:a?",
            "-c:v", "libx264", "-preset", "fast", "-crf", "23",
            "-c:a", "aac", "-b:a", "128k",
            "-movflags", "+faststart",
            output_path
        ]

        JOBS[job_id]["progress"] = 40
        JOBS[job_id]["message"] = "FFmpeg chal raha hai..."

        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=600)

        if proc.returncode != 0:
            raise Exception(f"FFmpeg error: {proc.stderr[-500:]}")

        JOBS[job_id]["progress"] = 100
        JOBS[job_id]["status"] = "done"
        JOBS[job_id]["message"] = "Reel taiyar hai!"
        JOBS[job_id]["output_file"] = os.path.basename(output_path)
        JOBS[job_id]["duration"] = clip_duration
        JOBS[job_id]["created_at"] = datetime.now().strftime("%d %b %Y, %I:%M %p")

    except Exception as e:
        JOBS[job_id]["status"] = "error"
        JOBS[job_id]["message"] = str(e)
        JOBS[job_id]["error"] = str(e)


def list_reels():
    """List processed reels from REEL_FOLDER."""
    reels = []
    if not os.path.isdir(REEL_FOLDER):
        return reels
    for fname in sorted(os.listdir(REEL_FOLDER), reverse=True):
        fpath = os.path.join(REEL_FOLDER, fname)
        if not os.path.isfile(fpath):
            continue
        ext = fname.rsplit(".", 1)[-1].lower() if "." in fname else ""
        if ext not in ALLOWED_EXTENSIONS:
            continue
        stat = os.stat(fpath)
        reels.append({
            "name": fname,
            "size_mb": round(stat.st_size / (1024 * 1024), 2),
            "created": datetime.fromtimestamp(stat.st_mtime).strftime("%d %b %Y, %I:%M %p"),
            "url": url_for("download_reel", filename=fname),
        })
    return reels


# ------------------- Routes -------------------

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/upload", methods=["POST"])
def upload():
    if "video" not in request.files:
        return jsonify({"error": "Koi video file nahi mili"}), 400

    file = request.files["video"]
    if file.filename == "":
        return jsonify({"error": "File select nahi ki gayi"}), 400

    if not allowed_file(file.filename):
        return jsonify({"error": "Ye file format supported nahi hai"}), 400

    title = request.form.get("title", "").strip()
    duration = request.form.get("duration", "").strip()
    add_blur = request.form.get("add_blur", "true") == "true"

    job_id = str(uuid.uuid4())[:8]
    safe_name = secure_filename(file.filename)
    input_path = os.path.join(UPLOAD_FOLDER, f"{job_id}_{safe_name}")
    output_path = os.path.join(REEL_FOLDER, f"{job_id}_reel.mp4")

    file.save(input_path)

    JOBS[job_id] = {
        "status": "queued",
        "progress": 0,
        "message": "Queue mein hai...",
        "input_file": safe_name,
        "output_file": None,
        "error": None,
        "title": title,
        "duration": duration,
        "created_at": datetime.now().strftime("%d %b %Y, %I:%M %p"),
    }

    # Background processing thread
    t = threading.Thread(
        target=process_reel,
        args=(job_id, input_path, output_path, title, duration, add_blur),
        daemon=True
    )
    t.start()

    return jsonify({"job_id": job_id, "status": "queued"})


@app.route("/job/<job_id>")
def job_status(job_id):
    job = JOBS.get(job_id)
    if not job:
        return jsonify({"error": "Job nahi mila"}), 404
    return jsonify(job)


@app.route("/gallery")
def gallery():
    reels = list_reels()
    return render_template("gallery.html", reels=reels)


@app.route("/reels/<filename>")
def download_reel(filename):
    fpath = os.path.join(REEL_FOLDER, filename)
    if not os.path.isfile(fpath):
        return "File nahi mili", 404
    return send_file(fpath, as_attachment=True)


@app.route("/delete/<filename>", methods=["POST"])
def delete_reel(filename):
    fpath = os.path.join(REEL_FOLDER, filename)
    try:
        if os.path.isfile(fpath):
            os.remove(fpath)
            return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})
    return jsonify({"success": False, "error": "File nahi mili"})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000, debug=True)
