# AGENTS.md — Reel Maker working guide

Ye project ka AI-agent memory + operating manual hai. Jab bhi user Reel Maker website /
shorts / reels / "video cut karke reel banao" bole, pehle ye file aur `README.md` padho,
phir `~/projects/reel-maker` mein kaam continue karo.

## 1. Project Snapshot

- **Path:** `~/projects/reel-maker` (i.e. `/data/user/0/ai.antigem/files/home/projects/reel-maker`)
- **GitHub:** `https://github.com/akkumar0613-gif/my-practice` (branch `main`)
- **Stack:** Python 3.14 + Flask 3.1 + FFmpeg/FFprobe + yt-dlp + Node (yt-dlp JS runtime) + vanilla HTML/CSS/JS
- **Run URL:** `http://127.0.0.1:8000` (server `0.0.0.0:8000`, `debug=False, threaded=True`)
- **User:** Android phone (AntiTerm/AntiGem), talks in Hinglish, expects direct action + short Hinglish updates. No paid subscriptions/credits — free OpenCode model only.
- **Purpose:** YouTube podcast/documentary link ya apni video se 9:16 (1080×1920) shorts/reels banana, title + watermark overlay ke saath, preview/download/ZIP gallery.

## 2. Current Status (Dec 31, 2026)

All features implemented, tested, committed & pushed. Latest commit: `35097a9` + reel-length cap 120→180s change (Dec 31). Server running via `./run.sh`.

### Completed Features
1. **Auto Shorts** — audio energy analysis (`analyze_audio_energy`) + `build_auto_clips()` — poori video barabar hisson mein (no fixed 60s/120s cap; `num_clips` 1–5, 1 = full video). Fixed length selector UI se hata diya (Dec 29).
2. **Single Reel** — `start_time` (sec) + `duration` (5–180s, khali = pura video max 180s); crop or blur. `MAX_SINGLE_SEC = MAX_CLIP_SEC = 180` (Dec 31 se; 121s jaisi video pura reel ban jayegi).
3. **Time Range** — `range_start`/`range_end` accept plain minutes (`29`, `32`, `29.5`), `mm:ss` (`29:30`), `hh:mm:ss`, or suffix `29 min`; clip length 30/60/90/180s (max `MAX_CLIP_SEC`); `build_range_clips()` splits evenly, max 12 reels; live preview in UI (`#rangePreview`).
4. **Title overlay** — wrapped 3 lines × 28 chars, bottom-center; Hindi+English via bundled Hind fonts.
5. **Watermark** — optional top-left handle chip (40 chars max), `@ReelMakerTest` example.
6. **Remove existing watermark/logo (AUTO)** — `remove_wm` flag → `_detect_watermark_items()` samples 14 frames (fast seek + rawvideo, ~8–12s on phone for a 78s 1080p HEVC). Letterbox-aware: detects static top/bottom bars via temporal std, builds transient (`3..0.7n` frames) + persistent (`>=0.8n`) overlay masks vs bar median color, connected components + merge, trims persistent title columns (so original title text is preserved), scales to source px and finds a clean clone-patch source in the same bar. `run_ffmpeg_reel` applies clone-patch overlays (multi-rect) and falls back to chained `delogo` for rects without a patch; full-frame videos fall back to classic `detect_watermark_region()` (`detect_watermark_regions()` returns rect list; `wm_rect_list()` normalizes single/list inputs). Manual `wm_coords` single rect or list still accepted via API. If auto-detect fails → video made normally + note in job message.
7. **Remove audio** — `remove_audio` flag → `-an` in FFmpeg, output silent (sirf pure video).
8. **Gallery** — search/sort/share/delete/clear-all, custom confirm modal + toast, stats chips.
9. **Multi-select ZIP** — Select mode checkboxes + ZIP of selected (`/zip-selected`); per-job ZIP (`/job/<id>/zip`).
10. **Persistence/UX** — `jobs.json` (keep 100, 7 days), `reels_meta.json`, refresh-safe active job resume, custom 404/413/500, `/health`, safe-URL checks, atomic writes, upload 500 MB limit.
11. **Fonts** — `static/fonts/Hind-Regular.ttf` + `Hind-Medium.ttf` (OFL, license file included).
12. **Reel Toolkit (Dec 27)** — `/toolkit` page + `/api/toolkit` listing 21 curated GitHub repos from `toolkit_repos.json` (AI Video & Skills, Animation & 3D, Core Engine, APIs & Data). Search + category filter (`static/js/toolkit.js`); nav links on home/gallery; 3 new unit tests. Source: Instagram @skipthesub_ai reel. Public-apis repo added Dec 28.
14. **CapCut-style Editor (Dec 29)** — `/editor` page (`templates/editor.html`, `static/css/editor.css`, `static/js/editor.js`): media upload (video/photo/audio → `editor_assets/`, gitignored), multi-clip timeline with trim/split/reorder/duplicate/delete, live preview stage with text overlays + CSS filter preview, filters (none/warm/cool/vivid/cinematic/bw/vintage), transitions (none/fade/slide/circle via xfade+acrossfade 0.35s), text layers (text/start/end/size/color/position + 5 styles: subtle/glass/bold/neon/highlight), **auto captions generator** (textarea lines → evenly distributed captions, max 20), **online trending music search** (iTunes India most-played RSS + Search API 30s previews; `/editor/music/search`, `/editor/music/add` downloads into `editor_assets/` with host whitelist + 15MB cap + 10 min cache), own music upload + volume + mute original, blur background, aspect 9:16/1:1/16:9, 1080p export via `/editor/export` → `run_editor_job()` → `reels/<id>_edit.mp4` (JOBS mode `editor`). Routes: `/editor`, `/editor/upload`, `/editor/asset/<file>`, `/editor/music/search`, `/editor/music/add`, `/editor/export`. Helpers: `editor_asset_kind`, `normalize_editor_project`, `build_editor_text_filter`, `search_editor_music`, `download_music_preview`, `run_editor_job`. E2E: 2 clips + fade + warm + Hindi text + music → 5.65s 1080×1920 MP4 ✅; trending music preview add + 5 caption styles + cinematic → 5.0s 1080×1920 MP4 ✅; 55 unit tests pass.
18. **180s single/range cap + icon-above-handle delogo (Dec 31)** — `MAX_SINGLE_SEC`/`MAX_CLIP_SEC` 120 → 180 (UI max 180, range clip pill 180, single duration khali = pura video max 180s). `_detect_watermark_items()` ab corner top-zone (cx≤0.30/≥0.70, cy≤0.35) ke handle rects ko `max(60, rh*1.2)` px upar extend karta hai taaki handle ke upar baitha Insta/social icon bhi delogo se hat jaye. E2E: 121s HEVC video (Insta icon + @MEDLY_KANAK18 top-right) → single full 121.09s reel, icon+handle dono clean.
15. **Watermark removal fix + Extra Icon Clean (Dec 29)** — User ka uploaded reel (`editor_assets/8394aaf6_VID_20261227_045928_943.mp4`, 1080×1920 HEVC, top/bottom green letterbox bars) par purana Instagram watermark (`@DUCK.68603088` + icon, top-right/bottom-left alternate) remove nahi ho raha tha kyunki old detector letterbox static ratio >0.60 par bail kar deta tha. Ab `_detect_watermark_items()` letterbox-aware multi-region detect karta hai (14 frames, transient vs persistent masks, title columns trim, clean clone-patch source) aur `run_ffmpeg_reel` clone-patch overlays (ya fallback `delogo` chain) lagata hai. E2E verified: old watermark top-right aur bottom-left fully clean, original title `True friendship` preserved. `deep_clean` (default ON, UI checkbox "🔍 Extra Icon Clean") adds `_detect_white_overlay_rects()`: near-white overlay clusters (Insta/social icon + @handle) border zones (cx<=0.30/>=0.70 ya cy<=0.20/>=0.80) mein detect karta hai — alternating (2..75% frames) aur persistent corner icons; letterbox bars wale rects bar detector ko chhod deta hai (precise clone-patch), baaki `delogo` se hate hain. `deep_clean` param `/upload` → `run_job` → `_detect_watermark_items` tak jata hai. E2E full-frame synthetic: alternating white icon top-right delogo se clean, center title safe.
16. **Speed improvements (Dec 29)** — `_sample_rgb_arrays` default count 18 → 14, per-frame timeout 12 → 10s (slow frames skipped with `-noaccurate_seek` fallback). `build_blur_bg_filter()` now blurs at 1/4 resolution (bw=w//4, bh=h//4, gblur sigma=5) and upscales — visually same, much faster on phone. `run_ffmpeg_reel()` skips blur bg entirely when input aspect is within 4% of 9:16 (`aspect_close`, `use_blur`) — output video is pixel-identical to full-frame at 1080×1920 and saves a full-frame blur+overlay. Fixed `_detect_watermark_items()` merge bug (was using `mw/mh` as right/bottom coords after first merge); `_detect_white_overlay_rects` white threshold 160 → 200 to avoid picking dull video content. E2E on user's 78.8s HEVC reel: detect 8.3s, full render 85.9s (was ~4+ min), old watermark gone, title + `Alok_kumar_56_` present. 57 unit tests pass.
17. **Editor History + Volume + Auto Edit (Dec 29)** — `/editor`:
   - **History**: `record_editor_history()` saves finished exports + project + asset metadata to `editor_history.json` (gitignored, max 40); `get_editor_history()` merges file + backfills done `editor` jobs from `jobs.json` (old export `fc643cb7_edit.mp4` turant show hota hai). Routes: `GET /editor/history`, `GET /editor/history/<job_id>`, `POST /editor/history/<job_id>/reuse` (copy reel → editor_assets as asset), `DELETE /editor/history/<job_id>` (history se hatao; JOBS me `history_dismissed`). UI preview column me History card (preview/download/Edit again/Timeline/remove) + draft auto-save localStorage `reelmaker_editor_draft` (restore on load; `+ New` reset).
   - **Volume**: `original_volume` (0–2.0, default 1.0) slider + `normalize_audio` (`dynaudnorm=f=250:g=15`) toggle in Audio tab; `amix` ab `normalize=0` (pehle original half ho jata tha music ke saath); preview video volume/muted sync. `video_fade`/`audio_fade` booleans (fade in/out 0.4–0.7s) applied in `run_editor_job`. Blur bg editor chain bhi quarter-res (`gblur=sigma=5` then bilinear upscale).
   - **Auto Edit (12 automatic steps)**: `POST /editor/auto` → `auto_edit_project(project, watermark, add_music)` → returns `{project, steps, music_meta}`; UI `⚡ Auto Edit` button (`runAutoEdit`) applies result + exports. Steps: 9:16, blur bg, filter `auto` (`eq=contrast=1.08:saturation=1.15:brightness=0.015,unsharp=5:5:0.6`), fade transition (2+ clips), silence trim (`_detect_silence_trim` via ffmpeg `silencedetect`, leading/trailing max 2.5s), normalize audio, volume balance (orig 100%, music 22%), auto trending music if none (iTunes preview, ~4–9s, graceful skip offline), video+audio fade, auto title overlay (from title/clip name), saved watermark handle (`reelmaker_watermark` localStorage, glass style top-left), 1080p export + history save. E2E verified: 4s clip + music → 12 steps, export 1080×1920 4.0s, history + reuse + delete clean; 60 unit tests pass.
18. **PWA app name + saved watermark naam (Dec 29)** — `/manifest.webmanifest` (name/short_name "Reel Maker", standalone, scope "/", icons 180/192/512 in `static/icons/`), `/sw.js` (network-passthrough SW, no cache), `templates/_head_pwa.html` included in all page heads (manifest, apple-touch-icon, apple-mobile-web-app-title "Reel Maker", SW register). Page titles now "Reel Maker". `static/js/app.js` saves watermark/handle input in localStorage key `reelmaker_watermark` and auto-fills it on next open. 57 unit tests pass.
13. **MAX_CLIP_SEC 90 → 120** (app.py working-tree change kept): range/single lengths UI already listed 120 sec.

### Tested Facts
- YouTube podcast `https://youtu.be/4Vz6L8B73i4` (2h55m) → 3 auto shorts (~31s, 1080×1920), kept in `reels/ac57bb15_short1..3.mp4` as samples.
- Range test: `0:15 → 1:05`, clip 30s → 2 cuts × 25s (starts 15s, 40s); `0.25 → 0.75` min, clip 60s → 1 × 30s.
- Single test: `start_time=20, duration=6` → 6.0s reel.
- Error cases verified: start past video length, end ≤ start, bad format, >12 range clips, invalid ZIP selection.
- Font tofu bug fixed: `MiSansDevanagariVF.ttf` has no Latin letters → always keep Hind fonts as first choice.

## 3. Commands

```bash
cd ~/projects/reel-maker
./run.sh start|stop|restart|status|logs
python3 -m py_compile app.py
node --check static/js/app.js && node --check static/js/gallery.js
python3 -m unittest discover -s tests -v
curl -s http://127.0.0.1:8000/health
```

- **Restart after backend/frontend edits:** `./run.sh restart` (never rely on auto-reload; debug reloader destroys in-memory jobs).
- **NEVER `pkill -f app.py`** — pattern matches own shell; use `./run.sh stop`.
- After frontend changes ask user to **hard refresh** browser (phone caches old JS/CSS).
- Tests: create synthetic video with `ffmpeg -f lavfi -i testsrc ... -f lavfi -i sine ...`, upload via `curl -F`, poll `/job/<id>`, verify `ffprobe` 1080×1920, then **delete test reels** via `POST /delete/<file>` and remove temp files. Keep the 3 sample reels untouched.

## 4. Code Map (app.py)

- Helpers: `allowed_file`, `safe_upload_filename`, `is_safe_public_url`, `parse_time_input`, `build_range_clips`, `wrap_title`.
- Text: `pick_font(bold=False)` → local Hind fonts first (Latin+Devanagari), then system fallbacks; `build_drawtext_filter` (title, 44px), `build_watermark_filter` (32px top-left).
- Render: `run_ffmpeg_reel(input, output, start, duration, title=None, add_blur=True, watermark=None, remove_wm=False, wm_coords=None, remove_audio=False)` → atomic temp output (`<out>.tmp.mp4`), H.264 CRF 24 + AAC 128k + faststart, 1080×1920. `remove_wm`+`wm_coords` (single rect / list of rects / list of `{rect, patch}` items) adds clone-patch overlays and/or a chained `delogo` filter; `remove_audio` adds `-an`.
- Audio: `analyze_audio_energy` (mono 8kHz s16le pipe, 0.5s RMS), `find_highlights` (legacy/tests), `build_auto_clips` (auto mode — splits whole video into `num_clips` equal parts, snaps cuts to quiet frames), `_evenly_spaced_clips`.
- Download: `download_from_url` (yt-dlp format `bv*[height<=480][ext=mp4]+ba[ext=m4a]/bv*[height<=480]+ba/b[height<=480]/b`, `merge_output_format=mp4`, `js_runtimes={'node': {}}`, `noplaylist`, retries 2) → urllib fallback for direct video URLs.
- Jobs: `JOBS` + `JOBS_LOCK`, `JOBS_FILE=jobs.json`, `META_FILE=reels_meta.json`, `update_job`, `save_jobs`, `run_job`, `start_url_job`. Modes: `auto` (`num_clips` 1–5; length auto = video/num_clips, no cap), `single` (`duration`, `start_time` sec), `range` (`range_start`, `range_end`, `clip_len` 8–120 clamped, max 12 cut reels).
- Output names: auto `{job_id}_short{n}.mp4`, range `{job_id}_cut{n}.mp4`, single `{job_id}_reel.mp4`.
- ZIP: `_send_zip_of_reels(filenames, download_name)` validates through `_resolve_reel_path`; temp zip cleanup via `after_this_request`.
- Routes: `/`, `/editor`, `/editor/upload`, `/editor/asset/<file>`, `/editor/music/search`, `/editor/music/add`, `/editor/export`, `/editor/auto`, `/editor/history`, `/editor/history/<job_id>` (GET/DELETE), `/editor/history/<job_id>/reuse`,  `/upload`, `/job/<id>`, `/job/<id>/zip`, `/gallery`, `/toolkit`, `/api/toolkit`, `/preview/<file>`, `/reels/<file>`, `/zip-selected`, `/delete/<file>`, `/delete-all`, `/health`.
- Editor: `EDITOR_DIR=editor_assets/` (gitignored), `EDITOR_ASPECTS`, `EDITOR_FILTERS`, `EDITOR_TRANSITIONS`; `normalize_editor_project()`; `build_editor_text_filter()`; `run_editor_job()` builds filter_complex with scale/crop or blur-bg, color filter, concat/xfade, audio concat/acrossfade, anullsrc for silent clips, amix music, drawtext texts; output `reels/<job_id>_edit.mp4`; frontend `templates/editor.html` + `static/js/editor.js` + `static/css/editor.css` (preview uses sequential video/image + CSS filter + HTML text overlay; export polls `/job/<id>`). Nav links to `/editor` on home/gallery/toolkit.
- Toolkit: `load_toolkit()` reads `toolkit_repos.json` (validates `https://github.com/` URLs); template `templates/toolkit.html` + `static/js/toolkit.js` (search + category filter).
- Frontend: `templates/index.html` + `static/js/app.js` (mode switching, `parseRangeTime`, `formatClock`, `updateRangePreview`, submit/Polling, resume via localStorage `reelmaker_active_job`); `templates/gallery.html` + `static/js/gallery.js` (filter/sort, select mode, multi-select ZIP, share, delete, clear-all); `templates/toolkit.html` + `static/js/toolkit.js`; `templates/error.html`; `static/css/style.css`.

## 5. Conventions & Gotchas

- Keep UI text Hinglish-friendly/Hindi-English mix; error messages user-facing Hinglish.
- Keep **copyright disclaimer** visible in UI and README: only own/authorized content.
- `run.sh` uses POSIX `#!/bin/sh` (Android has no `/usr/bin/env`). `tests/test_core.py` has 60 unit tests for pure helpers: `python3 -m unittest discover -s tests -v`; `node --check static/js/editor.js`.
- New text overlay fonts MUST cover Latin + Devanagari (Hind). Don't switch back to MiSansDevanagari alone.
- Backend limits/constants at top of `app.py` (`MAX_*`); mirror range validation in JS (`MAX_RANGE_CLIPS=12`) and unit tests.
- New files in `reels/` should get metadata via `set_reel_meta`; `list_reels()` merges `REEL_META` and ignores `.tmp.mp4`.
- Runtime files (`jobs.json`, `reels_meta.json`, `uploads/`, `reels/`, `server.log`, `.server.pid`) are gitignored — don't commit them.
- After tested changes: update README/AGENTS if behavior changes, `git add -A && git commit -m ... && git push origin main` (repo is the single `main` branch; previous pushes fast-forward).
- Don't break existing working flows: sample reels, watermark, Hindi titles, modes, gallery ZIP.
- For future features: keep endpoints/JSON shape backward compatible; add unit tests for pure helpers and do an E2E synthetic-video check.

## 6. Open Ideas / Backlog

- Captions/subtitles (Whisper or YouTube captions), hashtags/caption generator
- Logo image watermark, background music
- Per-job cancel + queue/worker, progress finer-grained
- Public deployment hardening (auth, rate limits, SSRF DNS checks, HTTPS)
- Playlist/batch URLs, 60fps / custom aspect ratios

## 7. Public-APIs / API Reel Notes (Dec 28)
- Added `public-apis` (github.com/public-apis/public-apis, 506k stars, MIT) to toolkit
  as repo #21 in new "APIs & Data" category. Commit 5203f21.
- `api_test.py` (project root) smoke-tests 5 free APIs from that list: cat (thecatapi),
  dog (dog.ceo), crypto (coingecko) work; jokes (503 down), quotes (needs free api-ninjas key).
- `reels/crypto_demo.mp4` = first API-data reel: 20s 1080x1920, live BTC/ETH from coingecko
  via FFmpeg drawtext (Hind fonts, dark bg). Commit e86366d.
- **Profit model = the reel's funnel**: public-apis is free (0 direct profit). Money comes
  from (a) building bot/automation on top of the free APIs and selling the service, or
  (b) audience growth — "Comment API → DM link" lead-magnet → followers → sponsorships/ads/
  course selling. 506k stars = proof of demand, not revenue.
