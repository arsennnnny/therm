<div align="center">
  <img src="assets/icon.svg" width="84" height="84" alt="THERM icon"/>
  <h1>THERM</h1>
  <p><strong>Minimalist dark hardware thermal monitor &amp; performance profile switcher for Linux.</strong></p>

  <p>
    <a href="README.md">English</a> · <a href="README.ru.md">Русский</a>
  </p>

  <p>
    <img src="https://img.shields.io/badge/Platform-Linux%20(Wayland%20%7C%20X11)-13151A?style=flat-square&logo=linux&logoColor=ECEFF4" alt="Linux"/>
    <img src="https://img.shields.io/badge/Python-3.10%2B-13151A?style=flat-square&logo=python&logoColor=60A5FA" alt="Python 3.10+"/>
    <img src="https://img.shields.io/badge/UI-PyQt6%20%2B%20QPainter-13151A?style=flat-square&logo=qt&logoColor=4ADE80" alt="PyQt6"/>
    <img src="https://img.shields.io/badge/License-MIT-13151A?style=flat-square&color=F59E0B" alt="MIT License"/>
  </p>
</div>

<br/>

<p align="center">
  <img src="assets/preview.svg" alt="THERM dark minimalist hardware monitor preview" width="96%"/>
</p>

---

## Highlights

- **Obsidian Minimalist UI** — Custom anti-aliased `QPainter` radial arc gauges, smooth cubic sparklines, and a clean matte dark palette (`#0B0C0F` / `#13151A`) with zero clutter or heavy browser overhead.
- **Interactive Multi-Series Timeline** — Live rolling temperature chart for CPU, GPU, Storage, and Motherboard with mouse-hover crosshair tooltips and clickable legend filters.
- **Universal Linux Hardware Discovery** — Reads directly from Linux `sysfs` (`/sys/class/hwmon`, `/sys/class/drm`, `/sys/class/thermal`) with sub-millisecond polling and automatic vendor detection:
  - **CPUs**: Intel (`coretemp`), AMD Ryzen/EPYC (`k10temp`, `zenpower`), ARM / generic `thermal_zone`.
  - **GPUs**: AMD Radeon (`amdgpu` / `radeon`), NVIDIA (`nvidia-smi` / `nouveau`), Intel Arc & iGPU (`i915` / `xe`).
  - **Motherboards & Laptops**: Super I/O & EC chips (`nct67xx`, `it87/it86xx`, `asus-ec-sensors`, `thinkpad`, `dell_smm`, `gigabyte_wmi`, `spd5118`/`jc42` RAM, Wi-Fi, ACPI zones).
  - **Storage**: Multi-NVMe (`hwmon`), SATA `drivetemp`, plus rootless UDisks2 SMART polling for SATA SSD/HDD.
- **One-Click Performance Profiles** — Switch seamlessly between **☾ Silent** (whisper-quiet night mode), **◈ Balanced**, and **▲ Gaming** via Polkit (`pkexec`) or `power-profiles-daemon`.
- **Automatic CPU Thermal Frequency Guard** — Optional systemd daemon (`therm-thermal-guard.service`) that keeps full Turbo Boost enabled under normal loads and smoothly lowers CPU frequency if temperatures exceed 80°C (with hysteresis to avoid FPS stutter).
- **Bilingual (EN / RU)** — Auto-detects system locale with an instant `EN / RU` toggle in the header.
- **Native Wayland & X11** — Works across KDE Plasma, GNOME, XFCE, Hyprland, Sway, and i3.

---

## Hardware & Distro Support

| Component | Supported Backends |
| :--- | :--- |
| **CPU Telemetry** | `coretemp` (Intel), `k10temp` / `zenpower` (AMD), `cpu_thermal` / `thermal_zone` (ARM & generic) |
| **CPU Profiles & Guard** | `intel_pstate` (`no_turbo`, `max_perf_pct`, EPP) · `amd-pstate` / `acpi-cpufreq` (`boost`, `scaling_max_freq`, governor) |
| **GPU Telemetry** | `amdgpu` / `radeon` (hwmon + DRM sysfs) · NVIDIA (`nvidia-smi` + `nouveau`) · Intel (`i915` / `xe`) |
| **GPU Profiles** | AMD DPM (`low` / `auto`), safe `power1_cap` scaling, optional OverDrive · NVIDIA `nvidia-smi -pl` |
| **Motherboard / Fans / Volts** | All Linux `hwmon` drivers (`lm-sensors`), `acpitz` |
| **Drives** | `nvme` hwmon, `drivetemp` kernel module, `udisksctl` SMART (no root required) |

---

## Quick Install

### 1. Install dependencies

<details open>
<summary><strong>Fedora / Nobara / RHEL</strong></summary>

```bash
sudo dnf install python3-pyqt6 python3-psutil lm_sensors
```
</details>

<details>
<summary><strong>Ubuntu / Debian / Linux Mint / Pop!_OS</strong></summary>

```bash
sudo apt update && sudo apt install python3-pyqt6 python3-psutil lm-sensors
```
</details>

<details>
<summary><strong>Arch Linux / Manjaro / EndeavourOS / CachyOS</strong></summary>

```bash
sudo pacman -S python-pyqt6 python-psutil lm_sensors
```
</details>

<details>
<summary><strong>openSUSE Tumbleweed / Leap</strong></summary>

```bash
sudo zypper install python3-qt6 python3-psutil sensors
```
</details>

### 2. Clone & install

```bash
git clone https://github.com/arsennnnny/therm.git
cd therm

# User-only install (GUI + menu entry + desktop shortcut)
./install.sh

# Full install (also enables Silent / Balanced / Gaming profiles + CPU thermal guard)
./install.sh --with-profiles
```

You can also run directly without installing:

```bash
python3 -m therm          # Auto-detects language
python3 -m therm --lang en
python3 -m therm --lang ru
```

### Uninstall

```bash
./uninstall.sh
```

---

## Performance Profiles (`--with-profiles`)

When installed with `--with-profiles`, THERM installs a minimal, allowlisted root helper (`/usr/local/bin/therm-profile-ctl`) backed by a standard Polkit policy (`auth_admin_keep`) and the `therm-thermal-guard.service` daemon:

| Profile | CPU Behavior | GPU Behavior | Thermal Guard |
| :--- | :--- | :--- | :--- |
| **☾ Silent** | Turbo/Boost OFF, max frequency ~55%, `power` EPP | AMD `low` DPM + 50% power cap · NVIDIA reduced `-pl` | Steps down further ≥ 78°C |
| **◈ Balanced** | Full Turbo/Boost, `balance_performance` EPP | Stock clocks & default power cap (`auto`) | Soft frequency step-down ≥ 80°C |
| **▲ Gaming** | Full Turbo/Boost, `performance` EPP | Max power cap (`auto`) + optional OverDrive | Soft frequency step-down ≥ 82°C |

### Optional Configuration (`/etc/therm/config.json`)

By default, THERM uses safe stock GPU clocks (`0%` OverDrive) in **Gaming** mode. Power users on AMD GPUs can optionally enable gentle OverDrive or tune silent limits by creating `/etc/therm/config.json`:

```json
{
  "silent_cpu_max_pct": 55,
  "silent_gpu_power_ratio": 0.5,
  "gaming_amd_sclk_od": 0,
  "gaming_amd_mclk_od": 0
}
```

> **Note for AMD Polaris GPUs (RX 400/500):** THERM intentionally never writes to `amdgpu/pwm1_enable` to avoid the known `smu7` firmware bug that locks semi-passive Zero-RPM cards at ~2000 RPM.

---

## Project Structure

```text
therm/
├── therm/
│   ├── main.py              # Main window, obsidian QSS theme, profile switcher
│   ├── sensors_backend.py   # Universal Linux hwmon / DRM / nvidia-smi / UDisks2 collector
│   ├── widgets.py           # Custom QPainter radial gauges, sparklines, interactive chart
│   └── i18n.py              # EN / RU localization
├── system/
│   ├── therm-profile-ctl    # Universal CPU/GPU profile controller (Intel/AMD/NVIDIA)
│   ├── therm-thermal-guard.py
│   ├── therm-thermal-guard.service
│   ├── local.therm.profile.policy
│   └── therm.desktop.in
├── examples/
│   └── gigabyte-z370-quiet-fan.py  # Reference custom PWM fan daemon (IT8628/IT8686)
├── assets/
│   ├── icon.svg
│   └── preview.svg
├── install.sh
├── uninstall.sh
└── pyproject.toml
```

---

## License

Released under the [MIT License](LICENSE).
