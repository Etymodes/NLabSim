from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path
from typing import Any

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from nlabsim.catalog import project_metadata
from nlabsim.model import add_record, find_project, ordered_records
from nlabsim.plot_widget import PlotCanvas
from nlabsim.plots import scatter_plot
from nlabsim.resources import icon_path, logo_path
from nlabsim.scientific_artifacts import hash_path
from nlabsim.storage import JsonStore
from nlabsim.ui import MainWindow


STEP_FIELDS = {"id", "title", "principle", "inputs", "operation", "outputs", "analysis"}
PARAMETER_FIELDS = {
    "name",
    "label",
    "value",
    "default",
    "unit",
    "kind",
    "minimum",
    "maximum",
    "step",
    "choices",
    "required",
    "section",
    "description",
}


def _assert_steps(value: Any) -> list[dict[str, Any]]:
    assert isinstance(value, list) and 4 <= len(value) <= 7
    identifiers: set[str] = set()
    for step in value:
        assert isinstance(step, dict) and set(step) == STEP_FIELDS
        assert all(
            isinstance(step[field], str) and step[field].strip()
            for field in ("id", "title", "principle", "operation", "analysis")
        )
        assert step["id"] not in identifiers
        identifiers.add(step["id"])
        for field in ("inputs", "outputs"):
            assert isinstance(step[field], list) and step[field]
            assert all(isinstance(item, str) and item.strip() for item in step[field])
    return value


def _assert_export(canvas: PlotCanvas, plot: dict[str, Any], root: Path) -> None:
    canvas.set_plot(plot)
    stem = plot["kind"]
    png_path = root / f"{stem}.png"
    svg_path = root / f"{stem}.svg"
    canvas.export_png(png_path, 800, 500)
    canvas.export_svg(svg_path, 800, 500)
    assert png_path.stat().st_size > 8
    assert png_path.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
    assert svg_path.stat().st_size > 0
    assert b"<svg" in svg_path.read_bytes().lower()


def _eeg_player_payload(source_path: Path) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "dataset_id": "ds003626-smoke",
        "source": {
            "path": str(source_path),
            "object_type": "mne.Epochs",
            "sfreq_hz": 4.0,
            "n_epochs": 2,
            "n_channels": 4,
            "n_times": 5,
            "geometry_source": "MNE 测试坐标",
        },
        "trial": {
            "epoch_index": 0,
            "event_code": 0,
            "event_label": "内言语 / Inner Speech · 上 / Up",
            "condition": "内言语 / Inner Speech",
            "direction": "上 / Up",
            "session": "1",
            "events_path": "",
        },
        "times_s": [-0.5, -0.25, 0.0, 0.25, 0.5],
        "channels": [
            {"name": "Fp1", "x": -0.35, "y": 0.78, "bad": False, "scalp_zone": "左额侧头皮"},
            {"name": "Fp2", "x": 0.35, "y": 0.78, "bad": False, "scalp_zone": "右额侧头皮"},
            {"name": "O1", "x": -0.3, "y": -0.78, "bad": False, "scalp_zone": "左枕侧头皮"},
            {"name": "O2", "x": 0.3, "y": -0.78, "bad": True, "scalp_zone": "右枕侧头皮"},
        ],
        "data_uv": [
            [0.0, 4.0, 0.0, -4.0, 0.0],
            [0.0, 2.0, 0.0, -2.0, 0.0],
            [0.0, -3.0, 0.0, 3.0, 0.0],
            [0.0, -1.0, 0.0, 1.0, 0.0],
        ],
        "waveform_indices": [0, 1, 2, 3],
        "display_scale_uv": 4.0,
        "phases": [
            {"id": "concentrate", "label": "集中注视", "start_s": -0.5, "end_s": 0.0},
            {"id": "cue", "label": "方向提示", "start_s": 0.0, "end_s": 0.5},
        ],
        "provenance": ["Qt smoke payload"],
        "warnings": ["测试坐标，不作脑区解释。"],
    }


def main() -> None:
    with tempfile.TemporaryDirectory() as directory:
        temporary_root = Path(directory).resolve()
        data_path = temporary_root / "data.json"
        store = JsonStore(data_path)
        assert store.path == data_path

        app = QApplication([])
        application_icon = QIcon(str(icon_path()))
        assert logo_path().is_file() and icon_path().is_file()
        assert not application_icon.isNull()
        app.setWindowIcon(application_icon)

        window = MainWindow(store)
        window.show()
        app.processEvents()
        assert window.isVisible()
        assert window.windowTitle().startswith("NLabSim")
        assert not app.windowIcon().isNull() and not window.windowIcon().isNull()
        assert window.welcome_page.logo.pixmap() is not None
        assert not window.welcome_page.logo.pixmap().isNull()
        assert len(window.state["projects"]) == 52
        assert data_path.is_file() and data_path.parent == temporary_root

        source_path = temporary_root / "a02-input_raw.fif"
        artifact_path = temporary_root / "a02-raw-stacked.png"
        source_path.write_bytes(b"temporary M/EEG source")
        shutil.copyfile(logo_path(), artifact_path)
        a02_artifact = {
            "id": "a02-raw-stacked",
            "step_id": "inspect-raw",
            "kind": "raw_stacked",
            "title": "A02 EEG/MEG 多通道堆叠图",
            "path": str(artifact_path),
            "sha256": hash_path(artifact_path),
            "mime_type": "image/png",
            "analysis": "该图用于识别坏道、共同伪迹和异常振幅，不代替统计推断。",
            "source": {
                "path": str(source_path),
                "sha256": hash_path(source_path),
                "object_type": "mne.io.Raw",
            },
            "metadata": {
                "sfreq_hz": 1000.0,
                "channel_counts": {"eeg": 64, "mag": 102, "grad": 204},
                "bads": ["EEG 013"],
            },
        }
        a02_record = add_record(
            window.state,
            "a02-eeg-state-analysis",
            "A02 M/EEG 科学产物冒烟",
            "PASS",
            "file-backed PNG",
            artifacts=[a02_artifact],
        )
        store.save(window.state)

        window.show_projects()
        assert window.projects_page.projects.count() == 52
        for group, expected in {"A": 13, "B": 17, "C": 10, "D": 12}.items():
            index = window.projects_page.group_filter.findData(group)
            assert index >= 0
            window.projects_page.group_filter.setCurrentIndex(index)
            app.processEvents()
            assert window.projects_page.projects.count() == expected

        window.projects_page.group_filter.setCurrentIndex(0)
        for project in window.state["projects"]:
            metadata = project_metadata(project["id"])
            specs = metadata["parameter_specs"]
            assert specs and len(project["parameters"]) == len(specs)
            assert [item["name"] for item in project["parameters"]] == [
                spec["name"] for spec in specs
            ]
            window.show_project(project["id"])
            app.processEvents()

            editor = window.project_page.parameters
            assert editor.columnCount() == len(editor.HEADERS) == 7
            assert editor.rowCount() == len(specs)
            assert not editor.validate_current(strict_required=False)
            if metadata["runner"]:
                assert not editor.validate_current(strict_required=True)
            for row, spec in enumerate(specs):
                assert set(spec) == PARAMETER_FIELDS
                assert spec["description"].strip()
                assert editor.item(row, 2).text() == spec["default"]
                assert editor.item(row, 3).text() == spec["unit"]
                assert editor.item(row, 4).text()
                assert editor.item(row, 5).text() == spec["description"]
                assert editor.cellWidget(row, 1) is not None
                reset_button = editor.cellWidget(row, 6)
                assert reset_button is not None and reset_button.text() == "重置"
            editor.reset_all()
            assert not editor.validate_current(strict_required=False)

            static_steps = _assert_steps(metadata["workflow"])
            assert window.project_page.workflow.current_step_id() == static_steps[0]["id"]

        window.show_project("a02-eeg-state-analysis")
        window.resize(1280, 720)
        app.processEvents()
        assert window.project_page.meeg_button.isVisible()
        assert not window.project_page.run_button.isVisible()
        assert window.project_page.tabs.isTabVisible(window.project_page.eeg_player_tab)
        player = window.project_page.eeg_player
        assert player.workflow.current_step_id() == "source"
        player.canvas.set_payload(_eeg_player_payload(source_path))
        player.canvas.set_index(4)
        window.project_page.tabs.setCurrentIndex(window.project_page.eeg_player_tab)
        app.processEvents()
        assert player.content_scroll.widget() is player.splitter
        assert player.content_scroll.verticalScrollBar().maximum() > 0
        assert player.canvas.height() >= player.canvas.minimumHeight()
        assert player.workflow.height() >= player.workflow.minimumHeight()
        assert player.canvas.geometry().bottom() < player.workflow.geometry().top()
        player_preview = player.canvas.grab()
        player_preview_path = temporary_root / "eeg-player-smoke.png"
        assert not player_preview.isNull()
        assert player_preview.save(str(player_preview_path), "PNG")
        assert player_preview_path.stat().st_size > 8
        assert player_preview_path.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
        artifact_panel = window.project_page.visualization
        assert artifact_panel.artifact_record.count() == 1
        assert artifact_panel.artifact_record.currentData() == a02_record["id"]
        assert artifact_panel.artifact_item.count() == 1
        assert artifact_panel.artifact_item.currentData() == 0
        preview = artifact_panel.artifact_preview.pixmap()
        assert preview is not None and not preview.isNull()
        artifact_panel.artifact_verify.click()
        app.processEvents()
        assert artifact_panel.artifact_status.text() == "SHA-256 与记录一致"

        canvas = PlotCanvas()
        canvas.resize(800, 500)
        run_cases = (
            ("a01-synthetic-eeg", "line"),
            ("a03-eeg-microstates", "heatmap"),
            ("b09-network-topology", "network"),
        )
        expected_counts: dict[str, int] = {}
        rendered_kinds: set[str] = set()
        for project_id, expected_kind in run_cases:
            window.show_project(project_id)
            before = len(find_project(window.state, project_id)["records"])
            window.run_builtin_simulation()
            app.processEvents()
            project = find_project(window.state, project_id)
            assert len(project["records"]) == before + 1
            expected_counts[project_id] = before + 1
            record = ordered_records(project)[-1]
            assert isinstance(record.get("analysis"), str) and record["analysis"].strip()
            dynamic_steps = _assert_steps(record.get("steps"))
            plots = record.get("plots")
            assert isinstance(plots, list) and plots
            assert any(item["kind"] == expected_kind for item in plots)
            for plot in plots:
                _assert_export(canvas, plot, temporary_root)
                rendered_kinds.add(plot["kind"])
            assert window.project_page.visualization.process_record.count() >= 1
            assert (
                window.project_page.visualization.process_workflow.current_step_id()
                == dynamic_steps[0]["id"]
            )

        scatter = scatter_plot(
            "参数—指标散点冒烟",
            "参数",
            "指标",
            "a.u.",
            [{"name": "样例", "points": [[0.0, 1.0], [1.0, 2.0]]}],
            "仅验证散点渲染与导出；样例点不承载科学结论。",
        )
        _assert_export(canvas, scatter, temporary_root)
        rendered_kinds.add("scatter")
        assert rendered_kinds == {"line", "scatter", "bar", "heatmap", "network"}

        persisted = JsonStore(data_path).load()
        persisted_a02 = find_project(persisted, "a02-eeg-state-analysis")
        persisted_artifact_record = next(
            record for record in persisted_a02["records"] if record["id"] == a02_record["id"]
        )
        assert persisted_artifact_record["artifacts"] == [a02_artifact]
        for project_id, expected in expected_counts.items():
            persisted_project = find_project(persisted, project_id)
            assert len(persisted_project["records"]) == expected
            persisted_record = ordered_records(persisted_project)[-1]
            assert persisted_record["plots"]
            assert persisted_record["analysis"].strip()
            _assert_steps(persisted_record["steps"])

        window.close()
        app.processEvents()
    print("QT_SMOKE=PASS")


if __name__ == "__main__":
    main()
