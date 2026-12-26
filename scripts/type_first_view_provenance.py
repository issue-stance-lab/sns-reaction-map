"""型のページ（scripts/<テーマ>_type_page.py）の最初の1画面・両側の理由を、公開データ・設定から作り直して照合する共通部品。

旧形式のページの最初の1画面は、scripts/first_view.py の verified_selectors が「公開データから作り直した結果と一致するか」で確かめていた。
型のページは最初の1画面を型の側が持つので、同じ作り直し（first_view.render）の結果と、型のページの次の部品を突き合わせる。
- #top-reasons … 両側の一番多い理由（見出し・件数・本文）
- #first-view … 結論の印・状態の文
- #vote … 最初の投票の選択肢（番号・ラベル・反対側）
"""
from __future__ import annotations

import re
from pathlib import Path

from bs4 import BeautifulSoup


def _text(e) -> str:
    return re.sub(r"\s+", " ", e.get_text(" ", strip=True)).replace(" ", "") if e else ""


def verify(source: str, root: Path, topic: str, label: str) -> dict[str, str]:
    try:
        import first_view  # noqa: PLC0415
    except ImportError:
        from scripts import first_view  # type: ignore[no-redef]  # noqa: PLC0415

    root = Path(root)
    soup = BeautifulSoup(source, "html.parser")
    expected = BeautifulSoup(first_view.render(root, topic, source), "html.parser")
    want = [(a["data-fv-side"], _text(a.select_one("small")), _text(a.select_one("strong")), _text(a.select_one("p")))
            for a in expected.select("article.fv-reason")]
    got = [(a["data-fv-side"], _text(a.select_one("small")), _text(a.select_one("strong")), _text(a.select_one("p")))
           for a in soup.select("#top-reasons article.fv-reason")]
    if not want or want != got:
        raise ValueError(f"{label}（型）: 両側の一番多い理由が、作り直した結果と違います: ページ {got} / 作り直し {want}")
    badge = _text(expected.select_one(".fv-status b"))
    status = _text(expected.select_one(".fv-status")).replace(badge, "", 1)
    ans = soup.select_one("#first-view .answer")
    # 状態の文は、答えの小さな字（.who）か、答えの本文の中のどちらかに、そのまま出ていること（副首都は答えの文に続けて書き、小さな字には施行の文を置く）
    if ans is None or _text(ans.select_one(".enacted")) != badge or status not in _text(ans):
        raise ValueError(f"{label}（型）: 冒頭の状態の文が、作り直した結果と違います")
    want_buttons = [(b["data-fv-choice"], b["data-fv-against"], _text(b)) for b in expected.select(".fv-vote button")]
    got_buttons = [(b["data-fv-choice"], b["data-fv-against"], _text(b)) for b in soup.select("#vote .fv-vote button[data-fv-choice]")]
    if want_buttons != got_buttons:
        raise ValueError(f"{label}（型）: 投票の選択肢が、作り直した結果と違います")
    return {
        "#top-reasons": "公開データ・設定から最初の1画面を作り直し（first_view.render）、両側の一番多い理由の見出し・件数・本文が一致することを確認した",
        "#first-view": "最初の1画面の結論の印・状態の文が、作り直した結果と一致することを確認した",
    }
