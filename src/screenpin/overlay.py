from __future__ import annotations

from PySide6.QtCore import QTimer, QRect, Qt, Signal
from PySide6.QtGui import QColor, QKeyEvent, QMouseEvent, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QWidget

from .capture import DesktopSnapshot


class SnipOverlay(QWidget):
    selection_finished = Signal(QRect)
    cancelled = Signal()

    def __init__(self, snapshot: DesktopSnapshot) -> None:
        super().__init__(None)
        self._snapshot = snapshot
        self._origin = None
        self._selection = QRect()
        self._has_selection = False

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setMouseTracking(True)
        self.setGeometry(snapshot.geometry)

    def show_overlay(self) -> None:
        self.show()
        self.raise_()
        self.activateWindow()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.cancelled.emit()
            self.close()
            return
        super().keyPressEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return
        self._origin = event.position().toPoint()
        self._selection = QRect(self._origin, self._origin)
        self._has_selection = True
        self.update()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._origin is None:
            return
        self._selection = QRect(self._origin, event.position().toPoint()).normalized()
        self.update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton or self._origin is None:
            return
        self._selection = QRect(self._origin, event.position().toPoint()).normalized()
        self._origin = None
        self.update()
        if self._selection.width() < 4 or self._selection.height() < 4:
            return

        selection = QRect(
            self._selection.left() + self.geometry().left(),
            self._selection.top() + self.geometry().top(),
            self._selection.width(),
            self._selection.height(),
        )
        self.hide()
        self.close()
        QTimer.singleShot(0, lambda: self.selection_finished.emit(selection))

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.drawPixmap(0, 0, self._snapshot.pixmap)
        painter.fillRect(self.rect(), QColor(0, 0, 0, 120))

        if not self._has_selection or self._selection.isNull():
            return

        painter.drawPixmap(self._selection, self._snapshot.pixmap, self._selection)
        painter.setPen(QPen(QColor("#4aa3ff"), 2))
        painter.drawRect(self._selection)

        info_rect = QRect(self._selection.topLeft(), self._selection.topLeft())
        info_rect.setWidth(120)
        info_rect.setHeight(24)
        info_rect.translate(0, -28)
        if info_rect.top() < 0:
            info_rect.moveTop(self._selection.bottom() + 8)

        painter.fillRect(info_rect, QColor(30, 30, 30, 220))
        painter.setPen(QColor("white"))
        painter.drawText(
            info_rect.adjusted(8, 0, -8, 0),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            f"{self._selection.width()} x {self._selection.height()}",
        )
