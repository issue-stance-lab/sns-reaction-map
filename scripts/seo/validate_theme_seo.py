#!/usr/bin/env python3
"""Validate published theme SEO, Article JSON-LD, links, and protected integrations."""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
import xml.etree.ElementTree as ET
from datetime import date, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlparse
from zoneinfo import ZoneInfo

import yaml
from bs4 import BeautifulSoup


PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from generate_seo_assets import theme_lastmod  # noqa: E402  lastmod の決め方は生成器と共有する
REQUIRED_PAGE_TOKENS = (
    "G-K10S4YCZFH",
    "ca-pub-2542211932832864",
    "topic-modern.css?v=",
    "topic-modern.js",
)


def article_pages() -> list[tuple[str, str]]:
    """サイト内記事の (パス, lastmod)。generate_seo_assets.py と同じ一覧（scripts/build_articles.py）を使う。"""
    sys.path.insert(0, str(PROJECT_ROOT / "scripts"))
    try:
        from build_articles import article_pages as pages
    finally:
        sys.path.pop(0)
    return pages()


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def content(source: str, pattern: str) -> str | None:
    match = re.search(pattern, source, re.DOTALL | re.IGNORECASE)
    return html.unescape(match.group(1).strip()) if match else None


def local_references(source: str) -> set[str]:
    references = set(
        re.findall(r'(?:href|src)=["\']([^"\'#?]+)(?:[?#][^"\']*)?["\']', source, re.IGNORECASE)
    )
    return {
        ref
        for ref in references
        if ref
        and not re.match(r"^(?:https?:)?//|^(?:mailto:|tel:|data:|javascript:)", ref)
    }


def validate_article(
    theme: dict[str, Any],
    config: dict[str, Any],
    source: str,
    path: Path,
) -> list[str]:
    errors: list[str] = []
    expected_title = f'{theme["headline"]}｜SNS反応まっぷ'
    soup=BeautifulSoup(source,'html.parser')
    def meta(key):
        node=soup.find('meta',attrs={('property' if key.startswith('og:') else 'name'):key})
        return node.get('content') if node else None
    checks = {
        "title": (soup.title.get_text() if soup.title else None,expected_title),
        "description": (meta('description'),theme['description']),
        "og:title": (meta('og:title'),theme['headline']),
        "og:description": (meta('og:description'),theme['description']),
        "twitter:title": (meta('twitter:title'),theme['headline']),
        "twitter:description": (meta('twitter:description'),theme['description']),
        "H1": (soup.h1.get_text() if soup.h1 else None,theme.get('display_headline',theme['headline'])),
    }
    for label, (actual, expected) in checks.items():
        if actual != expected:
            errors.append(f"{path.name}: {label} mismatch: {actual!r} != {expected!r}")

    canonical = urljoin(config["site_url"], theme["url"])
    image_url = urljoin(config["site_url"], theme["image"])
    node=soup.select_one('link[rel="canonical"]')
    for label,actual,expected in (
        ('canonical',node.get('href') if node else None,canonical),
        ('og:url',meta('og:url'),canonical),
        ('og:image',meta('og:image'),image_url),
        ('twitter:image',meta('twitter:image'),image_url),
    ):
        if actual!=expected:errors.append(f"{path.name}: {label} mismatch")

    payloads: list[dict[str, Any]] = []
    for raw in re.findall(
        r'<script\s+type="application/ld\+json">\s*(.*?)\s*</script>',
        source,
        re.DOTALL | re.IGNORECASE,
    ):
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as exc:
            errors.append(f"{path.name}: invalid JSON-LD: {exc}")
            continue
        if isinstance(parsed, dict):
            payloads.append(parsed)
    articles = [item for item in payloads if item.get("@type") in {"Article", "NewsArticle"}]
    if len(articles) != 1:
        errors.append(f"{path.name}: expected one Article JSON-LD, found {len(articles)}")
    else:
        article = articles[0]
        expected_fields = {
            "@context": "https://schema.org",
            "@type": "Article",
            "headline": theme["headline"],
            "description": theme["description"],
            "image": [image_url],
            "datePublished": theme["datePublished"],
            "dateModified": theme["dateModified"],
        }
        for key, expected in expected_fields.items():
            if article.get(key) != expected:
                errors.append(f"{path.name}: JSON-LD {key} mismatch")
        if article.get("mainEntityOfPage", {}).get("@id") != canonical:
            errors.append(f"{path.name}: JSON-LD mainEntityOfPage mismatch")
        for role in ("author", "publisher"):
            entity = article.get(role) or {}
            if (
                entity.get("@type") != "Organization"
                or entity.get("name") != config["organization"]["name"]
                or entity.get("url") != urljoin(config["site_url"], config["organization"]["url"])
            ):
                errors.append(f"{path.name}: JSON-LD {role} mismatch")

    for value in (theme["datePublished"], theme["dateModified"]):
        if f'<time datetime="{value}">' not in source:
            errors.append(f"{path.name}: visible date missing for {value}")
    required_trust = [
        config["organization"]["name"],
        "世論調査ではなく",
        'href="about.html#corrections"',
    ]
    if theme.get("show_ai_process") is not False:
        required_trust.append("AIを使用した工程")
    elif "AIを使用した工程" in source:
        errors.append(f"{path.name}: hidden AI process detail remains")
    for required in required_trust:
        if required not in source:
            errors.append(f"{path.name}: visible trust detail missing: {required}")
    if source.count("<strong>データの集め方:</strong>"):
        errors.append(f"{path.name}: duplicate legacy collection-method block remains")

    tokens=REQUIRED_PAGE_TOKENS
    # 部活動の初期型（redesign-v1）だけは共通CSSを読まず独自の .site-chrome を持つ。最新の型（redesign-v2）は他テーマと同じ
    if soup.select_one('meta[name="bukatsu-layout"]') and soup.select_one('meta[name="bukatsu-layout"]').get("content") != "redesign-v2":
        tokens=tuple(t for t in tokens if t!="topic-modern.css?v=")+(".site-chrome", ".issue-panel")
    # 型（site-type.css）に組み直した高齢者のページは、topic-modern.css の代わりに型のCSSを読む（scripts/elderly_type_page.py・consumption_tax_type_page.py）
    if soup.select_one('meta[content="type-v1"]'):  # <meta name="◯◯-type" content="type-v1"> は組み直す部品（scripts/*_type_page.py）が付ける
        tokens=tuple("site-type.css" if t=="topic-modern.css?v=" else t for t in tokens)
    for token in tokens:
        if token not in source:
            errors.append(f"{path.name}: protected token missing: {token}")
    if not re.search(r'id="vote-section"|id="vote-buttons"', source):
        errors.append(f"{path.name}: vote UI missing")
    if not re.search(r"twitter\.com/intent/tweet|x\.com/intent/post|share-x-btn|id=\"share-x\"", source):
        errors.append(f"{path.name}: X share UI missing")

    for ref in local_references(source):
        target = (path.parent / ref).resolve()
        if not target.exists():
            errors.append(f"{path.name}: broken local reference: {ref}")
    return errors


def validate_llms_txt(docs_dir: Path, site_url: str, themes: list[dict[str, Any]]) -> list[str]:
    """llms.txt（課題77 案1）の存在・全公開テーマの掲載・実在URLだけを確認する。"""
    errors: list[str] = []
    path = docs_dir / "llms.txt"
    if not path.is_file():
        errors.append("llms.txt: ファイルがありません")
        return errors
    text = path.read_text(encoding="utf-8")
    for theme in themes:
        if theme["url"] not in text:
            errors.append(f"llms.txt: {theme['url']} が掲載されていません")
    for url in re.findall(r"https?://[^\s)]+", text):
        if not url.startswith(site_url):
            errors.append(f"llms.txt: サイト外のURLです: {url}")
            continue
        relative = urlparse(url).path[len(urlparse(site_url).path):]
        if not (docs_dir / relative).is_file():
            errors.append(f"llms.txt: 実在しないURLです: {url}")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="configs/theme-seo.json")
    parser.add_argument("--site-cases", default="configs/site-cases.json")
    parser.add_argument("--themes-registry", default="THEMES.yaml")
    parser.add_argument("--docs-dir", default="docs")
    args = parser.parse_args()

    config = load_json(PROJECT_ROOT / args.config)
    site_cases = load_json(PROJECT_ROOT / args.site_cases)
    themes_registry = yaml.safe_load(
        (PROJECT_ROOT / args.themes_registry).read_text(encoding="utf-8")
    ).get("themes") or {}
    docs_dir = PROJECT_ROOT / args.docs_dir
    themes = config.get("themes") or []
    errors: list[str] = []
    supabase_pages = 0

    theme_urls = {theme["url"] for theme in themes}
    case_urls = {
        case["reaction_map_url"]
        for case in site_cases.get("cases") or []
        if case.get("reaction_map_url")
    }
    if theme_urls != case_urls:
        errors.append("theme URL sets differ between theme-seo and site-cases")

    index_source = (docs_dir / "index.html").read_text(encoding="utf-8")
    for theme in themes:
        path = docs_dir / theme["url"]
        if not path.is_file():
            errors.append(f"missing theme page: {theme['url']}")
            continue
        source = path.read_text(encoding="utf-8")
        errors.extend(validate_article(theme, config, source, path))
        registry_theme = themes_registry.get(theme["id"]) or {}
        for config_key, registry_key in (
            ("datePublished", "published_at"),
            ("dateModified", "updated_at"),
        ):
            registry_value = registry_theme.get(registry_key)
            registry_date = registry_value.isoformat() if hasattr(registry_value, "isoformat") else str(registry_value)
            if config_key == "dateModified" and registry_theme.get("page_updated_at"):
                page_value = registry_theme["page_updated_at"]
                page_date = page_value.isoformat() if hasattr(page_value, "isoformat") else str(page_value)
                registry_date = max(date.fromisoformat(registry_date), date.fromisoformat(page_date)).isoformat()
            if registry_date != theme[config_key]:
                errors.append(
                    f"{path.name}: {config_key} does not match THEMES.yaml {registry_key}"
                )
        if not (docs_dir / theme["image"]).is_file():
            errors.append(f"{path.name}: configured Article image is missing: {theme['image']}")
        if re.search("supabase", source, re.IGNORECASE):
            supabase_pages += 1
        if f'href="{theme["url"]}"' not in index_source:
            errors.append(f"index.html: missing crawlable link to {theme['url']}")
        related = {
            ref
            for ref in re.findall(r'href=["\']([^"\']+reaction-map[^"\']*\.html)["\']', source)
            if Path(urlparse(ref).path).name != theme["url"]
        }
        if not related:
            errors.append(f"{path.name}: no crawlable related-theme link")

    tree = ET.parse(docs_dir / "sitemap.xml")
    namespace = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    sitemap_dates: dict[str, str | None] = {}
    for url_node in tree.findall("sm:url", namespace):
        loc_node = url_node.find("sm:loc", namespace)
        lastmod_node = url_node.find("sm:lastmod", namespace)
        # docs/ からの相対パスで比べる（記事は articles/ の下にあるため、ファイル名だけだと取り違える）
        page = urlparse(loc_node.text or "").path.lstrip("/") if loc_node is not None else ""
        page = page or "index.html"  # トップは正規URL（/）で載せている
        sitemap_dates[page] = lastmod_node.text if lastmod_node is not None else None
    sitemap_paths = set(sitemap_dates)
    fixed_pages = {
        page["url"]: page.get("lastmod")
        for page in site_cases.get("site_pages") or []
    }
    fixed_pages.update(article_pages())
    fixed_urls = set(fixed_pages)
    expected_sitemap = theme_urls | fixed_urls
    if sitemap_paths != expected_sitemap:
        errors.append(
            "sitemap URL mismatch: "
            f"missing={sorted(expected_sitemap - sitemap_paths)}, "
            f"extra={sorted(sitemap_paths - expected_sitemap)}"
        )
    today = datetime.now(ZoneInfo("Asia/Tokyo")).date()
    for theme in themes:
        if theme.get("pageModified") and date.fromisoformat(theme["pageModified"]) > today:
            errors.append(f"{theme['id']}: pageModified is in the future: {theme['pageModified']}")
    expected_dates = fixed_pages | {
        theme["url"]: theme_lastmod(theme)
        for theme in themes
    }
    for page, expected_date in expected_dates.items():
        if sitemap_dates.get(page) != expected_date:
            errors.append(
                f"sitemap lastmod mismatch for {page}: "
                f"{sitemap_dates.get(page)!r} != {expected_date!r}"
            )

    errors.extend(validate_llms_txt(docs_dir, config["site_url"], themes))

    if errors:
        print(f"FAILED: {len(errors)} validation error(s)")
        for error in errors:
            print(f"- {error}")
        return 1
    print(
        f"OK: themes={len(themes)}, Article JSON-LD={len(themes)}, "
        f"sitemap URLs={len(sitemap_paths)}, Supabase-related pages retained={supabase_pages}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
