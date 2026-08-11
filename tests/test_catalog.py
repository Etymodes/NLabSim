from __future__ import annotations

from collections import Counter
import unittest

from nlabsim.catalog import CATALOG, catalog_project_ids, project_metadata
from nlabsim.simulations import RUNNERS


class CatalogTests(unittest.TestCase):
    def test_catalog_ids_are_unique_and_group_counts_are_complete(self) -> None:
        ids = catalog_project_ids()
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(Counter(entry["group"] for entry in CATALOG), {"A": 13, "B": 17, "C": 10, "D": 12})

    def test_every_entry_has_execution_boundary_and_evidence(self) -> None:
        for entry in CATALOG:
            self.assertIn(entry["run_mode"], {"builtin", "external", "environment", "planned"})
            self.assertTrue(entry["fidelity"])
            self.assertTrue(entry["inputs"])
            self.assertTrue(entry["outputs"])
            self.assertTrue(entry["requirements"])
            self.assertTrue(entry["evidence"].startswith("https://"))
            self.assertTrue(entry["evidence_level"])
            self.assertTrue(all(url.startswith("https://") for url in entry["additional_evidence"]))

    def test_builtin_runner_mapping_is_bijective(self) -> None:
        configured = set()
        for entry in CATALOG:
            runner = entry["runner"]
            self.assertEqual(entry["run_mode"] == "builtin", bool(runner))
            if runner:
                self.assertIn(runner, RUNNERS)
                configured.add(runner)
        self.assertEqual(configured, set(RUNNERS))

    def test_proteus_is_ceus_and_keeps_kwave_13_isolation(self) -> None:
        project = next(entry for entry in CATALOG if entry["project"]["id"] == "proteus-kwave-1-3")
        self.assertIn("造影超声", project["project"]["name"])
        self.assertIn("k-Wave 1.3", project["requirements"])
        self.assertIn("不得替换为 1.4.1", project["requirements"])

    def test_unverified_magnetothermal_direction_is_not_catalogued(self) -> None:
        searchable_fields = (
            entry["project"][field]
            for entry in CATALOG
            for field in ("id", "name", "engine", "summary")
        )
        text = " ".join(searchable_fields).lower()
        self.assertNotIn("magnetothermal", text)
        self.assertNotIn("磁热", text)
        acousto_magnetic = next(entry for entry in CATALOG if entry["code"] == "D11")
        self.assertIn("磁热明确排除", acousto_magnetic["fidelity"])

    def test_meeg_scope_uses_existing_ids_and_official_mne_evidence(self) -> None:
        projects = {entry["code"]: entry for entry in CATALOG}
        self.assertEqual(len(projects), 52)
        for code in ("A01", "A02", "A03", "A04"):
            entry = projects[code]
            urls = [entry["evidence"], *entry["additional_evidence"]]
            with self.subTest(code=code):
                self.assertTrue(all(url.startswith("https://mne.tools/") for url in urls))
        self.assertIn("EEG / MEG", projects["A02"]["project"]["name"])
        self.assertIn("EEG / MEG", projects["A04"]["project"]["name"])

    def test_unknown_project_is_safe_external_metadata(self) -> None:
        metadata = project_metadata("user-project")
        self.assertEqual(metadata["group"], "未分类")
        self.assertFalse(metadata["runner"])


if __name__ == "__main__":
    unittest.main()
