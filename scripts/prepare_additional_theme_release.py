#!/usr/bin/env python3
"""公開日を受け取り、比例定数・防衛費の非公開の日時入り候補を作る。"""
from __future__ import annotations
import argparse
from datetime import date
import importlib
import json
import re
import shutil
import tempfile
from pathlib import Path
from nuclear_submarine_seo import apply
from prepare_nuclear_submarine_release import count_new_opinions, dates
from verified_stage import verify
from refresh_topic import _avoid_collect_at_collision
from additional_theme_page import enrich
from new_theme_type_page import to_type_page
from seo.generate_seo_assets import page_entries, sitemap_xml

ROOT = Path(__file__).resolve().parents[1]
MODULES = {'proportional-seat-reduction': 'build_proportional_seat_page',
           'defense-funding': 'build_defense_funding_page'}

def build(theme, publication_date, output, stage=None, original=None):
    if theme not in MODULES:
        raise ValueError('対象テーマが違います')
    output = output.resolve()
    staging = (ROOT / '.staging').resolve()
    if output == staging or not output.is_relative_to(staging):
        raise ValueError('出力先は非公開の .staging 配下に限ります')
    stage = stage or staging / theme / 'intensity-wave-v2'
    original = original or staging / theme / 'completion'
    verify(ROOT, theme, stage)
    published, next_date = dates(publication_date, count_new_opinions(original))
    next_date = _avoid_collect_at_collision(ROOT, theme, date.fromisoformat(next_date)).isoformat()
    site = json.loads((ROOT/'configs/theme-seo.json').read_text(encoding='utf-8'))
    draft = json.loads((ROOT/'configs/release-drafts'/f'{theme}-seo.json').read_text(encoding='utf-8'))
    draft.update(datePublished=published, dateModified=published)
    site['themes'] = [x for x in site['themes'] if x.get('id') != theme] + [draft]
    text = (ROOT/'THEMES.yaml').read_text(encoding='utf-8')
    match = re.search(rf'(^  {re.escape(theme)}:\n)(.*?)(?=^  \S|\Z)', text, re.M|re.S)
    if not match:
        raise ValueError('テーマの台帳項目がありません')
    block = match.group(2).replace('    page_update_mode: migration', '    page_update_mode: adapter')
    for field in ('published_at', 'updated_at', 'collect_at', 'refresh_at'):
        block = re.sub(rf'^    {field}:.*\n', '', block, flags=re.M)
    block += (f'    published_at: {published}\n    updated_at: {published}\n'
              f'    collect_at: {next_date}\n    refresh_at: {next_date}\n')
    new_registry = text[:match.start(2)] + block + text[match.end(2):]
    page = importlib.import_module(MODULES[theme]).build(json.loads((stage/'cumulative-candidate.json').read_text(encoding='utf-8')))
    # SEO生成器がメタデータをまとめて差し替える位置を設ける。
    page = apply(page, draft, site)
    if (ROOT / 'configs/classroom' / f'{theme}.json').is_file():
        page = enrich(page, theme)
        page = to_type_page(page, theme, ROOT, json.loads((stage/'cumulative-candidate.json').read_text(encoding='utf-8')))  # 型の並びに組み直す（2026-12-30）
    cases = json.loads((ROOT/'configs/site-cases.json').read_text(encoding='utf-8'))
    case = json.loads((ROOT/'configs/release-drafts'/f'{theme}-case.json').read_text(encoding='utf-8'))
    cases['cases'] = [x for x in cases['cases'] if x.get('id') != theme] + [case]
    top = json.loads((ROOT/'configs/top-page.json').read_text(encoding='utf-8'))
    top_draft = json.loads((ROOT/'configs/release-drafts'/f'{theme}-top.json').read_text(encoding='utf-8'))
    top['entries'] = [x for x in top['entries'] if x.get('theme_id') != theme] + [top_draft['entry']]
    top['topics_section']['cards'][theme] = top_draft['card']
    top['atlas_section']['rows'][theme] = top_draft['atlas']
    with tempfile.TemporaryDirectory(prefix='site-candidate-') as tmp:
        docs = Path(tmp)/'docs'
        shutil.copytree(ROOT/'docs', docs)
        (docs/f'{theme}-reaction-map.html').write_text(page, encoding='utf-8')
        pages = page_entries(cases, site, docs)
    output.mkdir(parents=True, exist_ok=True)
    (output/'site-cases.json').write_text(json.dumps(cases,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    (output/'top-page.json').write_text(json.dumps(top,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    (output/'sitemap.xml').write_text(sitemap_xml('https://sns-reaction-map.jp/',pages),encoding='utf-8')
    (output/'THEMES.yaml').write_text(new_registry,encoding='utf-8')
    (output/'theme-seo.json').write_text(json.dumps(site,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    (output/f'{theme}-reaction-map.html').write_text(page,encoding='utf-8')
    print(f'隔離候補: {output} / 指定日 {published} / 次回収集 {next_date}')
    print('サイト登録と正式公開ゲート・SEO最終検査は別途必要です。公開は行っていません。')

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--theme', choices=MODULES, required=True)
    parser.add_argument('--publication-date', required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--stage', type=Path)
    parser.add_argument('--origin-stage', type=Path)
    args=parser.parse_args()
    build(args.theme,args.publication_date,args.output,args.stage,args.origin_stage)
