from __future__ import annotations

import json
from copy import deepcopy
import tempfile
import unittest
from pathlib import Path

from nlabsim.model import default_state
from nlabsim.storage import JsonStore


class StorageTests(unittest.TestCase):
    def test_save_and_load_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            store = JsonStore(Path(directory) / "data.json")
            state = default_state()
            state["projects"][0]["parameters"][0]["value"] = "5"
            store.save(state)
            self.assertEqual(store.load()["projects"][0]["parameters"][0]["value"], "5")

    def test_corrupt_file_is_backed_up_and_recovered(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "data.json"
            path.write_text("{broken", encoding="utf-8")
            state = JsonStore(path).load()
            self.assertEqual(state["schema_version"], 1)
            self.assertEqual(len(state["projects"]), 52)
            self.assertEqual(len(list(path.parent.glob("data.corrupt-*.json"))), 1)

    def test_import_validates_before_replacing_data(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            store = JsonStore(root / "data.json")
            store.save(default_state())
            invalid = root / "invalid.json"
            invalid.write_text(json.dumps({"schema_version": 99, "projects": []}), encoding="utf-8")
            with self.assertRaises(ValueError):
                store.import_from(invalid)
            self.assertEqual(store.load()["schema_version"], 1)

    def test_load_legacy_catalog_adds_missing_projects_without_overwrite(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "data.json"
            project = deepcopy(default_state()["projects"][-12])
            project["parameters"][0]["value"] = "4.25"
            legacy = {"schema_version": 1, "projects": [project]}
            path.write_text(json.dumps(legacy, ensure_ascii=False), encoding="utf-8")
            state = JsonStore(path).load()
            self.assertEqual(len(state["projects"]), 52)
            self.assertEqual(state["projects"][0]["parameters"][0]["value"], "4.25")
            persisted = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(len(persisted["projects"]), 52)

    def test_import_legacy_catalog_adds_missing_projects(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            store = JsonStore(root / "data.json")
            legacy = {"schema_version": 1, "projects": [deepcopy(default_state()["projects"][0])]}
            source = root / "legacy.json"
            source.write_text(json.dumps(legacy, ensure_ascii=False), encoding="utf-8")
            imported = store.import_from(source)
            self.assertEqual(len(imported["projects"]), 52)

    def test_successful_import_preserves_before_import_backup(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            store = JsonStore(root / "data.json")
            current = default_state()
            current["projects"][0]["records"].append({
                "id": "only-before-import", "created_at": "2026-08-10T00:00:00+00:00",
                "title": "旧记录", "status": "PASS", "notes": "必须备份", "metrics": [],
            })
            store.save(current)
            source = root / "import.json"
            source.write_text(json.dumps(default_state(), ensure_ascii=False), encoding="utf-8")
            store.import_from(source)
            backups = list(root.glob("data.before-import-*.json"))
            self.assertEqual(len(backups), 1)
            backed_up = json.loads(backups[0].read_text(encoding="utf-8"))
            self.assertEqual(backed_up["projects"][0]["records"][0]["id"], "only-before-import")

    def test_unsupported_schema_does_not_rewrite_or_mark_corrupt(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "data.json"
            original = '{"schema_version": 2, "projects": []}\n'
            path.write_text(original, encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "原文件未改写"):
                JsonStore(path).load()
            self.assertEqual(path.read_text(encoding="utf-8"), original)
            self.assertFalse(list(path.parent.glob("data.corrupt-*.json")))


if __name__ == "__main__":
    unittest.main()
