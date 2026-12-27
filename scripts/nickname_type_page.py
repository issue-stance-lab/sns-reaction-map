#!/usr/bin/env python3
"""学校でのあだ名禁止ページを「型」（docs/site-type.css）の並びに組み直す。

build_nickname_redesign.build() が作った新デザインのページ（冒頭・山なみ・6論点の読書面・背景・潮目・投票）を入力にして、
同じ公開データ・同じ文を、型の順に並べ直した完成ページを返す。数字・文・出典・投票IDは入力のページから読み取り、手で打たない。
皇室典範（scripts/koshitsu_type_page.py）・自転車の青切符（scripts/bike_type_page.py）・副首都と同じ作りで、次の定期収集でも同じ並びで作り直される。

並び: 問い＋結論1行 → SNSの分かれ方 → 投票 → つらいときの相談先 → 両側の一番多い理由 → 国の資料で確かめたこと → 論点ごとの理由（山なみ）→
資料との照合 → 推移 → 調査方法 → 次の疑問。同じ内容は1回だけ出す。
外したもの・まとめたものは `調査/2026-12-26_学校のあだ名禁止の見本/説明.md` の「外した・移した・まとめたもの」の一覧どおり。

動きは本番のまま残す: 最初の1問と2問目の投票（送信先・投票ID・選択肢）、議論の山なみ（開くと動く）、
X投稿の埋め込み、古いリンク（旧アンカー）の読み替え、次に読むテーマのクリック計測。
型のCSS（docs/site-type.css）と docs/nickname-type.css は、このページだけが読む。他のテーマ・トップ・記事は読まない。
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from bs4 import BeautifulSoup

try:
    from . import type_page_lib as L
except ImportError:  # scripts/ を import 経路に入れて直接動かすとき
    import type_page_lib as L  # type: ignore[no-redef]

E, T, one, fold, fix = L.E, L.T, L.one, L.fold, L.fix
TOPIC = "school-nickname-ban"
PAGE_NAME = "school-nickname-ban-reaction-map.html"
KEYS = ["禁止支持", "条件付き・個別対応", "一律禁止に反対", "中立・情報"]  # 山なみのデータでの立場の名前（内訳の文・読み上げの中の名前でもある）
SHORT = ["禁止支持", "条件付き", "一律禁止に反対", "中立・情報"]  # 冒頭の凡例と同じ
BAND = ["禁止支持", "条件付き", "反対", "中立・情報"]  # 帯の中の短い名前
CLS = ["c-yes", "c-yes2", "c-no", "c-mid"]
FEW = 10  # 10件に満たない論点は「少数」の印。割合の比較には向かない（現行と同じ）
ROWNAME = {"一律禁止の実効性": "一律禁止の実効性", "いじめ・心理的安全": "いじめ・安全", "親しさ・呼称文化": "親しさ・呼称", "学校運用・現場体験": "学校運用・体験",
           "本人意思・柔軟運用": "本人意思・柔軟", "さん付け・ジェンダー配慮": "さん付け・性配慮"}
SIDE_ISSUE = {"yes": "psychological-safety", "no": "uniform-rule"}  # 両側の最初の1画面の理由が多い論点
TIDE_ORDER = ("禁止支持", "条件付き・個別対応", "一律禁止に反対")  # 推移の表の立場の並び
# 型の並びで置き場所が変わった、旧ページのアンカーの行き先
ALIAS_REMAP = {"school-nickname-open": "first-view", "school-nickname-opening-count": "split", "school-nickname-ban-background": "system",
               "school-nickname-ban-tide-widget": "trend", "article-trust-title": "method", "cap-trend": "trend", "cap-method": "method",
               "nop-docs-title": "nop-q-rule", "nop-count-title": "split"}
PLANET_SELECTORS = ("#planet-block", ".cap-planet", ".cap-research")


def _old_id_targets(old_ids, new_ids) -> dict:
    """旧ページにあって型のページに無いアンカーの行き先。論点の見出し・理由の行・冒頭の部品は、近い場所へ。"""
    out = {}
    issue_ids = sorted((x for x in new_ids if x.startswith("issue-")), key=len, reverse=True)
    for i in sorted(old_ids):  # 並びを固定する（set の順は実行ごとに変わり、同じ入力から違うHTMLができる）
        if i in new_ids:
            continue
        m = re.fullmatch(r"fr-h-(.+)", i) or re.fullmatch(r"fr-r-(.+)-[A-Za-z0-9-]+", i)
        if m:
            tail = m.group(1)
            for iid in issue_ids:
                if tail == iid[len("issue-"):] or tail.startswith(iid[len("issue-"):] + "-"):
                    out[i] = iid
                    break
            continue
        if i in ("fv-vote-title", "fv-recent"):
            out[i] = "vote"
        elif i == "fv-related":
            out[i] = "next"
        elif i in ("fv-questions", "fv-question"):
            out[i] = "first-view"
        elif i.startswith("nop-count") or i.startswith("school-nickname-opening"):
            out[i] = "split"
        elif i.startswith(("cap-trend", "tide-")):
            out[i] = "trend"
        elif i.startswith(("nop-", "fb-", "bg-")):
            out[i] = "system"
    return out


# ---------------- 本体 ----------------
def render(page: str, root: Path, mode: str = "release", as_of: str | None = None) -> str:
    root = Path(root)
    page = L.close_void_tags_everywhere(page)  # 空要素の書き方を先にそろえ、bs4 の版で読み方が変わらないようにする
    C = L.init(page, root, TOPIC)
    s, planet, public = C.s, C.planet, C.public
    if planet is None or public is None:
        raise ValueError("型のページ: PLANET_DATA か公開データがありません")

    # ---------------- 数字 ----------------
    opinions, collected = planet["totals"]["opinions"], planet["totals"]["collected"]
    if opinions != int(public["opinion_count"]) or collected != int(public["collected_count"]):
        raise ValueError("型のページ: 件数が公開データと一致しません")
    if sorted(x["key"] for x in planet["stances"]) != sorted(KEYS):
        raise ValueError("型のページ: 立場の名前が変わりました。冒頭の凡例を確かめ直してください")
    total = [next(x["count"] for x in planet["stances"] if x["key"] == k) for k in KEYS]
    if sum(total) != opinions:
        raise ValueError("型のページ: 立場の合計が意見数と合いません")
    opening = one("#school-nickname-open")
    cnt = one("#school-nickname-opening-count")

    def iname(li):
        flag = li.select_one(".nop-flag")
        return T(li.select_one(".nop-issue__name")).replace(T(flag) if flag else "", "").strip()

    order_names = [iname(li) for li in cnt.select("li.nop-issue")]
    by_key = {i["key"]: i for i in planet["issues"]}
    if sorted(order_names) != sorted(by_key):
        raise ValueError(f"型のページ: 冒頭の論点の一覧が山なみのデータと違います {order_names}")
    issues = [by_key[n] for n in order_names]
    if sum(i["count"] for i in issues) != opinions:
        raise ValueError("型のページ: 論点の件数の合計が意見数と合いません")
    for k, key in enumerate(KEYS):
        if sum(i["stances"][key] for i in issues) != total[k]:
            raise ValueError(f"型のページ: 論点別の「{key}」の合計が合いません")
    for i in issues:
        if sum(i["stances"][k] for k in KEYS) != i["count"]:
            raise ValueError(f"型のページ: {i['id']} の立場の合計が論点の件数と合いません")
    for li, i in zip(cnt.select("li.nop-issue"), issues):
        if int(T(li.select_one("b")).replace("件", "").replace(",", "")) != i["count"]:
            raise ValueError(f"型のページ: 冒頭の論点の件数が山なみのデータと違います {i['id']}")
        if bool(li.select_one(".nop-flag")) != (i["count"] < FEW):
            raise ValueError(f"型のページ: 「少数」の印が件数（{FEW}件未満）と合いません {i['key']}")
    missing = [i["key"] for i in issues if i["key"] not in ROWNAME]
    if missing:
        raise ValueError(f"型のページ: 論点の短い名前がありません {missing}。ROWNAME に足してください")

    fv = one("#first-view")
    start, end = planet["sample_period"].split("〜")
    jstart, jend = L.jmd(start), L.jmd(end)
    legend_names = [re.sub(r"[\d.%]+$", "", T(x)).strip() for x in fv.select(".fv-legend span")]
    fv_pct = [float(re.search(r"([\d.]+)%", T(x))[1]) for x in fv.select(".fv-legend span")]
    if legend_names != SHORT or [round(c * 100 / opinions, 1) for c in total] != fv_pct:
        raise ValueError("型のページ: 冒頭の凡例・割合が公開データと合いません")

    # ---------------- 分かれ方（10件未満の論点は、帯に割合を書かない） ----------------
    def row(i):
        r = L.split_row(ROWNAME[i["key"]], i["count"], [i["stances"][k] for k in KEYS], KEYS, BAND, CLS, href=f'#issue-{i["id"]}', minpct=40)
        if i["count"] < FEW:
            r = re.sub(r"<em>.*?</em>", "", r)
            r = r.replace(f'{i["count"]}件</small>', f'{i["count"]}件・少数</small>', 1)
        return r

    split_rows = L.split_row("全体", opinions, total, KEYS, BAND, CLS, total_row=True, minpct=40) + "".join(row(i) for i in issues)

    def trow(n, m, cs):
        cells = "".join(f'<td class="r">{c:,}' + (f"<small>{c * 100 / m:.1f}%</small>" if m >= FEW else "") + "</td>" for c in cs)
        return f'<tr><th scope="row">{E(n)}</th>{cells}<td class="r">{m:,}</td></tr>'

    split_table = ('<div class="tablewrap"><table class="counts"><thead><tr><th>論点（分類名）</th>' + "".join(f'<th class="r">{E(x)}</th>' for x in SHORT)
                   + '<th class="r">計</th></tr></thead><tbody>' + "".join(trow(i["key"], i["count"], [i["stances"][k] for k in KEYS]) for i in issues)
                   + trow("全体", opinions, total) + "</tbody></table></div>")
    legend = "".join(f'<li><i class="{CLS[k]}"></i>{E(SHORT[k])}</li>' for k in range(4))
    count_note = T(cnt.select_one(".nop-count__note"))
    count_after = T(cnt.select_one(".nop-count__after")).split("次回の収集予定")[0].strip()  # 過ぎると古くなる予定は、型のページに載せない
    count_poll = T(cnt.select_one(".nop-count__poll"))
    count_caption = T(cnt.select_one(".nop-count__caption"))
    top = max(range(4), key=lambda k: total[k])
    split_h = f"意見は{opinions}件と少なく、{BAND[top]}が最多" if opinions < 300 else f"{BAND[top]}が最多。論点で多い立場は変わる"

    # ---------------- 投票 ----------------
    topic1, choices = L.read_vote(fv)
    if len(choices) != 4:
        raise ValueError("型のページ: 最初の投票の選択肢が4つではありません")
    vote2 = one("#vote-section")
    topic2 = vote2["data-vote-topic"]
    vote2_lead = T(one(":scope > p", vote2))
    step1, step2, result = str(one("#vote-step1", vote2)), str(one("#vote-step2", vote2)), str(one("#vote-result", vote2))
    # 元のページには「集計であり世論調査ではない」の注記が無く、vote-store.js が読み込み時に結果の手前へ足す（足す先が違うと止まる）。同じ文を先に置いておく
    note = vote2.select_one("p.vote-storage-note")
    storage = '<p class="vote-storage-note note">' + E(T(note) if note else "※ サイト参加者の集計であり、世論調査ではありません。回答と、24時間の重複防止用に一方向変換した接続元情報をサーバーに保存します。") + "</p>"

    # ---------------- 両側の理由 ----------------
    pair_h = T(fv.select_one(".fv-reasons h2")).replace("両側の一番多い理由", "").strip()
    for v in SIDE_ISSUE.values():
        if f"issue-{TOPIC}-{v}" not in {"issue-" + i["id"] for i in issues}:
            raise ValueError(f"型のページ: 両側の理由の論点が見つかりません {v}")
    pair = L.pair_html(fv, lambda side: (f"#issue-{TOPIC}-{SIDE_ISSUE[side]}", "この理由が多い論点を読む →"))
    if len(fv.select("article.fv-reason")) != 2:
        raise ValueError("型のページ: 両側の理由が2つではありません")
    pair_note = T(fv.select(".fv-reasons .fv-note")[-1])

    # ---------------- 結論 ----------------
    status_b = T(fv.select_one(".fv-status b"))
    status_text = T(fv.select_one(".fv-status")).replace(status_b, "", 1).strip()
    fact = T(fv.select_one(".fv-fact"))
    fnote = T(fv.select_one(".fv-note"))
    lead = T(one(".nop-lead", opening))
    answer = lead.split("。", 1)[0] + "。" + status_text + "。" + fact
    who = fnote

    # ---------------- 国の資料の答え（Q1 本当に禁止なの？／Q2 なぜ始まったの？） ----------------
    qa = {}
    for a in opening.select("article.nop-answer"):
        qa[a["class"][1]] = a
    if not {"nop-answer--rule", "nop-answer--why"} <= set(qa):
        raise ValueError("型のページ: 国の資料の2つの答えが読めません")
    q1, q2 = qa["nop-answer--rule"], qa["nop-answer--why"]
    docs_rows = ""
    for li in q1.select("li.nop-doc"):
        docs_rows += (f'<tr><th scope="row">{E(T(li.select_one(".nop-doc__kind")))}</th><td>{str(fix(li.select_one(".nop-doc__name a")))}</td>'
                      f'<td class="r">{E(T(li.select_one(".nop-doc__hit")))}</td></tr>')
    if not docs_rows:
        raise ValueError("型のページ: 国の資料の表が読めません")
    docs_tbl = (f'<div class="tablewrap"><table class="counts"><caption>{E(T(q1.select_one(".nop-docs__title")))}：{E(T(q1.select_one(".nop-docs__result")))}</caption>'
                f'<thead><tr><th>種類</th><th>資料</th><th class="r">「あだ名」「さん付け」の語</th></tr></thead><tbody>{docs_rows}</tbody></table></div>')
    school_rule = T(q1.select_one(".nop-docs__school"))

    def split_lists(a):
        ok, ng = a.select_one(".nop-split__ok"), a.select_one(".nop-split__ng")

        def li(x):
            return "".join(f"<li>{E(T(y))}</li>" for y in x.select("li"))

        return f'<h4>{E(T(ok.select_one("h3")))}</h4><ul class="plainlist">{li(ok)}</ul><h4>{E(T(ng.select_one("h3")))}</h4><ul class="plainlist">{li(ng)}</ul>'

    def qa_card(a, extra=""):
        return f'<h3 class="sub-h" id="{a.select_one("h2")["id"]}">{E(T(a.select_one("h2")))}</h3><p><b>{E(T(a.select_one(".nop-answer__short")))}</b></p>{extra}{split_lists(a)}'

    q1_html = qa_card(q1, docs_tbl + f'<p class="note">{E(school_rule)}</p>')
    q2_html = qa_card(q2)
    scope = one("section.nop-scope", opening)
    scope_h = T(scope.select_one("h2"))
    sc_head = [T(th) for th in scope.select("thead th")]
    sc_rows = "".join(f'<tr><th scope="row">{E(T(tr.find("th")))}</th>' + "".join(f"<td>{E(T(td))}</td>" for td in tr.find_all("td")) + "</tr>" for tr in scope.select("tbody tr"))
    scope_tbl = ('<div class="tablewrap"><table class="counts"><thead><tr><th></th>' + "".join(f"<th>{E(x)}</th>" for x in sc_head) + f"</tr></thead><tbody>{sc_rows}</tbody></table></div>")
    scope_note = T(scope.select_one(".nop-scope__note"))
    safety = one("#school-nickname-safety", opening)
    phone = fix(safety.select_one(".nop-phone a"))
    safety_html = (f'<div class="card" id="school-nickname-safety"><p class="kicker">今、嫌な呼び方でつらい場合</p><p>{E(T(safety.find("p")))}</p>'
                   f'<p><b>{E(T(safety.select_one(".nop-phone span")))}</b>　<a href="{E(phone["href"])}">{E(T(phone))}</a></p>'
                   '<p class="note"><a href="#bg-help">SNSや地元の相談窓口を見る（背景の相談先）</a></p></div>')
    src = one("div.nop-sources", opening)
    src_check = T(src.select_one("p"))
    src_list = "".join(f'<li>{E(T(li).split("：")[0])}：{str(fix(li.select_one("a")))}</li>' for li in src.select("li"))

    def bg_fold(rid, keep_buttons=False):
        r = one("#" + rid)
        h = "".join(str(c) for c in fix(one(".fb-body", r), keep_buttons=keep_buttons).children)
        for a_, b_ in [("fb-terms", "kv"), ("fb-src-list", "src"), ("fb-timeline", "timeline"), ("fb-faq", "kv"), ("fb-editorial", "kv"), ("fb-unconfirmed", "plainlist"), ("fb-voices", "plainlist")]:
            h = h.replace(f'class="{a_}"', f'class="{b_}"')
        return fold(rid, E(T(r.select_one(".fb-title"))), E(T(r.select_one(".fb-sum"))), h)

    # ---------------- 論点ごと ----------------
    panels, unpub = L.panel_html(issues, KEYS)
    if unpub:
        raise ValueError(f"型のページ: 理由が未公開の論点があります {unpub}。型のページの文を確かめ直してください")
    fr_map = one("#school-nickname-ban-reading .fr-map")
    planet_node = one("section.cap-planet", fr_map)
    prog = one("div.cap-planet-progress", fr_map)
    planet_scripts = "".join(str(x) for x in fr_map.find_all("script", recursive=False))
    if "window.PLANET_DATA=" not in planet_scripts:
        raise ValueError("型のページ: 山なみのデータが見つかりません")
    planet_html = f'<div class="legacy-planet">{planet_node}{prog}{planet_scripts}</div>'

    # ---------------- 照合 ----------------
    claims, checks, sunk, veins = L.collect("details.fr-claim"), L.collect("details.fr-check"), L.collect("details.fr-sunk-item"), L.collect("details.fr-vein")
    if len(claims) != len(planet["claims"]) or len(claims) != len(public["claim_verification"]["claims"]):
        raise ValueError(f"型のページ: 主張の数が合いません {len(claims)} / {len(planet['claims'])}")
    if len(sunk) != len(public["ocean_layer"]["sunk_continents"]) or len(veins) != len(public["ocean_layer"].get("veins", [])):
        raise ValueError(f"型のページ: 資料にしかない話・重なる心配の数が合いません {len(sunk)} / {len(veins)}")
    about = fix(one("details.fr-evidence-about"))
    about.find("summary").extract()
    unver = fix(one("#bg-unverified .fb-body"))

    # ---------------- 推移（前の収集の回と今回の2回分） ----------------
    td = L.tide_data()
    names = [r[0] for r in td["st"]]
    if sorted(names) != sorted(TIDE_ORDER):
        raise ValueError(f"型のページ: 推移の立場の名前が変わりました {names}")
    tr = L.tide_html(td, ["c-yes", "c-yes2", "c-no"], stance_label="賛否の割合", order=[names.index(n) for n in TIDE_ORDER])
    tide_headline = T(one("[data-tide-headline]"))
    tide_samples = [T(x) for x in s.select("[data-tide-sample]")]
    if len(tide_samples) < 2:
        raise ValueError("型のページ: 推移の注記が読めません")
    trend_title = T(one("#cap-trend-title"))
    trend_fine = T(one(".cap-trend-note, .cap-trend-glance .fr-fine"))
    tide_legend = "".join(f'<li><i class="{c}"></i>{E(n)}</li>' for c, n in zip(["c-yes", "c-yes2", "c-no"], TIDE_ORDER))

    # ---------------- 調査方法 ----------------
    trust = fix(one("#cap-method aside.article-trust"))
    detail = fix(one("#detail-data details"))
    detail_sum = detail.find("summary").extract()

    # ---------------- 次の疑問 ----------------
    idx = L.index_soup()
    nexts = L.next_cards(idx, L.related_pages())
    n_entries = len(idx.select('#entries a[href$="reaction-map.html"]'))
    crosslinks = " ".join(T(p) for p in s.select("aside.theme-crosslinks p"))
    crumb = s.select("nav.theme-breadcrumb a")
    crumb_cat, crumb_href = (T(crumb[1]), crumb[1]["href"]) if len(crumb) > 1 else (T(one(".nop-crumb")).split("／")[0].strip(), "./#topics")

    # H1 は本番の題名（configs/theme-seo.json の display_headline）と文字まで同じにする。入力のページの h1 と文字が合うことを確かめる
    h1_text = T(one("h1", opening)).replace(" ", "")
    if h1_text != "学校のあだ名禁止、全国一律の決まりはあるのかなぜ始まったのか、SNSで意見が分かれる理由":
        raise ValueError("型のページ: 見出し（H1）が変わりました。題名と合わせ直してください")
    h1_html = "学校のあだ名禁止、<em>全国一律の決まりはあるのか</em>"
    h1_sub = "なぜ始まったのか、SNSで意見が分かれる理由"
    pending = " pending" if status_b == "国の定めなし" else ""

    first = (
        f'<p class="crumb"><a href="./">トップ</a> › <a href="{E(crumb_href)}">{E(crumb_cat)}</a> › 学校のあだ名禁止</p>\n'
        f'<section class="q" id="first-view"><h1>{h1_html}<small class="sub">{E(h1_sub)}</small></h1>'
        f'<p class="answer" id="nop-answer"><b class="enacted{pending}">{E(status_b)}</b>{E(answer)}<span class="who">{E(who)}</span></p></section>\n'
        '<div class="fold1">\n'
        f'<section class="sec split" id="split" aria-labelledby="h-split"><h2 id="h-split"><small>SNSの分かれ方（世論調査ではありません）</small>{E(split_h)}</h2>'
        f'<p class="note">{E(count_poll)}</p><ul class="legend4">{legend}</ul><ul class="stack">{split_rows}</ul>'
        f'<p class="note src-line">意見{opinions}件（{jstart}〜{jend}）・収集{collected}件　<a href="#method">調査方法 ›</a></p></section>\n'
        '<section class="sec vote" id="vote"><h2><small>投票</small>あなたの考えに近いのは？</h2>' + L.vote_q1(topic1, choices)
        + f'<details class="fold vote2" id="vote-section" data-vote-topic="{E(topic2)}"><summary><span>もう1問：一番気になる論点は？'
        f'<small>論点と賛否の2段階（任意）</small></span></summary><div class="body"><p class="note">{E(vote2_lead)}</p>{step1}{step2}{storage}{result}</div></details>'
        "</section>\n</div>\n")
    rail = L.rail([("split", "分かれ方"), ("vote", "投票"), ("school-nickname-safety", "つらいとき"), ("top-reasons", "一番多い理由"), ("system", "国の資料"),
                   ("school-nickname-ban-reading", "論点ごとの理由"), ("check", "資料と照合"), ("trend", "推移"), ("method", "調査方法"), ("next", "次の疑問")])
    counts_fold = fold("split-counts", "分かれ方の件数を表で見る", "論点ごとと全体の、立場ごとの件数",
                       f'<p class="note">帯のなかの文字は、その行で件数が最も多い立場を示します。「少数」の行は件数だけで、割合は載せていません。</p>{split_table}'
                       f'<p class="note">{E(count_note)}</p><p class="note">{E(count_caption)}{E(count_after)}</p>')
    reasons = (f'<section class="sec" id="top-reasons"><h2><small>両側の一番多い理由</small>{E(pair_h)}</h2><div class="pair">{pair}</div>'
               f'<p class="note">{E(pair_note)}</p></section>\n')
    system = ('<section class="sec" id="system"><h2><small>国の資料で確かめたこと</small>本当に禁止なの？なぜ始まったの？</h2>'
              f'{q1_html}{q2_html}<h3 class="sub-h" id="nop-scope-title">{E(scope_h)}</h3>{scope_tbl}<p class="note">{E(scope_note)}</p>'
              f'<p class="note">{E(src_check)}</p><ul class="plainlist">{src_list}</ul>'
              + "".join(bg_fold(r) for r in ["bg-national", "bg-school", "bg-voices", "bg-why", "bg-timeline", "school-nickname-faq", "bg-help"])
              # 授業・ディベート用の節の位置は、他のテーマと同じ印で検査される（tests/test_classroom_section.py）
              + "<!-- CLASSROOM_START -->" + bg_fold("bg-classroom", keep_buttons=True) + "<!-- CLASSROOM_END -->" + "</section>\n")
    reading = ('<section class="sec" id="school-nickname-ban-reading"><h2><small>論点ごとの理由</small>どの論点で、何が語られている？</h2>'
               '<p class="lead">見出しを押すと開きます。立場ごとの件数は、上の「分かれ方」にあります。</p>'
               + fold("planet-fold", "議論の山なみ（動く図）", "山の幅は意見の件数、高さは強い言い方を含む投稿の割合。押すと下の論点に移ります",
                      f"<!-- PLANET_SECTION_START -->{planet_html}<!-- PLANET_SECTION_END -->")
               + panels + "</section>\n")
    check = (f'<section class="sec" id="check"><h2><small>資料との照合</small>投稿の主張は、公的な資料と合っている？</h2>'
             f'<p class="lead">主張{len(claims)}件を確かめました。見出しの印が判定です。</p>' + "".join(L.evid(d) for d in claims)
             + '<h3 class="sub-h">制度の確認</h3>' + "".join(L.evid(d) for d in checks)
             + '<h3 class="sub-h">資料にはあるのに、投稿ではほとんど語られない話</h3>' + "".join(L.evid(d) for d in sunk)
             + '<h3 class="sub-h">立場が違っても重なる心配</h3>' + "".join(L.evid(d) for d in veins)
             + fold("", "照らし合わせの方法", "", "".join(str(c) for c in about.children))
             + fold("bg-unverified", "まだ確かめていないこと", "", "".join(str(c) for c in unver.children)) + "</section>\n")
    trend = (f'<section class="sec" id="trend"><h2><small>推移</small>{E(trend_title)}</h2><p class="qline">{E(tide_headline)}</p>'
             f'<ul class="legend4">{tide_legend}</ul>{tr["bars"]}{tr["stance_table"]}'
             f'<p class="note"><b>{E(trend_fine)}</b>{E(tide_samples[0])}</p>'
             + tr["issue_fold"].replace("</div></details>", f'<p class="note">{E(tide_samples[1])}</p></div></details>') + "</section>\n")
    method = ('<section class="sec" id="method"><h2><small>調査方法</small>どう集めて、どう分けた？</h2>'
              f'<p class="lead">{E(count_caption)}</p>'
              + "<!-- ARTICLE_TRUST_START -->" + fold("cap-method", "このページの作り方", "収集方法、AIを使った工程、データの読み方", str(trust)) + "<!-- ARTICLE_TRUST_END -->"
              + fold("", E(T(detail_sum)), "", "".join(str(c) for c in detail.children)) + f'<p class="note">{E(count_after)}</p></section>\n')
    nxt = ('<section class="sec" id="next"><h2><small>次の疑問</small>次は、何を確かめますか？</h2>'
           + (f'<p class="note">{E(crosslinks)}</p>' if crosslinks else "")
           + f'<div id="related-topics"><h3 class="sub-h">関連テーマ</h3><div class="cards c3">{nexts}</div></div>'
           f'<p class="go"><a class="btn primary" href="./#entries">疑問から探す（全{n_entries}テーマ） →</a></p>'
           f'<p class="note"><a href="https://x.com/intent/tweet?url={C.PAGE}" target="_blank" rel="noopener noreferrer">このページをXで共有</a></p></section>\n')
    main_inner = first + rail + '<div class="col">\n' + safety_html + counts_fold + reasons + system + reading + check + trend + method + nxt + "</div>\n"
    return _assemble(page, main_inner, root)


def _assemble(page: str, main_inner: str, root: Path) -> str:
    src = BeautifulSoup(page, "html.parser")
    out = L.assemble(page, main_inner, css_name="nickname-type.css", meta_name="nickname-type", body_class="nickname-type",
                     layout_meta='<meta name="nickname-layout" content="redesign-v1"/>', scripts="")
    planet_style = f'\n<style id="legacy-planet-css">{L.planet_css(root, "scripts/nickname_redesign", PLANET_SELECTORS, (":root", "body.nickname-layout"))}</style>'
    for tag in ('<link rel="stylesheet" href="nickname-type.css?v=1"/>', '<link rel="stylesheet" href="nickname-type.css?v=1">'):
        if tag in out:
            out = out.replace(tag, tag + planet_style, 1)
            break
    if "legacy-planet-css" not in out:
        raise ValueError("型のページ: 型のCSSの読み込みが見つかりません")
    out = re.sub(r"<style>\.x-embed\{.*?</style>\s*", "", out, flags=re.S)  # X埋め込みの style は add_x_embeds が足し直す（二重にしない）

    scripts = [(sc.get("id") or "", sc.string or "") for sc in src.find_all("script") if not sc.get("src")]
    alias = next((t for k, t in scripts if "const aliases=" in t), None)
    bridge = next((t for k, t in scripts if "新デザインに載せた「前の対話式の山なみ」" in t), None)
    vote_js = next((t for k, t in scripts if "var TOPIC='school-nickname-ban-issue-stance-v1'" in t), None)
    tracking = next((t for k, t in scripts if k == "related-theme-tracking"), None)
    if not (alias and bridge and vote_js and tracking):
        raise ValueError("型のページ: 引き継ぐスクリプトが見つかりません")
    m = re.search(r"const aliases=(\{.*?\})(?:,prefixes=|;?function resolve)", alias, re.S)
    if not m:
        raise ValueError("型のページ: 旧アンカーの読み替え表が読めません")
    mapping = {k: ALIAS_REMAP.get(v, v) for k, v in json.loads(m.group(1)).items()}
    new_ids = {x["id"] for x in BeautifulSoup(main_inner, "html.parser").select("[id]")}
    new_ids |= {x["id"] for x in BeautifulSoup(str(src.select_one("body > header")) + str(src.select_one("body > footer")), "html.parser").select("[id]")}
    for old_id, new_id in ALIAS_REMAP.items():
        if old_id not in new_ids:
            mapping.setdefault(old_id, new_id)
    old_ids = {x["id"] for x in src.select("[id]")}
    for old_id, new_id in _old_id_targets(old_ids, new_ids).items():
        mapping.setdefault(old_id, new_id)
    for k in [k for k in mapping if k in new_ids]:  # 型のページに同じ id がある旧アンカーは、そのまま開く
        del mapping[k]
    # 注意：「素の論点ID」を読み替え表に入れない（山なみが読み込み時に自分で着地して、アドレスをその形に書き換えるため）。
    # 旧ページで共有された素のIDのアドレスは、下の legacy_hash（山なみより前に #issue-… へ書き換える）が受ける
    mapping = dict(sorted(mapping.items()))
    for target in set(mapping.values()):
        if target not in new_ids:
            raise ValueError(f"型のページ: 読み替えの行き先が無い id です {target}")
    alias = alias.replace(m.group(1), json.dumps(mapping, ensure_ascii=False))
    reading_shim = (
        "window.NicknameReading={select:function(id){var t=document.getElementById('issue-'+id);if(!t)return false;"
        "for(var d=t.closest('details');d;d=d.parentElement&&d.parentElement.closest('details'))d.open=true;return true;}};")
    glue = (
        "(function(){var fold=document.getElementById('planet-fold');var started=false;"
        "function start(){if(started)return;started=true;" + bridge + "\n}"
        "if(fold){fold.addEventListener('toggle',function(){if(fold.open)start();});if(fold.open)start();}"
        "window.addEventListener('beforeprint',function(){var c=document.getElementById('bg-classroom');if(c)c.open=true;});"
        "var v2=document.getElementById('vote-section'),r=document.getElementById('vote-result');"
        "if(v2&&r&&r.style.display==='block')v2.open=true;"
        # 旧ページの「論点ボタン」を、プログラムが押す動き（ev.isTrusted が偽）だけ止める。人の操作は止めない
        "document.addEventListener('click',function(ev){if(ev.isTrusted)return;var b=ev.target.closest&&ev.target.closest('#list button');"
        "if(!b)return;ev.stopPropagation();ev.preventDefault();},true);"
        "function openHash(){var h=decodeURIComponent(location.hash.slice(1));var el=h&&document.getElementById(h);if(!el)return;"
        "for(var p=el;p;p=p.parentElement){if(p.tagName==='DETAILS')p.open=true;}"
        "requestAnimationFrame(function(){el.scrollIntoView({block:'start',behavior:'instant'});});}"
        "window.addEventListener('hashchange',openHash);openHash();})();")
    restore = (
        "(function(){var first=location.hash;function restore(){var id=decodeURIComponent(first.slice(1));"
        "if(/^#issue-/.test(first)&&location.hash!==first&&document.getElementById(id)){history.replaceState(null,'',first);"
        "window.dispatchEvent(new HashChangeEvent('hashchange'));}}"
        "if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',restore);else restore();})();")
    issue_ids = json.dumps([i[len("issue-"):] for i in sorted(new_ids) if i.startswith("issue-")], ensure_ascii=False)
    legacy_hash = (f"(function(){{var ids={issue_ids},h=decodeURIComponent(location.hash.slice(1));"
                   "if(ids.indexOf(h)>=0)history.replaceState(null,'','#issue-'+h);})();")
    out = out.replace('<body class="nickname-type">\n', f'<body class="nickname-type">\n<script>{legacy_hash}</script>\n', 1)
    tail = (f'<script id="related-theme-tracking">{tracking}</script>\n<script>{reading_shim}</script>\n<script>{vote_js}</script>\n'
            f'<script>{glue}</script>\n<script>{alias}</script>\n<script>{restore}</script>\n')
    out = out.replace('<script src="share-x-btn.js"></script>', tail + '<script src="share-x-btn.js"></script>', 1)
    try:
        from bukatsu_redesign.x_embeds import add_x_embeds  # noqa: PLC0415
    except ImportError:
        from .bukatsu_redesign.x_embeds import add_x_embeds  # type: ignore[no-redef]  # noqa: PLC0415

    return L.close_void_tags_everywhere(add_x_embeds(out))
