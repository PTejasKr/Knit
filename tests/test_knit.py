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
        self.assertEqual(len(ttfs), 9)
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
        warns = rv.validate_storyboard({
            "font_pair": "nope",
            "scenes": [{"type": "bad_scene", "transition": "bad_tr"}],
        })
        self.assertEqual(len(warns), 3)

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


if __name__ == "__main__":
    unittest.main()
