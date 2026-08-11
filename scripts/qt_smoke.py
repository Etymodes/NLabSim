from __future__ import annotations

import os
import tempfile
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtWidgets import QApplication

from nlabsim.model import find_project
from nlabsim.storage import JsonStore
from nlabsim.ui import MainWindow


def main() -> None:
    with tempfile.TemporaryDirectory() as directory:
        data_path = Path(directory) / "data.json"
        app = QApplication([])
        window = MainWindow(JsonStore(data_path))
        assert window.windowTitle().startswith("NLabSim")
        assert len(window.state["projects"]) == 52

        window.show_projects()
        assert window.projects_page.projects.count() == 52
        for group, expected in {"A": 13, "B": 17, "C": 10, "D": 12}.items():
            index = window.projects_page.group_filter.findData(group)
            assert index >= 0
            window.projects_page.group_filter.setCurrentIndex(index)
            app.processEvents()
            assert window.projects_page.projects.count() == expected

        window.show_project("a10-ti-envelope")
        before = len(find_project(window.state, "a10-ti-envelope")["records"])
        window.run_builtin_simulation()
        after = len(find_project(window.state, "a10-ti-envelope")["records"])
        assert after == before + 1
        persisted = JsonStore(data_path).load()
        assert len(find_project(persisted, "a10-ti-envelope")["records"]) == after
        app.processEvents()
        window.close()
    print("QT_SMOKE=PASS")


if __name__ == "__main__":
    main()
