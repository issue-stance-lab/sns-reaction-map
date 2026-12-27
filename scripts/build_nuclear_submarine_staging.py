#!/usr/bin/env python3
"""原潜ページの未公開検査用HTMLを、分類候補から再現可能に作る。

本番用の正式原本・読了台帳・公開ゲートがそろうまでdocs/への出力は禁止。
検査用の投票はブラウザ内だけで保存し、サーバーには送信しない。
"""
from __future__ import annotations
import argparse
import collections
import html
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LABELS = ('賛成', '反対', '条件付き・慎重', '中立・情報')
COLORS = ('c-yes', 'c-no', 'c-yes2', 'c-mid')
POLL = 'https://www.nikkei.com/article/DGXZQOUA201YO0Q6A221C2000000/'
POLICY = 'https://www.mod.go.jp/j/policy/agenda/guideline/strategy/pdf/strategy.pdf'


def render(rows):
    if not isinstance(rows, list) or not rows:
        raise ValueError('分類候補が空です')
    ids = [str(r.get('tweet_id') or '') for r in rows]
    if '' in ids or len(set(ids)) != len(ids):
        raise ValueError('投稿IDが欠落または重複しています')
    op = [r for r in rows if r['classification']['relevant'] and r['classification']['opinion']]
    if not op:
        raise ValueError('意見がありません')
    counts = collections.Counter(r['classification']['stance'] for r in op)
    if set(counts) - set(LABELS):
        raise ValueError('未知の立場があります')
    signatures = sum(r.get('post_kind') == '署名・定型' for r in rows)
    duplicates = sum(r.get('post_kind') == '重複' for r in rows)
    if any(r['classification']['opinion'] for r in rows if r.get('post_kind') == '署名・定型'):
        raise ValueError('署名・定型に意見を含めています')
    issues = collections.Counter(r['classification']['issue'] for r in op)
    esc = lambda s: html.escape(str(s), quote=True)
    bar = ''.join(f'<i class="{color}" style="flex:{counts[label]}"></i>' for label, color in zip(LABELS, COLORS) if counts[label])
    legend = ''.join(f'<div class="{color}">{esc(label)} <b>約{counts[label] * 100 / len(op):.1f}%</b><small>{counts[label]}件</small></div>' for label, color in zip(LABELS, COLORS))
    issue_rows = ''.join(f'<li><span>{esc(label)}</span><b>{n}件</b><span class="meter"><i style="width:{n / max(issues.values()) * 100:.1f}%"></i></span></li>' for label, n in issues.most_common())
    choices = ''.join(f'<button type="button" data-fv-choice="{i}" aria-pressed="false">{esc(label)}</button>' for i, label in enumerate(('賛成','反対','条件付き・慎重','わからない')))
    return f'''<!doctype html><html lang="ja" class="st-root"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow"><title>原子力潜水艦を保有する？｜SNS反応まっぷ</title><link rel="stylesheet" href="site-type.css"><script>window.SNS_VOTE_CONFIG={{}};</script><script src="vote-store.js" defer></script><script src="first-view.js" defer></script><style>
body{{margin:0;background:#f6f4ee}}.notice{{background:#14161f;color:white;padding:4px 16px;font:700 12px sans-serif}}.st .q{{padding-top:12px}}.st .q h1{{font-size:clamp(22px,4.6vw,30px)}}.st .answer{{margin-top:8px;padding:8px 12px;font-size:14px}}.st .sec{{padding-top:14px}}.st .sec>h2{{font-size:20px;margin-bottom:8px;padding-bottom:3px}}.st .legend{{grid-template-columns:repeat(4,1fr);gap:5px}}.st .legend b{{font-size:17px}}.st .legend div{{font-size:11px}}.st .vote h2{{font-size:18px}}.st .choices{{grid-template-columns:repeat(4,1fr);gap:4px}}.st .choices button{{min-height:51px;padding:4px;font-size:12px}}.st .byline{{margin-top:4px}}.st .note{{line-height:1.4}}.st .vote .msg{{margin-top:4px}}@media(max-width:380px){{.st .wrap{{padding:0 12px}}}}
</style></head><body><div class="notice">公開前の検査用・投票は送信されません</div><div class="st st-page"><main class="wrap wide"><section class="q"><div class="byline">SNS反応まっぷ ／ 2026年12月27日確認</div><h1>原子力潜水艦を<br><em>保有する？</em></h1><p class="answer">政府は導入を検討し、2027年度中をめどに結論を得る方針です。</p><p class="note">原子力は潜水艦の動力に使います。核兵器を搭載することとは別の話です。</p></section><section class="sec"><h2><small>SNSの分かれ方</small>集めた投稿では</h2><div class="bar" aria-label="分類した投稿の立場">{bar}</div><div class="legend">{legend}</div><p class="note">意見{len(op)}件。署名・定型{signatures}件と重複{duplicates}件は別に数えています。世論調査ではありません。</p></section><section class="sec vote" id="vote"><h2><small>投票の検査</small>あなたの考えに近いのは？</h2><div class="fv-vote" data-fv-topic="nuclear-submarine-stance-v1"><div class="choices">{choices}</div><p class="msg fv-msg" aria-live="polite">検査用のため回答は送信されません。</p></div><p class="after" id="vote-section"><a id="share-x" href="https://sns-reaction-map.jp/nuclear-submarine-reaction-map.html">共有</a><button id="vote-redo-btn" type="button">投票をやり直す</button></p></section><section class="sec" id="figure"><h2><small>SNSで話されたこと</small>どんな論点がある？</h2><ul class="issues">{issue_rows}</ul></section><section class="sec"><h2><small>制度と調査</small>いま分かっていること</h2><div class="cards c2"><article class="card"><h3>政府の方針</h3><p>国家防衛戦略では、原子力動力潜水艦の導入を検討するとしています。</p><p class="note"><a href="{POLICY}">防衛省 国家防衛戦略</a>・確認日 2026年12月27日</p></article><article class="card"><h3>共同通信の世論調査</h3><p>12月19〜20日の全国電話調査では、原子力潜水艦の保有に反対51.6％、賛成42.4％でした。</p><p class="note">設問全文と標本数は未確認です。<a href="{POLL}">日本経済新聞（共同通信配信、2026年12月20日）</a>・確認日 2026年12月27日</p></article></div></section><section class="sec"><h2><small>集め方</small>数字を見るときの注意</h2><p>Yahoo!リアルタイム検索で公開投稿を{len(rows)}件集めました。意見{len(op)}件を集計し、署名・定型{signatures}件と重複{duplicates}件は含めていません。署名・定型を反対に加えると、反対{counts["反対"] + signatures}件、意見{len(op) + signatures}件中約{(counts["反対"] + signatures) * 100 / (len(op) + signatures):.1f}％です。</p><p>検索語や投稿の時期により、集まる意見は変わります。分類の記録は確認中です。</p></section></main></div><script>document.getElementById('vote-redo-btn').addEventListener('click',function(){{var v=document.querySelector('.fv-vote');window.VoteStore.clear('sns_vote_nuclear-submarine-stance-v1_my');v.querySelectorAll('button[data-fv-choice]').forEach(function(x){{x.setAttribute('aria-pressed','false')}});v.querySelector('.fv-msg').textContent='選び直せます。';}});</script></body></html>'''


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.resolve().is_relative_to((ROOT / 'docs').resolve()):
        raise SystemExit('公開ゲート未完了のためdocs/には出力できません')
    result = render(json.loads(args.input.read_text(encoding='utf-8')))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(result, encoding='utf-8')
    print('未公開検査用ページ:', args.output)

if __name__ == '__main__':
    main()
