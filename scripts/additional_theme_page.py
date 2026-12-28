"""確認済みの見本を公開ページ構造へ変換する共通処理。"""
from __future__ import annotations
import collections
import html
import json
import re
from pathlib import Path
from sync_issue_counts import _ensure_style
ROOT = Path(__file__).resolve().parents[1]

def decorate(page, rows, topic):
    draft=json.loads((ROOT/'configs/release-drafts'/f'{topic}-seo.json').read_text(encoding='utf-8'))
    cfg=json.loads((ROOT/'configs'/f'{topic}-reaction-map.json').read_text(encoding='utf-8'))
    counts=collections.Counter(r['classification']['issue'] for r in rows if r['classification']['relevant'] and r['classification']['opinion'])
    cards=[]
    taxonomy=json.loads((ROOT/'configs/public-data-taxonomy.json').read_text(encoding='utf-8'))['themes'][topic]['issues']
    for card in cfg['issue_counts']['cards']:
        count=sum(counts[issue] for issue in card['main_issue'])
        issue_id=taxonomy[card['main_issue'][0]]['id']
        cards.append(f'<li><article class="ic" id="issue-{html.escape(issue_id)}"><p class="explainer-card-title">{html.escape(card["title"])}<span class="explainer-count" id="issue-count-{topic}-{card["slug"]}">{count}件</span></p></article></li>')
    page,n=re.subn(r'(<ul class="issues">).*?(</ul>)',lambda m:m.group(1)+''.join(cards)+m.group(2),page,count=1,flags=re.S)
    if n!=1: raise ValueError('論点欄が見つかりません')
    url='https://sns-reaction-map.jp/'+draft['url']; esc=lambda s:html.escape(s,quote=True)
    metadata=(f'<meta name="robots" content="noindex,nofollow"><meta name="description" content="{esc(draft["description"])}">'
              f'<link rel="canonical" href="{esc(url)}"><meta property="og:type" content="article">'
              f'<meta property="og:title" content="{esc(draft["headline"])}"><meta property="og:description" content="{esc(draft["description"])}">'
              f'<meta property="og:url" content="{esc(url)}"><meta property="og:image" content="https://sns-reaction-map.jp/ogp/default.png">'
              '<meta name="twitter:card" content="summary_large_image"><meta name="google-adsense-account" content="ca-pub-2542211932832864">')
    page=page.replace('<meta name="robots" content="noindex,nofollow">',metadata,1)
    page=re.sub(r'<div class="notice">.*?</div>','',page,count=1)
    page=page.replace('原文と分類は確認中です。','取得できた本文と分類を確認しました。')
    page=page.replace('数字は再読後の暫定値です。','取得した投稿の分類に基づく件数です。')
    page=page.replace('数字は分類と再確認の途中です。','取得した投稿の分類に基づく件数です。')
    dates=sorted({str(r.get('fetched_at',''))[:10] for r in rows if re.fullmatch(r'\d{4}-\d{2}-\d{2}',str(r.get('fetched_at',''))[:10])})
    if not dates:raise ValueError('取得期間の記録がありません')
    period=dates[0] if dates[0]==dates[-1] else dates[0]+'〜'+dates[-1]
    note=(f'<!-- RESEARCH_CONDITIONS_START --><p class="research-conditions note">Yahooリアルタイム検索で取得した公開投稿{len(rows)}件。取得期間: {period}。社会全体の世論調査ではありません。</p><!-- RESEARCH_CONDITIONS_END -->')
    page=page.replace('<main class="wrap wide">','<main class="wrap wide">'+note,1)
    page=page.replace('<section class="sec" id="sns">','<section class="stats sec" id="sns">',1)
    ga='<script>(function(){if(location.hostname!=="sns-reaction-map.jp")return;window.dataLayer=window.dataLayer||[];window.gtag=window.gtag||function(){dataLayer.push(arguments)};var s=document.createElement("script");s.async=true;s.src="https://www.googletagmanager.com/gtag/js?id=G-K10S4YCZFH";document.head.appendChild(s);gtag("js",new Date());gtag("config","G-K10S4YCZFH");})();</script>'
    ads='<script>(function(){if(location.hostname!=="sns-reaction-map.jp")return;var s=document.createElement("script");s.async=true;s.crossOrigin="anonymous";s.src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-2542211932832864";document.head.appendChild(s);})();</script>'
    page=page.replace('</head>','<meta name="page-structure" content="no-chart">'+ga+ads+'<link href="https://fonts.googleapis.com/css2?family=Noto+Sans+JP:wght@400;700;900&amp;family=Noto+Serif+JP:wght@700;900&amp;display=swap" rel="stylesheet"><link rel="stylesheet" href="site-tokens.css?v=3"><link rel="stylesheet" href="topic-modern.css?v=32"><script src="topic-modern.js?v=13" defer></script></head>',1)
    page=page.replace('<body>','<body style="--topic-hero-image:none;">',1)
    page=page.replace('</main>','<footer><a href="image-policy.html">画像制作方針</a></footer></main>',1)
    return _ensure_style(page)


def enrich(page, topic, root=ROOT):
    try:
        from .seo.apply_classroom_section import classroom_block, validate_config
    except ImportError:
        from seo.apply_classroom_section import classroom_block, validate_config
    config=json.loads((root/'configs/classroom'/f'{topic}.json').read_text(encoding='utf-8'))
    taxonomy=json.loads((root/'configs/public-data-taxonomy.json').read_text(encoding='utf-8'))['themes'][topic]['issues']
    data={'issues':[{'id':v['id'],'label':k} for k,v in taxonomy.items()]}
    validate_config(topic,config,{x['id'] for x in data['issues']})
    marker='<!-- ARTICLE_TRUST_START -->'
    if marker not in page:raise ValueError('授業用情報の挿入位置がありません')
    return page.replace(marker,classroom_block(topic,config,data)+'\n'+marker,1)
