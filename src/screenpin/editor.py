from __future__ import annotations

from dataclasses import dataclass
from math import atan2, cos, sin

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetricsF,
    QGuiApplication,
    QIcon,
    QKeyEvent,
    QKeySequence,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
    QShortcut,
)
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QTextEdit,
    QToolButton,
    QWidget,
)


@dataclass(slots=True)
class AnnotationShape:
    tool: str
    start: QPointF
    end: QPointF
    color_hex: str
    stroke_width: float
    text: str = ""


class InlineTextEdit(QTextEdit):
    commit_requested = Signal()
    cancel_requested = Signal()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.cancel_requested.emit()
            event.accept()
            return
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and (
            event.modifiers() & Qt.KeyboardModifier.ControlModifier
        ):
            self.commit_requested.emit()
            event.accept()
            return
        super().keyPressEvent(event)

    def focusOutEvent(self, event) -> None:
        super().focusOutEvent(event)
        if self.isVisible():
            self.commit_requested.emit()


class AnnotationCanvas(QWidget):
    close_requested = Signal()

    def __init__(self, pixmap: QPixmap, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._base_pixmap = pixmap
        self._annotations: list[AnnotationShape] = []
        self._current_tool: str | None = None
        self._current_color = "#ff5a5f"
        self._current_stroke_width = 2.0
        self._draft_start: QPointF | None = None
        self._draft_end: QPointF | None = None
        self._text_anchor: QPointF | None = None
        self._editing_text_index: int | None = None
        self._selected_shape_index: int | None = None
        self._drag_shape_index: int | None = None
        self._drag_shape_start_offset = QPointF(0.0, 0.0)
        self._drag_shape_end_offset = QPointF(0.0, 0.0)
        self._margin = 12
        self._scale = 1.0
        self._text_editor = InlineTextEdit(self)
        self._text_editor.hide()
        self._text_editor.setPlaceholderText("输入文字，Ctrl+Enter 完成")
        self._text_editor.setFrameStyle(0)
        self._text_editor.setAcceptRichText(False)
        self._text_editor.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._text_editor.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._text_editor.document().setDocumentMargin(0)
        self._text_editor.commit_requested.connect(self._commit_text_editor)
        self._text_editor.cancel_requested.connect(self._cancel_text_editor)
        self._text_editor.textChanged.connect(self._sync_text_editor_size)

        self.setMouseTracking(True)
        self.setMinimumSize(1, 1)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def set_tool(self, tool: str | None) -> None:
        if tool != "text" and self._text_editor.isVisible():
            self._commit_text_editor()
        if tool != "select":
            self._selected_shape_index = None
        self._current_tool = tool
        self.update()

    def set_color(self, color_hex: str) -> None:
        self._current_color = color_hex

    def set_stroke_width(self, stroke_width: float) -> None:
        self._current_stroke_width = stroke_width

    def undo_last(self) -> None:
        if self._text_editor.isVisible():
            self._cancel_text_editor()
            return
        if self._annotations:
            self._annotations.pop()
            self.update()

    def base_size(self) -> QSize:
        return self._base_pixmap.size()

    def render_pixmap(self) -> QPixmap:
        if self._text_editor.isVisible():
            self._commit_text_editor()
        result = self._base_pixmap.copy()
        painter = QPainter(result)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        self._paint_shapes(
            painter,
            self._annotations,
            scale=1.0,
            offset=QPointF(0, 0),
        )
        painter.end()
        return result

    def paintEvent(self, _event) -> None:
        if self._base_pixmap.isNull():
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        available_width = max(1, self.width() - self._margin * 2)
        available_height = max(1, self.height() - self._margin * 2)
        self._scale = min(
            available_width / self._base_pixmap.width(),
            available_height / self._base_pixmap.height(),
            1.0,
        )

        draw_width = self._base_pixmap.width() * self._scale
        draw_height = self._base_pixmap.height() * self._scale
        offset = QPointF(
            (self.width() - draw_width) / 2,
            (self.height() - draw_height) / 2,
        )

        target = QRectF(offset.x(), offset.y(), draw_width, draw_height)
        painter.drawPixmap(target, self._base_pixmap, self._base_pixmap.rect())
        
        # 保持与截图时一致的蓝色边框
        border_pen = QPen(QColor("#4aa3ff"), 2.0)
        border_pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
        painter.setPen(border_pen)
        painter.drawRect(target)
        
        skip_text_index = self._editing_text_index if self._text_editor.isVisible() else None
        self._paint_shapes(
            painter,
            self._annotations,
            self._scale,
            offset,
            skip_text_index=skip_text_index,
        )

        if (
            self._current_tool is not None
            and self._draft_start is not None
            and self._draft_end is not None
        ):
            self._paint_shapes(
                painter,
                [
                    AnnotationShape(
                        self._current_tool,
                        self._draft_start,
                        self._draft_end,
                        self._current_color,
                        self._current_stroke_width,
                    )
                ],
                self._scale,
                offset,
                draft=True,
            )

    def mousePressEvent(self, event) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return
        self.setFocus()
        mapped = self._widget_to_image(event.position())
        if mapped is None:
            return
        if self._text_editor.isVisible():
            self._commit_text_editor()
            
        if self._current_tool == "select":
            hit_index = self._shape_at(mapped)
            self._selected_shape_index = hit_index
            if hit_index is not None:
                self._drag_shape_index = hit_index
                shape = self._annotations[hit_index]
                self._drag_shape_start_offset = QPointF(mapped.x() - shape.start.x(), mapped.y() - shape.start.y())
                self._drag_shape_end_offset = QPointF(mapped.x() - shape.end.x(), mapped.y() - shape.end.y())
            self.update()
            return
            
        hit_index = self._text_shape_at(mapped)
        if hit_index is not None and self._current_tool in (None, "text"):
            self._drag_shape_index = hit_index
            shape = self._annotations[hit_index]
            self._drag_shape_start_offset = QPointF(mapped.x() - shape.start.x(), mapped.y() - shape.start.y())
            self._drag_shape_end_offset = QPointF(mapped.x() - shape.end.x(), mapped.y() - shape.end.y())
            return
        if self._current_tool == "text":
            self._start_text_editor(mapped)
            return
        if self._current_tool is None:
            return
        self._draft_start = mapped
        self._draft_end = mapped
        self.update()

    def mouseMoveEvent(self, event) -> None:
        if self._drag_shape_index is not None:
            mapped = self._widget_to_image(event.position())
            if mapped is None:
                return
            shape = self._annotations[self._drag_shape_index]
            shape.start = QPointF(mapped.x() - self._drag_shape_start_offset.x(), mapped.y() - self._drag_shape_start_offset.y())
            shape.end = QPointF(mapped.x() - self._drag_shape_end_offset.x(), mapped.y() - self._drag_shape_end_offset.y())
            self.update()
            return
        if self._draft_start is None:
            return
        mapped = self._widget_to_image(event.position())
        if mapped is None:
            return
        self._draft_end = mapped
        self.update()

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._drag_shape_index is not None:
            self._drag_shape_index = None
            return
        if event.button() != Qt.MouseButton.LeftButton or self._draft_start is None:
            return
        mapped = self._widget_to_image(event.position())
        if mapped is not None:
            self._draft_end = mapped

        if self._draft_end is not None and self._is_valid_shape(
            self._draft_start,
            self._draft_end,
        ):
            self._annotations.append(
                AnnotationShape(
                    self._current_tool,
                    self._draft_start,
                    self._draft_end,
                    self._current_color,
                    self._current_stroke_width,
                )
            )

        self._draft_start = None
        self._draft_end = None
        self.update()

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            mapped = self._widget_to_image(event.position())
            if mapped is not None:
                hit_index = self._text_shape_at(mapped)
                if hit_index is not None:
                    self._start_text_editor(
                        self._annotations[hit_index].start,
                        hit_index,
                    )
                    event.accept()
                    return
            if self._text_editor.isVisible():
                self._commit_text_editor()
                event.accept()
                return
            self.close_requested.emit()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape and self._text_editor.isVisible():
            self._cancel_text_editor()
            event.accept()
            return
        if event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            if self._selected_shape_index is not None and self._selected_shape_index < len(self._annotations):
                self._annotations.pop(self._selected_shape_index)
                self._selected_shape_index = None
                self.update()
                event.accept()
                return
        super().keyPressEvent(event)

    def _is_valid_shape(self, start: QPointF, end: QPointF) -> bool:
        return abs(end.x() - start.x()) >= 4 or abs(end.y() - start.y()) >= 4

    def _widget_to_image(self, point: QPointF) -> QPointF | None:
        draw_width = self._base_pixmap.width() * self._scale
        draw_height = self._base_pixmap.height() * self._scale
        left = (self.width() - draw_width) / 2
        top = (self.height() - draw_height) / 2
        right = left + draw_width
        bottom = top + draw_height

        if not (left <= point.x() <= right and top <= point.y() <= bottom):
            return None

        image_x = (point.x() - left) / self._scale
        image_y = (point.y() - top) / self._scale
        return QPointF(image_x, image_y)

    def _shape_at(self, point: QPointF) -> int | None:
        for index in range(len(self._annotations) - 1, -1, -1):
            shape = self._annotations[index]
            if shape.tool == "text":
                rect = self._text_rect_in_image(shape).adjusted(-4, -4, 4, 4)
            else:
                rect = QRectF(shape.start, shape.end).normalized().adjusted(-8, -8, 8, 8)
            if rect.contains(point):
                return index
        return None

    def _paint_shapes(
        self,
        painter: QPainter,
        shapes: list[AnnotationShape],
        scale: float,
        offset: QPointF,
        draft: bool = False,
        skip_text_index: int | None = None,
    ) -> None:
        for index, shape in enumerate(shapes):
            if skip_text_index is not None and index == skip_text_index and shape.tool == "text":
                continue
            color = QColor(shape.color_hex)
            base_width = max(1.5, shape.stroke_width * scale)
            pen = QPen(color, base_width)
            painter.setPen(pen)
            if draft:
                painter.setPen(QPen(color, base_width, Qt.PenStyle.DashLine))

            start = QPointF(
                offset.x() + shape.start.x() * scale,
                offset.y() + shape.start.y() * scale,
            )
            end = QPointF(
                offset.x() + shape.end.x() * scale,
                offset.y() + shape.end.y() * scale,
            )
            rect = QRectF(start, end).normalized()

            if shape.tool == "rectangle":
                painter.drawRect(rect)
            elif shape.tool == "ellipse":
                painter.drawEllipse(rect)
            elif shape.tool == "arrow":
                self._draw_arrow(painter, start, end)
            elif shape.tool == "text":
                font = QFont()
                font.setPointSizeF(max(10.0, 10.0 + shape.stroke_width * scale * 1.5))
                font.setWeight(QFont.Weight.Medium)
                painter.setFont(font)
                painter.setPen(QPen(color, 1.0))
                line_height = QFontMetricsF(font).lineSpacing()
                for line_index, line_text in enumerate(shape.text.splitlines() or [""]):
                    baseline = QPointF(
                        start.x(),
                        start.y() + QFontMetricsF(font).ascent() + line_index * line_height,
                    )
                    painter.drawText(baseline, line_text)
            
            if index == self._selected_shape_index and self._current_tool == "select" and not draft:
                painter.save()
                highlight_pen = QPen(QColor(255, 255, 255, 220), 1.5, Qt.PenStyle.DashLine)
                painter.setPen(highlight_pen)
                painter.setBrush(Qt.BrushStyle.NoBrush)
                if shape.tool == "text":
                    h_rect = self._text_rect_in_image(shape)
                else:
                    h_rect = QRectF(shape.start, shape.end).normalized()
                
                h_rect_mapped = QRectF(
                    offset.x() + h_rect.left() * scale,
                    offset.y() + h_rect.top() * scale,
                    h_rect.width() * scale,
                    h_rect.height() * scale
                ).adjusted(-4, -4, 4, 4)
                painter.drawRect(h_rect_mapped)
                painter.restore()

    def _draw_arrow(self, painter: QPainter, start: QPointF, end: QPointF) -> None:
        painter.drawLine(start, end)
        angle = atan2(end.y() - start.y(), end.x() - start.x())
        arrow_size = 14
        left = QPointF(
            end.x() - arrow_size * cos(angle - 0.45),
            end.y() - arrow_size * sin(angle - 0.45),
        )
        right = QPointF(
            end.x() - arrow_size * cos(angle + 0.45),
            end.y() - arrow_size * sin(angle + 0.45),
        )
        path = QPainterPath(end)
        path.lineTo(left)
        path.moveTo(end)
        path.lineTo(right)
        painter.drawPath(path)

    def _start_text_editor(self, anchor: QPointF, edit_index: int | None = None) -> None:
        if self._text_editor.isVisible():
            self._commit_text_editor()
        self._text_anchor = anchor
        self._editing_text_index = edit_index
        widget_point = self._image_to_widget(anchor)
        font = QFont()
        stroke_width = self._current_stroke_width
        text_value = ""
        color_hex = self._current_color
        if edit_index is not None:
            target_shape = self._annotations[edit_index]
            stroke_width = target_shape.stroke_width
            text_value = target_shape.text
            color_hex = target_shape.color_hex
        font.setPointSizeF(max(11.0, 11.0 + stroke_width * 1.2))
        self._text_editor.setFont(font)
        self._text_editor.setStyleSheet(
            f"""
            QTextEdit {{
                color: {color_hex};
                background: transparent;
                border: none;
                padding: 0px;
                selection-background-color: rgba(77, 163, 255, 72);
            }}
            """
        )
        self._text_editor.setPlainText(text_value)
        max_width = min(360, max(180, int(self._base_pixmap.width() * 0.42)))
        self._text_editor.setFixedWidth(max_width)
        self._sync_text_editor_size()
        target_x = int(min(max(0, widget_point.x()), max(0, self.width() - max_width)))
        target_y = int(min(max(0, widget_point.y()), max(0, self.height() - self._text_editor.height())))
        self._text_editor.move(target_x, target_y)
        self._text_editor.show()
        self._text_editor.raise_()
        self._text_editor.setFocus()
        cursor = self._text_editor.textCursor()
        cursor.select(cursor.SelectionType.Document)
        self._text_editor.setTextCursor(cursor)
        self.update()

    def _commit_text_editor(self) -> None:
        if not self._text_editor.isVisible() or self._text_anchor is None:
            return
        text = self._text_editor.toPlainText().strip()
        if self._editing_text_index is not None:
            if text:
                self._annotations[self._editing_text_index].text = text
            else:
                self._annotations.pop(self._editing_text_index)
        elif text:
            self._annotations.append(
                AnnotationShape(
                    "text",
                    self._text_anchor,
                    self._text_anchor,
                    self._current_color,
                    self._current_stroke_width,
                    text,
                )
            )
        self._text_editor.hide()
        self._text_editor.clear()
        self._text_anchor = None
        self._editing_text_index = None
        self.update()

    def _cancel_text_editor(self) -> None:
        self._text_editor.hide()
        self._text_editor.clear()
        self._text_anchor = None
        self._editing_text_index = None
        self.update()

    def _sync_text_editor_size(self) -> None:
        document_size = self._text_editor.document().size().toSize()
        width = self._text_editor.width()
        height = max(26, min(220, document_size.height() + 6))
        self._text_editor.setFixedHeight(height)

    def _image_to_widget(self, point: QPointF) -> QPointF:
        draw_width = self._base_pixmap.width() * self._scale
        draw_height = self._base_pixmap.height() * self._scale
        left = (self.width() - draw_width) / 2
        top = (self.height() - draw_height) / 2
        return QPointF(
            left + point.x() * self._scale,
            top + point.y() * self._scale,
        )

    def _text_shape_at(self, point: QPointF) -> int | None:
        for index in range(len(self._annotations) - 1, -1, -1):
            shape = self._annotations[index]
            if shape.tool != "text" or not shape.text:
                continue
            if self._text_rect_in_image(shape).adjusted(-4, -4, 4, 4).contains(point):
                return index
        return None

    def _text_rect_in_image(self, shape: AnnotationShape) -> QRectF:
        font = QFont()
        font.setPointSizeF(max(11.0, 11.0 + shape.stroke_width * 1.2))
        font.setWeight(QFont.Weight.Medium)
        metrics = QFontMetricsF(font)
        lines = shape.text.splitlines() or [""]
        width = max(metrics.horizontalAdvance(line) for line in lines)
        height = metrics.lineSpacing() * len(lines)
        return QRectF(
            shape.start.x(),
            shape.start.y(),
            width,
            height,
        )

    def _move_text_shape(self, index: int, target: QPointF) -> None:
        clamped = QPointF(
            max(0.0, min(target.x(), float(self._base_pixmap.width()))),
            max(0.0, min(target.y(), float(self._base_pixmap.height()))),
        )
        self._annotations[index].start = clamped
        self._annotations[index].end = clamped


def _create_toolbar_icon(kind: str, active: bool = False) -> QIcon:
    size = 22
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    color = QColor("#4da3ff") if active else QColor("#f5f7fa")
    pen = QPen(color, 1.8)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)

    if kind == "copy":
        painter.drawRoundedRect(QRectF(7, 5, 9, 10), 1.6, 1.6)
        painter.drawRoundedRect(QRectF(4, 8, 9, 10), 1.6, 1.6)
    elif kind == "save":
        painter.drawRoundedRect(QRectF(4, 4, 14, 14), 2, 2)
        painter.drawLine(QPointF(7, 4), QPointF(7, 9))
        painter.drawLine(QPointF(15, 4), QPointF(15, 9))
        painter.drawLine(QPointF(7, 13), QPointF(15, 13))
        painter.drawRoundedRect(QRectF(8, 13, 6, 5), 1.2, 1.2)
    elif kind == "pin":
        # 经典图钉样式
        painter.translate(11, 11)
        painter.rotate(45)
        # 钉帽顶部
        painter.drawRoundedRect(QRectF(-5, -7, 10, 3), 1, 1)
        # 钉帽主体
        painter.drawRoundedRect(QRectF(-3, -4, 6, 6), 1, 1)
        # 钉尖
        painter.drawLine(QPointF(0, 2), QPointF(0, 8))
    elif kind == "undo":
        path = QPainterPath(QPointF(7, 9))
        path.cubicTo(QPointF(10, 4), QPointF(18, 5), QPointF(16, 12))
        painter.drawPath(path)
        painter.drawLine(QPointF(7, 9), QPointF(11, 9))
        painter.drawLine(QPointF(7, 9), QPointF(9, 6))
        painter.drawLine(QPointF(7, 9), QPointF(9, 12))
    elif kind == "select":
        painter.translate(6, 4)
        path = QPainterPath()
        path.moveTo(0, 0)
        path.lineTo(0, 12)
        path.lineTo(3, 9)
        path.lineTo(6, 14)
        path.lineTo(8, 13)
        path.lineTo(5, 8)
        path.lineTo(9, 8)
        path.closeSubpath()
        painter.setBrush(color)
        painter.setPen(QPen(QColor(0, 0, 0, 120), 1.0))
        painter.drawPath(path)
    elif kind == "rectangle":
        painter.drawRoundedRect(QRectF(4, 5, 14, 11), 2, 2)
    elif kind == "ellipse":
        painter.drawEllipse(QRectF(4, 5, 14, 11))
    elif kind == "arrow":
        start = QPointF(5, 16)
        end = QPointF(17, 6)
        painter.drawLine(start, end)
        polygon = QPolygonF(
            [
                end,
                QPointF(12.8, 6.2),
                QPointF(16.7, 10.1),
            ]
        )
        painter.setBrush(color)
        painter.drawPolygon(polygon)
    elif kind == "text":
        font = QFont()
        font.setBold(True)
        font.setPointSize(11)
        painter.setFont(font)
        painter.drawText(QRectF(4, 3, 14, 16), Qt.AlignmentFlag.AlignCenter, "T")
    elif kind == "close":
        painter.drawLine(QPointF(6, 6), QPointF(16, 16))
        painter.drawLine(QPointF(16, 6), QPointF(6, 16))

    painter.end()
    return QIcon(pixmap)


def _create_color_icon(color_hex: str, active: bool = False) -> QIcon:
    size = 22
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(QColor("#ffffff") if active else QColor(255, 255, 255, 80), 1.3))
    painter.setBrush(QColor(color_hex))
    painter.drawEllipse(QRectF(4, 4, 14, 14))
    painter.end()
    return QIcon(pixmap)


def _create_width_icon(width_value: float, active: bool = False) -> QIcon:
    size = 22
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    color = QColor("#4da3ff") if active else QColor("#f5f7fa")
    pen = QPen(color, width_value)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    painter.setPen(pen)
    painter.drawLine(QPointF(4, 11), QPointF(18, 11))
    painter.end()
    return QIcon(pixmap)


class EditorDialog(QDialog):
    def __init__(
        self,
        pixmap: QPixmap,
        on_copy,
        on_save,
        on_pin,
    ) -> None:
        super().__init__(None)
        self._on_copy = on_copy
        self._on_save = on_save
        self._on_pin = on_pin

        self.setWindowTitle("截图编辑")
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setModal(True)

        self._canvas = AnnotationCanvas(pixmap, self)
        self._canvas_shadow = QGraphicsDropShadowEffect(self)
        self._canvas_shadow.setBlurRadius(28)
        self._canvas_shadow.setOffset(0, 12)
        self._canvas_shadow.setColor(QColor(0, 0, 0, 90))
        self._canvas.setGraphicsEffect(self._canvas_shadow)

        self._toolbar = QFrame(self)
        self._toolbar.setObjectName("editorToolbar")
        self._toolbar.setStyleSheet(
            """
            QFrame#editorToolbar {
                background: rgba(22, 26, 33, 236);
                border: 1px solid rgba(255, 255, 255, 30);
                border-radius: 14px;
            }
            QToolButton {
                background: transparent;
                border: none;
                border-radius: 10px;
                padding: 6px;
            }
            QToolButton:hover {
                background: rgba(255, 255, 255, 22);
            }
            QToolButton:checked {
                background: rgba(77, 163, 255, 46);
            }
            """
        )
        toolbar_shadow = QGraphicsDropShadowEffect(self)
        toolbar_shadow.setBlurRadius(20)
        toolbar_shadow.setOffset(0, 8)
        toolbar_shadow.setColor(QColor(0, 0, 0, 70))
        self._toolbar.setGraphicsEffect(toolbar_shadow)

        self._copy_button = self._create_action_button("copy", "复制", self._copy)
        self._save_button = self._create_action_button("save", "保存", self._save)
        self._pin_button = self._create_action_button("pin", "贴图", self._pin)
        self._undo_button = self._create_action_button("undo", "撤销", self._undo)
        self._select_button = self._create_tool_button("select", "选择/移动")
        self._rect_button = self._create_tool_button("rectangle", "方框")
        self._ellipse_button = self._create_tool_button("ellipse", "圆圈")
        self._arrow_button = self._create_tool_button("arrow", "箭头")
        self._text_button = self._create_tool_button("text", "文字")
        self._color_red_button = self._create_color_button("#ff5a5f", "红色")
        self._color_yellow_button = self._create_color_button("#ffd166", "黄色")
        self._color_green_button = self._create_color_button("#06d6a0", "绿色")
        self._color_blue_button = self._create_color_button("#4da3ff", "蓝色")
        self._width_thin_button = self._create_width_button(2.0, "细线")
        self._width_mid_button = self._create_width_button(4.0, "中线")
        self._width_bold_button = self._create_width_button(6.0, "粗线")
        self._close_button = self._create_action_button("close", "关闭", self.reject)

        toolbar_layout = QHBoxLayout(self._toolbar)
        toolbar_layout.setContentsMargins(12, 8, 12, 8)
        toolbar_layout.setSpacing(4)
        toolbar_layout.addWidget(self._copy_button)
        toolbar_layout.addWidget(self._save_button)
        toolbar_layout.addWidget(self._pin_button)
        toolbar_layout.addWidget(self._make_separator())
        toolbar_layout.addWidget(self._undo_button)
        toolbar_layout.addWidget(self._make_separator())
        toolbar_layout.addWidget(self._select_button)
        toolbar_layout.addWidget(self._rect_button)
        toolbar_layout.addWidget(self._ellipse_button)
        toolbar_layout.addWidget(self._arrow_button)
        toolbar_layout.addWidget(self._text_button)
        toolbar_layout.addWidget(self._make_separator())
        toolbar_layout.addWidget(self._color_red_button)
        toolbar_layout.addWidget(self._color_yellow_button)
        toolbar_layout.addWidget(self._color_green_button)
        toolbar_layout.addWidget(self._color_blue_button)
        toolbar_layout.addWidget(self._make_separator())
        toolbar_layout.addWidget(self._width_thin_button)
        toolbar_layout.addWidget(self._width_mid_button)
        toolbar_layout.addWidget(self._width_bold_button)
        toolbar_layout.addWidget(self._make_separator())
        toolbar_layout.addWidget(self._close_button)

        self._set_active_tool(None)
        self._set_active_color("#ff5a5f")
        self._set_active_width(2.0)
        self._undo_shortcut = QShortcut(QKeySequence.StandardKey.Undo, self)
        self._undo_shortcut.activated.connect(self._undo)
        self._canvas.close_requested.connect(self.reject)
        self._apply_layout()

    def _create_action_button(self, kind: str, tooltip: str, callback) -> QToolButton:
        button = QToolButton(self._toolbar)
        button.setIcon(_create_toolbar_icon(kind))
        button.setIconSize(QSize(18, 18))
        button.setToolTip(tooltip)
        button.setAutoRaise(True)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.clicked.connect(callback)
        return button

    def _create_tool_button(self, kind: str, tooltip: str) -> QToolButton:
        button = QToolButton(self._toolbar)
        button.setCheckable(True)
        button.setAutoRaise(True)
        button.setToolTip(tooltip)
        button.setIconSize(QSize(20, 20))
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.clicked.connect(lambda checked=False, tool=kind: self._set_active_tool(tool))
        button._tool_kind = kind
        return button

    def _create_color_button(self, color_hex: str, tooltip: str) -> QToolButton:
        button = QToolButton(self._toolbar)
        button.setCheckable(True)
        button.setAutoRaise(True)
        button.setToolTip(tooltip)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setIconSize(QSize(18, 18))
        button.setIcon(_create_color_icon(color_hex))
        button.clicked.connect(lambda checked=False, value=color_hex: self._set_active_color(value))
        button._color_value = color_hex
        return button

    def _create_width_button(self, width_value: float, tooltip: str) -> QToolButton:
        button = QToolButton(self._toolbar)
        button.setCheckable(True)
        button.setAutoRaise(True)
        button.setToolTip(tooltip)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setIconSize(QSize(18, 18))
        button.setIcon(_create_width_icon(width_value))
        button.clicked.connect(lambda checked=False, value=width_value: self._set_active_width(value))
        button._width_value = width_value
        return button

    def _make_separator(self) -> QFrame:
        separator = QFrame(self._toolbar)
        separator.setFixedSize(1, 18)
        separator.setStyleSheet("background: rgba(255, 255, 255, 28);")
        return separator

    def _set_active_tool(self, tool: str | None) -> None:
        self._canvas.set_tool(tool)
        buttons = [
            self._select_button,
            self._rect_button,
            self._ellipse_button,
            self._arrow_button,
            self._text_button,
        ]
        for button in buttons:
            active = tool is not None and button._tool_kind == tool
            button.setChecked(active)
            button.setIcon(_create_toolbar_icon(button._tool_kind, active))

    def _set_active_color(self, color_hex: str) -> None:
        self._canvas.set_color(color_hex)
        buttons = [
            self._color_red_button,
            self._color_yellow_button,
            self._color_green_button,
            self._color_blue_button,
        ]
        for button in buttons:
            active = button._color_value == color_hex
            button.setChecked(active)
            button.setIcon(_create_color_icon(button._color_value, active))

    def _set_active_width(self, width_value: float) -> None:
        self._canvas.set_stroke_width(width_value)
        buttons = [
            self._width_thin_button,
            self._width_mid_button,
            self._width_bold_button,
        ]
        for button in buttons:
            active = button._width_value == width_value
            button.setChecked(active)
            button.setIcon(_create_width_icon(button._width_value, active))

    def set_capture_rect(self, rect: QRect) -> None:
        layout = self._best_layout_for_capture_rect(rect)
        self._apply_layout(layout["canvas_rect"], layout["toolbar_rect"], layout["window_size"])
        self.move(layout["window_pos"])

    def _content_geometry(self, toolbar_origin: QPoint | None = None) -> tuple[QRect, QRect, QRect, QSize]:
        image_size = self._canvas.base_size()
        image_width = max(1, image_size.width())
        image_height = max(1, image_size.height())
        margin = self._canvas._margin
        shadow_padding = 18
        self._toolbar.adjustSize()
        toolbar_size = self._toolbar.sizeHint()
        if toolbar_origin is None:
            toolbar_origin = QPoint(
                image_width - toolbar_size.width(),
                image_height + 6,
            )

        canvas_model = QRect(
            -margin,
            -margin,
            image_width + margin * 2,
            image_height + margin * 2,
        )
        toolbar_model = QRect(toolbar_origin, toolbar_size)
        content_union = canvas_model.united(toolbar_model)

        translate_x = shadow_padding - content_union.left()
        translate_y = shadow_padding - content_union.top()
        canvas_rect = canvas_model.translated(translate_x, translate_y)
        toolbar_rect = toolbar_model.translated(translate_x, translate_y)
        image_rect = QRect(
            canvas_rect.left() + margin,
            canvas_rect.top() + margin,
            image_width,
            image_height,
        )
        window_size = QSize(
            content_union.width() + shadow_padding * 2,
            content_union.height() + shadow_padding * 2,
        )
        return canvas_rect, toolbar_rect, image_rect, window_size

    def _toolbar_candidates(self, toolbar_size: QSize) -> list[tuple[QPoint, int]]:
        image_size = self._canvas.base_size()
        image_width = max(1, image_size.width())
        image_height = max(1, image_size.height())
        gap = 6
        inset = 8
        return [
            (QPoint(image_width - toolbar_size.width(), image_height + gap), 0),
            (QPoint(image_width - toolbar_size.width(), -toolbar_size.height() - gap), 1),
            (QPoint(image_width + gap, image_height - toolbar_size.height()), 2),
            (QPoint(max(0, image_width - toolbar_size.width() - inset), max(0, image_height - toolbar_size.height() - inset)), 3),
            (QPoint(max(0, image_width - toolbar_size.width() - inset), inset), 4),
            (QPoint(0, image_height + gap), 5),
            (QPoint(0, -toolbar_size.height() - gap), 6),
            (QPoint(-toolbar_size.width() - gap, image_height - toolbar_size.height()), 7),
            (QPoint(inset, max(0, image_height - toolbar_size.height() - inset)), 8),
            (QPoint(inset, inset), 9),
        ]

    def _best_layout_for_capture_rect(self, rect: QRect) -> dict[str, object]:
        self._toolbar.adjustSize()
        toolbar_size = self._toolbar.sizeHint()
        screen = QGuiApplication.screenAt(rect.center()) or QGuiApplication.primaryScreen()
        bounds = screen.virtualGeometry() if screen is not None else QRect(rect)

        best_layout: dict[str, object] | None = None
        best_score: tuple[int, int] | None = None
        for toolbar_origin, preference in self._toolbar_candidates(toolbar_size):
            canvas_rect, toolbar_rect, image_rect, window_size = self._content_geometry(toolbar_origin)
            window_pos = QPoint(
                rect.left() - image_rect.left(),
                rect.top() - image_rect.top(),
            )
            window_rect = QRect(window_pos, window_size)
            overflow = (
                max(bounds.left() - window_rect.left(), 0)
                + max(bounds.top() - window_rect.top(), 0)
                + max(window_rect.right() - bounds.right(), 0)
                + max(window_rect.bottom() - bounds.bottom(), 0)
            )
            distance = abs(toolbar_origin.x()) + abs(toolbar_origin.y() - rect.height())
            score = (overflow, preference, distance)
            if best_score is None or score < best_score:
                best_score = score
                best_layout = {
                    "canvas_rect": canvas_rect,
                    "toolbar_rect": toolbar_rect,
                    "image_rect": image_rect,
                    "window_size": window_size,
                    "window_pos": window_pos,
                }

        assert best_layout is not None
        return best_layout

    def _apply_layout(
        self,
        canvas_rect: QRect | None = None,
        toolbar_rect: QRect | None = None,
        window_size: QSize | None = None,
    ) -> None:
        if canvas_rect is None or toolbar_rect is None or window_size is None:
            canvas_rect, toolbar_rect, _image_rect, window_size = self._content_geometry()
        self.resize(window_size)
        self._canvas.setGeometry(canvas_rect)
        self._toolbar.setGeometry(toolbar_rect)

    def _current_pixmap(self) -> QPixmap:
        return self._canvas.render_pixmap()

    def _copy(self) -> None:
        self._on_copy(self._current_pixmap())
        self.accept()

    def _undo(self) -> None:
        self._canvas.undo_last()

    def _save(self) -> None:
        self._on_save(self._current_pixmap())

    def _pin(self) -> None:
        self._on_pin(self._current_pixmap())
        self.accept()
