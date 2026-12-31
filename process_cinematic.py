import sys, os, tempfile, subprocess

title_text = "Osho: पुरुरवा और उर्वशी का रहस्य"
wm_text = "@alok_kumar_56_"

inp = sys.argv[1] if len(sys.argv) > 1 else "downloads/osho_55min.mp4"
outp = sys.argv[2] if len(sys.argv) > 2 else "reels/osho_55min_cinematic.mp4"

# temp text files (textfile-based drawtext avoids colon-in-text parse issues)
fd, tpath = tempfile.mkstemp(prefix="rm_title_", suffix=".txt")
with os.fdopen(fd, "w", encoding="utf-8") as f:
    f.write(title_text)
fd, wpath = tempfile.mkstemp(prefix="rm_wm_", suffix=".txt")
with os.fdopen(fd, "w", encoding="utf-8") as f:
    f.write(wm_text)

font = "static/fonts/Hind-Regular.ttf"

vf = (
    "colorbalance=rs=0.06:gs=-0.02:bs=0.08,"
    "eq=contrast=1.15:saturation=0.9,"
    "crop=1280:535:0:92,"
    "pad=1280:720:0:92:black,"
    f"drawtext=textfile='{tpath}':fontfile='{font}':fontcolor=white:fontsize=40:x=(w-text_w)/2:y=h-150,"
    f"drawtext=textfile='{wpath}':fontcolor=white@0.9:fontsize=20:x=40:y=56"
)

cmd = [
    "ffmpeg", "-y",
    "-i", inp,
    "-vf", vf,
    "-map", "0:v:0",
    "-map", "0:a:0?" if False else "0:a:0",
    "-c:v", "libx264", "-preset", "fast", "-crf", "23",
    "-c:a", "copy",
    "-movflags", "+faststart",
    outp,
]
# fix map for audio (input may have audio)
cmd = [c for c in cmd if c != "0:a:0?"]
cmd += ["-map", "0:a:0"]
print("Running ffmpeg...")
subprocess.run(cmd, check=True)
print("DONE")
