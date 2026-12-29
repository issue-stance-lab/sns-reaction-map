#!/usr/bin/env python3
"""承認された公開日を受け取り、公開日・次回予定日入りの候補を生成する。

成果物は指定した非公開ディレクトリだけへ書く。公開・push・投票送信は行わない。
"""
from __future__ import annotations
import argparse
import datetime
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path
try:
    from . import build_nuclear_submarine_page as builder
except ImportError:
    import build_nuclear_submarine_page as builder

ROOT = Path(__file__).resolve().parents[1]


def dates(publication_date, new_opinions):
    published = datetime.date.fromisoformat(publication_date)
    if type(new_opinions) is not int or new_opinions < 0:
        raise ValueError('今回の新規意見件数が不正です')
    next_date = published + datetime.timedelta(days=7 if new_opinions >= 50 else 14)
    return published.isoformat(), next_date.isoformat()


def count_new_opinions(stage):
    candidate = stage / 'cumulative-candidate.json'
    proof = json.loads((stage / 'editorial-completion.json').read_text(encoding='utf-8'))
    digest = lambda value: hashlib.sha256(value).hexdigest()
    if digest(candidate.read_bytes()) != proof.get('candidate_sha256'):
        raise ValueError('確認済み候補の指紋が一致しません')
    wave = json.loads((stage / 'new-only.json').read_text(encoding='utf-8'))
    wave_hashes = {digest(str(row['tweet_id']).encode()):digest(row['text'].encode()) for row in wave}
    if len(wave_hashes) != len(wave) or wave_hashes != proof.get('wave'):
        raise ValueError('今回の収集分が本文確認記録と一致しません')
    reviewed = {item['post_key']:item.get('review') for item in proof.get('records', [])}
    if any(not reviewed.get(key) or reviewed[key].get('evidence_quality') != 'verified' for key in wave_hashes):
        raise ValueError('今回の収集分に未確認の投稿があります')
    rows=json.loads(candidate.read_text(encoding='utf-8'))
    selected=[row for row in rows if digest(str(row['tweet_id']).encode()) in wave_hashes]
    if len(selected)!=len(wave_hashes):
        raise ValueError('今回の投稿が候補に揃っていません')
    return sum(bool(row['classification'].get('is_relevant')) and bool(row['classification'].get('is_opinion')) for row in selected)

def theme_block(source, published, next_date):
    pattern = r'(^  nuclear-submarine:\n)(.*?)(?=^  \S|\Z)'
    match = re.search(pattern, source, flags=re.M | re.S)
    if not match:
        raise ValueError('原潜の台帳項目がありません')
    block = match.group(2).replace('    page_update_mode: migration', '    page_update_mode: adapter')
    for field in ('published_at','updated_at','collect_at','refresh_at'):
        block = re.sub(rf'^    {field}:.*\n', '', block, flags=re.M)
    block += (f'    published_at: {published}\n    updated_at: {published}\n'
              f'    collect_at: {next_date}\n    refresh_at: {next_date}\n')
    return source[:match.start(2)] + block + source[match.end(2):]


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--publication-date',required=True,help='承認後の実際の公開日 YYYY-MM-DD')
    p.add_argument('--stage',type=Path,default=ROOT/'.staging/nuclear-submarine/intensity-wave-v2',help='最終の本文確認済み候補')
    p.add_argument('--origin-stage',type=Path,default=ROOT/'.staging/nuclear-submarine/completion',help='初回の収集と確認記録')
    p.add_argument('--output',required=True,type=Path,help='非公開の候補ディレクトリ')
    a=p.parse_args(); new_opinions=count_new_opinions(a.origin_stage); published,next_date=dates(a.publication_date,new_opinions)
    from refresh_topic import _avoid_collect_at_collision
    next_date=_avoid_collect_at_collision(ROOT,'nuclear-submarine',datetime.date.fromisoformat(next_date)).isoformat()
    out=a.output.resolve()
    staging_root=(ROOT/'.staging').resolve()
    if out == staging_root or not out.is_relative_to(staging_root):
        raise SystemExit('非公開の .staging 配下にのみ出力できます')
    out.mkdir(parents=True,exist_ok=True)
    site=json.loads((ROOT/'configs/theme-seo.json').read_text(encoding='utf-8'))
    draft=json.loads((ROOT/'configs/release-drafts/nuclear-submarine-seo.json').read_text(encoding='utf-8'))
    draft.update(datePublished=published,dateModified=published)
    site['themes']=[x for x in site['themes'] if x.get('id')!='nuclear-submarine']+[draft]
    (out/'theme-seo.json').write_text(json.dumps(site,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    source=(ROOT/'THEMES.yaml').read_text(encoding='utf-8')
    (out/'THEMES.yaml').write_text(theme_block(source,published,next_date),encoding='utf-8')
    draft_page=out/'nuclear-submarine-draft.html'
    subprocess.run([sys.executable,str(ROOT/'scripts/build_nuclear_submarine_page.py'),
                    '--stage',str(a.stage),'--output',str(draft_page)],check=True,cwd=ROOT)
    page=builder.enrich(builder.apply_seo(draft_page.read_text(encoding='utf-8'),draft,site))
    (out/'nuclear-submarine-reaction-map.html').write_text(page,encoding='utf-8')
    print(f'非公開候補: {out} / 公開日 {published} / 次回収集 {next_date}')
    print('本番反映・SEO最終検査・投票先のデプロイは行っていません。')

if __name__=='__main__':main()
