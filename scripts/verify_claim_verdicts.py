#!/usr/bin/env python3
"""一次資料照合の内部判定語と、主張ごとの投稿件数の出所を検査する。

件数は3か所に現れる。人が確定した正典 `data/{theme}_claim_posts.json`、ページ生成時に
書き出す写し `data/verification/{theme}-claims.json`、公開JSONの `matched_post_count`。
片方だけ更新すると、ページと公開JSONで違う数字が出る（AdSense3回目の不承認と同じ壊れ方）。
"""
from __future__ import annotations

import ast
import datetime as dt
import json
from collections import Counter
from pathlib import Path

from public_registry_common import CLAIM_AUDIT_SOURCES, PENDING_CLAIM_AUDIT_SOURCES, build_claim_verification
from claim_assessment import validate_assessment

ROOT = Path(__file__).resolve().parents[1]
ALLOWED = {"fact", "gap", "miss"}
# この日数以上遅れたテーマは、次回の定期更新（DATA_REFRESH.md）に合わせて
# 主張の該当件数を読み直す（課題99、オーナー決定2026-09-28）。
COVERAGE_WARN_DAYS = 30
LEGACY_CONSTITUTIONAL = {
    "原典にある": "fact",
    "原典とずれる": "gap",
    "原典にたどり着けず": "miss",
}
# 公開データ生成と監視で同じ登録を使う。別々の一覧では、後から追加された
# 生成AIのように公開済みの主張が件数検査・照合遅れ警告の両方から漏れる（課題99）。
SOURCES = {
    theme: (source[0], source[1])
    for theme, source in CLAIM_AUDIT_SOURCES.items()
}


def read_literal(path: Path, variable: str):
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == variable for target in node.targets
        ):
            return ast.literal_eval(node.value)
    raise ValueError(f"{path}: {variable} がリテラルとして見つかりません")


def read_checks(path: Path, variable: str) -> list[dict]:
    value = read_literal(path, variable)
    if isinstance(value, list):
        return value
    raise ValueError(f"{path}: {variable} がリテラルのリストではありません")


def canonical_claim_counts(theme: str) -> dict[str, int]:
    """人が確定した投稿IDの正典から、主張ごとの件数を数える。

    テーマごとに形式が3種類ある。どれかを覚えて判断せず、読んだ構造で分岐する。

    - {"claims": {主張: [id, ...]}}                     自転車・消費税・高齢者・副首都
    - {"claims": [{"id": 主張, "tweet_ids": [...]}, ...]} 憲法
    - {主張: {"tweet_ids": [...]}}                       皇室典範
    """
    raw = json.loads(claim_posts_path(theme).read_text(encoding="utf-8"))
    claims = raw.get("claims")
    if isinstance(claims, dict):
        return {key: len(ids) for key, ids in claims.items()}
    if isinstance(claims, list):
        return {item["id"]: len(item["tweet_ids"]) for item in claims}
    return {
        key: len(value["tweet_ids"])
        for key, value in raw.items()
        if isinstance(value, dict) and "tweet_ids" in value
    }


def claim_posts_path(theme: str) -> Path:
    return ROOT / "data" / f"{theme}_claim_posts.json"


def audit_legacy_words() -> list[str]:
    """確定データに旧語彙が残っていないか見る（段階1で憲法の1ファイルだけ残っていた）。"""
    errors = []
    for theme in SOURCES:
        if theme in PENDING_CLAIM_AUDIT_SOURCES:
            text = json.dumps(build_claim_verification(theme), ensure_ascii=False)
        else:
            text = claim_posts_path(theme).read_text(encoding="utf-8")
        found = sorted(word for word in LEGACY_CONSTITUTIONAL if f'"{word}"' in text)
        if found:
            errors.append(f"{theme}: 確定データに旧判定語が残っています: {found}")
    return errors


def verification_claim_counts(theme: str) -> dict[str, int]:
    rows = json.loads((ROOT / "data" / "verification" / f"{theme}-claims.json").read_text(encoding="utf-8"))
    counts = dict.fromkeys(canonical_claim_counts(theme), 0)
    counts.update(Counter(row["claim"] for row in rows))
    return counts


def public_path(theme: str) -> Path:
    return ROOT / "data" / "public" / "themes" / f"{theme}.json"


def public_claim_counts(theme: str) -> dict[str, int]:
    data = json.loads(public_path(theme).read_text(encoding="utf-8"))
    return {c["id"]: c["matched_post_count"] for c in data["claim_verification"]["claims"]}


def _coverage_gaps() -> list[dict]:
    """テーマごとに、照合の確認日が公開データの期間末よりどれだけ遅れているかを返す。

    ページの「意見◯◯件」は定例更新のたびに機械が数え直すが、主張ごとの該当件数は
    人が読んだ時点で止まる。片方だけ動くので、同じページに範囲の違う数字が並ぶ。
    課題54 段階3のレビューで実測した（993件時点の照合が1139件のページに載りかけた）。

    件数の3か所突き合わせ（audit_counts）はこのズレを見つけられない。3か所とも
    同じ確定データから作るため、仲良く一致してしまう。

    本来は公開データ契約へ「照合が対象にした期間」を持たせる（課題54の残課題）。
    それまでの暫定として、確認日 checked_on を読んだ範囲の代わりに使う。
    """
    gaps: list[dict] = []
    for theme in SOURCES:
        data = json.loads(public_path(theme).read_text(encoding="utf-8"))
        checked_on = (data.get("claim_verification") or {}).get("checked_on")
        period_end = (data.get("collection_period") or {}).get("end")
        if not checked_on or not period_end:
            continue
        if checked_on < period_end:
            days = (dt.date.fromisoformat(period_end) - dt.date.fromisoformat(checked_on)).days
            gaps.append({"theme": theme, "checked_on": checked_on, "period_end": period_end, "days": days})
    return gaps


def coverage_warnings() -> list[str]:
    """人が読んだ範囲が、ページの母数に追いついているかを見る（警告のみ・全件）。

    読み直しの範囲はオーナー判断が要るため、遅れの大小によらず全テーマを出す。
    ここでは止めない（exit codeは変えない）。ダッシュボードの異常検知には
    `coverage_findings()`（COVERAGE_WARN_DAYS以上だけに絞ったもの）を使う。
    """
    return [
        f"{g['theme']}: 照合の確認日 {g['checked_on']} が公開データの期間末 {g['period_end']} より前です"
        f"（{g['days']}日遅れ。増えた投稿を主張へ読み足していない可能性）"
        for g in _coverage_gaps()
    ]


def coverage_findings() -> list[dict]:
    """管理ダッシュボードの異常検知向け（課題99）。

    `coverage_warnings()`は遅れの大小を問わず全テーマを出す（定期収集のたびに
    必ず何件か出るため、ダッシュボードにそのまま载せると常時警告状態になり
    読まれなくなる）。ここでは COVERAGE_WARN_DAYS 日以上遅れたテーマだけを、
    実際に読み直しを計画すべき対象として返す。
    """
    return [
        {
            "tone": "warn",
            "title": f"{g['theme']}: クレーム監査（主張の事実確認）が{g['days']}日遅れています",
            "detail": (
                f"照合の確認日 {g['checked_on']} が公開データの期間末 {g['period_end']} より"
                f"{g['days']}日前のままです。次回の定期更新に合わせて、主張の該当件数を"
                "読み直してください（課題99）。"
            ),
        }
        for g in _coverage_gaps()
        if g["days"] >= COVERAGE_WARN_DAYS
    ]


def audit_counts() -> list[str]:
    errors: list[str] = []
    for theme in SOURCES:
        if theme in PENDING_CLAIM_AUDIT_SOURCES:
            verified = build_claim_verification(theme)
            canon = {item["id"]: item["matched_post_count"] for item in verified["claims"]}
            sources = (("公開JSON", public_claim_counts(theme)),)
        else:
            canon = canonical_claim_counts(theme)
            sources = (("data/verification", verification_claim_counts(theme)),
                       ("公開JSON", public_claim_counts(theme)))
        for name, actual in sources:
            if actual != canon:
                only_canon = {k: v for k, v in canon.items() if actual.get(k) != v}
                errors.append(f"{theme}: {name} の件数が人の確定データと一致しません: {only_canon}")
    return errors


def audit() -> tuple[dict[str, int], list[str]]:
    counts: dict[str, int] = {}
    errors: list[str] = []
    for theme, (relative, variable) in SOURCES.items():
        if theme in PENDING_CLAIM_AUDIT_SOURCES:
            checks = build_claim_verification(theme)["claims"]
        else:
            checks = read_checks(ROOT / relative, variable)
        counts[theme] = len(checks)
        for index, check in enumerate(checks, start=1):
            verdict = check.get("verdict")
            try:
                validate_assessment(check)
            except ValueError as exc:
                errors.append(f"{theme} #{index}: {exc}")
    constitutional_labels = read_literal(
        ROOT / "scripts/build_constitutional_process_sections.py", "VERDICT_LABEL"
    )
    if constitutional_labels != {code: label for label, code in LEGACY_CONSTITUTIONAL.items()}:
        errors.append("constitutional-amendment: 既存の日本語表示ラベルとの写像が一致しません")
    errors.extend(audit_counts())
    errors.extend(audit_legacy_words())
    return counts, errors


def main() -> int:
    counts, errors = audit()
    total = sum(counts.values())
    for theme, count in counts.items():
        print(f"{theme}: {count}主張")
    print(f"合計: {total}主張")
    if errors:
        print("NG")
        print("\n".join(errors))
        return 1
    # テーマ数は SOURCES から数える（固定文字列にすると登録追加のたびに古くなる）
    print(f"OK: {len(SOURCES)}テーマの資料照合は fact / gap / miss、条件・評価の説明には正誤判定なし")
    print("OK: 主張ごとの件数が 正典 / data\u002fverification / 公開JSON で一致")
    print("OK: 確定データに旧判定語が残っていない")
    warnings = coverage_warnings()
    if warnings:
        print(f"警告 {len(warnings)}件: 照合が公開母数に追いついていません（終了コードは変えません）")
        print("\n".join(f"  - {w}" for w in warnings))
        findings = coverage_findings()
        if findings:
            print(f"  うち{len(findings)}件は{COVERAGE_WARN_DAYS}日以上の遅れ → 管理ダッシュボードにも表示されます（TASK_BOARD.md 課題99）")
        print("  それ未満は経過観察。読み直す頻度・範囲の基準はTASK_BOARD.md 課題99を参照")
    else:
        print("OK: 照合の確認日が全テーマで公開データの期間末に追いついている")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
