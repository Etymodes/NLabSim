from __future__ import annotations

import unittest

from nlabsim.catalog import CATALOG, project_metadata
from nlabsim.experiment_specs import (
    EXPERIMENT_SPECS,
    experiment_spec,
    validate_parameter_value,
)
from nlabsim.experiment_workflows import EXPERIMENT_WORKFLOWS, experiment_workflow


EXPECTED_CODES = tuple(
    [f"A{index:02d}" for index in range(1, 14)]
    + [f"B{index:02d}" for index in range(1, 18)]
    + [f"C{index:02d}" for index in range(1, 11)]
    + [f"D{index:02d}" for index in range(1, 13)]
)


class ExperimentMetadataTests(unittest.TestCase):
    def test_exact_catalog_coverage_and_metadata_totals(self) -> None:
        self.assertEqual(tuple(entry["code"] for entry in CATALOG), EXPECTED_CODES)
        self.assertEqual(tuple(EXPERIMENT_SPECS), EXPECTED_CODES)
        self.assertEqual(tuple(EXPERIMENT_WORKFLOWS), EXPECTED_CODES)
        self.assertEqual(sum(len(item["parameters"]) for item in EXPERIMENT_SPECS.values()), 518)
        self.assertEqual(sum(len(item["visualizations"]) for item in EXPERIMENT_SPECS.values()), 68)
        self.assertEqual(sum(len(steps) for steps in EXPERIMENT_WORKFLOWS.values()), 208)

    def test_every_parameter_default_is_valid_by_itself(self) -> None:
        for code in EXPECTED_CODES:
            for spec in experiment_spec(code)["parameters"]:
                with self.subTest(code=code, parameter=spec["name"]):
                    self.assertEqual(
                        validate_parameter_value(spec, spec["default"]),
                        spec["default"].strip(),
                    )

    def test_persisted_parameters_are_minimal_and_match_specs(self) -> None:
        for entry in CATALOG:
            expected = [
                {"name": spec["name"], "value": spec["value"], "unit": spec["unit"]}
                for spec in entry["parameter_specs"]
            ]
            persisted = entry["project"]["parameters"]
            with self.subTest(code=entry["code"]):
                self.assertTrue(all(set(parameter) == {"name", "value", "unit"} for parameter in persisted))
                self.assertEqual(persisted, expected)

    def test_workflows_are_complete_nonempty_and_deep_copied(self) -> None:
        for code in EXPECTED_CODES:
            first = experiment_workflow(code)
            second = experiment_workflow(code)
            with self.subTest(code=code):
                self.assertGreaterEqual(len(first), 4)
                self.assertLessEqual(len(first), 7)
                self.assertTrue(all(step["analysis"].strip() for step in first))
                self.assertIsNot(first, second)
                self.assertIsNot(first[0], second[0])
                original_analysis = second[0]["analysis"]
                first[0]["analysis"] = "已修改"
                self.assertEqual(second[0]["analysis"], original_analysis)
                self.assertEqual(EXPERIMENT_WORKFLOWS[code][0]["analysis"], original_analysis)

    def test_unknown_project_metadata_has_safe_empty_details(self) -> None:
        metadata = project_metadata("not-in-catalog")
        self.assertEqual(metadata["parameter_specs"], [])
        self.assertEqual(metadata["visualizations"], [])
        self.assertEqual(metadata["workflow"], [])
        self.assertEqual(metadata["runner"], "")


if __name__ == "__main__":
    unittest.main()
