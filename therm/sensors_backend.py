"""Universal Linux hardware telemetry collector.

Supports:
- CPUs: Intel (coretemp), AMD Ryzen/EPYC (k10temp, zenpower, fam15h_power),
  and ARM / generic thermal_zone fallback.
- GPUs: AMD (amdgpu / radeon via hwmon + DRM sysfs), NVIDIA (nvidia-smi + nouveau),
  and Intel Arc / integrated graphics (i915 / xe).
- Motherboards & Laptops: all Linux hwmon Super I/O & EC chips (it87/it86xx, nct67xx,
  asus-ec-sensors, thinkpad, dell_smm, gigabyte_wmi, spd5118/jc42 RAM, Wi-Fi, etc.).
- Storage: multi-NVMe hwmon, SATA drivetemp hwmon, and rootless UDisks2 SMART fallback.
"""

from __future__ import annotations

import glob
import os
import re
import shutil
import subprocess
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import psutil


# Friendly hints for Gigabyte Z370/Z390/B360 IT8628/IT8686 Super I/O boards
GIGABYTE_IT86_TEMPS: Dict[str, Tuple[str, str]] = {
    "temp1": ("System 1", "Системная плата"),
    "temp2": ("Chipset (PCH)", "Чипсет (PCH)"),
    "temp3": ("CPU Socket", "Сокет CPU"),
    "temp4": ("PCIe Zone", "Зона PCIe"),
    "temp5": ("VRM MOS", "VRM MOS"),
    "temp6": ("System 2", "Система 2"),
}

GIGABYTE_IT86_VOLTS: Dict[str, str] = {
    "in0": "Vcore",
    "in1": "VRIN · in1",
    "in2": "+12V · in2",
    "in3": "+5V · in3",
    "in5": "VSA / IO",
    "in6": "DRAM",
    "3VSB": "+3.3V SB",
    "Vbat": "CMOS Bat",
}

CPU_HWMON_CHIPS = {"coretemp", "k10temp", "zenpower", "zenergy", "fam15h_power", "cpu_thermal", "soc_thermal"}
GPU_HWMON_CHIPS = {"amdgpu", "radeon", "nouveau", "i915", "xe"}
STORAGE_HWMON_CHIPS = {"nvme", "drivetemp"}
ACPI_HWMON_CHIPS = {"acpitz"}


def _read_text(path: str) -> Optional[str]:
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as fh:
            return fh.read().strip()
    except OSError:
        return None


def _read_float(path: str) -> Optional[float]:
    txt = _read_text(path)
    if txt is None:
        return None
    try:
        return float(txt)
    except ValueError:
        return None


@dataclass
class SensorReading:
    key: str
    label: str
    sublabel: str
    value: float
    unit: str = "°C"
    high: float = 80.0
    crit: float = 95.0
    min_val: float = 0.0
    max_val: float = 0.0
    category: str = "other"


@dataclass
class CpuMetrics:
    name: str = "CPU"
    package_temp: Optional[float] = None
    package_high: float = 82.0
    package_crit: float = 100.0
    package_min: Optional[float] = None
    package_max: Optional[float] = None
    cores: List[SensorReading] = field(default_factory=list)
    load_percent: float = 0.0
    freq_ghz: float = 0.0
    fan_rpm: Optional[int] = None
    core_loads: List[float] = field(default_factory=list)


@dataclass
class GpuMetrics:
    name: str = "GPU"
    vendor: str = "unknown"  # amd | nvidia | intel | unknown
    temp: Optional[float] = None
    temp_crit: float = 95.0
    temp_min: Optional[float] = None
    temp_max: Optional[float] = None
    fan_rpm: Optional[int] = None
    fan_percent: Optional[int] = None
    fan_stopped: bool = False
    fan_max: int = 3500
    power_w: Optional[float] = None
    power_cap_w: Optional[float] = None
    voltage_v: Optional[float] = None
    busy_percent: Optional[int] = None
    vram_used_mb: Optional[float] = None
    vram_total_mb: Optional[float] = None
    sclk_mhz: Optional[int] = None
    mclk_mhz: Optional[int] = None


@dataclass
class SystemSnapshot:
    timestamp: float
    board_name: str
    cpu: CpuMetrics
    gpu: GpuMetrics
    motherboard_temps: List[SensorReading]
    acpi_temps: List[SensorReading]
    storage_temps: List[SensorReading]
    fans: List[SensorReading]
    voltages: List[SensorReading]
    hottest_temp: float
    hottest_label: str
    ram_used_gb: float
    ram_total_gb: float
    ram_percent: float


class HardwareMonitor:
    """Collects and maintains live Linux telemetry and rolling history."""

    def __init__(self, history_size: int = 120, lang: str = "en") -> None:
        self.history_size = history_size
        self.lang = lang
        self.cpu_name = self._detect_cpu_name()
        self.board_vendor = (_read_text("/sys/devices/virtual/dmi/id/board_vendor") or "").strip()
        self.board_name = self._detect_board_name()
        self.is_gigabyte_board = "gigabyte" in self.board_vendor.lower()

        self.amd_card_path = self._find_drm_card_by_vendor("0x1002")
        self.intel_card_path = self._find_drm_card_by_vendor("0x8086")
        self.has_nvidia_smi = shutil.which("nvidia-smi") is not None and self._probe_nvidia_smi()
        self.gpu_name, self.gpu_vendor = self._detect_gpu_info()

        self._peaks: Dict[str, Tuple[float, float]] = {}

        self.timestamps: deque[float] = deque(maxlen=history_size)
        self.history: Dict[str, deque[Optional[float]]] = {
            "cpu": deque(maxlen=history_size),
            "gpu": deque(maxlen=history_size),
            "storage": deque(maxlen=history_size),
            "mobo": deque(maxlen=history_size),
        }

        # Background UDisks2 SMART cache for SATA SSD/HDD
        self._smart_lock = threading.Lock()
        self._smart_drives: Dict[str, Tuple[str, str, float]] = {}
        self._stop_event = threading.Event()
        if shutil.which("udisksctl"):
            self._smart_thread = threading.Thread(
                target=self._smart_poll_loop, name="udisks-smart-poller", daemon=True
            )
            self._smart_thread.start()

        psutil.cpu_percent(interval=None)
        psutil.cpu_percent(interval=None, percpu=True)

    def set_lang(self, lang: str) -> None:
        self.lang = lang

    def stop(self) -> None:
        self._stop_event.set()

    def reset_peaks(self) -> None:
        self._peaks.clear()

    def _track_peak(self, key: str, value: float) -> Tuple[float, float]:
        if key not in self._peaks:
            self._peaks[key] = (value, value)
        else:
            lo, hi = self._peaks[key]
            self._peaks[key] = (min(lo, value), max(hi, value))
        return self._peaks[key]

    @staticmethod
    def _detect_cpu_name() -> str:
        cpuinfo = _read_text("/proc/cpuinfo") or ""
        for prefix in ("model name", "Model", "Hardware"):
            for line in cpuinfo.splitlines():
                if line.lower().startswith(prefix.lower()):
                    parts = line.split(":", 1)
                    if len(parts) == 2 and parts[1].strip():
                        raw = parts[1].strip()
                        raw = re.sub(r"\(R\)|\(TM\)|CPU\s+@.*$|with Radeon.*$", "", raw, flags=re.I).strip()
                        raw = re.sub(r"\s+", " ", raw)
                        return raw
        return "CPU"

    @staticmethod
    def _detect_board_name() -> str:
        vendor = (_read_text("/sys/devices/virtual/dmi/id/board_vendor") or "").strip()
        name = (_read_text("/sys/devices/virtual/dmi/id/board_name") or "").strip()
        if not name:
            name = (_read_text("/sys/devices/virtual/dmi/id/product_name") or "").strip()
        if not name:
            name = (_read_text("/proc/device-tree/model") or "").replace("\x00", "").strip()
        vendor_short = vendor.split()[0] if vendor else ""
        if vendor_short and name and vendor_short.lower() not in name.lower():
            return f"{vendor_short} {name}"
        return name or vendor or "Linux System"

    @staticmethod
    def _find_drm_card_by_vendor(vendor_hex: str) -> Optional[str]:
        for path in sorted(glob.glob("/sys/class/drm/card*/device")):
            v = (_read_text(os.path.join(path, "vendor")) or "").lower()
            if v == vendor_hex.lower():
                return path
        return None

    @staticmethod
    def _probe_nvidia_smi() -> bool:
        try:
            res = subprocess.run(
                ["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=2.0,
                check=False,
            )
            return res.returncode == 0 and bool(res.stdout.strip())
        except Exception:
            return False

    def _detect_gpu_info(self) -> Tuple[str, str]:
        if self.has_nvidia_smi:
            try:
                out = subprocess.check_output(
                    ["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"],
                    text=True,
                    stderr=subprocess.DEVNULL,
                    timeout=2.0,
                ).strip()
                if out:
                    return out.splitlines()[0].strip(), "nvidia"
            except Exception:
                pass

        if shutil.which("lspci"):
            try:
                out = subprocess.check_output(["lspci"], text=True, stderr=subprocess.DEVNULL, timeout=2.0)
                candidates: List[Tuple[int, str, str]] = []
                for line in out.splitlines():
                    if any(k in line for k in ("VGA compatible controller", "3D controller", "Display controller")):
                        desc = line.split(":", 2)[-1].strip()
                        low = desc.lower()
                        vendor = "amd" if ("amd" in low or "ati" in low or "radeon" in low) else (
                            "nvidia" if "nvidia" in low else ("intel" if "intel" in low else "unknown")
                        )
                        prio = 0 if vendor in ("amd", "nvidia") else 1
                        brackets = re.findall(r"\[([^\]]+)\]", desc)
                        name = desc[:44]
                        for b in reversed(brackets):
                            bl = b.lower()
                            if any(k in bl for k in ("radeon", "geforce", "rtx", "gtx", "rx ", "arc", "uhd", "iris", "vega", "navi")):
                                cleaned = b.split("/")[0].strip()
                                if "radeon" in bl and "rx 560" in bl:
                                    cleaned = "AMD Radeon RX 560"
                                name = cleaned
                                break
                        candidates.append((prio, name, vendor))
                if candidates:
                    candidates.sort(key=lambda x: x[0])
                    return candidates[0][1], candidates[0][2]
            except Exception:
                pass

        if self.amd_card_path:
            return "AMD Radeon GPU", "amd"
        if self.intel_card_path:
            return "Intel Graphics", "intel"
        return "GPU", "unknown"

    @staticmethod
    def _nvme_model_for_hwmon(hwdir: str) -> str:
        for rel in ("device/model", "device/device/model"):
            txt = _read_text(os.path.join(hwdir, rel))
            if txt:
                return txt.strip()
        return "NVMe SSD"

    @staticmethod
    def _drivetemp_model_for_hwmon(hwdir: str) -> str:
        for rel in ("device/model", "device/vendor"):
            txt = _read_text(os.path.join(hwdir, rel))
            if txt:
                return txt.strip()
        return "SATA Drive"

    def _smart_poll_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                out = subprocess.check_output(
                    ["udisksctl", "dump"],
                    text=True,
                    stderr=subprocess.DEVNULL,
                    timeout=5.0,
                )
                drives: Dict[str, Tuple[str, str, float]] = {}
                current_model = ""
                current_id = ""
                current_is_rotational = False
                for line in out.splitlines():
                    stripped = line.strip()
                    if stripped.startswith("/org/freedesktop/UDisks2/drives/"):
                        current_id = stripped.rstrip(":")
                        current_model = ""
                        current_is_rotational = False
                    elif stripped.startswith("Model:"):
                        current_model = stripped.split(":", 1)[1].strip()
                    elif stripped.startswith("RotationRate:"):
                        val = stripped.split(":", 1)[1].strip()
                        current_is_rotational = val not in ("0", "-1", "")
                    elif stripped.startswith("SmartTemperature:") and current_model:
                        try:
                            kelvin = float(stripped.split(":", 1)[1].strip())
                            if kelvin > 200.0:
                                temp_c = kelvin - 273.15
                                if "nvme" in current_id.lower() or "nvme" in current_model.lower():
                                    kind = "NVMe"
                                elif current_is_rotational:
                                    kind = "HDD"
                                else:
                                    kind = "SSD"
                                drives[current_model] = (current_model, kind, round(temp_c, 1))
                        except ValueError:
                            pass
                if drives:
                    with self._smart_lock:
                        self._smart_drives = drives
            except Exception:
                pass
            self._stop_event.wait(12.0)

    def _parse_dpm_clock(self, path: str) -> Optional[int]:
        txt = _read_text(path)
        if not txt:
            return None
        for line in txt.splitlines():
            if "*" in line:
                m = re.search(r"(\d+)\s*Mhz", line, re.IGNORECASE)
                if m:
                    return int(m.group(1))
        return None

    def _collect_nvidia(self, gpu: GpuMetrics, fans: List[SensorReading]) -> None:
        try:
            out = subprocess.check_output(
                [
                    "nvidia-smi",
                    "--query-gpu=temperature.gpu,fan.speed,power.draw,power.limit,utilization.gpu,memory.used,memory.total,clocks.gr",
                    "--format=csv,noheader,nounits",
                ],
                text=True,
                stderr=subprocess.DEVNULL,
                timeout=1.5,
            ).strip()
            if not out:
                return
            parts = [p.strip() for p in out.splitlines()[0].split(",")]
            if len(parts) < 8:
                return

            def _num(s: str) -> Optional[float]:
                try:
                    return float(s)
                except ValueError:
                    return None

            temp = _num(parts[0])
            fan_pct = _num(parts[1])
            pwr = _num(parts[2])
            pwr_cap = _num(parts[3])
            busy = _num(parts[4])
            mem_used = _num(parts[5])
            mem_tot = _num(parts[6])
            sclk = _num(parts[7])

            if temp is not None:
                lo, hi = self._track_peak("nvidia:temp", temp)
                gpu.temp = temp
                gpu.temp_crit = 92.0
                gpu.temp_min = lo
                gpu.temp_max = hi
            if fan_pct is not None:
                gpu.fan_percent = int(round(fan_pct))
                gpu.fan_stopped = gpu.fan_percent == 0
                lo, hi = self._track_peak("gpu:fan1", fan_pct)
                fans.append(
                    SensorReading(
                        key="gpu:fan1",
                        label="Видеокарта" if self.lang == "ru" else "GPU Fan",
                        sublabel="nvidia · %",
                        value=fan_pct,
                        unit="%",
                        high=100.0,
                        crit=100.0,
                        min_val=lo,
                        max_val=hi,
                        category="fan",
                    )
                )
            gpu.power_w = pwr
            gpu.power_cap_w = pwr_cap
            gpu.busy_percent = int(round(busy)) if busy is not None else None
            gpu.vram_used_mb = mem_used
            gpu.vram_total_mb = mem_tot
            gpu.sclk_mhz = int(round(sclk)) if sclk is not None else None
        except Exception:
            pass

    def collect(self) -> SystemSnapshot:
        now = time.time()
        cpu = CpuMetrics(name=self.cpu_name)
        gpu = GpuMetrics(name=self.gpu_name, vendor=self.gpu_vendor)
        mobo_temps: List[SensorReading] = []
        acpi_temps: List[SensorReading] = []
        storage_temps: List[SensorReading] = []
        fans: List[SensorReading] = []
        voltages: List[SensorReading] = []

        cpu.load_percent = psutil.cpu_percent(interval=None)
        cpu.core_loads = psutil.cpu_percent(interval=None, percpu=True)
        freq = psutil.cpu_freq()
        if freq and freq.current:
            cpu.freq_ghz = freq.current / 1000.0

        vm = psutil.virtual_memory()
        ram_used_gb = (vm.total - vm.available) / (1024 ** 3)
        ram_total_gb = vm.total / (1024 ** 3)
        ram_percent = vm.percent

        seen_drive_models = set()
        seen_gpu_hwmon = False

        for hwdir in sorted(glob.glob("/sys/class/hwmon/hwmon*")):
            chip = (_read_text(os.path.join(hwdir, "name")) or "").lower()

            if chip == "coretemp":
                for inp in sorted(glob.glob(os.path.join(hwdir, "temp*_input")), key=self._num_key):
                    raw = _read_float(inp)
                    if raw is None:
                        continue
                    val = raw / 1000.0
                    base = inp[:-6]
                    lbl = _read_text(base + "_label") or os.path.basename(base)
                    high = (_read_float(base + "_max") or 82000.0) / 1000.0
                    crit = (_read_float(base + "_crit") or 100000.0) / 1000.0
                    key = f"coretemp:{lbl}"
                    lo, hi = self._track_peak(key, val)
                    if "package" in lbl.lower():
                        cpu.package_temp = val
                        cpu.package_high = high
                        cpu.package_crit = crit
                        cpu.package_min = lo
                        cpu.package_max = hi
                    else:
                        cpu.cores.append(
                            SensorReading(
                                key=key,
                                label=lbl,
                                sublabel="CPU",
                                value=val,
                                high=high,
                                crit=crit,
                                min_val=lo,
                                max_val=hi,
                                category="cpu",
                            )
                        )

            elif chip in ("k10temp", "zenpower", "zenergy", "cpu_thermal", "soc_thermal"):
                for inp in sorted(glob.glob(os.path.join(hwdir, "temp*_input")), key=self._num_key):
                    raw = _read_float(inp)
                    if raw is None:
                        continue
                    val = raw / 1000.0
                    if val <= -10 or val >= 130:
                        continue
                    base = inp[:-6]
                    lbl = _read_text(base + "_label") or os.path.basename(base)
                    key = f"{chip}:{lbl}"
                    lo, hi = self._track_peak(key, val)
                    is_pkg = any(k in lbl.lower() for k in ("tctl", "tdie", "package", "temp1"))
                    if cpu.package_temp is None or is_pkg:
                        cpu.package_temp = val
                        cpu.package_high = 85.0
                        cpu.package_crit = 95.0
                        cpu.package_min = lo
                        cpu.package_max = hi
                    else:
                        cpu.cores.append(
                            SensorReading(
                                key=key,
                                label=lbl,
                                sublabel=chip,
                                value=val,
                                high=85.0,
                                crit=95.0,
                                min_val=lo,
                                max_val=hi,
                                category="cpu",
                            )
                        )

            elif chip in ("amdgpu", "radeon"):
                seen_gpu_hwmon = True
                gpu.vendor = "amd"
                for inp in sorted(glob.glob(os.path.join(hwdir, "temp*_input")), key=self._num_key):
                    raw = _read_float(inp)
                    if raw is None:
                        continue
                    val = raw / 1000.0
                    if val <= -10 or val >= 130:
                        continue
                    base = inp[:-6]
                    lbl = _read_text(base + "_label") or "edge"
                    crit = (_read_float(base + "_crit") or 95000.0) / 1000.0
                    key = f"{chip}:{lbl}"
                    lo, hi = self._track_peak(key, val)
                    if gpu.temp is None or lbl.lower() == "edge":
                        gpu.temp = val
                        gpu.temp_crit = crit
                        gpu.temp_min = lo
                        gpu.temp_max = hi

                fan_raw = _read_float(os.path.join(hwdir, "fan1_input"))
                pwm_raw = _read_float(os.path.join(hwdir, "pwm1"))
                pwm_en = _read_float(os.path.join(hwdir, "pwm1_enable"))
                if fan_raw is not None:
                    if pwm_raw is not None and int(round(pwm_raw)) == 0 and pwm_en == 2.0:
                        gpu.fan_rpm = 0
                        gpu.fan_stopped = True
                    else:
                        gpu.fan_rpm = int(round(fan_raw))
                        gpu.fan_stopped = gpu.fan_rpm == 0
                    fan_max = _read_float(os.path.join(hwdir, "fan1_max"))
                    if fan_max and fan_max > 0:
                        gpu.fan_max = int(round(fan_max))
                    lo, hi = self._track_peak("gpu:fan1", float(gpu.fan_rpm))
                    fans.append(
                        SensorReading(
                            key="gpu:fan1",
                            label="Видеокарта" if self.lang == "ru" else "GPU Fan",
                            sublabel=f"{chip} · Zero-RPM" if gpu.fan_stopped else f"{chip} · fan1",
                            value=float(gpu.fan_rpm),
                            unit="RPM",
                            high=float(gpu.fan_max),
                            crit=float(gpu.fan_max),
                            min_val=lo,
                            max_val=hi,
                            category="fan",
                        )
                    )

                pwr_raw = _read_float(os.path.join(hwdir, "power1_average"))
                if pwr_raw is None:
                    pwr_raw = _read_float(os.path.join(hwdir, "power1_input"))
                if pwr_raw is not None:
                    gpu.power_w = pwr_raw / 1_000_000.0
                cap_raw = _read_float(os.path.join(hwdir, "power1_cap"))
                if cap_raw is not None:
                    gpu.power_cap_w = cap_raw / 1_000_000.0

                v_raw = _read_float(os.path.join(hwdir, "in0_input"))
                if v_raw is not None:
                    gpu.voltage_v = v_raw / 1000.0
                    lo, hi = self._track_peak("gpu:vddgfx", gpu.voltage_v)
                    voltages.append(
                        SensorReading(
                            key="gpu:vddgfx",
                            label="GPU vddgfx",
                            sublabel=chip,
                            value=gpu.voltage_v,
                            unit="V",
                            high=1.35,
                            crit=1.5,
                            min_val=lo,
                            max_val=hi,
                            category="voltage",
                        )
                    )

            elif chip in ("nouveau", "i915", "xe") and not self.has_nvidia_smi and not seen_gpu_hwmon:
                for inp in sorted(glob.glob(os.path.join(hwdir, "temp*_input")), key=self._num_key):
                    raw = _read_float(inp)
                    if raw is None:
                        continue
                    val = raw / 1000.0
                    if val <= -10 or val >= 130:
                        continue
                    base = inp[:-6]
                    lbl = _read_text(base + "_label") or "GPU"
                    lo, hi = self._track_peak(f"{chip}:{lbl}", val)
                    if gpu.temp is None:
                        gpu.temp = val
                        gpu.temp_min = lo
                        gpu.temp_max = hi
                fan_raw = _read_float(os.path.join(hwdir, "fan1_input"))
                if fan_raw is not None:
                    gpu.fan_rpm = int(round(fan_raw))
                    lo, hi = self._track_peak("gpu:fan1", float(gpu.fan_rpm))
                    fans.append(
                        SensorReading(
                            key="gpu:fan1",
                            label="Видеокарта" if self.lang == "ru" else "GPU Fan",
                            sublabel=f"{chip} · fan1",
                            value=float(gpu.fan_rpm),
                            unit="RPM",
                            high=3000.0,
                            crit=3500.0,
                            min_val=lo,
                            max_val=hi,
                            category="fan",
                        )
                    )

            elif chip == "nvme":
                model = self._nvme_model_for_hwmon(hwdir)
                seen_drive_models.add(model.lower())
                for inp in sorted(glob.glob(os.path.join(hwdir, "temp*_input")), key=self._num_key):
                    raw = _read_float(inp)
                    if raw is None:
                        continue
                    val = raw / 1000.0
                    base = inp[:-6]
                    lbl = _read_text(base + "_label") or "Composite"
                    if "sensor" in lbl.lower() and any("composite" in r.key.lower() for r in storage_temps if model in r.label):
                        continue
                    high = (_read_float(base + "_max") or 80000.0) / 1000.0
                    crit = (_read_float(base + "_crit") or 90000.0) / 1000.0
                    bar_high = min(high, 75.0) if high > 85.0 else high
                    key = f"nvme:{os.path.basename(hwdir)}:{lbl}"
                    lo, hi = self._track_peak(key, val)
                    title = model if lbl.lower() == "composite" else f"{model} ({lbl})"
                    storage_temps.append(
                        SensorReading(
                            key=key,
                            label=title,
                            sublabel="NVMe · hwmon",
                            value=val,
                            high=bar_high,
                            crit=min(crit, 90.0),
                            min_val=lo,
                            max_val=hi,
                            category="storage",
                        )
                    )

            elif chip == "drivetemp":
                model = self._drivetemp_model_for_hwmon(hwdir)
                seen_drive_models.add(model.lower())
                raw = _read_float(os.path.join(hwdir, "temp1_input"))
                if raw is not None:
                    val = raw / 1000.0
                    key = f"drivetemp:{os.path.basename(hwdir)}"
                    lo, hi = self._track_peak(key, val)
                    storage_temps.append(
                        SensorReading(
                            key=key,
                            label=model,
                            sublabel="SATA · drivetemp",
                            value=val,
                            high=60.0,
                            crit=70.0,
                            min_val=lo,
                            max_val=hi,
                            category="storage",
                        )
                    )

            elif chip == "acpitz":
                for idx, inp in enumerate(
                    sorted(glob.glob(os.path.join(hwdir, "temp*_input")), key=self._num_key), 1
                ):
                    raw = _read_float(inp)
                    if raw is None:
                        continue
                    val = raw / 1000.0
                    if val < -20 or val > 130:
                        continue
                    key = f"acpitz:temp{idx}"
                    lo, hi = self._track_peak(key, val)
                    zone_lbl = f"ACPI Зона {idx}" if self.lang == "ru" else f"ACPI Zone {idx}"
                    acpi_temps.append(
                        SensorReading(
                            key=key,
                            label=zone_lbl,
                            sublabel=f"acpitz · temp{idx}",
                            value=val,
                            high=75.0,
                            crit=95.0,
                            min_val=lo,
                            max_val=hi,
                            category="acpi",
                        )
                    )

            else:
                is_giga_it86 = self.is_gigabyte_board and (chip.startswith("it86") or chip.startswith("it87"))
                for inp in sorted(glob.glob(os.path.join(hwdir, "temp*_input")), key=self._num_key):
                    raw = _read_float(inp)
                    if raw is None:
                        continue
                    val = raw / 1000.0
                    if val <= 0.0 or val >= 125.0:
                        continue
                    base = inp[:-6]
                    chan = os.path.basename(base)
                    hw_lbl = _read_text(base + "_label")
                    if hw_lbl:
                        friendly = hw_lbl
                    elif is_giga_it86 and chan in GIGABYTE_IT86_TEMPS:
                        friendly = GIGABYTE_IT86_TEMPS[chan][1 if self.lang == "ru" else 0]
                    else:
                        friendly = f"{chip} {chan}"
                    key = f"{chip}:{os.path.basename(hwdir)}:{chan}"
                    lo, hi = self._track_peak(key, val)
                    mobo_temps.append(
                        SensorReading(
                            key=key,
                            label=friendly,
                            sublabel=f"{chip} · {chan}",
                            value=val,
                            high=75.0,
                            crit=90.0,
                            min_val=lo,
                            max_val=hi,
                            category="mobo",
                        )
                    )

                for inp in sorted(glob.glob(os.path.join(hwdir, "fan*_input")), key=self._num_key):
                    raw = _read_float(inp)
                    if raw is None:
                        continue
                    rpm = int(round(raw))
                    base = inp[:-6]
                    chan = os.path.basename(base)
                    hw_lbl = _read_text(base + "_label")
                    if hw_lbl:
                        friendly = hw_lbl
                    elif chan == "fan1":
                        friendly = "CPU / Система 1" if self.lang == "ru" else "CPU / System 1"
                    else:
                        num = chan.replace("fan", "")
                        friendly = f"Вентилятор {num}" if self.lang == "ru" else f"Fan {num}"
                    if cpu.fan_rpm is None and (
                        (hw_lbl and "cpu" in hw_lbl.lower()) or chan == "fan1"
                    ):
                        cpu.fan_rpm = rpm
                    key = f"{chip}:{os.path.basename(hwdir)}:{chan}"
                    lo, hi = self._track_peak(key, float(rpm))
                    fans.append(
                        SensorReading(
                            key=key,
                            label=friendly,
                            sublabel=f"{chip} · {chan}",
                            value=float(rpm),
                            unit="RPM",
                            high=2500.0,
                            crit=3000.0,
                            min_val=lo,
                            max_val=hi,
                            category="fan",
                        )
                    )

                for inp in sorted(glob.glob(os.path.join(hwdir, "in*_input")), key=self._num_key):
                    raw = _read_float(inp)
                    if raw is None:
                        continue
                    volts = raw / 1000.0
                    base = inp[:-6]
                    chan = os.path.basename(base)
                    hw_lbl = _read_text(base + "_label") or chan
                    if volts <= 0.005 and hw_lbl == chan:
                        continue
                    friendly = GIGABYTE_IT86_VOLTS.get(hw_lbl, hw_lbl) if is_giga_it86 else hw_lbl
                    key = f"{chip}:{os.path.basename(hwdir)}:{hw_lbl}"
                    lo, hi = self._track_peak(key, volts)
                    voltages.append(
                        SensorReading(
                            key=key,
                            label=friendly,
                            sublabel=f"{chip} · {chan}",
                            value=volts,
                            unit="V",
                            high=3.6,
                            crit=4.0,
                            min_val=lo,
                            max_val=hi,
                            category="voltage",
                        )
                    )

        if cpu.package_temp is None:
            for tz in sorted(glob.glob("/sys/class/thermal/thermal_zone*")):
                t_type = (_read_text(os.path.join(tz, "type")) or "").lower()
                raw = _read_float(os.path.join(tz, "temp"))
                if raw is None:
                    continue
                val = raw / 1000.0
                if val <= 0 or val >= 125:
                    continue
                if any(k in t_type for k in ("pkg", "cpu", "soc", "tctl", "acpitz")):
                    lo, hi = self._track_peak(f"tz:{t_type}", val)
                    cpu.package_temp = val
                    cpu.package_min = lo
                    cpu.package_max = hi
                    break

        if self.amd_card_path and not self.has_nvidia_smi:
            busy = _read_float(os.path.join(self.amd_card_path, "gpu_busy_percent"))
            if busy is not None:
                gpu.busy_percent = int(round(busy))
            vram_used = _read_float(os.path.join(self.amd_card_path, "mem_info_vram_used"))
            vram_total = _read_float(os.path.join(self.amd_card_path, "mem_info_vram_total"))
            if vram_used is not None and vram_total is not None and vram_total > 0:
                gpu.vram_used_mb = vram_used / (1024 * 1024)
                gpu.vram_total_mb = vram_total / (1024 * 1024)
            gpu.sclk_mhz = self._parse_dpm_clock(os.path.join(self.amd_card_path, "pp_dpm_sclk"))
            gpu.mclk_mhz = self._parse_dpm_clock(os.path.join(self.amd_card_path, "pp_dpm_mclk"))
        elif self.has_nvidia_smi:
            self._collect_nvidia(gpu, fans)

        with self._smart_lock:
            smart_copy = dict(self._smart_drives)
        for model, (_, kind, temp_c) in sorted(smart_copy.items()):
            ml = model.lower()
            if any(ml in s or s in ml for s in seen_drive_models):
                continue
            key = f"smart:{model}"
            lo, hi = self._track_peak(key, temp_c)
            storage_temps.append(
                SensorReading(
                    key=key,
                    label=model,
                    sublabel=f"{kind} · SMART",
                    value=temp_c,
                    high=55.0 if kind == "HDD" else 65.0,
                    crit=65.0 if kind == "HDD" else 75.0,
                    min_val=lo,
                    max_val=hi,
                    category="storage",
                )
            )

        candidates: List[Tuple[float, str]] = []
        if cpu.package_temp is not None:
            candidates.append((cpu.package_temp, "CPU"))
        if gpu.temp is not None:
            candidates.append((gpu.temp, "GPU"))
        for r in mobo_temps:
            candidates.append((r.value, r.label))
        for r in storage_temps:
            candidates.append((r.value, r.label))
        hottest_temp, hottest_label = max(candidates, key=lambda x: x[0]) if candidates else (0.0, "—")

        self.timestamps.append(now)
        self.history["cpu"].append(cpu.package_temp)
        self.history["gpu"].append(gpu.temp)
        self.history["storage"].append(max((r.value for r in storage_temps), default=None))
        self.history["mobo"].append(max((r.value for r in mobo_temps), default=None))

        return SystemSnapshot(
            timestamp=now,
            board_name=self.board_name,
            cpu=cpu,
            gpu=gpu,
            motherboard_temps=mobo_temps,
            acpi_temps=acpi_temps,
            storage_temps=storage_temps,
            fans=fans,
            voltages=voltages,
            hottest_temp=hottest_temp,
            hottest_label=hottest_label,
            ram_used_gb=ram_used_gb,
            ram_total_gb=ram_total_gb,
            ram_percent=ram_percent,
        )

    @staticmethod
    def _num_key(path: str) -> Tuple[int, str]:
        m = re.search(r"(\d+)", os.path.basename(path))
        return (int(m.group(1)) if m else 0, path)
