#!/usr/bin/env python3
"""確認済み候補から原子力潜水艦ページを生成する。公開や投票は実行しない。"""
from __future__ import annotations
import argparse
import html
import json
import re
import hashlib
import shutil
import tempfile
import collections
from pathlib import Path

try:
    from .build_nuclear_submarine_staging import render
    from .refresh_completion import validate
    from .nuclear_submarine_seo import apply as apply_seo
    from .sync_issue_counts import _ensure_style
    from .new_theme_type_page import to_type_page
except ImportError:
    from build_nuclear_submarine_staging import render
    from refresh_completion import validate
    from nuclear_submarine_seo import apply as apply_seo
    from sync_issue_counts import _ensure_style
    from new_theme_type_page import to_type_page

ROOT = Path(__file__).resolve().parents[1]
URL = 'https://sns-reaction-map.jp/nuclear-submarine-reaction-map.html'
TITLE = '原子力潜水艦を保有する？賛成・反対とSNSの声'
DESCRIPTION = '原子力潜水艦の保有をめぐる政府の方針、世論調査とSNSの意見を整理します。'


def build(rows, root=ROOT):
    page = render(rows)
    dates = sorted({str(r.get('fetched_at',''))[:10] for r in rows if re.fullmatch(r'\d{4}-\d{2}-\d{2}', str(r.get('fetched_at',''))[:10])})
    period = (dates[0] if dates[0] == dates[-1] else dates[0] + '〜' + dates[-1]) if dates else '記録なし'
    page = page.replace('SNS反応まっぷ ／ 2026年12月27日確認', 'SNS反応まっぷ ／ 取得期間 ' + period)
    cfg = json.loads((root / 'configs/nuclear-submarine-reaction-map.json').read_text(encoding='utf-8'))
    issue_counts = collections.Counter(r['classification']['issue'] for r in rows
                                       if r['classification']['relevant'] and r['classification']['opinion'])
    cards = []
    taxonomy = json.loads((root / 'configs/public-data-taxonomy.json').read_text(encoding='utf-8'))['themes']['nuclear-submarine']['issues']
    for card in cfg['issue_counts']['cards']:
        label = card['title']
        count = sum(issue_counts[issue] for issue in card['main_issue'])
        slug = card['slug']
        issue_id = taxonomy[card['main_issue'][0]]['id']
        cards.append(f'<li><article class="ic" id="issue-{html.escape(issue_id)}"><p class="explainer-card-title">{html.escape(label)}<span class="explainer-count" id="issue-count-nuclear-submarine-{slug}">{count}件</span></p></article></li>')
    page, replaced = re.subn(r'(<ul class="issues">).*?(</ul>)', lambda m: m.group(1) + ''.join(cards) + m.group(2), page, count=1, flags=re.S)
    if replaced != 1:
        raise ValueError('論点の表示欄がありません')
    esc = lambda value: html.escape(value, quote=True)
    metadata = ('<meta name="robots" content="noindex,nofollow">'
                f'<meta name="description" content="{esc(DESCRIPTION)}">'
                f'<link rel="canonical" href="{URL}">'
                f'<meta property="og:type" content="article"><meta property="og:title" content="{esc(TITLE)}">'
                f'<meta property="og:description" content="{esc(DESCRIPTION)}"><meta property="og:url" content="{URL}">'
                '<meta property="og:image" content="https://sns-reaction-map.jp/ogp/default.png">'
                '<meta name="twitter:card" content="summary_large_image">'
                '<meta name="google-adsense-account" content="ca-pub-2542211932832864">')
    page = page.replace('<meta name="robots" content="noindex,nofollow">', metadata)
    page = page.replace('<script>window.SNS_VOTE_CONFIG={};</script>',
                        '<script src="vote-config.js?v=1"></script><script>if(location.hostname!=="sns-reaction-map.jp")window.SNS_VOTE_CONFIG={};</script>')
    page = page.replace('<div class="notice">公開前の検査用・投票は送信されません</div>', '')
    page = page.replace('<small>投票の検査</small>', '<small>投票</small>')
    page = page.replace('検査用のため回答は送信されません。', '考えに近い選択肢を選んでください。')
    page = page.replace('分類の記録は確認中です。', '取得できた本文を確認しています。')
    page = page.replace(f'<a id="share-x" href="{URL}">共有</a>',
                        '<a id="share-x" href="https://x.com/intent/post?url=https%3A%2F%2Fsns-reaction-map.jp%2Fnuclear-submarine-reaction-map.html">𝕏でシェア</a>')
    checks = ('<h1>', f'href="{URL}"', 'vote-config.js', 'vote-store.js', 'first-view.js',
              'id="share-x"', 'id="vote-redo-btn"', 'G-K10S4YCZFH')
    # GA reads are restricted to the production host, like other theme pages.
    ga = '''<script>(function(){if(location.hostname!=="sns-reaction-map.jp")return;window.dataLayer=window.dataLayer||[];window.gtag=window.gtag||function(){dataLayer.push(arguments)};var s=document.createElement("script");s.async=true;s.src="https://www.googletagmanager.com/gtag/js?id=G-K10S4YCZFH";document.head.appendChild(s);gtag("js",new Date());gtag("config","G-K10S4YCZFH");})();</script>'''
    adsense = '<script>(function(){if(location.hostname!=="sns-reaction-map.jp")return;var s=document.createElement("script");s.async=true;s.crossOrigin="anonymous";s.src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-2542211932832864";document.head.appendChild(s);})();</script>'
    assets = '<link href="https://fonts.googleapis.com" rel="preconnect"><link href="https://fonts.googleapis.com/css2?family=Noto+Sans+JP:wght@400;700;900&amp;family=Noto+Serif+JP:wght@700;900&amp;display=swap" rel="stylesheet"><link rel="stylesheet" href="site-tokens.css?v=3"><link rel="stylesheet" href="topic-modern.css?v=32"><script src="topic-modern.js?v=13" defer></script><style>.st .note{margin:3px 0}.st .sec{padding-top:10px}.st section.stats.sec{margin:0!important}.st section.stats.sec .note{margin-top:4px}</style>'
    page = page.replace('</head>', '<meta name="page-structure" content="no-chart">' + ga + adsense + assets + '</head>')
    page = _ensure_style(page)
    page = page.replace('</main>', '<footer><a href="image-policy.html">画像制作方針</a></footer></main>', 1)
    page = page.replace('<body>', '<body style="--topic-hero-image:none;">', 1)
    note = (f'<!-- RESEARCH_CONDITIONS_START --><p class="note">'
            f'Yahooリアルタイム検索で取得した公開投稿{len(rows)}件。取得期間: {period}。'
            '社会全体の世論調査ではありません。</p><!-- RESEARCH_CONDITIONS_END -->')
    page = page.replace('<main class="wrap wide">', '<main class="wrap wide">' + note)
    page = page.replace('<section class="sec"><h2><small>SNSの分かれ方</small>',
                        '<section class="stats sec"><h2><small>SNSの分かれ方</small>')
    if any(item not in page for item in checks):
        raise ValueError('生成ページの基本項目が不足しています')
    return page


def enrich(page, root=ROOT):
    try:
        from .seo.apply_classroom_section import classroom_block, validate_config
    except ImportError:
        from seo.apply_classroom_section import classroom_block, validate_config
    config=json.loads((root/'configs/classroom/nuclear-submarine.json').read_text(encoding='utf-8'))
    taxonomy=json.loads((root/'configs/public-data-taxonomy.json').read_text(encoding='utf-8'))['themes']['nuclear-submarine']['issues']
    data={'issues':[{'id':v['id'],'label':k} for k,v in taxonomy.items()]}
    validate_config('nuclear-submarine',config,{x['id'] for x in data['issues']})
    marker='<!-- ARTICLE_TRUST_START -->'
    if marker not in page: raise ValueError('授業用情報の挿入位置がありません')
    return page.replace(marker,classroom_block('nuclear-submarine',config,data)+'\n'+marker,1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stage', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    candidate = args.stage / 'cumulative-candidate.json'
    proof = args.stage / 'editorial-completion.json'
    # After adoption the original pre-update baseline is kept with the stage.
    # Revalidate against that exact baseline without rewriting the live original.
    baseline = args.stage / 'baseline-before-adoption.json'
    if baseline.exists():
        proof_data = json.loads(proof.read_text(encoding='utf-8'))
        digest = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
        current = ROOT / 'social-samples/nuclear-submarine_hermes_arena_classified.json'
        if digest(baseline) != proof_data['baseline_sha256'] or digest(current) not in {proof_data['baseline_sha256'], proof_data['candidate_sha256']}:
            raise ValueError('正式原本または更新前の原本が確認時と異なります')
        with tempfile.TemporaryDirectory(prefix='nuclear-proof-') as tmp:
            sandbox = Path(tmp)
            for relative in ['THEMES.yaml', 'configs/planet/nuclear-submarine.yaml']:
                destination = sandbox / relative
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / relative, destination)
            for record in proof_data['records']:
                source = Path(record['review']['source_file'])
                if source.is_absolute() or '..' in source.parts or source.parts[:2] not in {('quality', 'reviews'), ('data', 'verification')}:
                    raise ValueError('確認の出所が正しくありません')
                destination = sandbox / source
                destination.parent.mkdir(parents=True, exist_ok=True)
                if not destination.exists():
                    shutil.copyfile(ROOT / source, destination)
            target = sandbox / 'social-samples/nuclear-submarine_hermes_arena_classified.json'
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(baseline, target)
            validate(sandbox, 'nuclear-submarine', candidate, proof, wave_path=args.stage / 'new-only.json')
    else:
        validate(ROOT, 'nuclear-submarine', candidate, proof, wave_path=args.stage / 'new-only.json')
    page = build(json.loads(candidate.read_text(encoding='utf-8')))
    if args.output.resolve().is_relative_to((ROOT / 'docs').resolve()):
        seo = json.loads((ROOT / 'configs/theme-seo.json').read_text(encoding='utf-8'))
        theme = next((entry for entry in seo['themes'] if entry.get('id') == 'nuclear-submarine'), None)
        if theme is None:
            raise ValueError('公開SEO設定と公開日が未確定です')
        page = enrich(apply_seo(page, theme, seo))
        page = to_type_page(page, 'nuclear-submarine', ROOT, json.loads(candidate.read_text(encoding='utf-8')))  # 型の並びに組み直す（2026-12-30）
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(page, encoding='utf-8')
    print('生成:', args.output)


if __name__ == '__main__':
    main()
