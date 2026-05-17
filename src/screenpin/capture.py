from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from mss import mss
from PySide6.QtCore import QRect
from PySide6.QtGui import QGuiApplication, QImage, QPixmap


@dataclass(slots=True)
class DesktopSnapshot:
    pixmap: QPixmap
    geometry: QRect


@dataclass(slots=True)
class CaptureResult:
    pixmap: QPixmap
    rect: QRect
    saved_path: Path | None = None


class CaptureService:
    def capture_desktop(self) -> DesktopSnapshot:
        with mss() as sct:
            monitor = sct.monitors[0]
            screenshot = sct.grab(monitor)

        image = QImage(
            screenshot.rgb,
            screenshot.width,
            screenshot.height,
            QImage.Format.Format_RGB888,
        ).copy()
        pixmap = QPixmap.fromImage(image)
        geometry = QRect(
            monitor["left"],
            monitor["top"],
            monitor["width"],
            monitor["height"],
        )
        return DesktopSnapshot(pixmap=pixmap, geometry=geometry)

    def capture_region(
        self,
        snapshot: DesktopSnapshot,
        rect: QRect,
    ) -> CaptureResult:
        local_rect = QRect(
            rect.left() - snapshot.geometry.left(),
            rect.top() - snapshot.geometry.top(),
            rect.width(),
            rect.height(),
        ).intersected(snapshot.pixmap.rect())
        pixmap = snapshot.pixmap.copy(local_rect)
        return CaptureResult(pixmap=pixmap, rect=rect)

    def copy_to_clipboard(self, pixmap: QPixmap) -> None:
        clipboard = QGuiApplication.clipboard()
        clipboard.setPixmap(pixmap)

    def suggest_save_path(self, directory: Path) -> Path:
        directory.mkdir(parents=True, exist_ok=True)
        filename = datetime.now().strftime("capture_%Y%m%d_%H%M%S.png")
        return directory / filename

    def save_pixmap(self, pixmap: QPixmap, path: Path) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        if not pixmap.save(str(path), "PNG"):
            raise RuntimeError(f"无法保存图片到: {path}")
        return path
