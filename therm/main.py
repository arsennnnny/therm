#!/usr/bin/env python3
"""THERM — Minimalist dark hardware thermal monitor & profile switcher for Linux."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from PyQt6.QtCore import QProcess, Qt, QTimer
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import (
    QApplication,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from therm.i18n import STRINGS, detect_default_lang
from therm.sensors_backend import HardwareMonitor, SensorReading, SystemSnapshot
from therm.widgets import (
    BG_CARD,
    BG_CARD_ALT,
    BG_WELL,
    BG_WINDOW,
    BORDER_HOVER,
    BORDER_SUBTLE,
    TEXT_MUTED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    CorePill,
    MiniSparkline,
    MultiSeriesChart,
    RadialTempGauge,
    SensorRow,
    StatusDot,
    init_fonts,
    thermal_color,
)


PROFILE_STATE_FILE = Path("/var/lib/therm-profile")
PROFILE_CTL_PATH = "/usr/local/bin/therm-profile-ctl"

# key -> (accent_hex, bg_hex, border_hex)
PROFILE_COLORS: Dict[str, Tuple[str, str, str]] = {
    "silent": ("#818CF8", "#181B2C", "#363C66"),
    "balanced": ("#34D399", "#13221D", "#244A3D"),
    "gaming": ("#F59E0B", "#251E12", "#54401C"),
}


def build_stylesheet(font_ui: str, font_mono: str) -> str:
    return f"""
QMainWindow, QWidget#RootScrollContent {{
    background-color: {BG_WINDOW};
    color: {TEXT_PRIMARY};
    font-family: '{font_ui}', 'Noto Sans', sans-serif;
}}

QScrollArea {{
    background-color: {BG_WINDOW};
    border: none;
}}

QScrollBar:vertical {{
    background: {BG_WINDOW};
    width: 6px;
    margin: 4px 2px 4px 2px;
}}
QScrollBar::handle:vertical {{
    background: #252A36;
    border-radius: 3px;
    min-height: 28px;
}}
QScrollBar::handle:vertical:hover {{
    background: #363D4E;
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}

QFrame#Card {{
    background-color: {BG_CARD};
    border: 1px solid {BORDER_SUBTLE};
    border-radius: 14px;
}}

QFrame#CorePill, QFrame#StatTile, QFrame#VoltChip {{
    background-color: {BG_WELL};
    border: 1px solid #191D26;
    border-radius: 8px;
}}

QFrame#Divider {{
    background-color: #1B1F28;
    max-height: 1px;
    min-height: 1px;
}}

QLabel#AppTitle {{
    color: {TEXT_PRIMARY};
    font-family: '{font_ui}';
    font-size: 14px;
    font-weight: 700;
    letter-spacing: 3px;
}}

QLabel#HwSubtitle {{
    color: {TEXT_MUTED};
    font-size: 11px;
    font-weight: 400;
}}

QLabel#SectionTitle {{
    color: {TEXT_SECONDARY};
    font-size: 10px;
    font-weight: 600;
    letter-spacing: 1.4px;
}}

QLabel#CardModel {{
    color: {TEXT_PRIMARY};
    font-size: 13px;
    font-weight: 500;
}}

QLabel#HeroBadge {{
    color: {TEXT_SECONDARY};
    background-color: {BG_WELL};
    border: 1px solid #1C202A;
    border-radius: 7px;
    padding: 3px 8px;
    font-family: '{font_mono}';
    font-size: 11px;
}}

QLabel#MicroMuted {{
    color: {TEXT_MUTED};
    font-size: 10px;
    font-weight: 500;
}}

QLabel#StatValue {{
    color: {TEXT_PRIMARY};
    font-family: '{font_mono}';
    font-size: 12px;
    font-weight: 600;
}}

QLabel#RowLabel {{
    color: {TEXT_PRIMARY};
    font-size: 11.5px;
    font-weight: 500;
}}

QLabel#RowSub {{
    color: {TEXT_MUTED};
    font-family: '{font_mono}';
    font-size: 9px;
}}

QLabel#RowPeak {{
    color: {TEXT_MUTED};
    font-family: '{font_mono}';
    font-size: 9px;
}}

QLabel#VoltLabel {{
    color: {TEXT_SECONDARY};
    font-size: 10px;
}}

QLabel#VoltVal {{
    color: {TEXT_PRIMARY};
    font-family: '{font_mono}';
    font-size: 11px;
    font-weight: 600;
}}

QPushButton#PillBtn {{
    background-color: {BG_CARD};
    color: {TEXT_SECONDARY};
    border: 1px solid {BORDER_SUBTLE};
    border-radius: 8px;
    padding: 4px 10px;
    font-size: 11px;
    font-weight: 500;
}}
QPushButton#PillBtn:hover {{
    background-color: {BG_CARD_ALT};
    border-color: {BORDER_HOVER};
    color: {TEXT_PRIMARY};
}}
QPushButton#PillBtn:checked {{
    background-color: #1B2230;
    border-color: #364766;
    color: #93C5FD;
}}

QPushButton#RateBtn {{
    background-color: transparent;
    color: {TEXT_MUTED};
    border: none;
    border-radius: 6px;
    padding: 3px 8px;
    font-family: '{font_mono}';
    font-size: 10.5px;
    font-weight: 500;
}}
QPushButton#RateBtn:hover {{
    color: {TEXT_PRIMARY};
}}
QPushButton#RateBtn:checked {{
    background-color: #1D212B;
    color: {TEXT_PRIMARY};
}}

QFrame#RateGroup {{
    background-color: {BG_CARD};
    border: 1px solid {BORDER_SUBTLE};
    border-radius: 8px;
}}

QFrame#ProfileBar {{
    background-color: {BG_CARD};
    border: 1px solid {BORDER_SUBTLE};
    border-radius: 12px;
}}

QFrame#ProfileTrack {{
    background-color: {BG_WELL};
    border: 1px solid #191D26;
    border-radius: 9px;
}}

QPushButton#ProfileBtn {{
    background-color: transparent;
    color: {TEXT_SECONDARY};
    border: 1px solid transparent;
    border-radius: 7px;
    padding: 5px 14px;
    font-size: 11.5px;
    font-weight: 600;
}}
QPushButton#ProfileBtn:hover {{
    color: {TEXT_PRIMARY};
    background-color: #151820;
}}
QPushButton#ProfileBtn:disabled {{
    color: {TEXT_MUTED};
}}

QLabel#ProfileSummary {{
    color: {TEXT_SECONDARY};
    font-family: '{font_mono}';
    font-size: 10.5px;
}}

QPushButton#LegendPill {{
    background-color: {BG_WELL};
    color: {TEXT_SECONDARY};
    border: 1px solid #1C202A;
    border-radius: 7px;
    padding: 3px 9px;
    font-family: '{font_mono}';
    font-size: 10.5px;
    font-weight: 500;
}}
QPushButton#LegendPill:hover {{
    border-color: {BORDER_HOVER};
    color: {TEXT_PRIMARY};
}}
QPushButton#LegendPill:!checked {{
    background-color: transparent;
    color: {TEXT_MUTED};
    border-color: #161922;
}}
"""


def _make_card() -> QFrame:
    card = QFrame()
    card.setObjectName("Card")
    return card


def _make_divider() -> QFrame:
    line = QFrame()
    line.setObjectName("Divider")
    line.setFrameShape(QFrame.Shape.HLine)
    return line


class StatTile(QFrame):
    """Compact metric tile for GPU telemetry."""

    def __init__(self, title: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("StatTile")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 7, 10, 7)
        lay.setSpacing(2)

        self._title = QLabel(title)
        self._title.setObjectName("MicroMuted")
        self._val = QLabel("—")
        self._val.setObjectName("StatValue")
        lay.addWidget(self._title)
        lay.addWidget(self._val)

    def set_title(self, title: str) -> None:
        self._title.setText(title)

    def set_value(self, text: str) -> None:
        self._val.setText(text)


class VoltChip(QFrame):
    """Compact dark voltage readout chip."""

    def __init__(self, label: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("VoltChip")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 5, 8, 5)
        lay.setSpacing(6)
        self._lbl = QLabel(label)
        self._lbl.setObjectName("VoltLabel")
        self._val = QLabel("—")
        self._val.setObjectName("VoltVal")
        self._val.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        lay.addWidget(self._lbl, 1)
        lay.addWidget(self._val)

    def set_value(self, volts: float) -> None:
        self._val.setText(f"{volts:.2f} V")


class ThermWindow(QMainWindow):
    def __init__(
        self,
        monitor: HardwareMonitor,
        lang: str,
        stylesheet: str,
        icon_path: Optional[str] = None,
    ) -> None:
        super().__init__()
        self.monitor = monitor
        self.lang = lang if lang in STRINGS else "en"
        self.has_profile_ctl = os.path.exists(PROFILE_CTL_PATH) and shutil.which("pkexec") is not None
        self.has_ppd = shutil.which("powerprofilesctl") is not None

        self.resize(1120, 868)
        self.setMinimumSize(940, 720)
        if icon_path and os.path.exists(icon_path):
            self.setWindowIcon(QIcon(icon_path))

        self._core_pills: Dict[str, CorePill] = {}
        self._mobo_rows: Dict[str, SensorRow] = {}
        self._storage_rows: Dict[str, SensorRow] = {}
        self._acpi_rows: Dict[str, SensorRow] = {}
        self._fan_rows: Dict[str, SensorRow] = {}
        self._volt_chips: Dict[str, VoltChip] = {}
        self._legend_btns: Dict[str, QPushButton] = {}
        self._profile_btns: Dict[str, QPushButton] = {}
        self._active_profile: str = self._read_current_profile()
        self._profile_proc: Optional[QProcess] = None
        self._pending_profile: Optional[str] = None

        self._build_ui()
        self.setStyleSheet(stylesheet)
        self._apply_language()

        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self.refresh)
        self._timer.start()

        self.refresh()

    def t(self, key: str) -> str:
        return STRINGS[self.lang].get(key, key)

    def _build_ui(self) -> None:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setCentralWidget(scroll)

        root_widget = QWidget()
        root_widget.setObjectName("RootScrollContent")
        scroll.setWidget(root_widget)

        root = QVBoxLayout(root_widget)
        root.setContentsMargins(16, 14, 16, 16)
        root.setSpacing(12)

        header = QHBoxLayout()
        header.setSpacing(10)

        self._status_dot = StatusDot()
        title_lbl = QLabel("THERM")
        title_lbl.setObjectName("AppTitle")

        self._hw_subtitle = QLabel(
            f"{self.monitor.cpu_name}  ·  {self.monitor.gpu_name}  ·  {self.monitor.board_name}"
        )
        self._hw_subtitle.setObjectName("HwSubtitle")

        header.addWidget(self._status_dot)
        header.addWidget(title_lbl)
        header.addSpacing(6)
        header.addWidget(self._hw_subtitle, 1)

        self._ram_badge = QLabel("")
        self._ram_badge.setObjectName("HeroBadge")
        header.addWidget(self._ram_badge)

        rate_group = QFrame()
        rate_group.setObjectName("RateGroup")
        rate_lay = QHBoxLayout(rate_group)
        rate_lay.setContentsMargins(3, 2, 3, 2)
        rate_lay.setSpacing(2)
        self._rate_buttons: List[Tuple[int, QPushButton]] = []
        for secs in (1, 2, 5):
            btn = QPushButton(f"{secs}s")
            btn.setObjectName("RateBtn")
            btn.setCheckable(True)
            btn.setChecked(secs == 1)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _checked, interval=secs * 1000, b=btn: self._set_interval(interval, b))
            rate_lay.addWidget(btn)
            self._rate_buttons.append((secs, btn))
        header.addWidget(rate_group)

        self._lang_btn = QPushButton("EN")
        self._lang_btn.setObjectName("PillBtn")
        self._lang_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._lang_btn.clicked.connect(self._toggle_language)
        header.addWidget(self._lang_btn)

        self._pin_btn = QPushButton("")
        self._pin_btn.setObjectName("PillBtn")
        self._pin_btn.setCheckable(True)
        self._pin_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._pin_btn.toggled.connect(self._toggle_on_top)
        header.addWidget(self._pin_btn)

        self._reset_btn = QPushButton("")
        self._reset_btn.setObjectName("PillBtn")
        self._reset_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._reset_btn.clicked.connect(self._reset_peaks)
        header.addWidget(self._reset_btn)

        root.addLayout(header)

        profile_bar = QFrame()
        profile_bar.setObjectName("ProfileBar")
        pbar_lay = QHBoxLayout(profile_bar)
        pbar_lay.setContentsMargins(14, 7, 14, 7)
        pbar_lay.setSpacing(12)

        self._pbar_title = QLabel("")
        self._pbar_title.setObjectName("SectionTitle")
        pbar_lay.addWidget(self._pbar_title)

        track = QFrame()
        track.setObjectName("ProfileTrack")
        track_lay = QHBoxLayout(track)
        track_lay.setContentsMargins(3, 3, 3, 3)
        track_lay.setSpacing(3)

        for key in ("silent", "balanced", "gaming"):
            btn = QPushButton("")
            btn.setObjectName("ProfileBtn")
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _checked, mode=key: self._request_profile_switch(mode))
            track_lay.addWidget(btn)
            self._profile_btns[key] = btn

        pbar_lay.addWidget(track)

        self._profile_summary = QLabel("")
        self._profile_summary.setObjectName("ProfileSummary")
        self._profile_summary.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        pbar_lay.addWidget(self._profile_summary, 1)

        root.addWidget(profile_bar)

        hero_row = QHBoxLayout()
        hero_row.setSpacing(14)

        cpu_card = _make_card()
        cpu_lay = QVBoxLayout(cpu_card)
        cpu_lay.setContentsMargins(16, 13, 16, 13)
        cpu_lay.setSpacing(10)

        cpu_head = QHBoxLayout()
        cpu_head.setAlignment(Qt.AlignmentFlag.AlignTop)
        cpu_title_box = QVBoxLayout()
        cpu_title_box.setSpacing(2)
        self._c_sec_lbl = QLabel("")
        self._c_sec_lbl.setObjectName("SectionTitle")
        self._cpu_model_lbl = QLabel(self.monitor.cpu_name)
        self._cpu_model_lbl.setObjectName("CardModel")
        cpu_title_box.addWidget(self._c_sec_lbl)
        cpu_title_box.addWidget(self._cpu_model_lbl)

        self._cpu_fan_badge = QLabel("")
        self._cpu_fan_badge.setObjectName("HeroBadge")
        self._cpu_badge = QLabel("")
        self._cpu_badge.setObjectName("HeroBadge")
        cpu_badges = QHBoxLayout()
        cpu_badges.setSpacing(6)
        cpu_badges.setAlignment(Qt.AlignmentFlag.AlignTop)
        cpu_badges.addWidget(self._cpu_fan_badge, 0, Qt.AlignmentFlag.AlignTop)
        cpu_badges.addWidget(self._cpu_badge, 0, Qt.AlignmentFlag.AlignTop)
        cpu_head.addLayout(cpu_title_box, 1)
        cpu_head.addLayout(cpu_badges)
        cpu_lay.addLayout(cpu_head)

        cpu_body = QHBoxLayout()
        cpu_body.setSpacing(14)
        self._cpu_gauge = RadialTempGauge(max_temp=100.0)
        cpu_body.addWidget(self._cpu_gauge, 0, Qt.AlignmentFlag.AlignVCenter)

        cpu_right = QVBoxLayout()
        cpu_right.setSpacing(8)
        self._cpu_spark = MiniSparkline()
        cpu_right.addWidget(self._cpu_spark)

        self._cores_grid = QGridLayout()
        self._cores_grid.setSpacing(6)
        cpu_right.addLayout(self._cores_grid)
        cpu_body.addLayout(cpu_right, 1)
        cpu_lay.addLayout(cpu_body, 1)

        gpu_card = _make_card()
        gpu_lay = QVBoxLayout(gpu_card)
        gpu_lay.setContentsMargins(16, 13, 16, 13)
        gpu_lay.setSpacing(10)

        gpu_head = QHBoxLayout()
        gpu_head.setAlignment(Qt.AlignmentFlag.AlignTop)
        gpu_title_box = QVBoxLayout()
        gpu_title_box.setSpacing(2)
        self._g_sec_lbl = QLabel("")
        self._g_sec_lbl.setObjectName("SectionTitle")
        self._gpu_model_lbl = QLabel(self.monitor.gpu_name)
        self._gpu_model_lbl.setObjectName("CardModel")
        gpu_title_box.addWidget(self._g_sec_lbl)
        gpu_title_box.addWidget(self._gpu_model_lbl)
        self._gpu_badge = QLabel("")
        self._gpu_badge.setObjectName("HeroBadge")
        gpu_head.addLayout(gpu_title_box, 1)
        gpu_head.addWidget(self._gpu_badge, 0, Qt.AlignmentFlag.AlignTop)
        gpu_lay.addLayout(gpu_head)

        gpu_body = QHBoxLayout()
        gpu_body.setSpacing(14)
        self._gpu_gauge = RadialTempGauge(max_temp=95.0)
        gpu_body.addWidget(self._gpu_gauge, 0, Qt.AlignmentFlag.AlignVCenter)

        gpu_right = QVBoxLayout()
        gpu_right.setSpacing(8)
        self._gpu_spark = MiniSparkline()
        gpu_right.addWidget(self._gpu_spark)

        gpu_stats = QGridLayout()
        gpu_stats.setSpacing(6)
        self._gpu_fan_tile = StatTile("")
        self._gpu_pwr_tile = StatTile("")
        self._gpu_clk_tile = StatTile("")
        self._gpu_volt_tile = StatTile("")
        gpu_stats.addWidget(self._gpu_fan_tile, 0, 0)
        gpu_stats.addWidget(self._gpu_pwr_tile, 0, 1)
        gpu_stats.addWidget(self._gpu_clk_tile, 1, 0)
        gpu_stats.addWidget(self._gpu_volt_tile, 1, 1)
        gpu_right.addLayout(gpu_stats)
        gpu_body.addLayout(gpu_right, 1)
        gpu_lay.addLayout(gpu_body, 1)

        hero_row.addWidget(cpu_card, 1)
        hero_row.addWidget(gpu_card, 1)
        root.addLayout(hero_row)

        chart_card = _make_card()
        chart_lay = QVBoxLayout(chart_card)
        chart_lay.setContentsMargins(16, 13, 16, 12)
        chart_lay.setSpacing(8)

        chart_head = QHBoxLayout()
        self._chart_title_lbl = QLabel("")
        self._chart_title_lbl.setObjectName("SectionTitle")
        self._chart_hint_lbl = QLabel("")
        self._chart_hint_lbl.setObjectName("MicroMuted")
        chart_head.addWidget(self._chart_title_lbl)
        chart_head.addSpacing(8)
        chart_head.addWidget(self._chart_hint_lbl)
        chart_head.addStretch(1)

        for key, hex_col in MultiSeriesChart.SERIES_COLORS:
            btn = QPushButton("")
            btn.setObjectName("LegendPill")
            btn.setCheckable(True)
            btn.setChecked(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setStyleSheet(
                f"QPushButton#LegendPill:checked {{ color: {hex_col}; border-color: #252B38; }}"
            )
            btn.toggled.connect(lambda checked, k=key: self._chart.set_series_visible(k, checked))
            chart_head.addWidget(btn)
            self._legend_btns[key] = btn

        chart_lay.addLayout(chart_head)
        self._chart = MultiSeriesChart()
        chart_lay.addWidget(self._chart)
        root.addWidget(chart_card, 1)

        bottom_row = QHBoxLayout()
        bottom_row.setSpacing(14)

        mobo_card = _make_card()
        mobo_lay = QVBoxLayout(mobo_card)
        mobo_lay.setContentsMargins(16, 14, 16, 14)
        mobo_lay.setSpacing(6)

        mobo_head = QHBoxLayout()
        self._m_title_lbl = QLabel("")
        self._m_title_lbl.setObjectName("SectionTitle")
        m_chip = QLabel(self.monitor.board_name)
        m_chip.setObjectName("MicroMuted")
        mobo_head.addWidget(self._m_title_lbl)
        mobo_head.addStretch(1)
        mobo_head.addWidget(m_chip)
        mobo_lay.addLayout(mobo_head)
        mobo_lay.addSpacing(2)

        self._mobo_empty_lbl = QLabel("")
        self._mobo_empty_lbl.setObjectName("MicroMuted")
        self._mobo_list_lay = QVBoxLayout()
        self._mobo_list_lay.setSpacing(4)
        mobo_lay.addLayout(self._mobo_list_lay)
        mobo_lay.addWidget(self._mobo_empty_lbl)
        mobo_lay.addStretch(1)

        storage_card = _make_card()
        storage_lay = QVBoxLayout(storage_card)
        storage_lay.setContentsMargins(16, 14, 16, 14)
        storage_lay.setSpacing(6)

        st_head = QHBoxLayout()
        self._st_title_lbl = QLabel("")
        self._st_title_lbl.setObjectName("SectionTitle")
        st_sub = QLabel("NVMe · SMART")
        st_sub.setObjectName("MicroMuted")
        st_head.addWidget(self._st_title_lbl)
        st_head.addStretch(1)
        st_head.addWidget(st_sub)
        storage_lay.addLayout(st_head)
        storage_lay.addSpacing(2)

        self._storage_empty_lbl = QLabel("")
        self._storage_empty_lbl.setObjectName("MicroMuted")
        self._storage_list_lay = QVBoxLayout()
        self._storage_list_lay.setSpacing(4)
        storage_lay.addLayout(self._storage_list_lay)
        storage_lay.addWidget(self._storage_empty_lbl)

        storage_lay.addSpacing(4)
        storage_lay.addWidget(_make_divider())
        storage_lay.addSpacing(4)

        self._acpi_title_lbl = QLabel("")
        self._acpi_title_lbl.setObjectName("SectionTitle")
        storage_lay.addWidget(self._acpi_title_lbl)

        self._acpi_list_lay = QVBoxLayout()
        self._acpi_list_lay.setSpacing(4)
        storage_lay.addLayout(self._acpi_list_lay)
        storage_lay.addStretch(1)

        power_card = _make_card()
        power_lay = QVBoxLayout(power_card)
        power_lay.setContentsMargins(16, 14, 16, 14)
        power_lay.setSpacing(6)

        fan_head = QHBoxLayout()
        self._fan_title_lbl = QLabel("")
        self._fan_title_lbl.setObjectName("SectionTitle")
        self._idle_fans_lbl = QLabel("")
        self._idle_fans_lbl.setObjectName("MicroMuted")
        fan_head.addWidget(self._fan_title_lbl)
        fan_head.addStretch(1)
        fan_head.addWidget(self._idle_fans_lbl)
        power_lay.addLayout(fan_head)
        power_lay.addSpacing(2)

        self._fans_empty_lbl = QLabel("")
        self._fans_empty_lbl.setObjectName("MicroMuted")
        self._fans_list_lay = QVBoxLayout()
        self._fans_list_lay.setSpacing(4)
        power_lay.addLayout(self._fans_list_lay)
        power_lay.addWidget(self._fans_empty_lbl)

        power_lay.addSpacing(4)
        power_lay.addWidget(_make_divider())
        power_lay.addSpacing(4)

        volt_head = QHBoxLayout()
        self._volt_title_lbl = QLabel("")
        self._volt_title_lbl.setObjectName("SectionTitle")
        volt_sub = QLabel("hwmon")
        volt_sub.setObjectName("MicroMuted")
        volt_head.addWidget(self._volt_title_lbl)
        volt_head.addStretch(1)
        volt_head.addWidget(volt_sub)
        power_lay.addLayout(volt_head)
        power_lay.addSpacing(2)

        self._volts_empty_lbl = QLabel("")
        self._volts_empty_lbl.setObjectName("MicroMuted")
        self._volts_grid = QGridLayout()
        self._volts_grid.setSpacing(6)
        power_lay.addLayout(self._volts_grid)
        power_lay.addWidget(self._volts_empty_lbl)
        power_lay.addStretch(1)

        bottom_row.addWidget(mobo_card, 11)
        bottom_row.addWidget(storage_card, 11)
        bottom_row.addWidget(power_card, 11)
        root.addLayout(bottom_row)

    def _toggle_language(self) -> None:
        self.lang = "en" if self.lang == "ru" else "ru"
        self.monitor.set_lang(self.lang)
        self._apply_language()
        self.refresh()

    def _apply_language(self) -> None:
        self.setWindowTitle(self.t("window_title"))
        self._lang_btn.setText("RU" if self.lang == "ru" else "EN")
        self._pin_btn.setText(self.t("on_top"))
        self._reset_btn.setText(self.t("reset_peaks"))
        for secs, btn in self._rate_buttons:
            btn.setText(f"{secs}{self.t('sec_short')}")

        self._pbar_title.setText(self.t("profile_label"))
        for key in ("silent", "balanced", "gaming"):
            self._profile_btns[key].setText(self.t(f"prof_{key}_btn"))
            self._profile_btns[key].setToolTip(self.t(f"prof_{key}_tip"))

        self._c_sec_lbl.setText(self.t("cpu_section"))
        self._g_sec_lbl.setText(self.t("gpu_section"))
        self._gpu_fan_tile.set_title(self.t("gpu_fan"))
        self._gpu_pwr_tile.set_title(self.t("gpu_power"))
        self._gpu_clk_tile.set_title(self.t("gpu_clock"))
        self._gpu_volt_tile.set_title(self.t("gpu_voltage"))

        self._chart_title_lbl.setText(self.t("chart_title"))
        self._chart_hint_lbl.setText(self.t("chart_hint"))
        self._chart.set_i18n(
            labels={
                "cpu": self.t("series_cpu"),
                "gpu": self.t("series_gpu"),
                "storage": self.t("series_storage"),
                "mobo": self.t("series_mobo"),
            },
            now_label=self.t("chart_now"),
            sec_suffix=self.t("sec_short"),
            collecting_label=self.t("chart_collecting"),
        )

        self._m_title_lbl.setText(self.t("mobo_section"))
        self._st_title_lbl.setText(self.t("storage_section"))
        self._acpi_title_lbl.setText(self.t("acpi_section"))
        self._fan_title_lbl.setText(self.t("fans_section"))
        self._volt_title_lbl.setText(self.t("volts_section"))
        self._mobo_empty_lbl.setText(self.t("no_sensors"))
        self._storage_empty_lbl.setText(self.t("no_drives"))
        self._fans_empty_lbl.setText(self.t("no_fans"))
        self._volts_empty_lbl.setText(self.t("no_volts"))

        self._apply_profile_ui_state(self._active_profile)

    def _set_interval(self, interval_ms: int, active_btn: QPushButton) -> None:
        self._timer.setInterval(interval_ms)
        for _secs, btn in self._rate_buttons:
            btn.setChecked(btn is active_btn)

    def _toggle_on_top(self, checked: bool) -> None:
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, checked)
        self.show()

    def _reset_peaks(self) -> None:
        self.monitor.reset_peaks()
        self.refresh()

    def _read_current_profile(self) -> str:
        try:
            val = PROFILE_STATE_FILE.read_text(encoding="utf-8").strip().lower()
            if val in PROFILE_COLORS:
                return val
        except OSError:
            pass
        if os.path.exists(PROFILE_CTL_PATH):
            try:
                out = subprocess.check_output(
                    [PROFILE_CTL_PATH, "get"], text=True, stderr=subprocess.DEVNULL, timeout=1.5
                ).strip().lower()
                if out in PROFILE_COLORS:
                    return out
            except Exception:
                pass
        if self.has_ppd:
            try:
                out = subprocess.check_output(
                    ["powerprofilesctl", "get"], text=True, stderr=subprocess.DEVNULL, timeout=1.5
                ).strip().lower()
                return {"power-saver": "silent", "balanced": "balanced", "performance": "gaming"}.get(out, "balanced")
            except Exception:
                pass
        return "balanced"

    def _apply_profile_ui_state(self, active_key: str, status_override: Optional[str] = None) -> None:
        self._active_profile = active_key
        for key, btn in self._profile_btns.items():
            is_active = key == active_key
            btn.blockSignals(True)
            btn.setChecked(is_active)
            btn.blockSignals(False)
            if is_active:
                accent, bg, border = PROFILE_COLORS[key]
                btn.setStyleSheet(
                    f"QPushButton#ProfileBtn {{ background-color: {bg}; color: {accent}; "
                    f"border: 1px solid {border}; border-radius: 7px; padding: 5px 14px; "
                    f"font-size: 11.5px; font-weight: 600; }}"
                )
            else:
                btn.setStyleSheet("")

        if status_override is not None:
            self._profile_summary.setText(status_override)
        elif not self.has_profile_ctl and not self.has_ppd:
            self._profile_summary.setText(self.t("prof_not_installed"))
        else:
            self._profile_summary.setText(self.t(f"prof_{active_key}_sum"))

    def _request_profile_switch(self, target_mode: str) -> None:
        if self._profile_proc is not None and self._profile_proc.state() != QProcess.ProcessState.NotRunning:
            self._apply_profile_ui_state(self._active_profile)
            return
        if target_mode == self._active_profile:
            self._apply_profile_ui_state(self._active_profile)
            return

        if not self.has_profile_ctl and not self.has_ppd:
            self._apply_profile_ui_state(self._active_profile, status_override=self.t("prof_not_installed"))
            return

        self._pending_profile = target_mode
        for btn in self._profile_btns.values():
            btn.setEnabled(False)
        self._apply_profile_ui_state(target_mode, status_override=self.t("prof_applying"))

        proc = QProcess(self)
        proc.finished.connect(self._on_profile_switch_finished)
        self._profile_proc = proc
        if self.has_profile_ctl:
            proc.start("pkexec", [PROFILE_CTL_PATH, "set", target_mode])
        else:
            ppd_map = {"silent": "power-saver", "balanced": "balanced", "gaming": "performance"}
            proc.start("powerprofilesctl", ["set", ppd_map[target_mode]])

    def _on_profile_switch_finished(self, exit_code: int, _exit_status) -> None:
        for btn in self._profile_btns.values():
            btn.setEnabled(True)
        real_profile = self._read_current_profile()
        if exit_code == 0 and real_profile in PROFILE_COLORS:
            self._apply_profile_ui_state(real_profile)
            self.refresh()
        else:
            self._apply_profile_ui_state(real_profile, status_override=self.t("prof_cancelled"))
            QTimer.singleShot(2500, lambda: self._apply_profile_ui_state(self._read_current_profile()))
        self._pending_profile = None
        self._profile_proc = None

    def _sync_sensor_rows(
        self,
        readings: List[SensorReading],
        registry: Dict[str, SensorRow],
        layout: QVBoxLayout,
        default_scale: float = 90.0,
    ) -> None:
        for r in readings:
            if r.key not in registry:
                row = SensorRow(r.label, r.sublabel, unit=r.unit)
                registry[r.key] = row
                layout.addWidget(row)
            else:
                registry[r.key].set_labels(r.label, r.sublabel)
            scale = r.crit if r.unit == "°C" else (100.0 if r.unit == "%" else max(r.high, 2500.0))
            registry[r.key].update_reading(r.value, r.max_val, bar_scale=scale or default_scale)

    def refresh(self) -> None:
        snap: SystemSnapshot = self.monitor.collect()

        if self._pending_profile is None:
            cur_p = self._read_current_profile()
            if cur_p != self._active_profile:
                self._apply_profile_ui_state(cur_p)

        self._status_dot.set_color(thermal_color(snap.hottest_temp))
        self._ram_badge.setText(
            f"{self.t('ram_prefix')} {snap.ram_used_gb:.1f} / {snap.ram_total_gb:.0f} {self.t('gb')}"
        )

        self._cpu_gauge.set_value(
            snap.cpu.package_temp,
            snap.cpu.package_min,
            snap.cpu.package_max,
            max_scale=snap.cpu.package_crit,
        )
        self._cpu_badge.setText(f"{snap.cpu.load_percent:.0f}%  ·  {snap.cpu.freq_ghz:.2f} {self.t('ghz')}")
        if snap.cpu.fan_rpm is not None:
            self._cpu_fan_badge.setVisible(True)
            self._cpu_fan_badge.setText(f"{self.t('fan_prefix')} {snap.cpu.fan_rpm} RPM")
        else:
            self._cpu_fan_badge.setVisible(False)
        self._cpu_spark.set_data(self.monitor.history["cpu"], thermal_color(snap.cpu.package_temp))

        visible_cores = snap.cpu.cores[:12]
        cols = 4 if len(visible_cores) > 8 else (3 if len(visible_cores) >= 6 else max(1, len(visible_cores)))
        for idx, core in enumerate(visible_cores):
            short_name = core.label.replace("Core ", f"{self.t('core_prefix')} ")
            if core.key not in self._core_pills:
                pill = CorePill(short_name)
                self._core_pills[core.key] = pill
                self._cores_grid.addWidget(pill, idx // cols, idx % cols)
            else:
                self._core_pills[core.key].set_title(short_name)
            self._core_pills[core.key].update_temp(core.value, core.crit)

        self._gpu_gauge.set_value(
            snap.gpu.temp,
            snap.gpu.temp_min,
            snap.gpu.temp_max,
            max_scale=snap.gpu.temp_crit,
        )
        busy_s = f"{snap.gpu.busy_percent}%" if snap.gpu.busy_percent is not None else "—"
        if snap.gpu.vram_used_mb is not None and snap.gpu.vram_total_mb is not None:
            vram_s = f"{snap.gpu.vram_used_mb / 1024:.1f}/{snap.gpu.vram_total_mb / 1024:.0f} {self.t('gb')}"
        else:
            vram_s = "—"
        self._gpu_badge.setText(f"{busy_s}  ·  VRAM {vram_s}")
        self._gpu_spark.set_data(self.monitor.history["gpu"], thermal_color(snap.gpu.temp))

        if snap.gpu.fan_stopped:
            self._gpu_fan_tile.set_value(self.t("fan_stopped"))
        elif snap.gpu.fan_rpm is not None:
            self._gpu_fan_tile.set_value(f"{snap.gpu.fan_rpm} RPM")
        elif snap.gpu.fan_percent is not None:
            self._gpu_fan_tile.set_value(f"{snap.gpu.fan_percent}%")
        else:
            self._gpu_fan_tile.set_value("—")

        if snap.gpu.power_w is not None:
            cap_s = f" / {snap.gpu.power_cap_w:.0f} {self.t('watt')}" if snap.gpu.power_cap_w else f" {self.t('watt')}"
            self._gpu_pwr_tile.set_value(f"{snap.gpu.power_w:.1f}{cap_s}")
        else:
            self._gpu_pwr_tile.set_value("—")
        self._gpu_clk_tile.set_value(
            f"{snap.gpu.sclk_mhz} {self.t('mhz')}" if snap.gpu.sclk_mhz is not None else "—"
        )
        self._gpu_volt_tile.set_value(
            f"{snap.gpu.voltage_v:.3f} {self.t('volt')}" if snap.gpu.voltage_v is not None else "—"
        )

        self._chart.set_data(self.monitor.timestamps, self.monitor.history)
        latest_vals = {
            "cpu": snap.cpu.package_temp,
            "gpu": snap.gpu.temp,
            "storage": max((r.value for r in snap.storage_temps), default=None),
            "mobo": max((r.value for r in snap.motherboard_temps), default=None),
        }
        for key, _hex_col in MultiSeriesChart.SERIES_COLORS:
            lbl = self.t(f"series_{key}")
            v = latest_vals.get(key)
            self._legend_btns[key].setText(f"● {lbl} {v:.0f}°" if v is not None else f"● {lbl}")

        self._sync_sensor_rows(snap.motherboard_temps[:8], self._mobo_rows, self._mobo_list_lay)
        self._mobo_empty_lbl.setVisible(len(snap.motherboard_temps) == 0)

        self._sync_sensor_rows(snap.storage_temps[:6], self._storage_rows, self._storage_list_lay)
        self._storage_empty_lbl.setVisible(len(snap.storage_temps) == 0)

        self._sync_sensor_rows(snap.acpi_temps[:5], self._acpi_rows, self._acpi_list_lay)

        active_fans = [f for f in snap.fans if f.value > 0 or f.max_val > 0 or f.key == "gpu:fan1"]
        idle_fans = [f for f in snap.fans if f not in active_fans]
        self._sync_sensor_rows(active_fans[:5], self._fan_rows, self._fans_list_lay, default_scale=3000.0)
        self._fans_empty_lbl.setVisible(len(active_fans) == 0)
        self._idle_fans_lbl.setText(self.t("idle_fans").format(n=len(idle_fans)) if idle_fans else "")

        ordered_volts = sorted(
            snap.voltages,
            key=lambda r: (
                0 if "vcore" in r.label.lower() else
                1 if "gpu" in r.label.lower() else
                2 if "3vsb" in r.key.lower() or "sb" in r.label.lower() else
                3 if "vbat" in r.key.lower() or "cmos" in r.label.lower() else
                4 if "dram" in r.label.lower() else
                5
            ),
        )[:8]
        self._volts_empty_lbl.setVisible(len(ordered_volts) == 0)
        for idx, vr in enumerate(ordered_volts):
            if vr.key not in self._volt_chips:
                chip = VoltChip(vr.label)
                self._volt_chips[vr.key] = chip
                self._volts_grid.addWidget(chip, idx // 2, idx % 2)
            self._volt_chips[vr.key].set_value(vr.value)

    def closeEvent(self, event) -> None:
        self._timer.stop()
        self.monitor.stop()
        super().closeEvent(event)


def _find_icon() -> Optional[str]:
    here = Path(__file__).resolve().parent
    for cand in (
        here.parent / "assets" / "icon.svg",
        here.parent / "icon.svg",
        Path("/usr/share/icons/hicolor/scalable/apps/therm.svg"),
    ):
        if cand.exists():
            return str(cand)
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description="THERM — Minimalist Linux Hardware Thermal Monitor")
    parser.add_argument("--lang", choices=("en", "ru"), default=None, help="UI language (en/ru)")
    parser.add_argument("--screenshot", type=str, default=None, help="Render live UI and save PNG screenshot")
    args = parser.parse_args()

    app = QApplication(sys.argv)
    app.setApplicationName("THERM")
    app.setDesktopFileName("thermal-monitor")

    font_ui, font_mono = init_fonts()
    stylesheet = build_stylesheet(font_ui, font_mono)

    lang = args.lang or detect_default_lang()
    icon_path = _find_icon()
    if icon_path:
        app.setWindowIcon(QIcon(icon_path))

    monitor = HardwareMonitor(history_size=120, lang=lang)

    if args.screenshot:
        time.sleep(0.9)
        for _ in range(18):
            monitor.collect()
            time.sleep(0.06)

    win = ThermWindow(monitor, lang=lang, stylesheet=stylesheet, icon_path=icon_path)
    win.show()

    if args.screenshot:
        def _capture() -> None:
            win.refresh()
            win.grab().save(args.screenshot)
            monitor.stop()
            app.quit()

        QTimer.singleShot(450, _capture)

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
