"""賃貸の退去費用・型のページ（scripts/rental_type_page.py）の最初の1画面と両側の理由を、公開データ・設定から作り直して照合する。

旧形式のページの最初の1画面は、scripts/first_view.py の verified_selectors が「公開データから作り直した結果と一致するか」で確かめていた。
型のページは最初の1画面を型の側が持つので、同じ作り直し（first_view.render）の結果と、型のページの次の部品を突き合わせる。
- #top-reasons … 両側の一番多い理由（見出し・件数・本文）
- #first-view … 結論の印・事実の文・状態の文
- #vote … 投票の選択肢（番号・ラベル・反対側）
疑問ごとの件数・立場の内訳は、既存の仕組み（configs/rental-restoration-reaction-map.json の number_provenance）が非公開の分類結果から数え直す。
"""
from __future__ import annotations

import re
from pathlib import Path

from bs4 import BeautifulSoup


def _text(e) -> str:
    return re.sub(r"\s+", " ", e.get_text(" ", strip=True)).replace(" ", "") if e else ""


def verified_selectors(source: str, root: Path) -> dict[str, str]:
    if 'name="rental-type"' not in source:
        return {}  # 旧形式のページは first_view.verified_selectors が確かめる
    import first_view  # noqa: PLC0415

    root = Path(root)
    soup = BeautifulSoup(source, "html.parser")
    expected = BeautifulSoup(first_view.render(root, "rental-restoration", source), "html.parser")

    want = [(a["data-fv-side"], _text(a.select_one("small")), _text(a.select_one("strong")), _text(a.select_one("p")))
            for a in expected.select("article.fv-reason")]
    got = [(a["data-fv-side"], _text(a.select_one("small")), _text(a.select_one("strong")), _text(a.select_one("p")))
           for a in soup.select("#top-reasons article.fv-reason")]
    if want != got:
        raise ValueError(f"賃貸（型）: 両側の一番多い理由が、作り直した結果と違います: ページ {got} / 作り直し {want}")

    badge = _text(expected.select_one(".fv-status b"))
    status = _text(expected.select_one(".fv-status")).replace(badge, "", 1)
    fact = _text(expected.select_one(".fv-fact"))
    note = _text(expected.select_one(".fv-note"))
    ans = soup.select_one("#first-view .answer")
    if ans is None or _text(ans.select_one(".enacted")) != badge or _text(ans.select_one(".who")) != status or _text(ans).replace(badge, "", 1).replace(status, "", 1) != fact:
        raise ValueError("賃貸（型）: 冒頭の結論の文が、作り直した結果と違います")
    if not note.startswith("特約があれば別です"):
        raise ValueError("賃貸（型）: 冒頭の注記が想定と違います")

    want_buttons = [(b["data-fv-choice"], b["data-fv-against"], _text(b)) for b in expected.select(".fv-vote button")]
    got_buttons = [(b["data-fv-choice"], b["data-fv-against"], _text(b)) for b in soup.select("#vote .fv-vote button[data-fv-choice]")]
    if want_buttons != got_buttons:
        raise ValueError("賃貸（型）: 投票の選択肢が、作り直した結果と違います")
    return {
        "#top-reasons": "公開データ・設定から最初の1画面を作り直し（first_view.render）、両側の一番多い理由の見出し・件数・本文が一致することを確認した",
        "#first-view": "最初の1画面の結論の印・事実の文・状態の文が、作り直した結果と一致することを確認した",
    }
