from __future__ import annotations

import os
import tempfile
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtWidgets import QApplication

from nlabsim.storage import JsonStore
from nlabsim.ui import MainWindow


def main() -> None:
    with tempfile.TemporaryDirectory() as directory:
        app = QApplication([])
        window = MainWindow(JsonStore(Path(directory) / "data.json"))
        assert window.windowTitle().startswith("NLabSim")
        app.processEvents()
        window.close()
    print("QT_SMOKE=PASS")


if __name__ == "__main__":
    main()
