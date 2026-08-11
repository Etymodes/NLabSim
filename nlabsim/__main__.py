from __future__ import annotations

import sys


def main() -> int:
    try:
        from PySide6.QtGui import QIcon
        from PySide6.QtWidgets import QApplication, QMessageBox
    except ImportError:
        print(
            "NLabSim 需要 PySide6。请先运行：python -m pip install -e .",
            file=sys.stderr,
        )
        return 2

    from .resources import icon_path
    from .storage import JsonStore
    from .ui import MainWindow

    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Etymodes.NLabSim")
        except (AttributeError, OSError):
            pass
    app = QApplication(sys.argv)
    app.setApplicationName("NLabSim")
    app.setOrganizationName("Etymodes")
    icon = QIcon(str(icon_path()))
    if not icon.isNull():
        app.setWindowIcon(icon)
    store = JsonStore()
    try:
        state = store.load()
    except (OSError, ValueError) as error:
        QMessageBox.critical(
            None,
            "NLabSim 数据无法加载",
            f"{error}\n\n原数据文件未改写，请检查或从备份恢复。",
        )
        return 3
    window = MainWindow(store, state)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
