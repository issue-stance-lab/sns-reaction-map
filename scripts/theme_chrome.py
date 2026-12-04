"""Render the shared theme-page chrome without reserializing article content."""
from datetime import date
from html import escape
import json
from pathlib import Path
import re

from build_top_page import load_config, parse_themes_yaml, render_footer, render_header


def render_theme_chrome(page: str, public: dict, root: Path) -> str:
    cfg = load_config(root / "configs/top-page.json")
    themes = parse_themes_yaml(root / "THEMES.yaml")
    card = cfg["topics_section"]["cards"][public["theme_id"]]
    crumbs = [
        ("トップ", "./"),
        (card["category"], "./#topics"),
        (card["title"], None),
    ]
    breadcrumb = (
        '<nav class="theme-breadcrumb" aria-label="パンくずリスト">'
        + ' <span aria-hidden="true">›</span> '.join(
            f'<a href="{href}">{escape(label)}</a>' if href
            else f'<span aria-current="page">{escape(label)}</span>'
            for label, href in crumbs
        )
        + '</nav>'
    )
    canonical = re.search(r'<link[^>]+rel="canonical"[^>]+href="([^"]+)"', page)
    if not canonical:
        raise ValueError("テーマページに canonical がありません")
    home = canonical[1].rsplit("/", 1)[0] + "/"
    schema = {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": index, "name": label, "item": url}
            for index, ((label, _), url) in enumerate(
                zip(crumbs, (home, home + "#topics", canonical[1])), start=1
            )
        ],
    }
    structured = json.dumps(schema, ensure_ascii=False).replace("<", "\\u003c")
    day = date.fromisoformat(public["updated_on"])
    byline = (
        '<div class="theme-byline"><b>SNS反応まっぷ編集部</b>'
        f'<span>更新 <time datetime="{day}">{day.year}年{day.month}月{day.day}日</time></span>'
        f'<span>収集 {public["collected_count"]:,}件・意見 {public["opinion_count"]:,}件</span>'
        '<a href="about.html#method">調査方法 ›</a></div>'
    )
    share = (
        '<div class="theme-share" aria-label="このページを共有">'
        '<a data-share-x target="_blank" rel="noopener" hidden>Xで共有</a>'
        '<button type="button" hidden>リンクをコピー</button>'
        '<span role="status"></span></div>\n'
    )
    page = page.replace(
        "</head>",
        '<link rel="stylesheet" href="site-header-footer.css">\n'
        f'<script type="application/ld+json">{structured}</script>\n</head>',
        1,
    )
    page = re.sub(
        r'<header class="modern-site-header".*?</header>',
        lambda _: render_header(cfg, theme=True) + breadcrumb, page, count=1, flags=re.S,
    )
    page = page.replace("</h1>", "</h1>" + byline, 1)
    page = re.sub(
        r'<section\b[^>]*\bid="related-topics"',
        lambda m: share + m[0], page, count=1,
    )
    page = re.sub(
        r'(</main>\s*)<footer\b.*?</footer>',
        lambda m: m[1] + render_footer(cfg, themes).rstrip(), page, count=1, flags=re.S,
    )
    return page
