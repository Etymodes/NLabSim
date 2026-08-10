from __future__ import annotations

import json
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
            state["projects"][0]["status"] = "已修改"
            store.save(state)
            self.assertEqual(store.load()["projects"][0]["status"], "已修改")

    def test_corrupt_file_is_backed_up_and_recovered(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "data.json"
            path.write_text("{broken", encoding="utf-8")
            state = JsonStore(path).load()
            self.assertEqual(state["schema_version"], 1)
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


if __name__ == "__main__":
    unittest.main()

