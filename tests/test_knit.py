#!/usr/bin/env python3
"""Zero-dependency unittest suite for Knit.

Run:
  python -m unittest discover -s tests -v
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
import wave
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "extras"))

import audio_vibe as av
import render_video as rv


class TestModulesAndPresets(unittest.TestCase):
    def test_all_5_modules_valid(self):
        for name in ("layouts", "animations", "backdrops", "transitions", "carousels"):
            data = rv.load_module(name)
            self.assertIsInstance(data, dict, f"Module {name} failed to load")
            self.assertGreater(len(data), 0, f"Module {name} is empty")

    def test_all_4_presets_valid(self):
        for name in ("minimal", "funky", "high_impact", "business"):
            p = rv.load_preset(name)
            self.assertEqual(p.get("name"), name)
            self.assertIn(p.get("font_pair"), rv.FONT_PAIRINGS)
            self.assertIn(p.get("vibe"), av.VIBE_PROFILES)

    def test_aspect_aliases_and_9_16_safe_zone(self):
        self.assertEqual(rv.resolve_aspect("landscape"), "16:9")
        self.assertEqual(rv.resolve_aspect("horizontal"), "16:9")
        self.assertEqual(rv.resolve_aspect("portrait"), "9:16")
        self.assertEqual(rv.resolve_aspect("vertical"), "9:16")
        self.assertEqual(rv.resolve_aspect("feed"), "4:5")
        self.assertEqual(rv.resolve_aspect("square"), "1:1")

        lay = rv.get_layout("9:16")
        sb = lay["safe_box"]
        # Universal TikTok/Reels/Shorts safe box must clear bottom 35% (y <= 0.65)
        self.assertLessEqual(sb["bottom"], 0.65)
        self.assertLessEqual(lay["caption_y"], sb["bottom"])
        self.assertGreaterEqual(lay["caption_y"], sb["top"])


class TestFontsAndLicenses(unittest.TestCase):
    def test_every_bundled_font_has_ofl_license_and_loads(self):
        ttfs = sorted((ROOT / "fonts").glob("*.ttf"))
        self.assertEqual(len(ttfs), 10)
        lic_dir = ROOT / "fonts" / "LICENSES"
        for ttf in ttfs:
            prefix = ttf.stem.split("-")[0]
            ofl = lic_dir / f"{prefix}-OFL.txt"
            self.assertTrue(ofl.exists(), f"Missing OFL license for {ttf.name}: {ofl}")
            self.assertIn("SIL OPEN FONT LICENSE", ofl.read_text(encoding="utf-8", errors="ignore"))
        for pair in ("swiss", "editorial", "brutalist"):
            for role in ("impact", "display", "body", "mono", "gothic"):
                f = rv.get_font(role, 36, pair=pair)
                self.assertIsNotNone(f)
        # Hindi / Devanagari fallback must resolve to Noto Sans Devanagari
        df = rv.pick_font_for_text(rv.get_font("display", 42), "नमस्ते दुनिया")
        self.assertIn("Devanagari", " ".join(df.getname()))
        self.assertIsNotNone(rv.has_unsupported_script("مرحبا"))


class TestRendererComponents(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.td = tempfile.TemporaryDirectory()
        cls.assets = Path(cls.td.name)
        Image.new("RGB", (640, 360), (40, 120, 180)).save(cls.assets / "sample.png")
        cls.cache = rv.AssetCache(cls.assets)
        cls.ren = rv.Renderer(640, 360, 30, cls.cache, "green",
                              preset=rv.load_preset("high_impact"), layout=rv.get_layout("16:9"))

    @classmethod
    def tearDownClass(cls):
        cls.cache.close()
        cls.td.cleanup()

    def test_all_9_shapes_render(self):
        img = Image.new("RGB", (180, 180), (120, 200, 90))
        for sh in rv.SHAPES:
            out = rv.shaped_clipping(img, shape=sh, rim_px=4, shadow=True)
            self.assertEqual(out.mode, "RGBA")
            self.assertGreater(out.width, 180)

    def test_all_11_scenes_render_nonempty(self):
        words = [{"word": "Hello", "start": 0.0, "end": 0.4}, {"word": "world", "start": 0.4, "end": 0.9}]
        for stype in sorted(rv.KNOWN_SCENES):
            sc = {"type": stype, "image": "sample.png", "title": "Test Title", "subtitle": "Sub", "value": "90%"}
            fr = self.ren.render_scene(sc, 0.5, 2.0, words, show_captions=True)
            self.assertEqual(fr.shape, (360, 640, 3))
            self.assertEqual(fr.dtype, np.uint8)
            self.assertGreater(int(fr.sum()), 0)

    def test_all_transitions_blend(self):
        a = np.full((180, 320, 3), 20, dtype=np.uint8)
        b = np.full((180, 320, 3), 230, dtype=np.uint8)
        for tr in sorted(rv.KNOWN_TRANSITIONS):
            out = rv.apply_transition(tr, a, b, 0.5)
            self.assertEqual(out.shape, a.shape)
            self.assertEqual(out.dtype, np.uint8)

    def test_validate_storyboard_catches_typos(self):
        errs, warns = rv.validate_storyboard({
            "aspect": "21:9",
            "font_pair": "nope",
            "scenes": [{"type": "bad_scene", "transition": "bad_tr", "narration": "ok"}],
        })
        self.assertEqual(len(errs), 4)
        self.assertTrue(any("21:9" in e for e in errs))
        l_errs, l_warns = rv.validate_storyboard({
            "aspect": "21:9",
            "font_pair": "nope",
            "scenes": [{"type": "bad_scene", "transition": "bad_tr", "narration": "ok"}],
        }, strict=False)
        self.assertEqual(len(l_errs), 1)
        self.assertEqual(len(l_warns), 3)
        _, n_warns = rv.validate_storyboard({
            "scenes": [{"type": "title_echo", "title": "No narration"}],
        })
        self.assertTrue(any("narration" in w.lower() for w in n_warns))
        self.assertTrue(any("ASSET SLOT" in w for w in n_warns))
        _, no_tts_warns = rv.validate_storyboard({
            "scenes": [{"type": "stat_slam", "value": "10x", "narration": ""}],
        }, check_narration=False)
        self.assertTrue(any("narration" in w.lower() for w in no_tts_warns))

    def test_validate_missing_image_and_long_narration(self):
        with tempfile.TemporaryDirectory() as td:
            long_text = " ".join(["word"] * 400)
            errs, warns = rv.validate_storyboard({
                "scenes": [{"type": "title_echo", "image": "DOES_NOT_EXIST.PNG", "narration": long_text}],
            }, assets_dir=Path(td))
            self.assertTrue(any("DOES_NOT_EXIST.PNG" in e for e in errs))
            self.assertTrue(any("400 words" in w for w in warns))
            errs_cap, _ = rv.validate_storyboard({
                "max_duration": 30,
                "scenes": [{"type": "stat_slam", "value": "10", "narration": long_text}],
            }, assets_dir=Path(td))
            self.assertTrue(any("max_duration" in e for e in errs_cap))

    def test_caption_pages_merge_orphan(self):
        words = [{"word": f"w{i}", "start": i * 0.2, "end": (i + 1) * 0.2} for i in range(7)]
        pages = rv.build_caption_pages(words, max_words=6, max_dur_s=1.8, max_chars=40)
        self.assertGreaterEqual(len(pages), 1)
        last_len = pages[-1][1] - pages[-1][0]
        self.assertNotEqual(last_len, 1, "Trailing 1-word orphan should be merged or avoided")


class TestAudioAndSRT(unittest.TestCase):
    def test_beat_prosody_varies_by_scene(self):
        r_hook, p_hook, _ = av.beat_prosody("curiosity", {"type": "title_echo"}, 0, 4)
        r_diag, _, pause_diag = av.beat_prosody("curiosity", {"type": "diagram_rays"}, 2, 4)
        self.assertNotEqual(r_hook, r_diag)
        self.assertGreater(pause_diag, 0.24)
        self.assertTrue(p_hook.endswith("Hz"))

    def test_sidechain_duck_reduces_volume_under_speech(self):
        sr = 16000
        n = sr * 4
        t = np.arange(n, dtype=np.float32) / sr
        bed = 0.2 * np.sin(2 * np.pi * 220 * t)
        voice = np.zeros(n, dtype=np.float32)
        voice[sr:sr * 3] = 0.3
        ducked = av.apply_sidechain_duck(bed, voice, sr, duck_db=-12.0)
        rms_raw = float(np.sqrt(np.mean(bed[sr + 2000:sr * 3 - 2000] ** 2)))
        rms_dk = float(np.sqrt(np.mean(ducked[sr + 2000:sr * 3 - 2000] ** 2)))
        self.assertLess(rms_dk, rms_raw * 0.45)

    def test_silent_loudnorm_returns_anull(self):
        with tempfile.TemporaryDirectory() as td:
            wav = Path(td) / "silent.wav"
            with wave.open(str(wav), "wb") as w:
                w.setnchannels(2)
                w.setsampwidth(2)
                w.setframerate(48000)
                w.writeframes(np.zeros(48000 * 2, dtype=np.int16).tobytes())
            self.assertEqual(rv.measure_loudnorm(wav), "anull")

    def test_write_srt_creates_valid_cues(self):
        with tempfile.TemporaryDirectory() as td:
            srt = Path(td) / "test.srt"
            rv.write_srt(srt, [0.0], [{"words": [
                {"word": "Hello", "start": 0.0, "end": 0.4},
                {"word": "Knit", "start": 0.4, "end": 0.9},
            ]}])
            txt = srt.read_text(encoding="utf-8")
            self.assertIn("-->", txt)
            self.assertIn("Hello Knit", txt)

    def test_synthesize_strict_tts_flags_silent_fallback(self):
        with tempfile.TemporaryDirectory() as td:
            # Force edge failure with offline disabled -> must emit silent_fallback status loudly
            import unittest.mock as mock
            with mock.patch.object(rv, "_synth_edge", side_effect=RuntimeError("offline")):
                recs = rv.synthesize_scene_audio(
                    [{"type": "stat_slam", "narration": "Test line."}],
                    Path(td), "en-US-AndrewMultilingualNeural", "+0%",
                    use_tts=True, tts_engine="edge",
                )
            self.assertEqual(recs[0]["tts_status"], "silent_fallback")


class TestEndToEndCLI(unittest.TestCase):
    """Real subprocess CLI checks: failure exit codes + full rendered MP4 & audio-peak verification."""

    def _run_cli(self, *args: str):
        import subprocess
        return subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "render_video.py"), *args],
            capture_output=True, text=True, timeout=90,
        )

    def test_cli_fails_loudly_on_bad_inputs(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            (d / "assets").mkdir()
            # 1) Missing image -> exit 3
            sb = d / "missing.json"
            sb.write_text(json.dumps({"scenes": [{"type": "title_echo", "image": "DOES_NOT_EXIST.PNG"}]}), encoding="utf-8")
            r = self._run_cli(str(sb), str(d / "m.mp4"), "--no-tts", "--preview")
            self.assertEqual(r.returncode, 3, r.stderr)
            self.assertIn("DOES_NOT_EXIST.PNG", r.stderr)

            # 2) Bad aspect ratio -> exit 1
            sb2 = d / "aspect.json"
            sb2.write_text(json.dumps({"aspect": "21:9", "scenes": [{"type": "stat_slam", "value": "1"}]}), encoding="utf-8")
            r2 = self._run_cli(str(sb2), str(d / "a.mp4"), "--no-tts", "--preview")
            self.assertEqual(r2.returncode, 1, r2.stderr)
            self.assertIn("21:9", r2.stderr)

            # 3) Unknown scene type -> exit 1
            sb3 = d / "badscene.json"
            sb3.write_text(json.dumps({"scenes": [{"type": "nonexistent_template"}]}), encoding="utf-8")
            r3 = self._run_cli(str(sb3), str(d / "b.mp4"), "--no-tts", "--preview")
            self.assertEqual(r3.returncode, 1, r3.stderr)
            self.assertIn("nonexistent_template", r3.stderr)

            # 4) All structured/JSON/type crash & silent-success paths -> clean ERROR (no Python Traceback!)
            bad_cases = [
                ("nonexistent_file.json", None, 1, "not found"),
                ("bad_json.json", '{"scenes": [}', 1, "Malformed JSON"),
                ("list_root.json", '[{"type":"stat_slam"}]', 1, "JSON object"),
                ("obj_scenes.json", '{"scenes": {}}', 1, "JSON array"),
                ("str_scene.json", '{"scenes": ["hello"]}', 1, "JSON object"),
                ("fps_str.json", '{"fps": "abc", "scenes": [{"type":"stat_slam"}]}', 1, "fps"),
                ("fps_neg.json", '{"fps": -5, "scenes": [{"type":"stat_slam"}]}', 1, "fps"),
                ("fps_zero.json", '{"fps": 0, "scenes": [{"type":"stat_slam"}]}', 1, "fps"),
                ("aspect_null.json", '{"aspect": null, "scenes": [{"type":"stat_slam"}]}', 1, "null"),
                ("missing_type.json", '{"scenes": [{"value": "1"}]}', 1, "missing required field"),
                ("typo_key.json", '{"scenes": [{"type": "stat_slam", "narations": "oops"}]}', 1, "did you mean 'narration'"),
                ("bogus_preset.json", '{"preset": "bogus", "scenes": [{"type":"stat_slam"}]}', 1, "Unknown preset"),
                ("captions_str.json", '{"captions": "yes", "scenes": [{"type":"stat_slam"}]}', 1, "boolean"),
                ("missing_music.json", '{"music_track": "nope.mp3", "scenes": [{"type":"stat_slam"}]}', 3, "music_track"),
            ]
            for fname, content, exp_rc, needle in bad_cases:
                fp = d / fname
                if content is not None:
                    fp.write_text(content, encoding="utf-8")
                res = self._run_cli(str(fp), str(d / "x.mp4"), "--no-tts", "--preview")
                self.assertEqual(res.returncode, exp_rc, f"{fname}: rc={res.returncode} stderr={res.stderr}")
                self.assertIn(needle, res.stderr, f"{fname}: missing {needle!r} in {res.stderr}")
                self.assertNotIn("Traceback", res.stderr, f"{fname}: leaked Python traceback!")

            # 5) Corrupt image (text saved as .png) & directory-as-image -> exit 3
            (d / "assets" / "corrupt.png").write_text("not an image", encoding="utf-8")
            (d / "assets" / "adir.png").mkdir()
            for img_name in ("corrupt.png", "adir.png"):
                sbc = d / f"{img_name}.json"
                sbc.write_text(json.dumps({"scenes": [{"type": "title_echo", "image": img_name}]}), encoding="utf-8")
                rc_ = self._run_cli(str(sbc), str(d / "c.mp4"), "--no-tts", "--preview")
                self.assertEqual(rc_.returncode, 3, f"{img_name}: {rc_.stderr}")
                self.assertNotIn("Traceback", rc_.stderr)

            # 6) Non-.mp4 output extension (.avi) -> exit 1
            sb_ok = d / "ok.json"
            sb_ok.write_text(json.dumps({"scenes": [{"type": "stat_slam", "value": "1"}]}), encoding="utf-8")
            r_avi = self._run_cli(str(sb_ok), str(d / "out.avi"), "--no-tts", "--preview")
            self.assertEqual(r_avi.returncode, 1, r_avi.stderr)
            self.assertIn(".avi", r_avi.stderr)

    def test_default_tts_failure_aborts_with_exit_2(self):
        import unittest.mock as mock
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            (d / "assets").mkdir()
            sb = d / "tts.json"
            sb.write_text(json.dumps({"scenes": [{"type": "stat_slam", "value": "1", "narration": "Needs voice."}]}), encoding="utf-8")
            out_mp4 = d / "t.mp4"
            with mock.patch.object(sys, "argv", ["render_video.py", str(sb), str(out_mp4), "--tts-engine", "edge", "--preview"]), \
                 mock.patch.object(rv, "_synth_edge", side_effect=RuntimeError("unreachable")):
                rc = rv.main()
            self.assertEqual(rc, 2)
            self.assertFalse(out_mp4.exists())

    def test_full_video_render_streams_and_audio_peaks(self):
        import re
        import shutil
        import subprocess
        if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
            self.skipTest("ffmpeg/ffprobe not installed")
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            (d / "assets").mkdir()
            Image.new("RGB", (640, 360), (24, 32, 48)).save(d / "assets" / "hero.png")
            out_mp4 = d / "final.mp4"
            sb = d / "storyboard.json"
            sb.write_text(json.dumps({
                "preset": "high_impact",
                "aspect": "landscape",
                "scenes": [
                    {"type": "title_echo", "image": "hero.png", "title": "E2E Test",
                     "narration": "Testing full video output and audio loudness."},
                    {"type": "stat_slam", "transition": "split_invert", "value": "OK",
                     "unit": "Verified", "narration": "Audio peaks stay clean."},
                ],
            }), encoding="utf-8")

            tts_flag = ["--tts-engine", "offline"] if (
                sys.platform.startswith("win")
                or (sys.platform == "darwin" and shutil.which("say"))
                or shutil.which("espeak-ng") or shutil.which("espeak")
            ) else ["--no-tts"]
            r = self._run_cli(str(sb), str(out_mp4), *tts_flag, "--preview")
            self.assertEqual(r.returncode, 0, r.stdout + "\n" + r.stderr)
            self.assertTrue(out_mp4.exists() and out_mp4.stat().st_size > 10_000)
            self.assertTrue((d / ".render_cache" / "qa_sheet.jpg").exists())
            self.assertTrue((d / ".render_cache" / "timeline.json").exists())

            pr = subprocess.run(
                ["ffprobe", "-v", "error", "-show_entries",
                 "stream=codec_name,color_space,color_primaries,color_transfer,channels,sample_rate",
                 "-of", "compact=p=0:nk=1", str(out_mp4)],
                capture_output=True, text=True, check=True,
            ).stdout
            self.assertIn("bt709|bt709|bt709", pr)
            self.assertIn("aac|48000|2", pr)

            vd = subprocess.run(
                ["ffmpeg", "-i", str(out_mp4), "-af", "volumedetect", "-f", "null", "-"],
                capture_output=True, text=True,
            ).stderr
            m_mean = re.search(r"mean_volume:\s*([-0-9.]+)\s*dB", vd)
            m_max = re.search(r"max_volume:\s*([-0-9.]+)\s*dB", vd)
            self.assertIsNotNone(m_mean, vd)
            self.assertIsNotNone(m_max, vd)
            self.assertGreater(float(m_mean.group(1)), -45.0, f"Audio too quiet: {vd}")
            self.assertLessEqual(float(m_max.group(1)), 0.0, f"Audio clipping: {vd}")


class TestFontPairingAndImageGen(unittest.TestCase):
    def test_font_module_and_dynamic_pairing(self):
        from unittest.mock import patch
        import font_pairing as fp
        data = rv.load_module("fonts")
        self.assertIn("pairings", data)
        self.assertIn("editing_techniques", data)
        self.assertGreaterEqual(len(fp.list_all_pairings()), 7)

        cls = fp.classify_font("Georgia")
        self.assertEqual(cls["class_id"], "serif_editorial")
        ok, _ = fp.check_pair_harmony("serif_editorial", "humanist_grotesk")
        self.assertTrue(ok)
        bad, msg = fp.check_pair_harmony("serif_editorial", "serif_editorial")
        self.assertFalse(bad)
        self.assertIn("compete", msg.lower())

        def _fake_find(query, prefer_bold=True):
            q = str(query).strip().lower()
            if q == "georgia":
                return {"family": "Georgia", "path": "/mock/Georgia.ttf", "source": "os"}
            if q == "calibri":
                return {"family": "Calibri", "path": "/mock/Calibri.ttf", "source": "os"}
            return None

        # Deterministic check independent of host OS fonts
        with patch.object(fp, "find_font_file", side_effect=_fake_find):
            spec = fp.synthesize_font_pair("Georgia+Calibri")
            self.assertEqual(spec["technique"], "editorial_authority")
            self.assertTrue(spec["matched_any"])
            self.assertEqual(spec["warnings"], [])

        # Missing-font fallback must report warnings cleanly instead of crashing
        with patch.object(fp, "find_font_file", return_value=None):
            fb = fp.synthesize_font_pair("Georgia+Calibri")
            self.assertFalse(fb["matched_any"])
            self.assertEqual(fb["_origin"], "fallback")
            self.assertTrue(fb["warnings"])

    def test_image_gen_delta_prompt_and_head_tail_qa(self):
        import generate_images as gi
        full = gi.compile_visual_prompt("Stone archway", style="oil_classical", perspective="2_point")
        self.assertFalse(full["delta_mode"])
        delta = gi.compile_visual_prompt("unused", style="oil_classical", has_head_ref=True, delta="dolly in 2m")
        self.assertTrue(delta["delta_mode"])
        self.assertIn("dolly in 2m", delta["prompt"])

        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            sb = {
                "preset": "high_impact",
                "aspect": "16:9",
                "world_bible": {"style": "oil_classical", "perspective": "2_point", "lighting": "rembrandt"},
                "scenes": [
                    {"type": "title_echo", "title": "Anchor", "image_prompt": "Wide monolith", "visual": {"role": "anchor"}},
                    {"type": "media_showcase", "title": "Tail", "image_prompt": "Closer view", "visual": {"role": "tail", "delta": "dolly in", "chain_from_prev": True}},
                ],
            }
            res = gi.ensure_storyboard_images(sb, d / "assets", engine="procedural", qa_continuity=True, match_tone=0.25)
            self.assertEqual(len(res), 2)
            self.assertEqual(res[1]["qa"]["status"], "PASS")
            self.assertTrue((d / "assets" / "continuity.json").exists())
            mismatch = d / "mismatch.png"
            gi.generate_image("High key tower", mismatch, engine="procedural", style="minimal_studio", perspective="3_point_low", lighting="studio_clean")
            bad = gi.evaluate_head_tail_qa(res[0]["path"], mismatch, aspect="16:9")
            self.assertEqual(bad["status"], "FAIL")

    def test_color_science_and_english_subtitle_default(self):
        import color_grade as cg
        cat = rv.load_module("color_science")
        self.assertGreaterEqual(len(cat.get("profiles") or {}), 6)
        raw = np.full((64, 64, 3), 120, dtype=np.uint8)
        raw[:16, :, :] = 15   # shadow band
        raw[-16:, :, :] = 245 # highlight band
        self.assertTrue(np.array_equal(cg.ColorGrader("neutral").apply(raw), raw))
        graded = cg.ColorGrader("editorial_noir").apply(raw)
        self.assertEqual(graded.shape, raw.shape)
        self.assertEqual(graded.dtype, np.uint8)
        # Cool split-tone shadows lift blue above red; highlight roll-off stays <= 255
        self.assertGreater(int(graded[4, 4, 2]), int(graded[4, 4, 0]))
        self.assertLessEqual(int(graded.max()), 255)

        # Hindi narration with subtitle_en keeps English captions by default!
        with tempfile.TemporaryDirectory() as td:
            recs = rv.synthesize_scene_audio(
                [{"type": "title_echo", "narration": "नमस्ते दुनिया यह डेमो है", "subtitle_en": "Hello world this is a demo."}],
                Path(td), "en-US-AndrewMultilingualNeural", "+0%",
                use_tts=False, narration_lang="hi", subtitle_lang="en",
            )
            self.assertEqual(recs[0]["subtitle_lang"], "en")
            shown = " ".join(w["word"] for w in recs[0]["words"])
            self.assertEqual(shown, "Hello world this is a demo.")

        # Preflight warnings: non-English narration missing subtitle_en + weak intro hook
        errs, warns = rv.validate_storyboard({
            "scenes": [
                {"type": "title_echo", "narration": "Hi everyone today I will show my app."},
                {"type": "stat_slam", "value": "1", "narration": "यह हिंदी नैरेशन है।"},
            ]
        }, strict=True)
        self.assertEqual(errs, [])
        self.assertTrue(any("weak intro hook" in w for w in warns), warns)
        self.assertTrue(any("subtitle_en" in w for w in warns), warns)

    def test_mcp_server_protocol_and_tools(self):
        import mcp_server as ms
        init = ms.handle_message({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        self.assertEqual(init["result"]["protocolVersion"], "2024-11-05")
        self.assertEqual(init["result"]["serverInfo"]["name"], "knit")
        self.assertIsNone(ms.handle_message({"jsonrpc": "2.0", "method": "notifications/initialized"}))

        tlist = ms.handle_message({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        names = {t["name"] for t in tlist["result"]["tools"]}
        self.assertTrue({"knit_list_styles", "knit_pair_font", "knit_validate_storyboard",
                         "knit_generate_images", "knit_grade_image", "knit_render_video"}.issubset(names))

        call = ms.handle_message({"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                                  "params": {"name": "knit_list_styles", "arguments": {}}})
        self.assertFalse(call["result"]["isError"])
        payload = json.loads(call["result"]["content"][0]["text"])
        self.assertIn("oil_classical", payload["visual_styles"])
        self.assertIn("editorial_noir", payload["color_profiles"])
        self.assertIn("swiss", payload["font_pairs"])

        err = ms.handle_message({"jsonrpc": "2.0", "id": 4, "method": "nope/method"})
        self.assertEqual(err["error"]["code"], -32601)

    def test_qa_failsafes_debug_tag_emoji_platform_hw_offline_tts(self):
        import io
        import os
        import unittest.mock as mock
        import generate_images as gi

        # 1) Emoji/symbol detection warns before rendering blank boxes
        self.assertEqual(rv.has_unsupported_script("Ship it 🚀"), "Emoji/Symbol")
        self.assertEqual(rv.has_unsupported_script("Done ✅"), "Emoji/Symbol")
        _, warns = rv.validate_storyboard({"scenes": [{"type": "title_echo", "title": "Launch 🚀", "narration": "Go."}]})
        self.assertTrue(any("Emoji/Symbol" in w for w in warns), warns)

        # 2) Procedural images have NO debug tag unless debug_overlay=True
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            p_clean = d / "clean.png"
            p_dbg = d / "dbg.png"
            gi.generate_image("Monolith", p_clean, engine="procedural", style="editorial_collage", perspective="3_point_low", debug_overlay=False)
            gi.generate_image("Monolith", p_dbg, engine="procedural", style="editorial_collage", perspective="3_point_low", debug_overlay=True)
            a_clean = np.asarray(Image.open(p_clean).convert("RGB"))
            a_dbg = np.asarray(Image.open(p_dbg).convert("RGB"))
            # Top-left badge region differs ONLY when debug_overlay=True
            self.assertGreater(float(np.mean(np.abs(a_clean[:44, :260].astype(float) - a_dbg[:44, :260].astype(float)))), 5.0)
            # 3) --require-api-images fails fast when no API key is present
            with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "", "GOOGLE_API_KEY": "", "FAL_KEY": ""}, clear=False):
                with self.assertRaises(RuntimeError) as ctx:
                    gi.generate_image("Hero", d / "fail.png", engine="auto", allow_procedural_fallback=False)
                self.assertIn("IMAGE_GEN_ERROR", str(ctx.exception))

        # 4) --platform reel sets default 9:16 aspect
        self.assertEqual(rv.PLATFORM_EXPORTS["reel"]["aspect"], "9:16")
        self.assertEqual(rv.PLATFORM_EXPORTS["tiktok"]["aspect"], "9:16")
        self.assertEqual(rv.PLATFORM_EXPORTS["youtube"]["aspect"], "16:9")

        # 5) detect_hw_encoder returns None cleanly when encoder probe fails (no crash!)
        rv._HW_ENCODER_PROBED = False
        rv._HW_ENCODER_CACHE = None
        rv._WARNED_HW_ENCODERS.clear()
        with mock.patch("subprocess.run") as mrun:
            mrun.side_effect = [
                mock.Mock(returncode=0, stdout=" V..... h264_nvenc NVIDIA NVENC\n", stderr=""),
                mock.Mock(returncode=1, stdout="", stderr="Cannot load libcuda.so.1"),
            ]
            self.assertIsNone(rv.detect_hw_encoder())
            # Second call hits cache with zero extra warnings/probes
            self.assertIsNone(rv.detect_hw_encoder())
            self.assertEqual(mrun.call_count, 2)

        # 6) Offline TTS error message names missing espeak-ng/espeak on Linux
        with tempfile.TemporaryDirectory() as td:
            with mock.patch.object(sys, "platform", "linux"), mock.patch("shutil.which", return_value=None):
                ok = rv._synth_offline("Hello", Path(td) / "o.wav")
            self.assertFalse(ok)
            self.assertIn("espeak", rv._LAST_OFFLINE_TTS_ERROR)

    def test_audit_bugfix_regressions(self):
        import shutil
        import subprocess
        import unittest.mock as mock

        # 1) max_duration invalid types & fonts non-dict yield clean errors (no traceback)
        for bad_md in ("abc", -10, True):
            errs, _ = rv.validate_storyboard({"max_duration": bad_md, "scenes": [{"type": "stat_slam", "value": "1"}]})
            self.assertTrue(any("max_duration" in e for e in errs), f"{bad_md}: {errs}")
        errs_f, _ = rv.validate_storyboard({"fonts": "not-a-dict", "scenes": [{"type": "stat_slam", "value": "1"}]})
        self.assertTrue(any("'fonts'" in e for e in errs_f), errs_f)

        # 2) edge-tts exception message surfaced in rec['tts_error']
        with tempfile.TemporaryDirectory() as td:
            with mock.patch.object(rv, "_synth_edge", side_effect=RuntimeError("TLS handshake reset")):
                recs = rv.synthesize_scene_audio(
                    [{"type": "stat_slam", "narration": "Hello."}],
                    Path(td), "en-US-AndrewMultilingualNeural", "+0%",
                    use_tts=True, tts_engine="edge",
                )
            self.assertIn("TLS handshake reset", recs[0]["tts_error"])

        # 3) generate_images.py --storyboard honors 9:16 storyboard aspect when --aspect is omitted
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            sb_p = d / "sb.json"
            sb_p.write_text(json.dumps({
                "aspect": "9:16",
                "scenes": [{"type": "title_echo", "title": "Vert", "image_prompt": "Towering arch"}],
            }), encoding="utf-8")
            r = subprocess.run(
                [sys.executable, str(ROOT / "extras" / "generate_images.py"),
                 "--storyboard", str(sb_p), "--engine", "procedural"],
                capture_output=True, text=True, timeout=30,
            )
            self.assertEqual(r.returncode, 0, r.stderr)
            gen_imgs = list((d / "assets").glob("gen_*.png"))
            self.assertEqual(len(gen_imgs), 1)
            with Image.open(gen_imgs[0]) as im:
                self.assertLess(im.width, im.height, f"Expected portrait 9:16 image, got {im.size}")

        # 4) audio_vibe returns 96.0 BPM default on silence (not 160.0 argmax artifact)
        if shutil.which("ffmpeg"):
            with tempfile.TemporaryDirectory() as td:
                wav = Path(td) / "quiet.wav"
                with wave.open(str(wav), "wb") as wf:
                    wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(24000)
                    wf.writeframes(np.zeros(24000 * 2, dtype=np.int16).tobytes())
                info = av.analyze_audio_vibe(wav)
                self.assertEqual(info["tempo_bpm"], 96.0)

    def test_mcp_root_cache_hash_fallback_msg_and_emoji_strip(self):
        import io
        import os
        import unittest.mock as mock
        import generate_images as gi
        import mcp_server as ms

        # 1) MCP server strictly confines storyboard_path & output_path to ALLOWED_ROOT
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "proj"
            root.mkdir()
            outside = Path(td) / "outside.json"
            outside.write_text("{}", encoding="utf-8")
            old_root = ms.ALLOWED_ROOT
            try:
                ms.set_allowed_root(root)
                r_bad = ms.handle_message({"jsonrpc": "2.0", "id": 10, "method": "tools/call",
                                           "params": {"name": "knit_validate_storyboard", "arguments": {"storyboard_path": str(outside)}}})
                self.assertTrue(r_bad["result"]["isError"])
                self.assertIn("Access denied", r_bad["result"]["content"][0]["text"])
                r_trav = ms.handle_message({"jsonrpc": "2.0", "id": 11, "method": "tools/call",
                                            "params": {"name": "knit_render_video", "arguments": {"storyboard_path": "ok.json", "output_path": "../escape.mp4"}}})
                self.assertTrue(r_trav["result"]["isError"])
                self.assertIn("Access denied", r_trav["result"]["content"][0]["text"])
                # Fal upload is BLOCKED by default without allow_fal_upload=True!
                sb_in = root / "sb.json"
                sb_in.write_text(json.dumps({"scenes": [{"type": "title_echo", "title": "A", "image_prompt": "B"}]}), encoding="utf-8")
                r_fal = ms.handle_message({"jsonrpc": "2.0", "id": 12, "method": "tools/call",
                                           "params": {"name": "knit_generate_images", "arguments": {"storyboard_path": str(sb_in), "engine": "fal"}}})
                self.assertTrue(r_fal["result"]["isError"])
                self.assertIn("FAL_UPLOAD_BLOCKED", r_fal["result"]["content"][0]["text"])
                # Explicitly passing allow_fal_upload=True permits calling the generator
                with mock.patch.object(gi, "ensure_storyboard_images", return_value=[]) as mgen:
                    r_fal_ok = ms.handle_message({"jsonrpc": "2.0", "id": 13, "method": "tools/call",
                                                  "params": {"name": "knit_generate_images", "arguments": {"storyboard_path": str(sb_in), "engine": "fal", "allow_fal_upload": True}}})
                self.assertFalse(r_fal_ok["result"]["isError"])
                self.assertTrue(mgen.call_args.kwargs["allow_fal_upload"])
            finally:
                ms.set_allowed_root(old_root)

        # 2) Cache key checks GENERATOR_VERSION + prompt; force regenerates; fallback warns clearly
        with tempfile.TemporaryDirectory() as td:
            out_p = Path(td) / "plate.png"
            err_buf = io.StringIO()
            with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "", "GOOGLE_API_KEY": "", "FAL_KEY": ""}, clear=False), \
                 mock.patch.object(sys, "stderr", err_buf):
                r1 = gi.generate_image("Red lighthouse", out_p, engine="auto")
            self.assertFalse(r1["cached"])
            self.assertIn("does NOT depict your prompt", err_buf.getvalue())
            r2 = gi.generate_image("Red lighthouse", out_p, engine="procedural")
            self.assertTrue(r2["cached"])
            r3 = gi.generate_image("Blue mountain", out_p, engine="procedural")
            self.assertFalse(r3["cached"])
            self.assertNotEqual(r2["hash"], r3["hash"])
            r4 = gi.generate_image("Blue mountain", out_p, engine="procedural", force=True)
            self.assertFalse(r4["cached"])

        # 3) Emoji stripped from burned-in text while preserved in .srt subtitles
        self.assertEqual(rv._strip_emoji("Ship it 🚀 Fast ✅"), "Ship it Fast")
        with tempfile.TemporaryDirectory() as td:
            srt = Path(td) / "e.srt"
            rv.write_srt(srt, [0.0], [{"words": [
                {"word": "Launch", "start": 0.0, "end": 0.4},
                {"word": "🚀", "start": 0.4, "end": 0.8},
            ]}])
            self.assertIn("🚀", srt.read_text(encoding="utf-8"))

    def test_fal_error_handling_emoji_english_mcp_img_escape_and_strict_slot(self):
        import io
        import os
        import subprocess
        import urllib.error
        import unittest.mock as mock
        import generate_images as gi
        import mcp_server as ms

        # 1) Fal blocks upload by default; with allow_fal_upload=True, network failure returns clean RuntimeError (NO traceback)
        with tempfile.TemporaryDirectory() as td:
            with mock.patch.dict(os.environ, {"FAL_KEY": "fake-key", "GEMINI_API_KEY": "", "GOOGLE_API_KEY": "", "KNIT_ALLOW_FAL_UPLOAD": ""}, clear=False), \
                 mock.patch("urllib.request.urlopen", side_effect=urllib.error.URLError("offline")) as murl:
                # Without consent: blocked BEFORE urlopen is ever called!
                with self.assertRaises(RuntimeError) as ctx_blk:
                    gi.generate_image("Mountain", Path(td) / "blk.png", engine="fal")
                self.assertIn("FAL_UPLOAD_BLOCKED", str(ctx_blk.exception))
                self.assertEqual(murl.call_count, 0)
                # With explicit allow_fal_upload=True: network failure raises clean IMAGE_GEN_ERROR
                with self.assertRaises(RuntimeError) as ctx:
                    gi.generate_image("Mountain", Path(td) / "f.png", engine="fal", allow_fal_upload=True)
                self.assertIn("IMAGE_GEN_ERROR", str(ctx.exception))
                self.assertIn("fal failed", str(ctx.exception))
                # engine='auto' with allow_procedural_fallback=True falls back cleanly instead of uploading or crashing
                rec = gi.generate_image("Mountain", Path(td) / "fb.png", engine="auto", allow_procedural_fallback=True, allow_fal_upload=True)
                self.assertTrue(rec["procedural_fallback"])
                self.assertIn("fal failed", rec["fallback_reason"])

        # 2) English narration with emoji MUST NOT trigger non-English warning
        _, warns = rv.validate_storyboard({
            "scenes": [{"type": "stat_slam", "value": "1", "narration": "Ship it 🚀 today."}]
        })
        self.assertFalse(any("non-English" in w for w in warns), warns)
        self.assertTrue(any("Emoji/Symbol" in w for w in warns), warns)

        # 3) MCP blocks path escape INSIDE storyboard JSON (e.g. image: "../../secret.png") before render
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "proj"
            (root / "assets").mkdir(parents=True)
            sb = root / "sb.json"
            sb.write_text(json.dumps({
                "scenes": [{"type": "title_echo", "title": "Hi", "image": "../../secret.png", "narration": "Hello."}]
            }), encoding="utf-8")
            old_root = ms.ALLOWED_ROOT
            try:
                ms.set_allowed_root(root)
                r1 = ms.handle_message({"jsonrpc": "2.0", "id": 20, "method": "tools/call",
                                        "params": {"name": "knit_validate_storyboard", "arguments": {"storyboard_path": str(sb)}}})
                self.assertTrue(r1["result"]["isError"])
                self.assertIn("Access denied", r1["result"]["content"][0]["text"])
                r2 = ms.handle_message({"jsonrpc": "2.0", "id": 21, "method": "tools/call",
                                        "params": {"name": "knit_render_video", "arguments": {"storyboard_path": str(sb)}}})
                self.assertTrue(r2["result"]["isError"])
                self.assertIn("Access denied", r2["result"]["content"][0]["text"])
            finally:
                ms.set_allowed_root(old_root)

        # 4) Hardware encoder warning strips raw ffmpeg text (prints clean reason, no 'libcuda.so.1')
        rv._HW_ENCODER_PROBED = False
        rv._HW_ENCODER_CACHE = None
        rv._WARNED_HW_ENCODERS.clear()
        err_buf = io.StringIO()
        with mock.patch("subprocess.run") as mrun, mock.patch.object(sys, "stderr", err_buf):
            mrun.side_effect = [
                mock.Mock(returncode=0, stdout=" V..... h264_nvenc NVIDIA NVENC\n", stderr=""),
                mock.Mock(returncode=1, stdout="", stderr="Cannot load libcuda.so.1"),
            ]
            self.assertIsNone(rv.detect_hw_encoder())
        self.assertIn("CUDA/NVENC driver unavailable", err_buf.getvalue())
        self.assertNotIn("libcuda.so.1", err_buf.getvalue())

        # 5) --no-placeholders / --strict reject 'ASSET SLOT' scenes with exit code 3
        with tempfile.TemporaryDirectory() as td:
            sb = Path(td) / "slot.json"
            sb.write_text(json.dumps({"scenes": [{"type": "title_echo", "title": "No img", "narration": "Test."}]}), encoding="utf-8")
            r = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "render_video.py"), str(sb), str(Path(td) / "o.mp4"),
                 "--no-placeholders", "--no-tts", "--preview"],
                capture_output=True, text=True, timeout=30,
            )
            self.assertEqual(r.returncode, 3, r.stderr)
            self.assertIn("ASSET SLOT", r.stderr)
            # --strict also rejects empty narration with exit code 2 when TTS is enabled
            sb_en = Path(td) / "empty_narr.json"
            sb_en.write_text(json.dumps({"scenes": [{"type": "stat_slam", "value": "1"}]}), encoding="utf-8")
            r_sn = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "render_video.py"), str(sb_en), str(Path(td) / "e.mp4"),
                 "--strict-narration", "--tts-engine", "offline", "--preview"],
                capture_output=True, text=True, timeout=30,
            )
            self.assertEqual(r_sn.returncode, 2, r_sn.stderr)
            self.assertIn("NARRATION_WARNING", r_sn.stderr)
            # --strict rejects ASSET SLOT with exit code 3
            r_st = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "render_video.py"), str(sb), str(Path(td) / "s.mp4"),
                 "--strict", "--no-tts", "--preview"],
                capture_output=True, text=True, timeout=30,
            )
            self.assertEqual(r_st.returncode, 3, r_st.stderr)


class TestUsabilityUX(unittest.TestCase):
    def test_doctor_init_validate_only_and_mcp_parity(self):
        import subprocess
        import mcp_server as mcp

        # 1) --doctor returns structured readiness without crashing
        info = rv.run_doctor(probe_hw=False)
        for k in ("ready", "ffmpeg", "ffprobe", "core_packages", "pil_raqm_hindi_shaping", "api_keys_configured"):
            self.assertIn(k, info)

        # 2) --init scaffolds starter project, refuses overwrite, and --validate-only creates NO mp4
        with tempfile.TemporaryDirectory() as td:
            proj = Path(td) / "demo_proj"
            r_init = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "render_video.py"),
                 "--init", str(proj), "--platform", "reel", "--preset", "minimal"],
                capture_output=True, text=True, timeout=30,
            )
            self.assertEqual(r_init.returncode, 0, r_init.stderr)
            sb_p = proj / "storyboard.json"
            self.assertTrue(sb_p.exists() and (proj / "assets").is_dir())
            sb_d = json.loads(sb_p.read_text(encoding="utf-8"))
            self.assertEqual(sb_d["aspect"], "9:16")
            self.assertEqual(sb_d["preset"], "minimal")

            r_dup = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "render_video.py"), "--init", str(proj)],
                capture_output=True, text=True, timeout=30,
            )
            self.assertNotEqual(r_dup.returncode, 0)

            r_val = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "render_video.py"), str(proj), "--validate-only"],
                capture_output=True, text=True, timeout=30,
            )
            self.assertEqual(r_val.returncode, 0, r_val.stderr)
            self.assertIn("VALID:", r_val.stdout)
            self.assertFalse((proj / "output.mp4").exists())

        # 3) Bundled sample storyboard matches its 30 fps setting and passes --validate-only
        sample = ROOT / "examples" / "sample_storyboard.json"
        self.assertNotIn("24 fps", sample.read_text(encoding="utf-8"))
        r_smp = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "render_video.py"), str(sample), "--validate-only"],
            capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(r_smp.returncode, 0, r_smp.stderr)

        # 4) MCP tools list includes knit_doctor, knit_init_project, and validate_only parity
        t_names = {t["name"] for t in mcp.TOOLS}
        self.assertTrue({"knit_doctor", "knit_init_project", "knit_render_video"}.issubset(t_names))
        rv_tool = next(t for t in mcp.TOOLS if t["name"] == "knit_render_video")
        for prop in ("validate_only", "hw", "no_tts", "no_sfx", "allow_silent_tts", "allow_placeholders", "lenient", "with_image_gen"):
            self.assertIn(prop, rv_tool["inputSchema"]["properties"])


class TestLeanCore(unittest.TestCase):
    def test_core_render_never_imports_extras_or_autoruns_image_gen(self):
        import subprocess
        import unittest.mock as mock
        import mcp_server as mcp

        # 1) Fresh Python process importing render_video + running validate_storyboard + Renderer(default)
        #    must NOT import any optional extras module!
        code = (
            f"import sys; sys.path.insert(0, r'{ROOT / 'scripts'}'); "
            "import render_video as rv; "
            "from pathlib import Path; "
            "errs, _ = rv.validate_storyboard({'font_pair': 'swiss', 'scenes': [{'type': 'stat_slam', 'value': '10x', 'narration': 'Hi.'}]}); "
            "assert not errs, errs; "
            "r = rv.Renderer(640, 360, 30, rv.AssetCache(Path('.'))); "
            "assert r.grader is None; "
            "loaded = [m for m in ('generate_images', 'font_pairing', 'color_grade', 'fetch_images') if m in sys.modules]; "
            "assert not loaded, f'Lean core leaked optional imports: {loaded}'; "
            "print('LEAN_CORE_OK')"
        )
        p = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=30)
        self.assertEqual(p.returncode, 0, p.stdout + "\n" + p.stderr)
        self.assertIn("LEAN_CORE_OK", p.stdout)

        # 2) Storyboard with image_prompt must NOT auto-run generate_images without --with-image-gen
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            sb_p = d / "sb.json"
            sb_p.write_text(json.dumps({
                "aspect": "16:9",
                "scenes": [{"type": "title_echo", "title": "Draft", "image_prompt": "Stone arch", "narration": "Test."}],
            }), encoding="utf-8")
            r = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "render_video.py"), str(sb_p), str(d / "out.mp4"),
                 "--no-tts", "--no-sfx", "--preview"],
                capture_output=True, text=True, timeout=60,
            )
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("extras/generate_images.py", r.stderr)
            self.assertFalse((d / "assets").exists() and any((d / "assets").glob("gen_*.png")))

        # 3) MCP server exposes strictly the 4 core tools when extras/ is absent
        with mock.patch.object(mcp, "_has_extra", return_value=False):
            names = {t["name"] for t in mcp._active_tools()}
            self.assertEqual(names, {"knit_doctor", "knit_init_project", "knit_validate_storyboard", "knit_render_video"})

    def test_knit_broad_cli_commands(self):
        import subprocess
        cli = [sys.executable, str(ROOT / "scripts" / "knit.py")]
        for sub, needle in [
            (["--help"], "voice"),
            (["voice"], "Offline TTS"),
            (["extras"], "images"),
            (["check", str(ROOT / "examples" / "sample_storyboard.json")], "VALID:"),
        ]:
            r = subprocess.run([*cli, *sub], capture_output=True, text=True, timeout=30)
            self.assertEqual(r.returncode, 0, r.stdout + "\n" + r.stderr)
            self.assertIn(needle, r.stdout)
        bad = subprocess.run([*cli, "bogus_cmd"], capture_output=True, text=True, timeout=15)
        self.assertNotEqual(bad.returncode, 0)


if __name__ == "__main__":
    unittest.main()
