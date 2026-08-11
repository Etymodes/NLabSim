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
        self.assertEqual(sum(len(item["parameters"]) for item in EXPERIMENT_SPECS.values()), 550)
        self.assertEqual(sum(len(item["visualizations"]) for item in EXPERIMENT_SPECS.values()), 77)
        self.assertEqual(sum(len(steps) for steps in EXPERIMENT_WORKFLOWS.values()), 208)

    def test_a01_is_single_channel_projection_not_multichannel_psd(self) -> None:
        entry = next(item for item in CATALOG if item["code"] == "A01")
        visualizations = experiment_spec("A01")["visualizations"]
        text = " ".join(
            [entry["project"]["name"], entry["fidelity"], entry["outputs"]]
            + [value for item in visualizations for value in item.values()]
        )
        self.assertIn("单通道", text)
        self.assertIn("非 PSD", text)
        self.assertNotIn("多通道时序", text)
        self.assertNotIn("功率谱密度 (μV²/Hz)", text)

    def test_a02_has_complete_real_meeg_artifact_contract(self) -> None:
        entry = next(item for item in CATALOG if item["code"] == "A02")
        specs = experiment_spec("A02")
        names = {item["name"] for item in specs["parameters"]}
        self.assertTrue(
            {
                "source_kind",
                "mne_file",
                "events_file",
                "analysis_mode",
                "channel_picks",
                "display_tmin",
                "display_duration",
                "psd_method",
                "epoch_tmin",
                "epoch_tmax",
                "baseline",
                "tfr_method",
                "tfr_frequencies",
                "tfr_cycles",
                "artifact_directory",
            }.issubset(names)
        )
        titles = {item["title"] for item in specs["visualizations"]}
        self.assertEqual(
            titles,
            {
                "M/EEG 原始堆叠波形",
                "传感器布局与通道清单",
                "M/EEG 功率谱密度",
                "ERP / ERF 蝶形图与全局场量",
                "Evoked 通道图像与联合拓扑",
                "事件相关时频表示",
                "M/EEG 质量控制报告",
            },
        )
        self.assertIn("可运行", entry["project"]["status"])
        self.assertIn("真实", entry["inputs"])
        self.assertIn("EEG、mag、grad", entry["requirements"])
        self.assertIn("PNG", entry["outputs"])
        self.assertIn("HTML", entry["outputs"])
        self.assertIn("JSON manifest", entry["outputs"])
        self.assertTrue(
            all(
                item["image_format"] == "PNG"
                for item in specs["visualizations"]
                if item["title"] != "M/EEG 质量控制报告"
            )
        )
        self.assertEqual(
            next(
                item["image_format"]
                for item in specs["visualizations"]
                if item["title"] == "M/EEG 质量控制报告"
            ),
            "HTML（内嵌 PNG）",
        )
        events = next(item for item in specs["parameters"] if item["name"] == "events_file")
        self.assertIn("MNE 可读 event 文件", events["description"])
        self.assertIn("Raw annotations", events["description"])
        self.assertNotIn("TSV", events["description"])
        by_name = {item["name"]: item for item in specs["parameters"]}
        self.assertIn("raw_qc=Raw", by_name["source_kind"]["description"])
        self.assertIn("tfr=Raw/Epochs", by_name["source_kind"]["description"])
        self.assertIn("显式合并", by_name["event_id"]["description"])
        self.assertIn("多条件 Evoked 不接受 all", by_name["event_id"]["description"])
        self.assertIn("Evoked 不支持 TFR", by_name["tfr_method"]["description"])
        self.assertIn("至少两个", by_name["tfr_frequencies"]["description"])
        self.assertIn("0.25", by_name["tfr_cycles"]["description"])
        self.assertEqual(by_name["tfr_decim"]["maximum"], "32")
        self.assertIn("参数哈希", by_name["artifact_directory"]["description"])
        self.assertIn("analysis-request.json", by_name["artifact_directory"]["description"])
        evoked = next(
            item
            for item in specs["visualizations"]
            if item["title"] == "ERP / ERF 蝶形图与全局场量"
        )
        self.assertIn("合并平均", evoked["description"])
        workflow_text = " ".join(
            value
            for step in experiment_workflow("A02")
            for value in (step["principle"], step["operation"], step["analysis"])
        )
        self.assertIn("拒绝/基线，再重采样派生 Epochs", workflow_text)
        self.assertIn("artifact metadata、图注和 manifest 全局字段", workflow_text)

    def test_a03_outputs_only_generated_state_artifacts(self) -> None:
        entry = next(item for item in CATALOG if item["code"] == "A03")
        specs = experiment_spec("A03")
        text = " ".join(
            [entry["outputs"], entry["fidelity"]]
            + [value for item in specs["visualizations"] for value in item.values()]
        )
        self.assertIn("生成状态带", text)
        self.assertIn("状态占有率", text)
        self.assertIn("转移计数", text)
        self.assertNotIn("头皮拓扑图", text)

    def test_a04_exposes_modality_covariance_rank_and_transforms(self) -> None:
        specs = experiment_spec("A04")
        names = {item["name"] for item in specs["parameters"]}
        self.assertTrue(
            {
                "modality",
                "mne_data_file",
                "trans_file",
                "noise_cov_file",
                "rank",
                "source_morph_file",
            }.issubset(names)
        )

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
