from __future__ import annotations

import math
import unittest

from nlabsim.catalog import project_metadata
from nlabsim.model import default_state, find_project, update_parameter
from nlabsim.simulations import RUNNERS, _line_points, run_project


class SimulationTests(unittest.TestCase):
    def test_all_builtin_runners_are_deterministic_and_finite(self) -> None:
        state = default_state()
        executed = 0
        for project in state["projects"]:
            runner = project_metadata(project["id"])["runner"]
            if not runner:
                continue
            self.assertIn(runner, RUNNERS)
            first = run_project(project)
            second = run_project(project)
            self.assertEqual(first, second)
            self.assertEqual(first["status"], "PASS")
            self.assertTrue(first["metrics"])
            self.assertTrue(first["plots"])
            for metric in first["metrics"]:
                self.assertTrue(math.isfinite(metric["value"]))
            executed += 1
        self.assertEqual(executed, 14)

    def test_invalid_unit_is_rejected_instead_of_silent_conversion(self) -> None:
        project = find_project(default_state(), "d04-transcranial-focus")
        project["parameters"][0]["unit"] = "Hz"
        with self.assertRaisesRegex(ValueError, "单位必须为 MHz"):
            run_project(project)

    def test_nonfinite_parameter_is_rejected(self) -> None:
        project = find_project(default_state(), "a10-ti-envelope")
        project["parameters"][0]["value"] = "nan"
        with self.assertRaisesRegex(ValueError, "有限数字"):
            run_project(project)

    def test_external_project_cannot_be_misrepresented_as_builtin(self) -> None:
        project = find_project(default_state(), "kwave-1-4-1")
        with self.assertRaisesRegex(ValueError, "没有内置运行器"):
            run_project(project)

    def test_default_ssvep_decoder_selects_target(self) -> None:
        result = run_project(find_project(default_state(), "c02-vep-decoder"))
        accuracy = next(metric["value"] for metric in result["metrics"] if metric["name"] == "正确率")
        classes = next(metric["value"] for metric in result["metrics"] if metric["name"] == "类别覆盖数")
        per_class = next(metric["value"] for metric in result["metrics"] if metric["name"] == "每类试次数")
        self.assertGreaterEqual(accuracy, 95.0)
        self.assertEqual(classes, 4.0)
        self.assertEqual(per_class, 6.0)

    def test_shared_control_intervention_rate_is_bounded(self) -> None:
        state = default_state()
        update_parameter(state, "c05-shared-autonomy", "autonomy_weight", "0", "比例")
        update_parameter(state, "c05-shared-autonomy", "bci_noise", "100", "m/step")
        update_parameter(state, "c05-shared-autonomy", "command_loss", "0.99", "比例")
        result = run_project(find_project(state, "c05-shared-autonomy"))
        intervention_rate = next(
            metric["value"] for metric in result["metrics"] if metric["name"] == "干预率"
        )
        self.assertLessEqual(intervention_rate, 100.0)
        self.assertFalse(any(metric["name"] == "路径长度" for metric in result["metrics"]))

    def test_transition_rates_never_exceed_one_hundred_percent(self) -> None:
        state = default_state()
        for project_id, parameter in (("a03-eeg-microstates", "self_transition"), ("b04-cap", "persistence")):
            project = find_project(state, project_id)
            update_parameter(state, project_id, parameter, "0", "比例")
            result = run_project(project)
            transition_rate = next(metric["value"] for metric in result["metrics"] if metric["name"] == "转换率")
            dwell = next(metric["value"] for metric in result["metrics"] if metric["name"] == "平均驻留")
            self.assertLessEqual(transition_rate, 100.0)
            self.assertGreaterEqual(dwell, 1.0)

    def test_markov_run_includes_the_generated_state_trajectory(self) -> None:
        result = run_project(find_project(default_state(), "a03-eeg-microstates"))
        trajectory = next(
            plot for plot in result["plots"] if plot["title"] == "生成状态序列（阶梯轨迹）"
        )
        points = trajectory["series"][0]["points"]
        self.assertTrue(points)
        self.assertLessEqual(len(points), 512)
        self.assertIn("无序类别编码", trajectory["analysis"])

    def test_equal_frequency_opposite_phase_cancels(self) -> None:
        state = default_state()
        project_id = "a10-ti-envelope"
        update_parameter(state, project_id, "frequency_2", "2000", "Hz")
        update_parameter(state, project_id, "field_2", "0.8", "V/m")
        update_parameter(state, project_id, "phase_offset", "180", "degree")
        result = run_project(find_project(state, project_id))
        maximum = next(metric["value"] for metric in result["metrics"] if metric["name"] == "最大包络")
        modulation = next(metric["value"] for metric in result["metrics"] if metric["name"] == "调制度")
        self.assertAlmostEqual(maximum, 0.0, places=10)
        self.assertAlmostEqual(modulation, 0.0, places=10)

    def test_eeg_and_vep_reject_aliasing(self) -> None:
        state = default_state()
        update_parameter(state, "a01-synthetic-eeg", "sample_rate", "50", "Hz")
        update_parameter(state, "a01-synthetic-eeg", "beta_frequency", "25", "Hz")
        with self.assertRaisesRegex(ValueError, "Nyquist"):
            run_project(find_project(state, "a01-synthetic-eeg"))

        state = default_state()
        update_parameter(state, "c01-vep-synthesis", "sample_rate", "50", "Hz")
        update_parameter(state, "c01-vep-synthesis", "frequency", "13", "Hz")
        with self.assertRaisesRegex(ValueError, "二次谐波"):
            run_project(find_project(state, "c01-vep-synthesis"))

        state = default_state()
        update_parameter(state, "c02-vep-decoder", "sample_rate", "50", "Hz")
        update_parameter(state, "c02-vep-decoder", "target_frequency", "15", "Hz")
        with self.assertRaisesRegex(ValueError, "二次谐波"):
            run_project(find_project(state, "c02-vep-decoder"))

    def test_builtin_work_budgets_reject_gui_freezing_inputs(self) -> None:
        state = default_state()
        update_parameter(state, "b05-dynamic-connectivity", "samples", "50000", "samples")
        update_parameter(state, "b05-dynamic-connectivity", "window", "25000", "samples")
        update_parameter(state, "b05-dynamic-connectivity", "step", "1", "samples")
        with self.assertRaisesRegex(ValueError, "工作量过大"):
            run_project(find_project(state, "b05-dynamic-connectivity"))

        state = default_state()
        update_parameter(state, "c02-vep-decoder", "sample_rate", "2000", "Hz")
        update_parameter(state, "c02-vep-decoder", "duration", "30", "s")
        with self.assertRaisesRegex(ValueError, "工作量过大"):
            run_project(find_project(state, "c02-vep-decoder"))

    def test_one_way_closed_loop_rejects_target_below_initial(self) -> None:
        state = default_state()
        update_parameter(state, "a05-neurofeedback-twin", "target", "0.1", "a.u.")
        update_parameter(state, "a05-neurofeedback-twin", "initial", "0.2", "a.u.")
        with self.assertRaisesRegex(ValueError, "target 不低于 initial"):
            run_project(find_project(state, "a05-neurofeedback-twin"))

    def test_closed_loop_distinguishes_not_reaching_tolerance(self) -> None:
        result = run_project(find_project(default_state(), "a05-neurofeedback-twin"))
        entered = next(metric["value"] for metric in result["metrics"] if metric["name"] == "进入容差")
        first_step = next(
            metric["value"]
            for metric in result["metrics"]
            if metric["name"] == "首次进入容差步（0=未进入）"
        )
        self.assertEqual(entered, 0.0)
        self.assertEqual(first_step, 0.0)

    def test_line_envelope_keeps_narrow_transient_extrema(self) -> None:
        samples = [0.0] * 4096
        samples[2011] = 17.0
        samples[2012] = -11.0
        points = _line_points(samples, 0.001)
        self.assertLessEqual(len(points), 512)
        self.assertIn([2.011, 17.0], points)
        self.assertIn([2.012, -11.0], points)


if __name__ == "__main__":
    unittest.main()
