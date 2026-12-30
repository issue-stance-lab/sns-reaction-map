#!/usr/bin/env python3
"""THEMES.yaml の正典データと公開データcatalogから docs/index.html の統計を同期する。"""

from __future__ import annotations

import json
import re
import sys
from datetime import date
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
THEMES_YAML = ROOT / "THEMES.yaml"
INDEX_HTML = ROOT / "docs" / "index.html"
PUBLIC_CATALOG = ROOT / "data" / "public" / "catalog.json"


class PortalStatsError(RuntimeError):
    """ポータル統計の入力または置換先が不正なときの例外。"""


def _scalar(block: str, key: str) -> str | None:
    match = re.search(
        rf"^    {re.escape(key)}:[ \t]*([^#\n]*?)(?:[ \t]+#.*)?$",
        block,
        re.MULTILINE,
    )
    if not match:
        return None
    value = match.group(1).strip().strip('"').strip("'")
    return value or None


def parse_themes_yaml(path: Path = THEMES_YAML) -> dict[str, dict[str, Any]]:
    """THEMES.yaml から同期に必要な明示フィールドだけを読み込む。"""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise PortalStatsError(f"THEMES.yaml を読めません: {path}: {exc}") from exc

    theme_pattern = re.compile(r"^  (\w[\w-]*):\s*$", re.MULTILINE)
    positions = [(match.start(), match.group(1)) for match in theme_pattern.finditer(text)]
    themes: dict[str, dict[str, Any]] = {}

    for index, (position, name) in enumerate(positions):
        end = positions[index + 1][0] if index + 1 < len(positions) else len(text)
        block = text[position:end]
        themes[name] = {
            "title": _scalar(block, "title"),
            "html": _scalar(block, "html"),
            "published": _scalar(block, "published") == "done",
            "page_v3": _scalar(block, "page_v3") == "done",
            "sample_file": _scalar(block, "sample_file"),
            "verification_file": _scalar(block, "verification_file"),
            "sample_period": _scalar(block, "sample_period"),
            "sample_period_source": _scalar(block, "sample_period_source"),
            "sample_source": _scalar(block, "sample_source"),
            "refresh_config": _scalar(block, "refresh_config"),
            "page_update_mode": _scalar(block, "page_update_mode"),
            "collect_at": _scalar(block, "collect_at"),
            "collect_mode": _scalar(block, "collect_mode") or "scheduled",
            "published_at": _scalar(block, "published_at"),
            "updated_at": _scalar(block, "updated_at"),
            "page_updated_at": _scalar(block, "page_updated_at"),
            "refresh_at": _scalar(block, "refresh_at"),
            "pending_wave": _scalar(block, "pending_wave"),
            "collect_delta": _scalar(block, "collect_delta"),
            "x_posted_at": _scalar(block, "x_posted_at"),
        }

    if not themes:
        raise PortalStatsError(f"テーマを1件も読み込めません: {path}")
    return themes


def _parse_iso_date(value: str | None, *, theme: str, field: str) -> date:
    if not value:
        raise PortalStatsError(f"{theme}: {field} がありません")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise PortalStatsError(f"{theme}: {field} が YYYY-MM-DD ではありません: {value}") from exc


def load_sample_records(root: Path, theme: str, relative_path: str | None) -> list[dict[str, Any]]:
    if not relative_path:
        raise PortalStatsError(f"{theme}: sample_file がありません")

    path = (root / relative_path).resolve()
    try:
        path.relative_to(root.resolve())
    except ValueError as exc:
        raise PortalStatsError(f"{theme}: sample_file がリポジトリ外を指しています: {relative_path}") from exc

    try:
        records = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise PortalStatsError(f"{theme}: sample_file が存在しません: {relative_path}") from exc
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise PortalStatsError(f"{theme}: sample_file を読めません: {relative_path}: {exc}") from exc

    if not isinstance(records, list):
        raise PortalStatsError(f"{theme}: sample_file のルートはJSON配列である必要があります: {relative_path}")
    if not records:
        raise PortalStatsError(f"{theme}: sample_file が0件です: {relative_path}")
    if not all(isinstance(record, dict) for record in records):
        raise PortalStatsError(f"{theme}: sample_file の各レコードはJSONオブジェクトである必要があります: {relative_path}")
    return records


def load_public_catalog(path: Path = PUBLIC_CATALOG) -> dict[str, dict[str, Any]]:
    """課題57で作った公開データcatalogを読む（意見数・主要論点数の正典）。"""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise PortalStatsError(f"公開データcatalogを読めません: {path}: {exc}") from exc
    return {theme["theme_id"]: theme for theme in data["themes"]}


def synthetic_record_count(records: list[dict[str, Any]]) -> int:
    """tweet_id または source が synthetic のレコード数。"""
    return sum(
        str(record.get("tweet_id", "")).lower().startswith("synthetic_")
        or "synthetic" in str(record.get("source", "")).lower()
        for record in records
    )


def count_sample_records(root: Path, theme: str, relative_path: str | None) -> int:
    return len(load_sample_records(root, theme, relative_path))


def compute_stats(
    themes: dict[str, dict[str, Any]],
    root: Path = ROOT,
    *,
    today: date | None = None,
    allow_synthetic: bool = False,
) -> dict[str, Any]:
    published = {name: theme for name, theme in themes.items() if theme["published"]}
    if not published:
        raise PortalStatsError("published: done のテーマがありません")

    catalog_path = root / "data" / "public" / "catalog.json"
    catalog = load_public_catalog(catalog_path) if catalog_path.exists() else None

    counts: dict[str, int] = {}
    opinion_counts: dict[str, int] = {}
    issue_counts: dict[str, int] = {}
    updated_dates: list[date] = []
    theme_updated_dates: dict[str, date] = {}
    refresh_dates: list[date] = []
    refresh_at_missing: list[str] = []
    collect_dates: dict[str, date] = {}
    collect_at_missing: list[str] = []
    collect_event_driven: list[str] = []
    synthetic_counts: dict[str, int] = {}
    today = date.today() if today is None else today
    for name, theme in published.items():
        for field in ("sample_period", "sample_source"):
            if not theme.get(field):
                raise PortalStatsError(f"{name}: {field} がありません")
        records = load_sample_records(
            root, name, theme.get("verification_file") or theme.get("sample_file")
        )
        counts[name] = len(records)
        synthetic_counts[name] = synthetic_record_count(records)
        if synthetic_counts[name] and not allow_synthetic:
            raise PortalStatsError(
                f"{name}: sample_file に synthetic な tweet_id/source が"
                f" {synthetic_counts[name]}件あります"
            )
        if catalog is not None:
            # 課題57: 意見数・主要論点数は公開データcatalogだけが正典。ここでは再計算しない。
            entry = catalog.get(name)
            if entry is None:
                raise PortalStatsError(
                    f"{name}: 公開データcatalogにテーマがありません"
                    "（scripts/build_public_registry.py --all を先に実行する）"
                )
            if entry["collected_count"] != counts[name]:
                raise PortalStatsError(
                    f"{name}: catalogのcollected_count({entry['collected_count']:,})が"
                    f" sample_fileの実件数({counts[name]:,})と不一致です"
                    "（scripts/build_public_registry.py --all を再実行して同期する）"
                )
            opinion_counts[name] = entry["opinion_count"]
            issue_counts[name] = entry["named_issue_count"]
        data_date = _parse_iso_date(theme.get("updated_at"), theme=name, field="updated_at")
        page_value = theme.get("page_updated_at")
        page_date = _parse_iso_date(page_value, theme=name, field="page_updated_at") if page_value else data_date
        theme_updated_dates[name] = max(data_date, page_date)
        updated_dates.append(theme_updated_dates[name])
        refresh_at = theme.get("refresh_at")
        if refresh_at:
            refresh_dates.append(_parse_iso_date(refresh_at, theme=name, field="refresh_at"))
        else:
            refresh_at_missing.append(name)
        collect_at = theme.get("collect_at")
        if collect_at:
            collect_dates[name] = _parse_iso_date(collect_at, theme=name, field="collect_at")
        elif theme.get("collect_mode") == "event-driven":
            collect_event_driven.append(name)
        else:
            collect_at_missing.append(name)

    upcoming_refresh_dates = [refresh_at for refresh_at in refresh_dates if refresh_at >= today]
    overdue_refresh_dates = [refresh_at for refresh_at in refresh_dates if refresh_at < today]
    overdue_collect = {
        name: collect_at
        for name, collect_at in collect_dates.items()
        if collect_at < today
    }

    return {
        "total_posts": sum(counts.values()),
        "theme_count": len(published),
        "voting_count": sum(1 for theme in published.values() if theme["page_v3"]),
        "last_updated": max(updated_dates),
        "next_update": min(upcoming_refresh_dates) if upcoming_refresh_dates else None,
        "overdue_count": len(overdue_refresh_dates),
        "badge_data": {
            str(theme.get("html") or name).removeprefix("docs/"): {
                key: value
                for key, value in (
                    ("pub", theme.get("published_at")),
                    ("upd", theme.get("updated_at")),
                    ("delta", theme.get("collect_delta")),
                    ("xpost", theme.get("x_posted_at")),
                )
                if value
            }
            for name, theme in published.items()
        },
        "latest_themes": [
            (name, theme.get("title"), theme.get("collect_delta") if str(theme.get("updated_at")) == theme_updated_dates[name].isoformat() else None)
            for name, theme in published.items()
            if theme_updated_dates[name] == max(updated_dates)
        ],
        "sample_counts": counts,
        "opinion_counts": opinion_counts if catalog is not None else None,
        "issue_counts": issue_counts if catalog is not None else None,
        "total_opinions": sum(opinion_counts.values()) if catalog is not None else None,
        "synthetic_counts": synthetic_counts,
        "refresh_at_missing": refresh_at_missing,
        "collect_at_missing": collect_at_missing,
        "collect_event_driven": collect_event_driven,
        "overdue_collect": overdue_collect,
        "today": today,
    }


FEATURED_MIN_OPINIONS = 300


def select_featured_themes(
    themes: dict[str, dict[str, Any]],
    stats: dict[str, Any],
    *,
    count: int = 5,
) -> list[str]:
    """公開テーマから注目枠を選ぶ。updated_at が新しい順、意見300件未満は対象外（課題「トップの動的表示」）。"""
    opinion_counts = stats.get("opinion_counts") or {}
    eligible = [
        name
        for name, theme in themes.items()
        if theme["published"] and opinion_counts.get(name, 0) >= FEATURED_MIN_OPINIONS
    ]
    if len(eligible) < count:
        raise PortalStatsError(
            f"注目枠に必要な{count}テーマに届きません"
            f"（意見{FEATURED_MIN_OPINIONS}件以上の公開テーマが{len(eligible)}件）"
        )
    # 名前昇順を土台にした安定ソートで、updated_at が同日のときは名前昇順で揃える。
    ordered = sorted(eligible)
    ordered.sort(key=lambda name: themes[name]["updated_at"], reverse=True)
    return ordered[:count]


def _current_feature_theme(html: str) -> str | None:
    match = re.search(
        r'<a class="feature-card"[^>]*>.*?id="feature-count-([\w-]+)"', html, re.DOTALL
    )
    return match.group(1) if match else None


def _current_question_themes(html: str) -> list[str]:
    return re.findall(r'<a class="question-card" data-theme="([\w-]+)"', html)


def replacement_specs(stats: dict[str, Any], html: str) -> list[tuple[str, str, str]]:
    last_updated: date = stats["last_updated"]
    next_update: date | None = stats["next_update"]
    updated_short = f"{last_updated.month}/{last_updated.day}"
    updated_long = f"{last_updated.year}年{last_updated.month}月{last_updated.day}日"
    latest_summary = "・".join(
        f'{title}に<span id="latest-update-delta-{name}">{int(delta):,}</span>件追加' if delta else str(title)
        for name, title, delta in stats["latest_themes"]
    )
    if stats["overdue_count"]:
        next_badge = f'<span class="update-next-badge">更新予定を確認中（{stats["overdue_count"]}テーマ）</span>'
    elif next_update:
        # 残り日数はHTMLに焼き込まない。日付をまたぐたびに古くなり、
        # このスクリプトを毎日実行しない限り検査が毎日落ちる（課題39）。
        # 空の span をJSが開いた時点で埋めるので、表示は常に正しい。
        next_badge = f'<span class="update-next-badge">次回更新: {next_update.month}月{next_update.day}日<span id="update-bar-days"></span></span>'
    else:
        next_badge = '<span class="update-next-badge">更新予定を確認中</span>'
    next_iso = next_update.isoformat() if next_update else stats["today"].isoformat()
    badge_json = json.dumps(stats["badge_data"], ensure_ascii=False, separators=(",", ":"))

    specs = [
        (
            "収集した投稿の用語",
            r"<small>分析済み投稿</small>|<small>分類済み投稿</small>|<small>収集した投稿</small>",
            "<small>収集した投稿</small>",
        ),
        ("hero-total-samples", r'(<strong id="hero-total-samples">)[^<]*(</strong>)', rf'\g<1>{stats["total_posts"]:,}\2'),
        ("公開中のテーマ", r'(<small>公開中のテーマ</small><strong>)\d+(</strong>)', rf'\g<1>{stats["theme_count"]}\2'),
        ("投票受付中", r'(<em>)\d+テーマで投票受付中(</em>)', rf'\g<1>{stats["voting_count"]}テーマで投票受付中\2'),
        ("em更新日", r'(<strong id="hero-total-samples">[^<]*</strong><em>)[^<]*(</em>)', rf'\g<1>{updated_short}更新\2'),
        # 終端の「）」は update-body の閉じタグ直前にあるものだけを見る。テーマ名そのものに
        # 括弧が入る（皇室典範改正（女性皇族の皇籍維持・旧宮家養子））と、単純な `（.*?）` は
        # 題名の途中で切れ、2回目の実行で違う文字列になって空振り検査が落ちる。
        ("更新バー本文", r'最終更新: <strong>[^<]+</strong>（.*?）(?=</span>)', f'最終更新: <strong>{updated_long}</strong>（{latest_summary}）'),
        (
            "update-bar次回更新",
            r'<span class="update-next-badge">(?:[^<]+|<span id="update-bar-days">[^<]*</span>)*</span>',
            next_badge,
        ),
        ("JS次回更新", r"new Date\('\d{4}-\d{2}-\d{2}T00:00:00\+09:00'\)", f"new Date('{next_iso}T00:00:00+09:00')"),
        ("JS期限超過表示", r"txt=days>0\?'（あと'\+days\+'日）':days===0\?'（本日更新予定）':'[^']+'", "txt=days>0?'（あと'+days+'日）':days===0?'（本日更新予定）':'（予定を確認中）'"),
        ("バッジデータ", r"var B=\{.*?\};", f"var B={badge_json};"),
    ]
    if stats["total_opinions"] is not None:
        specs.append(
            (
                "hero-total-opinions",
                r'(<strong id="hero-total-opinions">)[^<]*(</strong>)',
                rf'\g<1>{stats["total_opinions"]:,}\2',
            )
        )
    feature_theme = _current_feature_theme(html)
    if feature_theme and feature_theme in stats["sample_counts"]:
        specs.append(
            (
                f"注目テーマ件数 {feature_theme}",
                rf'(<strong id="feature-count-{re.escape(feature_theme)}">)[^<]*(</strong>)',
                rf'\g<1>{stats["sample_counts"][feature_theme]:,}\2',
            )
        )
    for theme in _current_question_themes(html):
        if theme not in stats["sample_counts"]:
            continue
        specs.append(
            (
                f"注目の問い件数 {theme}",
                rf'(<strong id="featured-count-{re.escape(theme)}">)[^<]*(</strong>)',
                rf'\g<1>{stats["sample_counts"][theme]:,}\2',
            )
        )
    for theme, count in stats["sample_counts"].items():
        specs.append(
            (
                f"テーマカード件数 {theme}",
                rf'(<strong id="topic-count-{re.escape(theme)}">)[^<]*(</strong>)',
                rf'\g<1>{count:,}\2',
            )
        )
    for theme, count in (stats["opinion_counts"] or {}).items():
        specs.append(
            (
                f"テーマカード意見数 {theme}",
                rf'(<strong id="topic-opinion-{re.escape(theme)}">)[^<]*(</strong>)',
                rf'\g<1>{count:,}\2',
            )
        )
    for theme, count in (stats["issue_counts"] or {}).items():
        specs.append(
            (
                f"テーマカード主要論点数 {theme}",
                rf'(<strong id="topic-issues-{re.escape(theme)}">)[^<]*(</strong>)',
                rf'\g<1>{count}\2',
            )
        )
    return specs


def update_html(html: str, stats: dict[str, Any]) -> str:
    for label, pattern, replacement in replacement_specs(stats, html):
        html, count = re.subn(pattern, replacement, html)
        if count == 0:
            raise PortalStatsError(f"置換が0件です: {label}")
    return html


def sync_seo_dates(themes: dict[str, dict[str, Any]], root: Path, *, dry_run: bool = False) -> bool:
    """検索表示の日付も同じテーマ台帳から作る。"""
    path = root / "configs/theme-seo.json"
    original = path.read_text(encoding="utf-8")
    data = json.loads(original)
    changed = False
    for entry in data["themes"]:
        name = entry["id"]
        theme = themes[name]
        data_date = _parse_iso_date(theme.get("updated_at"), theme=name, field="updated_at")
        page_value = theme.get("page_updated_at")
        page_date = _parse_iso_date(page_value, theme=name, field="page_updated_at") if page_value else data_date
        value = max(data_date, page_date).isoformat()
        if entry["dateModified"] != value:
            entry["dateModified"] = value
            changed = True
    if changed and not dry_run:
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return changed


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    dry_run = "--dry-run" in argv
    try:
        themes = parse_themes_yaml()
        stats = compute_stats(themes)
        html_original = INDEX_HTML.read_text(encoding="utf-8")
        html_new = update_html(html_original, stats)
        seo_changed = sync_seo_dates(themes, ROOT, dry_run=dry_run)
    except (OSError, PortalStatsError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print("=== sync_portal_stats ===")
    if seo_changed:
        print("  SEO更新日: " + ("変更予定" if dry_run else "更新しました"))
    print(f"  分類済み投稿: {stats['total_posts']:,}件")
    print(f"  公開テーマ:   {stats['theme_count']}テーマ")
    print(f"  投票受付中:   {stats['voting_count']}テーマ")
    print(f"  最終更新:       {stats['last_updated'].isoformat()}")
    next_label = stats["next_update"].isoformat() if stats["next_update"] else "未定"
    print(f"  次回更新:       {next_label}")
    print(f"  期限超過:       {stats['overdue_count']}テーマ")

    if html_original == html_new:
        print("  → 変更なし（すでに同期済み）")
    elif dry_run:
        print("  → [dry-run] 変更あり（ファイルは書き換えません）")
    else:
        INDEX_HTML.write_text(html_new, encoding="utf-8")
        print(f"  → {INDEX_HTML} を更新しました")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
