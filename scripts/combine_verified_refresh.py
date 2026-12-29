#!/usr/bin/env python3
"""初回と強度追加の確認記録を、内容を変更せず1回の完了記録にする。"""
from __future__ import annotations
import argparse
import copy
import hashlib
import json
import shutil
from pathlib import Path
try:
    from . import refresh_completion as gate
except ImportError:
    import refresh_completion as gate

ROOT=Path(__file__).resolve().parents[1]
EXPECTED={'nuclear-submarine':(294,166),'proportional-seat-reduction':(281,125),'defense-funding':(295,99)}

def compose(topic: str, first: Path, strength: Path, output: Path):
    if topic not in EXPECTED: raise ValueError('対象テーマが不正です')
    first=first.resolve();strength=strength.resolve();output=output.resolve()
    if output in (first,strength) or output.exists(): raise ValueError('新しい出力先が必要です')
    initial=gate.read(first/'editorial-completion.json');later=gate.read(strength/'editorial-completion.json')
    first_candidate=first/'cumulative-candidate.json';final_candidate=strength/'cumulative-candidate.json'
    baseline=gate.baseline_path(ROOT,topic)
    if initial['topic']!=topic or later['topic']!=topic: raise ValueError('テーマが一致しません')
    if gate.sha(baseline)!=initial['baseline_sha256'] or gate.sha(first_candidate)!=initial['candidate_sha256']:
        raise ValueError('初回原本・候補の指紋が一致しません')
    if initial['candidate_sha256']!=later['baseline_sha256'] or gate.sha(final_candidate)!=later['candidate_sha256']:
        raise ValueError('初回と強度追加の接続が一致しません')
    initial_rows=gate.indexed(gate.read(first_candidate));final_rows=gate.indexed(gate.read(final_candidate))
    if initial_rows.keys()!=final_rows.keys():raise ValueError('投稿集合が変化しています')
    old_records={x['post_key']:x for x in initial['records']};new_records={x['post_key']:x for x in later['records']}
    total,n_strength=EXPECTED[topic]
    if len(old_records)!=total or len(new_records)!=n_strength or not new_records.keys()<=old_records.keys():raise ValueError('確認件数が一致しません')
    if len(initial['records'])!=len(old_records) or len(later['records'])!=len(new_records):raise ValueError('確認記録が重複しています')
    changed=set()
    for key,row in initial_rows.items():
        after=final_rows[key];original=copy.deepcopy(after)
        before_intensity=row.get('classification',{}).get('intensity')
        after_intensity=original.get('classification',{}).pop('intensity',None)
        if before_intensity is not None: original['classification']['intensity']=before_intensity
        if gate.judgment(row)!=gate.judgment(original):raise ValueError('強度以外の判断が変わっています')
        if before_intensity!=after_intensity:changed.add(key)
    if changed!=set(new_records):raise ValueError('強度変更と照合対象が一致しません')
    for record in list(old_records.values())+list(new_records.values()):
        review=record.get('review') or {}
        if review.get('evidence_quality')!='verified':raise ValueError('未確認の記録があります')
    combined=copy.deepcopy(initial);combined['candidate_sha256']=later['candidate_sha256']
    combined['records']=[copy.deepcopy(new_records.get(x['post_key'],x)) for x in initial['records']]
    output.mkdir(parents=True)
    shutil.copyfile(first/'new-only.json',output/'new-only.json');shutil.copyfile(final_candidate,output/'cumulative-candidate.json')
    (output/'editorial-completion.json').write_text(json.dumps(combined,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    gate.validate(ROOT,topic,output/'cumulative-candidate.json',output/'editorial-completion.json',wave_path=output/'new-only.json')
    print(f'{topic}: 初回{total}件、強度{n_strength}件を差し替え、合成{len(combined["records"])}件')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--topic',choices=EXPECTED,required=True);p.add_argument('--first',type=Path,required=True);p.add_argument('--strength',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();compose(a.topic,a.first,a.strength,a.output)
