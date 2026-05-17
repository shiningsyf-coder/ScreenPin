from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPoint, QSize, Qt
from PySide6.QtGui import QAction, QColor, QContextMenuEvent, QMouseEvent, QPixmap, QWheelEvent
from PySide6.QtWidgets import QFileDialog, QGraphicsDropShadowEffect, QLabel, QMenu, QWidget

from .capture import CaptureService


class PinWindow(QWidget):
    def __init__(
        self,
        pixmap: QPixmap,
        capture_service: CaptureService,
        save_dir: Path,
    ) -> None:
        super().__init__(None)
        self._original_pixmap = pixmap
        self._capture_service = capture_service
        self._save_dir = save_dir
        self._drag_offset: QPoint | None = None
        self._scale_factor = 1.0

        self._shadow_padding = 16
        self.setWindowFlags(
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setWindowTitle("贴图")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setStyleSheet("background: transparent;")

        self._image_label = QLabel(self)
        self._image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._image_label.setStyleSheet("background: transparent;")
        
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(20)
        shadow.setOffset(0, 4)
        shadow.setColor(QColor(0, 0, 0, 90))
        self._image_label.setGraphicsEffect(shadow)

        self._apply_scale()

    def contextMenuEvent(self, event: QContextMenuEvent) -> None:
        menu = QMenu(self)
        menu.setStyleSheet(
            """
            QMenu {
                background-color: rgba(28, 31, 38, 240);
                color: #e0e0e0;
                border: 1px solid rgba(255, 255, 255, 25);
                border-radius: 6px;
                padding: 4px 0px;
                font-size: 13px;
            }
            QMenu::item {
                padding: 6px 28px 6px 28px;
                margin: 0px 4px;
                border-radius: 4px;
            }
            QMenu::item:selected {
                background-color: rgba(77, 163, 255, 45);
                color: #ffffff;
            }
            QMenu::separator {
                height: 1px;
                background: rgba(255, 255, 255, 15);
                margin: 4px 12px;
            }
            """
        )
        
        # 添加一点阴影让菜单更立体
        shadow = QGraphicsDropShadowEffect(menu)
        shadow.setBlurRadius(16)
        shadow.setOffset(0, 4)
        shadow.setColor(QColor(0, 0, 0, 100))
        menu.setGraphicsEffect(shadow)

        copy_action = QAction("复制", menu)
        copy_action.triggered.connect(self._copy)
        menu.addAction(copy_action)

        save_action = QAction("保存", menu)
        save_action.triggered.connect(self._save)
        menu.addAction(save_action)

        menu.addSeparator()

        close_action = QAction("关闭", menu)
        close_action.triggered.connect(self.close)
        menu.addAction(close_action)

        menu.exec(event.globalPos())

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return
        self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._drag_offset is None:
            return
        self.move(event.globalPosition().toPoint() - self._drag_offset)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = None

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.close()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def wheelEvent(self, event: QWheelEvent) -> None:
        delta = event.angleDelta().y()
        if delta == 0:
            return
        center = self.frameGeometry().center()
        if delta > 0:
            self._scale_factor *= 1.1
        else:
            self._scale_factor *= 0.9
        self._scale_factor = max(0.2, min(4.0, self._scale_factor))
        self._apply_scale(center)

    def _apply_scale(self, center: QPoint | None = None) -> None:
        size = QSize(
            max(1, int(round(self._original_pixmap.width() * self._scale_factor))),
            max(1, int(round(self._original_pixmap.height() * self._scale_factor))),
        )
        scaled = self._original_pixmap.scaled(
            size,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self._image_label.setPixmap(scaled)
        
        content_size = scaled.size()
        window_size = QSize(
            content_size.width() + self._shadow_padding * 2,
            content_size.height() + self._shadow_padding * 2,
        )
        
        self.setFixedSize(window_size)
        self._image_label.setGeometry(
            self._shadow_padding,
            self._shadow_padding,
            content_size.width(),
            content_size.height(),
        )
        
        if center is not None:
            self.move(
                center.x() - self.width() // 2,
                center.y() - self.height() // 2,
            )

    def _copy(self) -> None:
        self._capture_service.copy_to_clipboard(self._original_pixmap)

    def _save(self) -> None:
        target_path = self._capture_service.suggest_save_path(self._save_dir)
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "保存贴图",
            str(target_path),
            "PNG Files (*.png)",
        )
        if file_path:
            self._capture_service.save_pixmap(self._original_pixmap, Path(file_path))
