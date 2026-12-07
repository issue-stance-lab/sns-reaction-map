"""折りたたみを使うテーマの公開候補に一覧を組み込む。"""

from bs4 import BeautifulSoup, Tag


def fold(nodes: list[Tag], label: str, count: int) -> Tag:
    fragment = BeautifulSoup("", "html.parser")
    details = fragment.new_tag("details", attrs={"class": "theme-list-fold"})
    summary = fragment.new_tag("summary")
    summary.string = f"{label} {count}件"
    details.append(summary)
    nodes[0].insert_before(details)
    for node in nodes:
        details.append(node.extract())
    return details


def fold_reasons(body: BeautifulSoup) -> None:
    for section in body.select(".fr-reasons"):
        parts = section.select(":scope > .fr-reason-list, :scope > details")
        count = len(section.select("li.fr-reason"))
        if count:
            fold(parts, "投稿に挙がった理由", count)


def fold_band(html: str, selector: str, item_selector: str, label: str) -> str:
    if not html:
        return html
    fragment = BeautifulSoup(html, "html.parser")
    listing = fragment.select_one(selector)
    fold([listing], label, len(listing.select(item_selector)))
    return str(fragment)


FOLD_CSS = """
.theme-list-fold > summary {
  cursor: pointer;
  box-sizing: border-box;
  min-block-size: 44px;
  padding-block: 10px;
  font-weight: 700;
}
.theme-list-fold > summary:focus-visible {
  outline: 2px solid currentColor;
  outline-offset: 2px;
}
"""


def verify_fold_count(scope: Tag, selector: str, label: str, count: int) -> bool:
    summary = scope.select_one(selector)
    if summary is None:
        return False  # 折りたたみ追加前の検査用HTMLにも対応する
    expected = f"{label} {count}件"
    if summary.get_text(strip=True) != expected:
        raise ValueError(f"折りたたみの見出しが一覧の件数と違います（期待値 {expected}）")
    return True
