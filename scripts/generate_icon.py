"""Generate a crisp multi-resolution Windows .ico icon for ChemLab Studio.

Draws a modern dark-emerald rounded squircle badge featuring a 3D-styled MOF
octahedral crystal lattice with warm gold coordination nodes and a glowing
emerald-cyan isotherm/molecular accent.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

from PIL import Image
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QGuiApplication,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)


def render_icon_image(size: int = 512) -> Image.Image:
    _app = QGuiApplication.instance() or QGuiApplication(sys.argv)
    img = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)

    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    pad = size * 0.055
    rect = QRectF(pad, pad, size - 2 * pad, size - 2 * pad)
    radius = size * 0.225

    # 1. Rich emerald-slate squircle background
    bg_grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
    bg_grad.setColorAt(0.0, QColor("#1E3F33"))
    bg_grad.setColorAt(0.55, QColor("#295947"))
    bg_grad.setColorAt(1.0, QColor("#162B24"))

    bg_path = QPainterPath()
    bg_path.addRoundedRect(rect, radius, radius)
    p.fillPath(bg_path, bg_grad)

    # Subtle radial glow in center
    glow = QRadialGradient(QPointF(size * 0.48, size * 0.44), size * 0.42)
    glow.setColorAt(0.0, QColor(122, 214, 174, 58))
    glow.setColorAt(1.0, QColor(30, 63, 51, 0))
    p.fillPath(bg_path, glow)

    # Crisp subtle border rim
    rim_pen = QPen(QColor(186, 228, 205, 95), max(1.5, size * 0.016))
    p.setPen(rim_pen)
    p.drawPath(bg_path)

    # 2. Geometric MOF Octahedral / Hexagonal Cage Motif
    cx, cy = size * 0.50, size * 0.49
    r_outer = size * 0.305

    hex_pts: list[QPointF] = []
    for k in range(6):
        ang = math.radians(-90 + k * 60)
        hex_pts.append(QPointF(cx + r_outer * math.cos(ang), cy + r_outer * math.sin(ang)))

    # Translucent facets of the octahedron
    top_left_facet = QPainterPath()
    top_left_facet.moveTo(hex_pts[0])
    top_left_facet.lineTo(hex_pts[5])
    top_left_facet.lineTo(QPointF(cx, cy))
    top_left_facet.closeSubpath()
    p.fillPath(top_left_facet, QColor(152, 235, 198, 52))

    top_right_facet = QPainterPath()
    top_right_facet.moveTo(hex_pts[0])
    top_right_facet.lineTo(hex_pts[1])
    top_right_facet.lineTo(QPointF(cx, cy))
    top_right_facet.closeSubpath()
    p.fillPath(top_right_facet, QColor(110, 201, 162, 34))

    bottom_facet = QPainterPath()
    bottom_facet.moveTo(hex_pts[5])
    bottom_facet.lineTo(hex_pts[3])
    bottom_facet.lineTo(hex_pts[1])
    bottom_facet.lineTo(QPointF(cx, cy))
    bottom_facet.closeSubpath()
    p.fillPath(bottom_facet, QColor(18, 40, 33, 75))

    # Struts (organic linkers)
    strut_pen = QPen(QColor("#DCEFE5"), max(2.0, size * 0.028))
    strut_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    strut_pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(strut_pen)

    for k in range(6):
        p.drawLine(hex_pts[k], hex_pts[(k + 1) % 6])

    inner_pen = QPen(QColor(220, 239, 229, 185), max(1.6, size * 0.021))
    p.setPen(inner_pen)
    for idx in (0, 1, 3, 5):
        p.drawLine(QPointF(cx, cy), hex_pts[idx])
    p.drawLine(hex_pts[5], hex_pts[1])

    # 3. Smooth rising Type-I adsorption curve accent across lower half
    curve = QPainterPath()
    curve.moveTo(QPointF(size * 0.23, size * 0.72))
    curve.cubicTo(
        QPointF(size * 0.28, size * 0.50),
        QPointF(size * 0.44, size * 0.52),
        QPointF(size * 0.77, size * 0.46),
    )
    curve_pen = QPen(QColor("#F4B860"), max(2.2, size * 0.032))
    curve_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.setPen(curve_pen)
    p.drawPath(curve)

    # 4. Metal cluster nodes (warm gold + ivory highlights)
    node_r = size * 0.036
    p.setPen(QPen(QColor("#1A352B"), max(1.0, size * 0.010)))
    for k, pt in enumerate(hex_pts):
        color = QColor("#F4B860") if k in (0, 2, 4) else QColor("#EFF7F2")
        p.setBrush(color)
        p.drawEllipse(pt, node_r, node_r)

    # Central SBU core sphere
    center_r = size * 0.055
    core_grad = QRadialGradient(QPointF(cx - center_r * 0.3, cy - center_r * 0.3), center_r * 1.4)
    core_grad.setColorAt(0.0, QColor("#FFE3A8"))
    core_grad.setColorAt(0.65, QColor("#E59A3C"))
    core_grad.setColorAt(1.0, QColor("#A9651B"))
    p.setBrush(core_grad)
    p.drawEllipse(QPointF(cx, cy), center_r, center_r)

    p.end()

    # Convert QImage -> PIL Image and export multi-size .ico
    ptr = img.bits()
    pil_img = Image.frombytes("RGBA", (size, size), bytes(ptr), "raw", "BGRA")
    return pil_img


def main() -> None:
    out_dir = Path(__file__).resolve().parent.parent / "assets"
    out_dir.mkdir(parents=True, exist_ok=True)
    ico_path = out_dir / "app_icon.ico"
    png_path = out_dir / "app_icon.png"

    master = render_icon_image(512)
    master.save(png_path, format="PNG")
    master.save(
        ico_path,
        format="ICO",
        sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)],
    )
    print(f"Generated icon: {ico_path} ({ico_path.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
