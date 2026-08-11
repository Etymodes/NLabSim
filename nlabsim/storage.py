from __future__ import annotations

import json
import os
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

from .model import copy_state, default_state, merge_missing_catalog_projects


def default_data_path() -> Path:
    local_app_data = os.environ.get("LOCALAPPDATA")
    root = Path(local_app_data) if local_app_data else Path.home() / ".local" / "share"
    return root / "NLabSim" / "data.json"


class JsonStore:
    def __init__(self, path: Path | None = None) -> None:
        self.path = Path(path) if path else default_data_path()

    def load(self) -> dict[str, Any]:
        if not self.path.exists():
            state = default_state()
            self.save(state)
            return state
        try:
            with self.path.open("r", encoding="utf-8") as handle:
                original = json.load(handle)
        except (UnicodeError, json.JSONDecodeError):
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
            backup = self.path.with_name(f"{self.path.stem}.corrupt-{stamp}{self.path.suffix}")
            shutil.copy2(self.path, backup)
            state = default_state()
            self.save(state)
            return state
        try:
            state = merge_missing_catalog_projects(original)
        except ValueError as error:
            raise ValueError(f"数据文件校验失败，原文件未改写：{error}") from error
        if state != original:
            self.save(state)
        return state

    def save(self, state: dict[str, Any]) -> None:
        validated = copy_state(state)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(self.path.suffix + ".tmp")
        with temporary.open("w", encoding="utf-8", newline="\n") as handle:
            json.dump(validated, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, self.path)

    def export_to(self, destination: Path, state: dict[str, Any]) -> None:
        destination = Path(destination)
        destination.parent.mkdir(parents=True, exist_ok=True)
        with destination.open("w", encoding="utf-8", newline="\n") as handle:
            json.dump(copy_state(state), handle, ensure_ascii=False, indent=2)
            handle.write("\n")

    def import_from(self, source: Path) -> dict[str, Any]:
        with Path(source).open("r", encoding="utf-8") as handle:
            state = merge_missing_catalog_projects(json.load(handle))
        if self.path.exists():
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
            backup = self.path.with_name(
                f"{self.path.stem}.before-import-{stamp}{self.path.suffix}"
            )
            shutil.copy2(self.path, backup)
        self.save(state)
        return state
