#!/usr/bin/env python3
"""賃貸の退去費用ページを「型」（docs/site-type.css）の並びに組み直す。

build_rental_restoration_page.build() が作った旧形式のページ（疑問ごとの答え・SNSの割れ方・出典）を入力にして、
同じ公開データ・同じ文を、型の順に並べ直した完成ページを返す。数字・文・出典・投票IDは入力のページと公開データから読み取り、手で打たない。

並び: 問い＋結論1行 → SNSの分かれ方 → 投票 → 両側の一番多い理由 → 6つの疑問への答え → 調査方法 → 次の疑問。
このテーマには、山なみ・2問目の投票・資料との照合・推移の節は無い（件数が少なく、収集は1回）。
外したもの・まとめたものは `調査/2026-12-26_賃貸の原状回復の見本/説明.md` の「外した・移した・まとめたもの」の一覧どおり。

型のCSS（docs/site-type.css・docs/rental-type.css）は、このページだけが読む。他のテーマ・トップ・記事は読まない。
"""
from __future__ import annotations

import re
from pathlib import Path

try:
    from . import type_page_lib as L
except ImportError:  # scripts/ を import 経路に入れて直接動かすとき
    import type_page_lib as L  # type: ignore[no-redef]
from bs4 import BeautifulSoup

L_E, T, one, fold, fix = L.E, L.T, L.one, L.fold, L.fix
E = L_E
TOPIC = "rental-restoration"
PAGE_NAME = "rental-restoration-reaction-map.html"
FEW = 15  # build_rental_restoration_page.FEW と同じ（この件数に満たない疑問は割合を出さない。tests/test_rental_type_page.py が一致を確かめる）
KEYS = ["借主の負担は重すぎる", "借主が負担するのが筋", "場合による", "中立・情報"]
SHORT = ["重すぎる", "筋だ", "場合による", "中立・情報"]  # 帯の中の短い名前（凡例には正式名）
CLS = ["c-yes", "c-no", "c-yes2", "c-mid"]  # 入力の冒頭と同じ色
ROWNAME = {"rental-restoration-deposit": "敷金", "rental-restoration-burden": "負担の線引き", "rental-restoration-cleaning": "クリーニング",
           "rental-restoration-witness": "立会い・手続き", "rental-restoration-estimate": "見積もり", "rental-restoration-dispute": "争い方・相談先"}


def render(page: str, root: Path, mode: str = "release", as_of: str | None = None) -> str:
    root = Path(root)
    C = L.init(page, root, TOPIC)
    s, pub = C.s, C.public
    if pub is None:
        raise ValueError("型のページ: 公開データがありません")

    # ---------------- 数字（公開データから） ----------------
    opinions, collected = pub["opinion_count"], pub["collected_count"]
    named = [i for i in pub["issues"] if i["kind"] == "named"]
    other = next(i for i in pub["issues"] if i["kind"] == "other")
    if len(named) != 6 or sum(i["count"] for i in pub["issues"]) != opinions:
        raise ValueError("型のページ: 疑問ごとの件数の合計が意見数と合いません")
    if [x["label"] for x in named[0]["stances"]] != KEYS:
        raise ValueError("型のページ: 立場の名前が変わりました")

    def counts(i):
        return [next(x["count"] for x in i["stances"] if x["label"] == k) for k in KEYS]

    total = [sum(counts(i)[k] for i in pub["issues"]) for k in range(4)]
    for i in pub["issues"]:
        if sum(counts(i)) != i["count"]:
            raise ValueError(f"型のページ: 立場の合計が疑問の件数と合いません {i['id']}")
    if sum(total) != opinions:
        raise ValueError("型のページ: 立場の合計が意見数と合いません")

    fv = one("#first-view")
    legend_names = [re.sub(r"[\d.%]+$", "", T(x)).strip() for x in fv.select(".fv-legend span")]
    fv_pct = [float(re.search(r"([\d.]+)%", T(x))[1]) for x in fv.select(".fv-legend span")]
    if legend_names != KEYS or [round(c * 100 / opinions, 1) for c in total] != fv_pct:
        raise ValueError("型のページ: 冒頭の凡例・割合が公開データと合いません")
    jstart = L.jmd(pub["collection_period"]["start"])

    def qsec(i):
        return one(f'#issue-{i["id"]}')

    for i in named:  # 入力のページの疑問ごとの件数・割合が、公開データと合うか
        q = qsec(i)
        if int(re.search(r"(\d+)件", T(q.select_one(".explainer-count")))[1]) != i["count"]:
            raise ValueError(f"型のページ: 疑問の件数が公開データと違います {i['id']}")
        if bool(q.select_one(".rr-few")) != (i["count"] < FEW):
            raise ValueError(f"型のページ: 件数が少ない疑問の扱いが変わりました {i['id']}")
        if i["count"] >= FEW:
            pct_page = [int(re.match(r"(\d+)%", T(b))[1]) for b in q.select(".rr-legend b")]
            if pct_page != [round(c * 100 / i["count"]) for c in counts(i)]:
                raise ValueError(f"型のページ: 疑問の割合が公開データと違います {i['id']}")

    # ---------------- 分かれ方（件数が少ない疑問は割合を出さない） ----------------
    def row(i):
        r = L.split_row(ROWNAME[i["id"]], i["count"], counts(i), KEYS, SHORT, CLS, href=f'#issue-{i["id"]}', minpct=40)
        if i["count"] < FEW:
            r = re.sub(r"<em>.*?</em>", "", r)
            r = r.replace(f'{i["count"]:,}件</small>', f'{i["count"]:,}件・割合なし</small>', 1)
        return r

    split_rows = L.split_row("全体", opinions, total, KEYS, SHORT, CLS, total_row=True, minpct=40) + "".join(row(i) for i in named)
    few_names = [ROWNAME[i["id"]] for i in named if i["count"] < FEW]

    def trow(n, m, cs):
        cells = "".join(f'<td class="r">{c:,}' + (f"<small>{c * 100 / m:.1f}%</small>" if m >= FEW else "") + "</td>" for c in cs)
        return f'<tr><th scope="row">{E(n)}</th>{cells}<td class="r">{m:,}</td></tr>'

    split_table = ('<div class="tablewrap rr-sns"><table class="counts"><thead><tr><th>疑問</th>' + "".join(f'<th class="r">{E(k)}</th>' for k in KEYS)
                   + '<th class="r">計</th></tr></thead><tbody>' + "".join(trow(i["label"], i["count"], counts(i)) for i in named)
                   + trow("6つの疑問に当てはまらない", other["count"], counts(other)) + trow("全体", opinions, total) + "</tbody></table></div>")
    legend = "".join(f'<li><i class="{CLS[k]}"></i>{E(KEYS[k])}</li>' for k in range(4))
    fv_note_split = T(fv.select(".fv-reasons .fv-note")[-1])
    sents = [x + "。" for x in fv_note_split.split("。") if x]
    if len(sents) != 4 or not sents[0].startswith("貸主側の意見が少ない") or not sents[3].startswith("検索語に不満"):
        raise ValueError("型のページ: 冒頭の注記の文が変わりました。偏りの注記を確かめ直してください")
    bias_note = sents[0] + sents[3]
    count_note = T(one("#rr-method li:nth-of-type(2)"))
    if f"{other['count']}件" not in count_note:
        raise ValueError("型のページ: 「6つの疑問に当てはまらない投稿」の件数が公開データと違います")

    # ---------------- 投票（2問目は無い） ----------------
    topic1, choices = L.read_vote(fv)
    if len(choices) != 4 or s.select("[data-vote-topic]"):
        raise ValueError("型のページ: 投票の形が変わりました")
    share_a = one("a#share-x")
    vote_tail_script = one("#vote-section script").string  # 共有・やり直しの動き（入力のページのものをそのまま）
    if not vote_tail_script or "vote-redo-btn" not in vote_tail_script:
        raise ValueError("型のページ: やり直しボタンのスクリプトが見つかりません")
    vote = ('<section class="sec vote" id="vote"><h2><small>投票</small>あなたの考えに近いのは？</h2>' + L.vote_q1(topic1, choices)
            + f'<p class="after" id="vote-section"><a class="btn" id="share-x" rel="noopener" target="_blank" href="{E(share_a["href"])}">𝕏 でシェア</a>'
            '<button class="btn" type="button" id="vote-redo-btn">投票をやり直す</button></p></section>\n')

    # ---------------- 両側の理由 ----------------
    pair_h = T(fv.select_one(".fv-reasons h2")).replace("両側の一番多い理由", "").strip()
    pair = L.pair_html(fv, lambda side: (f"#issue-{TOPIC}-burden", "この疑問を読む →"))
    if len(fv.select("article.fv-reason")) != 2:
        raise ValueError("型のページ: 両側の理由が2つではありません")

    # ---------------- 結論 ----------------
    status_b = T(fv.select_one(".fv-status b"))
    status_text = T(fv.select_one(".fv-status")).replace(status_b, "", 1).strip()
    fact = T(fv.select_one(".fv-fact"))
    fact_note = T(fv.select_one(".fv-note"))
    if status_b != "ガイドラインは目安" or not fact_note.startswith("特約があれば別です"):
        raise ValueError("型のページ: 冒頭の結論の文が変わりました。結論を確かめ直してください")
    head_lead = T(one(".rr-lead"))

    # ---------------- 6つの疑問 ----------------
    folds = ""
    for i in named:
        q = qsec(i)
        title = T(q.select_one("h2"))
        short = T(q.select_one(".rr-short"))
        body = ""
        few = q.select_one(".rr-few")
        if few:
            body += f'<p class="note rr-few">{E(T(few))}</p>'
        rs = q.select("article.fr-reason-detail")
        if rs:  # 理由の行は他の型のページと同じ details.rs（first_view.reason_rows が読む）。立場の内訳は「立場の内訳：借主の負担は重すぎる17」の形
            rows = ""
            for a in rs:
                lab = a.select_one(".fr-mini")["aria-label"]
                m = re.fullmatch(r"(.+?) (\d+)件", lab)
                if not m or m[1] not in KEYS:
                    raise ValueError(f"型のページ: 理由の立場・件数が読めません {i['id']} {lab}")
                rows += (f'<details class="rs" data-reason="{E(a["data-reason"])}"><summary><span>{E(T(a.select_one("h5")))}</span><b>{m[2]}件</b></summary>'
                         f'<p class="note">立場の内訳：{E(m[1])}{m[2]}</p></details>')
            body += '<h4>理由の内訳（理由と立場は機械が付けた区分です）</h4><div class="rr-reasons">' + rows + "</div>"
        basis = q.select_one("details.rr-basis")
        body += '<div class="rr-basis"><h4>根拠と出典</h4><ul class="plainlist">' + "".join(f"<li>{E(T(li))}</li>" for li in basis.select("ul.rr-points li")) + "</ul>"
        unk = basis.select_one(".rr-unknown")
        if unk:
            body += f'<p class="note"><b>確かめられていないこと</b>{E(T(unk).replace("確かめられていないこと", "", 1).strip())}</p>'
        cites = fix(basis.select_one(".rr-cite"))
        body += '<p class="note"><b>出典</b></p><ul class="plainlist">' + "".join(f"<li>{str(a)}</li>" for a in cites.find_all("a")) + "</ul></div>"
        # 疑問ごとの件数の入れ物（id と class は、件数の照合・同期の部品が探す）
        count = q.select_one(".explainer-count")
        body = (f'<p class="note">この疑問に分類した投稿は<span class="explainer-count" id="{E(count["id"])}">{i["count"]}件</span>です。</p>' + body)
        folds += fold(f'issue-{i["id"]}', E(title), f"{E(short)}　（SNS {i['count']}件）", body, attrs=f' data-issue-panel="{E(i["id"])}"')

    src_sec = one("#rr-sources")
    sources = "".join(f'<li>{str(fix(li.find("a")))}<br/><span class="note">{E(T(li.find("small")))}</span></li>' for li in src_sec.select(".rr-sources li"))
    src_title = T(src_sec.select_one("h2"))
    cr = fix(one("section.classroom-section"), keep_buttons=True)  # 印刷ボタン（classroom-print-btn）も残す。印刷の規則は rental-type.css
    cr_h = T(one(".classroom-heading h2"))
    for h in cr.select("h3"):  # 見出しの階層を1段下げる（折りたたみの見出しの下に入るため。先に下げてから h2 を h3 にする）
        h.name = "h4"
    for h in cr.select("h2"):
        h.name = "h3"
    classroom = ("<!-- CLASSROOM_START -->" + fold("bg-classroom", E(cr_h), "賛成・反対の理由3つずつ、確かめる資料、問いの例", str(cr)) + "<!-- CLASSROOM_END -->")

    # ---------------- 調査方法 ----------------
    trust = fix(one("aside.article-trust"))
    research = one("#research-conditions")
    method_items = "".join(f"<li>{E(T(li))}</li>" for li in one("#rr-method").select("li"))
    method_h = T(one("#rr-method h2"))

    # ---------------- 次の疑問 ----------------
    idx = L.index_soup()
    rel = [a["href"] for a in s.select("#rr-related a")]
    if not rel:
        raise ValueError("型のページ: 入力のページに関連テーマ（#rr-related）がありません")
    nexts = ""
    for page_rel in rel:
        L.check_indexable(page_rel)
        entry = idx.select_one(f'#entries a[href="{page_rel}"]')
        if entry is None:
            raise ValueError(f"型のページ: トップの疑問一覧に無いテーマです {page_rel}")
        cat = T(entry.select_one(".category"))
        nexts += (f'<a class="card related-card" href="{page_rel}">' + (f'<span class="kicker">{E(cat)}</span>' if cat else "")
                  + f'<h3>{E(T(entry.select_one("h3")))}</h3></a>')
    n_entries = len(idx.select('#entries a[href$="reaction-map.html"]'))
    crumb_cat = T(one(".rr-crumb")).split("／")[0].strip()

    fvq = one("#fv-question")
    if T(fvq).replace(" ", "") != "退去費用は、どこまで払うの？":
        raise ValueError("型のページ: 冒頭の問いが変わりました")
    # H1 は本番の題名（configs/theme-seo.json の display_headline。apply_theme が入れる）と文字まで同じにする。検索の計測中のため言い方を変えない
    h1_html = "退去費用は<em>払わなきゃいけない</em>？"
    h1_sub = "原状回復の借主負担と敷金の戻り方"
    if T(one(".rr-head h1")).replace(" ", "") != "退去費用は払わなきゃいけない？" + h1_sub:
        raise ValueError("型のページ: 見出し（H1）が変わりました。題名と合わせ直してください")

    first = (
        f'<p class="crumb"><a href="./">トップ</a> › <a href="./#topics">{E(crumb_cat)}</a> › 賃貸の退去費用</p>\n'
        f'<section class="q" id="first-view"><h1>{h1_html}<small class="sub">{E(h1_sub)}</small></h1>'
        f'<p class="answer" id="rr-answer"><b class="enacted pending">{E(status_b)}</b>{E(fact)}<span class="who">{E(status_text)}</span></p></section>\n'
        '<div class="fold1">\n'
        f'<section class="sec split" id="split" aria-labelledby="h-split"><h2 id="h-split"><small>SNSの分かれ方（世論調査ではありません）</small>疑問ごとに、割れ方が違う</h2>'
        f'<p class="note">{E(bias_note)}</p><ul class="legend4">{legend}</ul><ul class="stack rr-sns">{split_rows}</ul>'
        f'<p class="note src-line">意見{opinions}件・収集{collected}件・{jstart}に収集　<a href="#method">調査方法 ›</a></p></section>\n'
        + vote + "</div>\n")
    rail = L.rail([("split", "分かれ方"), ("vote", "投票"), ("top-reasons", "一番多い理由"), ("system", "6つの疑問"), ("method", "調査方法"), ("next", "次の疑問")])
    counts_fold = fold("", "分かれ方の件数を表で見る", "6つの疑問と全体の、立場ごとの件数",
                       f'<p class="note">各行の帯に書いた文字は、その疑問で一番多い立場です。立場ごとの件数は、全体の行で読めます。</p>{split_table}'
                       f'<p class="note">{E(count_note)}</p><p class="note">{"・".join(E(n) for n in few_names)}は、分類した投稿が{FEW}件に満たないので、割合を出していません。</p>')
    reasons = (f'<section class="sec" id="top-reasons"><h2><small>両側の一番多い理由</small>{E(pair_h)}</h2><div class="pair">{pair}</div>'
               f'<p class="note">{E(fv_note_split)}</p></section>\n')
    system = (f'<section class="sec" id="system"><h2><small>6つの疑問への答え</small>困ったとき、何を確かめる？</h2><p class="lead">{E(head_lead)}</p>'
              f'<p class="note">{E(fact_note)}</p>{folds}'
              + fold("rr-sources", E(src_title), "民法・国土交通省のガイドライン・国民生活センター", f'<ul class="plainlist">{sources}</ul>') + classroom + "</section>\n")
    method = (f'<section class="sec" id="method"><h2><small>調査方法</small>{E(method_h)}</h2>'
              "<!-- RESEARCH_CONDITIONS_START -->" + str(fix(research)) + "<!-- RESEARCH_CONDITIONS_END -->"
              # 旧形式のページの「この数え方で、何が言える？」（section.stats）。調査条件より後ろに置く（verify_theme_page「注意書きが最初の数値表示より前」）
              f'<section class="stats" id="rr-method" aria-label="この数え方で言えること"><ul class="plainlist">{method_items}</ul></section>'
              + "<!-- ARTICLE_TRUST_START -->" + fold("cap-method", "このページの作り方", "収集方法、AIを使った工程、データの読み方", str(trust)) + "<!-- ARTICLE_TRUST_END -->"
              + "</section>\n")
    nxt = ('<section class="sec" id="next"><h2><small>次の疑問</small>次は、何を確かめますか？</h2>'
           f'<div id="related-topics"><h3 class="sub-h">ほかのテーマ</h3><div class="cards c3">{nexts}</div></div>'
           f'<p class="go"><a class="btn primary" href="./#entries">疑問から探す（全{n_entries}テーマ） →</a></p>'
           f'<p class="note"><a href="{E(share_a["href"])}" target="_blank" rel="noopener noreferrer">このページをXで共有</a></p></section>\n')
    main_inner = first + rail + '<div class="col">\n' + counts_fold + reasons + system + method + nxt + "</div>\n"

    scripts = f"<script>{vote_tail_script}</script>\n"
    return L.assemble(page, main_inner, css_name="rental-type.css", meta_name="rental-type", body_class="rental-type",
                      drop_css=("rental-restoration.css",), layout_meta='<meta name="rental-layout" content="static-qa"/>', scripts=scripts)
