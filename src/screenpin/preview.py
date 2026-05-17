from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)


class PreviewDialog(QDialog):
    def __init__(
        self,
        pixmap: QPixmap,
        on_copy: Callable[[], None],
        on_save: Callable[[], None],
        on_pin: Callable[[], None],
    ) -> None:
        super().__init__(None)
        self._pixmap = pixmap
        self._on_copy = on_copy
        self._on_save = on_save
        self._on_pin = on_pin

        self.setWindowTitle("截图预览")
        self.setModal(True)
        self.resize(720, 480)

        self._image_label = QLabel()
        self._image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._image_label.setMinimumSize(400, 240)

        copy_button = QPushButton("复制")
        copy_button.clicked.connect(self._copy_and_close)

        save_button = QPushButton("保存")
        save_button.clicked.connect(self._save_only)

        pin_button = QPushButton("贴图")
        pin_button.clicked.connect(self._pin_and_close)

        close_button = QPushButton("关闭")
        close_button.clicked.connect(self.reject)

        button_layout = QHBoxLayout()
        button_layout.addWidget(copy_button)
        button_layout.addWidget(save_button)
        button_layout.addWidget(pin_button)
        button_layout.addStretch()
        button_layout.addWidget(close_button)

        layout = QVBoxLayout(self)
        layout.addWidget(self._image_label, stretch=1)
        layout.addLayout(button_layout)

        self._refresh_preview()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._refresh_preview()

    def _refresh_preview(self) -> None:
        scaled = self._pixmap.scaled(
            self._image_label.size(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self._image_label.setPixmap(scaled)

    def _copy_and_close(self) -> None:
        self._on_copy()
        self.accept()

    def _save_only(self) -> None:
        self._on_save()

    def _pin_and_close(self) -> None:
        self._on_pin()
        self.accept()
