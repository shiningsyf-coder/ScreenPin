from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QKeyEvent
from PySide6.QtWidgets import QDialog, QGraphicsDropShadowEffect, QLabel, QPushButton, QVBoxLayout, QWidget


class HotkeyButton(QPushButton):
    def __init__(self, hotkey: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._current_hotkey = hotkey
        self.setCheckable(True)
        self.setText(hotkey.upper())
        self.setToolTip("点击后按下新的快捷键")
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_hotkey(self, hotkey: str) -> None:
        self._current_hotkey = hotkey
        if not self.isChecked():
            self.setText(hotkey.upper())

    def nextCheckState(self) -> None:
        super().nextCheckState()
        if self.isChecked():
            self.setText("请按下按键...")
        else:
            self.setText(self._current_hotkey.upper())

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if not self.isChecked():
            super().keyPressEvent(event)
            return

        key = event.key()
        modifiers = event.modifiers()

        # 忽略单纯的控制键按下
        if key in (
            Qt.Key.Key_Shift,
            Qt.Key.Key_Control,
            Qt.Key.Key_Meta,
            Qt.Key.Key_Alt,
            Qt.Key.Key_AltGr,
            Qt.Key.Key_CapsLock,
        ):
            return

        # 允许 Esc 取消
        if key == Qt.Key.Key_Escape:
            self.setChecked(False)
            self.setText(self._current_hotkey.upper())
            return

        parts = []
        if modifiers & Qt.KeyboardModifier.ControlModifier:
            parts.append("ctrl")
        if modifiers & Qt.KeyboardModifier.AltModifier:
            parts.append("alt")
        if modifiers & Qt.KeyboardModifier.ShiftModifier:
            parts.append("shift")

        key_str = ""
        if Qt.Key.Key_A <= key <= Qt.Key.Key_Z:
            key_str = chr(key).lower()
        elif Qt.Key.Key_0 <= key <= Qt.Key.Key_9:
            key_str = chr(key)
        elif Qt.Key.Key_F1 <= key <= Qt.Key.Key_F12:
            key_str = f"f{key - Qt.Key.Key_F1 + 1}"

        if key_str:
            parts.append(key_str)
            new_hotkey = "+".join(parts)
            self.setChecked(False)
            self.setText(new_hotkey.upper())
            
            # 触发父级的设置逻辑
            parent_dialog = self.window()
            if isinstance(parent_dialog, ControlPanelDialog):
                parent_dialog.request_hotkey_change(new_hotkey)


class ControlPanelDialog(QDialog):
    def __init__(
        self,
        on_capture: Callable[[], None],
        on_hotkey_settings: Callable[[str], None],
        on_exit: Callable[[], None],
    ) -> None:
        super().__init__(None)
        self._on_capture = on_capture
        self._on_hotkey_settings = on_hotkey_settings
        self._on_exit = on_exit

        self.setWindowTitle("ScreenPin")
        self.setWindowFlags(
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedSize(320, 310)

        # 主容器，用于绘制白底、圆角和承载阴影
        self._container = QWidget(self)
        self._container.setGeometry(20, 20, 280, 270)
        self._container.setStyleSheet(
            """
            QWidget {
                background: white;
                border-radius: 12px;
            }
            QLabel#title {
                color: #1f2937;
                font-size: 22px;
                font-weight: bold;
            }
            QLabel#subtitle {
                color: #6b7280;
                font-size: 13px;
            }
            QLabel#label {
                color: #374151;
                font-size: 14px;
                font-weight: 500;
            }
            QPushButton#primaryButton {
                color: white;
                background: #2563eb;
                border: none;
                border-radius: 8px;
                font-size: 14px;
                font-weight: bold;
                min-height: 40px;
            }
            QPushButton#primaryButton:hover {
                background: #1d4ed8;
            }
            QPushButton#primaryButton:pressed {
                background: #1e40af;
            }
            QPushButton#dangerButton {
                color: #dc2626;
                background: #fef2f2;
                border: none;
                border-radius: 8px;
                font-size: 14px;
                font-weight: 500;
                min-height: 40px;
            }
            QPushButton#dangerButton:hover {
                background: #fee2e2;
            }
            QPushButton#dangerButton:pressed {
                background: #fecaca;
            }
            QPushButton#hotkeyButton {
                color: #2563eb;
                background: #eff6ff;
                border: 1px solid #bfdbfe;
                border-radius: 8px;
                font-size: 13px;
                font-weight: bold;
                min-height: 36px;
                padding: 0 16px;
            }
            QPushButton#hotkeyButton:hover {
                background: #dbeafe;
            }
            QPushButton#hotkeyButton:checked {
                background: #bfdbfe;
                color: #1d4ed8;
            }
            """
        )

        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(25)
        shadow.setColor(QColor(0, 0, 0, 40))
        shadow.setOffset(0, 6)
        self._container.setGraphicsEffect(shadow)

        layout = QVBoxLayout(self._container)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)

        title_layout = QVBoxLayout()
        title_layout.setSpacing(4)
        title = QLabel("ScreenPin")
        title.setObjectName("title")
        title_layout.addWidget(title, alignment=Qt.AlignmentFlag.AlignCenter)
        
        subtitle = QLabel("轻量级截图与贴图工具")
        subtitle.setObjectName("subtitle")
        title_layout.addWidget(subtitle, alignment=Qt.AlignmentFlag.AlignCenter)
        layout.addLayout(title_layout)

        layout.addSpacing(4)

        # 快捷键设置区
        hotkey_layout = QVBoxLayout()
        hotkey_layout.setSpacing(8)
        hotkey_label = QLabel("截图快捷键")
        hotkey_label.setObjectName("label")
        hotkey_layout.addWidget(hotkey_label, alignment=Qt.AlignmentFlag.AlignCenter)
        
        self._hotkey_btn = HotkeyButton("ctrl+alt+a")
        self._hotkey_btn.setObjectName("hotkeyButton")
        hotkey_layout.addWidget(self._hotkey_btn, alignment=Qt.AlignmentFlag.AlignCenter)
        layout.addLayout(hotkey_layout)

        layout.addStretch()

        # 底部按钮区 (垂直布局)
        btn_layout = QVBoxLayout()
        btn_layout.setSpacing(10)
        
        capture_btn = QPushButton("开始截图")
        capture_btn.setObjectName("primaryButton")
        capture_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        capture_btn.clicked.connect(self._capture)
        btn_layout.addWidget(capture_btn)
        
        exit_btn = QPushButton("退出应用")
        exit_btn.setObjectName("dangerButton")
        exit_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        exit_btn.clicked.connect(self._exit_app)
        btn_layout.addWidget(exit_btn)
        
        layout.addLayout(btn_layout)

    def request_hotkey_change(self, new_hotkey: str) -> None:
        self._on_hotkey_settings(new_hotkey)

    def set_hotkey(self, hotkey: str) -> None:
        self._hotkey_btn.set_hotkey(hotkey)

    def _capture(self) -> None:
        self.hide()
        self._on_capture()

    def _exit_app(self) -> None:
        self.hide()
        self._on_exit()

