from __future__ import annotations

try:
    from .app import ScreenPinApp
except ImportError:  # Support frozen/top-level execution.
    from screenpin.app import ScreenPinApp


def main() -> int:
    app = ScreenPinApp()
    return app.start()


if __name__ == "__main__":
    raise SystemExit(main())
