from __future__ import annotations

import hashlib
from pathlib import Path
import struct
import tomllib
import unittest

from nlabsim.resources import icon_path, logo_path


class AssetTests(unittest.TestCase):
    def test_supplied_logo_is_preserved_exactly(self) -> None:
        logo = logo_path()
        self.assertTrue(logo.is_file())
        self.assertEqual(
            hashlib.sha256(logo.read_bytes()).hexdigest(),
            "0765c1d0260e3e39320566e69ddb585364000bae88dade4392df5ee5172c4daf",
        )

    def test_windows_icon_contains_multiple_sizes(self) -> None:
        data = icon_path().read_bytes()
        reserved, image_type, count = struct.unpack("<HHH", data[:6])
        self.assertEqual((reserved, image_type), (0, 1))
        self.assertGreaterEqual(count, 7)

    def test_package_data_includes_logo_and_icon(self) -> None:
        root = Path(__file__).resolve().parents[1]
        pyproject = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
        package_data = pyproject["tool"]["setuptools"]["package-data"]["nlabsim"]
        self.assertIn("assets/*.png", package_data)
        self.assertIn("assets/*.ico", package_data)


if __name__ == "__main__":
    unittest.main()
