from __future__ import annotations

import csv
import importlib.util
import os
import pickle
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from nlabsim.eeg_player_payload import validate_playback_payload

HAS_MNE = importlib.util.find_spec("mne") is not None
HAS_PANDAS = importlib.util.find_spec("pandas") is not None


def _payload() -> dict[str, object]:
    return {
        "schema_version": 1,
        "dataset_id": "test",
        "source": {
            "path": "C:/data/test-epo.fif",
            "object_type": "mne.Epochs",
            "sfreq_hz": 2.0,
            "n_epochs": 1,
            "n_channels": 2,
            "n_times": 3,
            "geometry_source": "文件内电极坐标",
        },
        "trial": {
            "epoch_index": 0,
            "event_code": 31,
            "event_label": "Up",
            "condition": "Inner Speech",
            "direction": "Up",
            "session": "1",
            "events_path": "C:/data/events.dat",
        },
        "times_s": [0.0, 0.5, 1.0],
        "channels": [
            {"name": "Fp1", "x": -0.3, "y": 0.8, "bad": False, "scalp_zone": "左额侧头皮"},
            {"name": "O1", "x": -0.2, "y": -0.8, "bad": False, "scalp_zone": "左枕侧头皮"},
        ],
        "data_uv": [[0.0, 1.0, 0.0], [0.0, -1.0, 0.0]],
        "waveform_indices": [0, 1],
        "display_scale_uv": 1.0,
        "phases": [{"id": "epoch", "label": "Epoch", "start_s": 0.0, "end_s": 1.0}],
        "provenance": ["real samples"],
        "warnings": [],
    }


class EegPlayerPayloadTests(unittest.TestCase):
    def test_payload_validates_and_is_deep_copied(self) -> None:
        source = _payload()
        validated = validate_playback_payload(source)
        self.assertEqual(validated, source)
        validated["data_uv"][0][0] = 99.0
        self.assertEqual(source["data_uv"][0][0], 0.0)

    def test_payload_rejects_time_data_and_geometry_mismatch(self) -> None:
        payload = _payload()
        payload["data_uv"][0].pop()
        with self.assertRaisesRegex(ValueError, "数据长度"):
            validate_playback_payload(payload)
        payload = _payload()
        payload["channels"][0]["x"] = 2.0
        with self.assertRaisesRegex(ValueError, "头图范围"):
            validate_playback_payload(payload)

    def test_worker_import_is_lazy(self) -> None:
        root = Path(__file__).resolve().parents[1]
        code = (
            "import sys; import nlabsim.eeg_player_worker; "
            "blocked={'mne','numpy','pandas'} & set(sys.modules); "
            "raise SystemExit('loaded: '+repr(blocked) if blocked else 0)"
        )
        completed = subprocess.run(
            [sys.executable, "-c", code],
            cwd=root,
            env={**os.environ, "PYTHONPATH": str(root)},
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr or completed.stdout)


@unittest.skipUnless(HAS_PANDAS, "pandas optional dependency is not installed")
class EegPlayerEventTests(unittest.TestCase):
    def test_legacy_numpy_event_pickle_maps_documented_four_columns(self) -> None:
        import numpy as np

        from nlabsim.eeg_player_worker import _load_trial_labels

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "sub-01_ses-01_eeg-epo.fif"
            events_path = root / "sub-01_ses-01_events.dat"
            events = np.array(
                [
                    [39869, 3, 0, 1],
                    [46491, 0, 1, 1],
                ],
                dtype=np.int64,
            )
            with events_path.open("wb") as stream:
                pickle.dump(events, stream, protocol=2)

            trial, warnings = _load_trial_labels(source, epoch_index=1, n_epochs=2)

            self.assertEqual(warnings, [])
            self.assertEqual(trial["event_code"], 0)
            self.assertEqual(trial["condition"], "内言语 / Inner Speech")
            self.assertEqual(trial["direction"], "上 / Up")
            self.assertEqual(trial["session"], "1")
            self.assertEqual(trial["events_path"], str(events_path.resolve()))


@unittest.skipUnless(HAS_MNE, "MNE optional dependency is not installed")
class EegPlayerScientificTests(unittest.TestCase):
    def test_real_epochs_events_and_nose_up_geometry_are_bound(self) -> None:
        import mne
        import numpy as np

        from nlabsim.eeg_player_worker import build_playback_payload

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            sfreq = 100.0
            times = np.arange(451) / sfreq - 0.5
            frequencies = (8.0, 9.0, 10.0, 11.0)
            one_epoch = np.vstack(
                [1e-6 * np.sin(2 * np.pi * frequency * times) for frequency in frequencies]
            )
            data = np.stack([one_epoch, one_epoch * 2.0])
            info = mne.create_info(["Fp1", "Fp2", "O1", "O2"], sfreq, "eeg")
            info.set_montage("standard_1020")
            events = np.array([[0, 0, 31], [500, 0, 32]])
            epochs = mne.EpochsArray(
                data,
                info,
                events=events,
                event_id={"Arriba": 31, "Abajo": 32},
                tmin=-0.5,
                verbose="ERROR",
            )
            source = root / "sub-01_ses-01_eeg-epo.fif"
            epochs.save(source, overwrite=True, verbose="ERROR")
            event_path = root / "sub-01_ses-01_events.dat"
            with event_path.open("w", encoding="utf-8", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=["Time", "Code", "condition", "block"])
                writer.writeheader()
                writer.writerow({"Time": 0, "Code": 0, "condition": 1, "block": 1})
                writer.writerow({"Time": 500, "Code": 1, "condition": 2, "block": 1})

            payload = build_playback_payload(source, 0)
            self.assertEqual(payload["dataset_id"], "ds003626")
            self.assertEqual(payload["trial"]["condition"], "内言语 / Inner Speech")
            self.assertEqual(payload["trial"]["direction"], "上 / Up")
            self.assertEqual(payload["trial"]["events_path"], str(event_path.resolve()))
            self.assertEqual(len(payload["phases"]), 4)
            self.assertEqual(payload["phases"][0]["start_s"], -0.5)
            self.assertEqual(payload["phases"][2]["start_s"], 0.5)
            channel_by_name = {item["name"]: item for item in payload["channels"]}
            self.assertGreater(channel_by_name["Fp1"]["y"], channel_by_name["O1"]["y"])
            self.assertAlmostEqual(payload["data_uv"][0][10], one_epoch[0, 10] * 1e6, places=5)


if __name__ == "__main__":
    unittest.main()
