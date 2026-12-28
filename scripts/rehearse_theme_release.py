#!/usr/bin/env python3
"""指定日だけで未公開テーマのページとサイト登録を隔離領域に再現する。"""
from __future__ import annotations
import argparse
import io
import json
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path
from sync_portal_stats import parse_themes_yaml

ROOT=Path(__file__).resolve().parents[1]
TOPICS=('nuclear-submarine','proportional-seat-reduction','defense-funding')

def run(topic, date):
    out=ROOT/'.staging'/topic/'release-ready'
    if topic=='nuclear-submarine':
        command=[sys.executable,'scripts/prepare_nuclear_submarine_release.py','--publication-date',date,'--output',str(out)]
    else:
        command=[sys.executable,'scripts/prepare_additional_theme_release.py','--theme',topic,'--publication-date',date,'--output',str(out)]
    subprocess.run(command,cwd=ROOT,check=True)
    sandbox=Path(tempfile.mkdtemp(prefix='rehearsal-', dir=out))
    archive=subprocess.check_output(['git','archive','HEAD'],cwd=ROOT)
    with tarfile.open(fileobj=io.BytesIO(archive)) as f:f.extractall(sandbox,filter='data')
    for info in parse_themes_yaml(ROOT/'THEMES.yaml').values():
        name=info.get('sample_file');src=ROOT/name if name else None
        if src and src.is_file():
            target=sandbox/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(src,target)
    page=f'{topic}-reaction-map.html';shutil.copy2(out/page,sandbox/'docs'/page)
    site=json.loads((out/'theme-seo.json').read_text(encoding='utf-8'))
    cases=json.loads((ROOT/'configs/site-cases.json').read_text(encoding='utf-8'))
    case=json.loads((ROOT/'configs/release-drafts'/f'{topic}-case.json').read_text(encoding='utf-8'))
    cases['cases']=[x for x in cases['cases'] if x.get('id')!=topic]+[case]
    top=json.loads((ROOT/'configs/top-page.json').read_text(encoding='utf-8'))
    draft=json.loads((ROOT/'configs/release-drafts'/f'{topic}-top.json').read_text(encoding='utf-8'))
    top['entries']=[x for x in top['entries'] if x.get('theme_id')!=topic]+[draft['entry']]
    top['topics_section']['cards'][topic]=draft['card'];top['atlas_section']['rows'][topic]=draft['atlas']
    for name,obj in [('theme-seo',site),('site-cases',cases),('top-page',top)]:
        (sandbox/'configs'/f'{name}.json').write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    text=(out/'THEMES.yaml').read_text(encoding='utf-8');pat=rf'(^  {re.escape(topic)}:\n)(.*?)(?=^  \S|\Z)';m=re.search(pat,text,re.M|re.S)
    if not m or 'published: todo' not in m.group(2):raise ValueError('未公開の台帳項目を確認できません')
    # 実体には触れず、この一時検査領域内にだけ公開後を模した状態を作る。
    block=m.group(2).replace('published: todo','published: done');text=text[:m.start(2)]+block+text[m.end(2):]
    for other in TOPICS:
        if other == topic:
            continue
        pattern=rf'(^  {re.escape(other)}:\n)(.*?)(?=^  \S|\Z)'
        match=re.search(pattern,text,re.M|re.S)
        if match and 'published: todo' in match.group(2):
            text=text[:match.start()]+text[match.end():]
    (sandbox/'THEMES.yaml').write_text(text,encoding='utf-8')
    for args in ([sys.executable,'scripts/build_public_registry.py','--topic',topic],
                 [sys.executable,'scripts/build_top_page.py','--output','docs/index.html','--as-of',date],
                 [sys.executable,'scripts/seo/generate_seo_assets.py','--site-url','https://sns-reaction-map.jp/','--output-dir','docs'],
                 [sys.executable,'scripts/build_data_sheet.py'],
                 [sys.executable,'scripts/verify_theme_page.py',topic],
                 [sys.executable,'scripts/verify_public_registry.py','--public-only'],
                 [sys.executable,'scripts/seo/validate_theme_seo.py']):
        subprocess.run(args,cwd=sandbox,check=True)
    previous_count=sum(bool(x.get('published')) for x in parse_themes_yaml(ROOT/'THEMES.yaml').values())
    updated_count=previous_count+1
    pages={p.name:p.read_text(encoding='utf-8') for p in (sandbox/'docs').glob('*-reaction-map.html') if p.name!=page}
    rebuild_code=("import sys,importlib;from pathlib import Path;sys.path.insert(0,str(Path.cwd()/'scripts'));"
                  "names=['ai_copyright','bike','bukatsu','constitutional','elderly','nickname','henoko','fukushuto','koshitsu','consumption_tax'];"
                  "[importlib.import_module('scripts.'+x+'_layout').rebuild(Path.cwd(),check=False) for x in names]")
    subprocess.run([sys.executable,'-c',rebuild_code],cwd=sandbox,check=True)
    changed=[]
    for name,before in pages.items():
        after=(sandbox/'docs'/name).read_text(encoding='utf-8')
        if before==after: continue
        old=f'疑問から探す（全{previous_count}テーマ）';new=f'疑問から探す（全{updated_count}テーマ）'
        if before.count(old)!=1 or before.replace(old,new)!=after:
            raise ValueError(f'既存ページに共通リンク以外の差分があります: {name}')
        changed.append(name)
    print(f'既存ページの共通リンクのみ変更: {len(changed)}件')
    print(f'隔離した公開後の再現: {sandbox}')
    print('これは正式な公開ゲートの通過ではありません。本番反映・push・投票送信はしていません。')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--theme',choices=TOPICS,required=True);p.add_argument('--publication-date',required=True);a=p.parse_args();run(a.theme,a.publication_date)
