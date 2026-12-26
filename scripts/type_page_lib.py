"""型（docs/site-type.css）の並びに組み直すページの共通部品（2026-12-26以降の7テーマ：賃貸・皇室典範・自転車・副首都・あだ名・辺野古・部活動）。
調査/_見本の共通部品/mihon_lib.py（非公開の見本用）を、本番のページ生成器から使えるように直したもの。
違い：リンクは書き換えない（本番のページ内の相対リンクのまま）／現行ページは page（文字列）と root（リポジトリ）から読む／投票は本番の仕組み（first-view.js・vote-store.js）をそのまま使う。
各テーマの scripts/<テーマ>_type_page.py が import して使う。
"""
from __future__ import annotations

import re, json, html, copy
from pathlib import Path
from bs4 import BeautifulSoup, Comment

SITE = 'https://sns-reaction-map.jp/'


class Ctx:
    pass


C = Ctx()


def init(page, root, tid):
    """page: 組み直す前のページ（文字列）。root: リポジトリ。tid: テーマID。"""
    C.root = Path(root); C.TID = tid
    C.PAGE = SITE + f'{tid}-reaction-map.html'
    C.raw = page
    C.s = BeautifulSoup(page, 'html.parser')
    m = re.search(r'window\.PLANET_DATA=(\{.*?\});?</script>', page, re.S)
    C.planet = json.loads(m.group(1).rstrip(';')) if m else None
    pj = C.root / 'docs/data/themes' / f'{tid}.json'
    C.public = json.loads(pj.read_text(encoding='utf-8')) if pj.exists() else None
    return C


def E(x): return html.escape(str(x), quote=True)


def T(e):
    return re.sub(r'(?<=[^\x00-\x7f]) (?=[^\x00-\x7f])', '', re.sub(r'\s+', ' ', e.get_text(' ', strip=True))) if e else ''


def one(sel, root=None):
    e = (root or C.s).select_one(sel)
    if e is None:
        raise ValueError(f'型のページ: 入力に {sel} が見つかりません')
    return e


def fix(el, keep_buttons=False):
    """入力のページの部品を複製し、動くだけの部品を外す。文・リンクは変えない。"""
    el = copy.copy(el)
    for x in el.select('script,style,svg,template' + ('' if keep_buttons else ',button')):
        x.decompose()
    for x in el.find_all(string=lambda t: isinstance(t, Comment)):
        x.extract()
    for x in el.select('[style]'):
        del x['style']
    return el


def inner(el): return ''.join(str(c) for c in fix(el).children)


def fold(ident, title, sub, body, cls='', attrs=''):
    i = f' id="{ident}"' if ident else ''
    return (f'<details class="fold {cls}"{i}{attrs}><summary><span>{title}' + (f'<small>{sub}</small>' if sub else '')
            + f'</span></summary><div class="body">{body}</div></details>')


def jdate(iso): return '{}年{}月{}日'.format(*[int(x) for x in iso.split('-')])
def jmd(iso): return '{}月{}日'.format(*[int(x) for x in iso.split('-')[1:]])


# ---------------- 分かれ方 ----------------
def slug(i): return i['id'][len(C.TID) + 1:]


def split_row(label, n, counts, ST, SHORT, CLS, href=None, total_row=False, minpct=0, show_short=True):
    k_all = range(len(ST))
    top = max(k_all, key=lambda k: counts[k])
    pct = [c * 100 / n for c in counts]
    segs = ''
    for k in k_all:
        if not counts[k]:
            continue
        em = ''
        if k == top:
            em = (f'<em>{SHORT[k]} {pct[k]:.1f}%</em>' if (show_short and pct[k] >= minpct) else f'<em>{pct[k]:.1f}%</em>')
        segs += f'<i class="{CLS[k]}{" win" if k == top else ""}" style="flex:{counts[k]} 1 0">{em}</i>'
    name = f'<a href="{href}">{E(label)}</a>' if href else E(label)
    aria = f'{label} {n}件。' + '、'.join(f'{ST[k]}{counts[k]}件' for k in k_all)
    return (f'<li class="{"all" if total_row else ""}"><span class="nm">{name}<small>{n:,}件</small></span>'
            f'<span class="sbar" role="img" aria-label="{E(aria)}">{segs}</span></li>')


def split_table(rows, SHORT, total_label='全体'):
    """rows: [(名前, 件数, [立場ごとの件数])]。最後に全体を入れておく。"""
    head = '<th>論点（分類名）</th>' + ''.join(f'<th class="r">{E(x)}</th>' for x in SHORT) + '<th class="r">計</th>'
    body = ''.join(f'<tr><th scope="row">{E(n)}</th>' + ''.join(f'<td class="r">{c:,}<small>{c * 100 / m:.1f}%</small></td>' for c in cs) + f'<td class="r">{m:,}</td></tr>'
                   for n, m, cs in rows)
    return f'<div class="tablewrap"><table class="counts"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


# ---------------- 投票 ----------------
def read_vote(fv):
    vote = one('.fv-vote', fv)
    topic1 = vote['data-fv-topic']
    choices = [(b['data-fv-choice'], b['data-fv-against'], '<br>'.join(E(x) for x in b.stripped_strings)) for b in vote.select('button')]
    return topic1, choices


def read_vote2():
    topic2 = one('#vote-section')['data-vote-topic']
    js = next(x.string for x in C.s.select('script') if x.string and topic2 in x.string and 'VOTE_ISSUES' in x.string)
    issue_opts = re.findall(r"\{k:'([^']+)'", js.split('var VOTE_ISSUES=')[1].split('];')[0])
    stance_opts = re.findall(r"\{k:'([^']+)'", js.split('var STANCES=')[1].split('];')[0])
    lead = T(C.s.select_one('#vote-section > p'))
    lab = T(C.s.select_one('#vote-step2 .vote-step-label')).replace('選ぶと結果を表示します', '').strip()
    lab = re.sub(r'^2\s*', '', lab)
    return topic2, issue_opts, stance_opts, lead, lab


def pair_html(fv, link_for_side):
    """両側の一番多い理由。link_for_side(side)→(href, 文)。"""
    out = ''
    for a in fv.select('article.fv-reason'):
        side = a['data-fv-side']
        href, text = link_for_side(side)
        out += (f'<article class="reason fv-reason {"c-yes" if side == "yes" else "c-no"}" data-fv-side="{side}">'
                f'<span class="fv-opp">あなたと反対側</span><small>{E(T(a.select_one("small")))}</small><strong>{E(T(a.select_one("strong")))}</strong>'
                f'<p>{E(T(a.select_one("p")))}</p><p class="more"><a href="{href}">{E(text)}</a></p></article>')
    return out


# ---------------- 論点ごと ----------------
def reason_rows(p, issue_id, ST, ids=True):
    rows = []
    lis = p.select('.fr-reasons li.fr-reason')
    for li in lis:
        code = li['data-reason']
        det = one(f'article.fr-reason-detail[data-reason="{code}"]', p)
        txt = T(det)
        m = re.search(r'どんな声か(.*?)立場の内訳：(.*?)(?=この論点の別の理由|次の理由へ|$)', txt)
        voice, bd = (m.group(1).strip(), m.group(2).strip()) if m else ('', '')
        zero_ok = False
        if not voice and det.select_one('.fr-reason-stance') and det.select_one('.fr-voice'):   # 辺野古の型：「立場：A52件・B2件」（0件の立場は書かれない）
            voice = T(det.select_one('.fr-voice')).replace('どんな声か', '', 1).strip()
            bd = T(det.select_one('.fr-reason-stance')).split('：', 1)[1].strip()
            zero_ok = True
        if not voice:   # 説明文が未執筆の理由（現行の注記のまま載せる）
            miss = det.select_one('.fr-voice-missing'); m2 = re.search(r'立場の内訳：(.*?)(?=この論点の別の理由|次の理由へ|同じ論点の次の理由|$)', txt)
            if miss and m2: voice, bd = T(miss), m2.group(1).strip()
        if not voice:
            raise ValueError('理由の説明が読めない ' + issue_id + code + ' ' + txt[:200])
        nb = [re.search(re.escape(k) + r'\s*([\d,]+)', bd) for k in ST]
        want = int(T(li.select_one('.fr-reason-n b')).replace(',', ''))
        got = [int(x[1].replace(',', '')) if x else (0 if zero_ok else None) for x in nb]
        if any(g is None for g in got) or sum(got) != want:
            raise ValueError(f'立場の内訳の合計が理由の件数と違う {issue_id} {code}: {bd} / {want}')
        rows.append(f'<details class="rs" id="fr-r-{issue_id}-{E(code)}" data-reason="{E(code)}"><summary><span>{E(T(li.select_one(".fr-reason-name")))}</span><b>{E(T(li.select_one(".fr-reason-n b")))}件</b></summary>'
                    f'<p>{E(voice)}</p><p class="note">立場の内訳：{E(bd)}</p></details>')
    return rows, lis


def panel_html(issues, ST, unpub_text=None, image=None, extra=None):
    """image(i)→(ファイル名, 説明) か None。extra(i, p)→ 追記するHTML。"""
    out = ''
    unpub = []
    for i in issues:
        p = one(f'#issue-{i["id"]}')
        title = T(p.select_one('h3'))
        body = ''
        if image:
            r = image(i)
            if r:
                fn, alt = r
                body += (f'<a href="assets/{fn}" target="_blank" rel="noopener"><img class="info" src="assets/{fn}" alt="{E(alt)}" loading="lazy"></a>'
                         '<p class="note">図を押すと大きく開きます。</p>')
        body += f'<p>{E(T(p.select_one(".fr-desc")))}</p>'
        more = p.select_one('.fr-desc-more .fr-desc') or p.select_one('.fr-desc-more p')
        if more:
            body += f'<p class="note">{E(T(more))}</p>'
        rows, lis = reason_rows(p, i['id'], ST)
        if rows:
            assert sum(int(T(li.select_one('.fr-reason-n b')).replace(',', '')) for li in lis) <= i['count'], i['id']
            body += '<h4>投稿が挙げている理由</h4>' + ''.join(rows[:4])
            if rows[4:]:
                body += f'<details class="rest"><summary>ほかの理由を開く（残り{len(rows) - 4}つ）</summary>' + ''.join(rows[4:]) + '</details>'
            for fine in p.select('.fr-reasons .fr-fine'):
                if T(fine):
                    excluded = f' data-excluded="{E(fine["data-excluded"])}"' if fine.get('data-excluded') else ''   # 理由に入れなかった件数（検査が読む）
                    body += f'<p class="note"{excluded}>{E(T(fine))}</p>'
        else:
            unpub.append(i['id'])
            empty = p.select_one('.fr-empty')
            body += f'<p class="note"><b>理由は未公開です。</b>{E(T(empty)) if empty else (unpub_text or "")}</p>'
        if extra:
            body += extra(i, p) or ''
        posts = p.select('.fr-posts li.fr-post')
        if posts:
            lead = p.select_one('.fr-posts > .fr-lead')
            ph = f'<p class="note">{E(T(lead))}</p>' if lead else ''
            for fine_ in p.select('.fr-posts > .fr-fine'):    # 「N件すべてが…に入るので、…2件を組み合わせました」のような、例の選び方の注記
                if T(fine_): ph += f'<p class="note">{E(T(fine_))}</p>'
            links = [a['href'] for a in p.select('.fr-posts a[href*="x.com/"], .fr-posts a[href*="twitter.com/"]')]
            if len(links) < len(posts):
                raise ValueError('元投稿のリンクが足りない ' + i['id'])
            for li in posts:
                ps = li.select('p')
                label = li.select_one('.fr-post-label')
                ph += (f'<article class="post"><p><b>{E(T(label))}</b></p><p>{E(T(ps[1]))}</p>'
                       f'<p class="note">{E(T(li.select_one(".fr-fine")))}</p></article>')
            # 元のX投稿は、開いたときに埋め込みを読み込む（add_x_embeds が、この枠のリンクから最大2件の埋め込みに置き換える）
            ph += (f'<details class="original-posts"><summary>X（旧Twitter）で元の投稿を開く（{len(posts)}件）</summary><p>'
                   + '　'.join(f'<a href="{E(u)}" target="_blank" rel="noopener noreferrer">{E(u)}</a>' for u in links[:len(posts)]) + '</p></details>')
            body += f'<details class="rest"><summary>投稿の例（編集部の要約{len(posts)}件）</summary>{ph}</details>'
        out += fold(f'issue-{i["id"]}', E(title), f'分類名「{E(i["key"])}」　{i["count"]:,}件', body, 'issue-panel', f' data-issue-panel="{i["id"]}"')
    return out, unpub


# ---------------- 照合 ----------------
def collect(sel):
    seen, out = set(), []
    for d in C.s.select(sel):
        key = d.get('data-claim') or d.get('data-check') or d.get('data-sunk') or d.get('data-vein') or d.get('data-concern') or T(d.find('summary'))
        if key in seen:
            continue
        seen.add(key); out.append(d)
    return out


def evid(d):
    src_d = d
    d = fix(d); summ = d.find('summary').extract()
    for x in d.select('details'):
        x['class'] = ['src-d']
    for u in d.select('ul'):
        u['class'] = ['plainlist']
    badge_el = summ.select_one('.fr-verdict')
    badge = T(badge_el) if badge_el else ''
    st_ = summ.select_one('.fr-sum-text')
    if st_:
        for bb in st_.select('b'):
            bb.string = bb.get_text() + '：'
    head = T(st_) if st_ else T(summ)
    if badge_el is None:
        v = next((c for c in d.get('class', []) if c.startswith('fr-verdict-')), '')
        parts = list(summ.stripped_strings)
        if v and len(parts) > 1:
            badge = parts[-1]; head = T(summ)[:-len(badge)].strip()
    b = f'<span class="badge">{E(badge)}</span> ' if badge else ''
    marks = ''.join(f' {k}="{E(src_d[k])}"' for k in ('data-claim', 'data-sunk', 'data-check', 'data-vein', 'data-concern') if src_d.get(k))   # 検査・照合が読む印
    return fold('', b + E(head), '', ''.join(str(c) for c in d.children), '', marks)


# ---------------- 調査方法・次の疑問 ----------------
def index_soup(): return BeautifulSoup((C.root / 'docs/index.html').read_text(encoding='utf-8'), 'html.parser')


def entry_q(idx, page):
    a = one(f'#entries a[href="{page}"]', idx)
    return T(a.select_one('.category')), T(a.select_one('h3'))


def check_indexable(page):
    path = C.root / 'docs' / page
    if not path.exists():
        raise ValueError(f'型のページ: リンク先がありません {page}')
    d = BeautifulSoup(path.read_text(encoding='utf-8'), 'html.parser')
    r = d.select_one('meta[name=robots]')
    if (r and 'noindex' in (r.get('content') or '')) or d.select_one('meta[http-equiv=refresh]'):
        raise ValueError(f'型のページ: リンク先が noindex か移転ページです {page}')
    return d


def next_cards(idx, pages):
    out = ''
    for page in pages:
        check_indexable(page); cat, q = entry_q(idx, page)
        out += f'<a class="card related-card" href="{page}"><span class="kicker">{E(cat)}</span><h3>{E(q)}</h3></a>'
    return out


def article_cards(pages):
    out = ''
    for page in pages:
        d = check_indexable(page)
        out += f'<a class="card" data-article-entry="theme" href="{page}"><span class="kicker">このテーマの記事</span><h3>{E(T(d.select_one("h1")))}</h3></a>'
    return out


def related_pages():
    pages = []
    for a in list(C.s.select('#fv-related a')) + list(C.s.select('#related-topics a.related-card')):
        h = a['href']
        if h.endswith('reaction-map.html') and h not in pages and h != f'{C.TID}-reaction-map.html':
            pages.append(h)
    return pages


# ---------------- 推移 ----------------
def tide_data():
    """潮目ウィジェット（前回と今回の2回だけ）。件数は割合と標本数から戻して、合計が合うことを確かめる。"""
    tide = json.loads(re.search(r'const datasets = (\{.*?\});\n', C.raw).group(1))
    def tnum(mode, n_prev, n_cur):
        res = []
        for r in tide[mode]['rows']:
            a, b = round(r['previous'] * n_prev / 100), round(r['current'] * n_cur / 100)
            res.append((r['label'], r['previous'], a, r['current'], b))
        assert sum(x[2] for x in res) == n_prev and sum(x[4] for x in res) == n_cur, (mode, res)
        return res
    ns = re.search(r'前回(\d+)件、今回(\d+)件', T(C.s.select_one('[data-tide-sample="stance"]')))
    ni = re.search(r'前回(\d+)件、今回(\d+)件', T(C.s.select_one('[data-tide-sample="issue"]')))
    if ns and ni:
        sp, sc, ip, ic = int(ns[1]), int(ns[2]), int(ni[1]), int(ni[2])
    else:   # 辺野古は「前回N件、今回N件」の文を持たず、注記の「11月7日収集分3件／11月26日収集分4件」に書いてある
        nn = re.search(r'収集分(\d+)件／.*?収集分(\d+)件', T(one('.tide-widget-note')))
        if not nn:
            raise ValueError('型のページ: 潮目の前回・今回の件数が読めません')
        sp = ip = int(nn[1]); sc = ic = int(nn[2])
    period = T(one('.tide-widget-period')); d_prev, d_cur = [x.strip() for x in period.split('→')]
    return dict(tide=tide, sp=sp, sc=sc, ip=ip, ic=ic, d_prev=d_prev, d_cur=d_cur, st=tnum('stance', sp, sc), iss=tnum('issue', ip, ic))


def tide_html(td, CLS, stance_label='立場', headline=None, fold_issue=True, order=None):
    """前回・今回の2本の帯＋表。order: 表の立場の並びを変えたいとき（行の添字のリスト）。"""
    st_rows = td['st']
    idx = order or list(range(len(st_rows)))
    def tbar(date, n, k0):
        segs = ''.join(f'<i class="{CLS[k]}" style="flex:{st_rows[r][k0 + 1]} 1 0"></i>' for k, r in enumerate(idx) if st_rows[r][k0 + 1])
        return f'<li><span class="nm">{E(date)}<small>{n}件</small></span><span class="sbar" aria-hidden="true">{segs}</span></li>'
    trs = ''.join(f'<tr><th scope="row">{E(l)}</th><td class="r">{p:.1f}%<small>{a}件</small></td><td class="r">{c:.1f}%<small>{b}件</small></td></tr>' for l, p, a, c, b in (st_rows[r] for r in idx))
    its = ''.join(f'<tr><th scope="row">{E(l)}</th><td class="r">{p:.1f}%<small>{a}件</small></td><td class="r">{c:.1f}%<small>{b}件</small></td></tr>' for l, p, a, c, b in td['iss'])
    tide_note = T(one('.tide-widget-note'))
    if td['d_prev'] + 'と' in tide_note:
        tide_note = tide_note[tide_note.index(td['d_prev'] + 'と'):]
    return dict(
        bars=f'<ul class="stack two">{tbar(td["d_prev"], td["sp"], 1)}{tbar(td["d_cur"], td["sc"], 3)}</ul>',
        stance_table=f'<div class="tablewrap"><table><caption>{E(stance_label)}（前回{td["sp"]}件、今回{td["sc"]}件）</caption><thead><tr><th>{E(stance_label)}</th><th class="r">{E(td["d_prev"])}</th><th class="r">{E(td["d_cur"])}</th></tr></thead><tbody>{trs}</tbody></table></div>',
        issue_fold=fold('', '論点の変化も見る', f'前回{td["ip"]}件、今回{td["ic"]}件',
                        f'<div class="tablewrap"><table><thead><tr><th>論点</th><th class="r">{E(td["d_prev"])}</th><th class="r">{E(td["d_cur"])}</th></tr></thead><tbody>{its}</tbody></table></div><p class="note">{E(tide_note)}</p>'))


# ---------------- 組み立て ----------------
CSS_VERSION = "1"


def rail(items):
    return '<nav class="rail" aria-label="このページを読む順"><ol>' + ''.join(f'<li><a href="#{i}">{t}</a></li>' for i, t in items) + '</ol></nav>\n'


def vote_q1(topic1, choices, q1_label='あなたの考えに近いのは？'):
    """1問目の投票。first-view.js がこの形（.fv-vote／button[data-fv-choice]／.fv-msg）を読む。"""
    return (f'<div class="fv-vote" data-fv-topic="{E(topic1)}"><div class="choices" role="group" aria-label="{E(q1_label)}">'
            + ''.join(f'<button type="button" data-fv-choice="{c}" data-fv-against="{a}" aria-pressed="false">{l}</button>' for c, a, l in choices)
            + '</div><p class="msg fv-msg" aria-live="polite">押すと回答を送信します（重複防止のため接続元情報を変換して保存）。</p></div>')


def close_void_tags(head):
    """head の <link ...> と <meta ...> を <link .../> の形にそろえる（script・style の中は触らない）。
    閉じ方が無いと、bs4 の版（4.14 と 4.15）で後ろの内容を <link> の子として読むか読まないかが変わり、同じ入力から違うHTMLができる。"""
    parts = re.split(r'(<script\b.*?</script>|<style\b.*?</style>)', head, flags=re.S)
    return ''.join(p if p.startswith(('<script', '<style')) else re.sub(r'<(link|meta)\b([^>]*?)(?<!/)>', r'<\1\2/>', p) for p in parts)


def assemble(page, main_inner, *, css_name, meta_name, body_class, drop_css=(), extra_meta='', scripts='', layout_meta=None):
    """入力のページの head・ヘッダー・フッターを引き継ぎ、本文だけを型の並びに差し替える。
    css_name: このテーマの型のCSS（docs/<css_name>）。meta_name: 型のページの印（<meta name="…" content="type-v1">）。
    drop_css: 型のページが読まない旧CSSのファイル名の前方一致。scripts: 本文のあとに置く script（テーマごとに組む）。"""
    src = BeautifulSoup(page, 'html.parser')
    head_m = re.search(r'<head>(.*?)</head>', page, re.S)
    if not head_m:
        raise ValueError('型のページ: head がありません')
    head = head_m.group(1)
    for name in ('topic-modern.css', 'first-view.css') + tuple(drop_css):
        head = re.sub(r'<link\b[^>]*href="' + re.escape(name) + r'[^"]*"[^>]*>\s*', '', head)
    head = re.sub(r'<style>(?:(?!</style>).){1000,}</style>\s*', '', head, flags=re.S)   # 旧ページの埋め込みスタイル（数十KB）。X埋め込みなど小さな style は残す
    link = (f'<link rel="stylesheet" href="site-header-footer.css">\n<link rel="stylesheet" href="site-type.css?v={CSS_VERSION}">\n'
            f'<link rel="stylesheet" href="{css_name}?v={CSS_VERSION}">')
    head, n = re.subn(r'<link\b[^>]*href="site-header-footer\.css"[^>]*>', link, head, count=1)
    if n != 1:
        raise ValueError('型のページ: site-header-footer.css の読み込みが見つかりません')
    head = close_void_tags(head)
    marker = f'<meta name="{meta_name}" content="type-v1"/>'
    if layout_meta and layout_meta in head:
        head = head.replace(layout_meta, layout_meta + '\n' + marker, 1)
    else:
        head = head.replace('<meta name="viewport"', marker + '\n<meta name="viewport"', 1) if '<meta name="viewport"' in head else marker + head
    header = str(one('body > header', src)); footer = str(one('body > footer', src))
    body = (f'<body class="{body_class}">\n{header}\n<div class="st st-page">\n<main class="wrap wide" id="top">\n{main_inner}</main>\n</div>\n{footer}\n{scripts}'
            '<script src="share-x-btn.js"></script>\n')
    return f'<!doctype html>\n<html lang="ja" class="st-root">\n<head>{head}</head>\n{body}</body>\n</html>\n'


VOID_TAGS = "area|base|br|col|embed|hr|img|input|link|meta|param|source|track|wbr"


def close_void_tags_everywhere(page):
    """本文を含めて、空要素を <br/> の形にそろえる（script・style の中は触らない）。
    X埋め込みの組み込み（add_x_embeds）は bs4 で全体を出し直す。bs4 の版（4.14 と 4.15）で空要素の出し方が違い、
    そのままだと手元で作った公開ページとCIで作った結果が食い違う。"""
    parts = re.split(r"(<script\b.*?</script>|<style\b.*?</style>)", page, flags=re.S)
    return "".join(p if p.startswith(("<script", "<style")) else
                   re.sub(rf"<({VOID_TAGS})\b([^>]*?)(?<!/)>", r"<\1\2/>", re.sub(rf"</(?:{VOID_TAGS})>", "", p)) for p in parts)


def top_level_blocks(css):
    out, depth, start = [], 0, 0
    for i, ch in enumerate(css):
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                out.append(css[start:i + 1])
                start = i + 1
    return out


def planet_css(root, base, selectors, root_selectors, wrapper=".legacy-planet"):
    """旧ページの production.css から、山なみの部分だけを取り出す（型のページは旧CSSを読まないため）。
    base: root からの CSS の置き場所。selectors: 山なみの規則を見分ける目印。root_selectors: 変数（--xxx）を定義している規則の頭。"""
    base = Path(root) / base
    production = (base / "production.css").read_text(encoding="utf-8")
    opening = (base / "opening.css").read_text(encoding="utf-8")
    kept = []
    for block in top_level_blocks(production):
        head, _, body = block.partition("{")
        if head.strip().startswith("@media"):
            inner = [r for r in top_level_blocks(body.rsplit("}", 1)[0]) if any(k in r.partition("{")[0] for k in selectors)]
            if inner:
                kept.append(head.strip() + "{" + "".join(inner) + "}")
        elif any(k in head for k in selectors):
            kept.append(block)
    css = "".join(kept)
    names = sorted(set(re.findall(r"var\((--[\w-]+)", css)))
    defs = {}
    for source in (opening, production):
        for block in top_level_blocks(source):
            head, _, body = block.partition("{")
            if re.sub(r"/\*.*?\*/", "", head, flags=re.S).strip() in root_selectors:
                for k, v in re.findall(r"(--[\w-]+)\s*:\s*([^;}]+)", body):
                    defs[k] = v.strip()
    need, todo = [], list(names)
    while todo:  # 変数が別の変数を指しているときは、その先も持ってくる
        n = todo.pop(0)
        if n in defs and n not in need:
            need.append(n)
            todo += re.findall(r"var\((--[\w-]+)", defs[n])
    local = "".join(f"{n}:{defs[n]};" for n in sorted(need))
    return f"{wrapper}{{{local}}}" + css
