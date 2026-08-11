from __future__ import annotations

import sys


def main() -> int:
    try:
        from PySide6.QtWidgets import QApplication, QMessageBox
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
