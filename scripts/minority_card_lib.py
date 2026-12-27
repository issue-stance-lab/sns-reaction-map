"""型のページの投票後カード「投稿で語られた割合」を、生成器から差し込む共通部品。

使い方：各テーマの *_type_page.py の最後で `out = minority_card_lib.wire_page(out, "<テーマ名>")` を呼ぶ。
手書きの差し替えにしない（定期更新でページを作り直しても残るようにする）。

やること（読むだけ。投票の送信・保存・件数には触れない）：
1. 投票スクリプトの結果表示の直後に、合図（`<テーマ>-vote:result`）を1行足す
2. 投票スクリプトの直前に docs/minority-card.js を読み込む（data- 属性でテーマごとの設定を渡す）
3. <head> に docs/minority-card.css を読み込む

消費税（consumption-tax-minority-card.js）と副首都（fukushuto-minority-card.js）は先に作った専用の版で、この共通部品を使わない。
"""
from __future__ import annotations

import re

JS_VERSION = "1"
CSS_VERSION = "1"
# 反映済みのテーマ（1テーマずつ広げる。大澤さん承認 2026-12-27）。新しいテーマを足すときはここに足し、そのテーマの生成器から wire_page を呼ぶ
ROLLED_OUT = ("ai-copyright", "koshitsu-tenpakai", "constitutional-amendment", "bukatsu-chiiki", "elderly-license-revocation", "bike-blue-ticket", "henoko-student-accident")

# テーマ名 → 設定。ids は「投票画面の論点の並び（VOTE_ISSUES）」と同じ順の、公開JSON（docs/data/themes/<json>.json）の論点ID。
# anchor は投票スクリプトの結果表示関数の中で、論点の番号が決まる位置（ここの直後に合図を足す。ちょうど1か所に当たること）
# index は合図に載せる論点の番号の変数名
_VARIANT_ISSUEIDX = {"anchor": "selIssue=issueIdx;", "index": "issueIdx"}
THEMES: dict[str, dict] = {
    "ai-copyright": {**_VARIANT_ISSUEIDX, "ids": [
        "learning-data", "legal-framework", "user-ethics", "creator-rights", "tech-promotion", "generated-work-rights", "other"]},
    "koshitsu-tenpakai": {**_VARIANT_ISSUEIDX, "ids": [
        "patrilineal-matrilineal", "former-royal-adoption", "legislative-process", "female-emperor", "princess-aiko", "other"]},
    "constitutional-amendment": {"anchor": "window.setConstitutionalVoteMarker?.(issueIndex,v.c);", "index": "issueIndex", "ids": [
        "general", "article9", "emergency", "referendum", "procedure", "deliberation"]},
    "bukatsu-chiiki": {**_VARIANT_ISSUEIDX, "ids": ["hiyo", "ukezara", "kyoin", "kyoiku", "kakusa", "seido", "sonota"]},
    "elderly-license-revocation": {**_VARIANT_ISSUEIDX, "ids": [
        "safety", "mobility-rights", "assessment", "alternative-transport", "voluntary-return", "other"]},
    "bike-blue-ticket": {**_VARIANT_ISSUEIDX, "ids": [
        "enforcement-support", "infrastructure-first", "road-safety", "license-requirement", "rule-ambiguity", "other"]},
    "henoko-student-accident": {"anchor": "selected=issueIndex;", "index": "issueIndex", "ids": [
        "neutrality", "safety", "victim-dignity", "peace-education", "base-politics", "public-response"]},
}


def event_name(theme: str) -> str:
    return f"{theme}-vote:result"


# カードに出す論点名を、投票ボタンの名前に揃えるテーマ（公開データの論点名と言葉がずれているテーマだけ。1テーマずつ足す）
# 「その他」は投稿の区分の名前なので、投票ボタンの「その他・わからない」ではなく公開データの「その他」のまま出す
LABELED: tuple[str, ...] = ("ai-copyright", "koshitsu-tenpakai", "elderly-license-revocation", "bike-blue-ticket", "henoko-student-accident")


def vote_labels(vote_js: str) -> list[str]:
    """投票スクリプトの論点ボタンの表示名を、並びのまま返す（3つの書き方がある）。"""
    block = re.search(r"var VOTE_ISSUES=\[(.*?)\];", vote_js, re.S) or re.search(r"var ISSUES=\[(.*?)\];", vote_js, re.S)
    if block:
        return re.findall(r"\{k:'([^']+)'", block.group(1))
    block = re.search(r"const issues=\[(.*?)\];", vote_js, re.S)
    return re.findall(r'"k": "([^"]+)"', block.group(1)) if block else []


def script_tag(theme: str, labels: list[str] | None = None) -> str:
    cfg = THEMES[theme]
    ids = ",".join(f"{theme}-{i}" for i in cfg["ids"])
    attrs = f'data-json="data/themes/{theme}.json" data-event="{event_name(theme)}" data-ids="{ids}"'
    if theme in LABELED:
        if not labels or len(labels) != len(cfg["ids"]) or any("|" in x for x in labels):
            raise ValueError(f"{theme}: 投票ボタンの名前が読めません")
        # 「その他」は空にして、公開データの名前のまま出す
        attrs += ' data-labels="' + "|".join("" if x.startswith("その他") else x for x in labels) + '"'
    return f'<script src="minority-card.js?v={JS_VERSION}" {attrs}></script>'


def _find_vote_script(page: str, theme: str) -> re.Match:
    found = [m for m in re.finditer(r"<script>(.*?)</script>", page, re.S) if "VoteStore.cast(" in m.group(1) and "issue-stance-v" in m.group(1)]
    if len(found) != 1:
        raise ValueError(f"{theme}: 投票スクリプトがちょうど1つ見つかりません（{len(found)}）")
    return found[0]


def wire_page(page: str, theme: str) -> str:
    """生成済みのページ文字列に、カードの読み込みと合図を差し込んで返す。"""
    cfg = THEMES[theme]
    m = _find_vote_script(page, theme)
    vote_js = m.group(1)
    tag = script_tag(theme, vote_labels(vote_js))
    if "minority-card.js" in page:  # すでに差し込み済み（生成済みのページをもう一度通した）。二重に足さない
        if page.count(tag) != 1 or page.count(f"'{event_name(theme)}'") != 1 or page.count('href="minority-card.css?v=') != 1:
            raise ValueError(f"{theme}: カードの差し込みが中途半端です")
        return page
    if vote_js.count(cfg["anchor"]) != 1:
        raise ValueError(f"{theme}: 投票の結果表示の位置が見つかりません（{cfg['anchor']}）")
    signal = f"document.dispatchEvent(new CustomEvent('{event_name(theme)}',{{detail:{{issueIdx:{cfg['index']}}}}}));"
    new_js = vote_js.replace(cfg["anchor"], cfg["anchor"] + signal, 1)
    block = f"{tag}\n<script>{new_js}</script>"
    page = page[: m.start()] + block + page[m.end():]
    link = f'<link rel="stylesheet" href="minority-card.css?v={CSS_VERSION}"/>\n'
    if "</head>" not in page:
        raise ValueError(f"{theme}: <head> が見つかりません")
    return page.replace("</head>", link + "</head>", 1)
