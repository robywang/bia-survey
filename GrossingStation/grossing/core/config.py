"""讀取 / 儲存 config.json。所有相對路徑以專案根目錄為基準。"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = ROOT / "config.json"


class Config(dict):
    def path(self, key: str) -> Path:
        p = Path(self[key])
        p = p if p.is_absolute() else ROOT / p
        p.mkdir(parents=True, exist_ok=True)
        return p

    def save(self) -> None:
        CONFIG_PATH.write_text(json.dumps(self, ensure_ascii=False, indent=2), encoding="utf-8")


def load_config() -> Config:
    return Config(json.loads(CONFIG_PATH.read_text(encoding="utf-8")))
