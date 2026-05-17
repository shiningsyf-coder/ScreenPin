from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication, QFileDialog, QInputDialog, QMessageBox

from .capture import CaptureService
from .config import ConfigManager
from .control_panel import ControlPanelDialog
from .editor import EditorDialog
from .hotkey import HotkeyManager
from .overlay import SnipOverlay
from .pin_window import PinWindow
from .tray import TrayController


class ScreenPinApp:
    def __init__(self) -> None:
        self.qt_app = QApplication(sys.argv)
        self.qt_app.setQuitOnLastWindowClosed(False)

        self.base_dir = Path.cwd()
        self.config_manager = ConfigManager(self.base_dir / "data" / "config.json")
        self.config = self.config_manager.load()

        self.capture_service = CaptureService()
        self.hotkey_manager = HotkeyManager()
        self.overlay: SnipOverlay | None = None
        self.pin_windows: list[PinWindow] = []
        self.control_panel = ControlPanelDialog(
            on_capture=self.start_capture,
            on_hotkey_settings=self.open_hotkey_settings,
            on_exit=self.exit_app,
        )
        self.control_panel.set_hotkey(self.config.hotkey)
        self.tray = TrayController(
            on_capture=self.start_capture,
            on_open_panel=self.open_control_panel,
            on_exit=self.exit_app,
        )

    def start(self) -> int:
        self.tray.show()
        if not self.hotkey_manager.register(self.config.hotkey, self.start_capture):
            QMessageBox.warning(
                None,
                "快捷键注册失败",
                f"全局快捷键注册失败：{self.config.hotkey}\n请检查是否与其他软件冲突。",
            )
        else:
            self.tray.show_message("ScreenPin 已启动", f"当前截图快捷键: {self.config.hotkey.upper()}")
        return self.qt_app.exec()

    def start_capture(self) -> None:
        if self.overlay is not None and self.overlay.isVisible():
            return

        try:
            snapshot = self.capture_service.capture_desktop()
        except Exception as exc:  # pragma: no cover - GUI fallback path
            QMessageBox.critical(None, "截图失败", str(exc))
            return

        self.overlay = SnipOverlay(snapshot)
        self.overlay.selection_finished.connect(
            lambda rect: self._handle_selection(snapshot, rect)
        )
        self.overlay.cancelled.connect(self._clear_overlay)
        self.overlay.destroyed.connect(lambda *_: self._clear_overlay())
        self.overlay.show_overlay()

    def _handle_selection(self, snapshot, rect) -> None:
        self._clear_overlay()
        result = self.capture_service.capture_region(snapshot, rect)
        if result.pixmap.isNull():
            QMessageBox.warning(None, "截图失败", "选区为空，未能生成截图。")
            return

        editor = EditorDialog(
            pixmap=result.pixmap,
            on_copy=self.capture_service.copy_to_clipboard,
            on_save=self._save_pixmap,
            on_pin=lambda pixmap, capture_rect=result.rect: self._open_pin_window(
                pixmap,
                capture_rect,
            ),
        )
        editor.set_capture_rect(result.rect)
        editor.exec()

    def _save_pixmap(self, pixmap) -> None:
        default_path = self.capture_service.suggest_save_path(self._save_dir())
        file_path, _ = QFileDialog.getSaveFileName(
            None,
            "保存截图",
            str(default_path),
            "PNG Files (*.png)",
        )
        if not file_path:
            return

        try:
            self.capture_service.save_pixmap(pixmap, Path(file_path))
        except Exception as exc:  # pragma: no cover - GUI fallback path
            QMessageBox.critical(None, "保存失败", str(exc))

    def _open_pin_window(self, pixmap, capture_rect=None) -> None:
        pin_window = PinWindow(
            pixmap=pixmap,
            capture_service=self.capture_service,
            save_dir=self._save_dir(),
        )
        pin_window.setWindowOpacity(self.config.default_opacity)
        if capture_rect is not None:
            pin_window.move(capture_rect.topLeft())
        else:
            pin_window.move(120, 120)
        pin_window.show()
        pin_window.destroyed.connect(lambda *_: self._remove_pin_window(pin_window))
        self.pin_windows.append(pin_window)

    def _remove_pin_window(self, target: PinWindow) -> None:
        self.pin_windows = [window for window in self.pin_windows if window is not target]

    def _clear_overlay(self) -> None:
        self.overlay = None

    def _save_dir(self) -> Path:
        save_dir = Path(self.config.save_dir)
        if save_dir.is_absolute():
            return save_dir
        return self.base_dir / save_dir

    def open_control_panel(self) -> None:
        self.control_panel.show()
        self.control_panel.raise_()
        self.control_panel.activateWindow()

    def open_hotkey_settings(self, new_hotkey: str) -> None:
        candidate = new_hotkey.strip().lower().replace(" ", "")
        if not candidate:
            QMessageBox.warning(None, "设置失败", "快捷键不能为空。")
            return

        previous_hotkey = self.config.hotkey
        if candidate == previous_hotkey:
            return

        if not self.hotkey_manager.register(candidate, self.start_capture):
            self.hotkey_manager.register(previous_hotkey, self.start_capture)
            QMessageBox.warning(
                None,
                "设置失败",
                f"无法注册快捷键：{candidate}\n请检查格式是否正确，或是否与其他软件冲突。",
            )
            self.control_panel.set_hotkey(previous_hotkey)
            return

        self.config.hotkey = candidate
        self.config_manager.save(self.config)
        self.control_panel.set_hotkey(candidate)
        self.tray.show_message("设置成功", f"截图快捷键已更新为：{candidate.upper()}")

    def exit_app(self) -> None:
        self.hotkey_manager.unregister()
        for window in list(self.pin_windows):
            window.close()
        self.qt_app.quit()
