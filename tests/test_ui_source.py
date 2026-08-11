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


if __name__ == "__main__":
    unittest.main()
