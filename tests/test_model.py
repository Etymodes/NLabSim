from __future__ import annotations

import unittest
import math
from pathlib import Path
import tempfile

from nlabsim.model import (
    add_record,
    default_state,
    find_project,
    merge_missing_catalog_projects,
    metric_series,
    ordered_records,
    parameter_scatter_series,
    update_parameter,
    validate_state,
)
from nlabsim.simulations import run_project
from nlabsim.scientific_artifacts import hash_path
from nlabsim.storage import JsonStore


class ModelTests(unittest.TestCase):
    def test_default_state_contains_complete_abcd_catalog(self) -> None:
        self.assertEqual(len(default_state()["projects"]), 52)

    def test_default_state_is_valid(self) -> None:
        self.assertEqual(validate_state(default_state())["schema_version"], 1)

    def test_microbubble_records_are_chronological(self) -> None:
        project = find_project(default_state(), "microbubble-dual-frequency")
        self.assertEqual([record["title"] for record in ordered_records(project)], [
            "双泡 2 高频周期冒烟测试",
            "20 高频周期三档收敛验收",
        ])

    def test_metric_series_uses_record_order(self) -> None:
        project = find_project(default_state(), "microbubble-dual-frequency")
        self.assertEqual([point[1] for point in metric_series(project, "相互作用信号")], [
            0.761270114,
            10.7716616431,
        ])

    def test_update_parameter_changes_existing_value(self) -> None:
        state = default_state()
        update_parameter(state, "microbubble-dual-frequency", "D", "45", "μm")
        project = find_project(state, "microbubble-dual-frequency")
        self.assertEqual(next(item for item in project["parameters"] if item["name"] == "D")["value"], "45")

    def test_add_record_rejects_blank_title(self) -> None:
        with self.assertRaises(ValueError):
            add_record(default_state(), "kwave-1-4-1", "  ", "记录", "")

    def test_merge_catalog_is_idempotent_and_preserves_existing_data(self) -> None:
        state = default_state()
        legacy = {"schema_version": 1, "projects": [state["projects"][0]]}
        legacy["projects"][0]["parameters"][0]["value"] = "99"
        first = merge_missing_catalog_projects(legacy)
        second = merge_missing_catalog_projects(first)
        self.assertEqual(first, second)
        self.assertEqual(len(first["projects"]), 52)
        self.assertEqual(first["projects"][0]["parameters"][0]["value"], "99")

    def test_merge_refreshes_catalog_fields_and_only_adds_missing_parameters(self) -> None:
        state = default_state()
        project = find_project(state, "microbubble-dual-frequency")
        project["name"] = "旧名称"
        project["source_path"] = "D:\\custom"
        preserved_record_ids = [record["id"] for record in project["records"]]
        project["parameters"] = project["parameters"][:-1]
        merged = merge_missing_catalog_projects(state)
        refreshed = find_project(merged, "microbubble-dual-frequency")
        self.assertEqual(refreshed["name"], "多微泡双频耦合动力学")
        self.assertEqual(refreshed["source_path"], "D:\\custom")
        self.assertIn("D", {parameter["name"] for parameter in refreshed["parameters"]})
        self.assertEqual([record["id"] for record in refreshed["records"]], preserved_record_ids)

    def test_add_record_accepts_finite_simulation_metrics(self) -> None:
        state = default_state()
        record = add_record(
            state,
            "a10-ti-envelope",
            "run",
            "PASS",
            "ok",
            [{"name": "beat", "value": 10.0, "unit": "Hz"}],
        )
        self.assertEqual(record["metrics"][0]["value"], 10.0)
        self.assertTrue(record["parameters"])
        self.assertEqual(record["parameters"][0].keys(), {"name", "value", "unit"})

    def test_add_record_persists_complete_interpreted_run(self) -> None:
        state = default_state()
        project = find_project(state, "a01-synthetic-eeg")
        result = run_project(project)
        record = add_record(
            state,
            project["id"],
            result["title"],
            result["status"],
            result["notes"],
            result["metrics"],
            result["plots"],
            result["analysis"],
            result["steps"],
            result["provenance"],
        )
        validate_state(state)
        self.assertEqual(record["analysis"], result["analysis"])
        self.assertEqual(record["steps"], result["steps"])
        self.assertEqual(record["provenance"], result["provenance"])

    def test_artifact_record_validates_and_round_trips(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "input_raw.fif"
            output = root / "raw-stacked.png"
            source.write_bytes(b"temporary M/EEG source")
            output.write_bytes(b"\x89PNG\r\n\x1a\nscientific artifact")
            artifact = {
                "id": "raw-stacked",
                "step_id": "inspect-raw",
                "kind": "raw_stacked",
                "title": "EEG 多通道堆叠图",
                "path": str(output),
                "sha256": hash_path(output),
                "mime_type": "image/png",
                "analysis": "该图用于识别坏道、共同伪迹和异常振幅，不代替统计推断。",
                "source": {
                    "path": str(source),
                    "sha256": hash_path(source),
                    "object_type": "mne.io.Raw",
                },
                "metadata": {
                    "sfreq_hz": 1000.0,
                    "channel_counts": {"eeg": 64},
                    "bads": ["EEG 013"],
                },
            }
            state = default_state()
            record = add_record(
                state,
                "a02-eeg-state-analysis",
                "M/EEG artifact roundtrip",
                "PASS",
                "file-backed",
                artifacts=[artifact],
            )
            validate_state(state)
            self.assertEqual(record["artifacts"], [artifact])

            store = JsonStore(root / "data.json")
            store.save(state)
            loaded = store.load()
            loaded_project = find_project(loaded, "a02-eeg-state-analysis")
            loaded_record = next(item for item in loaded_project["records"] if item["id"] == record["id"])
            self.assertEqual(loaded_record["artifacts"], [artifact])

    def test_parameter_scatter_uses_record_parameter_snapshot(self) -> None:
        state = default_state()
        project_id = "a10-ti-envelope"
        add_record(
            state,
            project_id,
            "first",
            "PASS",
            "",
            [{"name": "最大包络", "value": 1.5, "unit": "V/m"}],
        )
        update_parameter(state, project_id, "field_1", "1.2", "V/m")
        add_record(
            state,
            project_id,
            "second",
            "PASS",
            "",
            [{"name": "最大包络", "value": 1.9, "unit": "V/m"}],
        )
        points = parameter_scatter_series(
            find_project(state, project_id), "field_1", "最大包络", "V/m"
        )
        self.assertEqual([(point[1], point[2]) for point in points], [(0.8, 1.5), (1.2, 1.9)])

    def test_validation_rejects_nonfinite_or_boolean_metrics(self) -> None:
        for value in (math.inf, math.nan, True):
            state = default_state()
            project = find_project(state, "microbubble-dual-frequency")
            project["records"][0]["metrics"][0]["value"] = value
            with self.assertRaises(ValueError):
                validate_state(state)

    def test_validation_rejects_duplicate_parameter_names(self) -> None:
        state = default_state()
        project = find_project(state, "a10-ti-envelope")
        project["parameters"].append(dict(project["parameters"][0]))
        with self.assertRaises(ValueError):
            validate_state(state)

    def test_metric_series_separates_same_name_with_different_units(self) -> None:
        state = default_state()
        project = find_project(state, "a10-ti-envelope")
        add_record(state, project["id"], "v", "PASS", "", [{"name": "幅值", "value": 1.0, "unit": "V"}])
        add_record(state, project["id"], "mv", "PASS", "", [{"name": "幅值", "value": 2.0, "unit": "mV"}])
        self.assertEqual(len(metric_series(project, "幅值", "V")), 1)
        self.assertEqual(len(metric_series(project, "幅值", "mV")), 1)


if __name__ == "__main__":
    unittest.main()
