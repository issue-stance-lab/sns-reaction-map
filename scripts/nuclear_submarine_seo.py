"""公開日が決まった原潜ページに出典とSEO情報を一貫して付ける。"""
from __future__ import annotations
import html
import json
import re
from datetime import date
from urllib.parse import urljoin


def apply(page, theme, site):
    required = ('headline','display_headline','description','url','image','datePublished','dateModified')
    for key in required:
        if not isinstance(theme.get(key), str) or not theme[key].strip():
            raise ValueError(f'SEO設定の {key} が未確定です')
    for key in ('datePublished','dateModified'):
        date.fromisoformat(theme[key])
    if theme['dateModified'] < theme['datePublished']:
        raise ValueError('更新日が公開日より前です')
    page=page.replace('<meta name="robots" content="noindex,nofollow">','',1)
    base=site['site_url']; org=site['organization']; url=urljoin(base,theme['url']); image=urljoin(base,theme['image'])
    esc=lambda s:html.escape(s,quote=True)
    metas=(f'<title>{esc(theme["headline"])}｜SNS反応まっぷ</title>'
           f'<!-- SEO_META_START --><meta name="description" content="{esc(theme["description"])}">'
           f'<link rel="canonical" href="{esc(url)}">'
           '<meta property="og:type" content="article">'
           f'<meta property="og:title" content="{esc(theme["headline"])}">'
           f'<meta property="og:description" content="{esc(theme["description"])}">'
           f'<meta property="og:url" content="{esc(url)}"><meta property="og:image" content="{esc(image)}">'
           '<meta name="twitter:card" content="summary_large_image">'
           f'<meta name="twitter:title" content="{esc(theme["headline"])}">'
           f'<meta name="twitter:description" content="{esc(theme["description"])}">'
           f'<meta name="twitter:image" content="{esc(image)}">'
           '<!-- SEO_META_END --><meta name="google-adsense-account" content="ca-pub-2542211932832864">')
    # Keep the account and operational scripts outside this block.
    page,n=re.subn(r'<meta name="description".*?</title>',lambda _:metas,page,count=1,flags=re.S)
    if n!=1: raise ValueError('SEOの出力位置がありません')
    entity={'@type':'Organization','name':org['name'],'url':urljoin(base,org['url'])}
    article={'@context':'https://schema.org','@type':'Article','headline':theme['headline'],
             'description':theme['description'],'image':[image],'datePublished':theme['datePublished'],
             'dateModified':theme['dateModified'],'mainEntityOfPage':{'@type':'WebPage','@id':url},
             'author':entity,'publisher':entity}
    payload=json.dumps(article,ensure_ascii=False).replace('<','\\u003c')
    page=page.replace('</head>','<!-- ARTICLE_JSON_LD_START --><script type="application/ld+json">'+payload+'</script><!-- ARTICLE_JSON_LD_END --></head>',1)
    trust=(f'<!-- ARTICLE_TRUST_START --><section class="sec"><h2>このページについて</h2><p>{esc(org["name"])}が公開投稿を調査しました。'
           'SNSの意見は社会全体の世論調査ではなく、検索条件によって集まる内容が変わります。</p>'
           f'<p>公開日 <time datetime="{esc(theme["datePublished"])}">{esc(theme["datePublished"])}</time> '
           f'更新日 <time datetime="{esc(theme["dateModified"])}">{esc(theme["dateModified"])}</time></p>'
           '<p><a href="about.html#corrections">訂正について</a></p></section><!-- ARTICLE_TRUST_END -->')
    if '</main>' not in page: raise ValueError('本文の終端がありません')
    return page.replace('</main>',trust+'</main>',1)
