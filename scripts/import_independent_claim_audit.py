#!/usr/bin/env python3
"""別担当の照合を検査し、投稿IDを除いた照合済み資料を準備する。"""
from __future__ import annotations
import argparse
import hashlib
import json
import re
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

ROOT=Path(__file__).resolve().parents[1]
TOPICS={'nuclear-submarine','proportional-seat-reduction','defense-funding'}

def sha(value:bytes)->str:return hashlib.sha256(value).hexdigest()
def read(path:Path):return json.loads(path.read_text(encoding='utf-8'))
def write(path:Path,obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

def prepare(topic:str,private_dir:Path,root:Path=ROOT):
    if topic not in TOPICS:raise ValueError('対象テーマが不正です')
    public_path=private_dir/'公開JSON用_claim_verification.json';private_path=private_dir/'主張照合記録.json'
    public=read(public_path);private=read(private_path);rows=read(root/'social-samples'/f'{topic}_hermes_arena_classified.json')
    if private.get('theme')!=topic or public.get('reviewer_type')!='ai_assisted' or public.get('status')!='complete':raise ValueError('テーマまたは独立照合状況が不正です')
    date.fromisoformat(public['checked_on'])
    if private.get('checked_on')!=public['checked_on']:raise ValueError('照合日が一致しません')
    taxonomy=read(root/'configs/public-data-taxonomy.json')['themes'][topic]['issues'];allowed={v['id'] for v in taxonomy.values() if v['kind']=='named'}
    originals={x['id']:x for x in private['claims']};by_id={str(row['tweet_id']):row for row in rows};claims=[]
    for item in public['claims']:
        record=originals.get(item['id'])
        if not record or any(item[k]!=record[k] for k in ('claim','finding','verdict','matched_post_count','sources')):raise ValueError(f'{item["id"]}: 照合結果が一致しません')
        matched=record['matched_post_ids']
        if len(matched)!=len(set(matched)) or len(matched)!=item['matched_post_count'] or not matched:raise ValueError(f'{item["id"]}: 投稿件数が不正です')
        if not item['issue_ids'] or set(item['issue_ids'])-allowed:raise ValueError(f'{item["id"]}: 対応論点が不正です')
        if item['verdict'] not in ('fact','gap','miss') or (item['verdict']!='miss' and not item['sources']):raise ValueError(f'{item["id"]}: 判定または出典が不正です')
        if any(urlparse(x['url']).scheme not in ('https','http') or not urlparse(x['url']).netloc or not x['name'] for x in item['sources']):raise ValueError('出典URLが不正です')
        evidence=[]
        for post in matched:
            row=by_id.get(str(post))
            if not row or not row['classification'].get('is_relevant') or not row['classification'].get('is_opinion'):raise ValueError(f'{item["id"]}: 意見以外の投稿が含まれています')
            evidence.append({'post_key':sha(str(post).encode()),'text_sha256':sha(row['text'].encode())})
        claims.append({'claim':item,'evidence':evidence})
    if len({c['claim']['id'] for c in claims})!=len(claims):raise ValueError('主張IDが重複しています')
    safe={'schema_version':1,'topic':topic,'checked_on':public['checked_on'],'reviewer_type':'ai_assisted','claims':claims}
    output=root/'quality/reviews'/f'{topic}-claims-20261228.json';write(output,safe)
    receipt={'schema_version':1,'topic':topic,'status':'verified','reviewer':'独立担当 Claude','reviewer_type':'ai_assisted','reviewed_on':public['checked_on'],'human_review':'not_done','source_sha256':{str(output.relative_to(root)):sha(output.read_bytes())},'private_record_sha256':sha(private_path.read_bytes()),'private_public_extract_sha256':sha(public_path.read_bytes())}
    target=root/'data/verification'/f'{topic}-claim-review.json';write(target,receipt)
    return len(claims)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--topic',choices=sorted(TOPICS),required=True);p.add_argument('--private-dir',type=Path,required=True);a=p.parse_args();print('確認済み主張:',prepare(a.topic,a.private_dir))
