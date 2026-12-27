"""独立確認済み原潜データを、投票定義を保ってページ候補へ変換する。"""
from __future__ import annotations
import json
import re
from pathlib import Path
from scripts import build_nuclear_submarine_page, refresh_completion

TOPIC = 'nuclear-submarine'
PAGE = Path('docs/nuclear-submarine-reaction-map.html')
VOTE_TOPIC = 'nuclear-submarine-stance-v1'
PROTECTED = ('G-K10S4YCZFH', 'ca-pub-2542211932832864', 'vote-store.js')


def vote_fingerprint(page):
    match = re.search(r'data-fv-topic="([^"]+)"', page)
    choices = re.findall(r'data-fv-choice="(\d+)"', page)
    if not match or match.group(1) != VOTE_TOPIC or choices != ['0','1','2','3']:
        raise ValueError('投票先または選択肢が変わりました')
    return match.group(1), tuple(choices)


def build(root: Path, stage: Path, current_date: str) -> dict[Path, Path]:
    candidate = stage / 'cumulative-candidate.json'
    refresh_completion.validate(root, TOPIC, candidate, stage / 'editorial-completion.json', wave_path=stage/'new-only.json')
    before = (root / PAGE).read_text(encoding='utf-8')
    rows = json.loads(candidate.read_text(encoding='utf-8'))
    seo = json.loads((root / 'configs/theme-seo.json').read_text(encoding='utf-8'))
    theme = next((entry for entry in seo['themes'] if entry.get('id') == TOPIC), None)
    if theme is None:
        raise ValueError('公開SEO設定と公開日が未確定です')
    first = build_nuclear_submarine_page.apply_seo(build_nuclear_submarine_page.build(rows, root=root), theme, seo)
    second = build_nuclear_submarine_page.apply_seo(build_nuclear_submarine_page.build(rows, root=root), theme, seo)
    if first != second:
        raise ValueError('同一入力からのページ生成結果が一致しません')
    if vote_fingerprint(before) != vote_fingerprint(first):
        raise ValueError('投票先または選択肢の互換性が変わりました')
    if any(before.count(token) != first.count(token) for token in PROTECTED):
        raise ValueError('保護タグが変わりました')
    target = stage / 'page-candidate.html'
    target.write_text(first, encoding='utf-8')
    config_path = Path('configs/nuclear-submarine-reaction-map.json')
    cfg = json.loads((root / config_path).read_text(encoding='utf-8'))
    cfg['issue_counts']['denominator_exceptions']['map']['difference'] = sum(
        bool(r['classification'].get('is_opinion')) for r in rows)
    staged_config = stage / 'reaction-map-config.json'
    staged_config.write_text(json.dumps(cfg, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    return {PAGE: target, config_path: staged_config}
