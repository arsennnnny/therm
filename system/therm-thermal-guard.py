#!/usr/bin/env python3
"""Universal Linux CPU thermal frequency guard for THERM.

Supports both Intel (intel_pstate: max_perf_pct + no_turbo) and
AMD / ARM / generic cpufreq (scaling_max_freq + cpufreq/boost).
Synchronizes with /var/lib/therm-profile (silent | balanced | gaming).
"""

from __future__ import annotations

import collections
import glob
import signal
import subprocess
import sys
import time
from pathlib import Path

PSTATE_DIR = Path("/sys/devices/system/cpu/intel_pstate")
NO_TURBO = PSTATE_DIR / "no_turbo"
MAX_PERF_PCT = PSTATE_DIR / "max_perf_pct"
CPUFREQ_BOOST = Path("/sys/devices/system/cpu/cpufreq/boost")
PROFILE_FILE = Path("/var/lib/therm-profile")
PROFILE_CTL = Path("/usr/local/bin/therm-profile-ctl")

POLL_SEC = 1.0
HYSTERESIS_C = 4.0
STEP_UP_PCT = 5
STEP_DOWN_PCT = 10

PROFILE_TIERS: dict[str, tuple[int, bool, list[tuple[float, int, bool]]]] = {
    "silent": (
        55,
        True,
        [
            (85.0, 35, True),
            (78.0, 45, True),
        ],
    ),
    "balanced": (
        100,
        False,
        [
            (92.0, 45, True),
            (88.0, 58, True),
            (84.0, 70, False),
            (80.0, 85, False),
        ],
    ),
    "gaming": (
        100,
        False,
        [
            (93.0, 45, True),
            (90.0, 58, True),
            (86.0, 72, False),
            (82.0, 88, False),
        ],
    ),
}

_running = True


def _on_signal(signum, frame) -> None:
    global _running
    _running = False


def read_profile() -> str:
    try:
        val = PROFILE_FILE.read_text(encoding="utf-8").strip().lower()
        if val in PROFILE_TIERS:
            return val
    except OSError:
        pass
    return "balanced"


def find_cpu_hwmon() -> Path | None:
    for p in sorted(glob.glob("/sys/class/hwmon/hwmon*")):
        hp = Path(p)
        try:
            name = (hp / "name").read_text(encoding="utf-8").strip().lower()
            if name in ("coretemp", "k10temp", "zenpower", "zenergy", "cpu_thermal", "soc_thermal"):
                return hp
        except OSError:
            continue
    return None


def read_cpu_temp_c(hwmon_dir: Path | None) -> float | None:
    temps: list[float] = []
    if hwmon_dir is not None:
        for tf in sorted(hwmon_dir.glob("temp*_input")):
            try:
                v = int(tf.read_text(encoding="utf-8").strip()) / 1000.0
                if 5.0 < v < 125.0:
                    temps.append(v)
            except (OSError, ValueError):
                continue
    if temps:
        return max(temps)

    for tz in sorted(glob.glob("/sys/class/thermal/thermal_zone*")):
        tp = Path(tz)
        try:
            ttype = (tp / "type").read_text(encoding="utf-8").strip().lower()
            if any(k in ttype for k in ("pkg", "cpu", "soc", "tctl", "acpitz")):
                v = int((tp / "temp").read_text(encoding="utf-8").strip()) / 1000.0
                if 5.0 < v < 125.0:
                    return v
        except (OSError, ValueError):
            continue
    return None


def read_int(path: Path, default: int = -1) -> int:
    try:
        return int(path.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return default


def write_int(path: Path, val: int) -> bool:
    try:
        path.write_text(f"{val}\n", encoding="ascii")
        return True
    except OSError:
        return False


def apply_cpu_limit(pct: int, boost_off: bool, use_intel_pstate: bool) -> None:
    if use_intel_pstate:
        nt = 1 if boost_off else 0
        if read_int(NO_TURBO, -1) != nt:
            write_int(NO_TURBO, nt)
        # Ensure min_perf_pct never blocks thermal throttling below gaming floor
        min_p = PSTATE_DIR / "min_perf_pct"
        cur_min = read_int(min_p, 17)
        if cur_min > pct:
            write_int(min_p, max(17, pct - 5))
        if read_int(MAX_PERF_PCT, -1) != pct:
            write_int(MAX_PERF_PCT, pct)
        return

    if CPUFREQ_BOOST.exists():
        bval = 0 if boost_off else 1
        if read_int(CPUFREQ_BOOST, -1) != bval:
            write_int(CPUFREQ_BOOST, bval)

    ratio = max(0.35, min(1.0, pct / 100.0))
    for cpu_dir in sorted(glob.glob("/sys/devices/system/cpu/cpu*/cpufreq")):
        cp = Path(cpu_dir)
        lo = read_int(cp / "cpuinfo_min_freq", -1)
        hi = read_int(cp / "cpuinfo_max_freq", -1)
        if lo > 0 and hi > 0:
            target = hi if ratio >= 0.99 else max(lo, int(hi * ratio))
            if abs(read_int(cp / "scaling_max_freq", -1) - target) > 50000:
                write_int(cp / "scaling_max_freq", target)


def main() -> int:
    signal.signal(signal.SIGTERM, _on_signal)
    signal.signal(signal.SIGINT, _on_signal)

    use_intel = PSTATE_DIR.exists()
    hwmon_dir = None
    for _ in range(10):
        hwmon_dir = find_cpu_hwmon()
        if hwmon_dir is not None:
            break
        time.sleep(0.5)

    min_pct = max(25, read_int(PSTATE_DIR / "min_perf_pct", 25)) if use_intel else 35
    last_profile = read_profile()

    if PROFILE_CTL.exists():
        subprocess.run([str(PROFILE_CTL), "set", last_profile], check=False)

    base_pct, base_boost_off, _ = PROFILE_TIERS[last_profile]
    cur_pct = base_pct
    active_tier_idx: int | None = None
    apply_cpu_limit(cur_pct, base_boost_off, use_intel)

    temp_window: collections.deque[float] = collections.deque(maxlen=3)
    last_log_ts = 0.0

    print(
        f"[therm-thermal-guard] Started backend={'intel_pstate' if use_intel else 'cpufreq'} "
        f"profile={last_profile} base_pct={base_pct}%",
        flush=True,
    )

    try:
        while _running:
            profile = read_profile()
            base_pct, base_boost_off, tiers = PROFILE_TIERS[profile]

            if profile != last_profile:
                last_profile = profile
                active_tier_idx = None
                cur_pct = base_pct
                apply_cpu_limit(cur_pct, base_boost_off, use_intel)
                print(f"[therm-thermal-guard] Switched profile={profile}", flush=True)

            if hwmon_dir is None or not hwmon_dir.exists():
                hwmon_dir = find_cpu_hwmon()

            raw_t = read_cpu_temp_c(hwmon_dir)
            now = time.monotonic()

            if raw_t is not None:
                temp_window.append(raw_t)
                avg_t = sum(temp_window) / len(temp_window)
                eff_t = raw_t if raw_t >= 86.0 else avg_t

                desired_tier: int | None = None
                for idx, (enter_c, _, _) in enumerate(tiers):
                    if eff_t >= enter_c:
                        desired_tier = idx
                        break

                if desired_tier is not None and (active_tier_idx is None or desired_tier < active_tier_idx):
                    active_tier_idx = desired_tier
                elif active_tier_idx is not None:
                    while active_tier_idx is not None:
                        enter_c = tiers[active_tier_idx][0]
                        if eff_t <= (enter_c - HYSTERESIS_C):
                            active_tier_idx = (active_tier_idx + 1) if (active_tier_idx + 1 < len(tiers)) else None
                        else:
                            break

                if active_tier_idx is None:
                    target_pct = base_pct
                    target_boost_off = base_boost_off
                else:
                    _, target_pct, tier_boost_off = tiers[active_tier_idx]
                    target_boost_off = tier_boost_off or base_boost_off

                target_pct = max(min_pct, min(100, target_pct))
                if target_pct < cur_pct:
                    cur_pct = max(target_pct, cur_pct - STEP_DOWN_PCT)
                elif target_pct > cur_pct:
                    cur_pct = min(target_pct, cur_pct + STEP_UP_PCT)

                apply_cpu_limit(cur_pct, target_boost_off, use_intel)

                if (now - last_log_ts) >= 60.0 or (active_tier_idx is not None and (now - last_log_ts) >= 15.0):
                    last_log_ts = now
                    state = profile.upper() if active_tier_idx is None else f"{profile.upper()}_THROTTLE_T{active_tier_idx + 1}"
                    print(
                        f"[therm-thermal-guard] temp={eff_t:.1f}C state={state} "
                        f"max_pct={cur_pct}% boost_off={target_boost_off}",
                        flush=True,
                    )

            time.sleep(POLL_SEC)
    finally:
        apply_cpu_limit(100, False, use_intel)
        print("[therm-thermal-guard] Stopped, restored default 100% CPU frequency.", flush=True)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
