"""別担当の本文確認後にページを再生成する共通アダプター。"""
from __future__ import annotations
import importlib
import json
import re
import subprocess
import sys
import collections
from pathlib import Path
from scripts import refresh_completion
from scripts.nuclear_submarine_seo import apply

MODULES={'proportional-seat-reduction':'build_proportional_seat_page','defense-funding':'build_defense_funding_page'}
PROTECTED=('G-K10S4YCZFH','ca-pub-2542211932832864','vote-store.js')

def vote_fingerprint(page,topic):
    match=re.search(r'data-fv-topic="([^"]+)"',page)
    choices=re.findall(r'data-fv-choice="(\d+)"',page)
    if not match or match.group(1)!=topic+'-stance-v1' or choices!=['0','1','2','3']:
        raise ValueError('投票先または選択肢が変わりました')
    return match.group(1),tuple(choices)

def build(root:Path,stage:Path,current_date:str,topic:str):
    if topic not in MODULES:raise ValueError('対象テーマが違います')
    candidate=stage/'cumulative-candidate.json'
    refresh_completion.validate(root,topic,candidate,stage/'editorial-completion.json',wave_path=stage/'new-only.json')
    page_path=Path('docs')/(topic+'-reaction-map.html');before=(root/page_path).read_text(encoding='utf-8')
    site=json.loads((root/'configs/theme-seo.json').read_text(encoding='utf-8'))
    theme=next((x for x in site['themes'] if x.get('id')==topic),None)
    if not theme:raise ValueError('公開SEO設定と公開日が未確定です')
    rows=json.loads(candidate.read_text(encoding='utf-8')); module=importlib.import_module(MODULES[topic])
    first=apply(module.build(rows),theme,site);second=apply(module.build(rows),theme,site)
    if (root/'configs/classroom'/f'{topic}.json').is_file():
        from scripts.additional_theme_page import enrich
        first=enrich(first,topic,root);second=enrich(second,topic,root)
    from scripts.new_theme_type_page import to_type_page  # 型の並びに組み直す（2026-12-30）
    first=to_type_page(first,topic,root,rows);second=to_type_page(second,topic,root,rows)
    if first!=second:raise ValueError('同一入力からの生成結果が一致しません')
    if vote_fingerprint(before,topic)!=vote_fingerprint(first,topic):raise ValueError('投票先が変更されました')
    if any(before.count(x)!=first.count(x) for x in PROTECTED):raise ValueError('保護タグが変わりました')
    config_path=Path('configs')/(topic+'-reaction-map.json');cfg=json.loads((root/config_path).read_text(encoding='utf-8'))
    cfg['issue_counts']['denominator_exceptions']['map']['difference']=sum(bool(r['classification'].get('is_opinion')) for r in rows)
    output=stage/'page-candidate.html';output.write_text(first,encoding='utf-8')
    config=stage/'reaction-map-config.json';config.write_text(json.dumps(cfg,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return {page_path:output,config_path:config}


def finalize(root: Path, current_date: str, topic: str) -> None:
    public=json.loads((root/'data/public/themes'/f'{topic}.json').read_text(encoding='utf-8'))
    rows=json.loads((root/'social-samples'/f'{topic}_hermes_arena_classified.json').read_text(encoding='utf-8'))
    opinions=[r for r in rows if r['classification'].get('is_relevant') and r['classification'].get('is_opinion')]
    actual=collections.Counter(r['classification']['stance'] for r in opinions);published=collections.Counter()
    for issue in public['issues']:
        for stance in issue['stances']:published[stance['label']]+=stance['count']
    if public['collected_count']!=len(rows) or public['opinion_count']!=len(opinions) or actual!=published:
        raise ValueError('公開JSONと本文確認済み原本の合計が一致しません')
    subprocess.run([sys.executable,str(root/'scripts/sync_issue_counts.py'),topic],cwd=root,check=True)
