"""公開データの主張照合を、確認状態と出典を付けて表示する。"""
import html
import json
from pathlib import Path


def render(root: Path, topic: str) -> str:
    data = json.loads((root / 'docs/data/themes' / f'{topic}.json').read_text(encoding='utf-8'))['claim_verification']
    receipt = json.loads((root / 'data/verification' / f'{topic}-claim-review.json').read_text(encoding='utf-8'))
    if data['status'] != 'complete' or data['reviewer_type'] != receipt['reviewer_type']:
        raise ValueError(f'{topic}: 照合の状態が一致しません')
    if receipt['reviewer_type'] != 'ai_assisted' or receipt['human_review'] != 'not_done':
        raise ValueError(f'{topic}: 確認方法の表示を見直してください')
    esc = lambda value: html.escape(str(value), quote=True)
    labels = {'fact': '資料どおり', 'gap': '原典とずれる', 'miss': '原典にたどり着けず'}
    sections = []
    for claim in data['claims']:
        if claim['verdict'] not in labels:
            raise ValueError(f'{topic}: 未対応の照合判定')
        sources = ''.join(f'<li><a href="{esc(s["url"])}" rel="noopener noreferrer" target="_blank">{esc(s["name"])}</a></li>' for s in claim['sources'])
        sections.append(f'<details class="fold" data-claim="{esc(claim["id"])}"><summary><span><span class="badge">{labels[claim["verdict"]]}</span> {esc(claim["claim"])}</span></summary><div class="body"><p class="fr-eyebrow">主張の照合<span>照合日 {esc(data["checked_on"])}</span></p><p>{esc(claim["finding"])}</p><p class="fr-fine">この主張に当たる投稿 {claim["matched_post_count"]}件</p><details class="src-d"><summary>出典をひらく</summary><ul class="plainlist">{sources}</ul></details></div></details>')
    return ('<section class="sec" id="check"><h2><small>資料との照合</small>投稿の主張は、資料と合っている？</h2>'
            '<p class="lead">公開投稿に含まれる主張を、出典の資料と照らしました。AIによる照合で、人の確認は未了です。</p>'
            + ''.join(sections) + '</section>\n')
