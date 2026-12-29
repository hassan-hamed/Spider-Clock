"""Configuration, color themes, and CLI argument parsing for Spider Clock."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from typing import Sequence


RGB = tuple[int, int, int]
RGBA = tuple[int, int, int, int]


@dataclass(frozen=True)
class Theme:
    """Visual color palette for the clock, gears, glow, and HUD."""

    name: str
    name_ar: str
    accent: RGB
    bg: RGB
    bg_glow: RGB
    hud_bg: RGBA
    hud_border: RGBA
    text_primary: RGB
    text_muted: RGB
    alert: RGB

    @property
    def tint(self) -> tuple[float, float, float]:
        """Normalized RGB accent tuple for Cairo (0.0 .. 1.0)."""
        return (self.accent[0] / 255.0, self.accent[1] / 255.0, self.accent[2] / 255.0)

    @property
    def glow_tint(self) -> tuple[float, float, float]:
        """Normalized darker glow color for Cairo drop shadows."""
        return tuple(0.627 * c for c in self.tint)

    @property
    def bg_norm(self) -> tuple[float, float, float]:
        """Normalized RGB background tuple for Cairo."""
        return (self.bg[0] / 255.0, self.bg[1] / 255.0, self.bg[2] / 255.0)

    @property
    def bg_glow_norm(self) -> tuple[float, float, float]:
        """Normalized ambient radial glow color."""
        return (
            self.bg_glow[0] / 255.0,
            self.bg_glow[1] / 255.0,
            self.bg_glow[2] / 255.0,
        )

    @property
    def alert_norm(self) -> tuple[float, float, float]:
        """Normalized RGB alert pulse color."""
        return (self.alert[0] / 255.0, self.alert[1] / 255.0, self.alert[2] / 255.0)


THEMES: tuple[Theme, ...] = (
    Theme(
        name="Amber Mechanical",
        name_ar="كهرماني ميكانيكي",
        accent=(255, 171, 44),
        bg=(4, 4, 6),
        bg_glow=(46, 26, 6),
        hud_bg=(16, 13, 10, 195),
        hud_border=(255, 171, 44, 75),
        text_primary=(255, 241, 214),
        text_muted=(186, 152, 104),
        alert=(255, 72, 66),
    ),
    Theme(
        name="Cyber Blue",
        name_ar="أزرق سيبراني",
        accent=(59, 130, 246),
        bg=(4, 8, 18),
        bg_glow=(12, 34, 76),
        hud_bg=(10, 17, 32, 195),
        hud_border=(59, 130, 246, 90),
        text_primary=(226, 238, 255),
        text_muted=(132, 165, 214),
        alert=(244, 63, 94),
    ),
    Theme(
        name="Emerald Matrix",
        name_ar="زمردي رقمي",
        accent=(16, 185, 129),
        bg=(3, 11, 9),
        bg_glow=(8, 46, 34),
        hud_bg=(8, 22, 18, 195),
        hud_border=(16, 185, 129, 85),
        text_primary=(220, 252, 240),
        text_muted=(116, 184, 160),
        alert=(251, 146, 60),
    ),
    Theme(
        name="Crimson Arachnid",
        name_ar="عنكبوت قرمزي",
        accent=(239, 68, 68),
        bg=(11, 4, 6),
        bg_glow=(58, 12, 18),
        hud_bg=(24, 10, 13, 195),
        hud_border=(239, 68, 68, 85),
        text_primary=(255, 228, 230),
        text_muted=(196, 126, 132),
        alert=(250, 204, 21),
    ),
    Theme(
        name="Violet Steampunk",
        name_ar="بنفسجي ستيم بانك",
        accent=(168, 85, 247),
        bg=(8, 5, 16),
        bg_glow=(44, 18, 72),
        hud_bg=(18, 12, 32, 195),
        hud_border=(168, 85, 247, 85),
        text_primary=(243, 232, 255),
        text_muted=(168, 140, 206),
        alert=(244, 114, 182),
    ),
)


@dataclass
class AppConfig:
    """Runtime configuration parsed from CLI flags."""

    width: int = 1100
    height: int = 680
    fps: int = 60
    fullscreen: bool = False
    fixed_time: tuple[int, int, int] | None = None
    theme_index: int = 0
    alarm_time: tuple[int, int, int] | None = None
    timer_seconds: int | None = None
    muted: bool = False
    show_digital: bool = True
    show_hud: bool = True
    use_24h: bool = True


def parse_time(raw: str) -> tuple[int, int, int]:
    """Parse HH:MM or HH:MM:SS into a validated (hour, minute, second) tuple."""
    parts = raw.strip().split(":")
    if len(parts) == 2:
        h, m = int(parts[0]), int(parts[1])
        sec = 0
    elif len(parts) == 3:
        h, m, sec = int(parts[0]), int(parts[1]), int(parts[2])
    else:
        raise ValueError(f"Expected HH:MM or HH:MM:SS, got '{raw}'")

    if not (0 <= h < 24 and 0 <= m < 60 and 0 <= sec < 60):
        raise ValueError(f"Time out of range: '{raw}'")
    return h, m, sec


def parse_duration(raw: str) -> int:
    """Parse seconds ('90'), 'MM:SS', or 'HH:MM:SS' into positive total seconds."""
    text = raw.strip()
    if ":" not in text:
        total = int(text)
    else:
        parts = [int(p) for p in text.split(":")]
        if len(parts) == 2:
            m, s = parts
            if m < 0 or not (0 <= s < 60):
                raise ValueError(f"Invalid MM:SS duration: '{raw}'")
            total = m * 60 + s
        elif len(parts) == 3:
            h, m, s = parts
            if h < 0 or not (0 <= m < 60) or not (0 <= s < 60):
                raise ValueError(f"Invalid HH:MM:SS duration: '{raw}'")
            total = h * 3600 + m * 60 + s
        else:
            raise ValueError(f"Invalid duration format: '{raw}'")

    if total <= 0:
        raise ValueError("Duration must be greater than 0 seconds")
    return total


def parse_size(raw: str) -> tuple[int, int]:
    """Parse window geometry string such as '1280x720'."""
    parts = raw.lower().strip().split("x")
    if len(parts) != 2:
        raise ValueError(f"Expected WIDTHxHEIGHT, got '{raw}'")
    w, h = int(parts[0]), int(parts[1])
    if w < 480 or h < 360:
        raise ValueError("Minimum window size is 480x360")
    return w, h


def resolve_theme_index(raw: str | None) -> int:
    """Resolve a theme index (0-based) or partial case-insensitive name."""
    if raw is None:
        return 0
    text = raw.strip()
    if text.isdigit():
        idx = int(text)
        if 0 <= idx < len(THEMES):
            return idx
        raise ValueError(f"Theme index must be between 0 and {len(THEMES) - 1}")

    low = text.lower()
    for idx, theme in enumerate(THEMES):
        if low in theme.name.lower():
            return idx
    names = ", ".join(t.name for t in THEMES)
    raise ValueError(f"Unknown theme '{raw}'. Available: {names}")


def build_arg_parser() -> argparse.ArgumentParser:
    """Create the CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="spider-clock",
        description="Spider Clock — Interactive Mechanical Steampunk Clock",
    )
    parser.add_argument(
        "--time",
        metavar="HH:MM[:SS]",
        default=None,
        help="Start from a fixed time instead of system clock (e.g. 09:07:07)",
    )
    parser.add_argument(
        "--theme",
        metavar="NAME|INDEX",
        default=None,
        help="Initial color theme by name or index 0-4 (e.g. 'cyber', 'amber', 1)",
    )
    parser.add_argument(
        "--alarm",
        metavar="HH:MM[:SS]",
        default=None,
        help="Set an alarm time (e.g. 14:30)",
    )
    parser.add_argument(
        "--timer",
        metavar="MM:SS",
        default=None,
        help="Start a countdown timer immediately (e.g. 05:00 or 90)",
    )
    parser.add_argument(
        "--size",
        metavar="WxH",
        default="1100x680",
        help="Initial window size (default: 1100x680)",
    )
    parser.add_argument(
        "--fps",
        type=int,
        default=60,
        help="Target frames per second (default: 60)",
    )
    parser.add_argument(
        "--mute",
        action="store_true",
        help="Start with mechanical tick-tock audio muted",
    )
    parser.add_argument(
        "--no-hud",
        action="store_true",
        help="Start in clean minimal mode without HUD overlays",
    )
    parser.add_argument(
        "--12h",
        dest="twelve_hour",
        action="store_true",
        help="Display digital clock in 12-hour AM/PM format",
    )
    parser.add_argument(
        "--fullscreen",
        action="store_true",
        help="Launch directly in fullscreen mode",
    )
    return parser


def parse_cli_args(argv: Sequence[str] | None = None) -> AppConfig:
    """Parse CLI arguments into a validated AppConfig instance."""
    parser = build_arg_parser()
    ns = parser.parse_args(argv)

    width, height = parse_size(ns.size)
    fixed_time = parse_time(ns.time) if ns.time else None
    alarm_time = parse_time(ns.alarm) if ns.alarm else None
    timer_seconds = parse_duration(ns.timer) if ns.timer else None
    theme_index = resolve_theme_index(ns.theme)
    fps = max(15, min(144, int(ns.fps)))

    return AppConfig(
        width=width,
        height=height,
        fps=fps,
        fullscreen=bool(ns.fullscreen),
        fixed_time=fixed_time,
        theme_index=theme_index,
        alarm_time=alarm_time,
        timer_seconds=timer_seconds,
        muted=bool(ns.mute),
        show_digital=not bool(ns.no_hud),
        show_hud=not bool(ns.no_hud),
        use_24h=not bool(ns.twelve_hour),
    )
