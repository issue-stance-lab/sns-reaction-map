#!/usr/bin/env python3
"""原潜保有の投稿を契約内の固定モデルで分類する。読込時にモデルは呼ばない。"""
from __future__ import annotations
import argparse
import datetime
import json
import os
import re
import subprocess
from pathlib import Path
import yaml

try:
    from .nuclear_submarine_taxonomy import ISSUES, STANCES
except ImportError:
    from nuclear_submarine_taxonomy import ISSUES, STANCES
MODEL = 'deepseek-v4.1-flash'
PROVIDER = 'opencode-go'


def classify_batch(batch, *, runner=subprocess.run):
    payload = [{'id': i, 'text': str(row.get('text', ''))[:1200]} for i, row in enumerate(batch)]
    prompt = ('日本が原子力を動力とする潜水艦を保有・導入することについて公開投稿を分類する。'
              '核兵器搭載とは別に扱い、引用先と本人の意見を区別する。他国のみ、報道共有、広告、意見不明は意見外。'
              '世論調査の数字への感想だけで本人の賛否を推測しない。関連なしなら relevant=false、opinion=false、issue=その他、stance=中立・情報。'
              '関連ありでも意見なしなら opinion=false、stance=中立・情報。'
              f'issue は {json.dumps(ISSUES, ensure_ascii=False)}、stance は {json.dumps(STANCES, ensure_ascii=False)} のいずれか。'
              'intensity は表現の強さで low（控えめ）、medium（明確）、high（強い断定や激しい非難）のいずれか。'
              '各要素に id、relevant、opinion、issue、stance、intensity、summary（原文を転載しない40字以下）、confidence を持つJSON配列だけを返す。入力: '
              + json.dumps(payload, ensure_ascii=False))
    proc = runner(['hermes','--oneshot',prompt], capture_output=True, text=True, timeout=240)
    text = (proc.stdout or '') + '\n' + (proc.stderr or '')
    if re.search(r'429|rate.?limit|quota|allowance|insufficient|usage limit|billing|credit|利用枠|課金', text, re.I):
        raise RuntimeError('利用枠または課金の警告を検知したため分類を停止しました')
    if proc.returncode:
        raise RuntimeError('分類プロセスが失敗しました')
    match = re.search(r'\[[\s\S]*\]', proc.stdout or '')
    if not match:
        raise ValueError('分類結果のJSON配列がありません')
    data = json.loads(match.group())
    if not isinstance(data, list) or any(not isinstance(x, dict) or type(x.get('id')) is not int for x in data):
        raise ValueError('分類結果の形式が不正です')
    data.sort(key=lambda x:x['id'])
    if [x['id'] for x in data] != list(range(len(batch))):
        raise ValueError('分類結果の件数またはIDが不正です')
    result = []
    for source, c in zip(batch, data):
        if (c.get('issue') not in ISSUES or c.get('stance') not in STANCES
                or type(c.get('relevant')) is not bool or type(c.get('opinion')) is not bool
                or c.get('intensity') not in ('low','medium','high')
                or type(c.get('confidence')) not in (int, float) or not 0 <= c['confidence'] <= 1):
            raise ValueError('分類結果が論点体系と一致しません')
        if not c['relevant']:
            c.update(opinion=False, issue='その他', stance='中立・情報')
        if not c['opinion']:
            c['stance'] = '中立・情報'
        c.pop('id')
        c.update(is_relevant=c['relevant'], is_opinion=c['opinion'], main_issue=c['issue'])
        result.append({**source, 'classification':c, 'model':MODEL, 'provider':PROVIDER,
                       'model_source':'設定値（応答側のモデル識別子は未取得）',
                       'classified_at':datetime.datetime.now(datetime.timezone.utc).isoformat()})
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--markdown', type=Path, required=True)
    parser.add_argument('--limit', type=int)
    args = parser.parse_args()
    config = yaml.safe_load((Path.home()/'.hermes/config.yaml').read_text(encoding='utf-8')).get('model', {})
    if config.get('default') != MODEL or config.get('provider') != PROVIDER:
        raise SystemExit('固定モデルの設定が一致しないため停止しました')
    rows = json.loads(args.input.read_text(encoding='utf-8'))
    if not isinstance(rows, list) or any(not isinstance(x, dict) or not isinstance(x.get('text'),str) for x in rows):
        raise ValueError('本文を持つ投稿配列が必要です')
    if args.limit is not None:
        if args.limit < 0: raise ValueError('limitが不正です')
        rows = rows[:args.limit]
    result = []
    for start in range(0,len(rows),10):
        result.extend(classify_batch(rows[start:start+10]))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    os.chmod(args.output,0o600)
    args.markdown.parent.mkdir(parents=True,exist_ok=True)
    args.markdown.write_text(f'分類: {len(result)}件\n',encoding='utf-8')

if __name__ == '__main__':
    main()
