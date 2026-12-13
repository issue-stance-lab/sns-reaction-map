#!/usr/bin/env python3
"""回ごとの分類モデルの実測一覧（読み取り専用）を Markdown で標準出力へ出す。

data/verification/updates/*/*/report.json の provenance.model.name を数える。何も書き換えない。
"""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def label(report: dict) -> str:
    pv = report.get("provenance")
    if not isinstance(pv, dict):
        return "（記録なし）"
    if "reused_waves" in pv and pv.get("model") is None:
        return "（複数回の畳み込み）"
    model = pv.get("model")
    if model is None:
        return "（新規0件・分類なし）" if int(report.get("new", 0) or 0) == 0 else "（モデル記録なし）"
    return str(model.get("name") or "（名前なし）")


def main() -> None:
    rows = []
    for path in sorted((ROOT / "data/verification/updates").glob("*/*/report.json")):
        r = json.loads(path.read_text(encoding="utf-8"))
        rows.append((path.parent.parent.name, path.parent.name, label(r), int(r.get("new", 0) or 0)))
    print("## A. 回ごとの一覧（テーマ・日付・モデル・新規件数）\n")
    print("| テーマ | 日付 | モデル | 新規件数 |\n|---|---|---|---:|")
    for t, d, m, n in sorted(rows, key=lambda x: (x[1], x[0])):
        print(f"| {t} | {d} | {m} | {n} |")
    print("\n## B. モデル別の集計\n")
    c, k = Counter(), Counter()
    first, last = {}, {}
    for t, d, m, n in rows:
        c[m] += 1; k[m] += n
        first[m] = min(first.get(m, d), d); last[m] = max(last.get(m, d), d)
    print("| モデル | 回数 | 新規件数 | 最初 | 最後 |\n|---|---:|---:|---|---|")
    for m, n in c.most_common():
        print(f"| {m} | {n} | {k[m]} | {first[m]} | {last[m]} |")
    print("\n## C. テーマごとの「同一モデルの連続区間」\n")
    by = defaultdict(list)
    for t, d, m, n in sorted(rows, key=lambda x: (x[0], x[1])):
        by[t].append((d, m, n))
    print("| テーマ | 区間 | モデル | 回数 | 新規件数 |\n|---|---|---|---:|---:|")
    for t, items in sorted(by.items()):
        run = [items[0]]
        for it in items[1:] + [None]:
            if it is not None and it[1] == run[0][1]:
                run.append(it); continue
            print(f"| {t} | {run[0][0]}〜{run[-1][0]} | {run[0][1]} | {len(run)} | {sum(x[2] for x in run)} |")
            if it is not None:
                run = [it]


if __name__ == "__main__":
    main()
