#!/usr/bin/env python3
"""照合済みの公開候補を、公開せず作業ブランチ上に組み立てる。"""
from __future__ import annotations
import hashlib
import json
import re
import shutil
from pathlib import Path
from refresh_completion import validate_application

ROOT=Path(__file__).resolve().parents[1]
TOPICS=('nuclear-submarine','proportional-seat-reduction','defense-funding')

def build(gate_root:Path):
    gate_root=gate_root.resolve();staged={}
    for topic in TOPICS:
        stage=gate_root/'.staging'/topic/'combined-20261229'
        candidate=stage/'cumulative-candidate.json';proof=stage/'editorial-completion.json'
        canonical=Path('social-samples')/f'{topic}_hermes_arena_classified.json'
        if hashlib.sha256((ROOT/canonical).read_bytes()).digest()!=hashlib.sha256(candidate.read_bytes()).digest():
            raise ValueError(f'{topic}: 作業場所の原本と最終候補が一致しません')
        staged[canonical]=candidate
        staged[Path('data/verification/refresh-completion')/topic/'combined-20261229.json']=proof
    validate_application(gate_root,staged)
    print('OK: 採用前原本と合成記録を使った適用直前の本文確認')
    text=(ROOT/'THEMES.yaml').read_text(encoding='utf-8')
    seo=json.loads((ROOT/'configs/theme-seo.json').read_text(encoding='utf-8'))
    cases=json.loads((ROOT/'configs/site-cases.json').read_text(encoding='utf-8'))
    top=json.loads((ROOT/'configs/top-page.json').read_text(encoding='utf-8'))
    for topic in TOPICS:
        pat=rf'(^  {re.escape(topic)}:\n)(.*?)(?=^  \S|\Z)';match=re.search(pat,text,re.M|re.S)
        if not match or 'published: todo' not in match.group(2):raise ValueError(f'{topic}: 未公開の台帳状態を確認できません')
        block=match.group(2)
        for before,after in [('published: todo','published: done'),('classify: partial','classify: done'),('main_issue: partial','main_issue: done'),('page_v3: todo','page_v3: done')]:
            if before not in block:raise ValueError(f'{topic}: {before} がありません')
            block=block.replace(before,after,1)
        text=text[:match.start(2)]+block+text[match.end(2):]
        draft=json.loads((ROOT/'configs/release-drafts'/f'{topic}-seo.json').read_text(encoding='utf-8'))
        draft.update(datePublished='2026-12-29',dateModified='2026-12-29')
        seo['themes']=[x for x in seo['themes'] if x.get('id')!=topic]+[draft]
        case=json.loads((ROOT/'configs/release-drafts'/f'{topic}-case.json').read_text(encoding='utf-8'))
        cases['cases']=[x for x in cases['cases'] if x.get('id')!=topic]+[case]
        draft_top=json.loads((ROOT/'configs/release-drafts'/f'{topic}-top.json').read_text(encoding='utf-8'))
        top['entries']=[x for x in top['entries'] if x.get('theme_id')!=topic]+[draft_top['entry']]
        top['topics_section']['cards'][topic]=draft_top['card'];top['atlas_section']['rows'][topic]=draft_top['atlas']
        generated=gate_root/'.staging'/topic/'release-20261229'/f'{topic}-reaction-map.html'
        if not generated.is_file():raise ValueError(f'{topic}: 確認済みの生成ページがありません')
        target=ROOT/'docs'/generated.name
        if target.exists():raise ValueError(f'{topic}: 既存のページを上書きしません')
    (ROOT/'THEMES.yaml').write_text(text,encoding='utf-8')
    for name,value in [('theme-seo',seo),('site-cases',cases),('top-page',top)]:
        (ROOT/'configs'/f'{name}.json').write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    for topic in TOPICS:
        generated=gate_root/'.staging'/topic/'release-20261229'/f'{topic}-reaction-map.html'
        shutil.copyfile(generated,ROOT/'docs'/generated.name)
    print('作業ブランチにページと登録を生成しました。push・デプロイはしていません。')

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--gate-root',type=Path,required=True);a=p.parse_args();build(a.gate_root)
