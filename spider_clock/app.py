"""Main Pygame event loop, interactive controls, screenshots, and app runner."""

from __future__ import annotations

import datetime
from pathlib import Path
from typing import Sequence

import pygame

from .animation import Animator, TimeController
from .audio import SoundEngine
from .config import AppConfig, THEMES, parse_cli_args, parse_time
from .renderer import HUDOverlay, HUDState, Renderer

TIMER_PRESETS = (60, 300, 900)  # 1 min, 5 min, 15 min


class SpiderClockApp:
    """Interactive Spider Clock desktop application."""

    def __init__(self, config: AppConfig) -> None:
        self.cfg = config
        self.theme_index = config.theme_index
        self.time_ctrl = TimeController(
            fixed_time=config.fixed_time,
            alarm_time=config.alarm_time,
            timer_seconds=config.timer_seconds,
        )
        self.animator = Animator()
        self.renderer = Renderer(self.animator)
        self.sound: SoundEngine | None = None
        self.hud: HUDOverlay | None = None

        self.show_hud = config.show_hud
        self.show_digital = config.show_digital
        self.use_24h = config.use_24h
        self.show_help = False
        self.fullscreen = config.fullscreen

        self._timer_preset_idx = 0
        self._alarm_input_active = False
        self._alarm_input_text = ""

        self._toast_text = ""
        self._toast_until = 0.0
        self._last_alarm_beep = 0.0

    @property
    def theme(self):
        return THEMES[self.theme_index]

    def _notify(self, text: str, now_s: float, duration: float = 2.4) -> None:
        self._toast_text = text
        self._toast_until = now_s + duration

    def _save_screenshot(self, screen: pygame.Surface, now_s: float) -> None:
        out_dir = Path("screenshots")
        out_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        out_path = out_dir / f"spider_clock_{stamp}.png"
        pygame.image.save(screen, str(out_path))
        self._notify(f"Screenshot saved: {out_path.name}", now_s)

    def _handle_alarm_input_key(self, event: pygame.event.Event, now_s: float) -> None:
        if event.key == pygame.K_ESCAPE:
            self._alarm_input_active = False
            self._alarm_input_text = ""
            self._notify("Alarm input cancelled", now_s)
        elif event.key == pygame.K_c:
            self.time_ctrl.set_alarm(None)
            self._alarm_input_active = False
            self._alarm_input_text = ""
            self._notify("Alarm cleared", now_s)
        elif event.key == pygame.K_BACKSPACE:
            self._alarm_input_text = self._alarm_input_text[:-1]
        elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            raw = self._alarm_input_text.strip()
            if not raw:
                val = self.time_ctrl.set_quick_alarm(5)
                self._notify(f"Quick alarm set: {val[0]:02d}:{val[1]:02d} (+5 min)", now_s)
                self._alarm_input_active = False
            else:
                try:
                    val = parse_time(raw)
                    self.time_ctrl.set_alarm(val)
                    self._notify(f"Alarm set: {val[0]:02d}:{val[1]:02d}", now_s)
                    self._alarm_input_active = False
                    self._alarm_input_text = ""
                except ValueError:
                    self._notify("Invalid time — use HH:MM (e.g. 14:30)", now_s)
        else:
            ch = event.unicode
            if ch in "0123456789:" and len(self._alarm_input_text) < 8:
                self._alarm_input_text += ch

    def run(self) -> int:
        """Start the Pygame display loop."""
        pygame.init()
        self.sound = SoundEngine(muted=self.cfg.muted)
        self.hud = HUDOverlay()

        w, h = self.cfg.width, self.cfg.height
        flags = pygame.RESIZABLE
        screen = (
            pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
            if self.fullscreen
            else pygame.display.set_mode((w, h), flags)
        )
        pygame.display.set_caption("Spider Clock")
        clock = pygame.time.Clock()

        t0 = pygame.time.get_ticks() / 1000.0
        prev_t = 0.0

        try:
            while True:
                t = pygame.time.get_ticks() / 1000.0 - t0
                dt_frame = max(1e-4, min(0.1, t - prev_t))
                prev_t = t

                cur_w, cur_h = screen.get_size()

                for event in pygame.event.get():
                    if event.type == pygame.QUIT:
                        return 0

                    if event.type == pygame.VIDEORESIZE and not self.fullscreen:
                        w, h = max(480, event.w), max(360, event.h)
                        screen = pygame.display.set_mode((w, h), flags)

                    elif event.type == pygame.MOUSEMOTION:
                        mx, my = event.pos
                        nx = (mx / max(1, cur_w)) * 2.0 - 1.0
                        ny = (my / max(1, cur_h)) * 2.0 - 1.0
                        self.animator.set_mouse_normalized(nx, ny)

                    elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                        mx, my = event.pos
                        if self.renderer.is_point_on_spider(mx, my, cur_w, cur_h):
                            self.animator.trigger_spider_twitch(t)
                            if self.sound:
                                self.sound.play_twitch()

                    elif event.type == pygame.MOUSEWHEEL:
                        mods = pygame.key.get_mods()
                        delta = (
                            datetime.timedelta(hours=event.y)
                            if (mods & pygame.KMOD_SHIFT)
                            else datetime.timedelta(minutes=event.y)
                        )
                        self.time_ctrl.step(delta)

                    elif event.type == pygame.KEYDOWN:
                        if self._alarm_input_active:
                            self._handle_alarm_input_key(event, t)
                            continue

                        if event.key in (pygame.K_ESCAPE, pygame.K_q):
                            if self.time_ctrl.dismiss_alert():
                                self._notify("Alert dismissed", t)
                            elif self.show_help:
                                self.show_help = False
                            else:
                                return 0

                        elif event.key in (pygame.K_f, pygame.K_F11):
                            self.fullscreen = not self.fullscreen
                            screen = (
                                pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
                                if self.fullscreen
                                else pygame.display.set_mode((w, h), flags)
                            )

                        elif event.key in (pygame.K_p, pygame.K_SPACE):
                            if self.time_ctrl.dismiss_alert():
                                self._notify("Alert dismissed", t)
                            else:
                                paused = self.time_ctrl.toggle_pause()
                                self._notify("Paused" if paused else "Resumed", t)

                        elif event.key in (pygame.K_LEFT, pygame.K_RIGHT):
                            if event.mod & pygame.KMOD_SHIFT:
                                delta = datetime.timedelta(hours=1)
                            elif event.mod & pygame.KMOD_CTRL:
                                delta = datetime.timedelta(seconds=10)
                            else:
                                delta = datetime.timedelta(minutes=1)
                            if event.key == pygame.K_LEFT:
                                delta = -delta
                            self.time_ctrl.step(delta)

                        elif event.key == pygame.K_r:
                            self.time_ctrl.reset_to_real()
                            self._notify("Synced to live system time", t)

                        elif event.key == pygame.K_t:
                            step = -1 if (event.mod & pygame.KMOD_SHIFT) else 1
                            self.theme_index = (self.theme_index + step) % len(THEMES)
                            self._notify(f"Theme: {self.theme.name}", t)

                        elif event.key == pygame.K_m:
                            if self.sound:
                                muted = self.sound.toggle_mute()
                                self._notify("Audio muted" if muted else "Audio enabled", t)

                        elif event.key == pygame.K_d:
                            self.show_digital = not self.show_digital
                            self.show_hud = self.show_digital or self.show_hud

                        elif event.key == pygame.K_u:
                            self.show_hud = not self.show_hud
                            self.show_digital = self.show_hud

                        elif event.key == pygame.K_c:
                            self.use_24h = not self.use_24h
                            self._notify("Format: 24-Hour" if self.use_24h else "Format: 12-Hour AM/PM", t)

                        elif event.key in (pygame.K_h, pygame.K_SLASH):
                            self.show_help = not self.show_help

                        elif event.key == pygame.K_a:
                            self._alarm_input_active = True
                            self._alarm_input_text = ""

                        elif event.key == pygame.K_x:
                            if self.time_ctrl.remaining_timer_seconds() is not None and (
                                event.mod & pygame.KMOD_SHIFT
                            ):
                                self.time_ctrl.cancel_timer()
                                self._notify("Timer cancelled", t)
                            else:
                                secs = TIMER_PRESETS[self._timer_preset_idx]
                                self._timer_preset_idx = (self._timer_preset_idx + 1) % len(TIMER_PRESETS)
                                self.time_ctrl.start_timer(secs)
                                self._notify(f"Timer started: {secs // 60:02d}:00 (Shift+X to cancel)", t)

                        elif event.key == pygame.K_s:
                            self._save_screenshot(screen, t)

                real_now = datetime.datetime.now()
                displayed = self.time_ctrl.current_time(real_now)
                alarm_fired, timer_fired = self.time_ctrl.check_alerts(displayed, real_now)

                cur_w, cur_h = screen.get_size()
                frame_surf, events = self.renderer.draw(
                    cur_w,
                    cur_h,
                    t,
                    displayed,
                    self.theme,
                    manual_jump_version=self.time_ctrl.manual_jump_version,
                    paused=self.time_ctrl.paused,
                    alert_active=self.time_ctrl.alert_active,
                    dt=dt_frame,
                )

                # Trigger procedural audio events
                if self.sound:
                    if alarm_fired or timer_fired:
                        self.sound.play_alarm()
                        self._last_alarm_beep = t
                    elif self.time_ctrl.alert_active and (t - self._last_alarm_beep) >= 1.2:
                        self.sound.play_alarm()
                        self._last_alarm_beep = t
                    elif events.hour_changed and displayed.minute == 0 and displayed.second == 0:
                        self.sound.play_chime()
                    elif events.second_ticked and not self.time_ctrl.paused:
                        self.sound.play_tick(events.second_value)

                screen.blit(frame_surf, (0, 0))

                toast_rem = self._toast_until - t
                toast_alpha = min(1.0, max(0.0, toast_rem / 0.5)) if toast_rem > 0 else 0.0

                hud_state = HUDState(
                    theme=self.theme,
                    displayed_time=displayed,
                    use_24h=self.use_24h,
                    paused=self.time_ctrl.paused,
                    is_real_time=self.time_ctrl.is_real_time,
                    muted=self.sound.muted if self.sound else True,
                    audio_available=self.sound.available if self.sound else False,
                    show_hud=self.show_hud,
                    show_digital=self.show_digital,
                    show_help=self.show_help,
                    alarm_time=self.time_ctrl.alarm_time,
                    timer_remaining=self.time_ctrl.remaining_timer_seconds(real_now),
                    alert_active=self.time_ctrl.alert_active,
                    alert_label=self.time_ctrl.alert_label,
                    alarm_input_active=self._alarm_input_active,
                    alarm_input_text=self._alarm_input_text,
                    toast_text=self._toast_text,
                    toast_alpha=toast_alpha,
                    fps_actual=clock.get_fps() or float(self.cfg.fps),
                )
                assert self.hud is not None
                self.hud.draw(screen, hud_state, t)

                pygame.display.set_caption(
                    f"Spider Clock  {displayed.strftime('%H:%M:%S')}  [{self.theme.name}]"
                    + ("  (PAUSED)" if self.time_ctrl.paused else "")
                )
                pygame.display.flip()
                clock.tick(self.cfg.fps)
        finally:
            pygame.quit()


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point for Spider Clock."""
    try:
        cfg = parse_cli_args(argv)
    except ValueError as exc:
        print(f"Error: {exc}")
        return 2
    app = SpiderClockApp(cfg)
    return app.run()
