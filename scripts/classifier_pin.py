#!/usr/bin/env python3
"""分類モデルの固定（configs/classifier-pin.yaml）と、想定外モデルの検知。

`~/.hermes/config.yaml` の `model.default` が固定モデルと違えば、収集・分類の前に止める。
止めるときは `social-samples/updates/model-alerts.jsonl`（追記専用）へ1行残し、
人が読める一文を標準出力へ出す。モデル名が空・None・mixed の回は確定させない。
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
PIN_PATH = ROOT / "configs" / "classifier-pin.yaml"
ALERTS_RELATIVE = Path("social-samples") / "updates" / "model-alerts.jsonl"
UNUSABLE_NAMES = {"", "none", "null", "mixed", "unknown"}


class ModelPinError(ValueError):
    """想定外の分類モデル。"""


def load_pin(path: Path = PIN_PATH) -> dict[str, str]:
    if not path.is_file():
        raise ModelPinError(f"分類モデルの固定ファイルがありません: {path}")
    value = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    pin = value.get("pin") if isinstance(value, dict) else None
    if not isinstance(pin, dict):
        raise ModelPinError(f"{path.name} に pin がありません")
    result = {key: str(pin.get(key) or "").strip() for key in ("provider", "model", "pinned_at", "reason")}
    missing = [key for key, text in result.items() if not text]
    if missing:
        raise ModelPinError(f"{path.name} の pin に {'・'.join(missing)} がありません")
    return result


def load_history(path: Path = PIN_PATH) -> list[dict[str, str]]:
    value = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return [
        {key: str(item.get(key) or "").strip() for key in ("date", "provider", "model")}
        for item in (value.get("history") or [])
        if isinstance(item, dict)
    ]


def is_usable_model_name(name: Any) -> bool:
    return isinstance(name, str) and name.strip().lower() not in UNUSABLE_NAMES


def record_alert(root: Path, topic: str, date: str, *, expected: dict[str, str],
                 actual: dict[str, Any], stage: str, now: datetime | None = None) -> str:
    """model-alerts.jsonl へ1行追記し、人が読める一文を返す。"""
    message = (
        f"想定外の分類モデルを検知したため止めました（{topic} {date}）。"
        f"固定は {expected['provider']} / {expected['model']}、実際は "
        f"{actual.get('provider') or '提供元なし'} / {actual.get('name')!s} です。"
        f"意図した切り替えなら configs/classifier-pin.yaml を直し、推移グラフのあるテーマは model_breaks にも記録してください。"
    )
    entry = {
        "detected_at": (now or datetime.now()).isoformat(timespec="seconds"),
        "topic": topic,
        "date": date,
        "stage": stage,
        "expected": {"provider": expected["provider"], "model": expected["model"]},
        "actual": {"provider": actual.get("provider"), "model": actual.get("name")},
        "message": message,
    }
    path = root / ALERTS_RELATIVE
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return message


def enforce_pin(root: Path, topic: str, date: str, model: dict[str, Any] | None, *,
                stage: str, pin_path: Path = PIN_PATH, now: datetime | None = None) -> None:
    """実際に使うモデルが固定と違えば、記録して止める。`model` は provenance.model の形。"""
    pin = load_pin(pin_path)
    actual = model or {}
    name = actual.get("name")
    provider = str(actual.get("provider") or "").strip()
    if is_usable_model_name(name) and str(name).strip() == pin["model"] and provider == pin["provider"]:
        return
    message = record_alert(root, topic, date, expected=pin, actual=actual, stage=stage, now=now)
    print(f"NG {message}")
    raise ModelPinError(message)
