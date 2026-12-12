#!/usr/bin/env python3
"""Classify rental-restoration (賃貸の退去費用・原状回復) reactions with Hermes (DeepSeek V4.1 Flash via OpenCode Go) for the issue arena."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
from collections import Counter
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent.parent
ISSUES = {
    "敷金は戻るか",
    "借主と貸主の負担の線引き",
    "クリーニング特約",
    "退去時の立会い・手続き",
    "請求額・見積もりの妥当性",
    "争い方・相談先",
    "その他",
}
STANCES = {"借主の負担は重すぎる", "借主が負担するのが筋", "場合による", "中立・情報"}
INTENSITIES = {"low", "medium", "high"}
RISKS = {"low", "medium", "high"}


def prompt_for(batch: list[dict[str, Any]]) -> str:
    payload = [{"id": i, "text": re.sub(r"\s*\t?(START|END)\t?\s*", "", str(row.get("text") or ""))[:1200]} for i, row in enumerate(batch)]
    return f"""あなたは「賃貸住宅の退去費用・原状回復」に関するX投稿の分類者です。
次の投稿を、投稿者自身の主張に基づいて1投稿1分類してください。

背景:
賃貸住宅を退去するとき、借主が敷金から差し引かれたり追加で請求されたりする費用（原状回復・ハウスクリーニング・修繕）の負担をめぐる話題。
国土交通省のガイドラインは、通常の使用による損耗や経年劣化は貸主負担、借主の故意・過失や通常を超える使用による損耗は借主負担を基本とする。
特約で借主負担とする契約も多く、その有効性や金額、請求の内訳、立会いのやり方がしばしば争われる。
借主は「高すぎる」「ガイドラインと違う」と批判し、貸主・管理側は「契約どおり」「汚損・破損は借主の責任」と主張する。どちらかに寄らず、投稿者本人の主張だけを見る。

重要:
- 引用・批判対象の意見を投稿者本人の意見と混同しない。
- is_relevantは賃貸の退去費用・原状回復・敷金・退去時の清掃や修繕の負担に関係すればtrue。広告・求人・不動産物件の宣伝は関連ありでも意見ではない。
- is_opinionは投稿者自身の評価・主張・体験に基づく不満や納得が読み取れる場合だけtrue。
- ニュース共有・告知・宣伝だけならis_relevant=true、is_opinion=false、stanceは「中立・情報」。
- 無関係ならis_relevant=false、is_opinion=false、main_issueは「その他」、stanceは「中立・情報」。
- raw本文をsummaryへ転載せず、攻撃的表現を中和して50字以内で要約する。
- 複数論点がある場合は、投稿の主眼をmain_issueにする。

main_issue（完全一致7択）:
1. 敷金は戻るか ─ 敷金の返還の有無・金額、精算の時期、敷金ゼロ物件、保証金・敷引き
2. 借主と貸主の負担の線引き ─ 通常損耗・経年劣化と故意過失の区別、ガイドライン、壁紙・床・設備、喫煙・ペット、入居年数による減価
3. クリーニング特約 ─ ハウスクリーニング代や退去時清掃の特約が有効か、金額が妥当か、契約時の説明
4. 退去時の立会い・手続き ─ 立会いの有無・進め方、署名、写真・入居時の記録、鍵の返却、連絡の期限
5. 請求額・見積もりの妥当性 ─ 高額請求、内訳・単価、見積もりが高いと感じる、相見積もり、業者の囲い込み
6. 争い方・相談先 ─ 減額交渉、消費生活センター、少額訴訟、弁護士、支払うべきかの判断
7. その他 ─ 上記に当てはまらない、論点不明、無関係

stance（完全一致4択）:
- 借主の負担は重すぎる ─ 請求が不当・高すぎる、ガイドラインや通常損耗の考え方に反する、借主負担を減らすべきと主張する
- 借主が負担するのが筋 ─ 汚損・破損・特約は借主が負担するのが当然、貸主・管理側の請求は妥当と主張する
- 場合による ─ 状況・契約・損耗の程度しだいで、どちらとも言い切らず条件を付ける
- 中立・情報 ─ ニュース・情報共有・宣伝、または立場が不明

intensity: low / medium / high
risk: low / medium / high
confidence: 0から1

JSON配列だけを返してください。各要素は必ず次のキーを持ち、idは入力と一致させてください:
{{"id":0,"is_relevant":true,"is_opinion":true,"main_issue":"請求額・見積もりの妥当性","stance":"借主の負担は重すぎる","intensity":"high","summary":"壁紙全面の張り替え代を請求され内訳に納得できない","reason":"...","confidence":0.85,"article_usable":true,"risk":"low"}}

入力:
{json.dumps(payload, ensure_ascii=False)}
"""


def parse_response(text: str, expected: int) -> list[dict[str, Any]]:
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.I)
    match = re.search(r"\[[\s\S]*\]", cleaned)
    if not match:
        raise ValueError("Hermes response did not contain a JSON array")
    rows = json.loads(match.group(0))
    if not isinstance(rows, list) or len(rows) != expected:
        raise ValueError(f"expected {expected} classifications, got {len(rows) if isinstance(rows, list) else type(rows)}")
    rows.sort(key=lambda row: int(row.get("id", -1)))
    for idx, row in enumerate(rows):
        if row.get("id") != idx:
            raise ValueError(f"missing or duplicate id around {idx}")
        if row.get("main_issue") not in ISSUES:
            raise ValueError(f"invalid main_issue: {row.get('main_issue')!r}")
        if row.get("stance") not in STANCES:
            raise ValueError(f"invalid stance: {row.get('stance')!r}")
        if row.get("intensity") not in INTENSITIES:
            raise ValueError(f"invalid intensity: {row.get('intensity')!r}")
        if row.get("risk") not in RISKS:
            raise ValueError(f"invalid risk: {row.get('risk')!r}")
        row["is_relevant"] = bool(row.get("is_relevant"))
        row["is_opinion"] = bool(row.get("is_opinion"))
        row["article_usable"] = bool(row.get("article_usable"))
        if not row["is_relevant"]:
            row["is_opinion"] = False
            row["main_issue"] = "その他"
            row["stance"] = "中立・情報"
            row["article_usable"] = False
        elif not row["is_opinion"]:
            row["stance"] = "中立・情報"
        row["confidence"] = max(0.0, min(1.0, float(row.get("confidence", 0))))
        row.pop("id", None)
    return rows


def classify(batch: list[dict[str, Any]]) -> list[dict[str, Any]]:
    prompt = prompt_for(batch)
    last_error: Exception | None = None
    for _ in range(2):
        result = subprocess.run(
            ["hermes", "--oneshot", prompt],
            cwd=ROOT,
            text=True,
            capture_output=True,
            check=False,
        )
        if result.returncode:
            last_error = RuntimeError(result.stderr.strip() or f"Hermes exited {result.returncode}")
            continue
        try:
            if result.stdout.lstrip().startswith("HTTP "):
                # Upstream refusal (e.g. "[400] ... considered high risk") is printed
                # with exit 0; its "[400]" would otherwise be parsed as a JSON array.
                raise RuntimeError(f"Hermes upstream error: {result.stdout.strip()[:200]}")
            return parse_response(result.stdout, len(batch))
        except (ValueError, json.JSONDecodeError) as exc:
            last_error = exc
            prompt += f"\n前回の出力エラー: {exc}。説明なしの正しいJSON配列だけを再出力してください。"
    raise RuntimeError(f"Hermes batch failed: {last_error}")


def write_markdown(rows: list[dict[str, Any]], path: Path) -> None:
    relevant = [row for row in rows if row["classification"]["is_relevant"]]
    opinions = [row for row in relevant if row["classification"]["is_opinion"]]
    issue_counts = Counter(row["classification"]["main_issue"] for row in opinions)
    stance_counts = Counter(row["classification"]["stance"] for row in opinions)
    lines = [
        "# 賃貸の退去費用 Hermes 論点分類",
        "",
        f"- 分類件数: {len(rows)}",
        f"- 関連投稿: {len(relevant)}",
        f"- 意見投稿: {len(opinions)}",
        "- 注意: 取得したSNS投稿サンプルの分類であり、世論調査ではありません。",
        "",
        "## 論点別件数（意見投稿）",
        "",
        *[f"- {key}: {issue_counts.get(key, 0)}" for key in sorted(ISSUES)],
        "",
        "## スタンス別件数（意見投稿）",
        "",
        *[f"- {key}: {stance_counts.get(key, 0)}" for key in sorted(STANCES)],
        "",
        "## 要レビュー例（confidence低い順）",
        "",
    ]
    for row in sorted(rows, key=lambda item: float(item["classification"]["confidence"]))[:20]:
        c = row["classification"]
        lines.extend([
            f"### {c['main_issue']} / {c['stance']} / confidence {c['confidence']}",
            "",
            f"- 要約: {c['summary']}",
            f"- 理由: {c['reason']}",
            f"- URL: {row.get('url') or 'なし'}",
            "",
        ])
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_report(rows: list[dict[str, Any]], path: Path) -> None:
    """Markdown summary of classified rows, noting posts the provider refused."""
    classified = [row for row in rows if not row["classification"].get("error")]
    write_markdown(classified, path)
    refused = len(rows) - len(classified)
    if refused:
        with path.open("a") as handle:
            handle.write(f"\n- 提供元に拒否され未分類: {refused}件（本文確認で扱いを決める）\n")


def classify_or_split(batch: list[dict[str, Any]], **kwargs: Any) -> list[dict[str, Any]]:
    """Retry a failed batch one post at a time (same model, same prompt).

    Hermes occasionally returns fewer items than asked for a particular batch,
    and asking again with the same batch reproduces it (henoko 2026-09-23).
    """
    try:
        return classify(batch, **kwargs)
    except RuntimeError as exc:
        if len(batch) == 1 and "upstream error" not in str(exc):
            raise
        print(f"batch of {len(batch)} failed; retrying one by one", flush=True)
        labels: list[dict[str, Any]] = []
        for row in batch:
            try:
                labels.extend(classify([row], **kwargs))
            except RuntimeError as exc:
                # The provider refuses some posts outright ("considered high risk").
                # Keep the post with an error label instead of dropping it; refresh_topic
                # tolerates up to 10% error rows and a human reviews them before publishing.
                if "upstream error" not in str(exc):
                    raise
                print(f"upstream refused one post: {exc}", flush=True)
                labels.append({"error": f"upstream_refused: {exc}"})
        return labels


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--markdown", type=Path)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--batch-size", type=int, default=12)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()

    source = json.loads(args.input.read_text(encoding="utf-8"))
    if args.limit:
        source = source[: args.limit]
    completed: list[dict[str, Any]] = []
    if args.resume and args.output.exists():
        completed = json.loads(args.output.read_text(encoding="utf-8"))
    start = len(completed)
    if start > len(source):
        raise ValueError("resume output is longer than input")

    for offset in range(start, len(source), args.batch_size):
        batch = source[offset: offset + args.batch_size]
        labels = classify_or_split(batch)
        for original, label in zip(batch, labels):
            row = dict(original)
            row["classification"] = label
            completed.append(row)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(completed, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"classified {len(completed)}/{len(source)}", flush=True)

    if args.markdown:
        write_report(completed, args.markdown)
        print(f"Markdown written to {args.markdown}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
