from __future__ import annotations

import unittest

from nlabsim.model import (
    add_record,
    default_state,
    find_project,
    metric_series,
    ordered_records,
    update_parameter,
    validate_state,
)


class ModelTests(unittest.TestCase):
    def test_default_state_contains_three_projects(self) -> None:
        self.assertEqual(len(default_state()["projects"]), 3)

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


if __name__ == "__main__":
    unittest.main()

