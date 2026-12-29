"""Unit tests for Spider Clock core modules (config, SVG paths, animation, time)."""

from __future__ import annotations

import datetime
import unittest

import numpy as np

from spider_clock.animation import (
    Animator,
    TimeController,
    bounce_in,
    bounce_out,
    ease_out_cubic,
    power1_out,
)
from spider_clock.config import (
    THEMES,
    parse_cli_args,
    parse_duration,
    parse_size,
    parse_time,
    resolve_theme_index,
)
from spider_clock.svg_paths import BBOX, MORPH, N_MORPH, PARSED, PATHS, morph


class TestConfigParsers(unittest.TestCase):
    def test_parse_time_valid(self) -> None:
        self.assertEqual(parse_time("09:07:07"), (9, 7, 7))
        self.assertEqual(parse_time("14:30"), (14, 30, 0))
        self.assertEqual(parse_time("00:00:00"), (0, 0, 0))
        self.assertEqual(parse_time("23:59:59"), (23, 59, 59))

    def test_parse_time_invalid(self) -> None:
        for bad in ("24:00:00", "12:60", "9", "aa:bb", "-1:00"):
            with self.assertRaises(ValueError):
                parse_time(bad)

    def test_parse_duration(self) -> None:
        self.assertEqual(parse_duration("90"), 90)
        self.assertEqual(parse_duration("05:30"), 330)
        self.assertEqual(parse_duration("01:02:03"), 3723)
        with self.assertRaises(ValueError):
            parse_duration("0")
        with self.assertRaises(ValueError):
            parse_duration("05:75")

    def test_parse_size(self) -> None:
        self.assertEqual(parse_size("1280x720"), (1280, 720))
        with self.assertRaises(ValueError):
            parse_size("200x200")

    def test_themes_and_cli(self) -> None:
        self.assertEqual(len(THEMES), 5)
        self.assertEqual(resolve_theme_index("cyber"), 1)
        self.assertEqual(resolve_theme_index("4"), 4)
        cfg = parse_cli_args(["--time", "08:15:30", "--theme", "emerald", "--mute", "--12h"])
        self.assertEqual(cfg.fixed_time, (8, 15, 30))
        self.assertEqual(cfg.theme_index, 2)
        self.assertTrue(cfg.muted)
        self.assertFalse(cfg.use_24h)


class TestSVGPaths(unittest.TestCase):
    def test_all_paths_parsed(self) -> None:
        self.assertEqual(set(PARSED.keys()), set(PATHS.keys()))
        for key, subs in PARSED.items():
            self.assertGreater(len(subs), 0, f"Path '{key}' should not be empty")

    def test_bboxes_computed(self) -> None:
        for cog in ("cog1", "cog2", "cog5"):
            cx, cy = BBOX[cog]
            self.assertTrue(np.isfinite(cx) and np.isfinite(cy))

    def test_morph_shapes_and_interpolation(self) -> None:
        for arr in MORPH.values():
            self.assertEqual(arr.shape, (N_MORPH, 2))
        a = morph("handMin01", "handMin02", 0.0)
        b = morph("handMin01", "handMin02", 1.0)
        mid = morph("handMin01", "handMin02", 0.5)
        np.testing.assert_allclose(a, MORPH["handMin01"])
        np.testing.assert_allclose(b, MORPH["handMin02"])
        np.testing.assert_allclose(mid, 0.5 * (MORPH["handMin01"] + MORPH["handMin02"]))


class TestEasingAndAnimation(unittest.TestCase):
    def test_easing_boundaries(self) -> None:
        for fn in (bounce_out, bounce_in, power1_out, ease_out_cubic):
            self.assertAlmostEqual(fn(0.0), 0.0, places=5)
            self.assertAlmostEqual(fn(1.0), 1.0, places=5)

    def test_manual_step_triggers_immediate_hand_update(self) -> None:
        """Regression test verifying the original 5.5s step-delay bug is fixed."""
        base = datetime.datetime(2026, 12, 29, 10, 0, 0)
        ctrl = TimeController(fixed_time=(10, 0, 0), now=base)
        anim = Animator()

        hr0, min0, _, _ = anim.time_angles(
            ctrl.current_time(base), t=0.0, manual_jump_version=ctrl.manual_jump_version
        )
        self.assertAlmostEqual(min0, 0.0, places=2)
        self.assertAlmostEqual(hr0, 300.0, places=2)

        # Step forward by 15 minutes immediately (t=0.5 is still in the same 5.5s slot!)
        ctrl.step(datetime.timedelta(minutes=15), real_now=base)
        anim.time_angles(
            ctrl.current_time(base), t=0.5, manual_jump_version=ctrl.manual_jump_version
        )
        # After 0.35s jump tween completes (t=0.9), minute hand MUST already be at 90 deg
        _hr1, min1, _, _ = anim.time_angles(
            ctrl.current_time(base), t=0.9, manual_jump_version=ctrl.manual_jump_version
        )
        self.assertAlmostEqual(min1, 90.0, places=2)

    def test_alarm_and_timer(self) -> None:
        base = datetime.datetime(2026, 12, 29, 14, 29, 58)
        ctrl = TimeController(fixed_time=(14, 29, 58), alarm_time=(14, 30, 0), timer_seconds=5, now=base)

        t_alarm = base + datetime.timedelta(seconds=2)
        alarm_fired, timer_fired = ctrl.check_alerts(ctrl.current_time(t_alarm), real_now=t_alarm)
        self.assertTrue(alarm_fired)
        self.assertFalse(timer_fired)
        self.assertTrue(ctrl.alert_active)
        self.assertTrue(ctrl.dismiss_alert())
        self.assertFalse(ctrl.alert_active)

        t_done = base + datetime.timedelta(seconds=6)
        _, timer_fired_2 = ctrl.check_alerts(ctrl.current_time(t_done), real_now=t_done)
        self.assertTrue(timer_fired_2)
        self.assertTrue(ctrl.alert_active)

    def test_spider_twitch_and_bounce(self) -> None:
        anim = Animator()
        self.assertEqual(anim.web_bounce_offset(1.0), 0.0)
        anim.trigger_spider_twitch(2.0)
        self.assertNotEqual(anim.web_bounce_offset(2.1), 0.0)
        self.assertEqual(anim.web_bounce_offset(4.0), 0.0)


if __name__ == "__main__":
    unittest.main()
