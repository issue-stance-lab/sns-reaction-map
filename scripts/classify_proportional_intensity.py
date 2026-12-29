#!/usr/bin/env python3
"""確認済み衆院比例定数削減の意見の表現強度を、固定モデルで追加分類する（公開はしない）。"""
from __future__ import annotations
import argparse
import datetime
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path
import yaml
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.refresh_topic import build_provenance

ISSUES=['民意・多様な代表','定数・人口と議会機能','小選挙区との配分','議席配分方式・制度設計','審議・進め方','政治不信・改革の優先順位','その他']
STANCES=['比例削減に賛成','比例削減に反対','条件付き・慎重','中立・情報']
INTENSITIES=['low','medium','high']
MODEL='deepseek-v4.1-flash'
PROVIDER='opencode-go'

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def write(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');os.chmod(path,0o600)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--input',type=Path,required=True);p.add_argument('--dir',type=Path,required=True);p.add_argument('--prepare',action='store_true');p.add_argument('--limit',type=int);a=p.parse_args()
    if not a.dir.resolve().is_relative_to((ROOT/'.staging').resolve()):raise ValueError('非公開の.staging配下にのみ保存できます')
    rows=json.loads(a.input.read_text(encoding='utf-8'));opinions=[(i,r) for i,r in enumerate(rows) if r['classification']['relevant'] and r['classification']['opinion']]
    if not opinions or len({str(r['tweet_id']) for _,r in opinions})!=len(opinions):raise ValueError('意見または投稿IDが不正です')
    model=yaml.safe_load((Path.home()/'.hermes/config.yaml').read_text(encoding='utf-8')).get('model',{})
    if model.get('default')!=MODEL or model.get('provider')!=PROVIDER:raise ValueError('指定モデルと提供元が一致しません')
    record=a.dir/'classification-provenance.json';output=a.dir/'intensity-results.json'
    if a.prepare:
        if record.exists() or output.exists():raise ValueError('既存の分類記録は上書きしません')
        prov=build_provenance(ROOT,Path(__file__).resolve(),a.input.resolve(),rows,classified=True)
        prov['input']['opinion_records']=len(opinions);prov['input']['candidate_sha256']=sha(a.input);prov['model']['response_identifier']='未取得';write(record,prov);print('分類前指紋を保存:',len(opinions),'意見');return
    prov=json.loads(record.read_text(encoding='utf-8'))
    if prov['classifier']['script_sha256']!=sha(Path(__file__)) or prov['input']['candidate_sha256']!=sha(a.input):raise ValueError('分類前と入力または分類器が変化したため停止します')
    result=json.loads(output.read_text(encoding='utf-8')) if output.exists() else []
    if not isinstance(result,list) or len(result)>len(opinions):raise ValueError('保存結果が不正です')
    for pos,item in enumerate(result):
        idx,row=opinions[pos]
        if item['index']!=idx or item['post_key']!=hashlib.sha256(str(row['tweet_id']).encode()).hexdigest():raise ValueError('保存結果と入力の順序が一致しません')
    target=min(len(opinions),a.limit if a.limit is not None else len(opinions))
    if target<len(result):raise ValueError('保存結果より小さいlimitは指定できません')
    while len(result)<target:
        batch=opinions[len(result):min(len(result)+10,target)]
        payload=[{'id':i,'text':r['text'][:1200]} for i,(_,r) in enumerate(batch)]
        prompt=('投稿の「表現の強さ」だけを判定してください。lowは控えめ・保留・穏やかな表現、mediumは明確な主張、highは強い断定・激しい非難・感情的強調です。'
                '賛否、政策の重大さ、事実の真偽を強度と混同しない。各投稿の id、intensity（low/medium/high）、reason（その本文の表現上の根拠を短く、原文の長い引用をしない）を持つJSON配列だけを出力。入力: '+json.dumps(payload,ensure_ascii=False))
        started=datetime.datetime.now(datetime.timezone.utc).isoformat();proc=subprocess.run(['hermes','--oneshot',prompt],capture_output=True,text=True,timeout=240);combined=(proc.stdout or '')+'\n'+(proc.stderr or '')
        if re.search(r'429|rate.?limit|quota|allowance|insufficient|usage limit|billing|credit|利用枠|課金',combined,re.I):
            print('LIMIT_WARNING',len(result),started,flush=True);sys.exit(75)
        if proc.returncode:raise RuntimeError(f'分類プロセス失敗、保存済み {len(result)} 件')
        match=re.search(r'\[[\s\S]*\]',proc.stdout or '')
        if not match:raise ValueError(f'JSON配列がありません、保存済み {len(result)} 件')
        data=json.loads(match.group());data.sort(key=lambda x:x['id'])
        if [x.get('id') for x in data]!=list(range(len(batch))):raise ValueError('分類IDまたは件数が不正です')
        for (_,row),x in zip(batch,data):
            if x.get('intensity') not in INTENSITIES or not isinstance(x.get('reason'),str) or not x['reason'].strip():raise ValueError('強度または理由が不正です')
        for (index,row),x in zip(batch,data):
            result.append({'index':index,'post_key':hashlib.sha256(str(row['tweet_id']).encode()).hexdigest(),'text_sha256':hashlib.sha256(row['text'].encode()).hexdigest(),'intensity':x['intensity'],'reason':x['reason'].strip(),'requested_model':MODEL,'provider':PROVIDER,'model_response_identifier':None,'classified_at':started})
        write(output,result);print('CLASSIFIED',len(result),'/',len(opinions),flush=True)
    if len(result)==len(opinions):prov['output']={'classified_sha256':sha(output),'classified_records':len(result),'completed_at':datetime.datetime.now(datetime.timezone.utc).isoformat()};write(record,prov)

if __name__=='__main__':main()
