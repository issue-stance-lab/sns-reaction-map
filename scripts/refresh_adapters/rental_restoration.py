"""賃貸の退去費用（原状回復）の更新 adapter。

このテーマは当面 `page_update_mode: manual`。理由は、ページの「理由」の区分づけ
（scripts/classify_rental_restoration_reasons.py）が、更新の候補ツリーの外にある別工程だから。
新しい収集回の理由が付いていないまま候補を作ると、理由の件数が古いまま残る。
そのため build() は止まって、手で更新する手順（themes/rental-restoration.md）へ案内する。

finalize() は、公開JSONを作り直したあとにページの件数を貼り直す。
ページ生成器は同じ入力で2回流しても差分が出ない（tests と verify で確認済み）。
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

TOPIC = "rental-restoration"
PAGE = Path("docs/rental-restoration-reaction-map.html")


def build(root: Path, stage: Path, current_date: str) -> dict[Path, Path]:
    raise ValueError(
        "賃貸の退去費用は当面、手動更新です。収集→分類→理由の区分づけ"
        "（classify_rental_restoration_reasons.py）→ build_rental_restoration_page.py の順に、"
        "themes/rental-restoration.md の手順で進めてください"
    )


def finalize(root: Path, current_date: str) -> None:
    """公開JSONの更新後に、ページを同じ入力から作り直して件数をそろえる。"""
    subprocess.run([sys.executable, str(root / "scripts" / "build_rental_restoration_page.py")], cwd=root, check=True)
