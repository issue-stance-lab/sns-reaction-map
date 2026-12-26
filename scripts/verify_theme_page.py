#!/usr/bin/env python3
"""テーマページの論拠、出典、調査条件、件数を検証する。"""

from __future__ import annotations

import argparse
import html as html_lib
import json
import re
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable

try:
    from .issue_card_counts import (
        IssueCountError,
        card_counts,
        count_by_issue,
        count_by_issue_from_public_json,
        load_records,
        span_id,
    )
    from .sync_portal_stats import ROOT, THEMES_YAML, load_sample_records, parse_themes_yaml
    from .verification_data import record_id_hash
    from .x_embed import period_label as _period_label
except ImportError:  # python3 scripts/verify_theme_page.py
    from issue_card_counts import (  # type: ignore[no-redef]
        IssueCountError,
        card_counts,
        count_by_issue,
        count_by_issue_from_public_json,
        load_records,
        span_id,
    )
    from sync_portal_stats import ROOT, THEMES_YAML, load_sample_records, parse_themes_yaml  # type: ignore[no-redef]
    from verification_data import record_id_hash  # type: ignore[no-redef]
    from x_embed import period_label as _period_label  # type: ignore[no-redef]


REQUIRED_ARGUMENT_FIELDS = (
    "summary_30s",
    "side_a",
    "side_b",
    "shared_premise",
    "real_conflict",
    "unresolved",
    "sources",
)
REQUIRED_SIDE_FIELDS = ("label", "strongest", "basis")
MANAGED_COUNT_CLASSES = {
    "explainer-count", "issue-count", "hermes-issue-count", "henoko-reason-count",
    "tax-reason-count",
}


def _filled(value: Any) -> bool:
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, list):
        return bool(value)
    if isinstance(value, dict):
        return bool(value)
    return value is not None


def _arguments_complete(arguments: Any) -> bool:
    if not isinstance(arguments, dict):
        return False
    if not all(_filled(arguments.get(field)) for field in REQUIRED_ARGUMENT_FIELDS):
        return False
    for side_name in ("side_a", "side_b"):
        side = arguments.get(side_name)
        if not isinstance(side, dict) or not all(_filled(side.get(field)) for field in REQUIRED_SIDE_FIELDS):
            return False
    sources = arguments.get("sources")
    return isinstance(sources, list) and all(
        isinstance(source, dict)
        and _filled(source.get("label"))
        and _filled(source.get("url"))
        for source in sources
    )


def _expected_review_note(root: Path, theme: str) -> str | None:
    """台帳から、そのテーマに表示してよい確認文言を返す。記録が無ければ None。"""
    ledger_path = root / "data/review-ledger.json"
    if not ledger_path.exists():
        return None
    themes = json.loads(ledger_path.read_text(encoding="utf-8")).get("themes") or {}
    entry = themes.get(theme)
    if not entry:
        return None
    if entry.get("status") == "reviewed":
        return f"AI分類。代表投稿{int(entry['samples'])}件の要旨を編集部が確認"
    return "AI分類。代表投稿は編集部が選定"


def _show_review_note(root: Path, theme: str) -> bool:
    """AI工程の表示を無効にしたテーマでは代表投稿の確認注記も求めない。"""
    config_path = root / "configs/theme-seo.json"
    if not config_path.exists():
        return True
    config = json.loads(config_path.read_text(encoding="utf-8"))
    options = next(
        (item for item in config.get("themes", []) if item.get("id") == theme),
        {},
    )
    return options.get("show_review_note", options.get("show_ai_process") is not False)


def _record_hashes(records: list[dict[str, Any]]) -> set[str]:
    hashes = set()
    for record in records:
        try:
            hashes.add(record_id_hash(record))
        except ValueError:
            continue
    return hashes


def _field(record: dict[str, Any], name: str) -> Any:
    nested = record.get("classification")
    if isinstance(nested, dict) and name in nested:
        return nested[name]
    return record.get(name)


def _arena_points(root: Path, page: str, theme: str) -> int | None:
    """公開マップの点数を数える。外部JS化されたテーマも同じ定義を使う。"""
    planet = _planet_data(page)
    if planet is not None:
        return sum(int(issue["count"]) for issue in planet["issues"])
    sources = [page]
    external = root / "docs" / f"{theme}-arena-data.js"
    if external.is_file():
        sources.append(external.read_text(encoding="utf-8"))
    pattern = re.compile(
        r"(?:SM_RAW|const P|[A-Z_]*ARENA_(?:RAW|DATA))\s*=\s*\[(.*?)\];",
        re.DOTALL,
    )
    for source in sources:
        match = pattern.search(source)
        if match:
            return match.group(1).count("{")
    return None


def _metric_line(
    theme: str,
    metric: str,
    base: int,
    actual: int | None,
    exceptions: dict[str, Any],
) -> tuple[str, int]:
    labels = {"issues": "論点", "map": "マップ", "stances": "賛否"}
    label = labels[metric]
    exception = exceptions.get(metric)
    if actual == base:
        if exception is not None:
            return f"NG  {theme}: {label}の例外宣言が不要に残っている", 1
        return f"OK  {label}の合計が母数と一致する（{base}件）", 0
    if actual is None:
        difference = base
        actual_label = "計測不能"
    else:
        difference = base - actual
        actual_label = f"{actual}件"
    if not isinstance(exception, dict):
        return f"NG  {theme}: {label}の合計が母数と一致しない（母数{base}件 / {label}{actual_label}）", 1
    reason = str(exception.get("reason") or "").strip()
    declared = exception.get("difference")
    if reason and isinstance(declared, int) and declared == difference:
        return (
            f"OK  {label}の差分が設定に明記されている"
            f"（母数{base}件 / {label}{actual_label} / 差{difference}件: {reason}）",
            0,
        )
    return (
        f"NG  {theme}: {label}の差分宣言が実際と一致しない"
        f"（実際{difference}件 / 宣言{declared!r} / reason={'あり' if reason else 'なし'}）",
        1,
    )


def verify_denominators(
    theme: str,
    config: dict[str, Any],
    rows: list[dict[str, Any]],
    page: str,
    root: Path,
) -> tuple[list[str], int]:
    block = config.get("issue_counts")
    if not isinstance(block, dict):
        return [f"NG  {theme}: configs に issue_counts がありません"], 1
    basis = str(block.get("basis") or "all")
    if basis not in ("all", "opinion", "public_json"):
        return [f"NG  {theme}: issue_counts.basis が all / opinion / public_json ではありません: {basis}"], 1
    # public_json（課題57）も意見(is_opinion)基準。件数の出所が公開データJSONへ変わるだけで
    # 母数の定義そのものは opinion と同じ。
    selected = rows if basis == "all" else [row for row in rows if _field(row, "is_opinion") is True]
    base = len(selected)
    issue_total = sum(1 for row in selected if _filled(_field(row, "main_issue")))
    stance_total = sum(1 for row in selected if _filled(_field(row, "stance")))
    map_total = _arena_points(root, page, theme)
    exceptions = block.get("denominator_exceptions") or {}
    if not isinstance(exceptions, dict):
        return [f"NG  {theme}: denominator_exceptions はオブジェクトである必要があります"], 1
    lines = [f"OK  母数は issue_counts.basis={basis}（{base}件）"]
    failures = 0
    for metric, actual in (("issues", issue_total), ("map", map_total), ("stances", stance_total)):
        line, failed = _metric_line(theme, metric, base, actual, exceptions)
        lines.append(line)
        failures += failed
    return lines, failures


# 「同じ数字は1ページに1回だけ」（設計書4章 / 課題54 段階8）。
# 自転車ページは同じ画面に「5つの論点」と「6つの論点」が同時に載っていたが、
# 既存の検査は両方 OK と判定した。読者が同時に見る数字は1つに保つ。
_ISSUE_COUNT_PATTERNS = (
    r"(\d+)\s*つの論点",
    r"(?<![0-9])(\d+)論点(?![0-9])",
)
_OPINION_COUNT_PATTERNS = (
    # 「制度の説明・背景への意見」「対象を限定しない意見」は理由区分の名前で、ページ全体の意見数ではない
    # 日付つきの収集回の確認注記も、累計ではなく今回確認した意見だけを数える。
    r"(?<!への)(?<!しない)"
    r"(?!(?<=[0-9]{4}-[0-9]{2}-[0-9]{2}収集分の)意見[0-9][0-9,]*件を同じ条件で確認しました。)"
    r"意見\s*(\d[\d,]*)\s*件",
    r"分析対象の意見\s*(\d[\d,]*)\s*件",
)
_COLLECTED_COUNT_PATTERNS = (
    r"収集した(?:SNS)?投稿\s*(\d[\d,]*)\s*件",
    r"(?:公開されている)?X?投稿\s*(\d[\d,]*)\s*件を収集",
)
# 「◯件のうち」のように部分を指す言い方と、過去の版を述べた文は対象外にする。
# 「◯件のうち」「全6論点中で」のように、全体ではなく部分を指す言い方。
# 「中」は直後に助詞が続くときだけ。空白をまたぐと「 中心の…」まで拾ってしまう。
_SCOPING_SUFFIX = re.compile(r"^(?:のうち|の内|中(?=[でのにをはが、。]))")
_HISTORICAL = re.compile(r"\d+年\d+月\d+日|当時|以前は|から作り直し")


def _visible_text(page: str) -> str:
    text = re.sub(r"<script.*?</script>|<style.*?</style>", " ", page, flags=re.DOTALL)
    # <template>の中身はブラウザが素のままでは描画しない（JSが選んだ論点だけをcloneして
    # #panelへ挿す、連動表示の読書面）。ページ本文の他の場所に既にある原稿の写しであり、
    # 二重に数えると「同じ数字は1回だけ」が誤検知する（2026-09-23、bukatsu-chiikiの
    # 沈んだ大陸の注記が#ocean側とテンプレート側の両方に出て発覚）。
    text = re.sub(r"<template\b.*?</template>", " ", text, flags=re.DOTALL)
    # 「関連テーマ」の紹介文は他テーマの論点数を書く（「憲法改正…をめぐる6論点」）。
    # このページの数字ではないので外す。
    text = re.sub(r'<section[^>]*id="related-section".*?</section>', " ", text, flags=re.DOTALL)
    text = re.sub(r'<div[^>]*class="[^"]*related-grid[^"]*".*?</div>\s*</section>', " ", text,
                  flags=re.DOTALL)
    # 山なみの「島」一覧は、再読の区分名（例:「安全技術・自動運転による対策を求める意見」）
    # がそのままラベルになり、直後にその区分だけの件数が続く。区分名が「意見」で終わる
    # ことがあり、タグを外すと「意見 12件」のように見えて、ページ全体の意見数（正典）と
    # 食い違う値として誤検知する（2026-09-11、高齢者テーマで実際に発生）。
    text = re.sub(r'<ul class="islands">.*?</ul>', " ", text, flags=re.DOTALL)
    return html_lib.unescape(re.sub(r"<[^>]+>", " ", text))


def _named_issue_count(theme: str) -> int | None:
    """公開している論点数（「その他」を除く）。トップページと catalog が使う値。"""
    catalog_path = ROOT / "data" / "public" / "catalog.json"
    if catalog_path.is_file():
        for row in json.loads(catalog_path.read_text(encoding="utf-8")).get("themes", []):
            if row.get("theme_id") == theme and row.get("named_issue_count") is not None:
                return int(row["named_issue_count"])
    public_path = ROOT / "data" / "public" / "themes" / f"{theme}.json"
    if public_path.is_file():
        issues = json.loads(public_path.read_text(encoding="utf-8")).get("issues") or []
        return sum(1 for issue in issues if issue.get("kind") != "other")
    return None


def _public_value(theme: str, key: str) -> int | None:
    public_path = ROOT / "data" / "public" / "themes" / f"{theme}.json"
    if not public_path.is_file():
        return None
    value = json.loads(public_path.read_text(encoding="utf-8")).get(key)
    return int(value) if value is not None else None


def _planet_data(page: str) -> dict[str, Any] | None:
    """山なみ（課題54）形式のページに埋め込まれた PLANET_DATA を取り出す。

    無ければ None（旧デザインのページ）。取り出せるが壊れている場合は例外を
    そのまま伝える（検査を「対象外」で静かに通さないため）。
    """
    marker = "window.PLANET_DATA="
    i = page.find(marker)
    if i < 0:
        return None
    return json.JSONDecoder().raw_decode(page[i + len(marker):])[0]


def verify_planet_breakdowns(theme: str, page: str, data: dict[str, Any]) -> tuple[list[str], int]:
    """山なみの論点ごとの内訳（島・立場別シェア）が、論点の合計と表示の両方に一致するかを見る。

    「管理対象外の件数」検査が山なみ特有のこの2種類の内訳をまとめて拒否しないよう、
    ここで能動的に検算する（足し算が合うかだけでなく、埋め込みJSONの値と
    ページに実際に描画された文字列も突き合わせる。テンプレート側のバグで
    JSONは正しいのに表示だけずれる、という事故を拾うため）。
    """
    lines: list[str] = []
    failures = 0
    count_free = theme == "school-nickname-ban"
    redesign = None
    # 新デザインは理由の件数を <b> に分けて描く。表示形式だけが違うので、各論点の欄の中で照合する。
    koshitsu_redesign = theme == "koshitsu-tenpakai" and 'name="koshitsu-layout"' in page
    # 副首都の新デザインも同じ形（理由区分の件数は .fr-reason-n b、論点の件数は .fr-count b）
    fukushuto_redesign = theme == "fukushuto" and 'name="fukushuto-layout"' in page
    # 生成AIと著作権の新デザインも副首都と同じ形（scripts/ai_copyright_layout.py）
    fukushuto_redesign = fukushuto_redesign or (theme == "ai-copyright" and 'name="ai-copyright-layout"' in page)
    # 憲法改正論議の新デザインも同じ形（scripts/constitutional_layout.py）
    fukushuto_redesign = fukushuto_redesign or (
        theme == "constitutional-amendment" and 'name="constitutional-layout"' in page)
    # 自転車の青切符の新デザインも同じ形（scripts/bike_layout.py）
    fukushuto_redesign = fukushuto_redesign or (theme == "bike-blue-ticket" and 'name="bike-layout"' in page)
    # 高齢者免許返納の新デザインも同じ形（scripts/elderly_layout.py）
    fukushuto_redesign = fukushuto_redesign or (theme == "elderly-license-revocation" and 'name="elderly-layout"' in page)
    # 学校でのあだ名禁止の新デザインも同じ形（scripts/nickname_layout.py）。旧ページの count_free（件数を出さない論点一覧）とは別に、論点の欄の中で照合する
    fukushuto_redesign = fukushuto_redesign or (theme == "school-nickname-ban" and 'name="nickname-layout"' in page)
    # 辺野古高校生死亡事故の新デザインも同じ形（scripts/henoko_layout.py）。旧ページの連動表示とは別に、論点の欄の中で照合する
    fukushuto_redesign = fukushuto_redesign or (theme == "henoko-student-accident" and 'name="henoko-layout"' in page)
    # 消費税減税の新デザインも同じ形（scripts/consumption_tax_layout.py）。旧ページの連動表示とは別に、論点の欄の中で照合する
    fukushuto_redesign = fukushuto_redesign or (theme == "consumption-tax-cut" and 'name="consumption-tax-layout"' in page)
    # 部活動の地域移行の最新の型（scripts/build_bukatsu_redesign_v2.py。2026-10-10 公開の初期型 redesign-v1 とは別）も同じ形。
    # 理由の一覧に入れない区分（configs/bukatsu-chiiki-reading.json の excluded_buckets）は、数え方の注記（data-excluded）の合計と照合する
    bukatsu_v2 = theme == "bukatsu-chiiki" and '<meta name="bukatsu-layout" content="redesign-v2"' in page
    fukushuto_redesign = fukushuto_redesign or bukatsu_v2
    bukatsu_excluded: dict[str, set[str]] = {}
    if bukatsu_v2:
        bukatsu_excluded = {k: set(v) for k, v in json.loads(
            (ROOT / "configs" / "bukatsu-chiiki-reading.json").read_text(encoding="utf-8")).get("excluded_buckets", {}).items()}
    redesign_prefix = "fr" if fukushuto_redesign else "kr"
    koshitsu_redesign = koshitsu_redesign or fukushuto_redesign
    if ('id="public-data"' in page and theme == "bukatsu-chiiki" and not bukatsu_v2) or koshitsu_redesign:
        from bs4 import BeautifulSoup
        redesign = BeautifulSoup(page, "html.parser")
    for issue in data.get("issues", []):
        issue_id = issue.get("id")
        total = issue.get("count")

        items = ((issue.get("sub") or {}).get("items")) or []
        if items:
            island_sum = sum(int(item["count"]) for item in items)
            if island_sum != total:
                lines.append(
                    f"NG  {issue_id}: 島の内訳を足すと{island_sum}件だが、論点の合計は{total}件"
                )
                failures += 1
            else:
                lines.append(f"OK  {issue_id}: 島{len(items)}件の内訳の合計が論点の合計と一致する（{total}件）")
            mismatched = [
                item["label"] for item in items
                if f'{item["count"]}件</span>' not in page
            ] if not count_free else []
            if redesign is not None and koshitsu_redesign and 'content="type-v1"' in page:
                # 型に組み直したページ（scripts/elderly_type_page.py・consumption_tax_type_page.py）：理由の行は details.rs、論点の件数は見出しの小さな字
                panel = redesign.find(id="issue-" + issue_id)
                mismatched = []
                excluded_ids = bukatsu_excluded.get(issue.get("label"), set())  # 部活動：理由の一覧に入れない区分は、数え方の注記（data-excluded）の合計と照合する
                if excluded_ids:
                    node = panel.select_one("[data-excluded]") if panel else None
                    want = sum(int(i["count"]) for i in items if i["id"] in excluded_ids)
                    if node is None or node.get("data-excluded") != str(want):
                        mismatched.append("区分に当てはまらない明細の件数")
                for item in items:
                    if item["id"] in excluded_ids:
                        continue
                    if item["id"] == "__excluded__":
                        # どの区分にも当てはまらないとして除いた明細（消費税減税）は、数え方の注記（data-excluded に件数）で確かめる
                        node = panel.select_one("[data-excluded]") if panel else None
                        if node is None or node.get("data-excluded") != str(int(item["count"])):
                            mismatched.append(item["label"])
                        continue
                    node = panel.select_one(f'details.rs[data-reason="{item["id"]}"] summary b') if panel else None
                    if node is None or node.get_text() != f'{int(item["count"]):,}件':
                        mismatched.append(item["label"])
                heading = panel.select_one("summary small") if panel else None
                if heading is None or f"{int(total):,}件" not in heading.get_text():
                    mismatched.append("論点の件数")
            elif redesign is not None and koshitsu_redesign:
                panel = redesign.find(id="issue-" + issue_id)
                mismatched = []
                excluded_ids = bukatsu_excluded.get(issue.get("label"), set())
                if excluded_ids:
                    node = panel.select_one("[data-excluded]") if panel else None
                    want = sum(int(i["count"]) for i in items if i["id"] in excluded_ids)
                    if node is None or node.get("data-excluded") != str(want):
                        mismatched.append("区分に当てはまらない明細の件数")
                for item in items:
                    if item["id"] in excluded_ids:
                        continue
                    if item["id"] == "__excluded__":
                        # 読み直してどの区分にも当てはまらないとして除いた明細（消費税減税）。理由の一覧には入れず、
                        # 数え方の注記（data-excluded に件数）に出す。件数が合うかだけを見る
                        node = panel.select_one("[data-excluded]") if panel else None
                        if node is None or node.get("data-excluded") != str(int(item["count"])):
                            mismatched.append(item["label"])
                        continue
                    node = panel.select_one(
                        f'li.{redesign_prefix}-reason[data-reason="{item["id"]}"] .{redesign_prefix}-reason-n b'
                    ) if panel else None
                    if node is None or node.get_text() != f'{int(item["count"]):,}':
                        mismatched.append(item["label"])
                heading = panel.select_one(f".{redesign_prefix}-count b") if panel else None
                if heading is None or heading.get_text() != f"{int(total):,}":
                    mismatched.append("論点の件数")
            elif redesign is not None:
                panel = redesign.find(id=issue_id)
                mismatched = []
                for item in items:
                    button = panel.select_one('[data-reason="' + item["id"] + '"]') if panel else None
                    if button is None or button.b is None or button.b.get_text() != str(item["count"]) + "件":
                        mismatched.append(item["label"])
                heading = panel.select_one(".issue-heading .eyebrow") if panel else None
                if heading is None or str(total) + "件" not in heading.get_text():
                    mismatched.append("論点の件数")
            if mismatched:
                lines.append(
                    f"NG  {issue_id}: 島の件数がJSONと表示で食い違う可能性: {', '.join(mismatched[:5])}"
                    + ("…" if len(mismatched) > 5 else "")
                )
                failures += 1

        stances = issue.get("stances") or {}
        if stances:
            stance_sum = sum(int(v) for v in stances.values())
            if stance_sum != total:
                lines.append(
                    f"NG  {issue_id}: 立場別の内訳を足すと{stance_sum}件だが、論点の合計は{total}件"
                )
                failures += 1
            else:
                lines.append(f"OK  {issue_id}: 立場{len(stances)}区分の内訳の合計が論点の合計と一致する（{total}件）")

        # 論点一覧（山への入口）の凡例。<a class="continent">...<span class="count">
        # N件・X%</span></a> に、同じ論点合計と共有率を出している。
        share = issue.get("share_pct")
        if share is not None and f'href="#fb-{issue_id}"' in page:
            expected = f"{total}件・{share}%"
            if count_free:
                if f'<span class="count">{expected}</span>' in page:
                    lines.append(f"NG  {issue_id}: 非表示にした論点一覧に件数が残っている")
                    failures += 1
                else:
                    lines.append(f"OK  {issue_id}: 論点一覧に件数を表示していない")
            elif f'<span class="count">{expected}</span>' in page:
                lines.append(f"OK  {issue_id}: 論点一覧の凡例（{expected}）が論点の合計と一致する")
            else:
                lines.append(f"NG  {issue_id}: 論点一覧の凡例が論点の合計と食い違う可能性（期待: {expected}）")
                failures += 1
    return lines, failures


def _stated_totals(text: str, patterns: tuple[str, ...]) -> dict[str, list[str]]:
    """ページ全体を指した言い方だけを拾う。部分集合と過去の版は除く。"""
    found: dict[str, list[str]] = {}
    for pattern in patterns:
        for match in re.finditer(pattern, text):
            tail = text[match.end():match.end() + 6]
            if _SCOPING_SUFFIX.match(tail):
                continue
            # 過去の版を述べた文だけを除く。判定はその数字と同じ文の中に限る
            # （前後を広く見ると、更新履歴の近くにある古い数字まで黙って見逃す）。
            head = text[:match.start()]
            start = max(head.rfind("。"), head.rfind("\n")) + 1
            tail_end = text.find("。", match.end())
            sentence = text[start:tail_end if tail_end != -1 else match.end() + 40]
            if _HISTORICAL.search(sentence):
                continue
            value = match.group(1).replace(",", "")
            found.setdefault(value, []).append(
                re.sub(r"\s+", " ", text[max(0, match.start() - 24):match.end() + 8]).strip())
    return found


def verify_one_number_per_page(theme: str, page: str) -> tuple[list[str], int]:
    """論点数・意見数・収集数が、1ページの中で2通り出ていないかを見る。"""
    text = _visible_text(page)
    named = _named_issue_count(theme)
    lines: list[str] = []
    failures = 0

    for label, patterns, expected in (
        ("意見数", _OPINION_COUNT_PATTERNS, _public_value(theme, "opinion_count")),
        ("収集数", _COLLECTED_COUNT_PATTERNS, _public_value(theme, "collected_count")),
    ):
        found = _stated_totals(text, patterns)
        if not found:
            continue
        if expected is not None and set(found) != {str(expected)}:
            detail = " / ".join(
                f"{value}（{len(spots)}か所: {spots[0]}）"
                for value, spots in sorted(found.items(), key=lambda x: int(x[0])))
            lines.append(f"NG  {theme}: {label}が正典（{expected}）と違う値でも書かれている: {detail}")
            failures += 1
        elif expected is None and len(found) > 1:
            lines.append(f"NG  {theme}: {label}が1ページに2通り以上出ている: {' / '.join(sorted(found))}")
            failures += 1
        else:
            lines.append(f"OK  {label}はページ全体で{expected if expected is not None else list(found)[0]}に統一されている")

    stated = _stated_totals(text, _ISSUE_COUNT_PATTERNS)
    if not stated:
        lines.append("OK  論点数はページに書かれていない")
    elif named is None:
        # 未公開テーマは正典の論点数を持たない。せめてページの中で食い違わないことを見る
        if len(stated) > 1:
            lines.append(f"NG  {theme}: 論点数が1ページに2通り以上出ている: {' / '.join(sorted(stated))}")
            failures += 1
        else:
            lines.append(f"OK  論点数はページ全体で{list(stated)[0]}に統一されている（未公開テーマ）")
    elif len(stated) > 1:
        detail = " / ".join(
            f"{value}（{len(spots)}か所: {spots[0]}）"
            for value, spots in sorted(stated.items(), key=lambda x: int(x[0])))
        lines.append(
            f"NG  {theme}: 論点数が1ページに2通り以上出ている。"
            f"正典（「その他」を除く）は{named}: {detail}")
        failures += 1
    elif set(stated) != {str(named)}:
        # ページの中では食い違っていないが、「その他」を論点に数えている。
        # トップページと catalog は named_issue_count（「その他」を除く）を使うので、
        # サイト内で数が2通りになる。ページを作り直すとき（段階10）にそろえる。
        lines.append(
            f"注意  {theme}: 論点数はページ内で{list(stated)[0]}に統一されているが、"
            f"catalog の named_issue_count は{named}（「その他」を論点に数えている）")
    else:
        lines.append(f"OK  論点数はページ全体で{named}に統一されている")
    return lines, failures


def verify_page_count_spans(theme: str, page: str, planet_mode: bool = False) -> tuple[list[str], int]:
    """ページ全体で、管理対象外の span に書かれた件数を拒否する。

    山なみ（課題54）形式は、論点ごとの「島」（編集部の内訳）・「立場別シェア」・
    「論点一覧の凡例」を class="n"／class="count" の span で示す。これは
    verify_planet_breakdowns が実際に検算しているので、ここでは（山なみ形式の
    ときだけ）その3種類の一覧の中に限って除外する。class 名だけで丸ごと許可は
    しない＝検算していない野良の件数は今まで通り拾う。
    """
    exempt_ranges: list[tuple[int, int]] = []
    if planet_mode:
        for list_class in ("islands", "sides"):
            for block in re.finditer(rf'<ul class="{list_class}">.*?</ul>', page, flags=re.DOTALL):
                exempt_ranges.append(block.span())
        for block in re.finditer(r'<nav class="planet" id="fallback-nav".*?</nav>', page, flags=re.DOTALL):
            exempt_ranges.append(block.span())

    # 「意見の推移」の節（scripts/build_trend_section.py）は生成器が作り、数字検査
    # （verify_number_provenance.py → consumption_tax_count_provenance.private_verified_selectors）が
    # 表の各行と件数を正典の数え直しと1つずつ照合する。更新で貼り直しが漏れても、そちらが止める。
    for block in re.finditer(r'<section class="trend-card".*?</section>', page, flags=re.DOTALL):
        exempt_ranges.append(block.span())
    # 型に組み直した消費税のページ（scripts/consumption_tax_type_page.py）の推移の節。表・帯・件数の幅は、
    # scripts/consumption_tax_type_provenance.py の private_verified_selectors が同じく正典から数え直す
    if 'content="type-v1"' in page:
        for block in re.finditer(r'<section class="sec" id="trend">.*?</section>', page, flags=re.DOTALL):
            exempt_ranges.append(block.span())

    def _exempt(pos: int) -> bool:
        return any(start <= pos < end for start, end in exempt_ranges)

    stale: list[str] = []
    for match in re.finditer(r"<span(?P<attrs>[^>]*)>\s*(?P<count>\d+)件\s*</span>", page):
        if _exempt(match.start()):
            continue
        attrs = match.group("attrs")
        class_match = re.search(r'class=["\']([^"\']*)["\']', attrs)
        classes = set(class_match.group(1).split()) if class_match else set()
        if not classes.intersection(MANAGED_COUNT_CLASSES):
            line = page.count("\n", 0, match.start()) + 1
            stale.append(f"L{line}: {match.group(0)}")
    if stale:
        return [f"NG  {theme}: ページ全体に管理対象外の件数が残っている: " + ", ".join(stale)], 1
    return ["OK  ページ全体に管理対象外の件数が残っていない"], 0


def verify_largest_badge(
    theme: str, config: dict[str, Any], cards: list[dict[str, Any]], page: str
) -> tuple[list[str], int]:
    card_specs = (config.get("issue_counts") or {}).get("cards") or []
    counts = {str(card["slug"]): int(card["count"]) for card in cards}
    maximum = max(counts.values(), default=0)
    emphasized = re.compile(r"(?:最大勢力|(?:論点|争点)\s*[1１](?!\d))")
    checked: list[str] = []
    failures = 0
    for match in re.finditer(r'<span class="axis-kicker">(.*?)</span>\s*<h3>(.*?)</h3>', page, re.DOTALL):
        badge = html_lib.unescape(re.sub(r"<[^>]+>", "", match.group(1))).strip()
        if not emphasized.search(badge):
            continue
        heading = html_lib.unescape(re.sub(r"<[^>]+>", "", match.group(2))).strip()
        candidates = []
        for spec in card_specs:
            labels = [str(value) for value in spec.get("main_issue") or []]
            display_label = str(spec.get("display_label") or "")
            title_label = re.split(r"\s+[—–]—?\s+", str(spec.get("title") or ""), maxsplit=1)[0]
            if display_label:
                labels.append(display_label)
            elif title_label:
                labels.append(title_label)
            if any(
                label in heading
                or (not display_label and len(label) >= 3 and label[:3] in heading)
                for label in labels
            ):
                candidates.append(str(spec.get("slug") or ""))
        if len(candidates) != 1 or candidates[0] not in counts:
            checked.append(f"NG  {theme}: 強調表示の論点を特定できない（{badge}: {heading}）")
            failures += 1
            continue
        slug = candidates[0]
        if counts[slug] != maximum:
            checked.append(
                f"NG  {theme}: {badge} が最大論点ではない"
                f"（{slug}={counts[slug]}件 / 最大={maximum}件）"
            )
            failures += 1
        else:
            checked.append(f"OK  {badge} が最大論点に付いている（{slug}={maximum}件）")
    if not checked:
        checked.append("OK  最大勢力・論点1の強調表示はない")
    return checked, failures


def verify_issue_count_source(
    theme: str, config: dict[str, Any], sample_file: str | None
) -> tuple[list[str], int]:
    """論点カードの件数が、正典 sample_file と同じ投稿群から作られていることを確かめる。

    件数の一致だけでは不十分。koshitsu-tenpakai では issue-counts(268件) と
    sample_file(347件) にURLの重なりが1件も無いまま「268件」が表示されていた。
    件数はどちらも「それらしい数字」だったので誰も気づけなかった。
    だから **匿名化した投稿ID単位で部分集合であること** を見る。
    """
    lines: list[str] = []
    failures = 0
    block = config.get("issue_counts")
    if not isinstance(block, dict):
        return [f"NG  {theme}: configs に issue_counts がありません"], 1
    if not sample_file:
        return [f"NG  {theme}: THEMES.yaml に sample_file がありません"], 1

    basis = str(block.get("basis") or "all")
    if basis == "public_json":
        return _verify_issue_count_source_public_json(theme, block, sample_file)

    source = str(block.get("source") or sample_file)

    if "synthetic" in source or "synthetic" in sample_file:
        lines.append(f"NG  合成データを件数の出所にしていない: {source} / {sample_file}")
        failures += 1
    else:
        lines.append("OK  合成データを件数の出所にしていない")

    canon_records = load_records(sample_file)
    canon_hashes = _record_hashes(canon_records)
    if source == sample_file:
        lines.append(f"OK  件数の出所が sample_file そのもの（{len(canon_records)}件）")
    else:
        source_records = load_records(source)
        source_hashes = _record_hashes(source_records)
        if not source_hashes or not canon_hashes:
            lines.append(f"NG  投稿IDを持つレコードが無く部分集合を判定できない: {source}")
            failures += 1
        elif source_hashes <= canon_hashes:
            lines.append(
                f"OK  issue-counts の投稿IDが検証データの部分集合"
                f"（{len(source_hashes)}/{len(canon_hashes)}件）"
            )
        else:
            stray = sorted(source_hashes - canon_hashes)
            lines.append(
                f"NG  issue-counts の投稿IDが検証データの部分集合: "
                f"はみ出し{len(stray)}件 例 {stray[0]}"
            )
            failures += 1

        if len(source_records) <= len(canon_records):
            lines.append(
                f"OK  issue-counts の件数が sample_file 以下"
                f"（{len(source_records)} ≤ {len(canon_records)}）"
            )
        else:
            lines.append(
                f"NG  issue-counts の件数が sample_file 以下"
                f"（{len(source_records)} > {len(canon_records)}）"
            )
            failures += 1

    # カードのラベルが分類結果に実在するか（正規表現などで後から作った擬似ラベルを弾く）。
    # sample_file が2D分類のみで main_issue を持たないテーマでは、論点ラベルの出所は
    # issue-counts 側になる。その場合ラベル照合は card_counts に任せ、ここでは出所の
    # 素性（合成でない・URLが部分集合）だけを見る。
    canon_labels = set(count_by_issue(canon_records, basis))
    if not canon_labels:
        lines.append(
            f"OK  カードの main_issue は issue-counts 側が出所"
            f"（sample_file に main_issue なし: {sample_file}）"
        )
        return lines, failures

    unknown = [
        str(issue)
        for card in block.get("cards") or []
        if isinstance(card, dict)
        for issue in (card.get("main_issue") or [])
        if str(issue) not in canon_labels
    ]
    if not unknown:
        lines.append(f"OK  全カードの main_issue が sample_file に実在する（{len(canon_labels)}ラベル）")
    else:
        lines.append(
            f"NG  全カードの main_issue が sample_file に実在する: "
            f"{', '.join(unknown)}（実在: {', '.join(sorted(canon_labels))}）"
        )
        failures += 1

    return lines, failures


def _verify_issue_count_source_public_json(
    theme: str, block: dict[str, Any], verification_file: str
) -> tuple[list[str], int]:
    """課題57: 件数の出所が公開データJSONのテーマの整合を、非公開正典なしで検査する。

    verification_file（仮名化検証データ）から数え直した論点別意見数と、公開データJSONの
    件数を突き合わせる。この検査は非公開正典が無くても実行できる。非公開正典との完全な
    バイト単位の照合は `scripts/verify_public_registry.py --against-private` が別に行う。
    """
    lines: list[str] = []
    failures = 0
    public_path = ROOT / "data" / "public" / "themes" / f"{theme}.json"
    if not public_path.is_file():
        return [
            f"NG  {theme}: 公開データJSONがありません: {public_path}"
            f"（scripts/build_public_registry.py --topic {theme} を先に実行する）"
        ], 1

    verification_counts = count_by_issue(load_records(verification_file), "opinion")
    public_counts = count_by_issue_from_public_json(theme)

    # 仮名化検証データは「該当する意見が0件」の論点を行として保持しない。
    # 公開JSONは全論点を固定IDで出すため0件も明示する。この表現差だけで、
    # 同じ集計を不一致にしない。
    labels = set(verification_counts) | set(public_counts)
    if all(verification_counts.get(label, 0) == public_counts.get(label, 0) for label in labels):
        lines.append(
            f"OK  公開データJSONの論点別件数が仮名化検証データと一致する（{len(public_counts)}論点）"
        )
    else:
        mismatches = {
            label: (verification_counts.get(label), public_counts.get(label))
            for label in labels
            if verification_counts.get(label, 0) != public_counts.get(label, 0)
        }
        lines.append(
            "NG  公開データJSONの論点別件数が仮名化検証データと一致する: "
            + ", ".join(f"{label}=検証{v}/公開{p}" for label, (v, p) in mismatches.items())
        )
        failures += 1

    canon_labels = set(public_counts)
    unknown = [
        str(issue)
        for card in block.get("cards") or []
        if isinstance(card, dict)
        for issue in (card.get("main_issue") or [])
        if str(issue) not in canon_labels
    ]
    if not unknown:
        lines.append(f"OK  全カードの main_issue が公開データJSONに実在する（{len(canon_labels)}ラベル）")
    else:
        lines.append(
            f"NG  全カードの main_issue が公開データJSONに実在する: "
            f"{', '.join(unknown)}（実在: {', '.join(sorted(canon_labels))}）"
        )
        failures += 1

    return lines, failures


def _http_200(url: str) -> bool:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "issue-stance-aggregator-theme-verifier/1.0"},
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return response.status == 200
    except (OSError, urllib.error.URLError):
        return False


def verify_theme_page(
    theme: str,
    *,
    root: Path = ROOT,
    themes_path: Path = THEMES_YAML,
    config_path: Path | None = None,
    html_path: Path | None = None,
    url_checker: Callable[[str], bool] = _http_200,
) -> tuple[list[str], int]:
    themes = parse_themes_yaml(themes_path)
    if theme not in themes:
        raise ValueError(f"THEMES.yaml にテーマがありません: {theme}")
    theme_data = themes[theme]
    config_path = config_path or root / "configs" / f"{theme}-reaction-map.json"
    html_path = html_path or root / str(theme_data.get("html") or f"docs/{theme}-reaction-map.html")

    config = json.loads(config_path.read_text(encoding="utf-8")) if config_path.is_file() else {}
    page = html_path.read_text(encoding="utf-8")
    verification_file = theme_data.get("verification_file") or theme_data.get("sample_file")
    rows = load_sample_records(root, theme, verification_file)
    count = len(rows)
    arguments = config.get("arguments")
    # 山なみ（課題54）形式は、旧デザイン前提のいくつかの検査が目印を見失う
    # （課題54段階2）。ページに埋め込まれた PLANET_DATA の有無で判定し、
    # 該当する検査だけ山なみ向けの検算に差し替える。他10テーマは今まで通り。
    planet_data = _planet_data(page)
    planet_mode = planet_data is not None
    lines = [f"=== {theme} ==="]
    failures = 0

    if arguments is not None:
        if _arguments_complete(arguments):
            lines.append("OK  arguments 全フィールドが埋まっている")
        else:
            lines.append("NG  arguments 全フィールドが埋まっている")
            failures += 1

    sources = arguments.get("sources", []) if isinstance(arguments, dict) else []
    invalid_sources = [
        str(source.get("url") or "")
        for source in sources
        if not url_checker(str(source.get("url") or ""))
    ]
    if arguments is not None:
        if sources and not invalid_sources:
            lines.append(f"OK  sources のリンクが全て有効（HTTP 200、{len(sources)}件）")
        else:
            detail = ", ".join(invalid_sources) if invalid_sources else "sources なし"
            lines.append(f"NG  sources のリンクが全て有効（HTTP 200）: {detail}")
            failures += 1

    if planet_mode:
        # 「30秒でわかる論拠」の役目は #planet-block の編集部横断整理（editorial.findings）
        # が引き継ぐ。位置の突き合わせではなく、その役目が実際に果たされているか
        # （3種の観点が最低1件ずつ揃っているか）を見る。
        findings = (planet_data.get("editorial") or {}).get("findings") or []
        kinds = {f.get("kind") for f in findings}
        required_kinds = {"shared_premise", "real_conflict", "still_unknown"}
        missing_kinds = required_kinds - kinds
        if findings and not missing_kinds:
            lines.append(f"OK  編集部の横断整理が論拠の役目を引き継いでいる（{len(findings)}件、3観点とも有）")
        else:
            detail = "findings が空" if not findings else f"欠落: {', '.join(sorted(missing_kinds))}"
            lines.append(f"NG  編集部の横断整理が論拠の役目を引き継いでいる: {detail}")
            failures += 1
    else:
        arguments_pos = page.find('id="strongest-arguments"')
        issue_voices = re.search(r"\d+つの論点とXの声", page)
        representative_positions = [
            pos for pos in (
                page.find("象限別の代表的な声"),
                page.find("代表サンプル"),
                issue_voices.start() if issue_voices else -1,
            ) if pos >= 0
        ]
        representative_pos = min(representative_positions, default=-1)
        if arguments is not None:
            entry_pos = page.find('id="bukatsu-entry-title"')
            bukatsu_reading_order = (
                theme == "bukatsu-chiiki"
                and entry_pos >= 0
                and representative_pos >= 0
                and arguments_pos >= 0
                and entry_pos < representative_pos < arguments_pos
            )
            if arguments_pos >= 0 and representative_pos >= 0 and (arguments_pos < representative_pos or bukatsu_reading_order):
                lines.append("OK  論拠と代表投稿の並びがテーマ設計に一致する")
            else:
                lines.append("NG  論拠と代表投稿の並びがテーマ設計に一致する")
                failures += 1

    lines.append("=== 数字の分離 ===")

    if "社会全体の世論調査ではありません。" in page:
        lines.append("OK  「世論調査ではありません」が存在する")
    else:
        lines.append("NG  「世論調査ではありません」が存在する")
        failures += 1

    conditions_pos = page.find("<!-- RESEARCH_CONDITIONS_START -->")
    stats_pos = page.find('<section class="stats')
    if planet_mode:
        # この検査が守っていたのは「4つの注目ポイント（insight-stats）より注意書きが先」。
        # 山なみはinsight-statsごと#planet-blockに置き換えており、
        # 該当セクションが本当に無いことを確認したうえでOKとする
        # （stats_pos>=0のまま残っていたら旧デザインの生成物が混入している証拠なので拾う）。
        caution_pos = page.find('id="caution"')
        if conditions_pos >= 0 and caution_pos >= 0 and stats_pos < 0:
            lines.append("OK  注意書きが最初の数値表示より前にある（insight-statsは山なみに引き継がれ不在）")
        else:
            lines.append("NG  注意書きが最初の数値表示より前にある（山なみ形式）")
            failures += 1
    elif conditions_pos >= 0 and stats_pos >= 0 and conditions_pos < stats_pos:
        lines.append("OK  注意書きが最初の数値表示より前にある")
    else:
        lines.append("NG  注意書きが最初の数値表示より前にある")
        failures += 1

    topic_script = (root / "docs" / "topic-modern.js").read_text(encoding="utf-8")
    vote_script = (root / "docs" / "vote2d.js").read_text(encoding="utf-8")
    if (
        "参加者投票 n=" in topic_script
        and "参加者投票 n=" in vote_script
        and ('data-vote-topic="' in page or 'data-fv-topic="' in page)
    ):
        lines.append("OK  参加者投票に n=表記がある")
    else:
        lines.append("NG  参加者投票に n=表記がある")
        failures += 1

    source = str(theme_data.get("sample_source") or "")
    period = str(theme_data.get("sample_period") or "")
    period_label = _period_label(period)
    collected_count_texts = (
        f"{source}で取得した公開投稿 {count}件",
        f"{source}で取得した公開投稿{count}件",
    )
    conditions_ok = (
        any(text in page for text in collected_count_texts)
        and f"取得期間: {period_label}" in page
    )
    if not conditions_ok and "<!-- PLANET_SECTION_START -->" in page:
        # The owner removed Henoko's duplicate source box; inspect the visible map notice.
        caution = re.search(r'<p class="caution" id="caution">(.*?)</p>', page, re.S)
        visible = re.sub(r"<[^>]+>", "", caution.group(1)) if caution else ""
        conditions_ok = (source.replace("Yahooリアルタイム", "Yahoo!リアルタイム") in visible
                         and period_label in visible
                         and f"収集{count}件" in visible)
    if conditions_ok:
        lines.append(f"OK  調査条件（取得元・期間・件数）が表示されている（{period_label}）")
    else:
        lines.append("NG  調査条件（取得元・期間・件数）が表示されている")
        failures += 1

    # 代表投稿の確認表示は data/review-ledger.json の記録と一致していなければならない。
    # かつて全11テーマが同じ「AI分類・人間による代表投稿の確認あり」を表示していたが、
    # 何を何件確認したのかの記録が無く、検証できない主張になっていた（2026-08-12）。
    expected_note = _expected_review_note(root, theme)
    if not _show_review_note(root, theme):
        if '<span class="review-note">' not in page:
            lines.append("OK  代表投稿の確認表示はテーマ設定により非表示")
        else:
            lines.append("NG  代表投稿の確認表示が非表示設定のテーマに残っている")
            failures += 1
    elif expected_note is None:
        lines.append("NG  代表投稿の確認表示: data/review-ledger.json に記録がない")
        failures += 1
    elif theme == "ai-copyright" and expected_note not in page and not re.search(
        r'<span class=["\']review-note["\']>', page
    ):
        if 'id="issue-cards"' in page:
            lines.append("OK  代表投稿の確認記録は台帳に保持し、ページ上の制作説明文は省略")
        else:
            lines.append("NG  代表投稿の確認記録は台帳にあるが、投稿例がページにない")
            failures += 1
    # 確認表示は <span class="review-note"> で囲む。この件数は台帳由来で正典からは
    # 導けないため、verify_number_provenance.py が「ここだけ」除外できるようにしている。
    elif f'<span class="review-note">{expected_note}</span>' in page:
        lines.append(f"OK  代表投稿の確認表示が台帳と一致する（{expected_note}）")
    elif f"／{expected_note}）" in page:
        lines.append(
            "NG  代表投稿の確認表示が review-note で囲まれていない"
            "（scripts/seo/apply_review_note.py を実行すること）"
        )
        failures += 1
    else:
        lines.append(f"NG  代表投稿の確認表示が台帳と一致する: 「{expected_note}」であるべき")
        failures += 1

    gate_text = page + "\n" + topic_script + "\n" + vote_script
    gate_tokens = ("lockArenaUntilVote", "arena-is-locked", "まず投票してから", "blur(8px)")
    found_gates = [token for token in gate_tokens if token in gate_text]
    if not found_gates:
        lines.append("OK  投票ゲート（blur / lockArenaUntilVote）が存在しない")
    else:
        lines.append(f"NG  投票ゲートが存在する: {', '.join(found_gates)}")
        failures += 1

    opinion_count = sum(
        1
        for row in rows
        if bool(
            (row.get("classification") or row).get(
                "is_opinion", row.get("is_opinion")
            )
        )
    )
    if planet_mode:
        # HTML内の文言探しではなく、埋め込みJSON自身の総数を正典（sample_file実数）
        # と突き合わせる。表示文言が変わっても壊れない。
        totals = planet_data.get("totals") or {}
        if totals.get("collected") == count and totals.get("opinions") == opinion_count:
            lines.append(f"OK  件数表示が sample_file の実数と一致する（全{count}件 / 意見{opinion_count}件）")
        else:
            lines.append(
                f"NG  件数表示が sample_file の実数と一致する"
                f"（期待: 全{count}件/意見{opinion_count}件、PLANET_DATA: {totals}）"
            )
            failures += 1
    elif arguments is not None:
        expected_count_texts = (f"公開投稿 {count}件", f"公開投稿{count}件")
        classified_count = sum(
            1
            for row in rows
            if (row.get("classification") or row).get("main_issue")
        )
        map_count_texts = (
            f">{count}件 | セクター=",
            f">意見{opinion_count}件 | セクター=",
            f">{opinion_count}件 | セクター=",
            # アリーナが論点分類済みのレコードだけを描いているテーマ
            f">{classified_count}件 | セクター=",
            # 表示文言に依存しない目印（再設計後のページ。旧キャプションを持たない）
            f'data-arena-total="{opinion_count}"',
        )
        if any(text in page for text in expected_count_texts) and any(
            text in page for text in map_count_texts
        ):
            detail = f"全{count}件 / 意見{opinion_count}件" if opinion_count != count else f"{count}件"
            lines.append(f"OK  件数表示が sample_file の実数と一致する（{detail}）")
        else:
            lines.append(f"NG  件数表示が sample_file の実数と一致する（期待: {count}件）")
            failures += 1

    if planet_mode:
        # 論点カード→SNS反応マップという旧デザインの順序概念が無いため対象外。
        # 同じ役目（論点をひと通り見せてから編集部整理を出す）は
        # 山なみ本体の描画順そのもので担保され、上の編集部横断整理の検査で見ている。
        lines.append("OK  arguments は6つの論点の後、SNS反応マップの前にある（山なみ形式のため対象外）")
    else:
        explainer_pos = page.find('id="explainer-section"')
        map_pos = page.find("<h2>SNS反応マップ</h2>")
        if map_pos < 0:
            # 見出し文言に依存しない目印（再設計後のページ）
            map_pos = page.find('id="issue-arena-section"')
        if arguments is not None:
            if explainer_pos >= 0 and arguments_pos > explainer_pos and map_pos > arguments_pos:
                lines.append("OK  arguments は6つの論点の後、SNS反応マップの前にある")
            else:
                lines.append("NG  arguments は6つの論点の後、SNS反応マップの前にある")
                failures += 1

    lines.append("=== 論点カードのデータ整合 ===")
    source_lines, source_failures = verify_issue_count_source(
        theme, config, verification_file
    )
    lines.extend(source_lines)
    failures += source_failures

    lines.append("=== 母数の統一 ===")
    denominator_lines, denominator_failures = verify_denominators(
        theme, config, rows, page, root
    )
    lines.extend(denominator_lines)
    failures += denominator_failures

    cards: list[dict[str, Any]] = []
    if planet_mode:
        lines.append("=== 論点ごとの内訳（島・立場別シェア） ===")
        breakdown_lines, breakdown_failures = verify_planet_breakdowns(theme, page, planet_data)
        lines.extend(breakdown_lines)
        failures += breakdown_failures
        # 最大勢力バッジ検査が使う counts（旧デザインのカード構造は無いので
        # PLANET_DATA の論点合計から作る。card_counts は呼ばない）。
        cards = [
            {"slug": issue["id"], "count": issue["count"]}
            for issue in planet_data.get("issues", [])
        ]
    else:
        lines.append("=== 論点カード ===")
        try:
            cards = card_counts(theme, config, verification_file)
        except IssueCountError as exc:
            lines.append(f"NG  論点カードの件数を分類結果から計算できる: {exc}")
            return lines, failures + 1

        missing = [
            card["slug"]
            for card in cards
            if f'id="{span_id(theme, str(card["slug"]))}"' not in page
        ]
        if not missing:
            lines.append(f"OK  全カードに件数が併記されている（id付き、{len(cards)}枚）")
        else:
            lines.append(f"NG  全カードに件数が併記されている（id付き）: 欠落 {', '.join(missing)}")
            failures += 1

        mismatched = []
        for card in cards:
            marker = re.search(
                rf'<span class="explainer-count" id="{re.escape(span_id(theme, str(card["slug"])))}">(\d+)件</span>',
                page,
            )
            if not marker or int(marker.group(1)) != int(card["count"]):
                shown = marker.group(1) + "件" if marker else "なし"
                mismatched.append(f'{card["slug"]}（表示{shown} / 分類{card["count"]}件）')
        if not mismatched:
            detail = " / ".join(f'{card["slug"]}={card["count"]}' for card in cards)
            lines.append(f"OK  論点カードの件数が分類結果と一致する（{detail}）")
        else:
            lines.append(f"NG  論点カードの件数が分類結果と一致する: {', '.join(mismatched)}")
            failures += 1

    lines.append("=== 同じ数字は1回だけ ===")
    one_lines, one_failures = verify_one_number_per_page(theme, page)
    lines.extend(one_lines)
    failures += one_failures

    lines.append("=== ページ全体の件数表示 ===")
    count_lines, count_failures = verify_page_count_spans(theme, page, planet_mode)
    lines.extend(count_lines)
    failures += count_failures

    lines.append("=== 最大勢力バッジ ===")
    badge_lines, badge_failures = verify_largest_badge(theme, config, cards, page)
    lines.extend(badge_lines)
    failures += badge_failures

    return lines, failures


def main() -> int:
    parser = argparse.ArgumentParser(description="テーマページの完成条件を検証する")
    parser.add_argument("theme", nargs="?", help="THEMES.yaml のテーマslug（省略時は全テーマ）")
    parser.add_argument("--config", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--html", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    try:
        if args.theme:
            lines, failures = verify_theme_page(
                args.theme,
                config_path=args.config,
                html_path=args.html,
            )
        else:
            if args.config or args.html:
                parser.error("--config/--html は個別テーマ指定時のみ使用できます")
            lines = []
            failures = 0
            for theme in parse_themes_yaml(THEMES_YAML):
                theme_lines, theme_failures = verify_theme_page(theme)
                lines.extend(theme_lines)
                failures += theme_failures
            rebuild = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "verify_builder_rebuildability.py")],
                cwd=ROOT,
                text=True,
                capture_output=True,
            )
            lines.append(rebuild.stdout.strip())
            if rebuild.stderr.strip():
                lines.append(rebuild.stderr.strip())
            if rebuild.returncode:
                failures += 1
            lines.append(f"=== 全テーマ結果: {len(parse_themes_yaml(THEMES_YAML))}件 / NG {failures}件 ===")
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}")
        return 1
    print("\n".join(lines))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
