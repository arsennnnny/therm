<div align="center">
  <img src="assets/icon.svg" width="84" height="84" alt="THERM icon"/>
  <h1>THERM</h1>
  <p><strong>Минималистичный тёмный монитор температур и переключатель профилей производительности для Linux.</strong></p>

  <p>
    <a href="README.md">English</a> · <a href="README.ru.md">Русский</a>
  </p>
</div>

<br/>

<p align="center">
  <img src="assets/preview.svg" alt="Скриншот THERM" width="96%"/>
</p>

---

## Возможности

- **Минималистичный тёмный интерфейс** — кастомные векторные виджеты на `PyQt6 + QPainter` (радиальные шкалы, плавные спарклайны, единая палитра Obsidian `#0B0C0F` / `#13151A`, минимальная нагрузка на CPU/RAM).
- **Интерактивный сводный график** — динамика температур CPU, GPU, накопителей и материнской платы с перекрестием при наведении и фильтрацией кривых кликом по легенде.
- **Универсальное определение железа на любом Linux** — прямое чтение `sysfs` (`/sys/class/hwmon`, `/sys/class/drm`, `/sys/class/thermal`) без тяжёлых зависимостей:
  - **Процессоры**: Intel (`coretemp`), AMD Ryzen/EPYC (`k10temp`, `zenpower`), ARM / `thermal_zone`.
  - **Видеокарты**: AMD Radeon (`amdgpu` / `radeon`), NVIDIA (`nvidia-smi` / `nouveau`), Intel Arc и встройки (`i915` / `xe`).
  - **Материнские платы и ноутбуки**: Super I/O и EC (`nct67xx`, `it87/it86xx`, `asus-ec-sensors`, `thinkpad`, `dell_smm`, `gigabyte_wmi`, датчики RAM, Wi-Fi, зоны `acpitz`), вентиляторы и напряжения.
  - **Накопители**: NVMe (`hwmon`), SATA (`drivetemp`), а также SMART-температуры через `udisksctl` без прав root.
- **Профили производительности в один клик** — **☾ Ночной** (тихий режим для ночи), **◈ Баланс** и **▲ Игры** (максимум производительности).
- **Термозащита процессора по частотам** — опциональный сервис `therm-thermal-guard.service` держит полный Turbo Boost в норме и плавно снижает частоты при перегреве выше 80°C (с гистерезисом `4°C`, чтобы не было дёрганий FPS).
- **Двуязычный интерфейс (`RU / EN`)** — автоопределение языка системы и быстрый переключатель в шапке окна.

---

## Установка

### 1. Установите зависимости

- **Fedora / Nobara:** `sudo dnf install python3-pyqt6 python3-psutil lm_sensors`
- **Ubuntu / Debian / Mint:** `sudo apt install python3-pyqt6 python3-psutil lm-sensors`
- **Arch / Manjaro / CachyOS:** `sudo pacman -S python-pyqt6 python-psutil lm_sensors`
- **openSUSE:** `sudo zypper install python3-qt6 python3-psutil sensors`

### 2. Скачайте и установите

```bash
git clone https://github.com/arsennnnny/therm.git
cd therm

# Базовая установка (приложение + пункт меню + ярлык на рабочем столе)
./install.sh

# Полная установка (+ переключение профилей Ночной/Баланс/Игры и термозащита CPU)
./install.sh --with-profiles
```

Запуск без установки:

```bash
python3 -m therm --lang ru
```

Удаление:

```bash
./uninstall.sh
```

---

## Профили производительности (`--with-profiles`)

| Профиль | Процессор | Видеокарта | Термозащита CPU |
| :--- | :--- | :--- | :--- |
| **☾ Ночной** | Turbo выкл, лимит частоты ~55%, `power` EPP | AMD `low` + лимит 50% мощности · NVIDIA сниженный `-pl` | Снижение ≥ 78°C |
| **◈ Баланс** | Полный Turbo Boost, `balance_performance` | Стоковые частоты и лимит мощности (`auto`) | Плавное снижение ≥ 80°C |
| **▲ Игры** | Полный Turbo Boost, `performance` EPP | Максимальный лимит мощности (`auto`) + опц. OverDrive | Плавное снижение ≥ 82°C |

При желании параметры профилей (например, мягкий разгон OverDrive для AMD в игровом режиме) можно задать в `/etc/therm/config.json`:

```json
{
  "silent_cpu_max_pct": 55,
  "silent_gpu_power_ratio": 0.5,
  "gaming_amd_sclk_od": 0,
  "gaming_amd_mclk_od": 0
}
```

---

## Лицензия

[MIT](LICENSE)
