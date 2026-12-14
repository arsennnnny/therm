#!/usr/bin/env python3
"""
Reference quiet CPU fan controller for Gigabyte Z370/Z390 (IT8628/IT8686E + coretemp)
synchronized with THERM profiles (/var/lib/therm-profile: silent | balanced | gaming).

Note: Gigabyte Z370 boards often run PWM1 with inverted (active-low) polarity
(raw_pwm = 255 - speed). Adjust INVERTED_PWM and MIN_SAFE_SPEED for your fan.
"""

import collections
import glob
import signal
import sys
import time
from pathlib import Path

PROFILE_FILE = Path("/var/lib/therm-profile")

INVERTED_PWM = True
MIN_SAFE_SPEED = 63
BOOST_HOLD_SEC = 20.0
POLL_SEC = 1.5
STEP_UP = 10
STEP_DOWN = 4

_running = True


def _on_signal(signum, frame):
    global _running
    _running = False


def read_profile() -> str:
    try:
        val = PROFILE_FILE.read_text(encoding="utf-8").strip().lower()
        if val in ("silent", "balanced", "gaming"):
            return val
    except OSError:
        pass
    return "balanced"


def find_hwmon(target_names: tuple[str, ...]) -> Path | None:
    for p in sorted(glob.glob("/sys/class/hwmon/hwmon*")):
        hp = Path(p)
        try:
            name = (hp / "name").read_text(encoding="utf-8").strip()
            if name in target_names:
                return hp
        except OSError:
            continue
    return None


def read_cpu_temp_c(coretemp_dir: Path | None, it87_dir: Path | None) -> float | None:
    temps: list[float] = []
    if coretemp_dir is not None:
        for tf in sorted(coretemp_dir.glob("temp*_input")):
            try:
                v = int(tf.read_text().strip()) / 1000.0
                if 5.0 < v < 120.0:
                    temps.append(v)
            except (OSError, ValueError):
                continue
    if temps:
        return max(temps)
    if it87_dir is not None:
        try:
            v = int((it87_dir / "temp3_input").read_text().strip()) / 1000.0
            if 5.0 < v < 120.0:
                return v
        except (OSError, ValueError):
            pass
    return None


def read_int(path: Path, default: int = -1) -> int:
    try:
        return int(path.read_text().strip())
    except (OSError, ValueError):
        return default


def write_val(path: Path, val: int) -> bool:
    try:
        path.write_text(f"{val}\n", encoding="ascii")
        return True
    except OSError:
        return False


def compute_logical_speed(temp_c: float, boosted: bool, profile: str) -> int:
    if profile == "silent":
        if temp_c >= 86.0:
            return 235
        if temp_c >= 80.0:
            return int(115 + (temp_c - 80.0) * 18.0)
        if temp_c >= 75.0:
            return int(80 + (temp_c - 75.0) * 7.0)
        if boosted:
            return 80
        return MIN_SAFE_SPEED

    if profile == "gaming":
        if temp_c >= 84.0:
            return 240
        if temp_c >= 74.0:
            return int(155 + (temp_c - 74.0) * 8.5)
        if temp_c >= 62.0:
            return int(92 + (temp_c - 62.0) * 5.2)
        if boosted:
            return 95
        return 76

    if temp_c >= 86.0:
        return 235
    if temp_c >= 78.0:
        return int(130 + (temp_c - 78.0) * 13.0)
    if temp_c > 70.0:
        return int(88 + (temp_c - 70.0) * 5.2)
    if boosted:
        return 88
    return 65


def to_raw_pwm(logical_speed: int, inverted: bool) -> int:
    clamped = max(MIN_SAFE_SPEED, min(255, int(logical_speed)))
    return (255 - clamped) if inverted else clamped


def main():
    signal.signal(signal.SIGTERM, _on_signal)
    signal.signal(signal.SIGINT, _on_signal)

    it87_dir = None
    for _ in range(15):
        it87_dir = find_hwmon(("it8628", "it8686", "it87"))
        if it87_dir is not None and (it87_dir / "pwm1").exists():
            break
        time.sleep(1.0)

    if it87_dir is None:
        print("[cpu-quiet-fan] ERROR: hwmon it8628/it87 not found!", file=sys.stderr, flush=True)
        sys.exit(1)

    coretemp_dir = find_hwmon(("coretemp", "k10temp", "zenpower"))
    cpu_pwm_file = it87_dir / "pwm1"
    cpu_en_file = it87_dir / "pwm1_enable"
    cpu_fan_file = it87_dir / "fan1_input"

    write_val(cpu_en_file, 1)
    last_profile = read_profile()
    dynamic_min_speed = MIN_SAFE_SPEED
    cur_speed = 76 if last_profile == "gaming" else (65 if last_profile == "balanced" else dynamic_min_speed)
    write_val(cpu_pwm_file, to_raw_pwm(cur_speed, INVERTED_PWM))

    cpu_window: collections.deque[float] = collections.deque(maxlen=3)
    cpu_boosted = False
    last_hot_ts = 0.0
    low_rpm_streak = 0

    try:
        while _running:
            profile = read_profile()
            if profile != last_profile:
                last_profile = profile
                cpu_boosted = False

            boost_enter = 75.0 if profile == "silent" else (62.0 if profile == "gaming" else 70.0)
            boost_exit = boost_enter - 5.0

            if coretemp_dir is None or not coretemp_dir.exists():
                coretemp_dir = find_hwmon(("coretemp", "k10temp", "zenpower"))
            if read_int(cpu_en_file, 1) != 1:
                write_val(cpu_en_file, 1)

            raw_cpu_t = read_cpu_temp_c(coretemp_dir, it87_dir)
            now = time.monotonic()

            if raw_cpu_t is None:
                target_speed = 110
            else:
                cpu_window.append(raw_cpu_t)
                avg_t = sum(cpu_window) / len(cpu_window)
                eff_cpu_t = raw_cpu_t if raw_cpu_t >= 78.0 else avg_t
                if eff_cpu_t > boost_enter:
                    cpu_boosted = True
                    last_hot_ts = now
                elif cpu_boosted and eff_cpu_t <= boost_exit and (now - last_hot_ts) >= BOOST_HOLD_SEC:
                    cpu_boosted = False
                target_speed = compute_logical_speed(eff_cpu_t, cpu_boosted, profile)

            target_speed = max(dynamic_min_speed, min(255, int(target_speed)))
            if target_speed > cur_speed:
                cur_speed = min(target_speed, cur_speed + STEP_UP)
            elif target_speed < cur_speed:
                cur_speed = max(target_speed, cur_speed - STEP_DOWN)

            write_val(cpu_pwm_file, to_raw_pwm(cur_speed, INVERTED_PWM))

            cpu_rpm = read_int(cpu_fan_file, -1)
            if 0 <= cpu_rpm < 200:
                low_rpm_streak += 1
                if low_rpm_streak >= 2:
                    dynamic_min_speed = min(90, dynamic_min_speed + 4)
                    write_val(cpu_pwm_file, to_raw_pwm(110, INVERTED_PWM))
                    time.sleep(1.5)
                    cur_speed = max(cur_speed, dynamic_min_speed)
                    write_val(cpu_pwm_file, to_raw_pwm(cur_speed, INVERTED_PWM))
                    low_rpm_streak = 0
            else:
                low_rpm_streak = 0

            time.sleep(POLL_SEC)
    finally:
        write_val(cpu_en_file, 2)


if __name__ == "__main__":
    main()
