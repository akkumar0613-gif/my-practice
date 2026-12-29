# 🎬 Reel Maker

Local **Flask + FFmpeg** web app jo YouTube podcasts, documentaries ya apni videos se
**9:16 vertical shorts/reels (1080×1920)** banata hai. Phone ke browser se chalta hai
(`http://127.0.0.1:8000`) aur saare reels locally save/download hote hain.

> ⚠️ **Copyright:** Sirf apni ya authorized content use karein. Dusron ka copyrighted
> podcast/documentary bina permission download karke reel banana illegal ho sakta hai.
> Highlights/loudness analysis sirf ek automatic estimate hai — hamesha shorts check karke use karein.

---

## ✨ Features

| Feature | Details |
|---|---|
| ✂️ **Auto Shorts** | Poori video ko barabar hisson mein divide karta hai — koi fixed 60s/120s length cap nahi. 1–5 shorts chuno; har short ki length = video length / shorts count (1 chuno to poori video ek reel). Audio energy se cut points nearby quiet frames par snap hote hain. |
| 🎬 **Single Reel** | Video ke kisi bhi `start_time` (seconds) se, manual `duration` (5–120 sec; khali = max 120 sec) tak ek reel. |
| ⏱️ **Time Range** | Start se End ke beech ka content cut karo — jaise Start `29`, End `32` → 29:00–32:00 minute ka range. Length 30/60/90/120 sec chuno; range ko barabar reels mein baant deta hai (max 12 reels). |
| 🏷️ **Watermark** | Optional handle/text (max 40 chars) har short ke top-left corner par chip ke roop mein. |
| 🧼 **Purana Watermark Hatayein (Auto)** | `remove_wm` on karein — system 14 frames analyze karke **static top/bottom letterbox bars** aur unke andar wale **transient/persistent watermark groups** (Instagram icon + `@handle`, corners par ghumne wale multiple watermarks) khud dhoondhta hai. Letterboxed reels mein watermark ko clean bar background se clone-patch karke hataya jata hai (beech ka original title safe rehta hai); full-frame videos ke liye classic `delogo` fallback chalta hai. Kuch likhne ki zaroorat nahi. Sirf apni/authorized content ke liye. |
| 🔍 **Extra Icon Clean (`deep_clean`, default ON)** | Insta/FB/YouTube icon ya `@handle` video ke **kisi bhi corner/edge** par ho (thode time dikhe ya hamesha) to bhi auto-detect hokar hat jata hai — full-frame videos aur moving video content ke upar wale white icons bhi (border zones mein). Center wale title/logo safe rehte hain. `remove_wm` ke saath hi kaam karta hai; API/UI se `deep_clean=false` karke off kar sakte ho. |
| ⚡ **Fast processing** | Watermark detect 18 → 14 frames (fast seek + rawvideo, seedha 9:16 video ka blur bg skip), blur background 1/4 resolution par compute hota hai (visually same), aur vertical (9:16) video par hidden blur layer skip — full 78s HEVC reel ~1.5 min mein taiyar (pehle ~4 min+). |
| 📲 **App naam / Home Screen** | Link ka naam **Reel Maker** save hota hai — PWA manifest + icons (`/manifest.webmanifest`, `/sw.js`, `static/icons/`) aur apple/mobile web-app meta. Chrome mein "Add to Home screen" karne par icon + naam **Reel Maker** aata hai. Watermark/handle input browser localStorage (`reelmaker_watermark`) mein auto-save hota hai — next visit par khud bhar jata hai. |
| 🔇 **Audio Remove Karein** | Video ki awaz / background music hata dein — output silent (sirf pure video). |
| 📝 **Title overlay** | Optional title (max 80 chars) bottom-center box mein, 3 lines tak automatic wrap (28 chars/line) — **Hindi + English dono**. |
| 🌫️ **Blur ya Crop** | On: blurred background + centered video. Off: center 9:16 crop. |
| 🔗 **Link ya File** | YouTube/social link (yt-dlp) ya direct video link, ya file upload (MP4, MOV, MATROSKA, AVI, WEBM, M4V, FLV, WMV — max 500 MB). |
| 📁 **Gallery** | Search, sort (newest/oldest/largest/smallest), preview, share, delete, clear all, stats (count + MB). |
| ☑️ **Multi-select ZIP** | Gallery mein Select mode → reels choose karo → **ZIP Download**. Har job ke saare shorts ka ZIP bhi available. |
| 🕒 **Recent Shorts** | Home page par latest shorts preview + download. |
| 💾 **Persistent state** | Jobs `jobs.json` mein (max 100, 7 din), reels metadata `reels_meta.json` mein. Page refresh par active job auto-resume. |
| 🎞️ **CapCut-style Editor (PRO)** | `/editor` page — multi-clip timeline (trim, split at playhead, reorder, duplicate, delete), 8 color filters (`auto` enhance + sharpen bhi), transitions (fade/slide/circle), text overlays (5 premium styles) + **auto captions**, **online trending music search** (iTunes India most-played + keyword search, 30s previews free, 1-click Use) + own audio upload, **music volume + original audio volume (0–200%) + Auto Volume Level (normalize)** + mute original, blur background, aspect ratio 9:16 / 1:1 / 16:9, **🕘 History** (exported videos preview/download/reuse-as-clip/Edit again/remove, draft auto-save localStorage), **⚡ Auto Edit** (12 automatic advanced steps — 9:16, blur bg, auto color + sharpen, fade transition, silence trim, volume normalize, volume balance, trending background music, fade in/out, auto title, saved watermark handle, 1080p export + history) aur 1080p MP4 export. |
| 🧰 **Reel Toolkit** | `/toolkit` page par 21 curated GitHub repos (AI video, animation/3D, FFmpeg, free public APIs) — search + category filter, har card par description, "Reel use" tip aur GitHub link. Data `toolkit_repos.json` mein; JSON API `/api/toolkit`. |
| 🛡️ **Safety** | Safe filename, path-traversal guards, URL scheme/private-host checks, 500 MB limit, atomic writes, custom 404/413/500 pages, Hindi-friendly error messages. |

**Output format:** MP4, H.264 (`libx264`, veryfast, CRF 24, yuv420p) + AAC 128 kbps, `+faststart`, exactly **1080×1920**.

---

## 🧱 Tech Stack

- **Backend:** Python 3.14, Flask 3.1 (Werkzeug built-in)
- **Video:** FFmpeg + FFprobe (H.264/AAC, `drawtext`, `crop`, `gblur`, `overlay`, `tpad`-free atomic temp output)
- **Downloader:** yt-dlp 2026.12.12 + **Node.js** as JS runtime for YouTube
- **Frontend:** Vanilla HTML/CSS/JS (no build step) — dark glassmorphism UI, custom modal + toast
- **Fonts:** Bundled [Hind](https://fonts.google.com/specimen/Hind) Regular & Medium (Latin + Devanagari, SIL OFL 1.1 — `static/fonts/OFL.txt`)

---

## 📂 Project Structure

```
reel-maker/
├── app.py                  # Flask backend: routes, jobs, download, FFmpeg, audio analysis
├── run.sh                  # start | stop | restart | status | logs helper
├── requirements.txt        # pip dependencies
├── toolkit_repos.json      # 21 curated GitHub repos (toolkit page data)
├── README.md               # ye file
├── AGENTS.md               # AI agents ke liye working guide + memory
├── templates/
│   ├── index.html          # upload/link form, modes, recent shorts
│   ├── gallery.html        # gallery with search/sort/select/share/delete
│   ├── toolkit.html        # 21 GitHub repos — search + category filter
│   └── error.html          # custom 404/413/500 page
├── static/
│   ├── css/style.css       # premium dark theme + responsive + selection UI
│   ├── js/app.js           # form logic, mode switching, range preview, polling
│   ├── js/gallery.js       # search/sort/share/delete/clear-all/multi-select ZIP
│   ├── js/toolkit.js       # toolkit search + category filter
│   └── fonts/              # Hind-Regular.ttf, Hind-Medium.ttf, OFL.txt
├── tests/
│   └── test_core.py        # unit tests for pure helpers (unittest)
├── uploads/                # temp input videos (gitignored, auto-cleaned)
├── reels/                  # generated reels (gitignored)
├── jobs.json               # runtime job state (gitignored)
├── reels_meta.json         # runtime reel metadata (gitignored)
├── server.log              # server log (gitignored)
└── .server.pid             # PID from run.sh (gitignored)
```

---

## 🚀 Setup & Run

### Requirements
- `python3` + `pip3` (Flask, yt-dlp installed via `requirements.txt`)
- `ffmpeg` + `ffprobe` on `PATH` (tested with FFmpeg 9.1)
- `node` on `PATH` (yt-dlp YouTube JS runtime; iske bina YouTube format extraction fail ho sakta hai)
- `curl` (optional, `run.sh status` ke liye)

### Install
```bash
cd ~/projects/reel-maker
pip3 install -r requirements.txt
```

### Start / Stop / Restart
```bash
./run.sh start      # background mein start (setsid nohup) + health check
./run.sh status     # PID + /health JSON
./run.sh restart    # code change ke baad (debug=False, isliye manual restart zaroori)
./run.sh stop       # sirf is project ke app.py process band karta hai
./run.sh logs       # server.log ke last 60 lines
```

Phir browser kholo: **http://127.0.0.1:8000** (Gallery: `/gallery`, Health: `/health`)

> **Zaroori:** `app.py` `debug=False, threaded=True` se chalta hai. Debug reloader on hone par
> har edit par server restart hota hai aur in-memory job state kho jaati hai (running job "error" ban jaata hai).

> **Kabhi `pkill -f app.py` mat karna** — command line khud match ho jaati hai aur shell kill ho sakta hai. `./run.sh stop/restart` use karo.

---

## ⏱️ Time Range Input Formats

| Input | Meaning |
|---|---|
| `29` aur `32` | 29:00 min se 32:00 min (plain number = **minutes**) |
| `29.5` aur `32.5` | decimal minutes (29 min 30 sec → 32 min 30 sec) |
| `29:30` aur `33:45` | `mm:ss` format |
| `1:02:03` aur `1:05:00` | `hh:mm:ss` format |
| `29 min` / `29m` | suffix allowed |

**Examples:**
- Start `29`, End `32`, length `60 sec` → range 180s → **3 reels × 60s** (29:00–30:00, 30:00–31:00, 31:00–32:00)
- Start `29`, End `32`, length `30 sec` → **6 reels × 30s**
- Start `0:15`, End `1:05` (50s), length `30 sec` → **2 reels × 25s** (barabar split, koi chhota tail nahi)

**Rules:** End > Start; range ≥ 1 second; max 12 reels/job; End video ki length se aage ho to video ke end tak clip; Start video length se aage ho to error.

---

## 🔌 Routes / API

| Method | Route | Description |
|---|---|---|
| GET | `/` | Home: form + recent shorts + gallery count |
| POST | `/upload` | FormData/JSON → new job (`job_id`). Fields: `mode` (`auto`/`single`/`range`), `video` file ya `video_url`, `title`, `watermark`, `add_blur`, `num_clips` (auto — clip length video duration se automatic, `clip_len` ignore), `start_time`+`duration` (single), `range_start`+`range_end`+`clip_len` (range), `remove_wm` (bool — auto multi-region watermark detect), `deep_clean` (bool, default true — border icons anywhere including full-frame), optional manual `wm_x`/`wm_y`/`wm_w`/`wm_h` (px), `remove_audio` (bool) |
| GET | `/job/<job_id>` | JSON job state: `status` (`queued`/`processing`/`done`/`error`), `progress`, `message`, `reels[]` (`file`, `title`, `url`, `download_url`, `start`, `duration`, `index`) |
| GET | `/job/<job_id>/zip` | Job ke saare reels ka ZIP |
| POST | `/zip-selected` | JSON `{"files": ["a.mp4", ...]}` → selected reels ka ZIP (invalid names ignore/reject) |
| GET | `/gallery` | Gallery page |
| GET | `/toolkit` | Reel Toolkit page — 21 curated GitHub repos, search + category filter |
| GET | `/api/toolkit` | JSON `{repos: [{id, name, url, category, description, reel_use}]}` |
| GET | `/preview/<filename>` | Inline video streaming for `<video>` preview |
| GET | `/reels/<filename>` | Force download attachment |
| POST | `/delete/<filename>` | Delete one reel (`X-Requested-With: fetch` → JSON, warna redirect `/gallery`) |
| POST | `/delete-all` | Delete all reels |
| GET | `/health` | `{status, uptime_sec, ffmpeg, ffprobe, yt_dlp, font, reels, max_file_mb}` |
| GET | `/editor` | CapCut-style editor page |
| POST | `/editor/upload` | FormData `file` (video/audio/image) → `{asset, name, kind, duration, width, height, url}` |
| GET | `/editor/asset/<filename>` | Editor media asset stream |
| GET | `/editor/music/search?q=&limit=` | Online music search — empty/`trending` = India most-played, warna keyword (iTunes Search API, free, 10 min cache) → `{query, results:[{title, artist, artwork, preview_url, track_id}]}` |
| POST | `/editor/music/add` | JSON `{preview_url, title, artist}` → iTunes 30s preview download into `editor_assets/` → audio asset object |
| POST | `/editor/export` | JSON project (`clips[{asset,start,duration}]`, `texts[]`, `filter`, `transition`, `aspect`, `blur_bg`, `music{asset,volume}`, `mute_original`, `original_volume` 0–2, `normalize_audio`, `video_fade`, `audio_fade`, `title`) → `{job_id}` (poll `/job/<id>`) |
| POST | `/editor/auto` | JSON project + optional `watermark`, `add_music` → 12-step auto edit; returns `{project, steps[], music_meta}` (client isko apply karke export karta hai) |
| GET | `/editor/history` | Recent editor exports (newest first) — preview/download URLs, title, duration, size, `has_project` |
| GET | `/editor/history/<job_id>` | Full history entry incl. saved `project` + `assets` metadata (for "Edit again") |
| POST | `/editor/history/<job_id>/reuse` | Exported reel ko `editor_assets/` me copy karke timeline asset return karta hai |
| DELETE | `/editor/history/<job_id>` | History se entry hatao (video file gallery me rahti hai) |

**Editor text styles:** `subtle, glass, bold, neon, highlight` (FFmpeg drawtext boxes/borders/shadows + matching CSS preview). **Music:** iTunes previews only (`audio-ssl.itunes.apple.com` whitelist, max 15MB, cached 10 min).

**Limits:** `MAX_FILE_SIZE_MB=500`, `MAX_SINGLE_SEC=120`, auto `MAX_CLIPS=5`, `MAX_CLIP_SEC=120`,
range `MAX_RANGE_CLIPS=12`, editor `MAX_EDITOR_CLIPS=30` / `MAX_EDITOR_TEXTS=20`, `MAX_TITLE_LEN=80`,
watermark 40 chars, `MAX_JOBS_KEEP=100`, job age 7 days.

**Editor filters:** `none, auto, warm, cool, vivid, cinematic, bw, vintage` (`auto` = eq contrast/saturation + unsharp). **Transitions:** `none, fade, slide, circle` (0.35s xfade + acrossfade). **Aspects:** `9:16 (1080×1920)`, `1:1 (1080×1080)`, `16:9 (1920×1080)`.

---

## ⚙️ How It Works (Short)

1. **Source:** File upload → `uploads/<job_id>_<safe_name>`; URL → `download_from_url()` via yt-dlp (format `bv*[height<=480][ext=mp4]+ba[ext=m4a]/...`, `merge_output_format=mp4`, `js_runtimes={'node': {}}`, `noplaylist`), fallback direct `.mp4` etc. via urllib.
2. **Mode logic (`run_job`):**
   - `auto`: `analyze_audio_energy()` FFmpeg se mono 8 kHz PCM pipe karke 0.5s frames ka RMS nikaalta hai → `build_auto_clips()` poori video ko `num_clips` barabar hisson mein baantta hai (no 60/120s cap; 1 short = poori video) aur cut points ±3s ke andar low-energy frames par snap karta hai. Video 8s se chhoti ho ya parts 8s se kam ban rahe ho to count kam ho jata hai.
   - `single`: `start_time` + `duration` → ek clip.
   - `range`: `parse_time_input()` → `build_range_clips()` → equal consecutive clips.
   - `editor`: `normalize_editor_project()` validates project → `run_editor_job()` builds FFmpeg filter_complex (scale/crop or quarter-res blur-bg, color filter, trim, concat/xfade, audio concat/acrossfade + anullsrc fallback, dynaudnorm normalize + volume, amix music (`normalize=0`), audio fade in/out, video fade in/out, drawtext overlays) → `reels/<job>_edit.mp4`, records `editor_history.json` (project + asset metadata). `auto_edit_project()` / `_detect_silence_trim()` 12-step Auto Edit (silence trim via silencedetect, trending music auto-add). History backfills done `editor` jobs from `jobs.json` so purane exports bhi dikhte hain.
3. **Render (`run_ffmpeg_reel`):** `-ss start -i input -t duration` + filter (`blur` ya `crop` → `scale=1080:1920`) + optional watermark cleanup (letterbox bars mein clone-patch overlay ya `delogo` chain) + optional title drawtext + optional watermark drawtext → temp `.tmp.mp4` → atomic `os.replace`.
4. **State:** `JOBS` dict + `JOBS_LOCK`; `save_jobs()` atomic JSON write. Restart par queued/processing jobs `error` mark hote hain ("Server restart hone se job ruk gaya").
5. **Cleanup:** input source `finally` mein delete; yt-dlp ke intermediate files bhi; output `.tmp.mp4` failure par delete.

### Fonts / Text Rendering
- Pehle `MiSansDevanagariVF.ttf` use hota tha jismein **Latin glyphs nahi** thay → `@Handle` / English titles boxes (tofu) ban jaate thay.
- Ab **bundled Hind fonts** (`static/fonts/Hind-Medium.ttf` title ke liye, `Hind-Regular.ttf` watermark ke liye) use hote hain jo Latin + Devanagari dono cover karte hain.
- Text temp file mein likh kar `drawtext=textfile=...:expansion=none` se render hota hai (escaping safe).
- `pick_font()` local fonts missing hone par system `MiSansDevanagariVF.ttf` / `DejaVuSans.ttf` par fallback karta hai.

---

## 🧪 Testing

```bash
cd ~/projects/reel-maker
python3 -m unittest discover -s tests -v   # pure helper unit tests
python3 -m py_compile app.py
node --check static/js/app.js
node --check static/js/gallery.js
```

**Manual E2E smoke (synthetic video):**
```bash
ffmpeg -y -f lavfi -i testsrc=duration=110:size=640x360:rate=24 \
  -f lavfi -i "sine=frequency=440:duration=110,volume='if(between(t,10,25),1.0,0.05)':eval=frame" \
  -c:v libx264 -preset ultrafast -c:a aac -shortest tiny_range.mp4

# Upload via curl (form fields):
curl -s -F "video=@tiny_range.mp4" -F "mode=range" -F "range_start=0:15" -F "range_end=1:05" \
  -F "clip_len=30" -F "title=Exam Cut Test" -F "watermark=@ReelMakerTest" \
  http://127.0.0.1:8000/upload
# → job_id milta hai; GET /job/<id> se status dekho; outputs reels/<id>_cut1.mp4 ...
# Test ke baad reels delete karo (POST /delete/<file>) aur temp files hatao.
```

**Verified test cases (Dec 2026):**
- YouTube 2h55m podcast → 3 auto shorts (1080×1920, ~31s each) + ZIP download ✅
- Auto mode synthetic: 2 clips, Hindi title `पॉडकास्ट हाइलाइट #1` + watermark `@ReelMakerTest` ✅
- Single mode: `start_time=20, duration=6`, crop (no blur) → 6.0s reel ✅
- Range mode: `0:15 → 1:05` / clip 30s → 2 × 25s; `0.25 → 0.75` min / clip 60s → 1 × 30s ✅
- Error paths: start > video length, end ≤ start, invalid format, >12 range clips → clean Hinglish errors ✅
- ZIP selected: valid 3 files → ZIP; `../app.py`, missing, empty → 400/404 ✅

---

## 🩺 Troubleshooting

| Problem | Reason / Fix |
|---|---|
| `Requested format is not available` | yt-dlp selector `best[height<=720][ext=mp4]` YouTube par fail hota hai (DASH streams separate). Code `bv*+ba` use karta hai; `js_runtimes={'node': {}}` zaroori hai — Node installed hona chahiye. |
| `--download-sections` se HTTP 403 | googlevideo ffmpeg range requests block karta hai → isliye pehle full 480p download hota hai, phir local cut (bade podcast mein data/time lagta hai). |
| Text boxes (□□□) dikh rahe hain | Bundled Hind fonts missing/hard refresh nahi hua. `static/fonts/Hind-*.ttf` check karo; `pick_font()` health se `font: true` verify karo. |
| Frontend purana dikh raha hai | Browser cache — hard refresh karo (purani JS/CSS cache hoti hai). |
| Job "expire ho gaya" / 404 | Debug reloader restart, server restart, ya 7 din purana job. Naya job banao; `debug=False` rakho. |
| Server band ho gaya | `./run.sh start` (ya `./run.sh status` → logs dekho). |
| Bade video par time zyada | 1080×1920 re-encode mobile CPU par ~30–60s per 30s clip leta hai; normal hai. |

---

## 🔒 Security / Deployment Notes

- Abhi ye **local-only** app hai (`0.0.0.0:8000`, koi auth nahi). Internet par expose karne se pehle auth, HTTPS, rate limiting, CSRF, aur hostname DNS-resolution SSRF check add karna zaroori hai.
- URL validation: sirf `http/https`, localhost/`.local`/private IP literals reject; hostname jo private IP par resolve ho sakta hai wo abhi block nahi hota (public deployment se pehle fix karein).
- `SECRET_KEY` env se aata hai warna random generate hota hai (restart par session reset — app mein sessions use nahi hote).
- Uploads safe filename + allowed extension ke saath save hote hain; preview/download/delete routes `os.path.basename` + extension whitelist se validate karte hain.

---

## 🗺️ Ideas / Roadmap

- Auto subtitles/captions (Whisper ya YouTube captions) aur auto hashtags
- Background music / logo image watermark
- Per-clip progress + cancel job button
- Multiple jobs queue / priority + worker
- Public deployment (auth + rate limit + SSRF hardening)
- Batch URL input, playlist support
- Custom aspect ratio / 60fps output

---

## 🔗 Links

- **GitHub:** https://github.com/akkumar0613-gif/my-practice (branch `main`)
- **Local:** `~/projects/reel-maker` → http://127.0.0.1:8000
- **Font license:** `static/fonts/OFL.txt` (Hind — Indian Type Foundry, SIL Open Font License 1.1)
