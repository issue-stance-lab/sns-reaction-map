#!/usr/bin/env python3
"""独立確認済みの比例定数削減データから公開前のページ候補を作る。"""
from __future__ import annotations
import argparse
import json
import re
from pathlib import Path
from build_proportional_seat_staging import render
from verified_stage import verify
from additional_theme_page import decorate

ROOT = Path(__file__).resolve().parents[1]
TOPIC = 'proportional-seat-reduction-stance-v1'


def build(rows):
    page = render(rows)
    page = page.replace('非公開の見本・分類確認中・投票は保存されません', '公開前の検査用ページ・投票はこの端末にだけ記録されます')
    page = page.replace('投票の見本', '投票')
    for idx, label in enumerate(('賛成', '反対', '条件付き・慎重', 'わからない')):
        old = f'<button type="button" aria-pressed="false">{label}</button>'
        new = f'<button type="button" data-fv-choice="{idx}" aria-pressed="false">{label}</button>'
        if old not in page:
            raise ValueError('投票選択肢が見つかりません')
        page = page.replace(old, new, 1)
    page = page.replace('<div class="choices" role="group" aria-label="考えを選ぶ">',
                        f'<div class="fv-vote" data-fv-topic="{TOPIC}"><div class="choices" role="group" aria-label="考えを選ぶ">', 1)
    page = page.replace('<p class="msg" aria-live="polite">選択はこの画面だけに表示されます。</p>',
                        '<p class="msg fv-msg" aria-live="polite">考えに近い選択肢を選んでください。</p></div>'
                        '<p id="vote-section"><a id="share-x" href="https://x.com/intent/post?url=https%3A%2F%2Fsns-reaction-map.jp%2Fproportional-seat-reduction-reaction-map.html">𝕏でシェア</a> '
                        '<button id="vote-redo-btn" type="button">投票をやり直す</button></p>', 1)
    scripts = ('<script src="vote-config.js?v=1"></script>'
               '<script>if(location.hostname!=="sns-reaction-map.jp")window.SNS_VOTE_CONFIG={};</script>'
               '<script src="vote-store.js" defer></script><script src="first-view.js" defer></script>')
    page = page.replace('</head>', scripts + '</head>', 1)
    redo = ("<script>document.getElementById('vote-redo-btn').addEventListener('click',function(){"
            "var v=document.querySelector('.fv-vote');window.VoteStore.clear('sns_vote_" + TOPIC + "_my');"
            "v.querySelectorAll('button[data-fv-choice]').forEach(function(x){x.setAttribute('aria-pressed','false')});"
            "v.querySelector('.fv-msg').textContent='選び直せます。';});</script></body></html>")
    page, count = re.subn(r'<script>document\.querySelectorAll\(.*?</script></body></html>\Z', lambda _: redo, page, flags=re.S)
    if count != 1 or 'noindex,nofollow' not in page or 'data-fv-topic="' + TOPIC + '"' not in page:
        raise ValueError('投票部分の変換を確認できません')
    return decorate(page, rows, "proportional-seat-reduction")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stage', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    if args.output.resolve().is_relative_to((ROOT / 'docs').resolve()):
        raise SystemExit('公開ゲート未完了のためdocs/に出力できません')
    candidate = args.stage / 'cumulative-candidate.json'
    verify(ROOT, 'proportional-seat-reduction', args.stage)
    result = build(json.loads(candidate.read_text(encoding='utf-8')))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(result, encoding='utf-8')
    print('公開前のページ候補:', args.output)

if __name__ == '__main__':
    main()
