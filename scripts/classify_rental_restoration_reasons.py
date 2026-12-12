#!/usr/bin/env python3
"""賃貸の退去費用: 立場が借主側・貸主側の意見に、理由の区分（固定の4つ＋その他）を付ける。

使い方:
    python3 scripts/classify_rental_restoration_reasons.py
      --input social-samples/rental-restoration_hermes_arena_classified.json
      --output social-samples/rental-restoration_reasons.json

分類は hermes（既定のモデル: DeepSeek V4.1 Flash / OpenCode Go）で行う。理由の区分と文言は
configs/rental-restoration-content.json の reasons を唯一の定義にする。
出力は {tweet_id: 区分コード（B1〜B4・L1〜L4・X）}。投稿本文は書かない。
あわせて、数字の出所の検査（scripts/verify_number_provenance.py）が読む結合記録
social-samples/rental-restoration_reason_records.json を、分類結果と区分から作り直す（本文なし）。
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
CONTENT = ROOT / "configs" / "rental-restoration-content.json"
SIDE_OF_STANCE = {"借主の負担は重すぎる": "tenant", "借主が負担するのが筋": "landlord"}


def load_reasons() -> dict[str, list[dict[str, str]]]:
    return json.loads(CONTENT.read_text(encoding="utf-8"))["reasons"]


def clean(text: str) -> str:
    return re.sub(r"\s*\t?(START|END)\t?\s*", "", str(text or ""))[:1200]


def prompt_for(batch: list[dict[str, Any]], side: str, reasons: list[dict[str, str]]) -> str:
    payload = [{"id": i, "text": clean(row.get("text"))} for i, row in enumerate(batch)]
    options = "\n".join(f'- {r["code"]} {r["name"]}' for r in reasons)
    who = "借主の負担は重すぎる（借主の側に立つ）" if side == "tenant" else "借主が負担するのが筋（貸主・管理側の請求を妥当とする）"
    return f"""あなたは賃貸住宅の退去費用に関するX投稿の分類者です。
次の投稿は、すべて「{who}」という立場と判定された意見です。
投稿者自身が挙げている理由を、次の選択肢から1つだけ選んでください。どれにも当てはまらない、または理由が読み取れないときは X を選びます。
{options}
- X 上のどれにも当てはまらない、または理由が読み取れない

JSON配列だけを返してください。各要素は {{"id":0,"code":"B1"}} の形で、idは入力と一致させてください。

入力:
{json.dumps(payload, ensure_ascii=False)}
"""


def parse(text: str, expected: int, valid: set[str]) -> list[str]:
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.I)
    match = re.search(r"\[[\s\S]*\]", cleaned)
    if not match:
        raise ValueError("JSON配列が見つかりません")
    rows = json.loads(match.group(0))
    if not isinstance(rows, list) or len(rows) != expected:
        raise ValueError(f"件数が {expected} 件ではありません")
    rows.sort(key=lambda r: int(r.get("id", -1)))
    codes = []
    for idx, row in enumerate(rows):
        if row.get("id") != idx or row.get("code") not in valid:
            raise ValueError(f"id または code が不正です: {row!r}")
        codes.append(row["code"])
    return codes


def classify(batch: list[dict[str, Any]], side: str, reasons: list[dict[str, str]]) -> list[str]:
    valid = {r["code"] for r in reasons} | {"X"}
    prompt = prompt_for(batch, side, reasons)
    last: Exception | None = None
    for _ in range(3):
        result = subprocess.run(["hermes", "--oneshot", prompt], cwd=ROOT, text=True, capture_output=True, check=False)
        if result.returncode or result.stdout.lstrip().startswith("HTTP "):
            last = RuntimeError(result.stderr.strip() or result.stdout.strip()[:200])
            continue
        try:
            return parse(result.stdout, len(batch), valid)
        except (ValueError, json.JSONDecodeError) as exc:
            last = exc
            prompt += f"\n前回の出力エラー: {exc}。説明なしの正しいJSON配列だけを再出力してください。"
    if len(batch) > 1:
        return [classify([row], side, reasons)[0] for row in batch]
    raise RuntimeError(f"分類に失敗: {last}")


def write_records(records: list[dict[str, Any]], done: dict[str, str], path: Path) -> int:
    """理由の区分を付けた意見だけを、論点・立場・理由の組にして書く。X（読み取れない）は入れない。"""
    names = {r["code"]: r["name"] for side in load_reasons().values() for r in side}
    out = []
    for row in records:
        code = done.get(str(row["tweet_id"]))
        if not code or code == "X":
            continue
        c = row["classification"]
        out.append({"tweet_id": str(row["tweet_id"]), "main_issue": c["main_issue"], "stance": c["stance"],
                    "reason": names[code], "issue_reason": f'{c["main_issue"]}／{names[code]}'})
    path.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return len(out)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--batch-size", type=int, default=12)
    args = parser.parse_args()

    reasons = load_reasons()
    records = json.loads(args.input.read_text(encoding="utf-8"))
    done: dict[str, str] = json.loads(args.output.read_text(encoding="utf-8")) if args.output.exists() else {}
    for stance, side in SIDE_OF_STANCE.items():
        rows = [r for r in records
                if r["classification"].get("is_relevant") and r["classification"].get("is_opinion")
                and r["classification"].get("stance") == stance and str(r["tweet_id"]) not in done]
        for offset in range(0, len(rows), args.batch_size):
            batch = rows[offset: offset + args.batch_size]
            for row, code in zip(batch, classify(batch, side, reasons[side])):
                done[str(row["tweet_id"])] = code
            args.output.write_text(json.dumps(done, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
            print(f"{stance}: {len(done)} 件", flush=True)
    n = write_records(records, done, args.output.with_name("rental-restoration_reason_records.json"))
    print(f"結合記録: {n} 件", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
