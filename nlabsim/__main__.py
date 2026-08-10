from __future__ import annotations

import sys


def main() -> int:
    try:
        from PySide6.QtWidgets import QApplication
    except ImportError:
        print(
            "NLabSim 需要 PySide6。请先运行：python -m pip install -e .",
            file=sys.stderr,
        )
        return 2

    from .storage import JsonStore
    from .ui import MainWindow

    app = QApplication(sys.argv)
    app.setApplicationName("NLabSim")
    app.setOrganizationName("Etymodes")
    window = MainWindow(JsonStore())
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())

