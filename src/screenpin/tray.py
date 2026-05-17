from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QColor, QCursor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon, QWidget


def _create_tray_icon() -> QIcon:
    pixmap = QPixmap(32, 32)
    pixmap.fill(QColor(0, 0, 0, 0))

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#2d8cff"))
    painter.drawRoundedRect(2, 2, 28, 28, 8, 8)

    pen = QPen(QColor("white"), 2.2)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(QColor("white"))
    painter.drawRoundedRect(8, 7, 16, 12, 2, 2)
    painter.drawLine(11, 23, 21, 23)
    painter.drawLine(16, 19, 16, 26)
    painter.end()

    return QIcon(pixmap)


class TrayController:
    def __init__(
        self,
        on_capture: Callable[[], None],
        on_open_panel: Callable[[], None],
        on_exit: Callable[[], None],
    ) -> None:
        self._tray = QSystemTrayIcon(_create_tray_icon())
        
        # 为了防止菜单失去焦点无法关闭，保留这个隐藏父窗口
        self._menu_parent = QWidget()
        self._menu_parent.setWindowFlags(Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint)
        self._menu_parent.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        
        self._menu = QMenu(self._menu_parent)
        self._on_capture = on_capture
        self._on_open_panel = on_open_panel
        self._capture_timer = QTimer()
        self._capture_timer.setSingleShot(True)
        self._capture_timer.setInterval(220)
        self._capture_timer.timeout.connect(self._on_capture)

        capture_action = QAction("截图", self._menu)
        capture_action.triggered.connect(on_capture)
        self._menu.addAction(capture_action)

        panel_action = QAction("控制面板", self._menu)
        panel_action.triggered.connect(on_open_panel)
        self._menu.addAction(panel_action)

        exit_action = QAction("退出", self._menu)
        exit_action.triggered.connect(on_exit)
        self._menu.addAction(exit_action)

        self._tray.setToolTip("ScreenPin")
        
        # 恢复使用原生的 setContextMenu
        self._tray.setContextMenu(self._menu)
        
        # 监听菜单显示前，强制激活一下父窗口以获取焦点
        self._menu.aboutToShow.connect(self._on_menu_show)
        self._menu.aboutToHide.connect(self._menu_parent.hide)
        
        self._tray.activated.connect(self._handle_activation)

    def _on_menu_show(self) -> None:
        self._menu_parent.setGeometry(QCursor.pos().x(), QCursor.pos().y(), 1, 1)
        self._menu_parent.show()
        self._menu_parent.activateWindow()

    def show(self) -> None:
        self._tray.show()

    def show_message(self, title: str, message: str, msecs: int = 3000) -> None:
        self._tray.showMessage(title, message, QSystemTrayIcon.MessageIcon.Information, msecs)

    def _handle_activation(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self._capture_timer.start()
        elif reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self._capture_timer.stop()
            self._on_open_panel()
