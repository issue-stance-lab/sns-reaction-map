"""Apply the configured search metadata without changing the display heading or URLs."""
from __future__ import annotations

import html
import json
import re
from pathlib import Path


def apply(page: str, root: Path, theme_id: str) -> str:
    config = json.loads((root / 'configs/theme-seo.json').read_text(encoding='utf-8'))
    theme = next(t for t in config['themes'] if t['id'] == theme_id)
    title = html.escape(theme['headline'] + '｜SNS反応まっぷ', quote=False)
    page, n = re.subn(r'(<title>).*?(</title>)', lambda m: m[1] + title + m[2], page, count=1, flags=re.S)
    if n != 1:
        raise ValueError(f'{theme_id}: title が見つかりません')
    for attr, value in [('name="description"', theme['description']),
                        ('property="og:title"', theme['headline']),
                        ('property="og:description"', theme['description']),
                        ('name="twitter:title"', theme['headline']),
                        ('name="twitter:description"', theme['description'])]:
        pattern = r'<meta\b(?=[^>]*' + re.escape(attr) + r')[^>]*>'
        def replace_tag(match):
            tag, count = re.subn(r'(content=")[^"]*(")', lambda m: m[1] + html.escape(value, quote=True) + m[2], match[0], count=1)
            if count != 1:
                raise ValueError(f'{theme_id}: {attr} に content がありません')
            return tag
        page, n = re.subn(pattern, replace_tag, page, count=1)
        if n != 1:
            raise ValueError(f'{theme_id}: {attr} が見つかりません')
    pattern = r'(<!-- ARTICLE_JSON_LD_START -->\s*<script type="application/ld\+json">)(.*?)(</script>\s*<!-- ARTICLE_JSON_LD_END -->)'
    def update(m):
        text = m[2]
        for key in ('headline', 'description'):
            text, count = re.subn(r'("' + key + r'"\s*:\s*)"(?:\\.|[^"\\])*"',
                                  lambda match: match[1] + json.dumps(theme[key], ensure_ascii=False).replace('</', '<\\/'), text, count=1)
            if count != 1:
                raise ValueError(f'{theme_id}: JSON-LD {key} が見つかりません')
        return m[1] + text + m[3]
    page, n = re.subn(pattern, update, page, count=1, flags=re.S)
    if n != 1:
        raise ValueError(f'{theme_id}: Article JSON-LD が見つかりません')
    return page
