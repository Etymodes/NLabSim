from __future__ import annotations

import hashlib
import json
import unittest
from typing import Any

from nlabsim import __version__
from nlabsim.catalog import project_metadata
from nlabsim.model import default_state, find_project, update_parameter
from nlabsim.simulations import RUNNERS, run_project


STEP_FIELDS = {
    "id",
    "title",
    "principle",
    "inputs",
    "operation",
    "outputs",
    "analysis",
}
PROVENANCE_FIELDS = {"runner", "engine", "app_version", "parameter_sha256"}


def _metric(result: dict[str, Any], name: str) -> float:
    return next(metric["value"] for metric in result["metrics"] if metric["name"] == name)


def _expected_parameter_hash(project: dict[str, Any]) -> str:
    payload = [
        {key: parameter[key] for key in ("name", "value", "unit")}
        for parameter in sorted(project["parameters"], key=lambda item: item["name"])
    ]
    encoded = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


class RunInterpretationTests(unittest.TestCase):
    def test_all_default_runners_return_deterministic_interpretation_and_provenance(
        self,
    ) -> None:
        seen_runners: set[str] = set()

        for project in default_state()["projects"]:
            runner = project_metadata(project["id"])["runner"]
            if not runner:
                continue

            with self.subTest(project=project["id"], runner=runner):
                first = run_project(project)
                second = run_project(project)

                self.assertEqual(first, second)
                self.assertIsInstance(first["analysis"], str)
                self.assertTrue(first["analysis"].strip())

                steps = first["steps"]
                self.assertEqual(len(steps), 5)
                self.assertEqual(len({step["id"] for step in steps}), 5)
                for step in steps:
                    self.assertEqual(set(step), STEP_FIELDS)
                    for field in ("id", "title", "principle", "operation", "analysis"):
                        self.assertIsInstance(step[field], str)
                        self.assertTrue(step[field].strip())
                    for field in ("inputs", "outputs"):
                        self.assertIsInstance(step[field], list)
                        self.assertTrue(step[field])
                        self.assertTrue(
                            all(isinstance(item, str) and item.strip() for item in step[field])
                        )

                self.assertTrue(first["plots"])
                for plot in first["plots"]:
                    self.assertIsInstance(plot["analysis"], str)
                    self.assertTrue(plot["analysis"].strip())

                provenance = first["provenance"]
                self.assertEqual(set(provenance), PROVENANCE_FIELDS)
                self.assertEqual(provenance["runner"], runner)
                self.assertEqual(provenance["engine"], project["engine"])
                self.assertEqual(provenance["app_version"], __version__)
                self.assertRegex(provenance["parameter_sha256"], r"\A[0-9a-f]{64}\Z")
                self.assertEqual(
                    provenance["parameter_sha256"],
                    _expected_parameter_hash(project),
                )
                seen_runners.add(runner)

        self.assertEqual(len(RUNNERS), 14)
        self.assertEqual(seen_runners, set(RUNNERS))

    def test_vep_decoder_uses_four_balanced_classes_and_confusion_matrix(self) -> None:
        result = run_project(find_project(default_state(), "c02-vep-decoder"))

        self.assertEqual(_metric(result, "试次数"), 24.0)
        self.assertEqual(_metric(result, "类别覆盖数"), 4.0)
        self.assertEqual(_metric(result, "每类试次数"), 6.0)

        confusion_plots = [plot for plot in result["plots"] if plot["kind"] == "heatmap"]
        self.assertEqual(len(confusion_plots), 1)
        confusion = confusion_plots[0]
        self.assertIn("混淆矩阵", confusion["title"])
        self.assertEqual(len(confusion["row_labels"]), 4)
        self.assertEqual(len(confusion["column_labels"]), 4)
        self.assertEqual(len(confusion["values"]), 4)
        self.assertTrue(all(len(row) == 4 for row in confusion["values"]))
        self.assertEqual([sum(row) for row in confusion["values"]], [6, 6, 6, 6])
        self.assertEqual(sum(map(sum, confusion["values"])), 24)
        diagonal = sum(confusion["values"][index][index] for index in range(4))
        self.assertAlmostEqual(_metric(result, "正确率"), 100.0 * diagonal / 24.0)

    def test_online_bci_itr_uses_selection_interval_not_update_step(self) -> None:
        base = run_project(find_project(default_state(), "c03-vep-stream"))
        base_interval = _metric(base, "独立选择周期")

        changed_state = default_state()
        update_parameter(
            changed_state,
            "c03-vep-stream",
            "selection_interval",
            str(base_interval * 2.0),
            "s",
        )
        changed = run_project(find_project(changed_state, "c03-vep-stream"))

        self.assertEqual(_metric(changed, "独立选择周期"), base_interval * 2.0)
        self.assertAlmostEqual(
            _metric(changed, "接受命令率"),
            _metric(base, "接受命令率"),
            places=12,
        )
        self.assertAlmostEqual(
            _metric(changed, "有效 ITR"),
            _metric(base, "有效 ITR") / 2.0,
            places=12,
        )

    def test_shared_control_intervention_rate_never_exceeds_one_hundred_percent(
        self,
    ) -> None:
        default_result = run_project(find_project(default_state(), "c05-shared-autonomy"))

        stress_state = default_state()
        update_parameter(
            stress_state, "c05-shared-autonomy", "autonomy_weight", "0", "比例"
        )
        update_parameter(
            stress_state, "c05-shared-autonomy", "bci_noise", "100", "m/step"
        )
        update_parameter(
            stress_state, "c05-shared-autonomy", "command_loss", "0.99", "比例"
        )
        stress_result = run_project(find_project(stress_state, "c05-shared-autonomy"))

        for scenario, result in (("default", default_result), ("stress", stress_result)):
            with self.subTest(scenario=scenario):
                intervention_rate = _metric(result, "干预率")
                self.assertGreaterEqual(intervention_rate, 0.0)
                self.assertLessEqual(intervention_rate, 100.0)


if __name__ == "__main__":
    unittest.main()
