"""Optimized Cairo vector renderer and glassmorphic Pygame HUD for Spider Clock."""

from __future__ import annotations

import datetime
import math
from dataclasses import dataclass
from typing import Callable

import cairo
import numpy as np
import pygame

from .animation import Animator, FrameEvents
from .config import Theme
from .svg_paths import BBOX, PARSED, Subpath, morph

M = cairo.Matrix


def mat(a: float, b: float, c: float, d: float, e: float, f: float) -> cairo.Matrix:
    return M(a, b, c, d, e, f)


def rot_about(deg: float, cx: float, cy: float) -> cairo.Matrix:
    m = M()
    m.translate(cx, cy)
    m.rotate(math.radians(deg))
    m.translate(-cx, -cy)
    return m


def _mm(a: cairo.Matrix, b: cairo.Matrix) -> cairo.Matrix:
    """Matrix product a * b (apply b first, then a)."""
    return M(
        a.xx * b.xx + a.xy * b.yx,
        a.yx * b.xx + a.yy * b.yx,
        a.xx * b.xy + a.xy * b.yy,
        a.yx * b.xy + a.yy * b.yy,
        a.xx * b.x0 + a.xy * b.y0 + a.x0,
        a.yx * b.x0 + a.yy * b.y0 + a.y0,
    )


IDENT = M()

# (parent_matrix, own_matrix, svg_href, cog_class, opacity, blur_sigma, parallax_scale)
COGS: list[tuple[cairo.Matrix, cairo.Matrix, str, str, float, float, float]] = [
    (mat(0.97, 0.02, -0.02, 0.97, 19.19, -6.07), IDENT, "cog1", "cw24", 0.40, 0.0, 6.0),
    (IDENT, IDENT, "cog2", "ccw12", 0.40, 0.0, 5.5),
    (
        mat(0.93, 0, 0, 0.93, 9.460262, 5.75),
        rot_about(-51.810031, 132.27636, -30.515465),
        "cog1",
        "cw24",
        0.40,
        0.0,
        6.5,
    ),
    (rot_about(-3.7621103, 160.78969, 349.2265), IDENT, "cog5", "cw20", 0.40, 0.0, 6.0),
    (
        rot_about(-2.7463672, 162.45282, 88.573956),
        rot_about(-117.25759, 103.54258, 173.50156),
        "cog2",
        "ccw12",
        0.50,
        0.0,
        7.5,
    ),
    (
        rot_about(-10.176195, 143.10035, 73.854981),
        rot_about(-34.224386, -107.18833, 39.101999),
        "cog2",
        "ccw12",
        0.50,
        0.0,
        7.5,
    ),
    (
        IDENT,
        mat(1.756136, -0.11547602, 0.11547602, 1.756136, -258.10202, -151.7933),
        "cog5",
        "ccw12",
        0.08,
        0.50,
        14.0,
    ),
    (
        IDENT,
        mat(2.2837863, 0.04708838, -0.04708838, 2.2837863, 58.766756, -235.77904),
        "cog1",
        "cw24",
        0.05,
        0.625,
        18.0,
    ),
    (
        IDENT,
        mat(4.1933711, 0.08646126, -0.08646126, 4.1933711, -272.22866, -548.76437),
        "cog1",
        "ccw12",
        0.03,
        0.75,
        24.0,
    ),
]

SPIDER_MATRIX = mat(3.7795276, 0, 0, 3.7795276, 0, 0)
PIVOT = (39.75, 39.14)


def add_subs(ctx: cairo.Context, subs: list[Subpath]) -> None:
    """Append parsed SVG cubic Bezier subpaths to a Cairo context."""
    for start, segs, closed in subs:
        ctx.move_to(*start)
        for c1, c2, p in segs:
            ctx.curve_to(c1[0], c1[1], c2[0], c2[1], p[0], p[1])
        if closed:
            ctx.close_path()


def add_poly(ctx: cairo.Context, pts: np.ndarray) -> None:
    """Append a closed polygon from an (N, 2) NumPy array to a Cairo context."""
    ctx.move_to(float(pts[0, 0]), float(pts[0, 1]))
    for px, py in pts[1:]:
        ctx.line_to(float(px), float(py))
    ctx.close_path()


def box_blur(a: np.ndarray, r: int, axis: int) -> np.ndarray:
    """Fast O(N) 1D box blur using cumulative sums."""
    if r < 1:
        return a
    n = a.shape[axis]
    pad = [(0, 0), (0, 0)]
    pad[axis] = (r + 1, r)
    c = np.cumsum(np.pad(a, pad), axis=axis, dtype=np.float64)
    sl = lambda s, e: tuple(slice(s, e) if ax == axis else slice(None) for ax in range(2))
    return ((c[sl(2 * r + 1, 2 * r + 1 + n)] - c[sl(0, n)]) / (2 * r + 1)).astype(np.float32)


def gauss_blur(a: np.ndarray, sigma: float) -> np.ndarray:
    """Approximate 2D Gaussian blur via 3 separable box-blur passes."""
    if sigma < 0.4:
        return a
    w = math.sqrt(12.0 * sigma * sigma / 3.0 + 1.0)
    r = max(1, int((w - 1.0) / 2.0 + 0.5))
    for _ in range(3):
        a = box_blur(a, r, 0)
        a = box_blur(a, r, 1)
    return a


class Mask:
    """Alpha mask drawn at 1/k scale, Gaussian-blurred, and composited as a glow."""

    def __init__(self, width: int, height: int, sigma_px: float) -> None:
        self.k = max(1, int(sigma_px / 2.0))
        self.sig = sigma_px / self.k
        self.w = (width + self.k - 1) // self.k
        self.h = (height + self.k - 1) // self.k
        self.surf = cairo.ImageSurface(cairo.FORMAT_A8, self.w, self.h)
        self.ctx = cairo.Context(self.surf)
        self.ctx.scale(1.0 / self.k, 1.0 / self.k)
        self.ctx.set_source_rgba(0, 0, 0, 1)

    def paint(
        self, ctx: cairo.Context, rgb: tuple[float, float, float], alpha: float
    ) -> None:
        stride = self.surf.get_stride()
        raw = (
            np.frombuffer(self.surf.get_data(), np.uint8)
            .reshape(self.h, stride)[:, : self.w]
            .astype(np.float32)
        )
        raw = gauss_blur(raw, self.sig)
        out = np.zeros((self.h, stride), np.uint8)
        out[:, : self.w] = np.clip(raw, 0, 255).astype(np.uint8)
        ms = cairo.ImageSurface.create_for_data(
            out, cairo.FORMAT_A8, self.w, self.h, stride
        )
        ctx.save()
        ctx.set_source_rgba(rgb[0], rgb[1], rgb[2], alpha)
        ctx.scale(self.k, self.k)
        ctx.mask_surface(ms, 0, 0)
        ctx.restore()


@dataclass
class HUDState:
    """Snapshot of application UI state rendered by the HUD overlay."""

    theme: Theme
    displayed_time: datetime.datetime
    use_24h: bool
    paused: bool
    is_real_time: bool
    muted: bool
    audio_available: bool
    show_hud: bool
    show_digital: bool
    show_help: bool
    alarm_time: tuple[int, int, int] | None
    timer_remaining: float | None
    alert_active: bool
    alert_label: str
    alarm_input_active: bool
    alarm_input_text: str
    toast_text: str
    toast_alpha: float
    fps_actual: float


class Renderer:
    """High-performance Cairo scene renderer with static-layer & deep-cog caching."""

    def __init__(self, animator: Animator | None = None) -> None:
        self.anim = animator or Animator()
        self._static_key: tuple[int, int, str] | None = None
        self._static_surf: cairo.ImageSurface | None = None

        self._bg_cogs_key: tuple | None = None
        self._bg_cogs_surf: cairo.ImageSurface | None = None

    def layout(self, width: int, height: int) -> tuple[float, cairo.Matrix]:
        """Compute uniform clock scale and root transform matrix."""
        s = 0.65 * height / 300.0
        ox = width / 2.0 - 150.0 * s
        oy = height / 2.0 - 150.0 * s
        m = M()
        m.translate(ox, oy)
        m.scale(s, s)
        return s, m

    def is_point_on_spider(self, x: float, y: float, width: int, height: int) -> bool:
        """Return True if screen coordinates (x, y) fall within the central spider body."""
        s, _ = self.layout(width, height)
        cx, cy = width / 2.0, height / 2.0
        radius = 65.0 * s
        return (x - cx) ** 2 + (y - cy) ** 2 <= radius * radius

    def _ensure_static_layer(self, width: int, height: int, theme: Theme) -> cairo.ImageSurface:
        """Render & cache static background glow, dial ring ticks, and blurred numerals."""
        key = (width, height, theme.name)
        if self._static_key == key and self._static_surf is not None:
            return self._static_surf

        s, root = self.layout(width, height)
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, width, height)
        ctx = cairo.Context(surf)
        ctx.set_antialias(cairo.ANTIALIAS_BEST)

        # Base background + soft ambient radial glow
        ctx.set_source_rgb(*theme.bg_norm)
        ctx.paint()

        cx, cy = width / 2.0, height / 2.0
        rad = max(width, height) * 0.56
        grad = cairo.RadialGradient(cx, cy, 10.0, cx, cy, rad)
        gr, gg, gb = theme.bg_glow_norm
        br, bg_, bb = theme.bg_norm
        grad.add_color_stop_rgba(0.0, gr, gg, gb, 0.72)
        grad.add_color_stop_rgba(0.55, gr, gg, gb, 0.20)
        grad.add_color_stop_rgba(1.0, br, bg_, bb, 0.0)
        ctx.set_source(grad)
        ctx.paint()

        # Subtle watchmaker calibration ring ticks around dial
        tint = theme.tint
        dial_r = 228.0 * s
        ctx.save()
        ctx.translate(cx, cy)
        for i in range(60):
            ang = math.radians(i * 6.0)
            is_major = i % 5 == 0
            r_in = dial_r - (10.0 if is_major else 5.0) * s
            ctx.set_source_rgba(tint[0], tint[1], tint[2], 0.14 if is_major else 0.06)
            ctx.set_line_width((1.6 if is_major else 0.9) * max(0.7, s * 0.6))
            ctx.move_to(math.cos(ang) * r_in, math.sin(ang) * r_in)
            ctx.line_to(math.cos(ang) * dial_r, math.sin(ang) * dial_r)
            ctx.stroke()
        ctx.restore()

        # Numerals with drop shadow (cached instead of re-blurred every frame!)
        mk = Mask(width, height, max(0.8, 1.0 * s))
        mk.ctx.save()
        mk.ctx.transform(root)
        add_subs(mk.ctx, PARSED["arabic"])
        mk.ctx.fill()
        mk.ctx.restore()
        mk.paint(ctx, theme.glow_tint, 0.16)

        ctx.save()
        ctx.transform(root)
        ctx.set_source_rgba(tint[0], tint[1], tint[2], 0.17)
        add_subs(ctx, PARSED["arabic"])
        ctx.fill()
        ctx.restore()

        surf.flush()
        self._static_key = key
        self._static_surf = surf
        return surf

    def _ensure_blurred_cogs(
        self,
        width: int,
        height: int,
        s: float,
        root: cairo.Matrix,
        theme: Theme,
        t: float,
        px: float,
        py: float,
    ) -> cairo.ImageSurface:
        """Render & cache the 3 deep blurred background cogs when stationary."""
        ang_cw24 = self.anim.cog_angle("cw24", t)
        ang_ccw12 = self.anim.cog_angle("ccw12", t)
        key = (
            width,
            height,
            theme.name,
            round(ang_cw24, 2),
            round(ang_ccw12, 2),
            round(px, 2),
            round(py, 2),
        )
        if self._bg_cogs_key == key and self._bg_cogs_surf is not None:
            return self._bg_cogs_surf

        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, width, height)
        ctx = cairo.Context(surf)
        ctx.set_antialias(cairo.ANTIALIAS_BEST)
        tint = theme.tint

        for parent, own, href, cls, op, blur, pscale in COGS:
            if not blur:
                continue
            ang = ang_cw24 if cls == "cw24" else ang_ccw12
            cx, cy = BBOX[href]
            shift = M()
            shift.translate(px * pscale, py * pscale)
            m = _mm(_mm(_mm(shift, root), _mm(parent, own)), rot_about(ang, cx, cy))
            sig = blur * math.sqrt(abs(own.xx * own.yy - own.xy * own.yx)) * s
            mk = Mask(width, height, sig)
            mk.ctx.save()
            mk.ctx.transform(m)
            add_subs(mk.ctx, PARSED[href])
            mk.ctx.fill()
            mk.ctx.restore()
            mk.paint(ctx, tint, op)

        surf.flush()
        self._bg_cogs_key = key
        self._bg_cogs_surf = surf
        return surf

    def draw(
        self,
        width: int,
        height: int,
        t: float,
        displayed: datetime.datetime,
        theme: Theme,
        manual_jump_version: int = 0,
        paused: bool = False,
        alert_active: bool = False,
        dt: float = 1.0 / 60.0,
    ) -> tuple[pygame.Surface, FrameEvents]:
        """Render one full clock frame and return (pygame_surface, frame_events)."""
        a = self.anim
        s, root = self.layout(width, height)
        px, py = a.update_parallax(dt)

        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, width, height)
        ctx = cairo.Context(surf)
        ctx.set_antialias(cairo.ANTIALIAS_BEST)

        # 1. Blit cached static background + dial + numerals
        static_surf = self._ensure_static_layer(width, height, theme)
        ctx.set_source_surface(static_surf, 0, 0)
        ctx.paint()

        # 2. Blit cached blurred deep-background gears
        bg_cogs = self._ensure_blurred_cogs(width, height, s, root, theme, t, px, py)
        ctx.set_source_surface(bg_cogs, 0, 0)
        ctx.paint()

        tint = theme.tint
        glow = theme.glow_tint

        # 3. Draw crisp foreground/midground gears with subtle parallax
        for parent, own, href, cls, op, blur, pscale in COGS:
            if blur:
                continue
            ang = a.cog_angle(cls, t)
            cx, cy = BBOX[href]
            shift = M()
            shift.translate(px * pscale, py * pscale)
            m = _mm(_mm(_mm(shift, root), _mm(parent, own)), rot_about(ang, cx, cy))
            ctx.save()
            ctx.transform(m)
            ctx.set_source_rgba(tint[0], tint[1], tint[2], op)
            add_subs(ctx, PARSED[href])
            ctx.fill()
            ctx.restore()

        # 4. Compute time angles, morphs, and silk-thread bounce
        hr_a, min_a, sec_a, events = a.time_angles(
            displayed, t, manual_jump_version=manual_jump_version, paused=paused
        )
        face_t = a.face(t, alert_active=alert_active)
        hr_m, min_m, sec_m = a.hand_morphs(t, sec_a, alert_active=alert_active)
        bounce_u = a.web_bounce_offset(t)
        bounce_px = bounce_u * s

        # Hanging silk thread connected dynamically to spider body
        ctx.set_source_rgba(tint[0], tint[1], tint[2], 0.16)
        ctx.rectangle(width / 2.0 - 1.0, 0.0, 2.0, max(0.0, height / 2.0 + bounce_px))
        ctx.fill()

        # 5. Expanding alert glow pulse rings when alarm / timer is ringing
        if alert_active:
            ar, ag, ab = theme.alert_norm
            for ring_idx in range(2):
                phase = (t * 1.15 + ring_idx * 0.5) % 1.0
                ring_r = (32.0 + phase * 195.0) * s
                ring_alpha = (1.0 - phase) * 0.65
                ctx.save()
                ctx.set_source_rgba(ar, ag, ab, ring_alpha)
                ctx.set_line_width(max(1.5, 3.0 * (1.0 - phase) * s))
                ctx.arc(width / 2.0, height / 2.0 + bounce_px, ring_r, 0, 2.0 * math.pi)
                ctx.stroke()
                ctx.restore()

        # 6. Draw spider & mechanical hands with glow layers
        bounce_mat = M()
        bounce_mat.translate(0.0, bounce_px)
        sp = _mm(_mm(bounce_mat, root), SPIDER_MATRIX)

        def draw_hand(c: cairo.Context, deg: float, pts: np.ndarray) -> None:
            c.save()
            c.transform(sp)
            c.transform(rot_about(deg, *PIVOT))
            add_poly(c, pts)
            c.fill()
            c.restore()

        def layer_mask(
            sig_units: float, items: list[Callable[[cairo.Context], None]]
        ) -> Mask:
            mk = Mask(width, height, max(0.8, sig_units * s * SPIDER_MATRIX.xx))
            for fn in items:
                fn(mk.ctx)
            return mk

        def small(c: cairo.Context) -> None:
            c.save()
            c.transform(sp)
            add_subs(c, PARSED["hands-small"])
            c.fill()
            c.restore()

        def hrf(c: cairo.Context) -> None:
            draw_hand(c, hr_a, morph("handHr01", "handHr02", hr_m))

        def minf(c: cairo.Context) -> None:
            draw_hand(c, min_a, morph("handMin01", "handMin02", min_m))

        def secf(c: cairo.Context) -> None:
            draw_hand(c, sec_a, morph("handSec01", "handSec02", sec_m))

        def body(c: cairo.Context) -> None:
            c.save()
            c.transform(sp)
            add_subs(c, PARSED["body"])
            c.fill()
            c.restore()

        def facef(c: cairo.Context) -> None:
            c.save()
            c.transform(sp)
            add_poly(c, morph("face01", "face02", face_t))
            c.fill()
            c.restore()

        active_glow = theme.alert_norm if (alert_active and int(t * 6) % 2 == 0) else glow
        for fn_list, sig in (([small, hrf, minf, secf], 1.0), ([body, facef], 1.25)):
            mk = layer_mask(sig, fn_list)
            mk.paint(ctx, active_glow, 1.0)
            for fn in fn_list:
                ctx.set_source_rgb(*tint)
                fn(ctx)

        # hideShadow patch
        ctx.set_source_rgb(*tint)
        ctx.save()
        ctx.transform(sp)
        add_subs(ctx, PARSED["hideShadow"])
        ctx.fill()
        ctx.restore()

        surf.flush()
        buf = surf.get_data()
        return pygame.image.frombuffer(buf, (width, height), "BGRA").convert(), events


class HUDOverlay:
    """Translucent glassmorphic Pygame HUD for digital time, status pills, alarms, and help."""

    def __init__(self) -> None:
        self._font_time = pygame.font.SysFont("Consolas,JetBrains Mono,DejaVu Sans Mono", 28, bold=True)
        self._font_date = pygame.font.SysFont("Segoe UI,Inter,Arial", 14)
        self._font_pill = pygame.font.SysFont("Segoe UI,Inter,Arial", 13, bold=True)
        self._font_help_title = pygame.font.SysFont("Segoe UI,Inter,Arial", 16, bold=True)
        self._font_help = pygame.font.SysFont("Consolas,Segoe UI,Arial", 13)

    def _draw_pill(
        self,
        screen: pygame.Surface,
        rect: pygame.Rect,
        bg_rgba: tuple[int, int, int, int],
        border_rgba: tuple[int, int, int, int],
        radius: int = 14,
    ) -> None:
        pill = pygame.Surface((rect.width, rect.height), pygame.SRCALPHA)
        pygame.draw.rect(pill, bg_rgba, pill.get_rect(), border_radius=radius)
        pygame.draw.rect(pill, border_rgba, pill.get_rect(), width=1, border_radius=radius)
        screen.blit(pill, rect.topleft)

    def draw(self, screen: pygame.Surface, state: HUDState, t: float) -> None:
        width, height = screen.get_size()
        theme = state.theme

        if state.show_hud:
            self._draw_top_left(screen, state)
            self._draw_top_right(screen, state, width, t)

        if state.show_digital:
            self._draw_digital_bar(screen, state, width, height)

        if state.alarm_input_active:
            self._draw_alarm_input(screen, state, width, height)

        if state.show_help:
            self._draw_help_panel(screen, theme, width, height)

        if state.toast_text and state.toast_alpha > 0.02:
            self._draw_toast(screen, theme, state.toast_text, state.toast_alpha, width, height, state.show_digital)

    def _draw_top_left(self, screen: pygame.Surface, state: HUDState) -> None:
        theme = state.theme
        audio_txt = "SND OFF" if state.muted or not state.audio_available else "SND ON"
        mode_txt = "PAUSED" if state.paused else ("LIVE" if state.is_real_time else "CUSTOM")
        label = f"  {theme.name}   •   {audio_txt}   •   {mode_txt}   •   {int(state.fps_actual)} FPS"
        surf = self._font_pill.render(label, True, theme.text_primary)
        rect = pygame.Rect(18, 16, surf.get_width() + 28, 34)
        self._draw_pill(screen, rect, theme.hud_bg, theme.hud_border, radius=17)
        pygame.draw.circle(screen, theme.accent, (rect.x + 15, rect.centery), 5)
        screen.blit(surf, (rect.x + 20, rect.centery - surf.get_height() // 2))

    def _draw_top_right(
        self, screen: pygame.Surface, state: HUDState, width: int, t: float
    ) -> None:
        theme = state.theme
        badges: list[tuple[str, tuple[int, int, int], tuple[int, int, int, int]]] = []

        if state.alert_active:
            pulse = 160 + int(95 * (0.5 + 0.5 * math.sin(t * 10.0)))
            badges.append(
                (
                    f"!! {state.alert_label} — SPACE TO DISMISS !!",
                    theme.text_primary,
                    (theme.alert[0], theme.alert[1], theme.alert[2], pulse),
                )
            )
        else:
            if state.alarm_time is not None:
                ah, am, _ = state.alarm_time
                badges.append((f"ALM {ah:02d}:{am:02d}", theme.text_primary, theme.hud_border))
            if state.timer_remaining is not None:
                rem = int(math.ceil(state.timer_remaining))
                mins, secs = divmod(rem, 60)
                hrs, mins = divmod(mins, 60)
                t_str = f"{hrs:02d}:{mins:02d}:{secs:02d}" if hrs else f"{mins:02d}:{secs:02d}"
                badges.append((f"TMR {t_str}", theme.text_primary, theme.hud_border))

        right_x = width - 18
        for text, color, border in badges:
            surf = self._font_pill.render(text, True, color)
            w = surf.get_width() + 26
            rect = pygame.Rect(right_x - w, 16, w, 34)
            self._draw_pill(screen, rect, theme.hud_bg, border, radius=17)
            screen.blit(surf, (rect.x + 13, rect.centery - surf.get_height() // 2))
            right_x -= w + 10

    def _draw_digital_bar(
        self, screen: pygame.Surface, state: HUDState, width: int, height: int
    ) -> None:
        theme = state.theme
        dt = state.displayed_time
        if state.use_24h:
            time_str = dt.strftime("%H:%M:%S")
        else:
            time_str = dt.strftime("%I:%M:%S %p")
        date_str = dt.strftime("%a, %d %b %Y")
        hint_str = "H: Help  •  T: Theme  •  M: Sound  •  Click Spider"

        time_surf = self._font_time.render(time_str, True, theme.text_primary)
        date_surf = self._font_date.render(f"{date_str}   |   {hint_str}", True, theme.text_muted)

        box_w = max(time_surf.get_width(), date_surf.get_width()) + 44
        box_h = time_surf.get_height() + date_surf.get_height() + 20
        rect = pygame.Rect((width - box_w) // 2, height - box_h - 18, box_w, box_h)
        self._draw_pill(screen, rect, theme.hud_bg, theme.hud_border, radius=18)

        screen.blit(time_surf, (rect.centerx - time_surf.get_width() // 2, rect.y + 8))
        screen.blit(
            date_surf,
            (rect.centerx - date_surf.get_width() // 2, rect.y + 12 + time_surf.get_height()),
        )

    def _draw_alarm_input(
        self, screen: pygame.Surface, state: HUDState, width: int, height: int
    ) -> None:
        theme = state.theme
        box_w, box_h = 360, 108
        rect = pygame.Rect((width - box_w) // 2, (height - box_h) // 2 - 150, box_w, box_h)
        self._draw_pill(
            screen,
            rect,
            (theme.hud_bg[0], theme.hud_bg[1], theme.hud_bg[2], 235),
            (theme.accent[0], theme.accent[1], theme.accent[2], 180),
            radius=16,
        )
        title = self._font_help_title.render("Set Alarm (HH:MM) — Enter to Save", True, theme.text_primary)
        val = state.alarm_input_text + "_"
        val_surf = self._font_time.render(val, True, theme.accent)
        sub = self._font_date.render("C: Clear Alarm   •   ESC: Cancel", True, theme.text_muted)
        screen.blit(title, (rect.centerx - title.get_width() // 2, rect.y + 12))
        screen.blit(val_surf, (rect.centerx - val_surf.get_width() // 2, rect.y + 40))
        screen.blit(sub, (rect.centerx - sub.get_width() // 2, rect.y + 80))

    def _draw_help_panel(
        self, screen: pygame.Surface, theme: Theme, width: int, height: int
    ) -> None:
        rows = [
            ("P / Space", "Pause / Resume  (or Dismiss Alert)"),
            ("Left / Right", "Step -/+ 1 min  (Shift: 1h, Ctrl: 10s)"),
            ("Mouse Wheel", "Wind time -/+ 1 min  (Shift: 1h)"),
            ("Click Spider", "Trigger silk-thread bounce & leg flex"),
            ("R", "Reset back to live system time"),
            ("T / Shift+T", "Next / Previous color theme (5 themes)"),
            ("M", "Mute / Unmute mechanical sound"),
            ("D / U / C", "Digital Bar / Full HUD / 12h-24h format"),
            ("A / X", "Set Alarm (HH:MM) / Cycle Timer (1/5/15m)"),
            ("S / F", "Save PNG Screenshot / Toggle Fullscreen"),
            ("H / ESC", "Toggle Help Overlay / Quit"),
        ]
        box_w = 470
        box_h = 54 + len(rows) * 23
        rect = pygame.Rect((width - box_w) // 2, (height - box_h) // 2, box_w, box_h)
        self._draw_pill(
            screen,
            rect,
            (theme.hud_bg[0], theme.hud_bg[1], theme.hud_bg[2], 235),
            (theme.accent[0], theme.accent[1], theme.accent[2], 145),
            radius=18,
        )
        title = self._font_help_title.render("Spider Clock — Controls & Shortcuts", True, theme.accent)
        screen.blit(title, (rect.centerx - title.get_width() // 2, rect.y + 14))

        y = rect.y + 44
        for key_label, desc in rows:
            k_surf = self._font_help.render(f"{key_label:<14}", True, theme.text_primary)
            d_surf = self._font_help.render(desc, True, theme.text_muted)
            screen.blit(k_surf, (rect.x + 22, y))
            screen.blit(d_surf, (rect.x + 152, y))
            y += 23

    def _draw_toast(
        self,
        screen: pygame.Surface,
        theme: Theme,
        text: str,
        alpha: float,
        width: int,
        height: int,
        show_digital: bool,
    ) -> None:
        surf = self._font_pill.render(text, True, theme.text_primary)
        w = surf.get_width() + 28
        h = 32
        bottom_offset = 104 if show_digital else 26
        rect = pygame.Rect((width - w) // 2, height - bottom_offset - h, w, h)
        bg = (theme.hud_bg[0], theme.hud_bg[1], theme.hud_bg[2], int(theme.hud_bg[3] * alpha))
        border = (theme.accent[0], theme.accent[1], theme.accent[2], int(170 * alpha))
        self._draw_pill(screen, rect, bg, border, radius=16)
        surf.set_alpha(int(255 * alpha))
        screen.blit(surf, (rect.x + 14, rect.centery - surf.get_height() // 2))
