"""內建常用器官繪圖範本（向量繪製，無需外部圖檔）。
醫院若有自己的範本圖，可放 PNG/JPG 到 data/organ_templates/，會自動加入清單。"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPainterPath, QPen

W, H = 1600, 1200


def _canvas(title):
    img = QImage(W, H, QImage.Format_RGB888)
    img.fill(Qt.white)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    f = QFont("Arial", 1)
    f.setPixelSize(42)
    f.setBold(True)
    p.setFont(f)
    p.setPen(QColor("#555"))
    p.drawText(QRectF(0, 20, W, 60), Qt.AlignCenter, title)
    p.setPen(QPen(QColor("#333"), 5))
    f.setPixelSize(30)
    f.setBold(False)
    p.setFont(f)
    return img, p


def _label(p, x, y, t):
    p.save()
    p.setPen(QColor("#888"))
    p.drawText(QPointF(x, y), t)
    p.restore()


def breast():
    img, p = _canvas("Breast")
    for cx, side in ((450, "Right"), (1150, "Left")):
        p.drawEllipse(QPointF(cx, 620), 320, 320)
        p.drawEllipse(QPointF(cx, 620), 40, 40)
        p.save(); p.setPen(QPen(QColor("#aaa"), 3, Qt.DashLine))
        p.drawLine(cx - 320, 620, cx + 320, 620); p.drawLine(cx, 300, cx, 940)
        p.restore()
        _label(p, cx - 50, 1010, side)
        for dx, dy, q in ((-1, -1, "UO" if side == "Right" else "UI"), (1, -1, "UI" if side == "Right" else "UO"),
                          (-1, 1, "LO" if side == "Right" else "LI"), (1, 1, "LI" if side == "Right" else "LO")):
            _label(p, cx + dx * 170 - 25, 620 + dy * 170 + 10, q)
    p.end()
    return img


def lung():
    img, p = _canvas("Lung")
    for s in (1, -1):
        cx = 800 + s * 330
        path = QPainterPath(QPointF(cx - s * 120, 230))
        path.cubicTo(cx + s * 260, 240, cx + s * 300, 900, cx + s * 260, 1050)
        path.cubicTo(cx + s * 50, 1100, cx - s * 150, 1080, cx - s * 170, 1000)
        path.cubicTo(cx - s * 120, 800, cx - s * 220, 450, cx - s * 120, 230)
        p.drawPath(path)
        p.save(); p.setPen(QPen(QColor("#999"), 3, Qt.DashLine))
        p.drawLine(QPointF(cx - s * 160, 560), QPointF(cx + s * 280, 760))
        if s == 1:
            p.drawLine(QPointF(cx + 30, 650), QPointF(cx + 270, 560))
        p.restore()
    p.drawLine(800, 150, 800, 450); p.drawLine(800, 450, 640, 560); p.drawLine(800, 450, 960, 560)
    _label(p, 1250, 1130, "Left"); _label(p, 270, 1130, "Right")
    p.end()
    return img


def stomach():
    img, p = _canvas("Stomach")
    path = QPainterPath(QPointF(560, 250))
    path.cubicTo(520, 450, 560, 750, 760, 880)
    path.cubicTo(950, 1000, 1200, 940, 1320, 780)
    path.lineTo(1400, 720)
    path.moveTo(1450, 820)
    path.lineTo(1360, 880)
    path.cubicTo(1200, 1100, 800, 1150, 600, 950)
    path.cubicTo(330, 700, 330, 380, 470, 230)
    p.drawPath(path)
    p.drawLine(470, 230, 560, 250); p.drawLine(1400, 720, 1450, 820)
    _label(p, 820, 820, "Lesser curvature"); _label(p, 640, 1120, "Greater curvature")
    _label(p, 440, 200, "Cardia"); _label(p, 1420, 700, "Pylorus")
    p.end()
    return img


def colon():
    img, p = _canvas("Colon segment")
    p.drawRoundedRect(QRectF(150, 450, 1300, 300), 60, 60)
    p.save(); p.setPen(QPen(QColor("#aaa"), 3, Qt.DashLine))
    for x in range(300, 1400, 150):
        p.drawLine(x, 455, x, 745)
    p.restore()
    _label(p, 120, 820, "Proximal margin"); _label(p, 1250, 820, "Distal margin")
    _label(p, 650, 420, "Mesentery side")
    p.end()
    return img


def uterus():
    img, p = _canvas("Uterus & Adnexa")
    path = QPainterPath(QPointF(560, 350))
    path.cubicTo(700, 300, 900, 300, 1040, 350)
    path.cubicTo(1020, 650, 900, 800, 860, 980)
    path.lineTo(740, 980)
    path.cubicTo(700, 800, 580, 650, 560, 350)
    p.drawPath(path)
    p.drawLine(560, 380, 250, 420); p.drawLine(1040, 380, 1350, 420)
    p.drawEllipse(QPointF(280, 520), 90, 60); p.drawEllipse(QPointF(1320, 520), 90, 60)
    p.drawRect(QRectF(720, 980, 160, 120))
    _label(p, 740, 1150, "Cervix"); _label(p, 760, 280, "Fundus")
    p.end()
    return img


def kidney():
    img, p = _canvas("Kidney")
    path = QPainterPath(QPointF(800, 220))
    path.cubicTo(1250, 200, 1250, 1000, 800, 980)
    path.cubicTo(600, 970, 620, 760, 720, 680)
    path.cubicTo(760, 640, 760, 560, 720, 520)
    path.cubicTo(620, 440, 600, 230, 800, 220)
    p.drawPath(path)
    p.drawLine(730, 600, 450, 640)
    _label(p, 380, 700, "Hilum / ureter")
    p.end()
    return img


def thyroid():
    img, p = _canvas("Thyroid")
    p.drawEllipse(QRectF(380, 300, 330, 650)); p.drawEllipse(QRectF(890, 300, 330, 650))
    p.drawRect(QRectF(700, 700, 200, 150))
    _label(p, 470, 1010, "Right lobe"); _label(p, 980, 1010, "Left lobe"); _label(p, 730, 900, "Isthmus")
    p.end()
    return img


BUILTIN = {"Breast": breast, "Lung": lung, "Stomach": stomach, "Colon": colon,
           "Uterus": uterus, "Kidney": kidney, "Thyroid": thyroid}


def list_templates(custom_dir: Path) -> list[str]:
    names = list(BUILTIN)
    if custom_dir.exists():
        names += [f.name for f in sorted(custom_dir.iterdir()) if f.suffix.lower() in (".png", ".jpg", ".jpeg")]
    return names


def load_template(name: str, custom_dir: Path) -> QImage:
    if name in BUILTIN:
        return BUILTIN[name]()
    return QImage(str(custom_dir / name))
