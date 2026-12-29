"""Easing functions, mechanical gear animations, spider morphing, and time controller."""

from __future__ import annotations

import datetime
import math
import random
from dataclasses import dataclass

# Cog rotation profiles: (degrees_per_cycle, cycle_seconds)
COG_CLASSES: dict[str, tuple[float, float]] = {
    "cw24": (-15.0, 2.0),
    "cw20": (-18.0, 2.0),
    "ccw12": (30.0, 2.0),
}


def bounce_out(t: float) -> float:
    """Standard bounce-out easing in [0, 1]."""
    t = min(max(t, 0.0), 1.0)
    if t < 1.0 / 2.75:
        return 7.5625 * t * t
    if t < 2.0 / 2.75:
        t -= 1.5 / 2.75
        return 7.5625 * t * t + 0.75
    if t < 2.5 / 2.75:
        t -= 2.25 / 2.75
        return 7.5625 * t * t + 0.9375
    t -= 2.625 / 2.75
    return 7.5625 * t * t + 0.984375


def bounce_in(t: float) -> float:
    """Inverse bounce-in easing in [0, 1]."""
    return 1.0 - bounce_out(1.0 - t)


def power1_out(t: float) -> float:
    """Quadratic ease-out in [0, 1]."""
    t = min(max(t, 0.0), 1.0)
    return 1.0 - (1.0 - t) * (1.0 - t)


def ease_out_cubic(t: float) -> float:
    """Smooth cubic ease-out in [0, 1]."""
    t = min(max(t, 0.0), 1.0)
    return 1.0 - (1.0 - t) ** 3


@dataclass
class FrameEvents:
    """Discrete clock events emitted on a frame update (used by audio/HUD)."""

    second_ticked: bool = False
    second_value: int = 0
    minute_changed: bool = False
    hour_changed: bool = False
    alarm_triggered: bool = False
    timer_finished: bool = False


class TimeController:
    """Manages real/offset clock time, pausing, stepping, alarms, and countdown timers."""

    def __init__(
        self,
        fixed_time: tuple[int, int, int] | None = None,
        alarm_time: tuple[int, int, int] | None = None,
        timer_seconds: int | None = None,
        now: datetime.datetime | None = None,
    ) -> None:
        base_now = now or datetime.datetime.now()
        self.anchor_shown: datetime.datetime | None = None
        self.anchor_real: datetime.datetime | None = None
        self.paused: bool = False
        self.manual_jump_version: int = 0

        if fixed_time is not None:
            h, m, s = fixed_time
            self.anchor_shown = base_now.replace(hour=h, minute=m, second=s, microsecond=0)
            self.anchor_real = base_now

        self.alarm_time: tuple[int, int, int] | None = alarm_time
        self._alarm_last_fired_key: tuple[int, int, int, int] | None = None

        self.timer_duration: int | None = None
        self.timer_end_real: datetime.datetime | None = None
        self.timer_remaining_paused: float | None = None

        self.alert_active: bool = False
        self.alert_label: str = ""

        if timer_seconds is not None and timer_seconds > 0:
            self.start_timer(timer_seconds, now=base_now)

    @property
    def is_real_time(self) -> bool:
        return self.anchor_shown is None and not self.paused

    def current_time(self, real_now: datetime.datetime | None = None) -> datetime.datetime:
        """Compute the displayed datetime for the given real wall-clock timestamp."""
        now = real_now or datetime.datetime.now()
        if self.anchor_shown is None:
            return now
        if self.paused or self.anchor_real is None:
            return self.anchor_shown
        return self.anchor_shown + (now - self.anchor_real)

    def toggle_pause(self, real_now: datetime.datetime | None = None) -> bool:
        """Toggle pause state and return the new paused flag."""
        now = real_now or datetime.datetime.now()
        cur = self.current_time(now)
        if self.anchor_shown is None:
            self.anchor_shown = cur
        self.paused = not self.paused
        if self.paused:
            self.anchor_shown = cur
            if self.timer_end_real is not None:
                rem = (self.timer_end_real - now).total_seconds()
                self.timer_remaining_paused = max(0.0, rem)
                self.timer_end_real = None
        else:
            self.anchor_real = now
            if self.timer_remaining_paused is not None:
                self.timer_end_real = now + datetime.timedelta(
                    seconds=self.timer_remaining_paused
                )
                self.timer_remaining_paused = None
        return self.paused

    def step(
        self, delta: datetime.timedelta, real_now: datetime.datetime | None = None
    ) -> datetime.datetime:
        """Shift displayed time by delta and bump jump version for instant hand tween."""
        now = real_now or datetime.datetime.now()
        cur = self.current_time(now)
        self.anchor_shown = cur + delta
        self.anchor_real = now
        self.manual_jump_version += 1
        return self.anchor_shown

    def reset_to_real(self) -> None:
        """Return clock immediately to live system time."""
        self.anchor_shown = None
        self.anchor_real = None
        self.paused = False
        self.manual_jump_version += 1

    def set_alarm(self, alarm_time: tuple[int, int, int] | None) -> None:
        """Configure or clear the alarm time."""
        self.alarm_time = alarm_time
        self._alarm_last_fired_key = None

    def set_quick_alarm(
        self, minutes_ahead: int = 5, real_now: datetime.datetime | None = None
    ) -> tuple[int, int, int]:
        """Set an alarm N minutes ahead of the currently displayed time."""
        target = self.current_time(real_now) + datetime.timedelta(minutes=minutes_ahead)
        val = (target.hour, target.minute, 0)
        self.set_alarm(val)
        return val

    def start_timer(
        self, seconds: int, now: datetime.datetime | None = None
    ) -> None:
        """Start a countdown timer for the given number of seconds."""
        base = now or datetime.datetime.now()
        self.timer_duration = int(seconds)
        if self.paused:
            self.timer_remaining_paused = float(seconds)
            self.timer_end_real = None
        else:
            self.timer_end_real = base + datetime.timedelta(seconds=seconds)
            self.timer_remaining_paused = None

    def cancel_timer(self) -> None:
        """Clear any running or paused countdown timer."""
        self.timer_duration = None
        self.timer_end_real = None
        self.timer_remaining_paused = None

    def remaining_timer_seconds(
        self, real_now: datetime.datetime | None = None
    ) -> float | None:
        """Return remaining timer seconds, or None if no timer is active."""
        if self.timer_remaining_paused is not None:
            return self.timer_remaining_paused
        if self.timer_end_real is None:
            return None
        now = real_now or datetime.datetime.now()
        return max(0.0, (self.timer_end_real - now).total_seconds())

    def dismiss_alert(self) -> bool:
        """Dismiss an active alarm/timer alert. Returns True if one was active."""
        if not self.alert_active:
            return False
        self.alert_active = False
        self.alert_label = ""
        return True

    def check_alerts(
        self,
        displayed: datetime.datetime,
        real_now: datetime.datetime | None = None,
    ) -> tuple[bool, bool]:
        """Check whether an alarm or timer just triggered. Returns (alarm, timer)."""
        now = real_now or datetime.datetime.now()
        alarm_fired = False
        timer_fired = False

        if self.alarm_time is not None:
            ah, am, asec = self.alarm_time
            if (
                displayed.hour == ah
                and displayed.minute == am
                and displayed.second == asec
            ):
                fire_key = (displayed.toordinal(), ah, am, asec)
                if self._alarm_last_fired_key != fire_key:
                    self._alarm_last_fired_key = fire_key
                    self.alert_active = True
                    self.alert_label = f"ALARM {ah:02d}:{am:02d}"
                    alarm_fired = True

        if self.timer_end_real is not None and now >= self.timer_end_real:
            self.timer_end_real = None
            self.timer_duration = None
            self.alert_active = True
            self.alert_label = "TIMER COMPLETE"
            timer_fired = True

        return alarm_fired, timer_fired


class Animator:
    """Drives gear stepping, spider face & leg morphs, hand angles, and mouse physics."""

    def __init__(self, rng: random.Random | None = None) -> None:
        self._rng = rng or random.Random()
        self.face_next: float = 5.0
        self.face_start: float | None = None
        self.face_val: float = 0.0

        self.hand_next: float = 1.0
        self.hand_morph_start: float | None = None

        self.min_morph_start: float | None = None
        self.hr_morph_start: float | None = None
        self.twitch_start: float | None = None

        # Hand tween state (fixes the original 5.5s step lag bug via jump tracking)
        self._slot: int | None = None
        self._last_jump_version: int = -1
        self._from_min: float | None = None
        self._to_min: float = 0.0
        self._from_hr: float | None = None
        self._to_hr: float = 0.0
        self._tween_start: float = 0.0
        self._tween_duration: float = 0.5

        # Discrete change trackers
        self._last_second: int | None = None
        self._last_minute: int | None = None
        self._last_hour: int | None = None

        # Smoothly damped mouse parallax in [-1, 1]
        self.mouse_target: tuple[float, float] = (0.0, 0.0)
        self.mouse_smooth: tuple[float, float] = (0.0, 0.0)

    def set_mouse_normalized(self, nx: float, ny: float) -> None:
        """Update normalized pointer target in [-1.0, 1.0]."""
        self.mouse_target = (
            max(-1.0, min(1.0, nx)),
            max(-1.0, min(1.0, ny)),
        )

    def update_parallax(self, dt: float) -> tuple[float, float]:
        """Exponentially smooth mouse parallax offset."""
        alpha = min(1.0, dt * 6.0)
        sx = self.mouse_smooth[0] + (self.mouse_target[0] - self.mouse_smooth[0]) * alpha
        sy = self.mouse_smooth[1] + (self.mouse_target[1] - self.mouse_smooth[1]) * alpha
        self.mouse_smooth = (sx, sy)
        return self.mouse_smooth

    def trigger_spider_twitch(self, t: float) -> None:
        """Trigger a playful spider bounce + simultaneous face/leg flex."""
        self.twitch_start = t
        self.face_start = t
        self.hand_morph_start = t
        self.min_morph_start = t
        self.hr_morph_start = t

    def web_bounce_offset(self, t: float) -> float:
        """Vertical silk-thread bounce displacement in SVG user units."""
        if self.twitch_start is None:
            return 0.0
        elapsed = t - self.twitch_start
        if elapsed < 0.0 or elapsed >= 1.4:
            if elapsed >= 1.4:
                self.twitch_start = None
            return 0.0
        return 11.0 * math.exp(-3.4 * elapsed) * math.sin(14.0 * elapsed)

    def cog_angle(self, cls: str, t: float) -> float:
        """Stepped mechanical gear rotation angle in degrees."""
        deg, cyc = COG_CLASSES[cls]
        n = int(t // cyc)
        p = (t - n * cyc) / 1.0
        return deg * (n + bounce_out(min(p, 1.0)))

    def face(self, t: float, alert_active: bool = False) -> float:
        """Spider face morph factor in [0, 1]."""
        if alert_active:
            return 0.5 + 0.5 * math.sin(t * 14.0)

        if self.face_start is None and t >= self.face_next:
            self.face_start = self.face_next
        if self.face_start is not None:
            e = t - self.face_start
            if e >= 2.5:
                self.face_start = None
                self.face_next = t + self._rng.choice([4.0 + 0.25 * i for i in range(17)])
                self.face_val = 0.0
                return 0.0
            seg = int(e / 0.5)
            p = power1_out((e - seg * 0.5) / 0.5)
            self.face_val = p if seg % 2 == 0 else 1.0 - p
        else:
            self.face_val = 0.0
        return self.face_val

    def _pulse_morph(self, start: float | None, t: float, duration: float = 0.6) -> tuple[float, float | None]:
        if start is None:
            return 0.0, None
        e = t - start
        if e < 0.0 or e >= duration:
            return 0.0, None
        half = duration / 2.0
        if e < half:
            return bounce_in(e / half), start
        return 1.0 - bounce_in((e - half) / half), start

    def hand_morphs(
        self, t: float, sec_angle: float, alert_active: bool = False
    ) -> tuple[float, float, float]:
        """Return (hr_morph, min_morph, sec_morph) in [0, 1]."""
        if alert_active:
            pulse = 0.5 + 0.5 * math.sin(t * 18.0)
            return pulse * 0.85, pulse, pulse

        if t >= self.hand_next:
            self.hand_next = t + 6.5
            a = sec_angle % 360.0
            if (30.0 < a < 150.0) or (210.0 < a < 330.0):
                self.hand_morph_start = t

        sec_m, self.hand_morph_start = self._pulse_morph(self.hand_morph_start, t, 0.5)
        min_m, self.min_morph_start = self._pulse_morph(self.min_morph_start, t, 0.7)
        hr_m, self.hr_morph_start = self._pulse_morph(self.hr_morph_start, t, 0.85)
        return hr_m, min_m, sec_m

    def time_angles(
        self,
        displayed: datetime.datetime,
        t: float,
        manual_jump_version: int = 0,
        paused: bool = False,
    ) -> tuple[float, float, float, FrameEvents]:
        """Compute (hr_deg, min_deg, sec_deg, events) with instant manual step response."""
        events = FrameEvents(second_value=displayed.second)

        if self._last_second is not None and displayed.second != self._last_second:
            events.second_ticked = True
        if self._last_minute is not None and displayed.minute != self._last_minute:
            events.minute_changed = True
            self.min_morph_start = t
        if self._last_hour is not None and displayed.hour != self._last_hour:
            events.hour_changed = True
            self.hr_morph_start = t

        self._last_second = displayed.second
        self._last_minute = displayed.minute
        self._last_hour = displayed.hour

        s = displayed.second + displayed.microsecond / 1e6
        sec_tick = displayed.second
        frac = s - sec_tick
        if paused:
            sec_angle = sec_tick * 6.0
        else:
            prev = (sec_tick - 1) * 6.0
            sec_angle = prev + 6.0 * bounce_out(frac / 0.5)

        slot = int(t // 5.5)
        jumped = manual_jump_version != self._last_jump_version
        if self._slot != slot or jumped:
            cur_min = self._current_min_angle(t)
            cur_hr = self._current_hr_angle(t)
            self._slot = slot
            self._last_jump_version = manual_jump_version

            m_val = displayed.minute + s / 60.0
            h_val = (displayed.hour % 12) + m_val / 60.0
            target_min = m_val * 6.0
            target_hr = h_val * 30.0

            if cur_min is None or cur_hr is None:
                self._from_min, self._to_min = target_min, target_min
                self._from_hr, self._to_hr = target_hr, target_hr
            else:
                self._from_min = cur_min
                self._to_min = target_min
                self._from_hr = cur_hr
                self._to_hr = target_hr
                # Take shortest continuous rotation across 0/360 boundary
                while self._to_min - self._from_min > 180.0:
                    self._to_min -= 360.0
                while self._to_min - self._from_min < -180.0:
                    self._to_min += 360.0
                while self._to_hr - self._from_hr > 180.0:
                    self._to_hr -= 360.0
                while self._to_hr - self._from_hr < -180.0:
                    self._to_hr += 360.0

            self._tween_start = t
            self._tween_duration = 0.35 if jumped else 0.5

        min_angle = self._current_min_angle(t)
        hr_angle = self._current_hr_angle(t)
        assert min_angle is not None and hr_angle is not None
        return hr_angle, min_angle, sec_angle, events

    def _current_min_angle(self, t: float) -> float | None:
        if self._from_min is None:
            return None
        p = ease_out_cubic(min(max((t - self._tween_start) / self._tween_duration, 0.0), 1.0))
        return self._from_min + (self._to_min - self._from_min) * p

    def _current_hr_angle(self, t: float) -> float | None:
        if self._from_hr is None:
            return None
        p = ease_out_cubic(min(max((t - self._tween_start) / self._tween_duration, 0.0), 1.0))
        return self._from_hr + (self._to_hr - self._from_hr) * p
