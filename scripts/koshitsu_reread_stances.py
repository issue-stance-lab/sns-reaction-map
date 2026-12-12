#!/usr/bin/env python3
"""皇室典範の再読明細ごとの立場を、正典から写した対応表にする（本文・tweet_id は書かない）。

最初の1画面（scripts/first_view.py）が「両側の一番多い理由」を立場別に数えるために読む。
henoko_reread_stances.py と同じ考え方。データ更新で再読明細が増えたら実行し直す。

    python3 scripts/koshitsu_reread_stances.py
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
THEME = "koshitsu-tenpakai"
REREAD = ROOT / "data" / f"{THEME}_issues-reread.json"
OUT = ROOT / "data" / f"{THEME}_reread-stances.json"


def main() -> int:
    themes = yaml.safe_load((ROOT / "THEMES.yaml").read_text(encoding="utf-8"))["themes"]
    canonical = ROOT / themes[THEME]["sample_file"]
    data = json.loads(canonical.read_text(encoding="utf-8"))
    rows = data if isinstance(data, list) else next(v for v in data.values() if isinstance(v, list))
    by_key = {hashlib.sha256(str(r["tweet_id"]).encode()).hexdigest(): r for r in rows}
    items = json.loads(REREAD.read_text(encoding="utf-8"))["items"]
    stances = {}
    for item in items:
        record = by_key[item["post_key"]]["classification"]
        if record["main_issue"] != item["main_issue"]:
            raise SystemExit(f"再読明細と正典で論点が違います: {item['post_key'][:12]}")
        stances[item["post_key"]] = record["stance"]
    OUT.write_text(json.dumps({"theme_id": THEME, "count": len(stances), "stances": stances},
                              ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(f"{OUT.name}: {len(stances)}件")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
