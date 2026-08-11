from __future__ import annotations

from pathlib import Path


ASSET_DIRECTORY = Path(__file__).resolve().parent / "assets"


def logo_path() -> Path:
    return ASSET_DIRECTORY / "nlabsim-logo.png"


def icon_path() -> Path:
    return ASSET_DIRECTORY / "nlabsim.ico"
