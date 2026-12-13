#!/usr/bin/env python3
"""分類モデルの固定ファイルと、回ごとの実モデルが食い違っていないか確かめる。

見るもの:
1. configs/classifier-pin.yaml が読めて、pin と history の末尾が一致している。
2. 固定した日以降の分類した回（new > 0）の provenance.model.name が、その日の固定モデルと同じ。
3. 固定を変えた日（history の2件目以降）に、推移グラフのあるテーマの
   model_breaks（立場・論点の両方）へ、切り替え後の最初の回が記録されている。
   固定の履歴は書き換えない前提なので、history の先頭は「最初の固定」で、切り替えではない。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from classifier_pin import PIN_PATH, ModelPinError, load_history, load_pin  # noqa: E402

PUBLIC_UPDATES = ROOT / "data" / "verification" / "updates"


def _reports(public_root: Path) -> dict[str, list[tuple[str, dict[str, Any]]]]:
    by_topic: dict[str, list[tuple[str, dict[str, Any]]]] = {}
    for path in sorted(public_root.glob("*/*/report.json")):
        try:
            report = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(report, dict):
            by_topic.setdefault(path.parent.parent.name, []).append((path.parent.name, report))
    return by_topic


def _model_name(report: dict[str, Any]) -> str | None:
    model = (report.get("provenance") or {}).get("model")
    return str(model.get("name")) if isinstance(model, dict) and model.get("name") else None


def check(pin_path: Path = PIN_PATH, public_root: Path = PUBLIC_UPDATES,
          trend_themes: dict[str, Any] | None = None) -> list[str]:
    failures: list[str] = []
    try:
        pin = load_pin(pin_path)
    except ModelPinError as error:
        return [str(error)]
    history = load_history(pin_path)
    if not history:
        return ["classifier-pin.yaml の history が空です"]
    last = history[-1]
    if (last["model"], last["provider"], last["date"]) != (pin["model"], pin["provider"], pin["pinned_at"]):
        failures.append(
            "pin と history の末尾が一致しません。固定を変えたら history にも1行足してください"
            f"（pin={pin['provider']}/{pin['model']} {pin['pinned_at']} / 末尾={last['provider']}/{last['model']} {last['date']}）"
        )
    dates = [item["date"] for item in history]
    if dates != sorted(dates):
        failures.append("history の日付が古い順に並んでいません")

    reports = _reports(public_root)
    for topic, waves in reports.items():
        for date, report in waves:
            if date < history[0]["date"] or int(report.get("new", 0) or 0) <= 0:
                continue
            expected = [item for item in history if item["date"] <= date][-1]["model"]
            actual = _model_name(report)
            if actual != expected:
                failures.append(f"{topic} {date}: 実モデルが固定と違います（固定 {expected} / 記録 {actual}）")

    if trend_themes is None:
        sys.path.insert(0, str(ROOT / "scripts"))
        from build_trend_section import TREND_THEMES as trend_themes  # type: ignore[no-redef]
    for index, change in enumerate(history[1:], start=1):
        previous = history[index - 1]["model"]
        for topic, config in trend_themes.items():
            classified = [(d, _model_name(r)) for d, r in reports.get(topic, []) if int(r.get("new", 0) or 0) > 0 and _model_name(r)]
            before = [name for d, name in classified if d < change["date"]]
            after = [(d, name) for d, name in classified if d >= change["date"]]
            if not after:
                continue
            first_date, first_name = after[0]
            if (before[-1] if before else previous) == first_name:
                continue
            breaks = config.get("model_breaks", {})
            missing = [kind for kind in ("stance", "issue") if first_date not in breaks.get(kind, [])]
            if missing:
                failures.append(
                    f"{topic}: 固定を変えた後の最初の回 {first_date} が model_breaks の{'・'.join(missing)}にありません"
                )
    return failures


def main() -> int:
    failures = check()
    for failure in failures:
        print(f"NG {failure}")
    if failures:
        print(f"NG {len(failures)}件")
        return 1
    print("OK 分類モデルの固定と、回ごとの実モデルは一致しています")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
