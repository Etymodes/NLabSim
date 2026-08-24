from __future__ import annotations

from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


class UiSourceTests(unittest.TestCase):
    def test_import_confirmation_is_not_attached_to_export(self) -> None:
        source = (ROOT / "nlabsim" / "ui.py").read_text(encoding="utf-8")
        export_block = source[source.index("    def export_data") : source.index("    def import_data")]
        import_block = source[source.index("    def import_data") : source.index("\n\n\ndef preview")]
        self.assertNotIn("确认导入", export_block)
        self.assertIn("确认导入", import_block)
        self.assertLess(import_block.index("QMessageBox.question"), import_block.index("self.store.import_from"))

    def test_meeg_worker_uses_qprocess_and_commits_only_after_manifest_validation(self) -> None:
        source = (ROOT / "nlabsim" / "ui.py").read_text(encoding="utf-8")
        start = source.index("    def run_meeg_analysis")
        stop = source.index("    def export_data", start)
        block = source[start:stop]
        self.assertIn("QProcess(self)", block)
        self.assertIn('"nlabsim.mne_worker"', block)
        self.assertNotIn("shell=True", block)
        self.assertNotIn("subprocess", block)
        self.assertLess(block.index("validate_artifacts"), block.index("self.store.save"))
        self.assertIn("未写入实验记录", block)

    def test_eeg_player_uses_background_worker_and_keeps_brain_region_boundary(self) -> None:
        player = (ROOT / "nlabsim" / "eeg_player.py").read_text(encoding="utf-8")
        self.assertIn("QProcess(self)", player)
        self.assertIn('"nlabsim.eeg_player_worker"', player)
        self.assertNotIn("import mne", player)
        self.assertNotIn("import numpy", player)
        self.assertIn("单个电极不等同于皮层脑区", player)
        self.assertIn("脑区解释需源定位", player)


if __name__ == "__main__":
    unittest.main()
