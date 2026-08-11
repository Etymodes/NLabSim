from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from nlabsim.mne_worker import _steps, run_request
from nlabsim.scientific_artifacts import validate_artifacts


HAS_MNE = importlib.util.find_spec("mne") is not None


class MneWorkerBoundaryTests(unittest.TestCase):
    def test_tfr_workflow_does_not_claim_one_baseline_formula_for_all_modes(self) -> None:
        steps = _steps(
            "tfr",
            "epochs",
            {"eeg": {"method": "morlet", "baseline_mode": "percent", "unit": "% relative to baseline"}},
        )
        baseline_step = next(step for step in steps if step["id"] == "04-baseline")
        text = " ".join(
            (baseline_step["principle"], baseline_step["operation"], baseline_step["analysis"])
        )
        self.assertIn("selected baseline mode", text)
        self.assertIn("actual unit", text)
        self.assertNotIn("apply 10·log10", text)

    def test_import_is_lazy_and_does_not_load_optional_scientific_stack(self) -> None:
        code = (
            "import sys; import nlabsim.mne_worker; "
            "blocked={'mne','numpy','matplotlib'} & set(sys.modules); "
            "raise SystemExit('loaded: '+repr(blocked) if blocked else 0)"
        )
        completed = subprocess.run(
            [sys.executable, "-c", code],
            cwd=Path(__file__).resolve().parents[1],
            env={**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1])},
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr or completed.stdout)

    def test_failure_removes_stale_success_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            manifest = root / "manifest.json"
            manifest.write_text('{"status":"success"}', encoding="utf-8")
            with self.assertRaises(FileNotFoundError):
                run_request(
                    {
                        "source_path": str(root / "missing_raw.fif"),
                        "source_kind": "raw",
                        "output_dir": str(root / "artifacts"),
                        "analysis_mode": "raw_qc",
                        "parameters": {},
                    },
                    manifest,
                )
            self.assertFalse(manifest.exists())


@unittest.skipUnless(HAS_MNE, "MNE optional dependency is not installed")
class MneWorkerScientificTests(unittest.TestCase):
    def setUp(self) -> None:
        import mne
        import numpy as np

        self.mne = mne
        self.np = np
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def _eeg_raw(self) -> Path:
        sfreq = 100.0
        times = self.np.arange(600) / sfreq
        names = ["Fp1", "Fp2", "O1", "O2"]
        data = self.np.vstack(
            [1e-6 * self.np.sin(2 * self.np.pi * frequency * times) for frequency in (8, 9, 10, 11)]
        )
        raw = self.mne.io.RawArray(
            data,
            self.mne.create_info(names, sfreq, "eeg"),
            verbose="ERROR",
        )
        raw.set_montage("standard_1020")
        raw.set_annotations(
            self.mne.Annotations([1.0, 2.5, 4.0], [0.05, 0.05, 0.05], ["stim"] * 3)
        )
        path = self.root / "subject_raw.fif"
        raw.save(path, overwrite=True, verbose="ERROR")
        return path

    def _mixed_meg_raw(self) -> Path:
        sfreq = 200.0
        times = self.np.arange(1000) / sfreq
        names = ["MAG001", "MAG002", "GRAD001", "GRAD002"]
        types = ["mag", "mag", "grad", "grad"]
        data = self.np.vstack(
            [
                1e-13 * self.np.sin(2 * self.np.pi * 10 * times),
                2e-13 * self.np.sin(2 * self.np.pi * 12 * times),
                1e-11 * self.np.sin(2 * self.np.pi * 10 * times),
                2e-11 * self.np.sin(2 * self.np.pi * 12 * times),
            ]
        )
        raw = self.mne.io.RawArray(
            data,
            self.mne.create_info(names, sfreq, types),
            verbose="ERROR",
        )
        raw.set_annotations(self.mne.Annotations([1.0, 2.0, 3.0], [0, 0, 0], ["stim"] * 3))
        path = self.root / "mixed_raw.fif"
        raw.save(path, overwrite=True, verbose="ERROR")
        return path

    def _condition_epochs(self) -> object:
        sfreq = 100.0
        times = self.np.arange(600) / sfreq
        data = self.np.vstack(
            [1e-6 * self.np.sin(2 * self.np.pi * frequency * times) for frequency in (8, 9, 10, 11)]
        )
        raw = self.mne.io.RawArray(
            data,
            self.mne.create_info(["Fp1", "Fp2", "O1", "O2"], sfreq, "eeg"),
            verbose="ERROR",
        )
        raw.set_montage("standard_1020")
        raw.set_annotations(
            self.mne.Annotations(
                [1.0, 2.5, 4.0],
                [0, 0, 0],
                ["auditory", "visual", "auditory"],
            )
        )
        events, event_id = self.mne.events_from_annotations(raw, verbose="ERROR")
        return self.mne.Epochs(
            raw,
            events,
            event_id=event_id,
            tmin=-0.2,
            tmax=0.5,
            baseline=(-0.2, 0),
            preload=True,
            verbose="ERROR",
        )

    def _run(
        self,
        source: Path,
        mode: str,
        parameters: dict[str, object] | None = None,
        *,
        source_kind: str = "raw",
    ) -> dict[str, object]:
        output = self.root / f"output-{mode}-{source.stem}"
        manifest = self.root / f"manifest-{mode}-{source.stem}.json"
        result = run_request(
            {
                "source_path": str(source),
                "source_kind": source_kind,
                "output_dir": str(output),
                "analysis_mode": mode,
                "parameters": parameters or {},
            },
            manifest,
        )
        self.assertEqual(result, json.loads(manifest.read_text(encoding="utf-8")))
        self.assertEqual(result["status"], "success")
        self.assertEqual(result["plots"], [])
        validate_artifacts(result["artifacts"])
        for artifact in result["artifacts"]:
            self.assertTrue(Path(artifact["path"]).is_absolute())
            self.assertTrue(Path(artifact["path"]).is_file())
        return result

    def test_eeg_geometry_emits_layout_raw_annotations_and_evoked_topomap(self) -> None:
        source = self._eeg_raw()
        raw_result = self._run(source, "raw_qc", {"display_tmin": "0", "display_duration": "5"})
        raw_artifacts = raw_result["artifacts"]
        self.assertIn("sensor_layout", {artifact["kind"] for artifact in raw_artifacts})
        stacked = next(artifact for artifact in raw_artifacts if artifact["kind"] == "raw_stacked")
        self.assertEqual(stacked["metadata"]["channel_type"], "eeg")
        self.assertEqual(stacked["metadata"]["display_unit"], "µV")
        self.assertIn("annotation intervals", stacked["analysis"])

        evoked_result = self._run(
            source,
            "evoked",
            {"epoch_tmin": "-0.1", "epoch_tmax": "0.3", "baseline": "-0.1,0"},
        )
        typed = {
            (artifact["kind"], artifact["metadata"]["channel_type"])
            for artifact in evoked_result["artifacts"]
        }
        self.assertIn(("evoked_butterfly", "eeg"), typed)
        self.assertIn(("evoked_image", "eeg"), typed)
        self.assertIn(("topomap", "eeg"), typed)
        self.assertTrue(evoked_result["source"]["sensor_positions"]["eeg"])

    def test_mag_and_grad_are_separate_and_missing_geometry_never_fakes_topomap(self) -> None:
        source = self._mixed_meg_raw()
        psd_result = self._run(source, "psd", {"psd_method": "multitaper"})
        psd = {
            artifact["metadata"]["channel_type"]: artifact
            for artifact in psd_result["artifacts"]
            if artifact["kind"] == "psd"
        }
        self.assertEqual(set(psd), {"mag", "grad"})
        self.assertEqual(psd["mag"]["metadata"]["display_unit"], "dB fT²/Hz")
        self.assertEqual(psd["grad"]["metadata"]["display_unit"], "dB (fT/cm)²/Hz")
        self.assertNotIn("sensor_layout", {artifact["kind"] for artifact in psd_result["artifacts"]})

        evoked_result = self._run(
            source,
            "evoked",
            {"epoch_tmin": -0.1, "epoch_tmax": 0.3},
        )
        self.assertFalse(any(artifact["kind"] == "topomap" for artifact in evoked_result["artifacts"]))
        units = {
            artifact["metadata"]["channel_type"]: artifact["metadata"]["display_unit"]
            for artifact in evoked_result["artifacts"]
            if artifact["kind"] == "evoked_butterfly"
        }
        self.assertEqual(units, {"mag": "fT", "grad": "fT/cm"})
        self.assertFalse(evoked_result["source"]["sensor_positions"]["mag"])
        self.assertFalse(evoked_result["source"]["sensor_positions"]["grad"])
        self.assertIn("No mag joint/topomap", evoked_result["notes"])

    def test_epochs_fif_generates_real_tfr_with_requested_method(self) -> None:
        raw = self.mne.io.read_raw_fif(self._eeg_raw(), preload=True, verbose="ERROR")
        events, event_id = self.mne.events_from_annotations(raw, verbose="ERROR")
        epochs = self.mne.Epochs(
            raw,
            events,
            event_id=event_id,
            tmin=-0.4,
            tmax=0.8,
            baseline=(-0.4, 0),
            preload=True,
            verbose="ERROR",
        )
        source = self.root / "subject-epo.fif"
        epochs.save(source, overwrite=True, verbose="ERROR")
        result = self._run(
            source,
            "tfr",
            {
                "tfr_method": "multitaper",
                "tfr_frequencies": "6,10,15",
                "tfr_cycles": "2,3,4",
                "tfr_decim": "2",
                "baseline": "-0.4,0",
                "tfr_baseline_mode": "logratio",
            },
            source_kind="epochs",
        )
        tfr = next(artifact for artifact in result["artifacts"] if artifact["kind"] == "tfr")
        self.assertEqual(tfr["metadata"]["channel_type"], "eeg")
        self.assertEqual(tfr["metadata"]["display_unit"], "dB relative to baseline")
        self.assertIn("multitaper", tfr["title"].lower())
        self.assertEqual(tfr["step_id"], "03-time-frequency")

    def test_epoch_and_evoked_condition_selection_is_exact_and_never_silent(self) -> None:
        epochs = self._condition_epochs()
        epochs_path = self.root / "conditions-epo.fif"
        epochs.save(epochs_path, overwrite=True, verbose="ERROR")

        selected = self._run(
            epochs_path,
            "evoked",
            {"event_id": "visual"},
            source_kind="epochs",
        )
        self.assertEqual(selected["source"]["selection"]["selected_conditions"], ["visual"])
        self.assertEqual(selected["source"]["selection"]["n_epochs"], 1)
        self.assertIn("exact conditions ['visual']", selected["notes"])
        nave = next(metric for metric in selected["metrics"] if metric["name"] == "Evoked nave")
        self.assertEqual(nave["value"], 1.0)

        bad_manifest = self.root / "missing-condition.json"
        with self.assertRaisesRegex(ValueError, "were not found"):
            run_request(
                {
                    "source_path": str(epochs_path),
                    "source_kind": "epochs",
                    "output_dir": str(self.root / "missing-condition-output"),
                    "analysis_mode": "tfr",
                    "parameters": {"event_id": "not-a-condition"},
                },
                bad_manifest,
            )
        self.assertFalse(bad_manifest.exists())

        auditory = epochs["auditory"].average()
        auditory.comment = "auditory"
        visual = epochs["visual"].average()
        visual.comment = "visual"
        evoked_path = self.root / "conditions-ave.fif"
        self.mne.write_evokeds(
            evoked_path,
            [auditory, visual],
            overwrite=True,
            verbose="ERROR",
        )
        ambiguous_manifest = self.root / "ambiguous-evoked.json"
        with self.assertRaisesRegex(ValueError, "contains 2 conditions"):
            run_request(
                {
                    "source_path": str(evoked_path),
                    "source_kind": "evoked",
                    "output_dir": str(self.root / "ambiguous-evoked-output"),
                    "analysis_mode": "evoked",
                    "parameters": {},
                },
                ambiguous_manifest,
            )
        self.assertFalse(ambiguous_manifest.exists())

        evoked_selected = self._run(
            evoked_path,
            "evoked",
            {"event_id": "visual"},
            source_kind="evoked",
        )
        self.assertEqual(
            evoked_selected["source"]["selection"]["selected_condition"],
            "visual",
        )
        self.assertIn("Evoked selection: condition 'visual'", evoked_selected["notes"])


if __name__ == "__main__":
    unittest.main()
