#!/usr/bin/env python3
"""防衛費の財源の確認済み候補から非公開ページを生成する。"""
from __future__ import annotations
import argparse
import html
import json
from collections import Counter
from pathlib import Path
from refresh_completion import validate
ROOT = Path(__file__).resolve().parents[1]

def render(rows):
    if not isinstance(rows, list) or not rows:
        raise ValueError('分類候補が空です')
    ids = [str(r.get('tweet_id') or '') for r in rows]
    if '' in ids or len(set(ids)) != len(ids):
        raise ValueError('投稿IDが欠落または重複しています')
    op=[r for r in rows if r['classification']['relevant'] and r['classification']['opinion']]
    if not op: raise ValueError('意見がありません')
    labels=['増額不要','税負担を容認','増税以外の財源','条件付き・情報']; colors=['c-no','c-yes','c-yes2','c-mid']
    counts=Counter(r['classification']['stance'] for r in op)
    issues=Counter(r['classification']['issue'] for r in op)
    n=len(op)
    bar=''.join(f'<i class="{c}" style="flex:{counts[s]}"></i>' for s,c in zip(labels,colors) if counts[s])
    legend=''.join(f'<div class="{c}">{html.escape('条件付き' if s=='条件付き・情報' else s)} <b>約{counts[s]*100/n:.1f}%</b><small>{counts[s]}件</small></div>' for s,c in zip(labels,colors))
    issue_rows=''.join(f'<li><span>{html.escape(k)}</span><b>{v}件</b><span class="meter"><i style="width:{v/max(issues.values())*100:.1f}%"></i></span></li>' for k,v in issues.most_common())
    choices=''.join(f'<button type="button" aria-pressed="false">{html.escape(s)}</button>' for s in ['増額不要','税負担を容認','増税以外','わからない'])
    page=f'''<!doctype html><html lang="ja" class="st-root"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta name="robots" content="noindex,nofollow"><title>防衛費の財源をどう考える？ 非公開見本</title><link rel="stylesheet" href="site-type.css"><style>
    body{{margin:0;background:#f6f4ee}} .notice{{background:#14161f;color:white;padding:4px 16px;font:700 12px sans-serif}} .st .q{{padding-top:12px}} .st .q h1{{font-size:clamp(22px,4.6vw,30px)}} .st .answer{{margin-top:8px;padding:8px 12px;font-size:14px}} .st .sec{{padding-top:14px}} .st .sec>h2{{font-size:20px;margin-bottom:8px;padding-bottom:3px}} .st .legend{{grid-template-columns:repeat(4,1fr);gap:5px}} .st .legend b{{font-size:17px}} .st .legend div{{font-size:11px}} .st .vote h2{{font-size:18px}} .st .choices{{grid-template-columns:repeat(4,1fr);gap:4px}} .st .choices button{{min-height:51px;padding:4px;font-size:12px}} .st .byline{{margin-top:4px}} .st .note{{line-height:1.4}} .st .vote .msg{{margin-top:4px}} @media(max-width:380px){{.st .wrap{{padding:0 12px}}}}
    </style></head><body><div class="notice">非公開の見本・分類確認中・投票は保存されません</div><div class="st st-page"><main class="wrap wide"><section class="q"><div class="byline">SNS反応まっぷ　／　2026年12月27日確認</div><h1>防衛費の増額、<br><em>財源はどうする？</em></h1><p class="answer">政府は2027年度から5年間の防衛力整備を66兆3,000億円程度とする計画です。</p><p class="note">増額するかどうかと、増やす場合の財源が議論されています。</p></section><section class="sec" id="sns"><h2><small>SNSの分かれ方</small>集めた投稿では</h2><div class="bar" aria-label="分類した投稿の立場">{bar}</div><div class="legend">{legend}</div><p class="note">意見約{n}件。情報・報道{sum(r.get('post_kind')=='情報・報道' for r in rows)}件、定型{sum(r.get('post_kind')=='定型' for r in rows)}件、重複{sum(r.get('post_kind')=='重複' for r in rows)}件は別に数えています。世論調査ではありません。</p></section><section class="sec vote" id="vote"><h2><small>投票の見本</small>あなたの考えに近いのは？</h2><div class="choices" role="group" aria-label="考えを選ぶ">{choices}</div><p class="msg" aria-live="polite">選択はこの画面だけに表示されます。</p></section><section class="sec" id="figure"><h2><small>SNSで話されたこと</small>どんな論点がある？</h2><ul class="issues">{issue_rows}</ul><p class="note">主な論点を各投稿につき1つ分類しています。数字は分類と再確認の途中です。</p></section><section class="sec" id="context"><h2><small>制度と調査</small>いま分かっていること</h2><div class="cards c2"><article class="card"><h3>政府の計画</h3><p>2026年12月に決定した防衛力整備計画には、5年間の金額と財源の考え方が記されています。</p><p class="note"><a href="https://www.mod.go.jp/j/policy/agenda/guideline/plan/pdf/plan.pdf">防衛省 防衛力整備計画</a>・確認日 2026年12月27日</p></article><article class="card"><h3>共同通信の世論調査</h3><p>12月19〜20日の全国電話調査で、「防衛費の増額は必要ない」が34.8％でした。</p><p class="note">設問全文と標本数は未確認です。<a href="https://www.nikkei.com/article/DGXZQOUA201YO0Q6A221C2000000/">日本経済新聞（共同通信配信、2026年12月20日）</a>・確認日 2026年12月27日</p></article></div></section><section class="sec" id="method"><h2><small>集め方</small>数字を見るときの注意</h2><p>Yahoo!リアルタイム検索で公開投稿を{len(rows)}件集めました。投稿者の意見が含まれると分類した{n}件を集計しています。</p><p>「増税以外の財源」には、増額には賛成または容認しつつ増税に反対する意見も含みます。検索語や投稿の時期により、集まる意見は変わります。原文と分類は確認中です。</p></section><section class="sec" id="next"><h2><small>次に考える</small>負担と支出をどう考える？</h2><p>防衛費の規模とあわせて、税や国債、ほかの支出への影響を考えます。</p></section></main></div><script>document.querySelectorAll('.choices button').forEach(b=>b.addEventListener('click',()=>{{document.querySelectorAll('.choices button').forEach(x=>x.setAttribute('aria-pressed','false'));b.setAttribute('aria-pressed','true');document.querySelector('.msg').textContent='「'+b.textContent+'」を選びました。見本のため回答は送信されません。';}}));</script></body></html>'''
    return page

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stage', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    if args.output.resolve().is_relative_to((ROOT / 'docs').resolve()):
        raise SystemExit('公開用ページの準備・検査が未完了のためdocs/には出力できません')
    candidate = args.stage / 'cumulative-candidate.json'
    validate(ROOT, 'defense-funding', candidate, args.stage / 'editorial-completion.json', wave_path=args.stage / 'new-only.json')
    page = render(json.loads(candidate.read_text(encoding='utf-8')))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(page, encoding='utf-8')
    print('非公開のページ候補:', args.output)

if __name__ == '__main__':
    main()
