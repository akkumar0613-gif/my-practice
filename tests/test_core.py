"""Unit tests for pure helpers in Reel Maker (no server / ffmpeg needed).

Run:  cd ~/projects/reel-maker && python3 -m unittest discover -s tests -v
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app  # noqa: E402


class UploadHelperTests(unittest.TestCase):
    def test_allowed_file(self):
        self.assertTrue(app.allowed_file("clip.mp4"))
        self.assertTrue(app.allowed_file("clip.MOV"))
        self.assertTrue(app.allowed_file("clip.webm"))
        self.assertFalse(app.allowed_file("clip.exe"))
        self.assertFalse(app.allowed_file("noextension"))

    def test_safe_upload_filename_strips_traversal(self):
        self.assertEqual(app.safe_upload_filename("../../etc/passwd"), "etc_passwd.mp4")
        self.assertEqual(app.safe_upload_filename("a/b/c.MOV"), "a_b_c.mov")
        self.assertEqual(app.safe_upload_filename(".hidden.mp4"), "hidden.mp4")

    def test_safe_upload_filename_forces_allowed_extension(self):
        self.assertEqual(app.safe_upload_filename("evil.exe"), "evil.mp4")
        self.assertEqual(app.safe_upload_filename("noext"), "noext.mp4")

    def test_safe_upload_filename_handles_spaces_and_unicode(self):
        self.assertEqual(app.safe_upload_filename("my video (1).mp4"), "my_video_1.mp4")
        # Non-ASCII stem is dropped by secure_filename, but extension stays valid.
        self.assertTrue(app.allowed_file(app.safe_upload_filename("पॉडकास्ट.mp4")))

    def test_empty_name(self):
        self.assertEqual(app.safe_upload_filename(""), "video.mp4")


class UrlSafetyTests(unittest.TestCase):
    def test_public_https_urls_allowed(self):
        for url in (
            "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            "https://youtu.be/4Vz6L8B73i4",
            "http://example.com/video.mp4",
        ):
            ok, msg = app.is_safe_public_url(url)
            self.assertTrue(ok, f"{url} -> {msg}")

    def test_rejects_non_http_and_empty(self):
        for url in ("", None, "ftp://example.com/a.mp4", "file:///etc/passwd",
                    "javascript:alert(1)", "https://example.com/" + "a" * 2100):
            ok, _ = app.is_safe_public_url(url)
            self.assertFalse(ok, f"should reject {url!r}")

    def test_rejects_local_and_private_hosts(self):
        for url in (
            "http://localhost:8000/",
            "http://localhost.localdomain/x",
            "http://printer.local/x",
            "http://127.0.0.1/x",
            "http://10.0.0.5/x",
            "http://192.168.1.10/x",
            "http://172.16.0.1/x",
            "http://169.254.169.254/latest/meta-data/",
            "http://[::1]/x",
        ):
            ok, _ = app.is_safe_public_url(url)
            self.assertFalse(ok, f"should reject {url!r}")

    def test_rejects_missing_host(self):
        ok, _ = app.is_safe_public_url("https:///path")
        self.assertFalse(ok)


class TimeInputTests(unittest.TestCase):
    def test_plain_minutes(self):
        self.assertEqual(app.parse_time_input("29"), 1740.0)
        self.assertEqual(app.parse_time_input("32"), 1920.0)
        self.assertEqual(app.parse_time_input("29.5"), 1770.0)
        self.assertEqual(app.parse_time_input("0.25"), 15.0)
        self.assertEqual(app.parse_time_input(" 30 "), 1800.0)

    def test_suffixes_and_comma_decimal(self):
        self.assertEqual(app.parse_time_input("29m"), 1740.0)
        self.assertEqual(app.parse_time_input("29 min"), 1740.0)
        self.assertEqual(app.parse_time_input("29 minutes"), 1740.0)
        self.assertEqual(app.parse_time_input("29,5"), 1770.0)

    def test_clock_formats(self):
        self.assertEqual(app.parse_time_input("29:30"), 1770.0)
        self.assertEqual(app.parse_time_input("1:02:03"), 3723.0)
        self.assertEqual(app.parse_time_input("0:05"), 5.0)

    def test_invalid_inputs(self):
        for raw in (None, "", "   ", "abc", "-5", "1:2:3:4", "29:75", "1:75:00", "nan", "inf"):
            self.assertIsNone(app.parse_time_input(raw), f"should reject {raw!r}")

    def test_zero_is_valid(self):
        self.assertEqual(app.parse_time_input("0"), 0.0)
        self.assertEqual(app.parse_time_input("0:00"), 0.0)


class RangeClipTests(unittest.TestCase):
    def test_exact_minute_range(self):
        self.assertEqual(
            app.build_range_clips(1740, 1920, 60),
            [(1740.0, 60.0), (1800.0, 60.0), (1860.0, 60.0)],
        )

    def test_smaller_clip_gives_more_reels(self):
        clips = app.build_range_clips(1740, 1920, 30)
        self.assertEqual(len(clips), 6)
        self.assertTrue(all(abs(d - 30.0) < 0.01 for _, d in clips))
        self.assertAlmostEqual(sum(d for _, d in clips), 180.0, delta=0.05)

    def test_uneven_split_distributes_evenly(self):
        clips = app.build_range_clips(1740, 1920, 45)
        self.assertEqual(len(clips), 4)
        self.assertTrue(all(abs(d - 45.0) < 0.05 for _, d in clips))

    def test_tail_is_merged_not_leftover(self):
        clips = app.build_range_clips(1740, 1910, 60)  # 170s -> 3 x 56.67s
        self.assertEqual(len(clips), 3)
        self.assertAlmostEqual(sum(d for _, d in clips), 170.0, delta=0.05)

    def test_max_180s_clip(self):
        clips = app.build_range_clips(0, 300, 999)
        self.assertEqual(len(clips), 2)
        self.assertTrue(all(d <= 180.0 for _, d in clips))

    def test_min_8s_clip(self):
        clips = app.build_range_clips(0, 40, 1)  # clamped to 8s -> 5 reels
        self.assertEqual(len(clips), 5)

    def test_too_many_clips_rejected(self):
        with self.assertRaises(Exception) as cm:
            app.build_range_clips(0, 500, 30)
        self.assertIn("bahut lambi", str(cm.exception))

    def test_too_short_range_rejected(self):
        with self.assertRaises(Exception) as cm:
            app.build_range_clips(10, 10.5, 30)
        self.assertIn("kam se kam", str(cm.exception))

    def test_clips_are_consecutive_and_cover_range(self):
        clips = app.build_range_clips(15, 65, 30)
        self.assertEqual(clips[0][0], 15.0)
        for (s1, d1), (s2, _) in zip(clips, clips[1:]):
            self.assertAlmostEqual(s1 + d1, s2, delta=0.02)
        last_start, last_dur = clips[-1]
        self.assertAlmostEqual(last_start + last_dur, 65.0, delta=0.05)


class TitleAndFilterTests(unittest.TestCase):
    def test_wrap_title_empty(self):
        self.assertEqual(app.wrap_title(""), "")
        self.assertEqual(app.wrap_title("   "), "")

    def test_wrap_title_short(self):
        self.assertEqual(app.wrap_title("Exam Cut Test"), "Exam Cut Test")

    def test_wrap_title_hindi_short(self):
        t = "पॉडकास्ट हाइलाइट Shorts #1"
        self.assertEqual(app.wrap_title(t), t)

    def test_wrap_title_max_three_lines(self):
        out = app.wrap_title("word " * 30)
        lines = out.split("\n")
        self.assertEqual(len(lines), 3)
        self.assertTrue(all(len(line) <= 28 for line in lines))
        self.assertTrue(lines[-1].endswith("…"))

    def test_wrap_title_max_length(self):
        out = app.wrap_title("x" * 200, width=200, max_lines=1)
        self.assertLessEqual(len(out.rstrip("…")), app.MAX_TITLE_LEN + 1)

    def test_escape_filter_path(self):
        self.assertEqual(
            app.escape_filter_path("/a b/x:y'z,w\\v"),
            "/a b/x\\:y\\'z\\,w\\\\v",
        )

    def test_drawtext_and_watermark_filters(self):
        font = app.pick_font()
        self.assertIsNotNone(font)
        self.assertTrue(os.path.isfile(font))
        title_f = app.build_drawtext_filter("/tmp/t.txt")
        wm_f = app.build_watermark_filter("/tmp/w.txt")
        self.assertIn("drawtext=", title_f)
        self.assertIn("textfile=", title_f)
        self.assertIn("fontfile=", title_f)
        self.assertIn("x=(w-text_w)/2", title_f)
        self.assertIn("x=40:y=56", wm_f)
        self.assertIn("fontfile=", wm_f)

    def test_pick_font_prefers_bundled_hind(self):
        regular = app.pick_font(bold=False)
        medium = app.pick_font(bold=True)
        self.assertEqual(os.path.basename(regular), "Hind-Regular.ttf")
        self.assertEqual(os.path.basename(medium), "Hind-Medium.ttf")


class HighlightPickerTests(unittest.TestCase):
    def test_empty_energies_falls_back_evenly(self):
        clips = app.find_highlights([], 0.5, 100, 30, 3)
        self.assertEqual(len(clips), 3)

    def test_zero_energy_falls_back(self):
        clips = app.find_highlights([0.0] * 200, 0.5, 100, 30, 2)
        self.assertEqual(len(clips), 2)

    def test_silent_audio_fallback_is_evenly_spaced(self):
        self.assertEqual(
            app._evenly_spaced_clips(100, 30, 3),
            [(0.0, 30), (35.0, 30), (70.0, 30)],
        )
        self.assertEqual(app._evenly_spaced_clips(10, 30, 3), [(0.0, 10)])

    def test_picks_loud_sections_over_silence(self):
        energies = [0.01] * 20 + [1.0] * 20 + [0.01] * 20 + [0.8] * 20 + [0.01] * 20
        clips = app.find_highlights(energies, 0.5, 50, 8, 2)
        self.assertEqual(len(clips), 2)
        # Around 10s (loud) and around 30s (second loud), not in silence.
        self.assertTrue(any(7 <= s <= 12 for s, _ in clips), clips)
        self.assertTrue(any(27 <= s <= 32 for s, _ in clips), clips)
        # Non-overlapping
        (s1, d1), (s2, d2) = sorted(clips)
        self.assertLessEqual(s1 + d1, s2)

    def test_short_video_single_clip(self):
        clips = app.find_highlights([0.5] * 10, 0.5, 5, 30, 3)
        self.assertEqual(clips, [(0.0, 5.0)])


class AutoClipTests(unittest.TestCase):
    def test_single_clip_is_full_video_no_cap(self):
        # 5 min video, 1 short -> poori video ek reel, no 60/120s cut.
        self.assertEqual(app.build_auto_clips(300, 1), [(0.0, 300.0)])
        self.assertEqual(app.build_auto_clips(75, 1), [(0.0, 75.0)])

    def test_three_clips_cover_full_video_evenly(self):
        clips = app.build_auto_clips(300, 3)
        self.assertEqual(len(clips), 3)
        self.assertEqual(sum(d for _, d in clips), 300.0)
        self.assertTrue(all(abs(d - 100.0) < 0.05 for _, d in clips))
        self.assertEqual(clips[0][0], 0.0)
        self.assertEqual(clips[-1][0] + clips[-1][1], 300.0)

    def test_each_clip_longer_than_60s_when_video_long(self):
        clips = app.build_auto_clips(360, 3)
        self.assertEqual(len(clips), 3)
        self.assertTrue(all(d > 60 for _, d in clips), clips)

    def test_short_video_reduces_count(self):
        self.assertEqual(app.build_auto_clips(10, 3), [(0.0, 10.0)])
        self.assertEqual(len(app.build_auto_clips(20, 3)), 2)

    def test_cuts_snap_to_quiet_frames(self):
        # 60s video, 2 parts -> target cut 30s. Quiet frame at 28s wins.
        energies = [0.8] * 56 + [0.0] * 8 + [0.8] * 56  # 0.5s frames
        clips = app.build_auto_clips(60, 2, energies, 0.5)
        self.assertEqual(len(clips), 2)
        self.assertAlmostEqual(clips[0][1], 28.0, delta=0.01)
        self.assertAlmostEqual(sum(d for _, d in clips), 60.0, delta=0.02)

    def test_invalid_inputs(self):
        self.assertEqual(app.build_auto_clips(0, 3), [(0.0, 1.0)])
        clips = app.build_auto_clips(120, 99)
        self.assertEqual(len(clips), 5)


class EditorHelperTests(unittest.TestCase):
    def test_editor_filter_and_transition_presets(self):
        self.assertIn("none", app.EDITOR_FILTERS)
        self.assertIn("warm", app.EDITOR_FILTERS)
        self.assertIn("cinematic", app.EDITOR_FILTERS)
        self.assertEqual(app.EDITOR_FILTERS["none"], "")
        self.assertIn("fade", app.EDITOR_TRANSITIONS)
        self.assertNotIn("fade", app.EDITOR_ASPECTS)
        self.assertEqual(app.EDITOR_ASPECTS["9:16"], (1080, 1920))

    def test_editor_text_filter(self):
        f = app.build_editor_text_filter(
            "/tmp/x.txt",
            {"text": "hi", "start": 1, "end": 2, "x": 0.5, "y": 0.8,
             "size": 48, "color": "#ff0000", "bold": True},
            1080,
        )
        self.assertTrue(f.startswith("drawtext="))
        self.assertIn("fontsize=48", f)
        self.assertIn("fontcolor=0xff0000", f)
        self.assertIn("enable='between(t,1.000,2.000)'", f)
        self.assertIn("fontfile=", f)

    def test_normalize_editor_project_errors(self):
        _, err = app.normalize_editor_project(None)
        self.assertTrue(err)
        _, err = app.normalize_editor_project({"clips": []})
        self.assertTrue(err)
        _, err = app.normalize_editor_project({
            "clips": [{"asset": "missing_file_xyz.mp4", "duration": 5}]
        })
        self.assertTrue(err)

    def test_editor_text_styles(self):
        self.assertEqual(app.EDITOR_TEXT_STYLES, ("subtle", "glass", "bold", "neon", "highlight"))
        base = {"text": "hi", "start": 0, "end": 1, "x": 0.5, "y": 0.8,
                "size": 48, "color": "#ffe066", "bold": True}
        glass = app.build_editor_text_filter("/tmp/x.txt", {**base, "style": "glass"}, 1080)
        self.assertIn("boxcolor=black@0.36", glass)
        hl = app.build_editor_text_filter("/tmp/x.txt", {**base, "style": "highlight"}, 1080)
        self.assertIn("boxcolor=0xffe066@0.95", hl)
        self.assertIn("fontcolor=0x0b1024", hl)
        neon = app.build_editor_text_filter("/tmp/x.txt", {**base, "style": "neon"}, 1080)
        self.assertIn("shadowcolor=0xffe066@0.9", neon)
        # unknown style falls back to subtle
        unk = app.build_editor_text_filter("/tmp/x.txt", {**base, "style": "wat"}, 1080)
        self.assertIn("fontcolor=0xffe066", unk)
        self.assertNotIn("box=1", unk)

    def test_music_url_allowed(self):
        self.assertTrue(app._music_url_allowed(
            "https://audio-ssl.itunes.apple.com/itunes-assets/AudioPreview211/v4/ab/cd/x.m4a"))
        self.assertFalse(app._music_url_allowed("http://audio-ssl.itunes.apple.com/x.m4a"))
        self.assertFalse(app._music_url_allowed("https://evil.com/x.m4a"))
        self.assertFalse(app._music_url_allowed("https://audio-ssl.itunes.apple.com.evil.com/x.m4a"))
        self.assertFalse(app._music_url_allowed("https://127.0.0.1/x.m4a"))
        self.assertFalse(app._music_url_allowed(""))

    def test_editor_asset_kind(self):
        self.assertEqual(app.editor_asset_kind("a.mp4"), "video")
        self.assertEqual(app.editor_asset_kind("a.mp3"), "audio")
        self.assertEqual(app.editor_asset_kind("a.PNG"), "image")
        self.assertEqual(app.editor_asset_kind("a.exe"), "")

    def test_editor_asset_display_name(self):
        self.assertEqual(app._editor_asset_display_name("abcd1234_my_reel.mp4"), "my reel")
        self.assertEqual(app._editor_asset_display_name("plain_name.mov"), "plain name")

    def test_editor_auto_filter_and_new_fields(self):
        self.assertIn("auto", app.EDITOR_FILTERS)
        self.assertIn("unsharp", app.EDITOR_FILTERS["auto"])
        # System python can generate a tiny clip for normalize/auto tests
        import shutil
        import subprocess
        import tempfile
        tmp = tempfile.mkdtemp(prefix="rm_test_auto_")
        try:
            asset = "testauto_abcd1234.mp4"
            dest = os.path.join(app.EDITOR_DIR, asset)
            fa = ("aevalsrc=0:d=0.8[a0];sine=frequency=440:duration=2[a1];"
                  "aevalsrc=0:d=0.8[a2];[a0][a1][a2]concat=n=3:v=0:a=1[a]")
            subprocess.run([
                "ffmpeg", "-y", "-v", "error", "-f", "lavfi",
                "-i", "testsrc=size=320x568:rate=30:duration=3.6",
                "-filter_complex", fa, "-map", "0:v", "-map", "[a]",
                "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-shortest", dest,
            ], check=True, timeout=60)
            project, err = app.normalize_editor_project({
                "clips": [{"asset": asset, "start": 0, "duration": 3.6}],
                "title": "Auto Test", "original_volume": 5, "normalize_audio": True,
                "video_fade": True, "audio_fade": True,
            })
            self.assertIsNone(err)
            self.assertEqual(project["original_volume"], 2.0)
            self.assertTrue(project["normalize_audio"])
            self.assertTrue(project["video_fade"])
            self.assertTrue(project["audio_fade"])
            # invalid volume falls back to 1.0
            bad, err2 = app.normalize_editor_project({
                "clips": [{"asset": asset}], "original_volume": "abc",
            })
            self.assertIsNone(err2)
            self.assertEqual(bad["original_volume"], 1.0)

            ns, nd, cut = app._detect_silence_trim(dest, 0.0, 3.6)
            self.assertGreater(cut, 0.5)
            self.assertGreater(ns, 0.3)
            self.assertLess(nd, 3.0)

            proj, steps, meta = app.auto_edit_project(
                project, watermark="Alok_test", add_music=False
            )
            self.assertIsNone(meta)
            self.assertEqual(len(steps), 12)
            self.assertEqual(proj["aspect"], "9:16")
            self.assertEqual(proj["filter"], "auto")
            self.assertTrue(proj["blur_bg"])
            self.assertTrue(proj["normalize_audio"])
            self.assertTrue(proj["video_fade"])
            self.assertTrue(proj["audio_fade"])
            self.assertEqual(proj["original_volume"], 1.0)
            self.assertLess(proj["clips"][0]["duration"], 3.0)
            texts = [t["text"] for t in proj["texts"]]
            self.assertIn("Auto Test", texts)
            self.assertIn("Alok_test", texts)
        finally:
            try:
                os.remove(os.path.join(app.EDITOR_DIR, "testauto_abcd1234.mp4"))
            except OSError:
                pass
            shutil.rmtree(tmp, ignore_errors=True)

    def test_editor_history_and_auto_routes(self):
        client = app.app.test_client()
        res = client.get("/editor/history")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertIsInstance(data.get("items"), list)
        self.assertEqual(client.get("/editor/history/nope123").status_code, 404)
        self.assertEqual(client.post("/editor/history/nope123/reuse").status_code, 404)
        self.assertEqual(client.delete("/editor/history/nope123").status_code, 404)
        res = client.post("/editor/auto", json={"clips": []})
        self.assertEqual(res.status_code, 400)
        html = client.get("/editor").get_data(as_text=True)
        self.assertIn("autoEditBtn", html)
        self.assertIn("editor-history", html)
        self.assertIn("originalVolume", html)
        self.assertIn("normalizeAudioToggle", html)


class WatermarkDetectionTests(unittest.TestCase):
    def test_normalize_wm_items(self):
        self.assertEqual(app.normalize_wm_items(None), [])
        self.assertEqual(
            app.normalize_wm_items((1, 2, 3, 4)),
            [{"rect": (1.0, 2.0, 3.0, 4.0), "patch": None}],
        )
        items = app.normalize_wm_items([
            {"rect": (1, 2, 3, 4), "patch": (5, 6)},
            (7, 8, 9, 10),
        ])
        self.assertEqual(items[0], {"rect": (1.0, 2.0, 3.0, 4.0), "patch": (5.0, 6.0)})
        self.assertIsNone(items[1]["patch"])
        self.assertEqual(
            app.wm_rect_list(items),
            [(1.0, 2.0, 3.0, 4.0), (7.0, 8.0, 9.0, 10.0)],
        )
        self.assertEqual(app.normalize_wm_items("bad"), [])

    def test_merge_wm_boxes(self):
        boxes = [(0, 0, 10, 10), (15, 0, 25, 10), (100, 100, 110, 110)]
        merged = app._merge_wm_boxes(boxes, gap_x=8, gap_y=8)
        self.assertEqual(len(merged), 2)
        self.assertEqual(merged[0], [0, 0, 25, 10])
        self.assertEqual(len(app._merge_wm_boxes(boxes, gap_x=2, gap_y=2)), 3)

    def test_detect_white_overlay_rects_any_corner(self):
        import numpy as np
        rng = np.random.default_rng(7)
        n, h, w = 18, 200, 120
        arr = rng.integers(25, 85, size=(n, h, w, 3)).astype(np.float32)
        # Alternating Instagram-style icon in top-right (present in 9/18 frames)
        for i in range(0, n, 2):
            arr[i, 10:22, 100:114, :] = 255
        # Always-on logo in top-left corner
        arr[:, 6:14, 6:16, :] = 250
        # Always-on centered title (must be preserved)
        arr[:, 88:102, 28:92, :] = 255
        # Moving bright blob inside the video area (must NOT be flagged)
        for i in range(n):
            x0 = (i * 7) % (w - 12)
            arr[i, 110:122, x0:x0 + 10, :] = 255
        rects = app._detect_white_overlay_rects(arr, 1.0, 1.0, w, h)
        self.assertGreaterEqual(len(rects), 2)

        def overlaps(r, x0, y0, x1, y1):
            rx, ry, rw, rh = r
            return rx < x1 and rx + rw > x0 and ry < y1 and ry + rh > y0

        self.assertTrue(any(overlaps(r, 100, 10, 114, 22) for r in rects))
        self.assertTrue(any(overlaps(r, 6, 6, 16, 14) for r in rects))
        self.assertFalse(any(overlaps(r, 28, 88, 92, 102) for r in rects))

    def test_detect_letterboxed_watermark_regions(self):
        import shutil
        import subprocess
        import tempfile
        if not shutil.which("ffmpeg"):
            self.skipTest("ffmpeg not available")
        try:
            import numpy  # noqa: F401
        except Exception:
            self.skipTest("numpy not available")
        tmp = tempfile.mkdtemp(prefix="rm_wmtest_")
        try:
            vid = os.path.join(tmp, "lb.mp4")
            vf = (
                "[1:v]noise=alls=60:allf=t[noisy];"
                "[0:v][noisy]overlay=0:96[bg];"
                "[bg]drawbox=x=30:y=480:w=130:h=30:color=white@0.95:t=fill[wm];"
                "[wm]drawbox=x=110:y=30:w=100:h=28:color=white@0.95:t=fill[out]"
            )
            cmd = [
                "ffmpeg", "-y", "-v", "error",
                "-f", "lavfi", "-i", "color=c=0x232707:s=320x568:d=2:r=12",
                "-f", "lavfi", "-i", "color=c=red:s=320x376:d=2:r=12",
                "-filter_complex", vf, "-map", "[out]",
                "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", vid,
            ]
            subprocess.run(cmd, check=True, timeout=60)
            items = app._detect_watermark_items(vid)
            self.assertEqual(len(items), 1)
            x, y, w, h = items[0]["rect"]
            # Must cover the bottom-left bar box (30,480)-(160,510)
            self.assertLessEqual(x, 30)
            self.assertLessEqual(y, 480)
            self.assertGreaterEqual(x + w, 160)
            self.assertGreaterEqual(y + h, 510)
            # Must NOT touch the centered top "title" box
            self.assertGreater(y, 100)
            self.assertIsNotNone(items[0]["patch"])
            self.assertEqual(app.detect_watermark_regions(vid), [items[0]["rect"]])
        finally:
            import shutil as _sh
            _sh.rmtree(tmp, ignore_errors=True)


class PwaManifestTests(unittest.TestCase):
    def test_manifest_has_reel_maker_name_and_icons(self):
        import json
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(base, "static", "manifest.webmanifest"), encoding="utf-8") as fh:
            data = json.load(fh)
        self.assertEqual(data["name"], "Reel Maker")
        self.assertEqual(data["short_name"], "Reel Maker")
        self.assertEqual(data["start_url"], "/")
        self.assertEqual(data["display"], "standalone")
        sizes = {icon["sizes"] for icon in data["icons"]}
        self.assertIn("192x192", sizes)
        self.assertIn("512x512", sizes)
        client = app.app.test_client()
        res = client.get("/manifest.webmanifest")
        self.assertEqual(res.status_code, 200)
        self.assertIn("Reel Maker", res.get_data(as_text=True))
        sw = client.get("/sw.js")
        self.assertEqual(sw.status_code, 200)
        home = client.get("/")
        self.assertIn('rel="manifest"', home.get_data(as_text=True))
        self.assertIn("Reel Maker", home.get_data(as_text=True))


class LimitConstantsTests(unittest.TestCase):
    def test_limits_present(self):
        self.assertEqual(app.MAX_RANGE_CLIPS, 12)
        self.assertEqual(app.MAX_SINGLE_SEC, 180)
        self.assertEqual(app.MAX_CLIPS, 5)
        self.assertEqual(app.MAX_TITLE_LEN, 80)
        self.assertEqual(app.MAX_FILE_SIZE_MB, 500)


class ToolkitDataTests(unittest.TestCase):
    def test_toolkit_has_21_valid_repos(self):
        repos = app.load_toolkit()
        self.assertEqual(len(repos), 21)
        self.assertEqual(len({r["url"] for r in repos}), 21)
        self.assertEqual(len({r["id"] for r in repos}), 21)
        for r in repos:
            self.assertTrue(r["url"].startswith("https://github.com/"), r)
            self.assertTrue(r["name"])
            self.assertTrue(r["category"])
            self.assertTrue(r["description"])
            self.assertTrue(r["reel_use"])

    def test_toolkit_includes_key_repos(self):
        urls = {r["url"] for r in app.load_toolkit()}
        for url in (
            "https://github.com/heygen-com/hyperframes",
            "https://github.com/Vincentwei1021/video-shotcraft",
            "https://github.com/FFmpeg/FFmpeg",
            "https://github.com/liabru/matter-js",
            "https://github.com/anthropics/skills",
            "https://github.com/public-apis/public-apis",
        ):
            self.assertIn(url, urls)

    def test_toolkit_routes(self):
        client = app.app.test_client()
        resp = client.get("/toolkit")
        self.assertEqual(resp.status_code, 200)
        html = resp.get_data(as_text=True)
        self.assertIn("Reel Toolkit", html)
        self.assertIn("HyperFrames", html)
        api = client.get("/api/toolkit")
        self.assertEqual(api.status_code, 200)
        self.assertEqual(len(api.get_json()["repos"]), 21)


if __name__ == "__main__":
    unittest.main()
