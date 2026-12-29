#!/usr/bin/env python3
"""初回収集の完了記録（refresh-completion/<テーマ>/combined-*.json）の読了証拠から、共通再読台帳を作る。

対象は、共通台帳をまだ持たず、sub_issues（旧い再読記録）も無い新テーマ。
- 土台は正典から snapshot_records で作る（本文は保存しない）。
- review は完了記録のものを post_key で載せるだけ。写し・推測・指紋の書き換えはしない。
- snapshot_at は、完了記録の review.read_at の最大値（実際に読み終えた最後の時刻）。
- validate_manifest と assess で全件 verified・unreviewed 0 を確かめてから書く。
- 既に台帳があれば上書きしない。同じ入力から必ず同じ出力になる（--check で一致確認）。

    python3 scripts/build_reread_registry_from_completion.py --topic <テーマ> [--check]
"""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path

try:
    from .reread_registry import snapshot_records, validate_manifest, assess
    from .manage_reread_registry import canonical, write
except ImportError:
    from reread_registry import snapshot_records, validate_manifest, assess
    from manage_reread_registry import canonical, write

ROOT = Path(__file__).resolve().parents[1]
NOTE = ('初回収集の完了記録（refresh-completion）の独立照合の読了証拠をそのまま載せた。'
        '本文指紋は読了時のものと現行原本で全件一致を確認済み。')


def build(root, topic, completion):
    path, rows = canonical(root, topic)
    records = snapshot_records(rows)
    by_key = {r['post_key']: r for r in records}
    data = json.loads(completion.read_text())
    if data.get('topic') != topic:
        raise ValueError('完了記録のテーマが違います')
    if {r['post_key'] for r in data['records']} != set(by_key) or len(data['records']) != len(by_key):
        raise ValueError('完了記録が原本の全件と一致しません')
    for item in data['records']:
        review = item['review']
        row = by_key[item['post_key']]
        if review['text_sha256'] != row['baseline_text_sha256']:
            raise ValueError('読了時の本文指紋と現行の原本が違います')
        row['review'] = review
    manifest = {'schema_version': 1, 'topic': topic,
                'snapshot_at': max(r['review']['read_at'] for r in records),
                'canonical_sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
                'sources': {}, 'source_date_labels': {}, 'records': records, 'migration_note': NOTE}
    validate_manifest(manifest)
    summary = assess(manifest, rows)['summary']
    if summary['reviewed_verified'] != len(records) or summary['unreviewed'] or any(
            summary[k] for k in ('added', 'removed', 'body_changed', 'issue_changed', 'opinion_changed')):
        raise ValueError(f'全件確認済みになりません: {summary}')
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--topic', required=True)
    parser.add_argument('--completion', type=Path)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    completion = args.completion or next(iter(sorted((ROOT / 'data/verification/refresh-completion' / args.topic).glob('combined-*.json'))))
    manifest = build(ROOT, args.topic, completion)
    out = ROOT / 'data/verification/reread' / f'{args.topic}.json'
    if args.check:
        same = out.exists() and json.loads(out.read_text()) == manifest
        print('OK 再生成と一致' if same else 'NG 台帳が無い、または再生成と違います')
        return 0 if same else 1
    write(out, manifest)
    print(f'{args.topic}: {len(manifest["records"])}件を書きました（全件 verified）')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
