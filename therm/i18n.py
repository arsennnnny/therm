"""Lightweight EN / RU localization for THERM."""

from __future__ import annotations

import locale
import os
from typing import Dict

STRINGS: Dict[str, Dict[str, str]] = {
    "en": {
        "window_title": "THERM — Hardware Thermal Monitor",
        "ram_prefix": "RAM",
        "gb": "GB",
        "sec_short": "s",
        "mhz": "MHz",
        "ghz": "GHz",
        "watt": "W",
        "volt": "V",
        "on_top": "Always on top",
        "reset_peaks": "Reset peaks",
        "profile_label": "PROFILE",
        "prof_silent_btn": "☾  Silent",
        "prof_balanced_btn": "◈  Balanced",
        "prof_gaming_btn": "▲  Gaming",
        "prof_silent_tip": "Whisper-quiet night mode: lower CPU frequency & boost off, low-power GPU, quiet fans",
        "prof_balanced_tip": "Daily balanced mode: full CPU boost with thermal protection, stock GPU clocks, quiet fan curve",
        "prof_gaming_tip": "Maximum performance for gaming: full CPU boost (performance EPP), full GPU power limit & active cooling",
        "prof_silent_sum": "CPU Quiet (No Boost)  ·  GPU Low Power  ·  Minimal Noise",
        "prof_balanced_sum": "CPU Full Boost (80°C Guard)  ·  GPU Stock  ·  Quiet Cooling",
        "prof_gaming_sum": "CPU Max Performance  ·  GPU Full Power  ·  Active Cooling",
        "prof_applying": "Applying profile (authenticate if prompted)…",
        "prof_cancelled": "Profile switch cancelled",
        "prof_not_installed": "Run ./install.sh --with-profiles to enable system profiles",
        "cpu_section": "PROCESSOR",
        "gpu_section": "GRAPHICS",
        "fan_prefix": "Fan",
        "core_prefix": "Core",
        "gpu_fan": "Fan",
        "gpu_power": "Power",
        "gpu_clock": "Core Clock",
        "gpu_voltage": "Voltage",
        "fan_stopped": "0 RPM (Stop)",
        "fan_stopped_sub": "Zero-RPM (0%)",
        "chart_title": "TEMPERATURE TIMELINE",
        "chart_hint": "hover chart for details",
        "chart_now": "now",
        "chart_collecting": "Collecting telemetry…",
        "series_cpu": "CPU",
        "series_gpu": "GPU",
        "series_storage": "Disk",
        "series_mobo": "Board",
        "mobo_section": "MOTHERBOARD",
        "storage_section": "STORAGE",
        "acpi_section": "ACPI & THERMAL ZONES",
        "fans_section": "FANS",
        "volts_section": "VOLTAGES",
        "idle_fans": "+{n} idle (0 RPM)",
        "no_sensors": "No sensors detected",
        "no_fans": "No RPM sensors detected",
        "no_volts": "No voltage sensors",
        "no_drives": "No drive sensors detected",
        "board_fallback": "Motherboard",
        "cpu_fallback": "Processor",
        "gpu_fallback": "Graphics",
        "gpu_fan_label": "GPU Fan",
        "cpu_fan_label": "CPU / System 1",
        "fan_n": "Fan {n}",
        "acpi_zone": "Thermal Zone {n}",
        "mobo_ch": "Board {ch}",
    },
    "ru": {
        "window_title": "THERM — Монитор температур",
        "ram_prefix": "ОЗУ",
        "gb": "ГБ",
        "sec_short": "с",
        "mhz": "МГц",
        "ghz": "ГГц",
        "watt": "Вт",
        "volt": "В",
        "on_top": "Поверх окон",
        "reset_peaks": "Сброс пиков",
        "profile_label": "ПРОФИЛЬ",
        "prof_silent_btn": "☾  Ночной",
        "prof_balanced_btn": "◈  Баланс",
        "prof_gaming_btn": "▲  Игры",
        "prof_silent_tip": "Супер-тихий ночной режим: снижение частот CPU без Turbo, GPU в low, минимальные обороты кулеров",
        "prof_balanced_tip": "Повседневный режим: полный Turbo Boost с термозащитой от 80°C, GPU сток, тихая кривая кулера",
        "prof_gaming_tip": "Максимум для игр: CPU Performance + Turbo Boost, полный лимит мощности GPU и активный обдув",
        "prof_silent_sum": "CPU Тихий (без Turbo)  ·  GPU Low Power  ·  Минимум шума",
        "prof_balanced_sum": "CPU Turbo (защита 80°C)  ·  GPU Сток  ·  Тихий кулер",
        "prof_gaming_sum": "CPU Максимум (Performance)  ·  GPU Полная мощность  ·  Активный обдув",
        "prof_applying": "Применение профиля (подтвердите пароль)…",
        "prof_cancelled": "Переключение отменено",
        "prof_not_installed": "Установите профили через ./install.sh --with-profiles",
        "cpu_section": "ПРОЦЕССОР",
        "gpu_section": "ВИДЕОКАРТА",
        "fan_prefix": "Кулер",
        "core_prefix": "Ядро",
        "gpu_fan": "Вентилятор",
        "gpu_power": "Мощность",
        "gpu_clock": "Частота ядра",
        "gpu_voltage": "Напряжение",
        "fan_stopped": "0 RPM (Стоп)",
        "fan_stopped_sub": "Zero-RPM (0%)",
        "chart_title": "ДИНАМИКА ТЕМПЕРАТУР",
        "chart_hint": "наведите на график для деталей",
        "chart_now": "сейчас",
        "chart_collecting": "Сбор телеметрии…",
        "series_cpu": "CPU",
        "series_gpu": "GPU",
        "series_storage": "Диск",
        "series_mobo": "Плата",
        "mobo_section": "МАТЕРИНСКАЯ ПЛАТА",
        "storage_section": "НАКОПИТЕЛИ",
        "acpi_section": "ТЕРМОЗОНЫ ACPI",
        "fans_section": "ВЕНТИЛЯТОРЫ",
        "volts_section": "НАПРЯЖЕНИЯ",
        "idle_fans": "+{n} не подкл. (0 RPM)",
        "no_sensors": "Датчики не найдены",
        "no_fans": "Датчики RPM не найдены",
        "no_volts": "Датчики напряжений не найдены",
        "no_drives": "Датчики дисков не найдены",
        "board_fallback": "Материнская плата",
        "cpu_fallback": "Процессор",
        "gpu_fallback": "Видеокарта",
        "gpu_fan_label": "Видеокарта",
        "cpu_fan_label": "CPU / Система 1",
        "fan_n": "Вентилятор {n}",
        "acpi_zone": "Термозона {n}",
        "mobo_ch": "Плата {ch}",
    },
}


def detect_default_lang() -> str:
    env_lang = os.environ.get("THERM_LANG", "").strip().lower()
    if env_lang in STRINGS:
        return env_lang
    for key in ("LC_ALL", "LC_MESSAGES", "LANG"):
        val = os.environ.get(key, "").lower()
        if val.startswith("ru"):
            return "ru"
        if val and not val.startswith("c"):
            return "en"
    try:
        loc = (locale.getlocale()[0] or "").lower()
        if loc.startswith("ru"):
            return "ru"
    except Exception:
        pass
    return "en"
