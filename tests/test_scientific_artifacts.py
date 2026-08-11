from __future__ import annotations

import hashlib
import math
from pathlib import Path
import tempfile
import unittest

from nlabsim.scientific_artifacts import (
    ARTIFACT_KINDS,
    hash_path,
    validate_artifact,
    validate_artifacts,
    verify_artifact,
)


SHA = "1" * 64


def artifact(**changes: object) -> dict[str, object]:
    value: dict[str, object] = {
        "id": "raw-stacked",
        "step_id": "inspect-raw",
        "kind": "raw_stacked",
        "title": "EEG/MEG 多通道堆叠图",
        "path": "artifacts/raw-stacked.png",
        "sha256": SHA,
        "mime_type": "image/png",
        "analysis": "通道堆叠用于检查振幅尺度、坏道和共同伪迹，不代替统计推断。",
        "source": {"path": "input_raw.fif", "sha256": "2" * 64, "object_type": "mne.Raw"},
        "metadata": {
            "sfreq_hz": 1000.0,
            "n_times": 60_000,
            "duration_s": 60.0,
            "channel_counts": {"eeg": 64, "mag": 102, "grad": 204},
            "bads": ["EEG 013"],
            "reference": "average",
            "sensor_positions_available": True,
            "baseline": [None, 0.0],
            "units": {"eeg": "V", "mag": "T", "grad": "T/m"},
        },
    }
    value.update(changes)
    return value


class ScientificArtifactTests(unittest.TestCase):
    def test_all_kinds_validate_and_return_deep_copies(self) -> None:
        values = [artifact(id=kind, kind=kind) for kind in sorted(ARTIFACT_KINDS)]
        copied = validate_artifacts(values)
        self.assertEqual({item["kind"] for item in copied}, set(ARTIFACT_KINDS))
        copied[0]["source"]["path"] = "changed.fif"
        copied[0]["metadata"]["bads"].append("EEG 014")
        self.assertEqual(values[0]["source"]["path"], "input_raw.fif")
        self.assertEqual(values[0]["metadata"]["bads"], ["EEG 013"])

    def test_manifest_and_source_require_exact_valid_fields(self) -> None:
        for bad in (
            {**artifact(), "extra": "no"},
            {key: value for key, value in artifact().items() if key != "analysis"},
            artifact(title="   "),
            artifact(sha256="not-a-hash"),
            artifact(kind="generic_plot"),
            artifact(mime_type="image/unknown"),
            artifact(source={"path": "raw.fif", "sha256": SHA, "object_type": "mne.Raw", "x": 1}),
        ):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    validate_artifact(bad)

    def test_metadata_allows_bounded_descriptors_but_not_dense_data(self) -> None:
        invalid_metadata = (
            {"channel_counts": {"eeg": -1}},
            {"channel_counts": {"eeg": True}},
            {"bads": ["EEG 001", "EEG 001"]},
            {"matrix": [[1.0, 2.0], [3.0, 4.0]]},
            {"payload": b"dense bytes"},
            {"value": math.nan},
            {"nested": {"values": [1.0, 2.0]}},
        )
        for metadata in invalid_metadata:
            with self.subTest(metadata=metadata):
                with self.assertRaises(ValueError):
                    validate_artifact(artifact(metadata=metadata))

    def test_hash_path_hashes_files_and_directory_trees_deterministically(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            first = root / "first"
            second = root / "second"
            (first / "nested").mkdir(parents=True)
            second.mkdir()
            (first / "b.txt").write_bytes(b"beta")
            (first / "nested" / "a.txt").write_bytes(b"alpha")
            (second / "nested").mkdir()
            (second / "nested" / "a.txt").write_bytes(b"alpha")
            (second / "b.txt").write_bytes(b"beta")

            self.assertEqual(hash_path(first / "b.txt"), hashlib.sha256(b"beta").hexdigest())
            self.assertEqual(hash_path(first), hash_path(second))
            (second / "b.txt").write_bytes(b"changed")
            self.assertNotEqual(hash_path(first), hash_path(second))

    def test_hash_path_rejects_symlinks(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            target = root / "target.txt"
            link = root / "link.txt"
            target.write_text("target", encoding="utf-8")
            try:
                link.symlink_to(target)
            except OSError as error:
                self.skipTest(f"符号链接不可用：{error}")
            with self.assertRaises(ValueError):
                hash_path(link)
            directory = root / "tree"
            directory.mkdir()
            (directory / "link.txt").symlink_to(target)
            with self.assertRaises(ValueError):
                hash_path(directory)

    def test_verify_artifact_reports_verified_missing_mismatch_and_invalid(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            output = root / "artifact.png"
            output.write_bytes(b"figure")
            value = artifact(path="artifact.png", sha256=hash_path(output))
            self.assertEqual(verify_artifact(value, root)["status"], "verified")
            self.assertEqual(verify_artifact(artifact(path="missing.png"), root)["status"], "missing")
            self.assertEqual(verify_artifact(artifact(path="artifact.png"), root)["status"], "hash_mismatch")
            self.assertEqual(verify_artifact({"path": "artifact.png"}, root)["status"], "invalid")


if __name__ == "__main__":
    unittest.main()
