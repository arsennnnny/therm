"""Custom minimalist dark-mode PyQt6 visualization widgets."""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Sequence, Tuple

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer
from PyQt6.QtGui import (
    QColor,
    QFont,
    QFontDatabase,
    QLinearGradient,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
)
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)


# Palette constants (Obsidian Minimalist)
BG_WINDOW = "#0B0C0F"
BG_CARD = "#13151A"
BG_CARD_ALT = "#171A21"
BG_WELL = "#0E1014"
BORDER_SUBTLE = "#1E222B"
BORDER_HOVER = "#2A303D"
TEXT_PRIMARY = "#ECEFF4"
TEXT_SECONDARY = "#8B93A7"
TEXT_MUTED = "#555D70"


def pick_font(candidates: Sequence[str], fallback: str) -> str:
    try:
        available = set(QFontDatabase.families())
        for name in candidates:
            if name in available:
                return name
    except Exception:
        pass
    return fallback


FONT_UI = "Inter"
FONT_MONO = "Noto Sans Mono"


def init_fonts() -> Tuple[str, str]:
    global FONT_UI, FONT_MONO
    FONT_UI = pick_font(
        ("Inter", "Cantarell", "Noto Sans", "Ubuntu", "Roboto", "DejaVu Sans"),
        "Sans Serif",
    )
    FONT_MONO = pick_font(
        ("JetBrains Mono", "Noto Sans Mono", "Hack", "Fira Code", "Adwaita Mono", "DejaVu Sans Mono", "Liberation Mono"),
        "Monospace",
    )
    return FONT_UI, FONT_MONO


def _lerp_color(c1: Tuple[int, int, int], c2: Tuple[int, int, int], t: float) -> QColor:
    t = max(0.0, min(1.0, t))
    return QColor(
        int(c1[0] + (c2[0] - c1[0]) * t),
        int(c1[1] + (c2[1] - c1[1]) * t),
        int(c1[2] + (c2[2] - c1[2]) * t),
    )


def thermal_color(temp_c: Optional[float]) -> QColor:
    """Returns a refined, eye-friendly dark-theme color smoothly mapped to temperature."""
    if temp_c is None:
        return QColor(TEXT_MUTED)
    stops = [
        (30.0, (96, 165, 250)),   # Cool sky blue
        (46.0, (74, 222, 128)),   # Calm emerald
        (60.0, (251, 191, 36)),   # Warm amber
        (74.0, (251, 146, 60)),   # Coral orange
        (86.0, (248, 113, 113)),  # Soft alert red
    ]
    if temp_c <= stops[0][0]:
        return QColor(*stops[0][1])
    if temp_c >= stops[-1][0]:
        return QColor(*stops[-1][1])
    for i in range(len(stops) - 1):
        t0, c0 = stops[i]
        t1, c1 = stops[i + 1]
        if t0 <= temp_c <= t1:
            return _lerp_color(c0, c1, (temp_c - t0) / (t1 - t0))
    return QColor(*stops[-1][1])


class StatusDot(QWidget):
    """Minimal 8px live status indicator dot."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedSize(12, 12)
        self._color = QColor("#4ADE80")

    def set_color(self, color: QColor) -> None:
        if color != self._color:
            self._color = color
            self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        cx, cy = self.width() / 2.0, self.height() / 2.0
        halo = QColor(self._color)
        halo.setAlpha(48)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(halo)
        p.drawEllipse(QPointF(cx, cy), 5.5, 5.5)
        p.setBrush(self._color)
        p.drawEllipse(QPointF(cx, cy), 3.0, 3.0)


class RadialTempGauge(QWidget):
    """Minimalist 240-degree vector arc gauge with smooth animation."""

    def __init__(self, max_temp: float = 100.0, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedSize(134, 124)
        self._max_temp = max_temp
        self._target: Optional[float] = None
        self._display: float = 0.0
        self._min_val: Optional[float] = None
        self._max_val: Optional[float] = None

        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(16)
        self._anim_timer.timeout.connect(self._step_anim)

    def set_value(
        self,
        temp: Optional[float],
        min_val: Optional[float] = None,
        max_val: Optional[float] = None,
        max_scale: float = 100.0,
    ) -> None:
        self._max_temp = max_scale
        self._min_val = min_val
        self._max_val = max_val
        if temp is None:
            self._target = None
            self.update()
            return
        if self._target is None:
            self._display = temp
        self._target = temp
        if not self._anim_timer.isActive():
            self._anim_timer.start()
        self.update()

    def _step_anim(self) -> None:
        if self._target is None:
            self._anim_timer.stop()
            return
        diff = self._target - self._display
        if abs(diff) < 0.08:
            self._display = self._target
            self._anim_timer.stop()
        else:
            self._display += diff * 0.22
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        w, h = self.width(), self.height()
        size = min(w, h) - 16
        rect = QRectF((w - size) / 2.0, 10.0, size, size)

        start_deg = 210.0
        span_deg = -240.0

        track_pen = QPen(QColor("#1E222B"), 5.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        p.setPen(track_pen)
        p.drawArc(rect, int(start_deg * 16), int(span_deg * 16))

        color = thermal_color(self._target)
        if self._target is not None:
            frac = max(0.02, min(1.0, self._display / max(1.0, self._max_temp)))
            active_span = span_deg * frac

            glow = QColor(color)
            glow.setAlpha(38)
            glow_pen = QPen(glow, 11.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            p.setPen(glow_pen)
            p.drawArc(rect, int(start_deg * 16), int(active_span * 16))

            arc_pen = QPen(color, 5.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            p.setPen(arc_pen)
            p.drawArc(rect, int(start_deg * 16), int(active_span * 16))

        val_font = QFont(FONT_MONO, 24, QFont.Weight.DemiBold)
        p.setFont(val_font)
        p.setPen(QColor(TEXT_PRIMARY))
        temp_str = f"{self._display:.0f}°" if self._target is not None else "—"
        p.drawText(QRectF(0, rect.top() + 26, w, 40), Qt.AlignmentFlag.AlignCenter, temp_str)

        sub_font = QFont(FONT_MONO, 8)
        p.setFont(sub_font)
        p.setPen(QColor(TEXT_MUTED))
        if self._min_val is not None and self._max_val is not None:
            mm_str = f"↓{self._min_val:.0f}°  ↑{self._max_val:.0f}°"
        else:
            mm_str = "°C"
        p.drawText(QRectF(0, rect.bottom() - 22, w, 18), Qt.AlignmentFlag.AlignCenter, mm_str)


class MiniSparkline(QWidget):
    """Smooth minimalist gradient-filled rolling temperature sparkline."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(46)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._values: List[float] = []
        self._color = QColor("#60A5FA")

    def set_data(self, values: Sequence[Optional[float]], color: QColor) -> None:
        self._values = [v for v in values if v is not None]
        self._color = color
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        w, h = self.width(), self.height()
        pad_x, pad_top, pad_bot = 4.0, 6.0, 5.0
        plot_w = max(1.0, w - pad_x * 2)
        plot_h = max(1.0, h - pad_top - pad_bot)

        p.setPen(QPen(QColor("#1B1F28"), 1.0))
        p.drawLine(QPointF(pad_x, h - pad_bot), QPointF(w - pad_x, h - pad_bot))

        if len(self._values) < 2:
            return

        vals = self._values[-60:]
        vmin, vmax = min(vals), max(vals)
        span = max(8.0, vmax - vmin)
        lo, hi = vmin - span * 0.18, vmax + span * 0.18

        pts: List[QPointF] = []
        n = len(vals)
        for i, v in enumerate(vals):
            x = pad_x + (i / max(1, n - 1)) * plot_w
            y = pad_top + (1.0 - (v - lo) / (hi - lo)) * plot_h
            pts.append(QPointF(x, y))

        line_path = QPainterPath()
        line_path.moveTo(pts[0])
        for i in range(1, len(pts)):
            prev, curr = pts[i - 1], pts[i]
            mid_x = (prev.x() + curr.x()) / 2.0
            line_path.cubicTo(QPointF(mid_x, prev.y()), QPointF(mid_x, curr.y()), curr)

        fill_path = QPainterPath(line_path)
        fill_path.lineTo(QPointF(pts[-1].x(), h - pad_bot))
        fill_path.lineTo(QPointF(pts[0].x(), h - pad_bot))
        fill_path.closeSubpath()

        grad = QLinearGradient(0, pad_top, 0, h - pad_bot)
        c_top = QColor(self._color)
        c_top.setAlpha(44)
        c_bot = QColor(self._color)
        c_bot.setAlpha(0)
        grad.setColorAt(0.0, c_top)
        grad.setColorAt(1.0, c_bot)
        p.fillPath(fill_path, grad)

        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(self._color, 1.7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawPath(line_path)

        last = pts[-1]
        halo = QColor(self._color)
        halo.setAlpha(65)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(halo)
        p.drawEllipse(last, 4.5, 4.5)
        p.setBrush(self._color)
        p.drawEllipse(last, 2.3, 2.3)


class ThermalBar(QWidget):
    """Slim 4px horizontal thermal progress bar with smooth color."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(6)
        self.setMinimumWidth(44)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._ratio = 0.0
        self._color = QColor("#60A5FA")

    def set_progress(self, ratio: float, color: QColor) -> None:
        self._ratio = max(0.0, min(1.0, ratio))
        self._color = color
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        h = 4.0
        y = (self.height() - h) / 2.0
        w = float(self.width())
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#1D212B"))
        p.drawRoundedRect(QRectF(0, y, w, h), 2.0, 2.0)

        fill_w = max(4.0, w * self._ratio) if self._ratio > 0 else 0.0
        if fill_w > 0:
            p.setBrush(self._color)
            p.drawRoundedRect(QRectF(0, y, fill_w, h), 2.0, 2.0)


class CorePill(QFrame):
    """Compact per-core thermal tile inside the CPU hero card."""

    def __init__(self, title: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("CorePill")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(9, 7, 9, 7)
        layout.setSpacing(5)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(2)

        self._name = QLabel(title)
        self._name.setObjectName("MicroMuted")
        self._temp = QLabel("—")
        self._temp.setObjectName("CoreTemp")
        self._temp.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        top.addWidget(self._name)
        top.addWidget(self._temp)

        self._bar = ThermalBar()
        layout.addLayout(top)
        layout.addWidget(self._bar)

    def set_title(self, title: str) -> None:
        self._name.setText(title)

    def update_temp(self, temp: float, max_temp: float = 100.0) -> None:
        col = thermal_color(temp)
        self._temp.setText(f"{temp:.0f}°")
        self._temp.setStyleSheet(f"color: {col.name()}; font-family: '{FONT_MONO}'; font-size: 11px; font-weight: 600;")
        self._bar.set_progress(temp / max(1.0, max_temp), col)


class SensorRow(QWidget):
    """Clean horizontal telemetry row with label, channel tag, slim bar, value, and peak."""

    def __init__(
        self,
        label: str,
        sublabel: str,
        unit: str = "°C",
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._unit = unit
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 2, 0, 2)
        layout.setSpacing(8)

        left = QVBoxLayout()
        left.setContentsMargins(0, 0, 0, 0)
        left.setSpacing(0)
        self._lbl = QLabel(label)
        self._lbl.setObjectName("RowLabel")
        self._sub = QLabel(sublabel)
        self._sub.setObjectName("RowSub")
        left.addWidget(self._lbl)
        left.addWidget(self._sub)

        left_wrap = QWidget()
        left_wrap.setLayout(left)
        left_wrap.setMinimumWidth(116)
        left_wrap.setMaximumWidth(164)
        layout.addWidget(left_wrap)

        self._bar = ThermalBar()
        layout.addWidget(self._bar, 1)

        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(0)
        self._val = QLabel("—")
        self._val.setObjectName("RowValue")
        self._val.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self._peak = QLabel("")
        self._peak.setObjectName("RowPeak")
        self._peak.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        right.addWidget(self._val)
        right.addWidget(self._peak)

        right_wrap = QWidget()
        right_wrap.setLayout(right)
        right_wrap.setFixedWidth(68)
        layout.addWidget(right_wrap)

    def set_labels(self, label: str, sublabel: str) -> None:
        self._lbl.setText(label)
        self._sub.setText(sublabel)

    def update_reading(
        self,
        value: float,
        max_val: float,
        bar_scale: float = 95.0,
        color_override: Optional[QColor] = None,
    ) -> None:
        if self._unit == "°C":
            col = color_override or thermal_color(value)
            self._val.setText(f"{value:.1f}°")
            self._peak.setText(f"↑{max_val:.0f}°")
            self._bar.set_progress(value / max(1.0, bar_scale), col)
        elif self._unit == "RPM":
            col = color_override or QColor("#60A5FA" if value > 0 else TEXT_MUTED)
            self._val.setText(f"{int(round(value))} RPM")
            self._peak.setText(f"↑{int(round(max_val))}")
            self._bar.set_progress(value / max(1.0, bar_scale), col)
        elif self._unit == "%":
            col = color_override or QColor("#60A5FA" if value > 0 else TEXT_MUTED)
            self._val.setText(f"{int(round(value))}%")
            self._peak.setText(f"↑{int(round(max_val))}%")
            self._bar.set_progress(value / 100.0, col)
        else:
            col = color_override or QColor("#94A3B8")
            self._val.setText(f"{value:.2f} {self._unit}")
            self._peak.setText(f"↑{max_val:.2f}")
            self._bar.set_progress(value / max(1.0, bar_scale), col)

        self._val.setStyleSheet(
            f"color: {col.name() if self._unit == '°C' else TEXT_PRIMARY}; "
            f"font-family: '{FONT_MONO}'; font-size: 12px; font-weight: 600;"
        )


class MultiSeriesChart(QWidget):
    """Interactive minimalist multi-series live temperature line chart with hover crosshair."""

    SERIES_COLORS: List[Tuple[str, str]] = [
        ("cpu", "#60A5FA"),
        ("gpu", "#F59E0B"),
        ("storage", "#34D399"),
        ("mobo", "#A78BFA"),
    ]

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(134)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMouseTracking(True)

        self._timestamps: List[float] = []
        self._series: Dict[str, List[Optional[float]]] = {k: [] for k, _ in self.SERIES_COLORS}
        self._visible: Dict[str, bool] = {k: True for k, _ in self.SERIES_COLORS}
        self._labels: Dict[str, str] = {"cpu": "CPU", "gpu": "GPU", "storage": "Disk", "mobo": "Board"}
        self._now_label = "now"
        self._sec_suffix = "s"
        self._collecting_label = "Collecting telemetry…"
        self._hover_idx: Optional[int] = None

    def set_i18n(self, labels: Dict[str, str], now_label: str, sec_suffix: str, collecting_label: str) -> None:
        self._labels = dict(labels)
        self._now_label = now_label
        self._sec_suffix = sec_suffix
        self._collecting_label = collecting_label
        self.update()

    def set_series_visible(self, key: str, visible: bool) -> None:
        self._visible[key] = visible
        self.update()

    def set_data(
        self,
        timestamps: Sequence[float],
        series: Dict[str, Sequence[Optional[float]]],
    ) -> None:
        self._timestamps = list(timestamps)
        self._series = {k: list(series.get(k, [])) for k, _ in self.SERIES_COLORS}
        self.update()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        pos = event.position()
        n = len(self._timestamps)
        if n >= 2:
            left, right = 42.0, self.width() - 14.0
            if left <= pos.x() <= right:
                ratio = (pos.x() - left) / max(1.0, right - left)
                self._hover_idx = max(0, min(n - 1, int(round(ratio * (n - 1)))))
            else:
                self._hover_idx = None
        else:
            self._hover_idx = None
        self.update()

    def leaveEvent(self, event) -> None:
        self._hover_idx = None
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        w, h = float(self.width()), float(self.height())
        left, right, top, bottom = 40.0, w - 14.0, 12.0, h - 22.0
        plot_w = max(10.0, right - left)
        plot_h = max(10.0, bottom - top)

        all_vals: List[float] = []
        for key, _ in self.SERIES_COLORS:
            if self._visible.get(key, True):
                all_vals.extend(v for v in self._series.get(key, []) if v is not None)

        if all_vals:
            raw_min = min(all_vals)
            raw_max = max(all_vals)
            y_min = max(10.0, math.floor((raw_min - 6.0) / 10.0) * 10.0)
            needed_span = max(30.0, (raw_max + 8.0) - y_min)
            step = 10.0 if needed_span <= 40.0 else (15.0 if needed_span <= 60.0 else 20.0)
            y_max = y_min + step * 4.0
        else:
            y_min, y_max = 20.0, 80.0

        grid_font = QFont(FONT_MONO, 8)
        p.setFont(grid_font)
        steps = 4
        for i in range(steps + 1):
            frac = i / steps
            y = bottom - frac * plot_h
            val = y_min + frac * (y_max - y_min)
            pen = QPen(QColor("#1A1E27"), 1.0, Qt.PenStyle.DashLine if i > 0 else Qt.PenStyle.SolidLine)
            p.setPen(pen)
            p.drawLine(QPointF(left, y), QPointF(right, y))

            p.setPen(QColor(TEXT_MUTED))
            p.drawText(QRectF(0, y - 8, left - 7, 16), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, f"{val:.0f}°")

        n = len(self._timestamps)
        if n >= 2:
            span_sec = max(1.0, self._timestamps[-1] - self._timestamps[0])
            p.setPen(QColor(TEXT_MUTED))
            p.drawText(QRectF(left, bottom + 4, 70, 16), Qt.AlignmentFlag.AlignLeft, f"-{int(round(span_sec))}{self._sec_suffix}")
            p.drawText(QRectF(left + plot_w / 2 - 35, bottom + 4, 70, 16), Qt.AlignmentFlag.AlignCenter, f"-{int(round(span_sec / 2))}{self._sec_suffix}")
            p.drawText(QRectF(right - 64, bottom + 4, 64, 16), Qt.AlignmentFlag.AlignRight, self._now_label)

            for key, hex_col in self.SERIES_COLORS:
                if not self._visible.get(key, True):
                    continue
                vals = self._series.get(key, [])
                if len(vals) != n:
                    continue
                pts: List[Optional[QPointF]] = []
                for i, v in enumerate(vals):
                    if v is None:
                        pts.append(None)
                    else:
                        x = left + (i / (n - 1)) * plot_w
                        y = bottom - ((v - y_min) / max(1.0, y_max - y_min)) * plot_h
                        y = max(top, min(bottom, y))
                        pts.append(QPointF(x, y))

                color = QColor(hex_col)
                path = QPainterPath()
                started = False
                prev_pt: Optional[QPointF] = None
                for pt in pts:
                    if pt is None:
                        started = False
                        prev_pt = None
                        continue
                    if not started:
                        path.moveTo(pt)
                        started = True
                    else:
                        assert prev_pt is not None
                        mx = (prev_pt.x() + pt.x()) / 2.0
                        path.cubicTo(QPointF(mx, prev_pt.y()), QPointF(mx, pt.y()), pt)
                    prev_pt = pt

                valid_pts = [pt for pt in pts if pt is not None]
                if len(valid_pts) >= 2:
                    fill = QPainterPath(path)
                    fill.lineTo(QPointF(valid_pts[-1].x(), bottom))
                    fill.lineTo(QPointF(valid_pts[0].x(), bottom))
                    fill.closeSubpath()
                    grad = QLinearGradient(0, top, 0, bottom)
                    c_top = QColor(color)
                    c_top.setAlpha(20)
                    c_bot = QColor(color)
                    c_bot.setAlpha(0)
                    grad.setColorAt(0.0, c_top)
                    grad.setColorAt(1.0, c_bot)
                    p.fillPath(fill, grad)

                    p.setBrush(Qt.BrushStyle.NoBrush)
                    p.setPen(QPen(color, 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
                    p.drawPath(path)

                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(color)
                    p.drawEllipse(valid_pts[-1], 2.5, 2.5)

            if self._hover_idx is not None and 0 <= self._hover_idx < n:
                idx = self._hover_idx
                hx = left + (idx / (n - 1)) * plot_w
                p.setPen(QPen(QColor("#2E3545"), 1.0, Qt.PenStyle.DashLine))
                p.drawLine(QPointF(hx, top), QPointF(hx, bottom))

                lines: List[Tuple[str, str, QColor]] = []
                for key, hex_col in self.SERIES_COLORS:
                    if not self._visible.get(key, True):
                        continue
                    vals = self._series.get(key, [])
                    if idx < len(vals) and vals[idx] is not None:
                        v = vals[idx]
                        assert v is not None
                        hy = bottom - ((v - y_min) / max(1.0, y_max - y_min)) * plot_h
                        hy = max(top, min(bottom, hy))
                        col = QColor(hex_col)
                        p.setPen(QPen(QColor(BG_CARD), 1.5))
                        p.setBrush(col)
                        p.drawEllipse(QPointF(hx, hy), 4.0, 4.0)
                        lines.append((self._labels.get(key, key), f"{v:.1f}°", col))

                if lines:
                    age_s = max(0, int(round(self._timestamps[-1] - self._timestamps[idx])))
                    header_txt = self._now_label if age_s == 0 else f"-{age_s}{self._sec_suffix}"
                    box_w = 118.0
                    box_h = 22.0 + len(lines) * 16.0
                    bx = hx + 12.0 if hx + 12.0 + box_w < right else hx - 12.0 - box_w
                    by = top + 4.0

                    p.setPen(QPen(QColor("#2A303E"), 1.0))
                    p.setBrush(QColor(15, 17, 22, 235))
                    p.drawRoundedRect(QRectF(bx, by, box_w, box_h), 7.0, 7.0)

                    p.setFont(QFont(FONT_MONO, 8))
                    p.setPen(QColor(TEXT_MUTED))
                    p.drawText(QRectF(bx + 9, by + 4, box_w - 18, 14), Qt.AlignmentFlag.AlignLeft, header_txt)

                    for row_i, (title, val_s, col) in enumerate(lines):
                        ry = by + 20.0 + row_i * 16.0
                        p.setPen(Qt.PenStyle.NoPen)
                        p.setBrush(col)
                        p.drawEllipse(QPointF(bx + 12, ry + 7), 2.8, 2.8)
                        p.setPen(QColor(TEXT_SECONDARY))
                        p.drawText(QRectF(bx + 20, ry, 48, 15), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, title)
                        p.setPen(QColor(TEXT_PRIMARY))
                        p.drawText(QRectF(bx + 64, ry, box_w - 73, 15), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, val_s)
        else:
            p.setFont(QFont(FONT_UI, 9))
            p.setPen(QColor(TEXT_MUTED))
            p.drawText(QRectF(left, top, plot_w, plot_h), Qt.AlignmentFlag.AlignCenter, self._collecting_label)
