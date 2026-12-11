"""Gross Drawing：影像標註與繪圖。

* 場景座標 = 原始影像像素座標 → 量測、輸出皆以原生解析度計算
* 原始影像永不修改；標註存成向量 JSON（圖層），另可輸出合成報告用影像
* 工具：選取、直線、箭頭、圓形、矩形、自由筆、戳章(A1/B1…可拖曳)、文字、量測、橡皮擦
* 復原 / 重做、刪除物件、清除全部
"""
from __future__ import annotations

import json
import math
import re

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (QBrush, QColor, QFont, QImage, QPainter, QPainterPath, QPen, QPixmap, QUndoCommand,
                           QUndoStack)
from PySide6.QtWidgets import (QGraphicsItem, QGraphicsPathItem, QGraphicsPixmapItem, QGraphicsScene,
                               QGraphicsSimpleTextItem, QGraphicsView)

TOOLS = ["select", "line", "arrow", "ellipse", "rect", "pen", "stamp", "text", "measure", "eraser"]


# ------------------------------------------------------------------ items
class ShapeItem(QGraphicsPathItem):
    """直線 / 箭頭 / 圓 / 矩形 / 自由筆 / 量測，共用一個以點列表描述的向量物件。"""

    def __init__(self, kind, points, color, width, px_per_mm=None, label_scale=1.0):
        super().__init__()
        self.kind, self.points, self.color, self.width = kind, list(points), QColor(color), width
        self.px_per_mm, self.label_scale = px_per_mm, label_scale
        self.label = None
        self.setFlags(QGraphicsItem.ItemIsSelectable | QGraphicsItem.ItemIsMovable)
        pen = QPen(self.color, width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        self.setPen(pen)
        self.rebuild()

    def rebuild(self):
        p = QPainterPath()
        pts = self.points
        a, b = pts[0], pts[-1]
        if self.kind in ("line", "arrow", "measure"):
            p.moveTo(a); p.lineTo(b)
            ang = math.atan2(b.y() - a.y(), b.x() - a.x())
            if self.kind == "arrow":
                L = self.width * 5
                for s in (+1, -1):
                    p.moveTo(b); p.lineTo(b.x() - L * math.cos(ang + s * 0.45), b.y() - L * math.sin(ang + s * 0.45))
            if self.kind == "measure":
                L = self.width * 4
                for q in (a, b):
                    p.moveTo(q.x() + L * math.sin(ang), q.y() - L * math.cos(ang))
                    p.lineTo(q.x() - L * math.sin(ang), q.y() + L * math.cos(ang))
                self._update_label(a, b)
        elif self.kind == "rect":
            p.addRect(QRectF(a, b).normalized())
        elif self.kind == "ellipse":
            p.addEllipse(QRectF(a, b).normalized())
        elif self.kind == "pen":
            p.moveTo(pts[0])
            for q in pts[1:]:
                p.lineTo(q)
        self.setPath(p)

    def length_mm(self):
        a, b = self.points[0], self.points[-1]
        return math.hypot(b.x() - a.x(), b.y() - a.y()) / (self.px_per_mm or 1)

    def _update_label(self, a, b):
        if self.label is None:
            self.label = QGraphicsSimpleTextItem(self)
            self.label.setBrush(QBrush(self.color))
            f = QFont("Arial")
            f.setPixelSize(int(28 * self.label_scale))
            f.setBold(True)
            self.label.setFont(f)
        self.label.setText(f"{self.length_mm():.1f} mm")
        self.label.setPos((a.x() + b.x()) / 2 + 8, (a.y() + b.y()) / 2 + 8)

    def to_dict(self):
        return {"kind": self.kind, "color": self.color.name(), "width": self.width,
                "points": [[q.x(), q.y()] for q in self.points], "pos": [self.pos().x(), self.pos().y()],
                **({"length_mm": round(self.length_mm(), 2)} if self.kind == "measure" else {})}


class LabelItem(QGraphicsItem):
    """戳章（圓形底 + 文字，如 A1）或文字註解。"""

    def __init__(self, kind, text, color, size):
        super().__init__()
        self.kind, self.text, self.color, self.size = kind, text, QColor(color), size
        self.setFlags(QGraphicsItem.ItemIsSelectable | QGraphicsItem.ItemIsMovable)
        self.font = QFont("Microsoft JhengHei, Noto Sans CJK TC, Arial")
        self.font.setPixelSize(int(size))
        self.font.setBold(self.kind == "stamp")

    def _text_rect(self):
        from PySide6.QtGui import QFontMetricsF
        fm = QFontMetricsF(self.font)
        r = fm.boundingRect(self.text)
        return QRectF(-r.width() / 2, -fm.height() / 2, r.width(), fm.height())

    def boundingRect(self):
        r = self._text_rect()
        if self.kind == "stamp":
            d = max(r.width(), r.height()) * 1.5
            return QRectF(-d / 2, -d / 2, d, d).adjusted(-4, -4, 4, 4)
        return r.adjusted(-6, -4, 6, 4)

    def paint(self, painter, option, widget=None):
        painter.setRenderHint(QPainter.Antialiasing)
        br = self.boundingRect().adjusted(4, 4, -4, -4)
        if self.kind == "stamp":
            painter.setPen(QPen(self.color, self.size / 10))
            painter.setBrush(QColor(255, 255, 255, 210))
            painter.drawEllipse(br)
        else:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(255, 255, 255, 170))
            painter.drawRoundedRect(br, 6, 6)
        painter.setPen(self.color)
        painter.setFont(self.font)
        painter.drawText(self.boundingRect(), Qt.AlignCenter, self.text)
        if self.isSelected():
            painter.setPen(QPen(QColor("#00a0ff"), 2, Qt.DashLine))
            painter.setBrush(Qt.NoBrush)
            painter.drawRect(self.boundingRect())

    def to_dict(self):
        return {"kind": self.kind, "text": self.text, "color": self.color.name(), "size": self.size,
                "pos": [self.pos().x(), self.pos().y()]}


# ------------------------------------------------------------------ undo
class AddCmd(QUndoCommand):
    def __init__(self, scene, item, text="新增"):
        super().__init__(text)
        self.scene, self.item = scene, item

    def redo(self):
        if self.item.scene() is None:
            self.scene.addItem(self.item)

    def undo(self):
        self.scene.removeItem(self.item)


class RemoveCmd(AddCmd):
    def redo(self):
        AddCmd.undo(self)

    def undo(self):
        AddCmd.redo(self)


# ------------------------------------------------------------------ view
class AnnotationView(QGraphicsView):
    stamp_used = Signal(str)
    status = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setScene(QGraphicsScene(self))
        self.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        self.setBackgroundBrush(QColor("#2b2b2b"))
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.undo = QUndoStack(self)
        self.bg: QGraphicsPixmapItem | None = None
        self.tool, self.color, self.width_level = "select", QColor("#e53935"), 3
        self.stamp_text, self.px_per_mm = "A1", 40.0
        self._drawing: ShapeItem | None = None
        self.text_provider = None        # callable → str（由主視窗提供輸入框）

    # ---- 背景（照片或器官範本）
    def set_background(self, image: QImage):
        self.scene().clear()
        self.undo.clear()
        self.bg = self.scene().addPixmap(QPixmap.fromImage(image))
        self.bg.setZValue(-1000)
        self.scene().setSceneRect(self.bg.boundingRect())
        self.fit()

    def fit(self):
        if self.bg:
            self.fitInView(self.bg, Qt.KeepAspectRatio)

    @property
    def unit(self) -> float:
        """依影像大小調整線寬 / 字級，使 25MP 照片與範本圖看起來比例一致。"""
        if not self.bg:
            return 1.0
        r = self.bg.boundingRect()
        return max(r.width(), r.height()) / 1600

    def pen_width(self):
        return self.width_level * 2 * self.unit

    # ---- 工具
    def set_tool(self, tool):
        self.tool = tool
        self.setDragMode(QGraphicsView.RubberBandDrag if tool == "select" else QGraphicsView.NoDrag)
        self.viewport().setCursor(Qt.ArrowCursor if tool == "select" else Qt.CrossCursor)

    def wheelEvent(self, e):
        f = 1.15 if e.angleDelta().y() > 0 else 1 / 1.15
        self.scale(f, f)

    def zoom(self, f):
        self.scale(f, f)

    def mousePressEvent(self, e):
        if not self.bg or e.button() != Qt.LeftButton or self.tool == "select":
            return super().mousePressEvent(e)
        p = self.mapToScene(e.position().toPoint())
        if self.tool == "eraser":
            for it in self.scene().items(p):
                top = it if it.parentItem() is None else it.parentItem()
                if top is not self.bg:
                    self.undo.push(RemoveCmd(self.scene(), top, "刪除"))
                    break
            return
        if self.tool in ("stamp", "text"):
            text = self.stamp_text if self.tool == "stamp" else (self.text_provider() if self.text_provider else "")
            if not text:
                return
            it = LabelItem(self.tool, text, self.color, (36 if self.tool == "stamp" else 30) * self.unit)
            it.setPos(p)
            self.undo.push(AddCmd(self.scene(), it, "戳章" if self.tool == "stamp" else "文字"))
            if self.tool == "stamp":
                self.stamp_used.emit(text)
            return
        self._drawing = ShapeItem(self.tool, [p, p], self.color, self.pen_width(), self.px_per_mm, self.unit)
        self.scene().addItem(self._drawing)

    def mouseMoveEvent(self, e):
        if self._drawing:
            p = self.mapToScene(e.position().toPoint())
            if self._drawing.kind == "pen":
                self._drawing.points.append(p)
            else:
                self._drawing.points[-1] = p
            self._drawing.rebuild()
            if self._drawing.kind == "measure":
                self.status.emit(f"量測：{self._drawing.length_mm():.1f} mm")
            return
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if self._drawing:
            it, self._drawing = self._drawing, None
            self.scene().removeItem(it)
            if it.path().boundingRect().width() + it.path().boundingRect().height() > 3 * self.unit:
                self.undo.push(AddCmd(self.scene(), it, "繪圖"))
            return
        super().mouseReleaseEvent(e)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Delete, Qt.Key_Backspace):
            self.delete_selected()
        else:
            super().keyPressEvent(e)

    def delete_selected(self):
        sel = self.scene().selectedItems()
        if sel:
            self.undo.beginMacro("刪除物件")
            for it in sel:
                self.undo.push(RemoveCmd(self.scene(), it))
            self.undo.endMacro()

    def clear_annotations(self):
        items = self.annotation_items()
        if items:
            self.undo.beginMacro("清除全部")
            for it in items:
                self.undo.push(RemoveCmd(self.scene(), it))
            self.undo.endMacro()

    # ---- 圖層存取
    def annotation_items(self):
        return [it for it in self.scene().items() if it is not self.bg and it.parentItem() is None]

    def to_json(self) -> str:
        items = sorted(self.annotation_items(), key=lambda i: i.zValue())
        return json.dumps({"px_per_mm": self.px_per_mm, "items": [i.to_dict() for i in reversed(items)]},
                          ensure_ascii=False, indent=1)

    def load_json(self, text: str):
        data = json.loads(text)
        for d in data.get("items", []):
            if d["kind"] in ("stamp", "text"):
                it = LabelItem(d["kind"], d["text"], d["color"], d["size"])
            else:
                it = ShapeItem(d["kind"], [QPointF(*p) for p in d["points"]], d["color"], d["width"],
                               data.get("px_per_mm", self.px_per_mm), self.unit)
            it.setPos(QPointF(*d["pos"]))
            self.scene().addItem(it)
        self.undo.clear()

    def render_image(self) -> QImage:
        """以原生解析度輸出『原圖 + 標註』合成影像。"""
        r = self.bg.boundingRect()
        img = QImage(int(r.width()), int(r.height()), QImage.Format_RGB888)
        img.fill(Qt.white)
        sel = self.scene().selectedItems()
        for it in sel:
            it.setSelected(False)
        p = QPainter(img)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        self.scene().render(p, QRectF(img.rect()), r)
        p.end()
        return img

    def used_stamps(self):
        return sorted({i.text for i in self.annotation_items() if isinstance(i, LabelItem) and i.kind == "stamp"},
                      key=lambda s: (re.sub(r"\d", "", s), int(re.sub(r"\D", "", s) or 0)))


def next_stamp(text: str) -> str:
    """A1 → A2，B → C，9 → 10。"""
    m = re.match(r"^(.*?)(\d+)$", text)
    if m:
        return f"{m.group(1)}{int(m.group(2)) + 1}"
    if len(text) == 1 and text.isalpha() and text.upper() != "Z":
        return chr(ord(text) + 1)
    return text
